"""Write an initial KiCad board (.kicad_pcb) from a Design.

* real footprints (official KiCad library) with every pad assigned its net -> ratsnest shows all connections
* automatic block placement: each IC/relay/module is an anchor; passives and connectors join the anchor they share
  the most signal nets with (decoupling caps join the IC on their rail); blocks are packed onto the board
* board outline, GND pour on both layers (press B in Pcbnew to fill), footprints linked to schematic symbols
Routing is NOT done: route by hand following layout_plan.md, or autoroute non-critical nets with Freerouting.
"""
import math
import uuid
from collections import defaultdict

from .. import sexpr
from ..sexpr import Q, find, findall
from ..classify import kind, is_ground, is_power, parse_value, prefix
from .footprints import load_footprint
from .kicad_sch import NS
from .spec import natural_key
import re

REG_HINT = r"1117|AP21|AP63|LDO|REG|XC62|MCP17|LM78|LM317|TPS|MP1584|LMR|BUCK"

GAP = 1.0  # mm between courtyards
LAYERS = [(0, "F.Cu", "signal"), (31, "B.Cu", "signal"), (32, "B.Adhes", "user", "B.Adhesive"),
          (33, "F.Adhes", "user", "F.Adhesive"), (34, "B.Paste", "user"), (35, "F.Paste", "user"),
          (36, "B.SilkS", "user", "B.Silkscreen"), (37, "F.SilkS", "user", "F.Silkscreen"), (38, "B.Mask", "user"),
          (39, "F.Mask", "user"), (40, "Dwgs.User", "user", "User.Drawings"), (41, "Cmts.User", "user", "User.Comments"),
          (42, "Eco1.User", "user", "User.Eco1"), (43, "Eco2.User", "user", "User.Eco2"), (44, "Edge.Cuts", "user"),
          (45, "Margin", "user"), (46, "B.CrtYd", "user", "B.Courtyard"), (47, "F.CrtYd", "user", "F.Courtyard"),
          (48, "B.Fab", "user"), (49, "F.Fab", "user")]


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def _fab_bbox(fp):
    xs, ys = [], []
    for g in fp[1:]:
        if isinstance(g, list) and g[0] in ("fp_line", "fp_rect") and sexpr.val(g, "layer") == "F.Fab":
            for k in ("start", "end"):
                c = find(g, k)
                if c:
                    xs.append(_f(c[1])), ys.append(_f(c[2]))
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


RF_RE = re.compile(r"RF_Module|WROOM|WROVER|ESP32-C|ESP32-S|NRF52|RFM|SX12|LORA", re.I)


def _bbox(fp):
    xs, ys = [], []
    for g in fp[1:]:
        if not isinstance(g, list) or g[0] not in ("fp_line", "fp_rect", "fp_poly", "fp_circle", "fp_arc"):
            continue
        if sexpr.val(g, "layer") != "F.CrtYd":
            continue
        if g[0] == "fp_circle" and find(g, "center") and find(g, "end"):
            (cx, cy), (ex, ey) = [(_f(find(g, k)[1]), _f(find(g, k)[2])) for k in ("center", "end")]
            r = math.hypot(ex - cx, ey - cy)
            xs += [cx - r, cx + r]
            ys += [cy - r, cy + r]
            continue
        for k in ("start", "end", "mid", "center"):
            c = find(g, k)
            if c:
                xs.append(_f(c[1])), ys.append(_f(c[2]))
        pts = find(g, "pts")
        for p in findall(pts, "xy") if pts else []:
            xs.append(_f(p[1])), ys.append(_f(p[2]))
    if not xs:
        for p in findall(fp, "pad"):
            at, sz = find(p, "at"), find(p, "size") or ["s", 1, 1]
            r = max(_f(sz[1]), _f(sz[2])) / 2 + 0.25
            xs += [_f(at[1]) - r, _f(at[1]) + r]
            ys += [_f(at[2]) - r, _f(at[2]) + r]
    if not xs:
        return (-1, -1, 1, 1)
    return (min(xs), min(ys), max(xs), max(ys))


