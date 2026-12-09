"""Autorouting with Freerouting: .kicad_pcb -> Specctra DSN -> Freerouting -> Specctra SES -> routed .kicad_pcb.

hwtool writes the DSN itself (no KiCad needed) and reads the SES back into a copy of the board. Freerouting
(https://github.com/freerouting/freerouting, GPL-3.0) is an external program: the `freerouting-cli` executable of a
release, or `freerouting.jar` with Java. It always runs with offline mode on (no telemetry, no network).

DSN conventions used here: unit um, Y axis up (KiCad's Y is negated), every component placed at 0,0 with its pins at
board coordinates in its own image, so pad rotations need no transform beyond the pad's own angle.
"""
from __future__ import annotations

import math
import os
import re
import shutil
import subprocess
import uuid
from pathlib import Path

from . import sexpr
from .classify import is_ground, is_power
from .sexpr import Q, find, findall, val

UM = 1000.0  # DSN units per mm (unit um)


def _num(v):
    return f"{v:.1f}".rstrip("0").rstrip(".") if abs(v - round(v)) > 1e-6 else str(int(round(v)))


def _q(s):
    """DSN string (string_quote is the double quote)."""
    s = str(s)
    return '"' + s.replace('"', "'") + '"' if re.search(r'[\s()"]', s) or not s else s


def copper_layer_names(pcb_root):
    layers = find(pcb_root, "layers") or []
    names = [str(l[1]) for l in layers[1:] if isinstance(l, list) and len(l) > 1 and str(l[1]).endswith(".Cu")]
    return names or ["F.Cu", "B.Cu"]


def _pad_layers(pad, copper):
    lyr = [str(x) for x in (pad.layers or ())]
    if pad.drill > 0 or "*.Cu" in lyr:
        return copper
    return [l for l in copper if l in lyr] or [copper[0]]


def _shape(pad, layer):
    """DSN shape of a pad, centred on the pin position (um, Y up)."""
    w, h = pad.w * UM, pad.h * UM
    # KiCad angles are counter-clockwise on screen (Y down); with the DSN Y axis pointing up the pad shape is its
    # local shape rotated counter-clockwise by the same angle
    a = math.radians(pad.rot or 0.0)
    if pad.shape == "circle" or (pad.shape == "oval" and abs(w - h) < 1):
        return f"(circle {layer} {_num(max(w, h))})"
    if pad.shape == "oval":
        width, half = min(w, h), (max(w, h) - min(w, h)) / 2
        dx, dy = (half, 0.0) if w >= h else (0.0, half)
        dx, dy = dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a)
        return f"(path {layer} {_num(width)} {_num(-dx)} {_num(-dy)} {_num(dx)} {_num(dy)})"
    rot = (pad.rot or 0.0) % 180
    if abs(rot) < 0.01 or abs(rot - 90) < 0.01:  # rect / roundrect / trapezoid / custom: bounding rectangle
        if abs(rot - 90) < 0.01:
            w, h = h, w
        return f"(rect {layer} {_num(-w / 2)} {_num(-h / 2)} {_num(w / 2)} {_num(h / 2)})"
    pts = []
    for x, y in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
        pts += [x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)]
    return f"(polygon {layer} 0 {' '.join(_num(p) for p in pts)})"


def rules_for(fab):
    """Track widths / clearance / via (mm) from a fab profile, with sensible floors."""
    track = max(0.25, fab.get("min_track", 0.15))
    power = max(0.5, fab.get("power_min_track", 0.3))
    clearance = max(0.2, fab.get("min_clearance", 0.15))
    drill = max(0.3, fab.get("min_drill", 0.3))
    via = round(drill + 2 * max(0.15, fab.get("min_annular", 0.13)), 3)
    return {"track": track, "power": power, "clearance": clearance, "via": via, "drill": drill}


def via_name(rules):
    return f"Via[0-1]_{int(round(rules['via'] * UM))}:{int(round(rules['drill'] * UM))}_um"


