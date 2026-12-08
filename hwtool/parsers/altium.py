"""Native Altium Designer files: .SchDoc (binary and ASCII), .PcbDoc, .PrjPcb projects.

No Altium install and no export step needed. Record layouts follow KiCad's Altium importer
(eeschema/sch_io/altium, pcbnew/pcb_io/altium), which is the most complete public description of the format.

Schematic connectivity is rebuilt from the drawing: pin hot-spots, wires, junctions, net labels, power ports,
ports and sheet entries. Board data comes from Components6, Nets6, Pads6, Tracks6, Arcs6, Vias6, Fills6,
Polygons6, Regions6, Texts6 and Board6.
"""
from __future__ import annotations

import configparser
import math
import re
import struct
from collections import defaultdict
from pathlib import Path

from ..model import Design, Pad, Pin, Track, Via, Zone
from .cfb import is_cfb, read_cfb

MPN_KEYS = ("MANUFACTURER PART NUMBER", "MANUFACTURER PART NUMBER 1", "MANUFACTURER_PART_NUMBER", "MPN",
            "MFR PART NUMBER", "MFR_PN", "MFR. PART #", "PART NUMBER", "PARTNUMBER", "MANUFACTURERPARTNUMBER",
            "LCSC")
# Altium ELECTRICAL -> KiCad electrical type used by the checks
PIN_TYPES = {0: "input", 1: "bidirectional", 2: "output", 3: "open_collector", 4: "passive", 5: "tri_state",
             6: "open_emitter", 7: "power_in"}


# ------------------------------------------------------------------ property records
def _props(raw: bytes) -> dict:
    """'|KEY=VALUE|KEY=VALUE' (Latin-1, %UTF8%KEY overrides) -> {KEY: value} with upper-case keys."""
    raw = raw.rstrip(b"\0")
    out, utf = {}, {}
    for tok in raw.split(b"|"):
        if b"=" not in tok:
            continue
        k, v = tok.split(b"=", 1)
        key = k.decode("latin-1").strip().upper()
        if key.startswith("%UTF8%"):
            utf[key[6:]] = v.decode("utf-8", "replace").strip()
        else:
            out[key] = v.decode("cp1252", "replace").strip()
    out.update(utf)
    return out


def _iter_sch_records(data: bytes):
    """FileHeader stream: [len:u16][0][type:u8][payload]... type 0 = text props, 1 = binary (pins)."""
    pos, n = 0, len(data)
    while pos + 4 <= n:
        length = struct.unpack_from("<I", data, pos)[0]
        binary = (length >> 24) & 0xFF
        length &= 0xFFFFFF
        pos += 4
        payload = data[pos:pos + length]
        pos += length
        yield (_binary_pin(payload) if binary else _props(payload))


def _pascal(b, pos):
    n = b[pos]
    return b[pos + 1:pos + 1 + n].decode("cp1252", "replace"), pos + 1 + n


def _binary_pin(b: bytes) -> dict:
    """Binary pin record (used by SchLib and some SchDoc files). Owner is implicit (the preceding component)."""
    try:
        if struct.unpack_from("<i", b, 0)[0] != 2:
            return {}
        p = 5
        partid = struct.unpack_from("<h", b, p)[0]
        p += 2 + 1 + 4  # display mode, 4 symbol bytes
        _desc, p = _pascal(b, p)
        p += 1
        elec, cong = b[p], b[p + 1]
        length, x, y = struct.unpack_from("<hhh", b, p + 2)
        p += 2 + 6 + 4  # + colour
        name, p = _pascal(b, p)
        desig, p = _pascal(b, p)
        return {"RECORD": "2", "OWNERPARTID": str(partid), "ELECTRICAL": str(elec), "PINCONGLOMERATE": str(cong),
                "PINLENGTH": str(length), "LOCATION.X": str(x), "LOCATION.Y": str(y), "NAME": name,
                "DESIGNATOR": desig, "_BINARY": "1"}
    except (IndexError, struct.error):
        return {}


def _i(p, k, d=0):
    try:
        return int(float(p.get(k, d)))
    except ValueError:
        return d


def _u(p, k):
    """Schematic coordinate in Altium units (10 mil) including the _FRAC part (1/100000 unit)."""
    return _i(p, k) + _i(p, k + "_FRAC") / 100000.0


