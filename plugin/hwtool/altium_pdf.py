"""PDF drawings of Altium designs (no Altium needed): schematic sheets from .SchDoc records and the layout set
(assembly, copper layers, fabrication drawing) from .PcbDoc, in the same drawing frame as KiCad designs.

Schematic records drawn: component graphics (lines, polylines, polygons, rectangles, rounded rectangles,
ellipses, arcs, text), pins with names/numbers, designators and visible parameters, wires, buses, junctions,
net labels, power ports, ports, sheet symbols/entries, no-ERC marks. Colours follow hwtool's drawing palette
(not the per-object Altium colours) so all review PDFs look the same. Fonts are approximated.
"""
from __future__ import annotations

import math
from collections import defaultdict
from pathlib import Path

from .parsers.altium import _iter_sch_records, _props, _i, _u, _true, load_pcbdoc
from .parsers.cfb import is_cfb, read_cfb
from .pdfgen import (PDF, frame_pro, _paper_name, _mark_box, BODY, PIN, PIN_NAME, REF_COLOR, VALUE_COLOR,
                     WIRE_COLOR, NET_COLOR, POWER_COLOR, NC_COLOR, RED, render_pcb, _layer_color)

U = 0.254  # Altium schematic unit (10 mil) in mm
SHEETS = {0: (1150, 760), 1: (1550, 1110), 2: (2230, 1570), 3: (3150, 2230), 4: (4460, 3150), 5: (950, 750),
          6: (1500, 950), 7: (2000, 1500), 8: (3200, 2000), 9: (4200, 3200), 10: (1100, 850), 11: (1400, 850),
          12: (1700, 1100)}


def _records(path):
    data = Path(path).read_bytes()
    if is_cfb(data):
        recs = list(_iter_sch_records(read_cfb(data)["FileHeader"]))
    else:
        text = data.decode("cp1252", "replace")
        recs = [_props(line.encode("latin-1", "replace")) for line in text.splitlines() if line.strip()]
    return [r for r in recs if "HEADER" not in r]


def _sheet_size(recs):
    sh = next((r for r in recs if _i(r, "RECORD", -1) == 31), {})
    if _true(sh, "USECUSTOMSHEET"):
        return _i(sh, "CUSTOMX", 1550), _i(sh, "CUSTOMY", 1110)
    return SHEETS.get(_i(sh, "SHEETSTYLE", 1), SHEETS[1])