def export_dsn(pcb_path, fab, out_path=None):
    """Write <board>.dsn for Freerouting. -> (dsn path, summary dict)."""
    from .parsers import load
    pcb_path = Path(pcb_path)
    root = sexpr.parse(pcb_path.read_text(encoding="utf-8"))
    d = load(str(pcb_path))
    if not d.outline:
        raise SystemExit(f"{pcb_path}: no board outline (Edge.Cuts) - the router needs one")
    copper = copper_layer_names(root)
    r = rules_for(fab)
    vname = via_name(r)
    x0, y0, x1, y1 = d.outline
    out = ['(pcb ' + _q(pcb_path.stem),
           '  (parser (string_quote ") (space_in_quoted_tokens on) (host_cad "hwtool") (host_version "1"))',
           '  (resolution um 10)', '  (unit um)', '  (structure']
    for i, l in enumerate(copper):
        out.append(f'    (layer {l} (type signal) (property (index {i})))')
    out.append(f'    (boundary (path pcb 0 {_num(x0 * UM)} {_num(-y0 * UM)} {_num(x1 * UM)} {_num(-y0 * UM)} '
               f'{_num(x1 * UM)} {_num(-y1 * UM)} {_num(x0 * UM)} {_num(-y1 * UM)} {_num(x0 * UM)} {_num(-y0 * UM)}))')
    for z in d.zones:  # copper pours become planes (Freerouting connects their pads through the plane)
        if not z.net:
            continue
        for lyr in (l for l in z.layers if str(l) in copper):
            out.append(f'    (plane {_q(z.net)} (polygon {lyr} 0 {_num(x0 * UM)} {_num(-y0 * UM)} '
                       f'{_num(x1 * UM)} {_num(-y0 * UM)} {_num(x1 * UM)} {_num(-y1 * UM)} '
                       f'{_num(x0 * UM)} {_num(-y1 * UM)}))')
    out += [f'    (via {_q(vname)})',
            f'    (rule (width {_num(r["track"] * UM)}) (clearance {_num(r["clearance"] * UM)}))', '  )']

    # one image per component: pins at board coordinates, component placed at 0,0
    pads_by_ref, padstacks, pin_ids = {}, {}, {}
    for p in d.pads:
        pads_by_ref.setdefault(p.ref, []).append(p)
    images = []
    for ref in sorted(pads_by_ref):
        seen, pins = {}, []
        for p in pads_by_ref[ref]:
            if not p.num and p.drill > 0 and not p.net:
                continue  # unnumbered mechanical hole
            lyrs = _pad_layers(p, copper)
            shapes = " ".join(f"(shape {_shape(p, l)})" for l in lyrs)
            ps_name = padstacks.setdefault(shapes, f"Pad{len(padstacks)}")
            base = p.num or "~"
            n = seen.get(base, 0)
            seen[base] = n + 1
            pid = base if n == 0 else f"{base}@{n}"
            pin_ids.setdefault((ref, p.net), []).append(pid)
            pins.append(f'      (pin {ps_name} {_q(pid)} {_num(p.x * UM)} {_num(-p.y * UM)})')
        images.append((ref, pins))
    out.append('  (placement')
    for ref, _ in images:
        out.append(f'    (component {_q("IMG_" + ref)} (place {_q(ref)} 0 0 front 0))')
    out.append('  )')
    out.append('  (library')
    for ref, pins in images:
        out.append(f'    (image {_q("IMG_" + ref)}')
        out += pins
        out.append('    )')
    for shapes, name in padstacks.items():
        out.append(f'    (padstack {name} {shapes} (attach off))')
    via_shapes = " ".join(f"(shape (circle {l} {_num(r['via'] * UM)}))" for l in copper)
    out.append(f'    (padstack {_q(vname)} {via_shapes} (attach off))')
    out.append('  )')

    out.append('  (network')
    nets = sorted({p.net for p in d.pads if p.net})
    power_nets = [n for n in nets if is_power(n) or is_ground(n)]
    for n in nets:
        pins = [_q(f"{ref}-{pid}") for (ref, net), ids in sorted(pin_ids.items()) if net == n for pid in ids]
        out.append(f'    (net {_q(n)} (pins {" ".join(pins)}))')
    signal = [n for n in nets if n not in power_nets]
    out.append(f'    (class default {" ".join(_q(n) for n in signal)} (circuit (use_via {_q(vname)})) '
               f'(rule (width {_num(r["track"] * UM)}) (clearance {_num(r["clearance"] * UM)})))')
    if power_nets:
        out.append(f'    (class power {" ".join(_q(n) for n in power_nets)} (circuit (use_via {_q(vname)})) '
                   f'(rule (width {_num(r["power"] * UM)}) (clearance {_num(r["clearance"] * UM)})))')
    out.append('  )')

    out.append('  (wiring')  # keep tracks that are already on the board
    for t in d.tracks:
        if t.layer in copper and t.net:
            out.append(f'    (wire (path {t.layer} {_num(t.width * UM)} {_num(t.x1 * UM)} {_num(-t.y1 * UM)} '
                       f'{_num(t.x2 * UM)} {_num(-t.y2 * UM)}) (net {_q(t.net)}))')
    for v in d.vias:
        if v.net:
            out.append(f'    (via {_q(vname)} {_num(v.x * UM)} {_num(-v.y * UM)} (net {_q(v.net)}))')
    out += ['  )', ')']
    dsn = Path(out_path) if out_path else pcb_path.with_suffix(".dsn")
    dsn.write_text("\n".join(out) + "\n", encoding="utf-8")
    return dsn, {"components": len(images), "nets": len(nets), "pads": len(d.pads), "layers": copper,
                 "rules": r}


