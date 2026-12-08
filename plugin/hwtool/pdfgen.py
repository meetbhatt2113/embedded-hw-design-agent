"""Dependency-free PDF output: schematic (.kicad_sch), PCB layout (.kicad_pcb) and Markdown documents.

If KiCad's kicad-cli is installed it is used for schematics/boards (full-fidelity plots); otherwise hwtool draws
them itself (symbols, pins, wires, labels / outline, pads, tracks, vias, zones, references).
"""
import datetime
import math
import re
import subprocess
import zlib
from pathlib import Path

from . import sexpr
from .sexpr import find, findall, val

PT = 72 / 25.4
PAPERS = {"A5": (210, 148), "A4": (297, 210), "A3": (420, 297), "A2": (594, 420), "A1": (841, 594),
          "A0": (1189, 841), "A": (279.4, 215.9), "B": (431.8, 279.4), "C": (558.8, 431.8), "D": (863.6, 558.8),
          "USLetter": (279.4, 215.9), "USLegal": (355.6, 215.9)}
FONTS = {"F1": "Helvetica", "F2": "Helvetica-Bold", "F3": "Courier"}


# --------------------------------------------------------------------------- PDF writer
class Page:
    def __init__(self, w_mm, h_mm):
        self.w, self.h, self.ops = w_mm, h_mm, []

    def _p(self, x, y):
        return f"{x * PT:.2f} {(self.h - y) * PT:.2f}"

    def _style(self, width, color, fill=None):
        r, g, b = color
        s = f"{width * PT:.2f} w {r:.3f} {g:.3f} {b:.3f} RG 1 J 1 j"
        if fill:
            s += f" {fill[0]:.3f} {fill[1]:.3f} {fill[2]:.3f} rg"
        return s

    def polyline(self, pts, width=0.15, color=(0, 0, 0), closed=False, fill=None, dash=None):
        if len(pts) < 2:
            return
        path = f"{self._p(*pts[0])} m " + " ".join(f"{self._p(*p)} l" for p in pts[1:])
        op = ("b" if fill else "s") if closed else "S"
        if fill and width == 0:
            op = "f"
        d = f" [{dash[0] * PT:.2f} {dash[1] * PT:.2f}] 0 d 0 J" if dash else ""
        self.ops.append(f"q {self._style(width, color, fill)}{d} {path} {op} Q")

    def line(self, x1, y1, x2, y2, width=0.15, color=(0, 0, 0)):
        self.polyline([(x1, y1), (x2, y2)], width, color)

    def rect(self, x1, y1, x2, y2, width=0.15, color=(0, 0, 0), fill=None, dash=None):
        self.polyline([(x1, y1), (x2, y1), (x2, y2), (x1, y2)], width, color, True, fill, dash)

    def circle(self, cx, cy, r, width=0.15, color=(0, 0, 0), fill=None, n=28):
        pts = [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]
        self.polyline(pts, width, color, True, fill)

    def text(self, x, y, s, size=1.27, angle=0.0, align="left", font="F1", color=(0, 0, 0), valign="bottom"):
        s = str(s)
        if not s:
            return
        size_pt = size * PT * 1.1
        width = len(s) * size * (0.6 if font == "F3" else 0.55) * 1.1
        dx = {"left": 0, "center": -width / 2, "right": -width}.get(align, 0)
        dy = {"bottom": 0, "center": size * 0.4, "top": size * 0.85}.get(valign, 0)
        a = math.radians(angle)
        c, si = math.cos(a), math.sin(a)
        ox, oy = x + dx * c + dy * si, y - dx * si + dy * c  # page mm (y down); angle is CCW on screen
        enc = s.encode("latin-1", "replace").decode("latin-1")
        enc = enc.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        r, g, b = color
        self.ops.append(f"q BT {r:.3f} {g:.3f} {b:.3f} rg /{font} {size_pt:.2f} Tf {c:.4f} {si:.4f} {-si:.4f} {c:.4f} "
                        f"{self._p(ox, oy)} Tm ({enc}) Tj ET Q")


class PDF:
    def __init__(self, title="hwtool"):
        self.pages, self.title = [], title

    def page(self, w_mm, h_mm):
        p = Page(w_mm, h_mm)
        self.pages.append(p)
        return p

    def save(self, path):
        objs = []  # (num, bytes)

        def add(b):
            objs.append(b if isinstance(b, bytes) else b.encode("latin-1"))
            return len(objs)

        cat = add("")  # placeholder
        pages_num = add("")
        font_nums = {k: add(f"<< /Type /Font /Subtype /Type1 /BaseFont /{v} /Encoding /WinAnsiEncoding >>")
                     for k, v in FONTS.items()}
        fonts = " ".join(f"/{k} {n} 0 R" for k, n in font_nums.items())
        kids = []
        for p in self.pages:
            data = zlib.compress("\n".join(p.ops).encode("latin-1", "replace"))
            cs = add(f"<< /Length {len(data)} /Filter /FlateDecode >>\nstream\n".encode() + data + b"\nendstream")
            kids.append(add(f"<< /Type /Page /Parent {pages_num} 0 R /MediaBox [0 0 {p.w * PT:.2f} {p.h * PT:.2f}] "
                            f"/Resources << /Font << {fonts} >> >> /Contents {cs} 0 R >>"))
        objs[cat - 1] = f"<< /Type /Catalog /Pages {pages_num} 0 R >>".encode()
        objs[pages_num - 1] = (f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] "
                               f"/Count {len(kids)} >>").encode()
        title = self.title.encode("latin-1", "replace").decode("latin-1").replace("(", "").replace(")", "")
        info = add(f"<< /Title ({title}) /Producer (hwtool) >>")
        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offs = []
        for i, b in enumerate(objs, 1):
            offs.append(len(out))
            out += f"{i} 0 obj\n".encode() + b + b"\nendobj\n"
        xref = len(out)
        out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
        out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offs)
        out += f"trailer\n<< /Size {len(objs) + 1} /Root {cat} 0 R /Info {info} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
        Path(path).write_bytes(bytes(out))