def _true(p, k):
    return p.get(k, "").upper() in ("T", "TRUE", "1")


# ------------------------------------------------------------------ schematic sheet
class _Sheet:
    def __init__(self, name):
        self.name = name
        self.comps = {}       # record index -> dict(props, params, pins, footprint)
        self.pins = []        # (comp_idx, props)
        self.wires = []       # ((x1,y1),(x2,y2))
        self.junctions = []
        self.labels = []      # (pt, text)        local net labels
        self.power = []       # (pt, text)        global power ports
        self.ports = []       # ([pts], name)
        self.entries = []     # (pt, name)        sheet entries on sheet symbols
        self.children = []    # file names of sub-sheets
        self.noerc = set()
        self.hidden = []      # (comp_idx, pin props, netname)
        self.buses = 0
        self.harness = 0


def _pt(x, y):
    return (round(x, 3), round(y, 3))


def _parse_sheet(name, records) -> _Sheet:
    sh = _Sheet(name)
    impl_lists = {}
    sym_rects = {}
    last_comp = None
    # OWNERINDEX counts records after the HEADER record
    records = [r for r in records if "HEADER" not in r]
    for idx, p in enumerate(records):
        if not p:
            continue
        rec = _i(p, "RECORD", -1)
        owner = _i(p, "OWNERINDEX", -1)
        if rec == 1:
            sh.comps[idx] = {"p": p, "params": {}, "desig": "", "fp": "", "fps": []}
            last_comp = idx
        elif rec == 2:
            if p.get("_BINARY"):
                owner = last_comp if last_comp is not None else -1
            sh.pins.append((owner, p))
        elif rec == 34 and owner in sh.comps:
            sh.comps[owner]["desig"] = p.get("TEXT", "")
        elif rec == 41 and owner in sh.comps:
            sh.comps[owner]["params"][p.get("NAME", "").upper()] = p.get("TEXT", "")
        elif rec == 44 and owner in sh.comps:
            impl_lists[idx] = owner
        elif rec == 45 and owner in impl_lists:
            if p.get("MODELTYPE", "").upper() == "PCBLIB":
                c = sh.comps[impl_lists[owner]]
                c["fps"].append(p.get("MODELNAME", ""))
                if _true(p, "ISCURRENT"):
                    c["fp"] = p.get("MODELNAME", "")
        elif rec == 27:
            n = _i(p, "LOCATIONCOUNT")
            pts = [_pt(_u(p, f"X{k}"), _u(p, f"Y{k}")) for k in range(1, n + 1)]
            sh.wires += list(zip(pts, pts[1:]))
        elif rec == 29:
            sh.junctions.append(_pt(_u(p, "LOCATION.X"), _u(p, "LOCATION.Y")))
        elif rec == 25:
            sh.labels.append((_pt(_u(p, "LOCATION.X"), _u(p, "LOCATION.Y")), p.get("TEXT", "")))
        elif rec == 17:
            sh.power.append((_pt(_u(p, "LOCATION.X"), _u(p, "LOCATION.Y")), p.get("TEXT", "")))
        elif rec == 18:
            x, y, w = _u(p, "LOCATION.X"), _u(p, "LOCATION.Y"), _u(p, "WIDTH")
            vertical = _i(p, "STYLE") >= 4
            sh.ports.append(([_pt(x, y), _pt(x, y + w) if vertical else _pt(x + w, y)], p.get("NAME", "")))
        elif rec == 15:
            sym_rects[idx] = (_u(p, "LOCATION.X"), _u(p, "LOCATION.Y"), _u(p, "XSIZE"), _u(p, "YSIZE"))
        elif rec == 16 and owner in sym_rects:
            x, y, w, h = sym_rects[owner]
            dft = (_i(p, "DISTANCEFROMTOP") * 10 + _i(p, "DISTANCEFROMTOP_FRAC1") / 100000.0)
            side = _i(p, "SIDE")
            pt = {0: (x, y - dft), 1: (x + w, y - dft), 2: (x + dft, y), 3: (x + dft, y - h)}.get(side, (x, y - dft))
            sh.entries.append((_pt(*pt), p.get("NAME", "")))
        elif rec == 33:
            sh.children.append(p.get("TEXT", ""))
        elif rec == 22:
            sh.noerc.add(_pt(_u(p, "LOCATION.X"), _u(p, "LOCATION.Y")))
        elif rec == 26:
            sh.buses += 1
        elif rec in (215, 216, 217, 218):
            sh.harness += 1
    return sh


