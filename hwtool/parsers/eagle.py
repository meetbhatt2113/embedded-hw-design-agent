"""Autodesk EAGLE / Fusion Electronics XML files (.sch, .brd)."""
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from ..model import Design, Track, Via, Zone


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def load_eagle(path, text):
    root = ET.fromstring(text)
    if root.find(".//board") is not None:
        return _board(path, root)
    return _schematic(path, root)


def _schematic(path, root):
    d = Design(name=Path(path).stem, source=str(path), fmt="eagle_sch", has_connectivity=True)
    pkg = {}
    for lib in root.iter("library"):
        for ds in lib.iter("deviceset"):
            for dev in ds.iter("device"):
                pkg[(lib.get("name"), ds.get("name"), dev.get("name", ""))] = dev.get("package", "")
    for part in root.iter("part"):
        ref = part.get("name")
        if ref in d.components:
            d.duplicate_refs.append(ref)
        c = d.comp(ref)
        c.value = part.get("value") or part.get("deviceset", "")
        c.footprint = pkg.get((part.get("library"), part.get("deviceset"), part.get("device", "")), "")
        for a in part.iter("attribute"):
            if a.get("name", "").upper() in ("MPN", "MPN#", "MANUFACTURER_PART_NUMBER", "PARTNO"):
                c.mpn = a.get("value", "")
    for net in root.iter("net"):
        name = net.get("name")
        for pr in net.iter("pinref"):
            d.connect(name, pr.get("part"), pr.get("pin"), pr.get("pin"))
    return d


def _board(path, root):
    d = Design(name=Path(path).stem, source=str(path), fmt="eagle_brd", has_connectivity=True, has_layout=True)
    for el in root.iter("element"):
        c = d.comp(el.get("name"))
        c.value, c.footprint = el.get("value", ""), el.get("package", "")
        c.x, c.y = _f(el.get("x")), -_f(el.get("y"))
        m = re.search(r"(\d+(?:\.\d+)?)", el.get("rot", "R0"))
        c.rot = _f(m.group(1)) if m else 0.0
        c.layer = "B.Cu" if "M" in el.get("rot", "") else "F.Cu"
    used = set()
    for sig in root.iter("signal"):
        name = sig.get("name")
        for cr in sig.iter("contactref"):
            d.connect(name, cr.get("element"), cr.get("pad"))
        for w in sig.iter("wire"):
            used.add(w.get("layer"))
            d.tracks.append(Track(name, _f(w.get("width")), w.get("layer"), _f(w.get("x1")), -_f(w.get("y1")),
                                  _f(w.get("x2")), -_f(w.get("y2"))))
        for v in sig.iter("via"):
            drill = _f(v.get("drill"))
            dia = _f(v.get("diameter")) or drill + 2 * 0.15
            d.vias.append(Via(name, _f(v.get("x")), -_f(v.get("y")), dia, drill))
        for p in sig.iter("polygon"):
            d.zones.append(Zone(name, (p.get("layer"),)))
    xs, ys = [], []
    plain = root.find(".//plain")
    for w in (plain.iter("wire") if plain is not None else []):
        if w.get("layer") == "20":
            xs += [_f(w.get("x1")), _f(w.get("x2"))]
            ys += [-_f(w.get("y1")), -_f(w.get("y2"))]
    if xs:
        d.outline = (min(xs), min(ys), max(xs), max(ys))
    d.copper_layers = max(2, len({l for l in used if l and l.isdigit() and 1 <= int(l) <= 16}))
    d.notes.append("EAGLE board: pad coordinates are not resolved, so routing-completeness check is skipped and "
                   "placement checks use part centres.")
    return d