# --------------------------------------------------------------------------- helpers
def _f(x, d=0.0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return d


def _hidden(node):
    eff = find(node, "effects") if node else None
    if eff is None:
        return False
    return "hide" in eff[1:] or val(eff, "hide") == "yes"


def _arc_pts(a, m, b, n=16):
    (ax, ay), (mx, my), (bx, by) = a, m, b
    d = 2 * (ax * (my - by) + mx * (by - ay) + bx * (ay - my))
    if abs(d) < 1e-9:
        return [a, b]
    ux = ((ax ** 2 + ay ** 2) * (my - by) + (mx ** 2 + my ** 2) * (by - ay) + (bx ** 2 + by ** 2) * (ay - my)) / d
    uy = ((ax ** 2 + ay ** 2) * (bx - mx) + (mx ** 2 + my ** 2) * (ax - bx) + (bx ** 2 + by ** 2) * (mx - ax)) / d
    r = math.hypot(ax - ux, ay - uy)
    t0, tm, t1 = (math.atan2(p[1] - uy, p[0] - ux) for p in (a, m, b))

    def norm(t):
        return (t - t0) % (2 * math.pi)

    span = norm(t1)
    if norm(tm) > span:
        span -= 2 * math.pi
    return [(ux + r * math.cos(t0 + span * i / n), uy + r * math.sin(t0 + span * i / n)) for i in range(n + 1)]


def _xy(node, key):
    c = find(node, key)
    return (_f(c[1]), _f(c[2])) if c else None


PAPER_NAMES = {(297, 210): "A4", (420, 297): "A3", (594, 420): "A2", (841, 594): "A1", (1189, 841): "A0",
               (279.4, 215.9): "A", (431.8, 279.4): "B", (558.8, 431.8): "C", (863.6, 558.8): "D"}
FRAME = (0.15, 0.15, 0.15)
CAPTION = (0.35, 0.35, 0.35)


def _paper_name(W, H):
    for (w, h), nm in PAPER_NAMES.items():
        if abs(w - max(W, H)) < 1 and abs(h - min(W, H)) < 1:
            return nm
    return "User"


def frame_pro(pg, W, H, tb):
    """Zone border (1..N across, A..M down) and a full title block.
    tb keys: title, company, date, rev, doc, size, sheet, drawn, checked, page_title, file, note."""
    o, i = 5.0, 10.0
    pg.rect(o, o, W - o, H - o, 0.35, FRAME)
    pg.rect(i, i, W - i, H - i, 0.25, FRAME)
    nx, ny = max(2, round((W - 2 * i) / 50)), max(2, round((H - 2 * i) / 50))
    zw, zh = (W - 2 * i) / nx, (H - 2 * i) / ny
    for k in range(nx):
        x = i + k * zw
        if k:
            for y1, y2 in ((o, i), (H - i, H - o)):
                pg.line(x, y1, x, y2, 0.2, FRAME)
        for yy in (o + 3.4, H - o - 1.3):
            pg.text(x + zw / 2, yy, str(k + 1), 2.0, align="center", color=FRAME)
    for k in range(ny):
        y = i + k * zh
        if k:
            for x1, x2 in ((o, i), (W - i, W - o)):
                pg.line(x1, y, x2, y, 0.2, FRAME)
        for xx in (o + 2.5, W - o - 2.5):
            pg.text(xx, y + zh / 2, chr(65 + k), 2.0, align="center", valign="center", color=FRAME)
    # title block: 180 x 36 mm in the bottom-right corner of the inner border
    x2, y2 = W - i, H - i
    x1, y1 = x2 - 180, y2 - 36
    pg.rect(x1, y1, x2, y2, 0.35, FRAME, fill=(1, 1, 1))
    rows = [y1, y1 + 8, y1 + 18, y1 + 24, y1 + 30, y2]
    for y in rows[1:-1]:
        pg.line(x1, y, x2, y, 0.2, FRAME)

    def cell(xa, xb, ya, yb, cap, value, size=2.2, bold=False):
        if xa > x1 + 0.01:
            pg.line(xa, ya, xa, yb, 0.2, FRAME)
        pg.text(xa + 1.2, ya + 2.3, cap, 1.35, color=CAPTION)
        if value:
            maxc = int((xb - xa - 3) / (size * 0.58)) or 1
            pg.text(xa + 1.2, yb - 1.2, str(value)[:maxc], size, font="F2" if bold else "F1")

    cell(x1, x2, rows[0], rows[1], "", "", 3.0)
    pg.text(x1 + 2, rows[1] - 2.2, (tb.get("company") or "")[:60], 3.0, font="F2", color=(0, 0, 0.45))
    pg.text(x2 - 2, rows[1] - 2.2, tb.get("note", "")[:70], 1.6, align="right", color=CAPTION)
    cell(x1, x2, rows[1], rows[2], "Title", tb.get("title", ""), 3.4, True)
    cell(x1, x1 + 22, rows[2], rows[3], "Size", tb.get("size", ""), 2.4, True)
    cell(x1 + 22, x2 - 28, rows[2], rows[3], "Document Number", tb.get("doc", ""), 2.2)
    cell(x2 - 28, x2, rows[2], rows[3], "Rev", tb.get("rev", ""), 2.6, True)
    cell(x1, x1 + 40, rows[3], rows[4], "Date", tb.get("date", ""))
    cell(x1 + 40, x1 + 80, rows[3], rows[4], "Sheet", tb.get("sheet", ""), 2.2, True)
    cell(x1 + 80, x1 + 130, rows[3], rows[4], "Drawn", tb.get("drawn", ""))
    cell(x1 + 130, x2, rows[3], rows[4], "Checked", tb.get("checked", ""))
    cell(x1, x1 + 110, rows[4], rows[5], "Sheet name", tb.get("page_title", ""), 2.0)
    cell(x1 + 110, x2, rows[4], rows[5], "File", tb.get("file", ""), 1.7)


# --------------------------------------------------------------------------- schematic
BODY = (0.0, 0.0, 0.52)           # symbol outlines
BODY_FILL = (1.0, 1.0, 0.93)      # IC body fill (subtle)
PIN = (0.55, 0.0, 0.0)            # pin lines and numbers
PIN_NAME = (0.0, 0.0, 0.52)
REF_COLOR = (0.0, 0.0, 0.52)
VALUE_COLOR = (0.1, 0.1, 0.1)
WIRE_COLOR = (0.6, 0.0, 0.0)
NET_COLOR = (0.85, 0.0, 0.0)
POWER_COLOR = (0.8, 0.0, 0.0)
GLOBAL_COLOR = (0.55, 0.0, 0.55)
NC_COLOR = (0.0, 0.0, 0.8)
SYM_COLOR = BODY  # kept for callers


def _effects(node):
    """(size, bold, color, justify) of an (effects ...) node."""
    eff = find(node, "effects") if node else None
    size, bold, color, just = 1.27, False, None, ""
    if eff:
        font = find(eff, "font") or ["font"]
        sz = find(font, "size")
        if sz:
            size = _f(sz[1], 1.27)
        bold = "bold" in font or val(font, "bold") == "yes"
        col = find(font, "color")
        if col and len(col) >= 4 and not all(_f(c) == 0 for c in col[1:5]):
            color = (_f(col[1]) / 255, _f(col[2]) / 255, _f(col[3]) / 255)
        j = find(eff, "justify")
        if j:
            just = " ".join(str(x) for x in j[1:])
    return size, bold, color, just


def _stroke_info(node):
    st = find(node, "stroke") or ["stroke"]
    w = _f(val(st, "width"), 0) or 0.254
    dashed = val(st, "type") in ("dash", "dot", "dash_dot", "dash_dot_dot")
    col = find(st, "color")
    color = None
    if col and len(col) >= 4 and not all(_f(c) == 0 for c in col[1:5]):
        color = (_f(col[1]) / 255, _f(col[2]) / 255, _f(col[3]) / 255)
    return w, dashed, color


def _load_sheet(path):
    root = sexpr.parse(Path(path).read_text(encoding="utf-8", errors="replace"))
    subs = []
    for sh in findall(root, "sheet"):
        props = {p[1]: p[2] for p in findall(sh, "property") if len(p) > 2}
        sf = props.get("Sheetfile", props.get("Sheet file", ""))
        if sf:
            subs.append((Path(path).parent / sf, props.get("Sheetname", props.get("Sheet name", sf))))
    return root, subs


RED = (0.85, 0.0, 0.0)


def _mark_box(pg, x1, y1, x2, y2, nums, pad=1.6):
    """Red ring around a flagged object plus a numbered bubble (redline review)."""
    x1, y1, x2, y2 = x1 - pad, y1 - pad, x2 + pad, y2 + pad
    cx, cy, rx, ry = (x1 + x2) / 2, (y1 + y2) / 2, (x2 - x1) / 2 * 1.2, (y2 - y1) / 2 * 1.25
    pts = [(cx + rx * math.cos(t / 36 * 2 * math.pi), cy + ry * math.sin(t / 36 * 2 * math.pi)) for t in range(37)]
    pg.polyline(pts, 0.45, RED)
    label = ",".join(str(n) for n in sorted(set(nums))[:6]) + ("+" if len(set(nums)) > 6 else "")
    bx, by = cx + rx * 0.75, cy - ry * 0.85
    w = max(4.2, len(label) * 1.6 + 2.0)
    pg.polyline([(bx, by - 2.1), (bx + w, by - 2.1), (bx + w, by + 2.1), (bx, by + 2.1)], 0, RED, True, RED)
    pg.text(bx + w / 2, by, label, 2.4, align="center", valign="center", font="F2", color=(1, 1, 1))


def _inst_bbox(lib, X, Y, rot, mirror, unit, xf):
    pts = []
    for sub in findall(lib, "symbol"):
        m = re.search(r"_(\d+)_(\d+)$", str(sub[1]))
        if m and (int(m.group(1)) not in (0, unit) or int(m.group(2)) not in (0, 1)):
            continue
        for g in sub[2:]:
            if not isinstance(g, list):
                continue
            for k in ("start", "end", "mid", "center"):
                c = _xy(g, k)
                if c:
                    pts.append(c)
            if g[0] == "circle" and _xy(g, "center"):
                (cx, cy), r = _xy(g, "center"), _f(val(g, "radius"))
                pts += [(cx - r, cy - r), (cx + r, cy + r)]
            for q in findall(find(g, "pts") or ["p"], "xy"):
                pts.append((_f(q[1]), _f(q[2])))
            if g[0] == "pin" and find(g, "at"):
                at = find(g, "at")
                pts.append((_f(at[1]), _f(at[2])))
    if not pts:
        return None
    tp = [xf(x, y, X, Y, rot, mirror) for x, y in pts]
    return min(p[0] for p in tp), min(p[1] for p in tp), max(p[0] for p in tp), max(p[1] for p in tp)


def _draw_sheet(pdf, path, root, sheet_no, sheet_total, sheet_name, marks=None):
    paper = find(root, "paper")
    if paper and paper[1] == "User":
        W, H = _f(paper[2]), _f(paper[3])
    else:
        W, H = PAPERS.get(paper[1] if paper else "A4", (297, 210))
        if paper and "portrait" in paper:
            W, H = H, W
    pg = pdf.page(W, H)
    tb = find(root, "title_block") or ["title_block"]
    com = {int(_f(c[1])): c[2] for c in findall(tb, "comment") if len(c) > 2}
    generated = any("hwtool" in str(v) for v in com.values())
    info = {"title": val(tb, "title", "") or Path(path).stem, "company": val(tb, "company", "") or "",
            "date": val(tb, "date", "") or "", "rev": val(tb, "rev", "") or "", "size": _paper_name(W, H),
            "sheet": f"{sheet_no} of {sheet_total}", "file": Path(path).name,
            "page_title": (com.get(5) if generated else "") or sheet_name,
            "doc": com.get(4, "") if generated else "", "drawn": com.get(2, "") if generated else "",
            "checked": com.get(3, "") if generated else "",
            "note": com.get(1, "") if generated or 1 in com else ""}
    libs = {s[1]: s for s in findall(find(root, "lib_symbols") or ["x"], "symbol")}

    def xf(px, py, X, Y, rot, mirror):
        x, y = px, -py
        if mirror == "x":
            y = -y
        elif mirror == "y":
            x = -x
        a = math.radians(rot)
        return X + x * math.cos(a) + y * math.sin(a), Y - x * math.sin(a) + y * math.cos(a)

    # sheet graphics first (block frames sit under everything else)
    for r in findall(root, "rectangle"):
        (x1, y1), (x2, y2) = _xy(r, "start"), _xy(r, "end")
        w, dashed, color = _stroke_info(r)
        pg.rect(x1, y1, x2, y2, w, color or (0.4, 0.4, 0.4), dash=(2.0, 1.2) if dashed else None)
    for pl in findall(root, "polyline"):
        pts = [(_f(p[1]), _f(p[2])) for p in findall(find(pl, "pts") or ["p"], "xy")]
        w, dashed, color = _stroke_info(pl)
        pg.polyline(pts, w, color or (0.3, 0.3, 0.3), dash=(2.0, 1.2) if dashed else None)
    for sh in findall(root, "sheet"):
        (x, y), sz = _xy(sh, "at"), find(sh, "size")
        w_, h_ = _f(sz[1]), _f(sz[2])
        pg.rect(x, y, x + w_, y + h_, 0.3, (0.5, 0.0, 0.5), fill=(1, 1, 0.9))
        props = {p[1]: p[2] for p in findall(sh, "property") if len(p) > 2}
        name = props.get("Sheetname", props.get("Sheet name", ""))
        pg.text(x, y - 0.8, name, 1.8, font="F2", color=(0.5, 0, 0.5))
        sf = props.get("Sheetfile", props.get("Sheet file", ""))
        pg.text(x, y + h_ + 2.2, sf, 1.2, color=(0.5, 0, 0.5))
        for sp in findall(sh, "pin"):
            pat = find(sp, "at")
            if pat:
                pg.text(_f(pat[1]) + 1, _f(pat[2]), sp[1], 1.2, valign="center", color=(0.5, 0, 0.5))
    for w in findall(root, "wire"):
        pts = [(_f(p[1]), _f(p[2])) for p in findall(find(w, "pts"), "xy")]
        pg.polyline(pts, 0.22, WIRE_COLOR)
    for b in findall(root, "bus"):
        pts = [(_f(p[1]), _f(p[2])) for p in findall(find(b, "pts"), "xy")]
        pg.polyline(pts, 0.6, (0, 0, 0.6))

    for inst in findall(root, "symbol"):
        lib = libs.get(val(inst, "lib_id"))
        at = find(inst, "at")
        X, Y, rot = _f(at[1]), _f(at[2]), _f(at[3]) if len(at) > 3 else 0
        mirror, unit = val(inst, "mirror"), int(_f(val(inst, "unit", 1), 1))
        is_power = lib is not None and find(lib, "power") is not None
        body_col = POWER_COLOR if is_power else BODY
        if lib is not None:
            hide_names = any(isinstance(x, list) and x[0] == "pin_names" and ("hide" in x or val(x, "hide") == "yes")
                             for x in lib)
            hide_nums = any(isinstance(x, list) and x[0] == "pin_numbers" and ("hide" in x or val(x, "hide") == "yes")
                            for x in lib)
            T = lambda px, py: xf(px, py, X, Y, rot, mirror)  # noqa: E731
            for sub in findall(lib, "symbol"):
                m = re.search(r"_(\d+)_(\d+)$", str(sub[1]))
                if m and (int(m.group(1)) not in (0, unit) or int(m.group(2)) not in (0, 1)):
                    continue
                for g in sub[2:]:
                    if not isinstance(g, list):
                        continue
                    ftype = val(find(g, "fill") or ["f"], "type") or "none"
                    fillc = BODY_FILL if ftype == "background" else body_col if ftype == "outline" else None
                    sw = max(_f(val(find(g, "stroke") or ["s"], "width"), 0), 0.2)
                    if g[0] == "rectangle":
                        (x1, y1), (x2, y2) = _xy(g, "start"), _xy(g, "end")
                        pg.polyline([T(x1, y1), T(x2, y1), T(x2, y2), T(x1, y2)], sw, body_col, True, fillc)
                    elif g[0] == "polyline":
                        pts = [T(_f(p[1]), _f(p[2])) for p in findall(find(g, "pts") or ["p"], "xy")]
                        closed = len(pts) > 2 and pts[0] == pts[-1]
                        pg.polyline(pts, sw, body_col, closed, fillc if closed else None)
                    elif g[0] == "circle":
                        cx, cy = T(*_xy(g, "center"))
                        pg.circle(cx, cy, _f(val(g, "radius")), sw, body_col, fillc)
                    elif g[0] == "arc" and find(g, "mid"):
                        pts = _arc_pts(_xy(g, "start"), _xy(g, "mid"), _xy(g, "end"))
                        pg.polyline([T(*p) for p in pts], sw, body_col)
                    elif g[0] == "text" and not _hidden(g):
                        tat = find(g, "at")
                        tx, ty = T(_f(tat[1]), _f(tat[2]))
                        pg.text(tx, ty, g[1], 1.27, align="center", valign="center", color=body_col)
                    elif g[0] == "pin":
                        if "hide" in g or val(g, "hide") == "yes":
                            continue
                        pat = find(g, "at")
                        px, py, pa = _f(pat[1]), _f(pat[2]), _f(pat[3]) if len(pat) > 3 else 0
                        L = _f(val(g, "length"), 2.54)
                        ex, ey = px + L * math.cos(math.radians(pa)), py + L * math.sin(math.radians(pa))
                        (sx, sy), (tx, ty) = T(px, py), T(ex, ey)
                        pg.line(sx, sy, tx, ty, 0.22, PIN)
                        dx, dy = tx - sx, ty - sy
                        ln = math.hypot(dx, dy) or 1
                        ux, uy = dx / ln, dy / ln
                        horiz = abs(ux) >= abs(uy)
                        name, num = val(g, "name", ""), val(g, "number", "")
                        if name and name != "~" and not hide_names:
                            name = name.replace("~{", "/").replace("}", "")
                            nx, ny = tx + ux * 0.75, ty + uy * 0.75
                            if horiz:
                                pg.text(nx, ny, name, 1.2, align="left" if ux > 0 else "right", valign="center",
                                        color=PIN_NAME)
                            else:
                                pg.text(nx, ny, name, 1.2, 90, "left" if uy < 0 else "right", valign="center",
                                        color=PIN_NAME)
                        if num and not hide_nums:
                            mx, my = (sx + tx) / 2, (sy + ty) / 2
                            if horiz:
                                pg.text(mx, my - 0.4, num, 1.05, align="center", color=PIN)
                            else:
                                pg.text(mx - 0.4, my, num, 1.05, 90, "center", color=PIN)
        for prop in findall(inst, "property"):
            if prop[1] not in ("Reference", "Value") or _hidden(prop) or len(prop) < 3:
                continue
            pat = find(prop, "at")
            if not pat:
                continue
            size, bold, color, just = _effects(prop)
            ang = _f(pat[3]) if len(pat) > 3 else 0
            align = "left" if "left" in just else "right" if "right" in just else "center"
            is_ref = prop[1] == "Reference"
            col = color or (VALUE_COLOR if is_power else REF_COLOR if is_ref else VALUE_COLOR)
            pg.text(_f(pat[1]), _f(pat[2]), prop[2], size, ang if ang in (0, 90, 180, 270) and ang != 180 else 0,
                    align, "F2" if (is_ref or bold) else "F1", col, valign="center")
        if val(inst, "dnp") == "yes" and lib is not None:
            x1, y1 = xf(0, 0, X, Y, rot, mirror)
            pg.line(x1 - 2.5, y1 - 2.5, x1 + 2.5, y1 + 2.5, 0.35, (0.85, 0, 0))
            pg.line(x1 - 2.5, y1 + 2.5, x1 + 2.5, y1 - 2.5, 0.35, (0.85, 0, 0))
    for j in findall(root, "junction"):
        x, y = _xy(j, "at")
        pg.circle(x, y, 0.5, 0, WIRE_COLOR, WIRE_COLOR, 12)
    for nc in findall(root, "no_connect"):
        x, y = _xy(nc, "at")
        pg.line(x - 0.8, y - 0.8, x + 0.8, y + 0.8, 0.25, NC_COLOR)
        pg.line(x - 0.8, y + 0.8, x + 0.8, y - 0.8, 0.25, NC_COLOR)
    for kind in ("label", "global_label", "hierarchical_label"):
        for lb in findall(root, kind):
            at = find(lb, "at")
            x, y, a = _f(at[1]), _f(at[2]), _f(at[3]) if len(at) > 3 else 0
            txt = lb[1].replace("~{", "/").replace("}", "")
            size = _effects(lb)[0]
            if kind == "label":
                if a in (0, 180):
                    pg.text(x, y - 0.45, txt, size, 0, "left" if a == 0 else "right", color=NET_COLOR)
                else:
                    pg.text(x - 0.45, y, txt, size, 90, "left" if a == 90 else "right", color=NET_COLOR)
                continue
            col = GLOBAL_COLOR if kind == "global_label" else (0.6, 0.35, 0.0)
            L = len(txt) * size * 0.62 + 1.6
            hh = size * 0.75
            s_ = 1 if a in (0, 90) else -1
            if a in (0, 180):
                pts = [(x, y), (x + s_ * hh, y - hh), (x + s_ * (L + hh), y - hh), (x + s_ * (L + 2 * hh), y),
                       (x + s_ * (L + hh), y + hh), (x + s_ * hh, y + hh), (x, y)]
                pg.polyline(pts, 0.2, col, True)
                pg.text(x + s_ * (hh + 0.8), y, txt, size, 0, "left" if s_ > 0 else "right", color=col,
                        valign="center")
            else:
                pts = [(x, y), (x - hh, y - s_ * hh), (x - hh, y - s_ * (L + hh)), (x, y - s_ * (L + 2 * hh)),
                       (x + hh, y - s_ * (L + hh)), (x + hh, y - s_ * hh), (x, y)]
                pg.polyline(pts, 0.2, col, True)
                pg.text(x, y - s_ * (hh + 0.8), txt, size, 90, "left" if s_ > 0 else "right", color=col,
                        valign="center")
    for t in findall(root, "text"):
        at = find(t, "at")
        if at and not _hidden(t):
            size, bold, color, just = _effects(t)
            align = "right" if "right" in just else "center" if ("left" not in just and just and
                                                                    "bottom" not in just) else "left"
            for k, line in enumerate(str(t[1]).split("\n")):
                pg.text(_f(at[1]), _f(at[2]) + k * size * 1.5, line, size, _f(at[3]) if len(at) > 3 else 0, align,
                        "F2" if bold else "F1", color or (0, 0, 0))
    if marks:
        for inst in findall(root, "symbol"):
            props = {q[1]: q[2] for q in findall(inst, "property") if len(q) > 2}
            nums = marks.get("refs", {}).get(props.get("Reference", ""))
            lib = libs.get(val(inst, "lib_id"))
            if not nums or lib is None:
                continue
            at = find(inst, "at")
            bb = _inst_bbox(lib, _f(at[1]), _f(at[2]), _f(at[3]) if len(at) > 3 else 0, val(inst, "mirror"),
                            int(_f(val(inst, "unit", 1), 1)), xf)
            if bb:
                _mark_box(pg, *bb, nums)
        done = set()
        for kind in ("label", "global_label", "hierarchical_label"):
            for lb in findall(root, kind):
                nums = marks.get("nets", {}).get(lb[1])
                if not nums or (lb[1], kind) in done:
                    continue
                done.add((lb[1], kind))
                x, y = _xy(lb, "at")
                _mark_box(pg, x - 0.5, y - 1.2, x + len(lb[1]) * 0.8, y + 0.4, nums, pad=0.8)
        pg.text(15, 14.5, "REDLINE: numbered red marks refer to the review findings list at the end of this document.",
                2.2, font="F2", color=RED)
    frame_pro(pg, W, H, info)


def render_schematic(sch_path, out_pdf, marks=None, pdf=None):
    """All sheets of a KiCad schematic. With pdf given, pages are added to it (not saved)."""
    own = pdf is None
    pdf = pdf or PDF(Path(sch_path).stem)
    sheets, queue, seen = [], [(Path(sch_path), "Root")], set()
    while queue:  # collect every sheet first so each page can say "Sheet n of N"
        p, name = queue.pop(0)
        if p.resolve() in seen or not p.exists():
            continue
        seen.add(p.resolve())
        root, subs = _load_sheet(p)
        sheets.append((p, root, name))
        queue += subs
    for k, (p, root, name) in enumerate(sheets, 1):
        _draw_sheet(pdf, p, root, k, len(sheets), name if k > 1 else "", marks)
    if own:
        pdf.save(out_pdf)
    return out_pdf


def _frame(pg, W, H, title, sub, date, rev, sheet):
    frame_pro(pg, W, H, {"title": title, "page_title": sub, "date": date, "rev": rev, "sheet": sheet,
                         "size": _paper_name(W, H)})


# --------------------------------------------------------------------------- PCB
LAYER_COLORS = {"F.Cu": (0.78, 0.2, 0.2), "B.Cu": (0.2, 0.35, 0.85), "in": (0.85, 0.65, 0.1)}
INNER_COLORS = [(0.85, 0.6, 0.05), (0.1, 0.6, 0.3), (0.6, 0.2, 0.7), (0.1, 0.55, 0.65)]
SCALES = [20, 10, 8, 5, 4, 3, 2.5, 2, 1.5, 1, 0.75, 0.5, 0.4, 0.25, 0.2, 0.1]
OUTLINE = (0.0, 0.0, 0.0)
FAB = (0.25, 0.25, 0.3)
PAD_GREY = (0.72, 0.72, 0.72)
DIM = (0.0, 0.0, 0.55)


def _layer_color(lyr):
    if lyr in LAYER_COLORS:
        return LAYER_COLORS[lyr]
    m = re.match(r"In(\d+)\.Cu", lyr or "")
    return INNER_COLORS[(int(m.group(1)) - 1) % len(INNER_COLORS)] if m else LAYER_COLORS["in"]


def _fp_xf(fx, fy, frot):
    a = math.radians(frot)
    ca, sa = math.cos(a), math.sin(a)
    return lambda x, y: (fx + x * ca + y * sa, fy - x * sa + y * ca)


def _graphic_pts(g, T):
    """Footprint/board graphic -> list of polylines (board coords)."""
    kind = g[0]
    if kind in ("fp_line", "gr_line"):
        a, b = _xy(g, "start"), _xy(g, "end")
        return [[T(*a), T(*b)]] if a and b else []
    if kind in ("fp_rect", "gr_rect"):
        (x1, y1), (x2, y2) = _xy(g, "start"), _xy(g, "end")
        return [[T(x1, y1), T(x2, y1), T(x2, y2), T(x1, y2), T(x1, y1)]]
    if kind in ("fp_circle", "gr_circle"):
        c, e = _xy(g, "center"), _xy(g, "end")
        r = math.hypot(e[0] - c[0], e[1] - c[1])
        return [[T(c[0] + r * math.cos(t / 24 * 2 * math.pi), c[1] + r * math.sin(t / 24 * 2 * math.pi))
                 for t in range(25)]]
    if kind in ("fp_arc", "gr_arc") and find(g, "mid"):
        return [[T(*p) for p in _arc_pts(_xy(g, "start"), _xy(g, "mid"), _xy(g, "end"))]]
    if kind in ("fp_poly", "gr_poly"):
        pts = [T(_f(p[1]), _f(p[2])) for p in findall(find(g, "pts") or ["p"], "xy")]
        return [pts + pts[:1]] if pts else []
    return []


def _load_board(pcb_path):
    root = sexpr.parse(Path(pcb_path).read_text(encoding="utf-8", errors="replace"))
    nets = {n[1]: n[2] for n in findall(root, "net") if len(n) > 2}
    B = {"edges": [], "fps": [], "tracks": [], "arcs": [], "vias": [], "zones": [], "padnets": {}, "nets": nets,
         "thickness": _f(val(find(root, "general") or ["g"], "thickness"), 1.6), "board_text": []}
    layers = find(root, "layers")
    B["copper"] = [l[1] for l in (layers[1:] if layers else []) if isinstance(l, list) and len(l) > 1
                   and str(l[1]).endswith(".Cu")] or ["F.Cu", "B.Cu"]
    order = {"F.Cu": -1, "B.Cu": 999}
    B["copper"].sort(key=lambda l: order.get(l, int(re.sub(r"\D", "", l) or 0)))
    tb = find(root, "title_block") or ["tb"]
    B["title"] = val(tb, "title", "") or Path(pcb_path).stem
    B["rev"], B["company"], B["date"] = val(tb, "rev", "") or "", val(tb, "company", "") or "", val(tb, "date", "") or ""
    xs, ys = [], []
    for kind in ("gr_line", "gr_arc", "gr_rect", "gr_circle", "gr_poly"):
        for g in findall(root, kind):
            if val(g, "layer") == "Edge.Cuts":
                for pl in _graphic_pts(g, lambda x, y: (x, y)):
                    B["edges"].append(pl)
                    xs += [p[0] for p in pl]
                    ys += [p[1] for p in pl]
    for t in findall(root, "gr_text"):
        if val(t, "layer") in ("F.SilkS", "F.Silkscreen") and find(t, "at"):
            B["board_text"].append((t[1], _xy(t, "at")))
    for fp in findall(root, "footprint") + findall(root, "module"):
        at = find(fp, "at")
        fx, fy, frot = _f(at[1]), _f(at[2]), _f(at[3]) if len(at) > 3 else 0
        T = _fp_xf(fx, fy, frot)
        props = {p[1]: p[2] for p in findall(fp, "property") if len(p) > 2}
        for t in findall(fp, "fp_text"):
            if len(t) > 2 and t[1] in ("reference", "value"):
                props.setdefault(t[1].capitalize(), t[2])
        side = val(fp, "layer", "F.Cu")
        F = {"ref": props.get("Reference", "?"), "value": props.get("Value", ""), "x": fx, "y": fy, "rot": frot,
             "side": side, "pads": [], "fab": [], "silk": [], "crt": []}
        for g in fp[1:]:
            if not isinstance(g, list) or not str(g[0]).startswith("fp_") or g[0] == "fp_text":
                continue
            lyr = val(g, "layer", "")
            bucket = "fab" if lyr.endswith(".Fab") else "silk" if (lyr.endswith(".SilkS") or lyr.endswith(
                ".Silkscreen")) else "crt" if (lyr.endswith(".CrtYd") or lyr.endswith(".Courtyard")) else None
            if bucket:
                F[bucket] += _graphic_pts(g, T)
        for p in findall(fp, "pad"):
            pat, sz = find(p, "at"), find(p, "size") or ["s", 0, 0]
            px, py = T(_f(pat[1]), _f(pat[2]))
            prot = _f(pat[3]) if len(pat) > 3 else frot
            lyr = tuple(find(p, "layers")[1:]) if find(p, "layers") else ()
            drill = find(p, "drill")
            dval = 0.0
            if drill and len(drill) > 1:
                dv = [x for x in drill[1:] if not isinstance(x, list) and x != "oval"]
                dval = _f(dv[0]) if dv else 0.0
            net = ""
            pn = find(p, "net")
            if pn is not None and len(pn) > 1:
                net = pn[2] if len(pn) > 2 else nets.get(pn[1], pn[1])
                B["padnets"].setdefault(net, []).append((px, py))
            F["pads"].append({"num": str(p[1]), "x": px, "y": py, "w": _f(sz[1]), "h": _f(sz[2]), "rot": prot,
                              "shape": p[3] if len(p) > 3 else "rect", "layers": lyr, "drill": dval,
                              "plated": p[2] != "np_thru_hole", "net": net})
            if not xs:
                xs.append(px), ys.append(py)
        B["fps"].append(F)
    if not xs:
        xs, ys = [0, 100], [0, 100]
    for F in B["fps"]:
        xs.append(F["x"]), ys.append(F["y"])
    B["bbox"] = (min(xs), min(ys), max(xs), max(ys))
    B["tracks"] = [(_xy(s, "start"), _xy(s, "end"), _f(val(s, "width")), val(s, "layer", ""),
                    nets.get(val(s, "net"), val(s, "net"))) for s in findall(root, "segment")]
    B["arcs"] = [(_arc_pts(_xy(s, "start"), _xy(s, "mid"), _xy(s, "end")), _f(val(s, "width")), val(s, "layer", ""))
                 for s in findall(root, "arc") if find(s, "mid")]
    B["vias"] = [(_xy(v, "at"), _f(val(v, "size")), _f(val(v, "drill"))) for v in findall(root, "via")]
    for z in findall(root, "zone"):
        fills = findall(z, "filled_polygon")
        for fpoly in fills:
            B["zones"].append((val(fpoly, "layer", ""), [(_f(p[1]), _f(p[2])) for p in findall(find(fpoly, "pts"), "xy")],
                               True))
        if not fills:
            poly = find(z, "polygon")
            lyrs = find(z, "layers")
            for lyr in (lyrs[1:] if lyrs else [val(z, "layer", "")]):
                if poly:
                    B["zones"].append((lyr, [(_f(p[1]), _f(p[2])) for p in findall(find(poly, "pts"), "xy")], False))
    routed = {t[4] for t in B["tracks"]} | {nets.get(val(s, "net"), val(s, "net")) for s in findall(root, "arc")}
    rats = []
    for net, pts in B["padnets"].items():
        if not net or net in routed or len(pts) < 2:
            continue
        inside, todo = [pts[0]], pts[1:]
        while todo:  # Prim's minimum spanning tree
            best = min(((a, b) for a in inside for b in todo), key=lambda ab: math.dist(ab[0], ab[1]))
            rats.append((net, best[0], best[1]))
            inside.append(best[1])
            todo.remove(best[1])
    B["rats"] = rats
    return B


def _pad_poly(pd, T, sc, grow=0.0):
    w, h = pd["w"] + grow, pd["h"] + grow
    a = math.radians(pd["rot"])
    cx, cy = T(pd["x"], pd["y"])
    return [(cx + (sx * math.cos(a) + sy * math.sin(a)) * sc, cy + (-sx * math.sin(a) + sy * math.cos(a)) * sc)
            for sx, sy in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))]