def _sheet_from_file(path: Path) -> _Sheet:
    data = path.read_bytes()
    if is_cfb(data):
        streams = read_cfb(data)
        fh = streams.get("FileHeader")
        if fh is None:
            raise ValueError(f"{path.name}: compound file has no FileHeader stream - not an Altium schematic")
        return _parse_sheet(path.stem, _iter_sch_records(fh))
    text = data.decode("cp1252", "replace")
    if not text.lstrip().startswith("|HEADER="):
        raise ValueError(f"{path.name}: not an Altium schematic (binary or ASCII)")
    return _parse_sheet(path.stem, (_props(l.encode("latin-1", "replace")) for l in text.splitlines() if l.strip()))


# ------------------------------------------------------------------ connectivity
class _UF:
    def __init__(self):
        self.p = {}

    def find(self, a):
        p = self.p
        p.setdefault(a, a)
        root = a
        while p[root] != root:
            root = p[root]
        while p[a] != root:
            p[a], a = root, p[a]
        return root

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[ra] = rb


def _on_seg(pt, a, b, tol=0.01):
    (px, py), (x1, y1), (x2, y2) = pt, a, b
    if not (min(x1, x2) - tol <= px <= max(x1, x2) + tol and min(y1, y2) - tol <= py <= max(y1, y2) + tol):
        return False
    dx, dy = x2 - x1, y2 - y1
    L = math.hypot(dx, dy)
    if L == 0:
        return math.hypot(px - x1, py - y1) <= tol
    return abs(dx * (py - y1) - dy * (px - x1)) / L <= tol