def _draw_schdoc(pdf, path, sheet_no, total, marks, title):
    recs = _records(path)
    sw, sh = _sheet_size(recs)
    W, H = (420.0, 297.0) if max(sw, sh) * U <= 450 else (594.0, 420.0)
    k = min((W - 30) / (sw * U), (H - 30 - 40) / (sh * U))
    ox, oy = 15.0, 15.0

    def T(x, y):
        return ox + x * U * k, oy + (sh - y) * U * k

    pg = pdf.page(W, H)
    comps = {}
    for idx, r in enumerate(recs):
        if _i(r, "RECORD", -1) == 1:
            comps[idx] = r
    impl_owner, designators = {}, {}
    for idx, r in enumerate(recs):
        if _i(r, "RECORD", -1) == 34 and _i(r, "OWNERINDEX", -1) in comps:
            designators[_i(r, "OWNERINDEX", -1)] = r.get("TEXT", "")

    def visible(r):
        """Owned graphics: only the component's current part and display mode."""
        o = _i(r, "OWNERINDEX", -1)
        if o not in comps:
            return True
        c = comps[o]
        part = _i(r, "OWNERPARTID", -1)
        if "CURRENTPARTID" in c and part > 0 and part != _i(c, "CURRENTPARTID", 1):
            return False
        return _i(r, "OWNERPARTDISPLAYMODE") == _i(c, "DISPLAYMODE")

    bbox = defaultdict(list)
    lw = 0.22

    def track(o, pts):
        if o in comps:
            bbox[o] += pts

    last_comp = None
    for idx, r in enumerate(recs):
        rec = _i(r, "RECORD", -1)
        o = _i(r, "OWNERINDEX", -1)
        if rec == 1:
            last_comp = idx
        if rec == 2 and r.get("_BINARY"):
            o = last_comp if last_comp is not None else -1
        if o in comps and not visible(r):
            continue
        col = BODY if o in comps else (0.2, 0.2, 0.2)
        x, y = _u(r, "LOCATION.X"), _u(r, "LOCATION.Y")
        if rec in (6, 7, 26, 27):  # polyline, polygon, bus, wire
            n = _i(r, "LOCATIONCOUNT")
            pts = [T(_u(r, f"X{j}"), _u(r, f"Y{j}")) for j in range(1, n + 1)]
            if len(pts) < 2:
                continue
            if rec == 27:
                pg.polyline(pts, 0.25, WIRE_COLOR)
            elif rec == 26:
                pg.polyline(pts, 0.7, (0, 0, 0.6))
            else:
                closed = rec == 7
                pg.polyline(pts, lw, col, closed, (1, 1, 0.93) if closed and _true(r, "ISSOLID") else None)
                track(o, pts)
        elif rec in (13,):  # line
            a, b = T(x, y), T(_u(r, "CORNER.X"), _u(r, "CORNER.Y"))
            pg.line(*a, *b, lw, col)
            track(o, [a, b])
        elif rec in (14, 10):  # rectangle, round rectangle
            a, b = T(x, y), T(_u(r, "CORNER.X"), _u(r, "CORNER.Y"))
            pg.rect(min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]), lw, col,
                    fill=(1, 1, 0.93) if _true(r, "ISSOLID") and o in comps else None)
            track(o, [a, b])
        elif rec in (8, 11, 12):  # ellipse, elliptical arc, arc
            rx = (_i(r, "RADIUS") + _i(r, "RADIUS_FRAC") / 100000.0) * U * k
            ry = (_i(r, "SECONDARYRADIUS", _i(r, "RADIUS")) + _i(r, "SECONDARYRADIUS_FRAC") / 100000.0) * U * k \
                if rec != 12 else rx
            sa = float(r.get("STARTANGLE", 0) or 0) if rec != 8 else 0.0
            ea = float(r.get("ENDANGLE", 360) or 360) if rec != 8 else 360.0
            span = (ea - sa) % 360 or 360
            cx, cy = T(x, y)
            pts = [(cx + rx * math.cos(math.radians(sa + span * t / 24)),
                    cy - ry * math.sin(math.radians(sa + span * t / 24))) for t in range(25)]
            pg.polyline(pts, lw, col, rec == 8)
            track(o, pts)
        elif rec == 4:  # free text label
            if r.get("TEXT"):
                px, py = T(x, y)
                pg.text(px, py, r["TEXT"], 1.5 * k / 0.6 if k < 0.6 else 1.5, color=col)
        elif rec == 2:  # pin
            L = _u(r, "PINLENGTH")
            cong = _i(r, "PINCONGLOMERATE")
            dx, dy = {0: (L, 0), 1: (0, L), 2: (-L, 0), 3: (0, -L)}[cong & 3]
            a, b = T(x, y), T(x + dx, y + dy)
            pg.line(*a, *b, 0.22, PIN)
            track(o, [a, b])
            if cong & 4:  # hidden pin
                continue
            ux, uy = (b[0] - a[0]), (b[1] - a[1])
            ln = math.hypot(ux, uy) or 1
            ux, uy = ux / ln, uy / ln
            name, num = r.get("NAME", ""), r.get("DESIGNATOR", "")
            horiz = abs(ux) > abs(uy)
            if cong & 8 and name:  # show name: inside the body, opposite the pin direction
                nx, ny = a[0] - ux * 0.8, a[1] - uy * 0.8
                pg.text(nx, ny, name.replace("\\", ""), 1.15, 0 if horiz else 90,
                        ("right" if ux > 0 else "left") if horiz else ("right" if uy < 0 else "left"),
                        valign="center", color=PIN_NAME)
            if cong & 16 and num:
                mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
                pg.text(mx - (0 if horiz else 0.4), my - (0.4 if horiz else 0), num, 1.0, 0 if horiz else 90,
                        "center", color=PIN)
        elif rec == 34 and o in comps and not _true(r, "ISHIDDEN"):
            px, py = T(x, y)
            pg.text(px, py, r.get("TEXT", ""), 1.4, font="F2", color=REF_COLOR)
        elif rec == 41 and o in comps and not _true(r, "ISHIDDEN") and r.get("TEXT") and \
                not r["TEXT"].startswith("="):
            px, py = T(x, y)
            pg.text(px, py, r["TEXT"][:40], 1.25, color=VALUE_COLOR)
        elif rec == 25:
            px, py = T(x, y)
            pg.text(px, py - 0.4, r.get("TEXT", ""), 1.3, color=NET_COLOR)
        elif rec == 17:  # power port
            px, py = T(x, y)
            style = _i(r, "STYLE")
            orient = _i(r, "ORIENTATION")
            ux, uy = {0: (1, 0), 1: (0, -1), 2: (-1, 0), 3: (0, 1)}.get(orient, (0, -1))
            ex, ey = px + ux * 2.0, py + uy * 2.0
            pg.line(px, py, ex, ey, 0.25, POWER_COLOR)
            if style in (4, 5, 6):  # grounds: bars across the stem
                vx, vy = -uy, ux
                for j, w in enumerate((1.6, 1.0, 0.4)):
                    cx_, cy_ = ex + ux * 0.6 * j, ey + uy * 0.6 * j
                    pg.line(cx_ - vx * w, cy_ - vy * w, cx_ + vx * w, cy_ + vy * w, 0.3, POWER_COLOR)
            else:
                pg.circle(ex + ux * 0.6, ey + uy * 0.6, 0.6, 0.25, POWER_COLOR)
            tx, ty = ex + ux * 3.2, ey + uy * 3.2
            pg.text(tx, ty, r.get("TEXT", ""), 1.3, align="center", valign="center", color=(0.1, 0.1, 0.1))
        elif rec == 18:  # port
            wdt = _u(r, "WIDTH")
            vertical = _i(r, "STYLE") >= 4
            a = T(x, y)
            b = T(x, y + wdt) if vertical else T(x + wdt, y)
            hh = 1.1
            if vertical:
                pg.rect(a[0] - hh, min(a[1], b[1]), a[0] + hh, max(a[1], b[1]), 0.22, (0.55, 0, 0.55))
                pg.text(a[0], (a[1] + b[1]) / 2, r.get("NAME", ""), 1.2, 90, "center", valign="center",
                        color=(0.55, 0, 0.55))
            else:
                pg.rect(min(a[0], b[0]), a[1] - hh, max(a[0], b[0]), a[1] + hh, 0.22, (0.55, 0, 0.55))
                pg.text((a[0] + b[0]) / 2, a[1], r.get("NAME", ""), 1.2, align="center", valign="center",
                        color=(0.55, 0, 0.55))
        elif rec == 15:  # sheet symbol
            a = T(x, y)
            b = T(x + _u(r, "XSIZE"), y - _u(r, "YSIZE"))
            pg.rect(a[0], a[1], b[0], b[1], 0.3, (0.5, 0, 0.5), fill=(1, 1, 0.9))
        elif rec in (32, 33):  # sheet name / file name
            px, py = T(x, y)
            pg.text(px, py, r.get("TEXT", ""), 1.3, font="F2" if rec == 32 else "F1", color=(0.5, 0, 0.5))
        elif rec == 29:
            px, py = T(x, y)
            pg.circle(px, py, 0.5, 0, WIRE_COLOR, WIRE_COLOR, 12)
        elif rec == 22:
            px, py = T(x, y)
            pg.line(px - 0.8, py - 0.8, px + 0.8, py + 0.8, 0.25, NC_COLOR)
            pg.line(px - 0.8, py + 0.8, px + 0.8, py - 0.8, 0.25, NC_COLOR)
    if marks:
        for o, pts in bbox.items():
            ref = designators.get(o, "")
            nums = marks.get("refs", {}).get(ref)
            if nums and pts:
                _mark_box(pg, min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts),
                          max(p[1] for p in pts), nums)
        done = set()
        for r in recs:
            if _i(r, "RECORD", -1) == 25 and r.get("TEXT") in marks.get("nets", {}) and r["TEXT"] not in done:
                done.add(r["TEXT"])
                px, py = T(_u(r, "LOCATION.X"), _u(r, "LOCATION.Y"))
                _mark_box(pg, px - 0.5, py - 1.2, px + len(r["TEXT"]) * 0.8, py + 0.4, marks["nets"][r["TEXT"]], 0.8)
        pg.text(15, 12.5, "REDLINE: numbered red marks refer to the review findings list.", 2.2, font="F2", color=RED)
    frame_pro(pg, W, H, {"title": title, "page_title": Path(path).stem, "size": _paper_name(W, H),
                         "sheet": f"{sheet_no} of {total}", "file": Path(path).name,
                         "note": f"Altium schematic, drawn by hwtool (scale {k / 1:.2f})"})


