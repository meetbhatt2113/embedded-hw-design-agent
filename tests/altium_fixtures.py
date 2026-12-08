"""Builds small Altium .SchDoc / .PcbDoc / .PrjPcb files with known content and planted bugs.

Used by tests/test_hwtool.py and to regenerate examples/altium_demo:
    python tests/altium_fixtures.py examples/altium_demo

Schematic (coordinates in Altium 10-mil units, y up):
  U1 MCU  pin1 VDD -> +3V3 (power port), pin2 GND -> GND, pin3 PA0 -> net label LED -> R1.1,
          pin4 VDD2 left floating (planted: S014)
  C1 100nF joined to the +3V3 / GND wires by T-junctions (wire end on the middle of another wire)
  R1 pin2 label LED_K, D1 anode label LED_KK (planted typo: two single-pin nets, S001)
  D1 cathode on a GND power port
  J1 pin1 on a wire that crosses the LED wire with no junction (must NOT connect), J1 pin2 has a No-ERC flag
  U2 two-part component (U2A/U2B): only the current part's pins count, no duplicate reported
  R2 placed twice (planted: duplicate designator)
Board: U1, C1 (+ GND pour on bottom), +3V3 track 0.1 mm wide (planted P001), LED net unrouted (planted P006),
       via drill 0.2 mm (planted P003).
"""
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hwtool.parsers.cfb import write_cfb  # noqa: E402


# ------------------------------------------------------------------ schematic
def _rec(**kw):
    return "|" + "|".join(f"{k.replace('__', '.')}={v}" for k, v in kw.items())


def sch_records():
    R = []

    def add(**kw):
        R.append(_rec(**kw))
        return len(R) - 1

    def comp(ref, lib, comment, fp, x, y, part=None, parts=None, mpn=None):
        kw = dict(RECORD=1, LIBREFERENCE=lib, LOCATION__X=x, LOCATION__Y=y, DISPLAYMODE=0)
        if part is not None:
            kw.update(CURRENTPARTID=part, PARTCOUNT=(parts or 1) + 1)
        i = add(**kw)
        add(RECORD=34, OWNERINDEX=i, NAME="Designator", TEXT=ref)
        add(RECORD=41, OWNERINDEX=i, NAME="Comment", TEXT=comment)
        if mpn:
            add(RECORD=41, OWNERINDEX=i, NAME="Manufacturer Part Number", TEXT=mpn)
        il = add(RECORD=44, OWNERINDEX=i)
        add(RECORD=45, OWNERINDEX=il, MODELNAME=fp, MODELTYPE="PCBLIB", ISCURRENT="T")
        return i

    def pin(owner, num, name, hot, orient, elec=4, part=None):
        """hot = connection point; the body end is 20 units back along the orientation."""
        L = 20
        dx, dy = {0: (L, 0), 1: (0, L), 2: (-L, 0), 3: (0, -L)}[orient]
        kw = dict(RECORD=2, OWNERINDEX=owner, DESIGNATOR=num, NAME=name, ELECTRICAL=elec,
                  PINCONGLOMERATE=orient, PINLENGTH=L, LOCATION__X=hot[0] - dx, LOCATION__Y=hot[1] - dy)
        if part is not None:
            kw["OWNERPARTID"] = part
        add(**kw)

    def wire(*pts):
        kw = dict(RECORD=27, LOCATIONCOUNT=len(pts))
        for k, (x, y) in enumerate(pts, 1):
            kw[f"X{k}"], kw[f"Y{k}"] = x, y
        add(**kw)

    add(RECORD=31, FONTIDCOUNT=1)  # sheet
    u1 = comp("U1", "STM32", "STM32G030F6P6", "TSSOP20", 150, 280, mpn="STM32G030F6P6")
    pin(u1, "1", "VDD", (80, 300), 2, elec=7)
    pin(u1, "2", "VSS", (80, 280), 2, elec=7)
    pin(u1, "3", "PA0", (220, 300), 0, elec=1)
    pin(u1, "4", "VDD2", (80, 260), 2, elec=7)
    add(RECORD=17, TEXT="+3V3", LOCATION__X=60, LOCATION__Y=300)
    wire((60, 300), (80, 300))
    add(RECORD=17, TEXT="GND", LOCATION__X=60, LOCATION__Y=280)
    wire((60, 280), (80, 280))
    c1 = comp("C1", "CAP", "100nF", "C0402", 70, 320)
    pin(c1, "1", "1", (70, 340), 3)
    pin(c1, "2", "2", (70, 240), 1)
    wire((70, 340), (70, 300))   # T onto the +3V3 wire
    wire((70, 240), (70, 280))   # T onto the GND wire
    wire((220, 300), (260, 300))
    add(RECORD=25, TEXT="LED", LOCATION__X=250, LOCATION__Y=300)
    r1 = comp("R1", "RES", "1k", "R0402", 280, 300)
    pin(r1, "1", "1", (260, 300), 2)
    pin(r1, "2", "2", (300, 300), 0)
    add(RECORD=25, TEXT="LED_K", LOCATION__X=300, LOCATION__Y=300)
    d1 = comp("D1", "LED", "Red", "LED0603", 420, 300)
    pin(d1, "A", "A", (400, 300), 2)
    pin(d1, "K", "K", (440, 300), 0)
    add(RECORD=25, TEXT="LED_KK", LOCATION__X=400, LOCATION__Y=300)
    add(RECORD=17, TEXT="GND", LOCATION__X=440, LOCATION__Y=300)
    j1 = comp("J1", "HDR", "Header 2", "PinHeader_1x02", 240, 370)
    pin(j1, "1", "1", (240, 350), 3)
    pin(j1, "2", "2", (280, 350), 3)
    wire((240, 350), (240, 250))   # crosses the LED wire at (240,300): no junction -> no connection
    add(RECORD=22, LOCATION__X=280, LOCATION__Y=350)
    for part, (hx, n) in ((1, (500, "1")), (2, (600, "2"))):
        u2 = comp("U2", "LM358", "LM358", "SOIC8", hx, 200, part=part, parts=2)
        for p_ in (1, 2):  # each instance carries the pins of every part
            pin(u2, f"{p_}", f"OUT{p_}", (hx + 40 * p_, 150), 3, elec=2, part=p_)
    for _ in range(2):
        r2 = comp("R2", "RES", "10k", "R0402", 700, 100)
        pin(r2, "1", "1", (700, 80), 3)
    return R