def build_schematic(sheets, name, source) -> Design:
    """Merge one or more sheets into a Design. Net scope follows Altium's 'Automatic' mode: power ports are
    global; ports/sheet entries connect by name; net labels are global only when the design has no ports and
    no sheet entries, otherwise local to their sheet."""
    d = Design(name=name, source=source, fmt="altium_sch", has_connectivity=True)
    uf = _UF()
    hier = any(sh.ports or sh.entries for sh in sheets)
    names = defaultdict(list)  # node -> [(prio, name)]
    pin_nodes = []             # (ref, num, name, type, node, nc)
    seen_parts = {}
    unannotated = 0

    for si, sh in enumerate(sheets):
        K = lambda pt: ("P", si, pt)  # noqa: E731
        points = set()
        # components
        ref_of = {}
        for idx, c in sh.comps.items():
            p = c["p"]
            ref = c["desig"] or p.get("DESIGNATOR", "")
            if not ref or ref.endswith("?"):
                unannotated += 1
                ref = f"{ref or 'U?'}{unannotated}" if ref else f"?{unannotated}"
            part = p.get("CURRENTPARTID", "1")
            key = (ref, part)
            if key in seen_parts and ref not in d.duplicate_refs:
                d.duplicate_refs.append(ref)
            seen_parts[key] = True
            ref_of[idx] = ref
            comp = d.comp(ref)
            params = c["params"]
            val = params.get("VALUE", "")
            comment = params.get("COMMENT", "")
            if comment.startswith("="):
                comment = params.get(comment[1:].strip().upper(), "")
            # Comment is what Altium shows, sends to the PCB and the BOM; "Value" is often a stale library default
            comp.value = comp.value or comment or val or p.get("LIBREFERENCE", "")
            if re.search(r"\bDN[PF]\b|NOT FITTED", comment, re.I):
                comp.dnp = True
            comp.footprint = comp.footprint or c["fp"] or (c["fps"][0] if c["fps"] else "")
            comp.description = comp.description or p.get("COMPONENTDESCRIPTION", "")
            for k in MPN_KEYS:
                if params.get(k):
                    comp.mpn = comp.mpn or params[k]
                    break
            comp.props.update({k: v for k, v in params.items() if v and not v.startswith("=")})
            if comp.x is None:
                comp.x, comp.y = _u(p, "LOCATION.X") * 0.254, -_u(p, "LOCATION.Y") * 0.254
            if any(_true(params, k) for k in ("DNP", "DNF", "NOT FITTED")) or \
                    params.get("FITTED", "").upper() in ("NO", "N", "F", "FALSE"):
                comp.dnp = True
        for owner, p in sh.pins:
            c = sh.comps.get(owner)
            if c is None:
                continue
            cp = c["p"]
            opart = _i(p, "OWNERPARTID", -1)
            if "CURRENTPARTID" in cp and opart > 0 and opart != _i(cp, "CURRENTPARTID", 1):
                continue
            if _i(p, "OWNERPARTDISPLAYMODE") != _i(cp, "DISPLAYMODE"):
                continue
            cong = _i(p, "PINCONGLOMERATE")
            x, y, L = _u(p, "LOCATION.X"), _u(p, "LOCATION.Y"), _u(p, "PINLENGTH")
            dx, dy = {0: (L, 0), 1: (0, L), 2: (-L, 0), 3: (0, -L)}[cong & 3]
            hot = _pt(x + dx, y + dy)
            ref = ref_of[owner]
            num = p.get("DESIGNATOR", "") or p.get("NAME", "")
            ptype = PIN_TYPES.get(_i(p, "ELECTRICAL", 4), "passive")
            node = K(hot)
            if cong & 4 and p.get("HIDDENNETNAME"):
                uf.union(node, ("G", p["HIDDENNETNAME"]))
                names[("G", p["HIDDENNETNAME"])].append((0, p["HIDDENNETNAME"]))
            points.add(hot)
            pin_nodes.append((ref, num, p.get("NAME", ""), ptype, node, hot in sh.noerc))
        for pt, text in sh.labels:
            points.add(pt)
            key = ("G", text) if not hier else ("L", si, text)
            uf.union(K(pt), key)
            names[key].append((1, text))
        for pt, text in sh.power:
            points.add(pt)
            uf.union(K(pt), ("G", text))
            names[("G", text)].append((0, text))
        for pts, text in sh.ports:
            for pt in pts:
                points.add(pt)
                uf.union(K(pt), ("PORT", text))
            names[("PORT", text)].append((2, text))
        for pt, text in sh.entries:
            points.add(pt)
            uf.union(K(pt), ("PORT", text))
            names[("PORT", text)].append((3, text))
        points.update(sh.junctions)
        for a, b in sh.wires:
            points.update((a, b))
        # wires: every interesting point lying on a wire joins it (grid-bucketed)
        cell = 50.0
        grid = defaultdict(list)
        for wi, (a, b) in enumerate(sh.wires):
            uf.union(("W", si, wi), K(a))
            uf.union(("W", si, wi), K(b))
            for gx in range(int(math.floor(min(a[0], b[0]) / cell)), int(math.floor(max(a[0], b[0]) / cell)) + 1):
                for gy in range(int(math.floor(min(a[1], b[1]) / cell)), int(math.floor(max(a[1], b[1]) / cell)) + 1):
                    grid[(gx, gy)].append(wi)
        for pt in points:
            uf.find(K(pt))
            for wi in grid.get((int(math.floor(pt[0] / cell)), int(math.floor(pt[1] / cell))), ()):
                a, b = sh.wires[wi]
                if _on_seg(pt, a, b):
                    uf.union(K(pt), ("W", si, wi))

    group_names = defaultdict(list)
    for key, lst in names.items():
        group_names[uf.find(key)] += lst
    members = defaultdict(list)
    seen_pin = set()
    for ref, num, pname, ptype, node, nc in pin_nodes:
        if (ref, num) in seen_pin:  # same pin drawn twice (duplicate designator / repeated part)
            continue
        seen_pin.add((ref, num))
        members[uf.find(node)].append((ref, num, pname, ptype, nc))
    used = set()
    for grp, pins in members.items():
        if group_names.get(grp):
            net = sorted(group_names[grp])[0][1]
        else:
            ref, num = sorted((r, n) for r, n, *_ in pins)[0]
            net = f"unconnected-({ref}-Pad{num})" if len(pins) == 1 else f"Net{ref}_{num}"
        while net in used:
            net += "_"
        used.add(net)
        for ref, num, pname, ptype, nc in pins:
            d.connect(net, ref, num, pname, ptype + ("+no_connect" if nc else ""))
    if unannotated:
        d.notes.append(f"{unannotated} component(s) are not annotated (designator ends in '?'); they were given "
                       "temporary names. Annotate the schematic (Tools > Annotation) before review/ECO.")
    if any(sh.buses for sh in sheets) and hier:
        d.notes.append("Buses found: wires/labels are traced, but nets that cross sheets only inside a bus port "
                       "(e.g. D[0..7]) are not expanded.")
    if any(sh.harness for sh in sheets):
        d.notes.append("Signal harnesses found: harness connectivity is not traced.")
    if hier and any(sh.entries for sh in sheets):
        d.notes.append("Hierarchical design: ports and sheet entries are matched by name across the project "
                       "(repeated/multi-channel sheets are not expanded).")
    return d


