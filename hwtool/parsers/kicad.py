"""KiCad readers: netlist (.net), schematic (.kicad_sch), board (.kicad_pcb)."""
import glob
import math
import os
import re
import shutil
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

from .. import sexpr
from ..sexpr import find, findall, val
from ..model import Design, Track, Via, Pad, Zone

_MPN_KEYS = ("MPN", "Manufacturer Part Number", "MFR_PN", "Mfr. Part #", "PartNumber", "Part Number", "LCSC")


def _fl(x, d=0.0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return d


# ----------------------------------------------------------------- netlist
def load_kicad_net(path, text=None):
    root = sexpr.parse(text if text is not None else Path(path).read_text(encoding="utf-8", errors="replace"))
    d = Design(name=Path(path).stem, source=str(path), fmt="kicad_net", has_connectivity=True)
    comps = find(root, "components") or []
    for c in findall(comps, "comp"):
        ref = val(c, "ref", "?")
        if ref in d.components:
            d.duplicate_refs.append(ref)
        comp = d.comp(ref)
        comp.value = val(c, "value", "") or ""
        comp.footprint = val(c, "footprint", "") or ""
        comp.description = val(c, "description", "") or ""
        fields = find(c, "fields")
        for f in findall(fields, "field") if fields else []:
            name = val(f, "name", "")
            text_v = f[-1] if isinstance(f[-1], str) and len(f) > 2 else ""
            comp.props[name] = text_v
            if name in _MPN_KEYS and text_v and not comp.mpn:
                comp.mpn = text_v
        for prop in findall(c, "property"):
            if val(prop, "name") == "dnp":
                comp.dnp = True
    nets = find(root, "nets") or []
    for n in findall(nets, "net"):
        name = val(n, "name", "")
        for node in findall(n, "node"):
            d.connect(name, val(node, "ref", "?"), val(node, "pin", "?"), val(node, "pinfunction", "") or "",
                      val(node, "pintype", "") or "")
    return d


# ----------------------------------------------------------------- schematic
def find_kicad_cli():
    exe = shutil.which("kicad-cli")
    if exe:
        return exe
    for pat in (r"C:\Program Files\KiCad\*\bin\kicad-cli.exe", "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli",
                "/usr/bin/kicad-cli", "/usr/local/bin/kicad-cli"):
        hits = sorted(glob.glob(pat))
        if hits:
            return hits[-1]
    return None


def load_kicad_sch(path, use_cli=True):
    cli = find_kicad_cli() if use_cli else None
    if cli:
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "netlist.net")
            r = subprocess.run([cli, "sch", "export", "netlist", "--format", "kicadsexpr", "-o", out, str(path)],
                               capture_output=True, text=True)
            if r.returncode == 0 and os.path.exists(out):
                d = load_kicad_net(out)
                d.source, d.fmt, d.name = str(path), "kicad_sch (netlist via kicad-cli)", Path(path).stem
                return d
    return _native_sch(path)


def _xf(px, py, X, Y, rot, mirror):
    x, y = px, -py  # library is Y-up, schematic is Y-down
    if mirror == "x":
        y = -y
    elif mirror == "y":
        x = -x
    a = math.radians(rot)
    return X + x * math.cos(a) + y * math.sin(a), Y - x * math.sin(a) + y * math.cos(a)


def _key(x, y):
    return (round(x * 100), round(y * 100))


def _on_seg(p, a, b, eps=2):
    (px, py), (ax, ay), (bx, by) = p, a, b
    if not (min(ax, bx) - eps <= px <= max(ax, bx) + eps and min(ay, by) - eps <= py <= max(ay, by) + eps):
        return False
    cross = (bx - ax) * (py - ay) - (by - ay) * (px - ax)
    length = math.hypot(bx - ax, by - ay) or 1
    return abs(cross) / length <= eps


class _UF:
    def __init__(self):
        self.p = {}

    def find(self, a):
        self.p.setdefault(a, a)
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]
            a = self.p[a]
        return a

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[ra] = rb