def _placeholder(c):
    """Simple SMD footprint when the real one can't be found (pads in two columns)."""
    pins = sorted(c.pins, key=natural_key)
    n = max(len(pins), 1)
    rows = math.ceil(n / 2)
    fp = ["footprint", Q("hwtool:Placeholder"), ["layer", Q("F.Cu")]]
    for i, num in enumerate(pins):
        col, row = (0, i) if i < rows else (1, rows - 1 - (i - rows))
        fp.append(["pad", Q(num), "smd", "rect", ["at", -2.5 if col == 0 else 2.5, (row - (rows - 1) / 2) * 1.27],
                   ["size", 1.5, 0.8], ["layers", Q("F.Cu"), Q("F.Paste"), Q("F.Mask")]])
    h = rows * 1.27 / 2 + 0.6
    fp.append(["fp_rect", ["start", -3.5, -h], ["end", 3.5, h], ["stroke", ["width", 0.05], ["type", "default"]],
               ["fill", "none"], ["layer", Q("F.CrtYd")]])
    fp.append(["property", Q("Reference"), Q("REF**"), ["at", 0, -h - 1], ["layer", Q("F.SilkS")],
               ["effects", ["font", ["size", 1, 1], ["thickness", 0.15]]]])
    fp.append(["property", Q("Value"), Q(""), ["at", 0, h + 1], ["layer", Q("F.Fab")],
               ["effects", ["font", ["size", 1, 1], ["thickness", 0.15]]]])
    return fp


def _anchor(c, k):
    return k in ("ic", "crystal") or prefix(c.ref) in ("K", "RL", "RLY", "U", "IC", "M", "MOD")


def _groups(d, kinds):
    gnd = {n for n in d.nets if is_ground(n)}
    sig_nets = {r: {n for n in d.comp_nets(r) if n not in gnd and not is_power(n)} for r in d.components}
    pwr_nets = {r: {n for n in d.comp_nets(r) if is_power(n)} for r in d.components}
    ics = [r for r in d.components if kinds[r] == "ic"]

    def crystal_of_ic(r):  # a crystal wired to an IC's oscillator pins belongs next to that IC, not in its own block
        return kinds[r] == "crystal" and any(sig_nets[r] & sig_nets[i] for i in ics)

    anchors = [r for r, c in d.components.items() if _anchor(c, kinds[r]) and not crystal_of_ic(r)]
    groups = {a: [a] for a in anchors}
    rest = [r for r in d.components if r not in groups]

    def assign(pass_caps):
        for r in list(rest):
            score = defaultdict(int)
            for a, members in groups.items():
                for m in members:
                    score[a] += len(sig_nets[r] & sig_nets[m]) * 3
            if pass_caps and not any(score.values()) and kinds[r] == "capacitor":
                for a in groups:
                    rails = pwr_nets[r] & pwr_nets[a]
                    if kinds[a] == "ic" and rails:
                        # decoupling: one cap per supply pin, so the IC with the most still-uncovered supply pins on
                        # this rail gets it; the regulator feeding the rail comes after the load ICs
                        pins = sum(1 for p in d.components[a].pins.values() if p.net in rails)
                        have = sum(1 for m in groups[a] if kinds[m] == "capacitor" and pwr_nets[m] & rails)
                        reg = bool(re.search(REG_HINT, d.components[a].value, re.I))
                        score[a] += 1 + max(0, pins - have) * (1 if reg else 4)
            if any(score.values()):
                best = max(score, key=lambda a: (score[a], -len(groups[a])))
                groups[best].append(r)
                rest.remove(r)

    assign(False)
    assign(False)  # second pass lets parts chain through already-assigned parts
    for r in [r for r in rest if kinds[r] == "connector"]:  # unattached connectors anchor their own block
        groups[r] = [r]
        rest.remove(r)
    assign(True)
    assign(True)
    for r in rest:  # leftovers become their own blocks
        groups[r] = [r]
    return groups