def load_schdoc(path) -> Design:
    p = Path(path)
    return build_schematic([_sheet_from_file(p)], p.stem, str(p))


# ------------------------------------------------------------------ PCB
_UNIT = 0.0254 / 10000.0  # Altium internal unit (1/10000 mil) -> mm
_MULTI = 74


def _layer_name(lid):
    if lid == 1:
        return "F.Cu"
    if lid == 32:
        return "B.Cu"
    if 2 <= lid <= 31:
        return f"In{lid - 1}.Cu"
    if 39 <= lid <= 54:
        return f"Plane{lid - 38}.Cu"
    if lid == _MULTI:
        return "*.Cu"
    return ""


def _is_copper(lid):
    return 1 <= lid <= 32 or 39 <= lid <= 54 or lid == _MULTI


def _mil(s):
    """'1234.5mil' / '1.2mm' -> mm."""
    m = re.match(r"\s*(-?[\d.eE+-]+)\s*(mil|mm)?", s or "")
    if not m:
        return 0.0
    try:
        v = float(m.group(1))
    except ValueError:
        return 0.0
    return v if m.group(2) == "mm" else v * 0.0254


def _text_records(data: bytes):
    pos, n = 0, len(data)
    while pos + 4 <= n:
        length = struct.unpack_from("<I", data, pos)[0] & 0xFFFFFF
        pos += 4
        yield _props(data[pos:pos + length])
        pos += length


def _binary_records(data: bytes, rtype: int, nsub: int):
    """Yield list-of-subrecords for each primitive in a binary *6/Data stream."""
    pos, n = 0, len(data)
    while pos < n:
        if data[pos] != rtype:
            raise ValueError(f"unexpected record type {data[pos]} (expected {rtype}) at offset {pos}")
        pos += 1
        subs = []
        for _ in range(nsub):
            ln = struct.unpack_from("<I", data, pos)[0]
            pos += 4
            subs.append(data[pos:pos + ln])
            pos += ln
        yield subs


def _xy(b, off):
    x, y = struct.unpack_from("<ii", b, off)
    return round(x * _UNIT, 4), round(-y * _UNIT, 4)


def _len(b, off):
    return round(struct.unpack_from("<i", b, off)[0] * _UNIT, 4)