def render_schdocs(paths, pdf, marks=None, title=None):
    paths = [Path(p) for p in paths]
    title = title or (paths[0].parent.name if paths else "Altium schematic")
    for n, p in enumerate(paths, 1):
        _draw_schdoc(pdf, p, n, len(paths), marks, title)


def board_from_altium(path):
    """The board dict render_pcb draws, from an Altium .PcbDoc."""
    d = load_pcbdoc(path)
    nets = {}
    fps = []
    by_ref = defaultdict(list)
    for p in d.pads:
        if p.ref:
            by_ref[p.ref].append(p)
    silk = defaultdict(lambda: defaultdict(list))
    for ref, lid, a, b in getattr(d, "silk", []):
        silk[ref][lid].append([a, b])
    for ref, c in d.components.items():
        side = "B.Cu" if (c.layer or "").startswith("B") else "F.Cu"
        ov = 33 if side == "F.Cu" else 34
        layers = silk.get(ref, {})
        fab = layers.get(69) or [l for lid, ls in layers.items() if 57 <= lid <= 72 and lid not in (71, 70)
                                 for l in ls]
        pads = [{"num": p.num, "x": p.x, "y": p.y, "w": p.w, "h": p.h, "rot": p.rot, "shape": p.shape or "rect",
                 "layers": p.layers, "drill": p.drill, "plated": True, "net": p.net} for p in by_ref.get(ref, [])]
        fps.append({"ref": ref, "value": c.value, "x": c.x or 0, "y": c.y or 0, "rot": c.rot, "side": side,
                    "pads": pads, "fab": fab, "silk": layers.get(ov, []), "crt": layers.get(71, [])})
    free = [p for p in d.pads if not p.ref]
    if free:
        fps.append({"ref": "", "value": "", "x": 0, "y": 0, "rot": 0, "side": "F.Cu", "fab": [], "silk": [],
                    "crt": [], "pads": [{"num": p.num, "x": p.x, "y": p.y, "w": p.w, "h": p.h, "rot": p.rot,
                                         "shape": p.shape or "rect", "layers": p.layers, "drill": p.drill,
                                         "plated": True, "net": p.net} for p in free]})
    edges = [getattr(d, "outline_pts", None)] if getattr(d, "outline_pts", None) else []
    xs = [p[0] for e in edges for p in e] or [p.x for p in d.pads] or [0, 100]
    ys = [p[1] for e in edges for p in e] or [p.y for p in d.pads] or [0, 100]
    order = {"F.Cu": -1, "B.Cu": 999}
    copper = sorted({t.layer for t in d.tracks if t.layer and t.layer != "*.Cu"} | {"F.Cu", "B.Cu"},
                    key=lambda l: order.get(l, int("".join(ch for ch in l if ch.isdigit()) or 0)))
    return {"edges": edges, "fps": fps, "nets": nets, "thickness": 1.6, "board_text": [], "copper": copper,
            "title": Path(path).stem, "rev": "", "company": "", "date": "",
            "bbox": (min(xs), min(ys), max(xs), max(ys)),
            "tracks": [((t.x1, t.y1), (t.x2, t.y2), t.width, t.layer, t.net) for t in d.tracks],
            "arcs": [], "vias": [((v.x, v.y), v.size, v.drill) for v in d.vias], "zones": [],
            "padnets": {}, "rats": []}


def render_pcbdoc(path, pdf, fab=None, marks=None):
    return render_pcb(path, None, fab, marks, pdf, board=board_from_altium(path))


def to_pdf(path, out):
    """.SchDoc / .PcbDoc / .PrjPcb (or a folder of them) -> one PDF."""
    from .parsers.altium import project_documents
    p = Path(path)
    sch, pcb = [], []
    if p.is_dir():
        prj = sorted(p.glob("*.PrjPcb")) + sorted(p.glob("*.prjpcb"))
        if prj:
            sch, pcb = project_documents(prj[0])
        else:
            sch = sorted(f for f in p.iterdir() if f.suffix.lower() == ".schdoc")
            pcb = sorted(f for f in p.iterdir() if f.suffix.lower() == ".pcbdoc")
    elif p.suffix.lower() == ".prjpcb":
        sch, pcb = project_documents(p)
    elif p.suffix.lower() == ".schdoc":
        sch = [p]
    else:
        pcb = [p]
    pdf = PDF(p.stem)
    if sch:
        render_schdocs(sch, pdf, title=p.stem)
    for f in pcb:
        render_pcbdoc(f, pdf)
    pdf.save(out)
    return out