def _draw_pad(pg, pd, T, sc, color):
    cx, cy = T(pd["x"], pd["y"])
    if pd["shape"] in ("circle",) or (pd["shape"] == "oval" and abs(pd["w"] - pd["h"]) < 1e-6):
        pg.circle(cx, cy, pd["w"] * sc / 2, 0, color, color, 16)
    elif pd["shape"] in ("oval", "roundrect"):
        w, h = pd["w"], pd["h"]
        r = min(w, h) / 2 * (1.0 if pd["shape"] == "oval" else 0.5)
        a = math.radians(pd["rot"])
        pts = []
        for (qx, qy, t0) in ((w / 2 - r, -h / 2 + r, -90), (w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90),
                             (-w / 2 + r, -h / 2 + r, 180)):
            for k in range(5):
                t = math.radians(t0 + k * 22.5)
                sx, sy = qx + r * math.cos(t), qy + r * math.sin(t)
                pts.append((cx + (sx * math.cos(a) + sy * math.sin(a)) * sc,
                            cy + (-sx * math.sin(a) + sy * math.cos(a)) * sc))
        pg.polyline(pts, 0, color, True, color)
    else:
        pg.polyline(_pad_poly(pd, T, sc), 0, color, True, color)
    if pd["drill"]:
        pg.circle(cx, cy, pd["drill"] * sc / 2, 0, (1, 1, 1), (1, 1, 1), 14)