# ---- SES -> .kicad_pcb ----------------------------------------------------------------------------------------

def _to_mm(unit):
    return {"um": 0.001, "mm": 1.0, "mil": 0.0254, "inch": 25.4, "cm": 10.0}.get(str(unit).lower(), 0.001)


def read_ses(ses_path):
    """-> (wires [(net, layer, width_mm, [(x, y) mm, KiCad Y down])], vias [(net, x, y, size_mm, drill_mm)])."""
    root = sexpr.parse(Path(ses_path).read_text(encoding="utf-8"))
    routes = find(root, "routes")
    if routes is None:
        raise SystemExit(f"{ses_path}: no (routes ...) section - not a Freerouting session file")
    res = find(routes, "resolution")
    scale = _to_mm(res[1]) / float(res[2]) if res and len(res) > 2 else 0.001 / 10
    via_size = {}
    lib = find(routes, "library_out")
    for ps in findall(lib, "padstack") if lib else []:
        circ = [find(s, "circle") for s in findall(ps, "shape")]
        circ = [c for c in circ if c]
        if circ:
            via_size[str(ps[1])] = float(circ[0][2]) * scale
    wires, vias = [], []
    netout = find(routes, "network_out")
    for net in findall(netout, "net") if netout else []:
        name = str(net[1])
        for w in findall(net, "wire"):
            path = find(w, "path")
            if not path or len(path) < 7:
                continue
            nums = [float(v) for v in path[3:] if not isinstance(v, list)]
            pts = [(nums[i] * scale, -nums[i + 1] * scale) for i in range(0, len(nums) - 1, 2)]
            wires.append((name, str(path[1]), float(path[2]) * scale, pts))
        for v in findall(net, "via"):
            name_ = str(v[1])
            m = re.search(r"_(\d+):(\d+)_um", name_)
            size = via_size.get(name_) or (int(m.group(1)) / UM if m else 0.6)
            drill = int(m.group(2)) / UM if m else max(0.3, size / 2)
            vias.append((name, float(v[2]) * scale, -float(v[3]) * scale, size, drill))
    return wires, vias