def load_pcbdoc(path) -> Design:
    p = Path(path)
    streams = read_cfb(p.read_bytes())
    if "Board6/Data" not in streams and "Components6/Data" not in streams:
        raise ValueError(f"{p.name}: compound file has no Board6/Components6 streams - not an Altium PCB")
    d = Design(name=p.stem, source=str(p), fmt="altium_pcb", has_connectivity=True, has_layout=True)
    S = lambda k: streams.get(k + "/Data", b"")  # noqa: E731

    nets = [r.get("NAME", "") for r in _text_records(S("Nets6"))]

    def net(i):
        return nets[i] if 0 <= i < len(nets) else ""

    # components
    comps = []
    for i, r in enumerate(_text_records(S("Components6"))):
        comps.append({"r": r, "ref": r.get("SOURCEDESIGNATOR", ""), "texts": []})
    # texts give the PCB designator and comment
    try:
        for subs in _binary_records(S("Texts6"), 5, 2):
            b = subs[0]
            if len(b) < 42:
                continue
            ci = struct.unpack_from("<H", b, 7)[0]
            if ci >= len(comps):
                continue
            txt = subs[1][1:1 + subs[1][0]].decode("cp1252", "replace") if subs[1] else ""
            is_c, is_d = (b[40], b[41]) if len(b) >= 123 else (0, 0)
            comps[ci]["texts"].append((txt, is_c, is_d))
    except (ValueError, struct.error, IndexError):
        d.notes.append("Texts6 stream could not be read: component values come from the library reference.")
    refs = []
    for i, c in enumerate(comps):
        r = c["r"]
        desig = next((t for t, _ic, isd in c["texts"] if isd), "") or c["ref"]
        if not desig:
            desig = next((t for t, *_ in c["texts"] if re.fullmatch(r"[A-Za-z_]+\d+[A-Za-z]?", t)), "") or f"?{i + 1}"
        comment = next((t for t, isc, _ in c["texts"] if isc), "")
        if desig in d.components and d.components[desig].x is not None:
            d.duplicate_refs.append(desig)
        comp = d.comp(desig)
        comp.value = comment if comment and not comment.startswith(".") else ""
        comp.props["LibRef"] = r.get("SOURCELIBREFERENCE", "")
        comp.footprint = r.get("PATTERN", "")
        comp.description = r.get("SOURCEDESCRIPTION", "")
        comp.x, comp.y = _mil(r.get("X")), -_mil(r.get("Y"))
        try:
            comp.rot = float(r.get("ROTATION", "0") or 0)
        except ValueError:
            comp.rot = 0.0
        comp.layer = "B.Cu" if r.get("LAYER", "TOP").upper().startswith("BOTTOM") else "F.Cu"
        refs.append(desig)

    def ref_of(ci):
        return refs[ci] if 0 <= ci < len(refs) else ""

    used_layers = set()
    # pads
    free_pad = 0
    for subs in _binary_records(S("Pads6"), 2, 6):
        name = subs[0][1:1 + subs[0][0]].decode("cp1252", "replace") if subs[0] else ""
        b = subs[4]
        if len(b) < 61:
            continue
        lid = b[0]
        if not _is_copper(lid):
            continue  # pads on overlay/mask/mechanical layers are artwork, not copper
        ni, ci = struct.unpack_from("<HH", b, 3)[0], struct.unpack_from("<H", b, 7)[0]
        x, y = _xy(b, 13)
        ref = ref_of(ci)
        if not ref:
            free_pad += 1
        nname = net(ni)
        layer = _layer_name(lid)
        if lid != _MULTI and _is_copper(lid):
            used_layers.add(lid)
        try:
            prot = struct.unpack_from("<d", b, 52)[0]
        except struct.error:
            prot = 0.0
        shape = {1: "circle", 2: "rect", 3: "rect", 9: "roundrect"}.get(b[49], "rect")
        if shape == "circle" and abs(_len(b, 21) - _len(b, 25)) > 1e-3:
            shape = "oval"
        d.pads.append(Pad(ref, name, nname, x, y, _len(b, 21), _len(b, 25), (layer,) if layer else (),
                          prot if math.isfinite(prot) else 0.0, _len(b, 45), shape))
        if ref and nname and name:
            d.connect(nname, ref, name)
        elif ref and name:
            d.comp(ref).pins.setdefault(name, Pin(name))
    # tracks (component overlay lines are kept for assembly drawings)
    d.silk = []
    for subs in _binary_records(S("Tracks6"), 4, 1):
        b = subs[0]
        if len(b) >= 33 and (b[0] in (33, 34) or 57 <= b[0] <= 72):
            ci = struct.unpack_from("<H", b, 7)[0]
            if ci != 0xFFFF:  # overlay (33/34) or mechanical (57-72: M13 assembly = 69, M15 courtyard = 71)
                d.silk.append((ref_of(ci), b[0], _xy(b, 13), _xy(b, 21)))
            continue
        if len(b) < 33 or not _is_copper(b[0]) or b[0] == _MULTI or b[2] == 2:
            continue
        used_layers.add(b[0])
        x1, y1 = _xy(b, 13)
        x2, y2 = _xy(b, 21)
        w = _len(b, 29)
        d.tracks.append(Track(net(struct.unpack_from("<H", b, 3)[0]), w, _layer_name(b[0]), x1, y1, x2, y2))
    for subs in _binary_records(S("Arcs6"), 1, 1):
        b = subs[0]
        if len(b) >= 45 and (b[0] in (33, 34) or 57 <= b[0] <= 72):
            ci = struct.unpack_from("<H", b, 7)[0]
            if ci != 0xFFFF:
                cx, cy = _xy(b, 13)
                rad = _len(b, 21)
                sa, ea = struct.unpack_from("<dd", b, 25)
                span = (ea - sa) % 360 or 360
                pts = [(cx + rad * math.cos(math.radians(sa + span * k / 12)),
                        cy - rad * math.sin(math.radians(sa + span * k / 12))) for k in range(13)]
                for q1, q2 in zip(pts, pts[1:]):
                    d.silk.append((ref_of(ci), b[0], q1, q2))
            continue
        if len(b) < 45 or not _is_copper(b[0]) or b[0] == _MULTI or b[2] == 2:
            continue
        used_layers.add(b[0])
        cx, cy = _xy(b, 13)
        rad = _len(b, 21)
        sa, ea = struct.unpack_from("<dd", b, 25)
        w = _len(b, 41)
        nn, lyr = net(struct.unpack_from("<H", b, 3)[0]), _layer_name(b[0])
        span = (ea - sa) % 360 or 360
        steps = max(1, int(span // 30))
        pts = [(cx + rad * math.cos(math.radians(sa + span * k / steps)),
                cy - rad * math.sin(math.radians(sa + span * k / steps))) for k in range(steps + 1)]
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            d.tracks.append(Track(nn, w, lyr, ax, ay, bx, by))
    for subs in _binary_records(S("Fills6"), 6, 1):
        b = subs[0]
        if len(b) < 29 or not _is_copper(b[0]) or b[2] == 2:
            continue
        nn = net(struct.unpack_from("<H", b, 3)[0])
        (x1, y1), (x2, y2) = _xy(b, 13), _xy(b, 21)
        w, h = abs(x2 - x1), abs(y2 - y1)
        lyr = _layer_name(b[0])
        if w >= h:
            ym = (y1 + y2) / 2
            d.tracks.append(Track(nn, h, lyr, min(x1, x2) + h / 2, ym, max(x1, x2) - h / 2, ym))
        else:
            xm = (x1 + x2) / 2
            d.tracks.append(Track(nn, w, lyr, xm, min(y1, y2) + w / 2, xm, max(y1, y2) - w / 2))
    for subs in _binary_records(S("Vias6"), 3, 1):
        b = subs[0]
        if len(b) < 29:
            continue
        x, y = _xy(b, 13)
        d.vias.append(Via(net(struct.unpack_from("<H", b, 3)[0]), x, y, _len(b, 21), _len(b, 25)))
    # pours
    zone_keys = set()
    for r in _text_records(S("Polygons6")):
        ni = _i(r, "NET", 65535)
        lyr = _layer_from_name(r.get("LAYER", ""))
        if net(ni) and lyr and (net(ni), lyr) not in zone_keys:
            zone_keys.add((net(ni), lyr))
            d.zones.append(Zone(net(ni), (lyr,)))
    for stream in ("Regions6", "ShapeBasedRegions6"):
        try:
            for subs in _binary_records(S(stream), 11, 1):
                b = subs[0]
                if len(b) < 9 or not _is_copper(b[0]) or b[2] == 2:
                    continue
                nn, lyr = net(struct.unpack_from("<H", b, 3)[0]), _layer_name(b[0])
                if nn and lyr and (nn, lyr) not in zone_keys:
                    zone_keys.add((nn, lyr))
                    d.zones.append(Zone(nn, (lyr,)))
        except (ValueError, struct.error):
            pass
    # board
    boards = list(_text_records(S("Board6")))
    bp = boards[0] if boards else {}
    xs, ys = [], []
    k = 0
    while f"VX{k}" in bp:
        xs.append(_mil(bp[f"VX{k}"]))
        ys.append(-_mil(bp.get(f"VY{k}", "0")))
        k += 1
    if xs:
        d.outline = (min(xs), min(ys), max(xs), max(ys))
        d.outline_pts = list(zip(xs, ys)) + [(xs[0], ys[0])]
    stack = _stack(bp)
    # internal planes carry their net in Board6 (PLANEnNETNAME); stale entries for planes that are not in the
    # layer stack are ignored, and split planes ("(Multiple Nets)") come from the regions above
    for key, v in bp.items():
        m = re.fullmatch(r"PLANE(\d+)NETNAME", key)
        if m and v and not v.startswith("(") and 38 + int(m.group(1)) in stack:
            d.zones.append(Zone(v, (_layer_name(38 + int(m.group(1))),)))
    d.copper_layers = sum(1 for lid in stack if _is_copper(lid)) or max(2, len(used_layers))
    if free_pad:
        d.notes.append(f"{free_pad} free pad(s) not belonging to any component (fiducials/test points/holes).")
    return d


def _layer_from_name(s):
    s = (s or "").upper().replace(" ", "")
    if s in ("TOP", "TOPLAYER"):
        return "F.Cu"
    if s in ("BOTTOM", "BOTTOMLAYER"):
        return "B.Cu"
    m = re.fullmatch(r"MID(?:LAYER)?(\d+)", s)
    if m:
        return f"In{int(m.group(1))}.Cu"
    m = re.fullmatch(r"(?:INTERNAL)?PLANE(\d+)", s)
    if m:
        return f"Plane{int(m.group(1))}.Cu"
    return ""


def _stack(bp):
    """Layer ids in the stack, following LAYERnNEXT from the top layer (1) to the bottom layer (32)."""
    if "LAYER1NEXT" not in bp:
        return []
    cur, seen = 1, []
    while cur and cur not in seen and len(seen) < 100:
        seen.append(cur)
        if cur == 32:
            return seen
        cur = _i(bp, f"LAYER{cur}NEXT")
    return []


# ------------------------------------------------------------------ project
def project_documents(prj: Path):
    """Return (schdocs, pcbdocs) listed in a .PrjPcb (paths relative to the project)."""
    cp = configparser.ConfigParser(strict=False, interpolation=None)
    cp.optionxform = str
    cp.read_string(prj.read_text(encoding="utf-8-sig", errors="replace"))
    sch, pcb = [], []
    for sec in cp.sections():
        if not sec.startswith("Document"):
            continue
        rel = cp[sec].get("DocumentPath", "").replace("\\", "/")
        f = (prj.parent / rel)
        if not f.exists():
            continue
        if f.suffix.lower() == ".schdoc":
            sch.append(f)
        elif f.suffix.lower() == ".pcbdoc":
            pcb.append(f)
    return sch, pcb


def load_altium_project(prj_or_dir) -> list:
    """A .PrjPcb (or a folder of Altium documents) -> [schematic Design, board Design...]."""
    p = Path(prj_or_dir)
    if p.is_dir():
        prjs = sorted(p.glob("*.PrjPcb")) + sorted(p.glob("*.prjpcb"))
        if prjs:
            p = prjs[0]
    if p.is_file():
        sch, pcb = project_documents(p)
        name = p.stem
    else:
        sch = sorted(f for f in p.iterdir() if f.suffix.lower() == ".schdoc")
        pcb = sorted(f for f in p.iterdir() if f.suffix.lower() == ".pcbdoc")
        name = p.name
    out = []
    if sch:
        d = build_schematic([_sheet_from_file(f) for f in sch], name, str(p))
        d.notes.append(f"Altium project: {len(sch)} schematic sheet(s): " + ", ".join(f.name for f in sch))
        out.append(d)
    out += [load_pcbdoc(f) for f in pcb]
    if not out:
        raise ValueError(f"{p}: no .SchDoc/.PcbDoc documents found")
    return out


def load_altium(path):
    p = Path(path)
    ext = p.suffix.lower()
    if ext == ".pcbdoc":
        return load_pcbdoc(p)
    if ext == ".schdoc":
        return load_schdoc(p)
    data = p.read_bytes()[:8]
    if is_cfb(data):
        streams = read_cfb(p.read_bytes())
        if "FileHeader" in streams and "Board6/Data" not in streams:
            return load_schdoc(p)
        return load_pcbdoc(p)
    return load_schdoc(p)
