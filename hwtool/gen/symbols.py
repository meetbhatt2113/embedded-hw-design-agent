"""Schematic symbol graphics for generated sheets (KiCad library coordinates: mm, Y up).

make_symbol(component, nets) returns a Symbol with the body graphics (KiCad s-expression strings) and pins.
Two-pin parts are drawn vertically (pin "top" at +Y, pin "bot" at -Y); the sheet generator rotates the instance
to lay them horizontally or flip them. Pin numbers always come from the spec; graphics only choose which pin is
drawn where (anode/cathode, +/-, base/collector/emitter ...).
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from ..classify import GND_PIN_RE, PWR_PIN_RE, is_ground, is_power, kind
from .spec import natural_key

G = 2.54
CHAR = 1.27 * 0.62  # width of one character at the 1.27 mm font


@dataclass
class SPin:
    num: str
    name: str
    type: str
    x: float          # connection point (lib coords, Y up)
    y: float
    angle: int        # direction from the connection point into the body: 0 right, 90 up, 180 left, 270 down
    length: float
    hidden: bool = False


@dataclass
class Symbol:
    kind: str
    body: list = field(default_factory=list)     # s-expression strings
    pins: list = field(default_factory=list)     # [SPin]
    show_names: bool = True
    show_numbers: bool = True
    bbox: tuple = (-2.54, -2.54, 2.54, 2.54)     # body extents (lib coords)
    two_pin: bool = False
    top: str = ""      # pin number drawn at +Y (two-pin parts)
    bot: str = ""      # pin number drawn at -Y


def f(v):
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _stroke(w=0.254, fill="none"):
    return f"(stroke (width {f(w)}) (type default)) (fill (type {fill}))"


def poly(pts, w=0.254, fill="none"):
    return "(polyline (pts " + " ".join(f"(xy {f(x)} {f(y)})" for x, y in pts) + f") {_stroke(w, fill)})"


def rect(x1, y1, x2, y2, w=0.254, fill="none"):
    return f"(rectangle (start {f(x1)} {f(y1)}) (end {f(x2)} {f(y2)}) {_stroke(w, fill)})"


def circle(cx, cy, r, w=0.254, fill="none"):
    return f"(circle (center {f(cx)} {f(cy)}) (radius {f(r)}) {_stroke(w, fill)})"


def arc(s, m, e, w=0.254):
    return (f"(arc (start {f(s[0])} {f(s[1])}) (mid {f(m[0])} {f(m[1])}) (end {f(e[0])} {f(e[1])}) "
            f"{_stroke(w)})")


def text(s, x, y, size=1.27):
    return f'(text "{s}" (at {f(x)} {f(y)} 0) (effects (font (size {f(size)} {f(size)}))))'


# ------------------------------------------------------------------ pin role helpers
def _pin_list(c):
    return sorted(c.pins.values(), key=lambda p: natural_key(p.num))


def _named(pins, *patterns):
    for pat in patterns:
        for p in pins:
            if re.fullmatch(pat, (p.name or "").strip(), re.I):
                return p
    return None


def _two(c, a_pat=(), k_pat=(), default_first="1"):
    """Return (top_pin, bottom_pin) for a polarized 2-pin part: top = anode/+, bottom = cathode/-."""
    pins = _pin_list(c)
    a = _named(pins, *a_pat) if a_pat else None
    k = _named(pins, *k_pat) if k_pat else None
    if a and not k:
        k = next(p for p in pins if p is not a)
    if k and not a:
        a = next(p for p in pins if p is not k)
    if a and k and a is not k:
        return a, k
    # KiCad convention: diodes pin 1 = cathode; polarized caps pin 1 = +
    if default_first == "k":
        return pins[1], pins[0]
    return pins[0], pins[1]


def _vertical_two(sym_kind, c, top, bot, body, half=3.81, show_numbers=False):
    s = Symbol(sym_kind, body=body, two_pin=True, show_names=False, show_numbers=show_numbers,
               bbox=(-1.6, -half + 1.27, 1.6, half - 1.27), top=top.num, bot=bot.num)
    L = 1.27
    s.pins = [SPin(top.num, top.name or top.num, _ptype(top), 0, half, 270, L),
              SPin(bot.num, bot.name or bot.num, _ptype(bot), 0, -half, 90, L)]
    return s


def _ptype(p):
    return (p.type or "passive").split("+")[0] or "passive"


# ------------------------------------------------------------------ two-pin bodies (vertical, Y up)
def _resistor():
    pts, n = [(0, 2.54)], 6
    for i in range(n):
        y = 2.54 - (i + 0.5) * 5.08 / n
        pts.append((1.016 if i % 2 == 0 else -1.016, y))
    pts.append((0, -2.54))
    return [poly(pts, 0.254)]


def _capacitor(polar=False):
    b = [poly([(-1.524, 0.508), (1.524, 0.508)], 0.4), poly([(0, 2.54), (0, 0.508)]),
         poly([(0, -2.54), (0, -0.508)])]
    if polar:
        b.append(arc((-1.524, -1.016), (0, -0.508), (1.524, -1.016), 0.4))
        b.append(poly([(-1.778, 1.524), (-0.762, 1.524)], 0.2))
        b.append(poly([(-1.27, 2.032), (-1.27, 1.016)], 0.2))
        b[2] = poly([(0, -2.54), (0, -0.508)])
    else:
        b.append(poly([(-1.524, -0.508), (1.524, -0.508)], 0.4))
    return b


def _inductor():
    b = []
    for i in range(4):
        y0 = 2.54 - i * 1.27
        b.append(arc((0, y0), (0.635, y0 - 0.635), (0, y0 - 1.27)))
    return b


def _ferrite():
    return [poly([(0, 2.54), (0, 1.524)]), poly([(0, -2.54), (0, -1.524)]),
            rect(-0.762, -1.524, 0.762, 1.524, 0.254, "outline"),
            poly([(-1.524, -0.762), (1.524, 0.762)], 0.2)]


def _fuse(ptc=False):
    b = [rect(-0.762, -2.286, 0.762, 2.286), poly([(0, 2.54), (0, -2.54)], 0.2)]
    if ptc:
        b.append(poly([(-1.778, -2.032), (-1.778, -1.524), (1.778, 2.032)], 0.2))
    return b


def _diode(variant="std"):
    """Anode at top, cathode at bottom: triangle points down."""
    b = [poly([(-1.27, 1.016), (1.27, 1.016), (0, -1.016), (-1.27, 1.016)], 0.254, "outline"),
         poly([(0, 2.54), (0, 1.016)]), poly([(0, -2.54), (0, -1.016)])]
    if variant == "schottky":
        b.append(poly([(-1.778, -0.508), (-1.778, -1.016), (1.27, -1.016), (1.27, -1.524), (1.778, -1.524)], 0.254))
    elif variant == "zener":
        b.append(poly([(-1.778, -0.508), (-1.27, -1.016), (1.27, -1.016), (1.778, -1.524)], 0.254))
    elif variant == "tvs_bi":
        b = [poly([(-1.27, 2.032), (1.27, 2.032), (0, 0), (-1.27, 2.032)], 0.254, "outline"),
             poly([(-1.27, -2.032), (1.27, -2.032), (0, 0), (-1.27, -2.032)], 0.254, "outline"),
             poly([(-1.778, 0.508), (-1.27, 0), (1.27, 0), (1.778, -0.508)], 0.254),
             poly([(0, 2.54), (0, 2.032)]), poly([(0, -2.54), (0, -2.032)])]
    else:
        b.append(poly([(-1.27, -1.016), (1.27, -1.016)], 0.254))
    if variant == "led":
        for dy in (0.508, -0.508):
            b.append(poly([(1.524, dy), (2.794, dy + 1.016)], 0.2))
            b.append(poly([(2.794, dy + 1.016), (2.286, dy + 0.889), (2.667, dy + 0.508), (2.794, dy + 1.016)],
                          0.2, "outline"))
    return b


def _crystal():
    return [rect(-1.016, -0.635, 1.016, 0.635), poly([(-1.524, 1.27), (1.524, 1.27)], 0.4),
            poly([(-1.524, -1.27), (1.524, -1.27)], 0.4), poly([(0, 2.54), (0, 1.27)]),
            poly([(0, -2.54), (0, -1.27)])]


def _button():
    return [circle(0, 1.778, 0.381), circle(0, -1.778, 0.381), poly([(0, 2.54), (0, 2.159)]),
            poly([(0, -2.54), (0, -2.159)]), poly([(-0.635, -1.778), (-0.635, 1.778)], 0.254),
            poly([(-0.635, 0), (-1.905, 0)], 0.254), poly([(-1.905, 0.762), (-1.905, -0.762)], 0.254)]


def _battery():
    return [poly([(-1.778, 0.762), (1.778, 0.762)], 0.3), poly([(-1.016, 0.254), (1.016, 0.254)], 0.5),
            poly([(-1.778, -0.254), (1.778, -0.254)], 0.3), poly([(-1.016, -0.762), (1.016, -0.762)], 0.5),
            poly([(0, 2.54), (0, 0.762)]), poly([(0, -2.54), (0, -0.762)]),
            poly([(1.778, 2.032), (2.794, 2.032)], 0.2), poly([(2.286, 2.54), (2.286, 1.524)], 0.2)]


def _generic2():
    return [rect(-1.016, -1.778, 1.016, 1.778, 0.254), poly([(0, 2.54), (0, 1.778)]),
            poly([(0, -2.54), (0, -1.778)])]


# ------------------------------------------------------------------ multi-pin symbols
def _transistor(c):
    pins = _pin_list(c)
    txt = f"{c.value} {c.description} {c.mpn} {c.footprint}".upper()
    mos = bool(re.search(r"MOSFET|\bFET\b|2N7002|BSS1|BSS8|AO34|SI23|DMG|IRLML|IRF|NMOS|PMOS|AON|DMN|DMP", txt)) or \
        bool(_named(pins, "G", "GATE"))
    pch = bool(re.search(r"P-?CH|PMOS|P-MOSFET|AO3401|AO3407|SI2301|SI2305|DMG2305|IRLML6402|BSS84|DMP", txt))
    pnp = bool(re.search(r"PNP|3906|BC85[6-9]|S8550|BC807|BC808|4403|MMBT2907|2N2907", txt))
    if mos:
        g, dd, s = _named(pins, "G", "GATE"), _named(pins, "D", "DRAIN"), _named(pins, "S", "SOURCE")
        defaults = {"1": "g", "2": "s", "3": "d"}
        roles = {"g": g, "d": dd, "s": s}
    else:
        b, cc, e = _named(pins, "B", "BASE"), _named(pins, "C", "COLLECTOR"), _named(pins, "E", "EMITTER")
        defaults = {"1": "b", "2": "e", "3": "c"}
        roles = {"b": b, "c": cc, "e": e}
    by_num = {p.num: p for p in pins}
    for num, role in defaults.items():  # SOT-23 defaults when the spec gives no pin names
        if roles.get(role) is None and num in by_num and by_num[num] not in roles.values():
            roles[role] = by_num[num]
    if any(v is None for v in roles.values()):
        return None
    if mos:
        gate, top, bot = roles["g"], roles["s" if pch else "d"], roles["d" if pch else "s"]
    else:
        gate, top, bot = roles["b"], roles["e" if pnp else "c"], roles["c" if pnp else "e"]
    body = [circle(0.635, 0, 2.794, 0.2)]
    if mos:
        gy = -1.27
        body += [poly([(-2.54, gy), (-1.016, gy)]), poly([(-1.016, -1.27), (-1.016, 1.27)], 0.3)]
        for y in (1.27, 0, -1.27):
            body.append(poly([(-0.254, y + 0.508), (-0.254, y - 0.508)], 0.3))
        body += [poly([(-0.254, 1.27), (2.54, 1.27), (2.54, 2.54)]),
                 poly([(-0.254, -1.27), (2.54, -1.27), (2.54, -2.54)]),
                 poly([(-0.254, 0), (2.54, 0), (2.54, 1.27 if pch else -1.27)])]
        body.append(_arrow((1.27, 0), (0.254, 0)) if pch else _arrow((0.254, 0), (1.27, 0)))
    else:
        gy = 0
        body += [poly([(-0.254, 1.905), (-0.254, -1.905)], 0.4), poly([(-2.54, 0), (-0.254, 0)]),
                 poly([(-0.254, 0.635), (2.54, 2.54)]), poly([(-0.254, -0.635), (2.54, -2.54)])]
        if pnp:  # emitter on top, arrow points into the base
            body.append(_arrow((0.381, 0.889), (1.651, 1.778)))
        else:    # emitter at the bottom, arrow points out
            body.append(_arrow((2.159, -2.286), (0.889, -1.397)))
    s = Symbol("transistor", body=body, show_names=False, show_numbers=True, bbox=(-2.54, -2.794, 3.429, 2.794))
    s.pins = [SPin(gate.num, gate.name or gate.num, _ptype(gate), -5.08, gy, 0, 2.54),
              SPin(top.num, top.name or top.num, _ptype(top), 2.54, 5.08, 270, 2.54),
              SPin(bot.num, bot.name or bot.num, _ptype(bot), 2.54, -5.08, 90, 2.54)]
    return s


def _arrow(tip, tail, size=0.9):
    dx, dy = tip[0] - tail[0], tip[1] - tail[1]
    L = math.hypot(dx, dy) or 1
    ux, uy = dx / L, dy / L
    bx, by = tip[0] - ux * size, tip[1] - uy * size
    px, py = -uy * size * 0.45, ux * size * 0.45
    return poly([tip, (bx + px, by + py), (bx - px, by - py), tip], 0.15, "outline")


def _strip(c):
    """Connector without meaningful pin names: a single column of numbered pins, wires leave to the left."""
    pins = _pin_list(c)
    n = len(pins)
    top = (n - 1) * G / 2
    h = top + G
    body = [rect(-1.27, -h, 2.54, h, 0.254)]
    s = Symbol("connector", body=body, show_names=False, show_numbers=True, bbox=(-1.27, -h, 2.54, h))
    for i, p in enumerate(pins):
        y = top - i * G
        body.append(rect(-1.27, y - 0.254, 0.0, y + 0.254, 0.15, "outline"))
        s.pins.append(SPin(p.num, p.name or p.num, _ptype(p), -5.08, y, 0, 3.81))
    return s


def _box(c, nets):
    """IC / module / named connector: power pins on top, ground pins at the bottom, the rest down the sides in
    package order (left side top-to-bottom ascending, right side bottom-to-top ascending, like the package)."""
    pins = _pin_list(c)

    def is_pwr(p):
        n = nets.get(p.num)
        return (bool(PWR_PIN_RE.match(p.name or "")) or (p.type or "").startswith("power_in")) and \
            not GND_PIN_RE.match(p.name or "") and (n is None or is_power(n))

    def is_gnd(p):
        n = nets.get(p.num)
        return bool(GND_PIN_RE.match(p.name or "")) or (n is not None and is_ground(n))

    names = {(p.name or "").upper() for p in pins}
    has_out = any(re.fullmatch(r"V?OUT\d*|VO", nm) for nm in names)

    def is_in_rail(p):  # regulator input: drawn on the left, not on top
        return has_out and re.fullmatch(r"V?IN\d*|VI", (p.name or "").upper()) is not None

    botp = [p for p in pins if is_gnd(p)] if len(pins) > 2 else []
    topp = [p for p in pins if is_pwr(p) and p not in botp and not is_in_rail(p)] if len(pins) > 4 else []
    side = [p for p in pins if p not in topp and p not in botp]
    if len(pins) > 20:  # big parts: package order down both sides (easy to check against the datasheet)
        k = (len(side) + 1) // 2
        left, right = side[:k], list(reversed(side[k:]))
    else:               # small parts: by function, inputs left, outputs right
        out_re = re.compile(r"(^|_)(V?OUT\w*|VO|TXD?\d*|DOUT|DO|SDO|Q\d*|SW|LX|PG|PGOOD|INT|IRQ|ALERT|FAULT)$", re.I)
        right = [p for p in side if out_re.search(p.name or "") or
                 _ptype(p) in ("output", "power_out", "open_collector", "open_emitter", "tri_state")]
        left = [p for p in side if p not in right]
        while len(left) > len(right) + 3:
            right.append(left.pop())
        while len(right) > len(left) + 3:
            left.append(right.pop(0))
    rows = max(len(left), len(right), 1)
    name_len = lambda lst: max([len(p.name or p.num) for p in lst] or [0])  # noqa: E731
    y0 = ((rows - 1) // 2) * G                       # side pins at y0, y0-G, ... (on the 2.54 grid)
    y_low = y0 - (rows - 1) * G
    nt = max(len(topp), len(botp))
    v_names = max(name_len(topp), name_len(botp)) * CHAR + 1.5 if nt else 0  # top/bottom names run vertically
    w_names = (name_len(left) + name_len(right)) * CHAR + 3.0
    w = max(10.16, math.ceil(max(w_names, nt * G + G) / (2 * G)) * 2 * G)
    hw = w / 2
    top_y = math.ceil((y0 + G / 2 + (v_names if topp else 0)) / G) * G
    bot_y = -math.ceil((-y_low + G / 2 + (v_names if botp else 0)) / G) * G
    s = Symbol("ic", body=[rect(-hw, bot_y, hw, top_y, 0.254, "background")], show_names=True, show_numbers=True,
               bbox=(-hw, bot_y, hw, top_y))
    for i, p in enumerate(left):
        s.pins.append(SPin(p.num, p.name or p.num, _ptype(p), -hw - G, y0 - i * G, 0, G))
    for i, p in enumerate(right):
        s.pins.append(SPin(p.num, p.name or p.num, _ptype(p), hw + G, y0 - i * G, 180, G))
    for lst, y, ang in ((topp, top_y + G, 270), (botp, bot_y - G, 90)):
        x0 = -((len(lst) - 1) // 2) * G
        for i, p in enumerate(lst):
            s.pins.append(SPin(p.num, p.name or p.num, _ptype(p), x0 + i * G, y, ang, G))
    return s


def _testpoint(c):
    p = _pin_list(c)[0]
    s = Symbol("testpoint", body=[circle(0, 0.762, 0.762, 0.254), poly([(0, -1.27), (0, 0)])],
               show_names=False, show_numbers=False, bbox=(-0.762, -1.27, 0.762, 1.524), two_pin=False)
    s.pins = [SPin(p.num, p.name or p.num, _ptype(p), 0, -2.54, 90, 1.27)]
    return s


def _hole(c):
    s = Symbol("mechanical", body=[circle(0, 0, 1.778, 0.254), circle(0, 0, 0.889, 0.15)], show_names=False,
               show_numbers=False, bbox=(-1.778, -1.778, 1.778, 1.778))
    pins = _pin_list(c)
    if pins:
        s.pins = [SPin(pins[0].num, pins[0].name or pins[0].num, "passive", 0, -4.318, 90, 2.54)]
    return s


# ------------------------------------------------------------------ entry point
def make_symbol(c, nets=None) -> Symbol:
    """nets: {pin_num: net or None}."""
    nets = nets or {p.num: p.net for p in c.pins.values()}
    k = kind(c)
    pins = _pin_list(c)
    txt = f"{c.value} {c.description} {c.footprint} {c.mpn}".upper()
    if k == "mechanical" and len(pins) <= 1:
        return _hole(c)
    if k == "testpoint" and len(pins) == 1:
        return _testpoint(c)
    if len(pins) == 2 and k in ("resistor", "capacitor", "inductor", "ferrite", "fuse", "diode", "led", "tvs",
                                "crystal", "switch", "battery", "other"):
        if k == "resistor":
            a, b = pins
            return _vertical_two("resistor", c, a, b, _resistor())
        if k == "capacitor":
            polar = bool(re.search(r"ELEC|TANT|POLAR|\bCP_|CP_ELEC|ALU", txt)) or c.ref.upper().startswith("CP")
            a, b = _two(c, (r"\+", "P", "POS", "ANODE", "A"), ("-", "N", "NEG", "CATHODE", "K")) if polar else pins
            return _vertical_two("capacitor", c, a, b, _capacitor(polar))
        if k == "inductor":
            return _vertical_two("inductor", c, pins[0], pins[1], _inductor())
        if k == "ferrite":
            return _vertical_two("ferrite", c, pins[0], pins[1], _ferrite())
        if k == "fuse":
            return _vertical_two("fuse", c, pins[0], pins[1], _fuse("PTC" in txt or "POLY" in txt))
        if k == "crystal":
            return _vertical_two("crystal", c, pins[0], pins[1], _crystal())
        if k == "switch":
            return _vertical_two("switch", c, pins[0], pins[1], _button())
        if k == "battery":
            a, b = _two(c, (r"\+", "P", "POS"), ("-", "N", "NEG"))
            return _vertical_two("battery", c, a, b, _battery())
        if k in ("diode", "led", "tvs"):
            bidir = k == "tvs" and (re.search(r"\d+CA\b|BIDIR|\bCA\b", txt) or
                                    {(p.name or "").upper() for p in pins} == {"A1", "A2"})
            if bidir:
                return _vertical_two("diode", c, pins[0], pins[1], _diode("tvs_bi"))
            a, kk = _two(c, ("A", "ANODE", r"\+"), ("K", "C", "CATHODE", "-"), default_first="k")
            variant = "led" if k == "led" else "zener" if (k == "tvs" or re.search(r"ZENER|BZX|MMSZ|BZT", txt)) \
                else "schottky" if re.search(r"SCHOTT|SS\d\d|1N58|BAT\d|SB\d|SK\d|MBR|B5819", txt) else "std"
            return _vertical_two("diode", c, a, kk, _diode(variant))
        return _vertical_two("other", c, pins[0], pins[1], _generic2(), show_numbers=False)
    if k == "transistor" and len(pins) == 3:
        s = _transistor(c)
        if s:
            return s
    if k == "connector":
        named = [p for p in pins if p.name and p.name.strip() not in (p.num, "~", "") and
                 not re.fullmatch(r"(PIN|P)?_?\d+", p.name.strip(), re.I)]
        if len(named) < max(1, len(pins) // 3):
            return _strip(c)
    return _box(c, nets)


# ------------------------------------------------------------------ power symbols
def power_symbol_body(net, ground):
    """Body + pin for a power port: ground = bars below the pin, rail = circle above the pin."""
    if ground:
        if re.search(r"EARTH|PE$|CHASSIS", net, re.I):
            body = [poly([(0, 0), (0, -1.27)]), poly([(-1.905, -1.27), (1.905, -1.27)], 0.3)]
            for i in range(4):
                x = -1.524 + i * 1.016
                body.append(poly([(x, -1.27), (x - 0.762, -2.286)], 0.2))
        else:
            body = [poly([(0, 0), (0, -1.27)]), poly([(-1.27, -1.27), (1.27, -1.27)], 0.3),
                    poly([(-0.762, -1.778), (0.762, -1.778)], 0.3), poly([(-0.254, -2.286), (0.254, -2.286)], 0.3)]
        return body, (0, -3.81)
    body = [poly([(0, 0), (0, 1.27)]), circle(0, 1.778, 0.508, 0.254)]
    return body, (0, 3.81)