def import_ses(pcb_path, ses_path, out_path):
    """Copy of the board with the SES routes: existing tracks / vias are replaced by the session's."""
    pcb_path = Path(pcb_path)
    root = sexpr.parse(pcb_path.read_text(encoding="utf-8"))
    codes = {str(n[2]): n[1] for n in findall(root, "net") if len(n) > 2}
    copper = copper_layer_names(root)
    wires, vias = read_ses(ses_path)
    kept = [c for c in root if not (isinstance(c, list) and c and c[0] in ("segment", "via", "arc"))]
    added_s = added_v = 0
    ns = uuid.uuid5(uuid.NAMESPACE_URL, f"hwtool-route/{pcb_path.name}")
    for net, layer, width, pts in wires:
        if net not in codes:
            continue
        for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
            if abs(xa - xb) < 1e-6 and abs(ya - yb) < 1e-6:
                continue
            kept.append(["segment", ["start", round(xa, 4), round(ya, 4)], ["end", round(xb, 4), round(yb, 4)],
                         ["width", round(width, 4)], ["layer", Q(layer)], ["net", codes[net]],
                         ["uuid", Q(str(uuid.uuid5(ns, f"s{added_s}")))]])
            added_s += 1
    for net, x, y, size, drill in vias:
        if net not in codes:
            continue
        kept.append(["via", ["at", round(x, 4), round(y, 4)], ["size", round(size, 4)], ["drill", round(drill, 4)],
                     ["layers", Q(copper[0]), Q(copper[-1])], ["net", codes[net]],
                     ["uuid", Q(str(uuid.uuid5(ns, f"v{added_v}")))]])
        added_v += 1
    Path(out_path).write_text(sexpr.dumps(kept) + "\n", encoding="utf-8")
    return {"segments": added_s, "vias": added_v}


# ---- running Freerouting ----------------------------------------------------------------------------------------

def find_freerouting(explicit=None):
    """-> command prefix list, or None. HWTOOL_FREEROUTING may name the freerouting(-cli) executable or the .jar."""
    cand = explicit or os.environ.get("HWTOOL_FREEROUTING")
    if not cand:
        for name in ("freerouting-cli", "freerouting"):
            if shutil.which(name):
                cand = shutil.which(name)
                break
    if not cand:
        return None
    if str(cand).lower().endswith(".jar"):
        java = shutil.which("java")
        if not java:
            raise SystemExit(f"{cand} needs Java (https://adoptium.net); or use the freerouting-cli executable")
        return [java, "-jar", str(cand)]
    if not Path(cand).exists() and not shutil.which(str(cand)):
        raise SystemExit(f"Freerouting not found at {cand}")
    return [str(cand)]


def freerouting_args(dsn, ses, pcb=None, passes=100, min_track_mm=None):
    design = f"{dsn}+{pcb}" if pcb else str(dsn)
    args = ["-de", design, "-do", str(ses), "--gui.enabled=false",
            f"--router.autorouter.max_passes={int(passes)}",
            "--feature_flags.offline_mode=true",              # no telemetry, no update check, no network
            "--usage_and_diagnostic_data.basic_telemetry=false"]
    if min_track_mm:   # never neck a trace below the fab's minimum track width
        args.append(f"--router.neck_width_um={int(math.ceil(min_track_mm * 1000))}")
    return args


def run(pcb_path, fab, out_path=None, passes=100, freerouting=None, timeout=1800):
    """Export, route, import. -> dict with paths and counts. Raises SystemExit when Freerouting is missing."""
    pcb_path = Path(pcb_path)
    cmd = find_freerouting(freerouting)
    dsn, summary = export_dsn(pcb_path, fab)
    if cmd is None:
        raise SystemExit(
            f"Wrote {dsn.name} ({summary['nets']} nets). Freerouting was not found: install it "
            "(https://github.com/freerouting/freerouting/releases: freerouting-cli, or the .jar with Java) and set "
            "HWTOOL_FREEROUTING to its path, or open the .dsn in Freerouting yourself and then run "
            f"`hwtool route {pcb_path.name} --import {dsn.with_suffix('.ses').name}`.")
    ses = dsn.with_suffix(".ses")
    if ses.exists():
        ses.unlink()
    proc = subprocess.run(cmd + freerouting_args(dsn, ses, pcb_path, passes, fab.get("min_track")),
                          capture_output=True, text=True,
                          timeout=timeout)
    if not ses.exists():
        tail = "\n".join((proc.stdout + proc.stderr).strip().splitlines()[-15:])
        raise SystemExit(f"Freerouting did not write {ses.name} (exit {proc.returncode}):\n{tail}")
    out = Path(out_path) if out_path else pcb_path.with_name(pcb_path.stem + "_routed.kicad_pcb")
    counts = import_ses(pcb_path, ses, out)
    return {"dsn": dsn, "ses": ses, "board": out, **counts, **summary}