def _arrow(pg, x, y, ux, uy, color, size=1.6):
    px, py = -uy, ux
    pg.polyline([(x, y), (x - ux * size + px * size * 0.3, y - uy * size + py * size * 0.3),
                 (x - ux * size - px * size * 0.3, y - uy * size - py * size * 0.3), (x, y)], 0, color, True, color)


def _dim_h(pg, x1, x2, y_obj, y_dim, text):
    for x in (x1, x2):
        pg.line(x, y_obj - 1 if y_dim < y_obj else y_obj + 1, x, y_dim - (1.5 if y_dim < y_obj else -1.5), 0.15, DIM)
    pg.line(x1, y_dim, x2, y_dim, 0.18, DIM)
    _arrow(pg, x1, y_dim, -1, 0, DIM)
    _arrow(pg, x2, y_dim, 1, 0, DIM)
    pg.text((x1 + x2) / 2, y_dim - 1.0, text, 2.5, align="center", font="F2", color=DIM)


def _dim_v(pg, y1, y2, x_obj, x_dim, text):
    for y in (y1, y2):
        pg.line(x_obj - 1 if x_dim < x_obj else x_obj + 1, y, x_dim - (1.5 if x_dim < x_obj else -1.5), y, 0.15, DIM)
    pg.line(x_dim, y1, x_dim, y2, 0.18, DIM)
    _arrow(pg, x_dim, y1, 0, -1, DIM)
    _arrow(pg, x_dim, y2, 0, 1, DIM)
    pg.text(x_dim - 1.0, (y1 + y2) / 2, text, 2.5, 90, "center", "F2", DIM)


