"""PCB layout / DFM checks."""
import math
import re
from collections import defaultdict

from ..classify import is_ground, is_power, kind, norm
from ..calc import trace_width_ipc2221
from . import Finding
from .schematic import USB_D_RE


def _f(*a, **k):
    return Finding(*a, **k)


def _seg_dist(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / L))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def _islands(d):
    """Return {net: islands} for nets whose pads are not all connected by tracks/vias/zones."""
    by_net = defaultdict(lambda: {"pads": [], "tr": [], "via": []})
    for i, p in enumerate(d.pads):
        if p.net:
            by_net[p.net]["pads"].append(p)
    for t in d.tracks:
        by_net[t.net]["tr"].append(t)
    for v in d.vias:
        by_net[v.net]["via"].append(v)
    zones = defaultdict(set)
    for z in d.zones:
        for l in z.layers:
            zones[z.net].add(l)
    res = {}
    for net, g in by_net.items():
        pads, trs, vias = g["pads"], g["tr"], g["via"]
        if len(pads) < 2:
            continue
        nodes = [("p", i) for i in range(len(pads))] + [("t", i) for i in range(len(trs))] + \
                [("v", i) for i in range(len(vias))] + [("z", l) for l in zones.get(net, ())]
        parent = {n: n for n in nodes}

        def f(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a

        def u(a, b):
            parent[f(a)] = f(b)

        def pad_hit(p, x, y, layer):
            on = not p.layers or any(l in ("*.Cu", layer) for l in p.layers)
            return on and math.hypot(x - p.x, y - p.y) <= max(p.w, p.h) / 2 + 0.01

        for i, t in enumerate(trs):
            ends = ((t.x1, t.y1), (t.x2, t.y2))
            # same-net copper only, so a track that ends on OR runs over a pad/via connects to it
            for j, p in enumerate(pads):
                if any(pad_hit(p, x, y, t.layer) for x, y in ends) or (
                        pad_hit(p, p.x, p.y, t.layer) and
                        _seg_dist(p.x, p.y, t.x1, t.y1, t.x2, t.y2) <= max(p.w, p.h) / 2 + t.width / 2 + 0.01):
                    u(("t", i), ("p", j))
            for j, v in enumerate(vias):
                if _seg_dist(v.x, v.y, t.x1, t.y1, t.x2, t.y2) <= v.size / 2 + t.width / 2 + 0.01:
                    u(("t", i), ("v", j))
            for j in range(i + 1, len(trs)):
                s = trs[j]
                if s.layer != t.layer:
                    continue
                tol = max(t.width, s.width) / 2 + 0.01
                if any(_seg_dist(x, y, s.x1, s.y1, s.x2, s.y2) <= tol for x, y in ends) or \
                        any(_seg_dist(x, y, t.x1, t.y1, t.x2, t.y2) <= tol for x, y in ((s.x1, s.y1), (s.x2, s.y2))):
                    u(("t", i), ("t", j))
            if t.layer in zones.get(net, ()):
                u(("t", i), ("z", t.layer))
        for l in zones.get(net, ()):
            for j, p in enumerate(pads):
                if any(x in ("*.Cu", l) for x in p.layers):
                    u(("p", j), ("z", l))
            for j in range(len(vias)):
                u(("v", j), ("z", l))
        for j, v in enumerate(vias):
            for k, p in enumerate(pads):
                if math.hypot(v.x - p.x, v.y - p.y) <= max(p.w, p.h) / 2:
                    u(("v", j), ("p", k))
        roots = {f(("p", i)) for i in range(len(pads))}
        if len(roots) > 1:
            res[net] = len(roots)
    return res


def run(d, fab):
    from . import hv, extra
    out = hv.run(d) + extra.pcb_checks(d)
    kinds = {r: kind(c) for r, c in d.components.items()}
    if not d.outline:
        out.append(_f("P004", "error", "No board outline (Edge.Cuts) found",
                      "The fab cannot manufacture a board without an outline.",
                      "Draw a closed outline on Edge.Cuts (KiCad) / Board Shape (Altium) / Dimension layer (EAGLE)."))
    thin = defaultdict(set)
    for t in d.tracks:
        if 0 < t.width < fab["min_track"] - 1e-6:
            thin[t.width].add(t.net)
    for w, nets in thin.items():
        out.append(_f("P001", "error", f"Track width {w} mm below fab minimum {fab['min_track']} mm",
                      f"Nets: {', '.join(sorted(nets)[:15])}. The fab ({fab['name']}) cannot reliably etch this.",
                      f"Widen to >= {fab['min_track']} mm, or move to a fab profile/process that supports it.",
                      [], sorted(nets)))
    pw = defaultdict(lambda: 99.0)
    for t in d.tracks:
        if (is_power(t.net) or is_ground(t.net)) and t.width > 0:
            pw[t.net] = min(pw[t.net], t.width)
    narrow = {n: w for n, w in pw.items() if w < fab["power_min_track"] - 1e-6}
    if narrow:
        w1a = trace_width_ipc2221(1.0)[0]
        out.append(_f("P002", "warning", f"{len(narrow)} power/ground net(s) routed with thin tracks",
                      "; ".join(f"{n}: min {w} mm" for n, w in sorted(narrow.items())) +
                      f". IPC-2221: 1 A on 1 oz outer copper (10 C rise) needs ~{w1a:.2f} mm.",
                      "Size power tracks for the real current (`hwtool calc trace --current <A>`), "
                      "typ. >= 0.4-0.5 mm for 1 A, or use pours/planes.", [], sorted(narrow)))
    bad_drill = sorted({v.drill for v in d.vias if 0 < v.drill < fab["min_drill"] - 1e-6})
    if bad_drill:
        out.append(_f("P003", "error", f"Via drill {bad_drill} mm below fab minimum {fab['min_drill']} mm",
                      "Fab will reject the job or charge for an advanced process.",
                      f"Use >= {fab['min_drill']} mm drill (e.g. 0.3/0.6 mm via)."))
    ring = sorted({round((v.size - v.drill) / 2, 3) for v in d.vias if v.size and v.drill
                   and (v.size - v.drill) / 2 < fab["min_annular"] - 1e-6})
    if ring:
        out.append(_f("P003", "error", f"Via annular ring {ring} mm below {fab['min_annular']} mm",
                      "Drill wander will break out of the pad -> open circuits.",
                      f"Increase via diameter to drill + 2 x {fab['min_annular']} mm (e.g. 0.3 mm drill / 0.6 mm pad)."))
    if not any(is_ground(z.net) for z in d.zones):
        out.append(_f("P005", "warning", "No ground pour / plane",
                      "Without a continuous ground reference, return paths are long: more EMI, ground bounce and "
                      "signal-integrity problems.",
                      "2-layer: solid GND pour on the bottom layer (and stitch top GND with vias). 4-layer: "
                      "SIG/GND/PWR/SIG stackup with an unbroken GND plane on layer 2."))
    if d.pads and len(d.tracks) <= 20000:
        isl = _islands(d)
        if isl:
            items = sorted(isl.items(), key=lambda x: -x[1])
            out.append(_f("P006", "error", f"{len(isl)} net(s) not fully routed",
                          "; ".join(f"{n} ({k} islands)" for n, k in items[:25]) +
                          (" ..." if len(items) > 25 else "") + ". (Zone connectivity is approximated - confirm "
                                                                 "with the tool's DRC/unrouted count.)",
                          "Finish routing (ratsnest must be empty) and refill zones before generating Gerbers.",
                          [], [n for n, _ in items]))
    # Decoupling placement
    gnd_nets = {n for n in d.nets if is_ground(n)}
    ic_pads = defaultdict(list)
    for p in d.pads:
        if kinds.get(p.ref) == "ic":
            ic_pads[p.net].append(p)
    far = []
    for ref, c in d.components.items():
        if kinds.get(ref) != "capacitor" or c.x is None:
            continue
        nets = c.nets()
        rails = [n for n in nets if is_power(n)]
        if not rails or not (nets & gnd_nets):
            continue
        targets = [(p.x, p.y) for n in rails for p in ic_pads.get(n, [])]
        if not targets:
            targets = [(d.components[r].x, d.components[r].y) for n in rails for r in d.net_comps(n)
                       if kinds.get(r) == "ic" and d.components[r].x is not None]
        if not targets:
            continue
        dist = min(math.hypot(c.x - x, c.y - y) for x, y in targets)
        if dist > fab["decap_max_mm"]:
            far.append((ref, rails[0], dist))
    if far:
        out.append(_f("P007", "warning", f"{len(far)} decoupling capacitor(s) far from their IC supply pin",
                      "; ".join(f"{r} on {n}: {dd:.1f} mm" for r, n, dd in sorted(far, key=lambda x: -x[2])[:20]) +
                      f". Target <= {fab['decap_max_mm']} mm; loop inductance grows with distance and kills HF "
                      "decoupling.",
                      "Place each 100 nF directly at its VDD pin (same layer if possible), with a via to GND right at "
                      "the cap pad; route supply -> cap -> pin.", [r for r, _, _ in far]))
    # Crystal placement
    for ref, c in d.components.items():
        if kinds.get(ref) != "crystal" or c.x is None:
            continue
        sig = [n for n in c.nets() if not is_ground(n)]
        targets = [(p.x, p.y) for n in sig for p in ic_pads.get(n, [])]
        if targets:
            dist = min(math.hypot(c.x - x, c.y - y) for x, y in targets)
            if dist > fab["crystal_max_mm"]:
                out.append(_f("P008", "warning", f"Crystal {ref} is {dist:.1f} mm from the MCU oscillator pins",
                              "Long crystal traces pick up noise and add capacitance -> frequency error or no start.",
                              f"Place the crystal and its load caps within ~{fab['crystal_max_mm']:.0f} mm of the "
                              "OSC pins, keep traces short and symmetric, surround with GND, no signals underneath.",
                              [ref]))
    # Edge clearance
    if d.outline and d.pads:
        x0, y0, x1, y1 = d.outline
        near = set()
        for p in d.pads:
            if kinds.get(p.ref) in ("connector", "mechanical", "testpoint"):
                continue
            r = max(p.w, p.h) / 2
            m = min(p.x - r - x0, x1 - (p.x + r), p.y - r - y0, y1 - (p.y + r))
            if m < fab["edge_clearance"]:
                near.add(p.ref)
        if near:
            out.append(_f("P009", "warning", f"{len(near)} part(s) closer than {fab['edge_clearance']} mm to the board edge",
                          ", ".join(sorted(near)) + " (bounding-box approximation of the outline).",
                          "Move parts inward; keep >= 0.5 mm (>= 1 mm for MLCCs, which crack during depaneling) "
                          "from routed/V-scored edges.", sorted(near)))
    # Mechanical
    kset = set(kinds.values())
    if "mechanical" not in kset and not any(re.search(r"MountingHole|Hole", c.footprint, re.I)
                                            for c in d.components.values()):
        out.append(_f("P010", "info", "No mounting holes found",
                      "Board has no recognised mounting holes.", "Add M2.5/M3 mounting holes if the board will be "
                                                                 "fixed in an enclosure."))
    # USB pair length match
    usb = defaultdict(float)
    for t in d.tracks:
        if USB_D_RE.search(norm(t.net)):
            usb[t.net] += t.length
    if len(usb) == 2:
        (n1, l1), (n2, l2) = usb.items()
        if abs(l1 - l2) > 1.25:
            out.append(_f("P011", "warning", f"USB pair length mismatch {abs(l1 - l2):.2f} mm",
                          f"{n1}: {l1:.2f} mm, {n2}: {l2:.2f} mm.",
                          "Route D+/D- as a 90 ohm differential pair, length-matched within ~1.25 mm (FS) / "
                          "0.15 mm (HS), over unbroken GND.", [], [n1, n2]))
    if d.copper_layers == 2 and any(USB_D_RE.search(norm(n)) for n in d.nets):
        out.append(_f("P012", "info", "USB on a 2-layer 1.6 mm board",
                      "90 ohm differential on 1.6 mm 2-layer needs very wide traces; Full-Speed USB tolerates it, "
                      "High-Speed may not.",
                      "Use the fab's impedance calculator; consider 4-layer or 0.8-1.0 mm board for HS USB."))
    return out