def _native_sch(path):
    """Rebuild connectivity from the drawing, following hierarchical sub-sheets. Power symbols and global labels
    connect across sheets, local labels within their sheet, hierarchical labels to the parent's sheet pins."""
    path = Path(path)
    d = Design(name=path.stem, source=str(path), fmt="kicad_sch (native parser)", has_connectivity=True)
    uf = _UF()
    names = defaultdict(list)       # union-find node -> [(priority, name)]
    pin_nodes = []                  # ((ref, num, name, type), node, no_connect)
    queue, seen = [(path, 0, None)], {}
    while queue:
        f, sid, parent = queue.pop(0)
        if not f.exists():
            d.notes.append(f"Sub-sheet {f.name} not found: its connectivity is missing.")
            continue
        subs = _sheet_conn(f, sid, uf, names, pin_nodes, d, parent)
        for sub_file, sub_pins in subs:
            key = sub_file.resolve()
            if key in seen:
                d.notes.append(f"Sheet {sub_file.name} is used more than once: only its first instance is read.")
                continue
            seen[key] = len(seen) + 1
            queue.append((sub_file, seen[key], sub_pins))
    group_names = defaultdict(list)
    for node, lst in names.items():
        group_names[uf.find(node)] += lst
    members = defaultdict(list)
    for info, node, nc in pin_nodes:
        members[uf.find(node)].append((info, nc))
    for grp, pins in members.items():
        if group_names.get(grp):
            net = sorted(group_names[grp])[0][1]
        elif len(pins) == 1:
            (ref, num, _n, _t), _ = pins[0]
            net = f"unconnected-({ref}-Pad{num})"
        else:
            (ref, num, _n, _t), _ = sorted(pins)[0]
            net = f"Net-({ref}-Pad{num})"
        for (ref, num, name, ptype), nc in pins:
            d.connect(net, ref, num, name, ptype + ("+no_connect" if nc else ""))
    return d