DRILL_MARKS = ["circle_plus", "x", "square", "triangle", "diamond", "circle_dot", "hex", "star"]


def _drill_mark(pg, x, y, kind, s=1.2, color=(0, 0, 0)):
    if kind == "circle_plus":
        pg.circle(x, y, s, 0.15, color)
        pg.line(x - s, y, x + s, y, 0.15, color)
        pg.line(x, y - s, x, y + s, 0.15, color)
    elif kind == "x":
        pg.line(x - s, y - s, x + s, y + s, 0.2, color)
        pg.line(x - s, y + s, x + s, y - s, 0.2, color)
    elif kind == "square":
        pg.rect(x - s, y - s, x + s, y + s, 0.18, color)
    elif kind == "triangle":
        pg.polyline([(x, y - s), (x + s, y + s * 0.8), (x - s, y + s * 0.8)], 0.18, color, True)
    elif kind == "diamond":
        pg.polyline([(x, y - s), (x + s, y), (x, y + s), (x - s, y)], 0.18, color, True)
    elif kind == "circle_dot":
        pg.circle(x, y, s, 0.15, color)
        pg.circle(x, y, s * 0.3, 0, color, color, 8)
    elif kind == "hex":
        pg.polyline([(x + s * math.cos(math.pi / 3 * k), y + s * math.sin(math.pi / 3 * k)) for k in range(6)], 0.18,
                    color, True)
    else:
        for k in range(4):
            a = math.pi / 4 * k
            pg.line(x - s * math.cos(a), y - s * math.sin(a), x + s * math.cos(a), y + s * math.sin(a), 0.15, color)