def _ring_place(abox, supply_pads, caps, gap=0.2, forbid=""):
    """Decoupling caps around an IC, each beside a supply pad on its rail (one cap per pad while pads last).

    abox: IC courtyard box; supply_pads: [(x, y, net)] in IC footprint coordinates; caps: [(ref, w, h, rails)],
    most important first. -> {ref: (cx, cy)} cap centres in IC footprint coordinates."""
    ax0, ay0, ax1, ay1 = abox
    rects = [abox]
    used, out = defaultdict(int), {}

    def free(r):
        return all(r[2] <= o[0] or r[0] >= o[2] or r[3] <= o[1] or r[1] >= o[3] for o in rects)

    for ref, w, h, rails in caps:
        pads = [p for p in supply_pads if p[2] in rails]
        if not pads:
            continue
        px, py, _ = min(pads, key=lambda p: used[p])  # least-used supply pad on this rail
        used[(px, py, _)] += 1
        edge = min(e for e in ((px - ax0, "L"), (ax1 - px, "R"), (py - ay0, "T"), (ay1 - py, "B"))
                   if e[1] not in forbid)[1]
        step = (h if edge in "LR" else w) + 0.15
        done = False
        for ring in range(3):
            out_off = ring * ((w if edge in "LR" else h) + gap)
            for k in range(25):
                slide = step * ((k + 1) // 2) * (1 if k % 2 else -1)
                if edge == "L":
                    cx, cy = ax0 - gap - w / 2 - out_off, py + slide
                elif edge == "R":
                    cx, cy = ax1 + gap + w / 2 + out_off, py + slide
                elif edge == "T":
                    cx, cy = px + slide, ay0 - gap - h / 2 - out_off
                else:
                    cx, cy = px + slide, ay1 + gap + h / 2 + out_off
                r = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
                if free(r):
                    rects.append(r)
                    out[ref] = (cx, cy)
                    done = True
                    break
            if done:
                break
    return out


def _pack(items, max_w, gap=GAP):
    """Shelf packing. items: [(key, w, h)] -> {key: (x, y)} top-left positions, total (w, h)."""
    pos, x, y, row_h, used_w = {}, 0.0, 0.0, 0.0, 0.0
    for key, w, h in items:
        if x > 0 and x + w > max_w:
            x, y, row_h = 0.0, y + row_h + gap, 0.0
        pos[key] = (x, y)
        x += w + gap
        row_h = max(row_h, h)
        used_w = max(used_w, x - gap)
    return pos, used_w, y + row_h


def hv_layout(d):
    """(HV part refs, required spacing mm) from d.hv_nets (hwtool.json / spec "hv_nets")."""
    hv = getattr(d, "hv_nets", {}) or {}
    if not hv:
        return set(), 0.0
    from ..checks.hv import iec_required, ipc_functional
    need = 0.0
    for spec in hv.values():
        v, ins = spec.get("v", 0), spec.get("insulation", "functional")
        need = max(need, ipc_functional(v * 1.4143) if ins == "functional" else iec_required(v, ins),
                   ipc_functional(2 * v * 1.4143))
    refs = {r for r, c in d.components.items() if any(p.net in hv for p in c.pins.values())}
    return refs, need


def write_kicad_pcb(d, path, extra_dirs=(), download=True, board_w=None):
    proj = d.name

    def U(*k):
        return str(uuid.uuid5(NS, proj + "|" + "|".join(map(str, k))))

    kinds = {r: kind(c) for r, c in d.components.items()}
    from .kicad_sch import symbol_paths
    try:
        sym_paths = symbol_paths(d)
    except Exception:  # noqa: BLE001 - a board without schematic links is still useful
        sym_paths = {}
    report = {"downloaded_or_found": 0, "placeholders": [], "pin_mismatch": {}}
    fps, boxes, rf_body = {}, {}, {}
    for ref, c in d.components.items():
        tree, src = (load_footprint(c.footprint, extra_dirs, download) if c.footprint else (None, "no footprint"))
        if tree is None:
            report["placeholders"].append(f"{ref} ({c.footprint or '-'}): {src}")
            tree = _placeholder(c)
        else:
            report["downloaded_or_found"] += 1
        pads = {str(p[1]) for p in findall(tree, "pad")}
        missing = sorted((n for n in c.pins if n not in pads), key=natural_key)
        if missing:
            report["pin_mismatch"][ref] = missing
        fps[ref] = tree
        boxes[ref] = _bbox(tree)
        body = _fab_bbox(tree) if RF_RE.search(f"{c.footprint} {c.value}") else None
        if body and body[1] > boxes[ref][1]:
            # the library courtyard includes the antenna keep-out beyond the module: the module body goes to the
            # board edge instead (antenna at the edge, keep-out outside the board) - Espressif layout guideline
            rf_body[ref] = body
            boxes[ref] = (boxes[ref][0], body[1], boxes[ref][2], boxes[ref][3])

    # ---- placement
    groups = _groups(d, kinds)
    hv_refs, hv_gap = hv_layout(d)
    if hv_refs:  # parts with HV pads form their own blocks; their low-voltage helpers stay in the LV area
        for a in list(groups):
            members = groups[a]
            hvm = [m for m in members if m in hv_refs]
            lvm = [m for m in members if m not in hv_refs]
            if hvm and lvm:
                groups[a] = hvm if a in hv_refs else lvm
                rest_ = lvm if a in hv_refs else hvm
                groups[rest_[0]] = rest_
    blocks = []
    for a, members in groups.items():
        members = [a] + sorted((m for m in members if m != a), key=lambda m: (
            {"crystal": 0, "capacitor": 1}.get(kinds[m], 2), -(boxes[m][2] - boxes[m][0]) * (boxes[m][3] - boxes[m][1])))
        ax0, ay0, ax1, ay1 = boxes[a]
        ring = {}
        if kinds[a] == "ic":  # decoupling caps go around the IC, each at a supply pin of its rail
            gnd = {n for n in d.nets if is_ground(n)}
            comp = d.components[a]
            supply = []
            for pad in findall(fps[a], "pad"):
                pin, at = comp.pins.get(str(pad[1])), find(pad, "at")
                if pin is not None and at and pin.net and is_power(pin.net) and pin.net not in gnd:
                    supply.append((_f(at[1]), _f(at[2]), pin.net))
            caps = []
            for m in members[1:]:
                nets = set(d.comp_nets(m))
                rails = nets & {p[2] for p in supply}
                if kinds[m] == "capacitor" and rails and nets & gnd:
                    caps.append((m, boxes[m][2] - boxes[m][0], boxes[m][3] - boxes[m][1], rails))
            # small caps (high-frequency decoupling) get the closest spots
            caps.sort(key=lambda t: parse_value(d.components[t[0]].value) or 1.0)
            # RF modules: nothing on the top edge, which goes to the board edge with the antenna
            ring = _ring_place(boxes[a], supply, caps, forbid="T" if a in rf_body or RF_RE.search(
                f"{comp.footprint} {comp.value}") else "")
        xs = [ax0, ax1] + [cx + s_ * (boxes[m][2] - boxes[m][0]) / 2 for m, (cx, cy) in ring.items() for s_ in (-1, 1)]
        ys = [ay0, ay1] + [cy + s_ * (boxes[m][3] - boxes[m][1]) / 2 for m, (cx, cy) in ring.items() for s_ in (-1, 1)]
        rx0, ry0, rw, rh = min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
        items = [(m, boxes[m][2] - boxes[m][0], boxes[m][3] - boxes[m][1]) for m in members[1:] if m not in ring]
        # other support parts go in rows directly below (crystal first, then remaining caps = closest)
        sub, sw, sh = _pack(items, max(rw, 20.0)) if items else ({}, 0.0, 0.0)
        off = max(0.0, (sw - rw) / 2)
        local = {a: (off + ax0 - rx0, ay0 - ry0)}
        for m, (cx, cy) in ring.items():
            local[m] = (off + cx - (boxes[m][2] - boxes[m][0]) / 2 - rx0, cy - (boxes[m][3] - boxes[m][1]) / 2 - ry0)
        for m, (lx, ly) in sub.items():
            local[m] = (lx, rh + GAP + ly)
        blocks.append((a, local, max(rw, sw), rh + (GAP + sh if items else 0.0)))

    def block_rank(b):
        a = b[0]
        k, p = kinds[a], prefix(a)
        if a in hv_refs:
            return (5, natural_key(a))  # HV area: last rows, kept apart by the creepage distance
        has_conn = any(kinds[m] == "connector" for m in b[1])
        if c_is_rf(a):
            return (-1, natural_key(a))  # RF modules first row: antenna at the board edge
        if p in ("K", "RL", "RLY"):
            return (3, natural_key(a))  # relays + contact terminals: bottom (keep mains away from logic)
        if k == "connector" or has_conn and k != "ic":
            return (0, natural_key(a))
        return (1 if k == "ic" else 2, natural_key(a))

    def c_is_rf(a):
        c = d.components[a]
        return bool(re.search(r"RF_Module|WROOM|WROVER|ESP32-C|ESP32-S|NRF52|RFM|SX12|LORA", c.footprint + c.value, re.I))

    blocks.sort(key=block_rank)
    area = sum(bw * bh for _, _, bw, bh in blocks)
    W = board_w or max(50.0, math.sqrt(area * 2.2) * 1.15)
    rows, cur = [], []
    last_rank = None
    for b in blocks:
        r = block_rank(b)[0]
        if last_rank is not None and ((r == 3) != (last_rank == 3) or (r == 5) != (last_rank == 5)) and cur:
            rows.append(cur)  # relay section / HV area start on a fresh row
            cur = []
        cur.append(b)
        last_rank = r
    if cur:
        rows.append(cur)
    origin_x, origin_y, margin = 100.0, 60.0, 4.0
    placed = {}
    y = origin_y + margin
    max_x = origin_x
    hv_y = None
    for row in rows:
        is_hv = bool(hv_refs) and row[0][0] in hv_refs
        if is_hv and hv_y is None:
            y += max(0.0, hv_gap + 2.0 - GAP * 3)  # LV-to-HV creepage + 2 mm margin
            hv_y = y - (hv_gap + 2.0) / 2
        pos, used_w, used_h = _pack([(b[0], b[2], b[3]) for b in row], W, max(GAP, hv_gap + 1.0) if is_hv else GAP)
        heights = defaultdict(float)
        for b in row:
            bx, by = pos[b[0]]
            for m, (lx, ly) in b[1].items():
                x0, y0, _, _ = boxes[m]
                placed[m] = (round(origin_x + margin + bx + lx - x0, 2), round(y + by + ly - y0, 2))
            max_x = max(max_x, origin_x + margin + bx + b[2])
        y += used_h + GAP * 3
    for ref, body in rf_body.items():  # body flush with the top board edge (first-row modules only)
        if ref in placed and abs(placed[ref][1] + body[1] - (origin_y + margin)) < 0.05:
            placed[ref] = (placed[ref][0], round(placed[ref][1] - margin, 2))
    bx0, by0 = origin_x, origin_y
    bx1, by1 = max_x + margin, y - GAP * 3 + margin

    # ---- nets
    net_names = sorted(d.nets)
    code = {n: i + 1 for i, n in enumerate(net_names)}

    out = [["version", "20240108"], ["generator", Q("hwtool")], ["generator_version", Q("8.0")],
           ["general", ["thickness", 1.6], ["legacy_teardrops", "no"]], ["paper", Q("A3")],
           ["layers"] + [[str(l[0]), Q(l[1]), l[2]] + ([Q(l[3])] if len(l) > 3 else []) for l in LAYERS],
           ["setup", ["pad_to_mask_clearance", 0], ["allow_soldermask_bridges_in_footprints", "no"]],
           ["net", 0, Q("")]]
    out += [["net", code[n], Q(n)] for n in net_names]
    for ref in sorted(d.components, key=natural_key):
        c, tree = d.components[ref], fps[ref]
        x, yy = placed[ref]
        fp = ["footprint", Q(c.footprint or "hwtool:Placeholder"), ["layer", Q("F.Cu")], ["uuid", Q(U("fp", ref))],
              ["at", x, yy]]
        for child in tree[2:]:
            if not isinstance(child, list) or child[0] in ("version", "generator", "generator_version", "layer",
                                                            "tedit", "uuid", "tstamp", "at"):
                continue
            child = [list(x_) if isinstance(x_, list) else x_ for x_ in child]
            if child[0] == "property" and len(child) > 2:
                if child[1] == "Reference":
                    child[2] = Q(ref)
                elif child[1] == "Value":
                    child[2] = Q(c.value)
            if child[0] == "fp_text" and len(child) > 2:
                if child[1] == "reference":
                    child[2] = Q(ref)
                elif child[1] == "value":
                    child[2] = Q(c.value)
            if child[0] == "pad":
                num = str(child[1])
                child = [g for g in child if not (isinstance(g, list) and g[0] in ("net", "pinfunction", "pintype"))]
                p = c.pins.get(num)
                if p is not None and p.net:
                    child += [["net", code[p.net], Q(p.net)], ["pinfunction", Q(p.name or num)],
                              ["pintype", Q((p.type or "passive").split("+")[0])]]
                child.append(["uuid", Q(U("pad", ref, num, len(fp)))])
            fp.append(child)
        fp.insert(5, ["property", Q("Footprint"), Q(c.footprint), ["at", 0, 0, 0], ["layer", Q("F.Fab")], ["hide", "yes"],
                      ["effects", ["font", ["size", 1, 1], ["thickness", 0.15]]]])
        for key, label in (("lcsc", "LCSC"), ("mpn", "MPN")):
            v = c.props.get(key) or (c.mpn if key == "mpn" else "")
            if v:
                fp.insert(6, ["property", Q(label), Q(v), ["at", 0, 0, 0], ["layer", Q("F.Fab")], ["hide", "yes"],
                              ["effects", ["font", ["size", 1, 1], ["thickness", 0.15]]]])
        spath, sname, sfile = sym_paths.get(ref, ("/" + U("sym", ref), "Root", f"{proj}.kicad_sch"))
        fp.append(["path", Q(spath)])
        fp.append(["sheetname", Q(sname)])
        fp.append(["sheetfile", Q(sfile)])
        out.append(fp)
    out.append(["gr_rect", ["start", bx0, by0], ["end", round(bx1, 2), round(by1, 2)],
                ["stroke", ["width", 0.1], ["type", "default"]], ["fill", "none"], ["layer", Q("Edge.Cuts")],
                ["uuid", Q(U("edge"))]])
    out.append(["gr_text", Q(f"{proj} - hwtool initial placement, NOT ROUTED"), ["at", bx0, by0 - 3, 0],
                ["layer", Q("Cmts.User")], ["uuid", Q(U("note"))],
                ["effects", ["font", ["size", 1.5, 1.5], ["thickness", 0.2]], ["justify", "left"]]])
    if hv_y is not None:
        out.append(["gr_line", ["start", bx0, round(hv_y, 2)], ["end", round(bx1, 2), round(hv_y, 2)],
                    ["stroke", ["width", 0.3], ["type", "dash"]], ["layer", Q("Cmts.User")], ["uuid", Q(U("hvline"))]])
        out.append(["gr_text", Q(f"HV AREA BELOW - keep >= {hv_gap:.1f} mm creepage/clearance to LV copper"),
                    ["at", bx0 + 2, round(hv_y - 1.5, 2), 0], ["layer", Q("Cmts.User")], ["uuid", Q(U("hvtext"))],
                    ["effects", ["font", ["size", 1.2, 1.2], ["thickness", 0.15]], ["justify", "left"]]])
        report["hv"] = {"parts": sorted(hv_refs, key=natural_key), "spacing_mm": round(hv_gap, 2)}
    gnd = next((n for n in net_names if n.upper() == "GND"), next((n for n in net_names if is_ground(n)), None))
    if gnd:
        zy1 = round(hv_y - hv_gap / 2, 2) if hv_y is not None else round(by1, 2)  # pour stops before the HV area
        pts = ["pts", ["xy", bx0, by0], ["xy", round(bx1, 2), by0], ["xy", round(bx1, 2), zy1],
               ["xy", bx0, zy1]]
        out.append(["zone", ["net", code[gnd]], ["net_name", Q(gnd)], ["layers", Q("F.Cu"), Q("B.Cu")],
                    ["uuid", Q(U("zone", gnd))], ["hatch", "edge", 0.5], ["connect_pads", ["clearance", 0.3]],
                    ["min_thickness", 0.25], ["filled_areas_thickness", "no"],
                    ["fill", ["thermal_gap", 0.5], ["thermal_bridge_width", 0.5]], ["polygon", pts]])
    for ref, body in rf_body.items():  # no copper under the antenna (rule area on all copper layers)
        pads_y = [_f(find(pd, "at")[2]) for pd in findall(fps[ref], "pad")]
        if not pads_y or ref not in placed:
            continue
        x, yy = placed[ref]
        ax0, ax1 = round(x + body[0], 2), round(x + body[2], 2)
        ay0, ay1 = round(yy + body[1], 2), round(yy + min(pads_y) - 1.0, 2)
        if ay1 - ay0 < 2:
            continue
        out.append(["zone", ["net", 0], ["net_name", Q("")], ["layers", Q("F.Cu"), Q("B.Cu")],
                    ["uuid", Q(U("antenna", ref))], ["name", Q(f"{ref} antenna keep-out")], ["hatch", "edge", 0.5],
                    ["connect_pads", ["clearance", 0]], ["min_thickness", 0.25], ["filled_areas_thickness", "no"],
                    ["keepout", ["tracks", "not_allowed"], ["vias", "not_allowed"], ["pads", "not_allowed"],
                     ["copperpour", "not_allowed"], ["footprints", "allowed"]],
                    ["fill", ["thermal_gap", 0.5], ["thermal_bridge_width", 0.5]],
                    ["polygon", ["pts", ["xy", ax0, ay0], ["xy", ax1, ay0], ["xy", ax1, ay1], ["xy", ax0, ay1]]]])
        report.setdefault("antenna", []).append(ref)
    text = sexpr.dumps(["kicad_pcb"] + out) + "\n"
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    report["board_mm"] = (round(bx1 - bx0, 1), round(by1 - by0, 1))
    report["blocks"] = {a: m for a, m in groups.items()}
    return report