def _sheet_conn(path, sid, uf, names, pin_nodes, d, parent_pins):
    root = sexpr.parse(Path(path).read_text(encoding="utf-8", errors="replace"))
    libs = {s[1]: s for s in findall(find(root, "lib_symbols") or ["lib_symbols"], "symbol")}

    def lib_pins(name, unit):
        s = libs.get(name)
        if s is None:
            return []
        parent = val(s, "extends")
        if parent and not findall(s, "symbol"):
            s = libs.get(parent, s)
        pins = []
        for sub in findall(s, "symbol"):
            m = re.search(r"_(\d+)_(\d+)$", str(sub[1]))
            u, cv = (int(m.group(1)), int(m.group(2))) if m else (0, 1)
            if u not in (0, unit) or cv not in (0, 1):
                continue
            for p in findall(sub, "pin"):
                at = find(p, "at")
                pins.append((val(p, "number", "?"), val(p, "name", ""), p[1], _fl(at[1]), _fl(at[2])))
        return pins

    K = lambda k: ("S", sid, k)  # noqa: E731
    points, pin_pts, nc_pts = set(), [], set()
    for inst in findall(root, "symbol"):
        lib_id = val(inst, "lib_id")
        at = find(inst, "at")
        X, Y, rot = _fl(at[1]), _fl(at[2]), _fl(at[3]) if len(at) > 3 else 0.0
        mirror = val(inst, "mirror")
        unit = int(_fl(val(inst, "unit", 1), 1))
        props = {p[1]: p[2] for p in findall(inst, "property") if len(p) > 2}
        ref, value = props.get("Reference", "?"), props.get("Value", "")
        is_pwr = lib_id in libs and find(libs[lib_id], "power") is not None
        pins = lib_pins(lib_id, unit)
        if is_pwr and any(t != "power_in" for (_n, _nm, t, _x, _y) in pins):
            continue  # PWR_FLAG and similar: an ERC marker (power_out pin), not a global net name
        if is_pwr:
            for (_n, _nm, _t, px, py) in pins:
                k = _key(*_xf(px, py, X, Y, rot, mirror))
                points.add(k)
                uf.union(K(k), ("G", value))
                names[("G", value)].append((0, value))
            continue
        if ref.startswith("#"):
            continue
        comp = d.comp(ref)
        comp.value, comp.footprint = value, props.get("Footprint", "")
        comp.dnp = val(inst, "dnp") == "yes"
        for k_ in _MPN_KEYS:
            if props.get(k_):
                comp.mpn = props[k_]
                break
        for (num, name, ptype, px, py) in pins:
            k = _key(*_xf(px, py, X, Y, rot, mirror))
            points.add(k)
            pin_pts.append(((ref, num, name, ptype), k))
    wires = []
    for w in findall(root, "wire"):
        pts = [(_fl(p[1]), _fl(p[2])) for p in findall(find(w, "pts"), "xy")]
        if len(pts) >= 2:
            wires.append((_key(*pts[0]), _key(*pts[-1])))
    for kind_, key_fn, prio in (("label", lambda t: ("L", sid, t), 2), ("global_label", lambda t: ("G", t), 1),
                                ("hierarchical_label", lambda t: ("H", sid, t), 3)):
        for lb in findall(root, kind_):
            at = find(lb, "at")
            k = _key(_fl(at[1]), _fl(at[2]))
            points.add(k)
            uf.union(K(k), key_fn(lb[1]))
            names[key_fn(lb[1])].append((prio, lb[1]))
    for j in findall(root, "junction"):
        at = find(j, "at")
        points.add(_key(_fl(at[1]), _fl(at[2])))
    for nc in findall(root, "no_connect"):
        at = find(nc, "at")
        nc_pts.add(_key(_fl(at[1]), _fl(at[2])))
    # this sheet's hierarchical labels meet the parent's sheet pins
    for name, node in (parent_pins or {}).items():
        uf.union(node, ("H", sid, name))
    subs = []
    for sh in findall(root, "sheet"):
        props = {p[1]: p[2] for p in findall(sh, "property") if len(p) > 2}
        sf = props.get("Sheetfile", props.get("Sheet file", ""))
        spins = {}
        for sp in findall(sh, "pin"):
            at = find(sp, "at")
            k = _key(_fl(at[1]), _fl(at[2]))
            points.add(k)
            spins[sp[1]] = K(k)
        if sf:
            subs.append((Path(path).parent / sf, spins))
    for a, b in wires:
        points.update((a, b))
    for i, (a, b) in enumerate(wires):
        uf.union(("W", sid, i), K(a))
        uf.union(("W", sid, i), K(b))
    cell = 1000  # 10 mm buckets (keys are in 1/100 mm)
    grid = defaultdict(list)
    for i, (a, b) in enumerate(wires):
        for gx in range(min(a[0], b[0]) // cell, max(a[0], b[0]) // cell + 1):
            for gy in range(min(a[1], b[1]) // cell, max(a[1], b[1]) // cell + 1):
                grid[(gx, gy)].append(i)
    for pt in points:
        uf.find(K(pt))
        for i in grid.get((pt[0] // cell, pt[1] // cell), ()):
            if _on_seg(pt, *wires[i]):
                uf.union(K(pt), ("W", sid, i))
    for info, k in pin_pts:
        pin_nodes.append((info, K(k), k in nc_pts))
    return subs


# ----------------------------------------------------------------- board
def _rot(x, y, deg):
    a = math.radians(deg)
    return x * math.cos(a) + y * math.sin(a), -x * math.sin(a) + y * math.cos(a)


def load_kicad_pcb(path):
    root = sexpr.parse(Path(path).read_text(encoding="utf-8", errors="replace"))
    d = Design(name=Path(path).stem, source=str(path), fmt="kicad_pcb", has_connectivity=True, has_layout=True)
    netnames = {n[1]: n[2] for n in findall(root, "net") if len(n) > 2}

    def netof(node):
        n = find(node, "net")
        if n is None:
            return ""
        if len(n) > 2:
            return n[2]
        return netnames.get(n[1], n[1])

    layers = find(root, "layers")
    d.copper_layers = sum(1 for l in (layers[1:] if layers else []) if isinstance(l, list) and len(l) > 1
                          and str(l[1]).endswith(".Cu"))
    for fp in findall(root, "footprint") + findall(root, "module"):
        at = find(fp, "at")
        fx, fy = _fl(at[1]), _fl(at[2])
        frot = _fl(at[3]) if len(at) > 3 else 0.0
        props = {p[1]: p[2] for p in findall(fp, "property") if len(p) > 2}
        for t in findall(fp, "fp_text"):
            if len(t) > 2 and t[1] in ("reference", "value"):
                props.setdefault(t[1].capitalize(), t[2])
        ref = props.get("Reference", "?")
        if ref in d.components and d.components[ref].x is not None:
            d.duplicate_refs.append(ref)
        c = d.comp(ref)
        c.value, c.footprint = props.get("Value", ""), fp[1]
        c.x, c.y, c.rot, c.layer = fx, fy, frot, val(fp, "layer", "F.Cu")
        attr = find(fp, "attr")
        c.dnp = bool(attr and "dnp" in attr)
        for p in findall(fp, "pad"):
            num = str(p[1])
            net = netof(p)
            pat = find(p, "at")
            px, py = _rot(_fl(pat[1]), _fl(pat[2]), frot)
            size = find(p, "size") or ["size", 0, 0]
            lyr = find(p, "layers")
            d.pads.append(Pad(ref, num, net, fx + px, fy + py, _fl(size[1]), _fl(size[2]),
                              tuple(lyr[1:]) if lyr else (), _fl(pat[3]) if len(pat) > 3 else frot))
            if net and num:
                d.connect(net, ref, num, val(p, "pinfunction", "") or "", val(p, "pintype", "") or "")
    for s in findall(root, "segment") + findall(root, "arc"):
        st, en = find(s, "start"), find(s, "end")
        d.tracks.append(Track(netof(s), _fl(val(s, "width")), val(s, "layer", ""), _fl(st[1]), _fl(st[2]),
                              _fl(en[1]), _fl(en[2])))
    for v in findall(root, "via"):
        at = find(v, "at")
        d.vias.append(Via(netof(v), _fl(at[1]), _fl(at[2]), _fl(val(v, "size")), _fl(val(v, "drill"))))
    for z in findall(root, "zone"):
        net = val(z, "net_name") or netof(z)
        lyrs = find(z, "layers")
        d.zones.append(Zone(net, tuple(lyrs[1:]) if lyrs else (val(z, "layer", ""),)))
    xs, ys = [], []
    for kind_ in ("gr_line", "gr_arc", "gr_rect", "gr_circle", "gr_poly", "gr_curve"):
        for g in findall(root, kind_):
            if val(g, "layer") != "Edge.Cuts":
                continue
            pts = [find(g, k) for k in ("start", "end", "mid", "center")]
            pts = [(_fl(p[1]), _fl(p[2])) for p in pts if p]
            poly = find(g, "pts")
            if poly:
                pts += [(_fl(p[1]), _fl(p[2])) for p in findall(poly, "xy")]
            if kind_ == "gr_circle" and find(g, "center") and find(g, "end"):
                c_, e_ = find(g, "center"), find(g, "end")
                r = math.hypot(_fl(e_[1]) - _fl(c_[1]), _fl(e_[2]) - _fl(c_[2]))
                pts += [(_fl(c_[1]) - r, _fl(c_[2]) - r), (_fl(c_[1]) + r, _fl(c_[2]) + r)]
            xs += [p[0] for p in pts]
            ys += [p[1] for p in pts]
    if xs:
        d.outline = (min(xs), min(ys), max(xs), max(ys))
    return d