def render_pcb(pcb_path, out_pdf, fab=None, marks=None, pdf=None, board=None):
    """Professional layout set: assembly top/bottom, every copper layer, fabrication drawing with drill table.
    board: an already-loaded board dict (e.g. from an Altium PcbDoc); pdf: add pages to it instead of saving."""
    B = board or _load_board(pcb_path)
    bx0, by0, bx1, by1 = B["bbox"]
    bw, bh = max(bx1 - bx0, 1), max(by1 - by0, 1)
    W, H = 420.0, 297.0
    area_w, area_h = W - 60, H - 36 - 10 - 45          # margins, dimension space, title block
    if bw * 1.0 <= 150 and bh <= 100:
        W, H = 297.0, 210.0
        area_w, area_h = W - 50, H - 36 - 10 - 40
    sc = next((s for s in SCALES if bw * s <= area_w and bh * s <= area_h), SCALES[-1])
    ox = 10 + 25 + (area_w - bw * sc) / 2
    oy = 10 + 20 + (area_h - bh * sc) / 2
    scale_txt = (f"{sc:g}:1" if sc >= 1 else f"1:{1 / sc:g}")

    def T(x, y):
        return ox + (x - bx0) * sc, oy + (y - by0) * sc

    def TM(x, y):  # bottom view: mirrored left-right
        return ox + (bx1 - x) * sc, oy + (y - by0) * sc

    has_bottom = any(F["side"].startswith("B.") for F in B["fps"])
    pages = [("Assembly drawing - top side", "asm", "F")]
    if has_bottom:
        pages.append(("Assembly drawing - bottom side (viewed from bottom)", "asm", "B"))
    for lyr in B["copper"]:
        nm = {"F.Cu": "Top copper (F.Cu)", "B.Cu": "Bottom copper (B.Cu), viewed from top"}.get(lyr, f"Inner copper ({lyr})")
        pages.append((nm, "cu", lyr))
    pages.append(("Fabrication drawing, drill table and notes", "fab", None))
    own = pdf is None
    pdf = pdf or PDF(Path(pcb_path).stem)
    date = B["date"] or datetime.date.today().isoformat()
    n_pages = len(pages)

    def outline(pg, TT, w=0.45):
        for pts in B["edges"]:
            pg.polyline([TT(*p) for p in pts], w, OUTLINE)
        if not B["edges"]:
            pg.rect(*TT(bx0, by0), *TT(bx1, by1), 0.3, OUTLINE, dash=(2, 1))

    def dims(pg, TT=None):
        TT = TT or T
        x1, y1 = TT(bx0, by0)
        x2, y2 = TT(bx1, by1)
        _dim_h(pg, x1, x2, y1, y1 - 9, f"{bw:.2f} mm")
        _dim_v(pg, y1, y2, x1, x1 - 9, f"{bh:.2f} mm")

    for k, (title, kind, arg) in enumerate(pages, 1):
        pg = pdf.page(W, H)
        page_scale = scale_txt
        if kind == "asm":
            TT = T if arg == "F" else TM
            side = "F." if arg == "F" else "B."
            for F in B["fps"]:
                on = F["side"].startswith(side)
                for pd in F["pads"]:
                    sides = {l for l in pd["layers"] if l.endswith(".Cu")}
                    if "*.Cu" in sides or (side + "Cu") in sides:
                        col = PAD_GREY if on or pd["drill"] else (0.88, 0.88, 0.88)
                        _draw_pad(pg, pd, TT, sc, col)
                if not on:
                    continue
                body = F["fab"] or F["silk"]
                for pts in body:
                    pg.polyline([TT(*p) for p in pts], 0.25, FAB)
                if not body:
                    for pts in F["crt"]:
                        pg.polyline([TT(*p) for p in pts], 0.15, FAB, dash=(1, 0.6))
                if len(F["pads"]) > 2:
                    p1 = next((pd for pd in F["pads"] if pd["num"] in ("1", "A1")), None)
                    if p1:
                        cx, cy = TT(p1["x"], p1["y"])
                        pg.circle(cx, cy, max(0.35, min(p1["w"], p1["h"]) * sc * 0.3), 0, (0.8, 0, 0), (0.8, 0, 0), 10)
                xs = [p[0] for pts in body for p in pts] or                     [v for pd in F["pads"] for v in (pd["x"] - pd["w"] / 2, pd["x"] + pd["w"] / 2)] or [F["x"]]
                ys = [p[1] for pts in body for p in pts] or                     [v for pd in F["pads"] for v in (pd["y"] - pd["h"] / 2, pd["y"] + pd["h"] / 2)] or [F["y"]]
                size = max(0.9, min(2.8, (max(xs) - min(xs)) * sc / max(len(F["ref"]), 1) * 1.3,
                                    (max(ys) - min(ys)) * sc * 0.7 if len(ys) > 1 else 2.0))
                cx, cy = TT(F["x"], F["y"])
                pg.text(cx, cy, F["ref"], size, align="center", valign="center", font="F2", color=(0.0, 0.0, 0.5))
            outline(pg, TT)
            dims(pg) if arg == "F" else None
            if marks and marks.get("refs"):
                for F in B["fps"]:
                    nums = marks["refs"].get(F["ref"])
                    if not nums or not F["side"].startswith(side):
                        continue
                    pts = [TT(*q) for pl in (F["fab"] or F["silk"]) for q in pl] or \
                        [TT(pd["x"], pd["y"]) for pd in F["pads"]] or [TT(F["x"], F["y"])]
                    _mark_box(pg, min(q[0] for q in pts), min(q[1] for q in pts), max(q[0] for q in pts),
                              max(q[1] for q in pts), nums, pad=1.0)
                pg.text(15, 14.5, "REDLINE: numbered red marks refer to the review findings list.", 2.2,
                        font="F2", color=RED)
            cnt = sum(1 for F in B["fps"] if F["side"].startswith(side))
            pg.text(15, H - 14, f"{cnt} components on this side.  Red dot = pin 1.  Body outlines from the footprint "
                                f"fabrication layer.", 2.0, color=(0.2, 0.2, 0.2))
        elif kind == "cu":
            lyr = arg
            col = _layer_color(lyr)
            light = tuple(1 - (1 - c) * 0.22 for c in col)
            for zl, pts, filled in B["zones"]:
                if zl != lyr or len(pts) < 3:
                    continue
                if filled:
                    pg.polyline([T(*p) for p in pts], 0, light, True, light)
                else:
                    pg.polyline([T(*p) for p in pts], 0.3, col, True, dash=(2, 1))
            for (a, b, w, tl, _n) in B["tracks"]:
                if a and b and tl == lyr:
                    pg.line(*T(*a), *T(*b), max(w * sc, 0.12), col)
            for (pts, w, tl) in B["arcs"]:
                if tl == lyr:
                    pg.polyline([T(*p) for p in pts], max(w * sc, 0.12), col)
            for F in B["fps"]:
                for pd in F["pads"]:
                    pl = {l for l in pd["layers"] if l.endswith(".Cu")}
                    if "*.Cu" in pl or lyr in pl:
                        _draw_pad(pg, pd, T, sc, (0.75, 0.6, 0.1) if pd["drill"] else col)
            for (at, size, drill) in B["vias"]:
                if at:
                    cx, cy = T(*at)
                    pg.circle(cx, cy, size * sc / 2, 0, (0.55, 0.55, 0.55), (0.55, 0.55, 0.55), 12)
                    pg.circle(cx, cy, drill * sc / 2, 0, (1, 1, 1), (1, 1, 1), 10)
            outline(pg, T, 0.35)
            if lyr == "F.Cu" and B["rats"]:
                for net, a, b in B["rats"]:
                    pg.line(*T(*a), *T(*b), 0.08, (0.3, 0.3, 0.3))
                pg.text(15, H - 18, f"NOT ROUTED: {len(B['rats'])} connection{'s' if len(B['rats']) != 1 else ''} shown as thin ratsnest lines.", 2.4,
                        font="F2", color=(0.8, 0, 0))
            ntr = sum(1 for t in B["tracks"] if t[3] == lyr)
            pg.text(15, H - 14, f"{ntr} track segments on {lyr}, {len(B['vias'])} vias.", 2.0, color=(0.2, 0.2, 0.2))
        else:  # fabrication drawing: board on the left at its own scale, table + notes in a right-hand column
            col_w = 150.0 if W > 300 else 112.0
            fa_w, fa_h = W - 20 - col_w - 45, H - 20 - 46 - 25
            sc_f = next((s_ for s_ in SCALES if bw * s_ <= fa_w and bh * s_ <= fa_h), SCALES[-1])
            ox_f, oy_f = 10 + 32 + (fa_w - bw * sc_f) / 2, 10 + 24 + (fa_h - bh * sc_f) / 2

            def TF(x, y):
                return ox_f + (x - bx0) * sc_f, oy_f + (y - by0) * sc_f
            scale_fab = f"{sc_f:g}:1" if sc_f >= 1 else f"1:{1 / sc_f:g}"
            page_scale = scale_fab
            outline(pg, TF)
            dims(pg, TF)
            holes = []
            for F in B["fps"]:
                for pd in F["pads"]:
                    if pd["drill"]:
                        holes.append((round(pd["drill"], 3), pd["plated"], pd["x"], pd["y"]))
            for (at, size, drill) in B["vias"]:
                if at and drill:
                    holes.append((round(drill, 3), True, at[0], at[1]))
            groups = {}
            for dsz, plated, x, y in holes:
                groups.setdefault((dsz, plated), []).append((x, y))
            keys = sorted(groups)
            for i, key in enumerate(keys):
                mark = DRILL_MARKS[i % len(DRILL_MARKS)]
                for x, y in groups[key]:
                    _drill_mark(pg, *TF(x, y), mark, 0.9)
            tx, ty = W - 10 - col_w - 2, 24.0
            tx2 = tx + min(col_w - 4, 110)
            pg.text(tx, ty - 2, "DRILL TABLE", 2.6, font="F2")
            pg.rect(tx, ty, tx2, ty + 6 * (len(keys) + 1), 0.25, FRAME)
            for j, (cap, xo) in enumerate((("Symbol", 2), ("Finished hole (mm)", 20), ("Plated", 62), ("Qty", 86))):
                pg.text(tx + xo, ty + 4.2, cap, 2.0, font="F2")
            for i, key in enumerate(keys):
                yy = ty + 6 * (i + 1)
                pg.line(tx, yy, tx2, yy, 0.15, FRAME)
                _drill_mark(pg, tx + 7, yy + 3, DRILL_MARKS[i % len(DRILL_MARKS)], 1.1)
                pg.text(tx + 20, yy + 4.2, f"{key[0]:.2f}", 2.0)
                pg.text(tx + 62, yy + 4.2, "PTH" if key[1] else "NPTH", 2.0)
                pg.text(tx + 86, yy + 4.2, str(len(groups[key])), 2.0)
            if not keys:
                pg.text(tx + 2, ty + 10, "No drilled holes.", 2.0)
            fabp = fab or {}
            ncu = len(B["copper"])
            notes = [f"Board: {bw:.2f} x {bh:.2f} mm, {ncu} copper layers, FR-4 TG135+ or better, "
                     f"{B['thickness']:.2f} mm finished thickness.",
                     "Copper: 1 oz (35 um) outer" + (", 0.5 oz inner" if ncu > 2 else "") + ". Finish: HASL lead-free "
                     "or ENIG.",
                     "Solder mask: green both sides, LPI. Silkscreen: white, top" + (" and bottom" if has_bottom else "")
                     + ".",
                     f"Minimum track/space: {fabp.get('min_track', 0.127):g} / {fabp.get('min_clearance', 0.127):g} mm. "
                     f"Minimum drill: {fabp.get('min_drill', 0.3):g} mm.",
                     "Hole sizes are finished sizes. Tolerance: PTH +/-0.08 mm, NPTH +/-0.05 mm, outline +/-0.2 mm.",
                     "Manufacture and inspect to IPC-6012 Class 2. Electrical test 100 %.",
                     "Dimensions in millimetres. Do not scale this drawing."]
            nx, ny = tx, ty + 6 * (len(keys) + 1) + 14
            pg.text(nx, ny - 2, "FABRICATION NOTES", 2.6, font="F2")
            maxc = int((col_w - 6) / (1.9 * 0.55))
            yy = ny + 4
            for i, s_ in enumerate(notes):
                words, line, first = s_.split(), "", True
                for w_ in words + [None]:
                    if w_ is None or len(line) + len(w_) + 1 > maxc:
                        pg.text(nx + (0 if first else 4), yy, (f"{i + 1}. " if first else "") + line, 1.9)
                        yy += 3.6
                        first, line = False, ""
                    if w_ is not None:
                        line = f"{line} {w_}".strip()
                yy += 1.4
            pg.text(nx, yy + 4, f"Drawing scale {scale_fab}.", 1.9, color=(0.3, 0.3, 0.3))
            stk = " / ".join(B["copper"])
            pg.text(15, H - 14, f"Layer stack (top to bottom): {stk}.  Holes: {len(holes)}.", 2.0,
                    color=(0.2, 0.2, 0.2))
        frame_pro(pg, W, H, {"title": B["title"], "company": B["company"], "date": date, "rev": B["rev"],
                             "size": _paper_name(W, H), "sheet": f"{k} of {n_pages}", "page_title": title,
                             "file": Path(pcb_path).name, "doc": "", "note": f"Scale {page_scale}   (dimensions in mm)"})
    if own:
        pdf.save(out_pdf)
    return out_pdf