def sch_stream(records):
    out = b""
    for r in ["|HEADER=Protel for Windows - Schematic Capture Binary File Version 5.0"] + records:
        b = r.encode("cp1252") + b"\0"
        out += struct.pack("<I", len(b)) + b
    return out


def make_schdoc(path, ascii_=False):
    recs = sch_records()
    if ascii_:
        Path(path).write_text("\n".join(["|HEADER=Protel for Windows - Schematic Capture Ascii File Version 5.0"]
                                        + recs) + "\n", encoding="cp1252")
    else:
        Path(path).write_bytes(write_cfb({"FileHeader": sch_stream(recs)}))


# ------------------------------------------------------------------ board
MIL = 10000  # internal units per mil


def _mm(v):
    return int(round(v / 0.0254 * MIL))


def _text_stream(records):
    out = b""
    for r in records:
        b = r.encode("cp1252") + b"\0"
        out += struct.pack("<I", len(b)) + b
    return out


def _hdr(layer, net, comp=0xFFFF, polygon=0xFFFF, flags2=0):
    # layer, flags1, flags2, net, polygon, component, 4 pad bytes -> 13 bytes
    return struct.pack("<BBBHHH4x", layer, 0x04, flags2, net, polygon, comp)


def _xy(x, y):
    """Board coordinates in mm, Altium orientation (y up)."""
    return struct.pack("<ii", _mm(x), _mm(y))


def _pad(name, layer, net, comp, x, y, w, h, hole=0.0):
    sub1 = bytes([len(name)]) + name.encode()
    sub5 = _hdr(layer, net, comp) + _xy(x, y) + struct.pack("<ii", _mm(w), _mm(h)) * 3 + struct.pack("<i", _mm(hole))
    sub5 += bytes([1, 1, 1]) + struct.pack("<d", 0.0) + bytes([1 if hole else 0, 0, 0])
    sub5 = sub5.ljust(120, b"\0")
    out = bytes([2])
    for s in (sub1, b"", b"", b"", sub5, b""):
        out += struct.pack("<I", len(s)) + s
    return out


def _track(layer, net, x1, y1, x2, y2, w):
    body = _hdr(layer, net) + _xy(x1, y1) + _xy(x2, y2) + struct.pack("<iH", _mm(w), 0xFFFF) + b"\0"
    return bytes([4]) + struct.pack("<I", len(body)) + body


def _via(net, x, y, dia, drill):
    body = struct.pack("<BBBHHH4x", 0, 0x04, 0, net, 0xFFFF, 0xFFFF) + _xy(x, y)
    body += struct.pack("<ii", _mm(dia), _mm(drill)) + bytes([1, 32])
    body = body.ljust(75, b"\0")
    return bytes([3]) + struct.pack("<I", len(body)) + body


def _text(comp, s, designator=False, comment=False):
    sub1 = _hdr(33, 0xFFFF, comp)
    sub1 = sub1[:7] + struct.pack("<H", comp) + sub1[9:]
    sub1 = (sub1 + b"\0" * 27).ljust(40, b"\0") + bytes([int(comment), int(designator)])
    sub1 = sub1.ljust(130, b"\0")
    sub2 = bytes([len(s)]) + s.encode()
    out = bytes([5])
    for x in (sub1, sub2):
        out += struct.pack("<I", len(x)) + x
    return out


def pcb_streams():
    nets = ["GND", "+3V3", "LED"]
    GND, V33, LED = 0, 1, 2
    board = _rec(FILENAME="demo", LAYER1NAME="Top Layer", LAYER1NEXT=32, LAYER32NAME="Bottom Layer",
                 LAYER32PREV=1, LAYER32NEXT=0, PLANE1NETNAME="GND",  # stale plane: not in the stack
                 **{"VX0": "0mil", "VY0": "0mil", "VX1": "1000mil", "VY1": "0mil",
                    "VX2": "1000mil", "VY2": "800mil", "VX3": "0mil", "VY3": "800mil"})
    comps = [_rec(LAYER="TOP", PATTERN="TSSOP20", X="300mil", Y="400mil", ROTATION="0", SOURCEDESIGNATOR="U1",
                  SOURCELIBREFERENCE="STM32"),
             _rec(LAYER="BOTTOM", PATTERN="C0402", X="200mil", Y="400mil", ROTATION="90", SOURCEDESIGNATOR="C1",
                  SOURCELIBREFERENCE="CAP"),
             _rec(LAYER="TOP", PATTERN="PinHeader_1x02", X="800mil", Y="400mil", SOURCEDESIGNATOR="J1",
                  SOURCELIBREFERENCE="HDR")]
    # U1 pads (top SMD), C1 pads (bottom SMD), J1 through-hole pads on GND/LED
    pads = [_pad("1", 1, V33, 0, 7.0, 10.0, 0.4, 1.2), _pad("2", 1, GND, 0, 7.65, 10.0, 0.4, 1.2),
            _pad("3", 1, LED, 0, 8.3, 10.0, 0.4, 1.2),
            _pad("1", 32, V33, 1, 5.08, 9.6, 0.5, 0.5), _pad("2", 32, GND, 1, 5.08, 10.6, 0.5, 0.5),
            _pad("1", 74, GND, 2, 20.32, 10.16, 1.7, 1.7, 1.0), _pad("2", 74, LED, 2, 22.86, 10.16, 1.7, 1.7, 1.0),
            _pad("FID", 1, 0xFFFF, 0xFFFF, 2.0, 2.0, 1.0, 1.0)]
    tracks = [_track(1, V33, 7.0, 10.0, 7.0, 8.0, 0.1),      # thin power track (P001/P002)
              _track(1, V33, 7.0, 8.0, 5.5, 8.0, 0.1),
              _track(32, V33, 5.5, 8.0, 5.08, 9.6, 0.1),
              _track(1, GND, 7.65, 10.0, 7.65, 12.0, 0.3)]    # to the GND via
    vias = [_via(V33, 5.5, 8.0, 0.45, 0.2),                   # drill below fab min (P003)
            _via(GND, 7.65, 12.0, 0.6, 0.3)]
    polys = [_rec(LAYER="BOTTOM", NET=GND, POLYGONTYPE="Polygon")]
    texts = [_text(0, "U1", designator=True), _text(0, "STM32G030F6P6", comment=True),
             _text(1, "C1", designator=True), _text(1, "100nF", comment=True), _text(2, "J1", designator=True)]
    return {"FileHeader": b"\x1b\0\0\0PCB 6.0 Binary File",
            "Board6/Data": _text_stream([board]), "Board6/Header": struct.pack("<I", 1),
            "Nets6/Data": _text_stream([_rec(NAME=n) for n in nets]),
            "Components6/Data": _text_stream(comps),
            "Pads6/Data": b"".join(pads), "Tracks6/Data": b"".join(tracks), "Vias6/Data": b"".join(vias),
            "Polygons6/Data": _text_stream(polys), "Texts6/Data": b"".join(texts),
            "Arcs6/Data": b"", "Fills6/Data": b"", "Regions6/Data": b""}


def make_pcbdoc(path):
    Path(path).write_bytes(write_cfb(pcb_streams()))


def make_project(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    make_schdoc(folder / "demo.SchDoc")
    make_pcbdoc(folder / "demo.PcbDoc")
    (folder / "demo.PrjPcb").write_text("[Design]\nVersion=1.0\n\n[Document1]\nDocumentPath=demo.SchDoc\n\n"
                                        "[Document2]\nDocumentPath=demo.PcbDoc\n", encoding="utf-8")
    return folder / "demo.PrjPcb"


if __name__ == "__main__":
    print(make_project(sys.argv[1] if len(sys.argv) > 1 else ROOT / "examples" / "altium_demo"))