def findings_pages(pdf, title, numbered, waived=(), W=420.0, H=297.0):
    """Numbered review findings (problem + fix) as drawing pages with the standard frame."""
    sev_col = {"error": RED, "warning": (0.8, 0.45, 0.0), "info": (0.25, 0.25, 0.25)}
    lines = []
    for n, f in numbered:
        where = ", ".join((f.refs or [])[:8] + (f.nets or [])[:4])
        lines.append(("head", f"{n}.  [{f.severity.upper()}] {f.id}  {f.title}" + (f"   ({where})" if where else ""),
                      sev_col.get(f.severity, (0, 0, 0))))
        for lab, text in (("Problem", f.detail), ("Fix", f.fix)):
            words, cur = f"{lab}: {text}".split(), ""
            for w_ in words:
                if len(cur) + len(w_) + 1 > 190:
                    lines.append(("body", cur, (0.15, 0.15, 0.15)))
                    cur = "      " + w_
                else:
                    cur = f"{cur} {w_}".strip() if not cur.startswith("      ") else f"{cur} {w_}"
            if cur.strip():
                lines.append(("body", cur, (0.15, 0.15, 0.15)))
        lines.append(("gap", "", None))
    for f, w in waived:
        lines.append(("body", f"WAIVED  {f.id} {f.title} - {w.get('reason', '')} (approved by {w.get('approved_by', '')}"
                              f" {w.get('date', '')})", (0.3, 0.45, 0.3)))
    per_page = int((H - 36 - 30 - 20) / 4.2)
    chunks = [lines[i:i + per_page] for i in range(0, len(lines), per_page)] or [[]]
    for k, chunk in enumerate(chunks, 1):
        pg = pdf.page(W, H)
        pg.text(15, 22, "REVIEW FINDINGS", 4.0, font="F2", color=RED)
        y = 32.0
        for kind, text, col in chunk:
            if kind == "gap":
                y += 1.5
                continue
            pg.text(15 if kind == "head" else 19, y, text[:230], 2.6 if kind == "head" else 2.2,
                    font="F2" if kind == "head" else "F1", color=col)
            y += 4.2
        frame_pro(pg, W, H, {"title": title, "page_title": f"Review findings ({k}/{len(chunks)})",
                             "date": datetime.date.today().isoformat(), "size": _paper_name(W, H),
                             "sheet": f"findings {k} of {len(chunks)}", "note": "Redline review generated by hwtool"})


# --------------------------------------------------------------------------- Markdown
def render_markdown(md_path, out_pdf):
    W, H, M = 210.0, 297.0, 15.0
    pdf = PDF(Path(md_path).stem)
    state = {"pg": None, "y": 0.0}

    def new_page():
        state["pg"] = pdf.page(W, H)
        state["y"] = M + 5
        state["pg"].text(W - M, H - 8, f"{Path(md_path).name} - page {len(pdf.pages)}", 2.2, align="right",
                         color=(0.4, 0.4, 0.4))

    def emit(text, size=3.5, font="F1", indent=0.0, gap=1.45, color=(0, 0, 0)):
        cw = size * (0.6 if font == "F3" else 0.5)
        maxc = max(10, int((W - 2 * M - indent) / cw))
        lines = []
        for para in text.split("\n"):
            words, cur = para.split(" "), ""
            for w_ in words:
                if len(cur) + len(w_) + 1 > maxc and cur:
                    lines.append(cur)
                    cur = w_
                else:
                    cur = f"{cur} {w_}" if cur else w_
            lines.append(cur)
        for ln in lines:
            if state["pg"] is None or state["y"] + size * gap > H - M:
                new_page()
            state["y"] += size * gap
            state["pg"].text(M + indent, state["y"], ln, size, font=font, color=color)

    new_page()
    in_code = False
    for raw in Path(md_path).read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.rstrip()
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            emit(line or " ", 2.8, "F3", 4)
            continue
        if re.match(r"^\s*\|?\s*:?-{3,}", line):
            continue
        clean = re.sub(r"\*\*(.+?)\*\*", r"\1", line)
        clean = re.sub(r"`([^`]*)`", r"\1", clean)
        clean = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", clean)
        if not clean.strip():
            state["y"] += 1.8
            continue
        m = re.match(r"^(#{1,6})\s+(.*)", clean)
        if m:
            lvl = len(m.group(1))
            state["y"] += 2.5 if lvl <= 2 else 1.2
            emit(m.group(2), {1: 6.0, 2: 4.8, 3: 4.0}.get(lvl, 3.6), "F2", color=(0.1, 0.15, 0.4))
            if lvl <= 2:
                state["pg"].line(M, state["y"] + 1.2, W - M, state["y"] + 1.2, 0.2, (0.6, 0.6, 0.7))
                state["y"] += 1.5
        elif clean.lstrip().startswith("|"):
            cells = [c.strip() for c in clean.strip().strip("|").split("|")]
            emit("  |  ".join(cells), 2.6, "F3", 2, 1.5)
        elif re.match(r"^\s*([-*+]|\d+\.)\s+", clean):
            ind = (len(clean) - len(clean.lstrip())) * 1.2
            item = re.sub(r"^\s*([-*+])\s+", "- ", clean)
            emit(item.strip(), 3.3, "F1", 3 + ind)
        else:
            emit(clean.strip(), 3.3)
    pdf.save(out_pdf)
    return out_pdf


# --------------------------------------------------------------------------- dispatcher
def to_pdf(path, out=None, prefer_kicad=False):
    """Render .kicad_sch / .kicad_pcb / .md to PDF. Returns (out_path, engine)."""
    from .parsers.kicad import find_kicad_cli
    p = Path(path)
    ext = p.suffix.lower()
    if ext in (".schdoc", ".pcbdoc", ".prjpcb"):
        from . import altium_pdf
        out = Path(out) if out else p.with_name(p.stem + {".schdoc": "_schematic", ".pcbdoc": "_layout"}.get(
            ext, "") + ".pdf")
        return altium_pdf.to_pdf(p, out), "hwtool (Altium)"
    suffix = {".kicad_sch": "_schematic", ".kicad_pcb": "_layout"}.get(ext, "")
    out = Path(out) if out else p.with_name(p.stem + suffix + ".pdf")
    cli = find_kicad_cli() if prefer_kicad and ext in (".kicad_sch", ".kicad_pcb") else None
    if cli:
        if ext == ".kicad_sch":
            cmd = [cli, "sch", "export", "pdf", "-o", str(out), str(p)]
        else:
            cmd = [cli, "pcb", "export", "pdf", "--layers", "F.Cu,B.Cu,F.SilkS,B.SilkS,Edge.Cuts", "-o", str(out),
                   str(p)]
        if subprocess.run(cmd, capture_output=True).returncode == 0 and out.exists():
            return out, "kicad-cli"
    if ext == ".kicad_sch":
        return render_schematic(p, out), "hwtool"
    if ext == ".kicad_pcb":
        return render_pcb(p, out), "hwtool"
    if ext in (".md", ".markdown", ".txt"):
        return render_markdown(p, out), "hwtool"
    raise SystemExit(f"Cannot make a PDF from {p.name} (supported: .kicad_sch, .kicad_pcb, .md)")
