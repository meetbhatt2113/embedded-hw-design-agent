"""Write a professional KiCad 8/9 schematic (.kicad_sch) from a Design.

* real symbols: resistor zig-zag, capacitor plates, diodes/LEDs/TVS, inductors, fuses, crystals, buttons,
  transistors, connector strips, IC boxes (power pins on top, ground at the bottom, package order on the sides)
* power ports (rail circles, ground bars) instead of text labels for power and ground nets
* functional blocks: each IC/connector with its satellites (decoupling banks, pull-ups, series parts), inside a
  dashed frame with a title; the spec may name blocks with "block" on each component
* one A3 sheet when everything fits, otherwise a cover/index sheet plus one A3 sheet per group of blocks
  (hierarchical sheets; nets that leave a sheet use global labels)
Connectivity is exact: every pin ends on a wire, power port, label or no-connect flag.
"""
from __future__ import annotations

import datetime
import math
import re
import uuid
from collections import defaultdict

from ..classify import is_ground, is_power, kind, prefix, REG_RE
from ..sexpr import quote as q
from .spec import natural_key
from .symbols import CHAR, G, make_symbol, power_symbol_body, f as n

NS = uuid.UUID("6f1c3c39-8f1e-4d2c-9a57-0b5b3f3c2a11")
PAPERS = [("A4", 297, 210), ("A3", 420, 297), ("A2", 594, 420), ("A1", 841, 594), ("A0", 1189, 841)]
MARGIN, TB_H = 15.0, 38.0          # page margin (inside the zone border) and title-block height reserved
GAP = 7.62                          # between blocks
FONT = "(effects (font (size 1.27 1.27)))"
FONT_HIDE = "(effects (font (size 1.27 1.27)) hide)"
STUB = 2 * G


def snap(v, g=G):
    return round(v / g) * g


def _lw(s, size=1.27):
    return len(str(s)) * size * 0.62 + 0.8


# ------------------------------------------------------------------ canvas
class Canvas:
    """Items in sheet coordinates (mm, Y down) with a running bounding box."""

    def __init__(self):
        self.items = []
        self.bb = [math.inf, math.inf, -math.inf, -math.inf]

    def grow(self, x1, y1, x2, y2):
        b = self.bb
        b[0], b[1], b[2], b[3] = min(b[0], x1, x2), min(b[1], y1, y2), max(b[2], x1, x2), max(b[3], y1, y2)

    @property
    def w(self):
        return self.bb[2] - self.bb[0]

    @property
    def h(self):
        return self.bb[3] - self.bb[1]

    def wire(self, a, b):
        if a != b:
            self.items.append(("wire", a, b))
            self.grow(a[0], a[1], b[0], b[1])

    def junction(self, x, y):
        self.items.append(("junction", x, y))

    def nc(self, x, y):
        self.items.append(("nc", x, y))
        self.grow(x - 1, y - 1, x + 1, y + 1)

    def label(self, net, x, y, angle):
        self.items.append(("label", net, x, y, angle))
        L = _lw(net)
        dx, dy = {0: (L, 0), 180: (-L, 0), 90: (0, -L), 270: (0, L)}[angle]
        self.grow(x, y - 1.5, x + dx, y + dy + 0.5)

    def power(self, net, x, y, rot):
        """Power port at (x, y). rot: 0 = rail up / ground down, 180 = flipped, 90/270 = pointing sideways."""
        gnd = is_ground(net)
        L = _lw(net)
        if rot in (0, 180):
            up = (rot == 0) != gnd
            tx, ty, j = x, y + (-4.064 if up else 4.064), "center"
            self.grow(x - max(1.6, L / 2), min(y, ty - 1.3), x + max(1.6, L / 2), max(y, ty + 0.5))
        else:
            left = (rot == 90) != gnd
            tx, ty, j = (x - 3.556, y, "right") if left else (x + 3.556, y, "left")
            self.grow(min(x, tx - (L if left else 0)), y - 1.6, max(x, tx + (0 if left else L)), y + 1.6)
        self.items.append(("power", net, x, y, rot, (tx, ty, j)))

    def flag(self, x, y, rot):
        """KiCad PWR_FLAG (tells ERC the net is driven)."""
        self.items.append(("flag", x, y, rot))
        self.grow(x - 1.5, y - (3.5 if rot == 0 else 0), x + 1.5, y + (3.5 if rot == 180 else 0))

    def text(self, s, x, y, size=1.27, color=None, bold=False, justify="left", angle=0):
        self.items.append(("text", s, x, y, size, color, bold, justify, angle))
        w = _lw(s, size)
        x1 = x if justify == "left" else x - w if justify == "right" else x - w / 2
        self.grow(x1, y - size, x1 + w, y + 0.3)

    def rect(self, x1, y1, x2, y2, dashed=True, color=None, width=0.254):
        self.items.append(("rect", x1, y1, x2, y2, dashed, color, width))
        self.grow(x1, y1, x2, y2)

    def sym(self, placed):
        self.items.append(("sym", placed))
        self.grow(*placed["bbox"])

    def shifted(self, dx, dy):
        out = Canvas()
        for it in self.items:
            out.items.append(_shift(it, dx, dy))
        b = self.bb
        out.bb = [b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy]
        return out

    def extend(self, other):
        self.items += other.items
        if other.items:
            self.grow(*other.bb)


def _shift(it, dx, dy):
    t = it[0]
    if t == "wire":
        return ("wire", (it[1][0] + dx, it[1][1] + dy), (it[2][0] + dx, it[2][1] + dy))
    if t in ("junction", "nc"):
        return (t, it[1] + dx, it[2] + dy)
    if t == "flag":
        return (t, it[1] + dx, it[2] + dy, it[3])
    if t == "label":
        return (t, it[1], it[2] + dx, it[3] + dy) + it[4:]
    if t == "power":
        tx, ty, j = it[5]
        return (t, it[1], it[2] + dx, it[3] + dy, it[4], (tx + dx, ty + dy, j))
    if t == "text":
        return (t, it[1], it[2] + dx, it[3] + dy) + it[4:]
    if t == "rect":
        return (t, it[1] + dx, it[2] + dy, it[3] + dx, it[4] + dy) + it[5:]
    if t == "sym":
        p = dict(it[1])
        p["x"], p["y"] = p["x"] + dx, p["y"] + dy
        b = p["bbox"]
        p["bbox"] = (b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy)
        p["props"] = [(k, v, x + dx, y + dy, a, j, h) for (k, v, x, y, a, j, h) in p["props"]]
        p["pins_abs"] = {k: (x + dx, y + dy, ux, uy) for k, (x, y, ux, uy) in p["pins_abs"].items()}
        return ("sym", p)
    return it


# ------------------------------------------------------------------ placing symbols
def _xf(px, py, X, Y, rot):
    """Library point (Y up) -> sheet point for a symbol at (X, Y) rotated rot degrees (same as the parser)."""
    x, y = px, -py
    a = math.radians(rot)
    return X + x * math.cos(a) + y * math.sin(a), Y - x * math.sin(a) + y * math.cos(a)


def _dir(angle, rot):
    """Outward direction of a pin (lib angle points into the body) in sheet coordinates."""
    a = math.radians(angle)
    vx, vy = -math.cos(a), -math.sin(a)          # outward, lib coords (Y up)
    x, y = vx, -vy
    r = math.radians(rot)
    ux, uy = x * math.cos(r) + y * math.sin(r), -x * math.sin(r) + y * math.cos(r)
    return round(ux), round(uy)


def place(c, sym, X, Y, rot=0, props=None):
    """Return a placed-symbol dict; props: [(name, value, x, y, angle, justify, hidden)] in sheet coords."""
    pins_abs = {}
    for p in sym.pins:
        x, y = _xf(p.x, p.y, X, Y, rot)
        pins_abs[p.num] = (round(x, 4), round(y, 4)) + _dir(p.angle, rot)
    bx = [_xf(px, py, X, Y, rot) for px, py in ((sym.bbox[0], sym.bbox[1]), (sym.bbox[2], sym.bbox[3]))]
    xs = [b[0] for b in bx] + [v[0] for v in pins_abs.values()]
    ys = [b[1] for b in bx] + [v[1] for v in pins_abs.values()]
    return {"ref": c.ref, "c": c, "sym": sym, "x": X, "y": Y, "rot": rot, "props": props or [],
            "pins_abs": pins_abs, "bbox": (min(xs), min(ys), max(xs), max(ys))}


def _rank(net):
    if net is None:
        return 1
    return 0 if is_ground(net) else 2 if is_power(net) else 1


def _prot(net, ux, uy):
    """Rotation of a power port at the end of a stub heading (ux, uy)."""
    gnd = is_ground(net)
    if uy != 0:
        return 0 if (uy > 0) == gnd else 180
    if gnd:
        return 270 if ux < 0 else 90
    return 90 if ux < 0 else 270


def _attach_all(cv, pl, nets, stub=STUB):
    """Finish every pin; runs of adjacent pins on the same power/ground net share one wire and one port."""
    sides = defaultdict(list)
    for num, (x, y, ux, uy) in pl["pins_abs"].items():
        sides[(ux, uy)].append((num, x, y))
    for (ux, uy), lst in sides.items():
        lst.sort(key=lambda t: (t[2], t[1]) if ux != 0 else (t[1], t[2]))
        i = 0
        while i < len(lst):
            j = i
            net = nets.get(lst[i][0])
            if net and (is_power(net) or is_ground(net)):
                while j + 1 < len(lst) and nets.get(lst[j + 1][0]) == net and \
                        math.hypot(lst[j + 1][1] - lst[j][1], lst[j + 1][2] - lst[j][2]) <= G + 0.01:
                    j += 1
            if j == i:
                _attach(cv, net, lst[i][1], lst[i][2], ux, uy, stub)
            else:
                ends = []
                for num, x, y in lst[i:j + 1]:
                    e = (x + ux * stub, y + uy * stub)
                    cv.wire((x, y), e)
                    ends.append(e)
                cv.wire(ends[0], ends[-1])
                for e in ends[1:-1]:
                    cv.junction(*e)
                k = len(ends) - 1 if (uy == 0 and is_ground(net)) else 0
                cv.power(net, ends[k][0], ends[k][1], _prot(net, ux, uy))
            i = j + 1


def _attach(cv, net, x, y, ux, uy, stub=STUB, label_dir=None):
    """Finish a pin end: no-connect, power port, or wire + net label."""
    if net is None:
        cv.nc(x, y)
        return
    if is_ground(net) or is_power(net):
        ex, ey = x + ux * stub, y + uy * stub
        cv.wire((x, y), (ex, ey))
        cv.power(net, ex, ey, _prot(net, ux, uy))
        return
    if uy != 0:  # vertical pin: short stub, then turn right so the label reads horizontally
        mx, my = x, y + uy * G
        ex, ey = mx + (label_dir or 1) * 2 * G, my
        cv.wire((x, y), (mx, my))
        cv.wire((mx, my), (ex, ey))
        cv.label(net, ex, ey, 0 if (label_dir or 1) > 0 else 180)
        return
    ex, ey = x + ux * stub, y
    cv.wire((x, y), (ex, ey))
    cv.label(net, ex, ey, 0 if ux > 0 else 180)


def _nets_of(c):
    return {p.num: p.net for p in c.pins.values()}


def _ic_cell(c, sym):
    cv = Canvas()
    hh = sym.bbox[3]
    pl = place(c, sym, 0, 0, 0, [("Reference", c.ref, sym.bbox[0], -hh - 1.27, 0, "left", False),
                                 ("Value", c.value, sym.bbox[0], -sym.bbox[1] + 2.54, 0, "left", False)])
    cv.sym(pl)
    cv.grow(sym.bbox[0], -hh - 3, sym.bbox[0] + _lw(c.value) + 2, -sym.bbox[1] + 3)
    nets = _nets_of(c)
    _attach_all(cv, pl, nets)
    return cv


def _small_multi_cell(c, sym):
    """Transistors, strips, small boxes: like an IC, but text placed to the right."""
    cv = Canvas()
    b = sym.bbox
    if sym.kind == "connector":
        props = [("Reference", c.ref, b[0], -b[3] - 1.27, 0, "left", False),
                 ("Value", c.value, b[0], -b[1] + 2.54, 0, "left", False)]
    else:
        props = [("Reference", c.ref, b[2] + 1.27, -0.635, 0, "left", False),
                 ("Value", c.value, b[2] + 1.27, 1.905, 0, "left", False)]
    pl = place(c, sym, 0, 0, 0, props)
    cv.sym(pl)
    for _, v, x, y, *_ in props:
        cv.grow(x, y - 1.5, x + _lw(v), y + 0.5)
    nets = _nets_of(c)
    _attach_all(cv, pl, nets)
    return cv


def _two_text(c, X, Y, vertical):
    if vertical:
        return [("Reference", c.ref, X + 2.286, Y - 0.635, 0, "left", False),
                ("Value", c.value, X + 2.286, Y + 1.905, 0, "left", False)]
    return [("Reference", c.ref, X, Y - 2.54, 0, "center", False),
            ("Value", c.value, X, Y + 3.81, 0, "center", False)]


def _vertical_cell(c, sym):
    """Two-pin part standing up: the higher-ranked net (power > signal > ground) on top."""
    cv = Canvas()
    nets = _nets_of(c)
    rot = 0 if _rank(nets[sym.top]) >= _rank(nets[sym.bot]) else 180
    props = _two_text(c, 0, 0, True)
    pl = place(c, sym, 0, 0, rot, props)
    cv.sym(pl)
    for _, v, x, y, *_ in props:
        cv.grow(x, y - 1.5, x + _lw(v), y + 0.5)
    for num, (x, y, ux, uy) in pl["pins_abs"].items():
        _attach(cv, nets.get(num), x, y, ux, uy, stub=G)
    return cv


def _series_cell(c, sym):
    cv = Canvas()
    nets = _nets_of(c)
    props = _two_text(c, 0, 0, False)
    pl = place(c, sym, 0, 0, 90, props)
    cv.sym(pl)
    for _, v, x, y, *_ in props:
        cv.grow(x - _lw(v) / 2, y - 1.5, x + _lw(v) / 2, y + 0.5)
    for num, (x, y, ux, uy) in pl["pins_abs"].items():
        _attach(cv, nets.get(num), x, y, ux, uy)
    return cv


def _bank_cell(parts, top_net, bot_net):
    """Several two-pin parts between the same rail and ground, side by side on shared rail wires."""
    cv = Canvas()
    sp = max(10.16, math.ceil((max(_lw(c.value) for c, _ in parts) + 3.5) / G) * G)
    tops, bots = [], []
    for i, (c, sym) in enumerate(parts):
        X = i * sp
        nets = _nets_of(c)
        rot = 0 if nets[sym.top] == top_net else 180
        props = _two_text(c, X, 0, True)
        pl = place(c, sym, X, 0, rot, props)
        cv.sym(pl)
        for _, v, x, y, *_ in props:
            cv.grow(x, y - 1.5, x + _lw(v), y + 0.5)
        pa = sorted(pl["pins_abs"].values(), key=lambda t: t[1])
        tops.append(pa[0][:2])
        bots.append(pa[-1][:2])
    for pts, net, uy in ((tops, top_net, -1), (bots, bot_net, 1)):
        yr = pts[0][1] + uy * G
        x0 = pts[0][0] - 2 * G
        for (x, y) in pts:
            cv.wire((x, y), (x, yr))
        cv.wire((x0, yr), (pts[-1][0], yr))
        for (x, y) in pts[:-1]:
            cv.junction(x, yr)
        gnd = is_ground(net)
        cv.power(net, x0, yr, 0 if (uy > 0) == gnd else 180)
    return cv


# ------------------------------------------------------------------ blocks
FUNCTIONS = [  # (regex on value/description/footprint of the anchor, block title)
    (r"\bCAN\b|SN65HVD23|TCAN|MCP25|TJA10|MCP2562", "CAN Bus"),
    (r"RS-?485|RS-?422|THVD|MAX3?48[5-9]|SN75176|SP348|ISL83|ADM248", "RS-485 Interface"),
    (r"CH340|CH9102|CP210|FT232|FT231|PL2303|USB-?UART|USB TO UART", "USB-UART"),
    (r"ESP32|ESP8266|STM32|ATMEGA|ATTINY|RP2040|NRF5|PIC\d|SAMD|GD32|MSP430|EFR32|\bMCU\b|MICROCONTROLLER",
     "MCU"),
    (r"RS-?232|MAX3232|MAX232|SP3232", "RS-232 Interface"),
    (r"ETHERNET|W5500|LAN87|KSZ8|DP83", "Ethernet"),
    (r"\bI2C\b.*(SENSOR)|BME|BMP|SHT\d|HDC\d|LIS\dDH|MPU-?\d|ICM-?\d|SENSOR", "Sensors"),
    (r"EEPROM|24LC|AT24|FLASH|W25Q", "Memory"),
    (r"CHARGER|TP4056|MCP738|BQ24|BQ25", "Battery Charger"),
    (r"MOTOR|DRV88|L298|TB6612|A4988", "Motor Driver"),
    (r"OPAMP|OP-?AMP|LM358|MCP60|TLV9|OPA\d", "Analog"),
]


def _block_title(d, anchor, members, kinds):
    c = d.components[anchor]
    k = kinds[anchor]
    txt = f"{c.value} {c.footprint} {c.description}"
    if any(kinds[m] == "connector" and re.search(r"USB", f"{d.components[m].value} {d.components[m].footprint}",
                                                  re.I) for m in members) and k != "ic" or \
            (k == "ic" and re.search(r"TPD\dE|USBLC|ESD", txt, re.I) and
             any(re.search(r"USB", d.components[m].value + d.components[m].footprint, re.I) for m in members)):
        return "USB"
    if k == "ic" and (REG_RE.search(txt) or re.search(r"BUCK|BOOST|LDO|REGULATOR|DC-?DC", txt, re.I)):
        kind_ = "Buck Converter" if re.search(r"BUCK", txt, re.I) else "Boost Converter" if re.search(
            r"BOOST", txt, re.I) else "LDO Regulator"
        return f"Power Supply - {kind_} ({c.value})"
    if k == "connector" and any(is_power(nn) for nn in c.nets()) and any(
            kinds[m] in ("fuse", "tvs") for m in members):
        return "Power Input"
    if k == "crystal":
        return "Clock"
    if prefix(anchor) in ("K", "RL", "RLY"):
        return f"Relay {anchor}"
    for pat, title in FUNCTIONS:
        if re.search(pat, txt, re.I):
            return f"{title} ({c.value})" if title not in ("MCU",) else f"MCU - {c.value}"
    if k == "connector":
        return f"Connector {anchor} - {c.value}" if c.value else f"Connector {anchor}"
    return c.value or anchor


def _blocks(d):
    """[(title, [refs])] in sheet order."""
    from .kicad_pcb import _groups
    kinds = {r: kind(c) for r, c in d.components.items()}
    named = defaultdict(list)
    for r, c in d.components.items():
        b = (c.props.get("block") or "").strip()
        if b:
            named[b].append(r)
    blocks = []
    if named:
        for title, refs in named.items():
            blocks.append([title, sorted(refs, key=lambda r: (_cell_rank(d.components[r], kinds[r]), natural_key(r)))])
    rest = [r for r in d.components if not any(r in refs for _, refs in blocks)]
    if rest:
        sub = _SubDesign(d, rest)
        groups = _groups(sub, {r: kinds[r] for r in rest})
        misc = []
        for anchor, members in groups.items():
            if len(members) == 1 and kinds[anchor] not in ("ic", "connector", "crystal") and \
                    prefix(anchor) not in ("K", "RL", "RLY", "U"):
                misc += members
                continue
            members = [anchor] + sorted([m for m in members if m != anchor],
                                        key=lambda r: (_cell_rank(d.components[r], kinds[r]), natural_key(r)))
            blocks.append([_block_title(d, anchor, members, kinds), members])
        if misc:
            blocks.append(["Miscellaneous", sorted(misc, key=natural_key)])
    _move_power_parts(d, blocks, kinds, set(named and [r for refs in named.values() for r in refs] or []))
    _place_misc(d, blocks, kinds)
    blocks = [b for b in blocks if b[1]]
    for b in blocks:  # titles again, now that power parts have moved to their blocks
        if b[0] not in named and b[0] != "Miscellaneous":
            b[0] = _block_title(d, b[1][0], b[1], kinds)
    for b in blocks:
        if b[0] == "Miscellaneous" and all(kinds[r] in ("mechanical", "testpoint") for r in b[1]):
            b[0] = "Test Points & Mounting"
    seen = defaultdict(int)
    for b in blocks:
        seen[b[0]] += 1
    for b in blocks:
        if seen[b[0]] > 1 and b[0] not in named:
            b[0] = f"{b[0]} ({b[1][0]})"

    first = {t: i for i, t in enumerate(named)}  # spec-named blocks: in the order the spec first uses them

    def order(b):
        t, refs = b
        if t in first:
            return (-1, first[t])
        k0 = kinds.get(refs[0], "")
        if re.search(r"POWER|SUPPLY|INPUT|PSU|REGULAT|BATTER|CHARG", t, re.I):
            return (0, t)
        if re.search(r"USB", t, re.I):
            return (1, t)
        if k0 == "ic" or re.search(r"MCU|CPU|MODULE|PROCESSOR", t, re.I):
            return (2, -len(d.components[refs[0]].pins), t)
        if t == "Miscellaneous":
            return (9, t)
        return (3 if k0 != "connector" else 4, t)
    blocks.sort(key=order)
    return [(t, refs) for t, refs in blocks]


OUT_PIN = re.compile(r"V?OUT\d*|VO|SW|LX|VREG|REGOUT|LDO_?OUT|V3P3|3V3OUT", re.I)


def _move_power_parts(d, blocks, kinds, fixed):
    """Bulk caps, fuses, TVS and ferrites that touch only power/ground belong with whatever supplies their rail:
    the regulator block for its output rail, the connector block for an input rail."""
    reg_src, conn_src = {}, {}
    for bi, (_, refs) in enumerate(blocks):
        for r in refs:
            c = d.components[r]
            for p in c.pins.values():
                if not p.net or not is_power(p.net):
                    continue
                if kinds[r] == "ic" and (OUT_PIN.fullmatch(p.name or "") or (p.type or "").startswith("power_out")):
                    reg_src.setdefault(p.net, bi)
                elif kinds[r] == "connector":
                    conn_src.setdefault(p.net, bi)
    for bi, (_, refs) in enumerate(blocks):
        for r in list(refs):
            if r in fixed or r == refs[0] and len(refs) > 1 and kinds[r] in ("ic", "connector"):
                continue
            c, k = d.components[r], kinds[r]
            nets = [p.net for p in c.pins.values() if p.net]
            if not nets or any(not (is_power(x) or is_ground(x)) for x in nets):
                continue
            rails = [x for x in nets if is_power(x)]
            target = None
            if k == "capacitor":
                from ..classify import parse_value
                v = parse_value(c.value)
                if v is not None and v >= 1e-6:
                    target = next((reg_src[x] for x in rails if x in reg_src), None)
                    if target is None:
                        target = next((conn_src[x] for x in rails if x in conn_src), None)
            elif k in ("fuse", "tvs", "diode", "ferrite", "inductor"):
                target = next((conn_src[x] for x in rails if x in conn_src), None)
                if target is None:
                    target = next((reg_src[x] for x in rails if x in reg_src), None)
            if target is not None and target != bi:
                refs.remove(r)
                blocks[target][1].append(r)


def _place_misc(d, blocks, kinds):
    """Clusters of leftover parts (joined by signal nets) move to the block that shares their least common rail."""
    mi = next((i for i, b in enumerate(blocks) if b[0] == "Miscellaneous"), None)
    if mi is None:
        return
    misc = [r for r in blocks[mi][1] if kinds[r] not in ("mechanical", "testpoint")]
    rail_blocks = defaultdict(set)
    for bi, (_, refs) in enumerate(blocks):
        if bi == mi:
            continue
        for r in refs:
            for nn in d.components[r].nets():
                if is_power(nn):
                    rail_blocks[nn].add(bi)
    sig = {r: {nn for nn in d.components[r].nets() if not is_power(nn) and not is_ground(nn)} for r in misc}
    clusters, seen = [], set()
    for r in misc:
        if r in seen:
            continue
        cl, todo = [], [r]
        while todo:
            x = todo.pop()
            if x in seen:
                continue
            seen.add(x)
            cl.append(x)
            todo += [y for y in misc if y not in seen and sig[x] & sig[y]]
        clusters.append(cl)
    n_blocks = max(1, len(blocks) - 1)
    for cl in clusters:
        rails = {nn for r in cl for nn in d.components[r].nets() if is_power(nn)}
        cands = [(len(rail_blocks[nn]), nn) for nn in rails if rail_blocks.get(nn) and
                 len(rail_blocks[nn]) <= max(1, n_blocks // 3)]
        if not cands:
            continue
        _, rail = min(cands)
        target = min(rail_blocks[rail])
        for r in cl:
            blocks[mi][1].remove(r)
            blocks[target][1].append(r)


class _SubDesign:
    """Just enough of Design for kicad_pcb._groups over a subset of parts."""

    def __init__(self, d, refs):
        self.components = {r: d.components[r] for r in refs}
        self.nets = d.nets

    def comp_nets(self, r):
        return self.components[r].nets()


def _cell_rank(c, k):
    return {"ic": 0, "connector": 1, "crystal": 2, "transistor": 3}.get(k, 5)


def _flags_cell(nets):
    """One power port + PWR_FLAG per rail that no power_out pin drives (keeps KiCad ERC clean)."""
    cv = Canvas()
    for i, net in enumerate(nets):
        x = i * 12.7
        if is_ground(net):
            cv.power(net, x, 5.08, 0)
            cv.wire((x, 0), (x, 5.08))
            cv.flag(x, 0, 0)
        else:
            cv.power(net, x, 0, 0)
            cv.wire((x, 0), (x, 5.08))
            cv.flag(x, 5.08, 180)
    cv.text("ERC power flags", -1.27, -8.89, 1.27, color=(120, 120, 120))
    return cv


def flag_nets(d):
    """Power/ground nets with no power_out pin on them."""
    out = []
    for net, nodes in sorted(d.nets.items()):
        if not (is_power(net) or is_ground(net)):
            continue
        if any((d.components[r].pins[p].type or "").startswith("power_out") for r, p in nodes):
            continue
        out.append(net)
    return out


# ------------------------------------------------------------------ drawn wires inside a block
def _seg_box(a, b, pad=0.0):
    return (min(a[0], b[0]) - pad, min(a[1], b[1]) - pad, max(a[0], b[0]) + pad, max(a[1], b[1]) + pad)


def _overlap(r, o):
    return r[0] < o[2] and r[2] > o[0] and r[1] < o[3] and r[3] > o[1]


def _on_segment(p, a, b, eps=1e-6):
    (x, y), (x1, y1), (x2, y2) = p, a, b
    if abs((x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)) > eps:
        return False
    return min(x1, x2) - eps <= x <= max(x1, x2) + eps and min(y1, y2) - eps <= y <= max(y1, y2) + eps


def _segments_touch(a, b, c, d):
    """Do two axis-parallel segments share any point?"""
    return (_on_segment(c, a, b) or _on_segment(d, a, b) or _on_segment(a, c, d) or _on_segment(b, c, d)
            or _overlap(_seg_box(a, b, 1e-6), _seg_box(c, d, 1e-6)))


def _label_box(it):
    _, net, x, y, angle = it[:5]
    L = _lw(net)
    if angle == 0:
        return (x, y - 1.5, x + L, y + 0.5)
    if angle == 180:
        return (x - L, y - 1.5, x, y + 0.5)
    return (x - 1.5, y - L, x + 0.5, y + L)


def _wire_local_labels(cv, outside):
    """Replace pairs of net labels inside a block with a drawn wire where an orthogonal path is clear.

    One label stays on the wire, so every net keeps its name (reviews, diffs and other sheets rely on net names).
    A path is used only if it crosses no symbol, label, power port or no-connect, and touches no other wire or pin
    except the two label points: a wire never merges nets by accident."""
    labels = defaultdict(list)
    for it in cv.items:
        if it[0] == "label":
            labels[it[1]].append(it)
    pins, sym_boxes = [], []
    for it in cv.items:
        if it[0] == "sym":
            b = it[1]["bbox"]
            sym_boxes.append((b[0] - 0.4, b[1] - 0.4, b[2] + 0.4, b[3] + 0.4))
            pins += [(x, y) for (x, y, _ux, _uy) in it[1]["pins_abs"].values()]
    removed, added = set(), []
    for net in sorted(labels):
        pair = labels[net]
        if len(pair) != 2:
            continue
        la, lb = pair
        a, b = (la[2], la[3]), (lb[2], lb[3])
        if a == b:
            continue
        keep = la          # always keep one label: the net keeps its name
        others = [it for it in cv.items if it not in (la, lb) and id(it) not in removed]
        blocked_boxes = list(sym_boxes)
        points = list(pins)
        wires = []
        for it in others + [("wire",) + w for w in added]:
            t = it[0]
            if t == "label":
                blocked_boxes.append(_label_box(it))
                points.append((it[2], it[3]))
            elif t == "power":
                x, y, (tx, ty, _j) = it[2], it[3], it[5]
                blocked_boxes.append((min(x, tx) - 1.8, min(y, ty) - 1.8, max(x, tx) + 1.8, max(y, ty) + 1.8))
                points.append((x, y))
            elif t in ("nc", "junction", "flag"):
                points.append((it[1], it[2]))
                blocked_boxes.append((it[1] - 1.0, it[2] - 1.0, it[1] + 1.0, it[2] + 1.0))
            elif t == "wire":
                wires.append((it[1], it[2]))
        if keep is not None:
            blocked_boxes.append(_label_box(keep))
        own = [w for w in wires if a in w or b in w]          # the two stubs ending at the label points
        foreign = [w for w in wires if w not in own]
        for path in ([a, b] if a[0] == b[0] or a[1] == b[1] else None,
                     [a, (b[0], a[1]), b], [a, (a[0], b[1]), b]):
            if not path:
                continue
            segs = list(zip(path, path[1:]))
            ok = True
            for p, q in segs:
                inner = _seg_box(p, q, 0.0)
                if any(_overlap(_seg_box(p, q, 0.05), bx) for bx in blocked_boxes):
                    ok = False
                elif any(_segments_touch(p, q, c, e) for c, e in foreign):
                    ok = False
                elif any(_on_segment(pt, p, q) and pt not in (a, b) for pt in points):
                    ok = False
                elif any(_on_segment(c, p, q) and c not in (a, b) or _on_segment(e, p, q) and e not in (a, b)
                         for c, e in own):
                    ok = False   # the new wire would run back along a stub: messy, skip
                del inner
                if not ok:
                    break
            if ok:
                for p, q in segs:
                    added.append((p, q))
                removed.add(id(lb))
                break
    if not added:
        return cv
    out = Canvas()
    out.items = [it for it in cv.items if id(it) not in removed]
    for p, q in added:
        out.items.append(("wire", p, q))
    out.bb = list(cv.bb)
    return out


def build_block(d, title, refs, syms, extra=None, outside=None):
    """One functional block as a Canvas (local coords), framed and titled.

    outside: nets that other blocks also use (they keep a label when wires are drawn inside this block)."""
    anchor_cv, cells = None, []
    banks = defaultdict(list)
    for r in refs:
        c, sym = d.components[r], syms[r]
        if sym.two_pin:
            a, b = c.pins[sym.top].net, c.pins[sym.bot].net
            ra, rb = _rank(a), _rank(b)
            if a and b and a != b and {ra, rb} == {0, 2}:
                key = (a, b) if ra > rb else (b, a)
                banks[key].append((c, sym))
                continue
            if (ra != 1 or rb != 1) and not (a is None and b is None):
                cells.append((1, _vertical_cell(c, sym)))
            else:
                cells.append((2, _series_cell(c, sym)))
        elif sym.kind == "ic" and len(c.pins) > 8 and anchor_cv is None and r == refs[0]:
            anchor_cv = _ic_cell(c, sym)
        elif sym.kind == "ic":
            cells.append((3, _ic_cell(c, sym)))
        else:
            cells.append((3, _small_multi_cell(c, sym)))
    for (top, bot), parts in sorted(banks.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        parts.sort(key=lambda t: natural_key(t[0].ref))
        for i in range(0, len(parts), 8):
            chunk = parts[i:i + 8]
            cells.append((0, _bank_cell(chunk, top, bot) if len(chunk) > 1 else _vertical_cell(*chunk[0])))
    if extra is not None:
        cells.append((9, extra))
    cells.sort(key=lambda t: t[0])
    cvs = [cv for _, cv in cells]
    out = Canvas()
    x_start, y_start = 0.0, 0.0
    if anchor_cv is not None:
        out.extend(anchor_cv.shifted(snap(-anchor_cv.bb[0]), snap(-anchor_cv.bb[1])))
        x_start = snap(out.bb[2] + GAP, G)
        target_h = max(out.h, 40.0)
    else:
        target_h = 0.0
    if cvs:
        area = sum((cv.w + 5) * (cv.h + 5) for cv in cvs)
        widest = max(cv.w for cv in cvs)
        if target_h:
            region_w = max(widest, min(200.0, area / target_h * 1.15))
        else:
            region_w = max(widest, min(220.0, math.sqrt(area) * 1.6))
        x, y, row_h = 0.0, 0.0, 0.0
        for cv in cvs:
            if x > 0 and x + cv.w > region_w:
                x, y, row_h = 0.0, y + row_h + 5.08, 0.0
            ox, oy = snap(x_start + x - cv.bb[0]), snap(y_start + y - cv.bb[1])
            out.extend(cv.shifted(ox, oy))
            x += cv.w + 5.08
            row_h = max(row_h, cv.h)
    if outside is not None:
        out = _wire_local_labels(out, outside)
    # frame + title
    framed = Canvas()
    x1, y1, x2, y2 = out.bb
    fx1, fy1, fx2, fy2 = x1 - 3.81, y1 - 10.16, x2 + 3.81, y2 + 3.81
    framed.rect(fx1, fy1, fx2, fy2, dashed=True, color=(100, 100, 100), width=0.2)
    framed.text(title, fx1 + 2.54, fy1 + 5.08, 2.54, color=(194, 0, 194), bold=True)
    framed.extend(out)
    return framed


# ------------------------------------------------------------------ pages
def _pack_pages(blocks, paper=None):
    """Shelf-pack framed blocks onto pages. Returns [(paper, W, H, [(title, canvas, dx, dy)])]."""
    order = {"A4": 0, "A3": 1, "A2": 2, "A1": 3, "A0": 4}
    base = next((p for p in PAPERS if p[0] == (paper or "A3")), PAPERS[1])

    def usable(p):
        return p[1] - 2 * MARGIN, p[2] - 2 * MARGIN - TB_H

    pages = []
    cur = None
    for title, cv in blocks:
        bw, bh = cv.w, cv.h
        p = base
        while (bw > usable(p)[0] or bh > usable(p)[1]) and order[p[0]] < 4:
            p = PAPERS[order[p[0]] + 1]
        if cur is None or cur["paper"] != p:
            cur = None
        placed = False
        if cur is not None:
            uw, uh = usable(cur["paper"])
            if cur["x"] + bw <= uw:
                if cur["y"] + bh <= uh:
                    cur["items"].append((title, cv, cur["x"], cur["y"]))
                    cur["x"] += bw + GAP
                    cur["row"] = max(cur["row"], bh)
                    placed = True
            if not placed and cur["y"] + cur["row"] + GAP + bh <= uh and bw <= uw:
                cur["y"] += cur["row"] + GAP
                cur["x"], cur["row"] = 0.0, 0.0
                cur["items"].append((title, cv, cur["x"], cur["y"]))
                cur["x"] += bw + GAP
                cur["row"] = bh
                placed = True
        if not placed:
            cur = {"paper": p, "x": bw + GAP, "y": 0.0, "row": bh, "items": [(title, cv, 0.0, 0.0)]}
            pages.append(cur)
    out = []
    for pg in pages:
        name, W, H = pg["paper"]
        uw, uh = usable(pg["paper"])
        rows = defaultdict(list)
        for t, cv, x, y in pg["items"]:
            rows[y].append((t, cv, x, y))
        ys = sorted(rows)
        row_h = {y: max(cv.h for _, cv, _, _ in rows[y]) for y in ys}
        extra_v = max(0.0, uh - (sum(row_h.values()) + GAP * (len(ys) - 1)))
        avg_h = sum(row_h.values()) / len(ys) if ys else 0
        add_v = snap(min(extra_v / len(ys), 0.25 * avg_h, 30.0)) if ys else 0
        items, y_cur = [], 0.0
        for y in ys:
            row = sorted(rows[y], key=lambda r: r[2])
            used = sum(cv.w for _, cv, _, _ in row) + GAP * (len(row) - 1)
            add_w = snap(max(0.0, uw - used) / len(row)) if len(ys) > 1 or len(row) > 1 else 0
            x_cur = 0.0
            for t, cv, _, _ in row:
                cv2 = _stretch(cv, add_w, row_h[y] - cv.h + add_v)
                items.append((t, cv2, snap(MARGIN + x_cur - cv2.bb[0]), snap(MARGIN + y_cur - cv2.bb[1])))
                x_cur += cv2.w + GAP
            y_cur += row_h[y] + add_v + GAP
        out.append((name, W, H, items))
    return out


def _stretch(cv, add_w, add_h):
    """Grow a block's frame (items[0]) by add_w x add_h and centre the contents horizontally in it."""
    if add_w <= 0 and add_h <= 0:
        return cv
    add_w, add_h = max(0.0, add_w), max(0.0, snap(add_h))
    dx = snap(add_w / 2)
    out = Canvas()
    fr = cv.items[0]
    out.items.append(("rect", fr[1], fr[2], fr[3] + add_w, fr[4] + add_h) + fr[5:])
    out.items.append(cv.items[1])
    for it in cv.items[2:]:
        out.items.append(_shift(it, dx, 0))
    out.bb = [cv.bb[0], cv.bb[1], cv.bb[2] + add_w, cv.bb[3] + add_h]
    return out


# ------------------------------------------------------------------ s-expression output
def _color(c):
    return f" (color {c[0]} {c[1]} {c[2]} 1)" if c else ""


def _lib_symbol(c, sym):
    nm = "hwgen:" + c.ref
    o = [f"\t\t(symbol {q(nm)}"]
    if not sym.show_numbers:
        o.append("\t\t\t(pin_numbers hide)")
    o.append("\t\t\t(pin_names (offset 0.762)" + (" hide)" if not sym.show_names else ")"))
    o.append("\t\t\t(exclude_from_sim no) (in_bom yes) (on_board yes)")
    o.append(f'\t\t\t(property "Reference" {q(c.ref)} (at 0 0 0) {FONT})')
    o.append(f'\t\t\t(property "Value" {q(c.value)} (at 0 0 0) {FONT})')
    o.append(f'\t\t\t(property "Footprint" {q(c.footprint)} (at 0 0 0) {FONT_HIDE})')
    o.append(f'\t\t\t(property "Datasheet" {q(c.props.get("datasheet", ""))} (at 0 0 0) {FONT_HIDE})')
    o.append(f"\t\t\t(symbol {q(c.ref + '_0_1')}\n\t\t\t\t" + "\n\t\t\t\t".join(sym.body) + "\n\t\t\t)")
    pins = []
    for p in sym.pins:
        pins.append(f"\t\t\t\t(pin {p.type} line (at {n(p.x)} {n(p.y)} {p.angle}) (length {n(p.length)})"
                    f"{' hide' if p.hidden else ''} (name {q(p.name)} {FONT}) (number {q(p.num)} {FONT}))")
    o.append(f"\t\t\t(symbol {q(c.ref + '_1_1')}\n" + "\n".join(pins) + "\n\t\t\t)")
    o.append("\t\t)")
    return "\n".join(o)


def _power_lib(net):
    gnd = is_ground(net)
    body, (vx, vy) = power_symbol_body(net, gnd)
    nm = "hwpwr:" + net
    return "\n".join([
        f"\t\t(symbol {q(nm)} (power) (pin_numbers hide) (pin_names (offset 0) hide)",
        "\t\t\t(exclude_from_sim no) (in_bom no) (on_board no)",
        f'\t\t\t(property "Reference" "#PWR" (at 0 0 0) {FONT_HIDE})',
        f'\t\t\t(property "Value" {q(net)} (at {n(vx)} {n(vy)} 0) {FONT})',
        f"\t\t\t(symbol {q(_safe(net) + '_0_1')}\n\t\t\t\t" + "\n\t\t\t\t".join(body) + "\n\t\t\t)",
        f"\t\t\t(symbol {q(_safe(net) + '_1_1')}\n\t\t\t\t(pin power_in line (at 0 0 {270 if gnd else 90}) "
        f"(length 0) hide (name {q(net)} {FONT}) (number \"1\" {FONT}))\n\t\t\t)",
        "\t\t)"])


FLAG_KEY = "\x00PWR_FLAG"


def _flag_lib():
    return "\n".join([
        '\t\t(symbol "hwpwr:PWR_FLAG" (power) (pin_numbers hide) (pin_names (offset 0) hide)',
        "\t\t\t(exclude_from_sim no) (in_bom no) (on_board no)",
        f'\t\t\t(property "Reference" "#FLG" (at 0 0 0) {FONT_HIDE})',
        f'\t\t\t(property "Value" "PWR_FLAG" (at 0 3.81 0) {FONT})',
        f'\t\t\t(symbol "PWR_FLAG_0_0"\n\t\t\t\t(pin power_out line (at 0 0 90) (length 0) (name "pwr" {FONT}) '
        f'(number "1" {FONT}))\n\t\t\t)',
        '\t\t\t(symbol "PWR_FLAG_0_1"\n\t\t\t\t(polyline (pts (xy 0 0) (xy 0 1.27) (xy -1.016 1.905) (xy 0 2.54) '
        '(xy 1.016 1.905) (xy 0 1.27)) (stroke (width 0) (type default)) (fill (type none)))\n\t\t\t)',
        "\t\t)"])


def _safe(s):
    return re.sub(r"[^A-Za-z0-9_]", "_", s) or "PWR"


def _just(j):
    return {"left": "(justify left)", "right": "(justify right)"}.get(j, "")


class _Writer:
    def __init__(self, proj, U, root_uuid):
        self.proj, self.U, self.root = proj, U, root_uuid
        self.pwr_n = 0

    def sheet(self, items, sheet_path, global_nets, page_info, cover_extra=None):
        """items: Canvas items (absolute). Returns the s-expression body after lib_symbols."""
        U, o = self.U, []
        libs, pwr_libs = {}, set()
        for it in items:
            if it[0] == "sym":
                libs[it[1]["ref"]] = _lib_symbol(it[1]["c"], it[1]["sym"])
            elif it[0] == "power":
                pwr_libs.add(it[1])
            elif it[0] == "flag":
                pwr_libs.add(FLAG_KEY)
        head = ["\t(lib_symbols"] + list(libs.values()) + [_flag_lib() if nn == FLAG_KEY else _power_lib(nn) for nn in sorted(pwr_libs)] + ["\t)"]
        for it in items:
            t = it[0]
            if t == "sym":
                p = it[1]
                c = p["c"]
                o.append(f'\t(symbol (lib_id {q("hwgen:" + c.ref)}) (at {n(p["x"])} {n(p["y"])} {p["rot"]}) (unit 1)')
                o.append(f'\t\t(exclude_from_sim no) (in_bom yes) (on_board yes) (dnp {"yes" if c.dnp else "no"})')
                o.append(f'\t\t(uuid {q(U("sym", c.ref))})')
                for (k, v, x, y, a, j, hidden) in p["props"]:
                    o.append(f'\t\t(property {q(k)} {q(v)} (at {n(x)} {n(y)} {a}) (effects (font (size 1.27 1.27)'
                             f'{" (bold yes)" if k == "Reference" else ""}) {_just(j)}{" hide" if hidden else ""}))')
                o.append(f'\t\t(property "Footprint" {q(c.footprint)} (at {n(p["x"])} {n(p["y"])} 0) {FONT_HIDE})')
                o.append(f'\t\t(property "Datasheet" {q(c.props.get("datasheet", ""))} (at {n(p["x"])} {n(p["y"])} 0) '
                         f'{FONT_HIDE})')
                if c.mpn:
                    o.append(f'\t\t(property "MPN" {q(c.mpn)} (at {n(p["x"])} {n(p["y"])} 0) {FONT_HIDE})')
                if c.description:
                    o.append(f'\t\t(property "Description" {q(c.description)} (at {n(p["x"])} {n(p["y"])} 0) '
                             f'{FONT_HIDE})')
                for num in sorted(c.pins, key=natural_key):
                    o.append(f'\t\t(pin {q(num)} (uuid {q(U("pin", c.ref, num))}))')
                o.append(f'\t\t(instances (project {q(self.proj)} (path {q(sheet_path)} (reference {q(c.ref)}) '
                         f'(unit 1))))')
                o.append("\t)")
            elif t == "flag":
                _, x, y, rot = it
                self.flag_n = getattr(self, "flag_n", 0) + 1
                ref = f"#FLG{self.flag_n:03d}"
                o.append(f'\t(symbol (lib_id "hwpwr:PWR_FLAG") (at {n(x)} {n(y)} {rot}) (unit 1)')
                o.append("\t\t(exclude_from_sim no) (in_bom no) (on_board no) (dnp no)")
                o.append(f'\t\t(uuid {q(U("flag", sheet_path, self.flag_n))})')
                o.append(f'\t\t(property "Reference" {q(ref)} (at {n(x)} {n(y)} 0) {FONT_HIDE})')
                o.append(f'\t\t(property "Value" "PWR_FLAG" (at {n(x + 1.27)} {n(y + (-3.81 if rot == 0 else 3.81))} 0) '
                         f'(effects (font (size 1.0 1.0)) (justify left)))')
                o.append(f'\t\t(pin "1" (uuid {q(U("flagpin", sheet_path, self.flag_n))}))')
                o.append(f'\t\t(instances (project {q(self.proj)} (path {q(sheet_path)} (reference {q(ref)}) '
                         f'(unit 1))))')
                o.append("\t)")
            elif t == "power":
                _, net, x, y, rot, (tx, ty, tj) = it
                self.pwr_n += 1
                ref = f"#PWR{self.pwr_n:03d}"
                o.append(f'\t(symbol (lib_id {q("hwpwr:" + net)}) (at {n(x)} {n(y)} {rot}) (unit 1)')
                o.append("\t\t(exclude_from_sim no) (in_bom no) (on_board no) (dnp no)")
                o.append(f'\t\t(uuid {q(U("pwr", sheet_path, self.pwr_n))})')
                o.append(f'\t\t(property "Reference" {q(ref)} (at {n(x)} {n(y)} 0) {FONT_HIDE})')
                o.append(f'\t\t(property "Value" {q(net)} (at {n(tx)} {n(ty)} 0) (effects (font (size 1.27 1.27)) '
                         f'{_just(tj)}))')
                o.append(f'\t\t(pin "1" (uuid {q(U("pwrpin", sheet_path, self.pwr_n))}))')
                o.append(f'\t\t(instances (project {q(self.proj)} (path {q(sheet_path)} (reference {q(ref)}) '
                         f'(unit 1))))')
                o.append("\t)")
            elif t == "wire":
                (x1, y1), (x2, y2) = it[1], it[2]
                o.append(f'\t(wire (pts (xy {n(x1)} {n(y1)}) (xy {n(x2)} {n(y2)})) (stroke (width 0) (type default)) '
                         f'(uuid {q(U("w", sheet_path, x1, y1, x2, y2))}))')
            elif t == "junction":
                o.append(f'\t(junction (at {n(it[1])} {n(it[2])}) (diameter 0) (color 0 0 0 0) '
                         f'(uuid {q(U("j", sheet_path, it[1], it[2]))}))')
            elif t == "nc":
                o.append(f'\t(no_connect (at {n(it[1])} {n(it[2])}) (uuid {q(U("nc", sheet_path, it[1], it[2]))}))')
            elif t == "label":
                _, net, x, y, ang = it
                just = "(justify right bottom)" if ang in (180, 270) else "(justify left bottom)"
                if net in global_nets:
                    shape = "bidirectional"
                    gj = "(justify right)" if ang in (180, 270) else "(justify left)"
                    o.append(f'\t(global_label {q(net)} (shape {shape}) (at {n(x)} {n(y)} {ang}) (fields_autoplaced yes) '
                             f'(effects (font (size 1.27 1.27)) {gj}) (uuid {q(U("gl", sheet_path, net, x, y))}))')
                else:
                    o.append(f'\t(label {q(net)} (at {n(x)} {n(y)} {ang}) (effects (font (size 1.27 1.27)) {just}) '
                             f'(uuid {q(U("l", sheet_path, net, x, y))}))')
            elif t == "text":
                _, s, x, y, size, color, bold, j, ang = it
                o.append(f'\t(text {q(s)} (exclude_from_sim no) (at {n(x)} {n(y)} {ang}) (effects (font (size {n(size)} '
                         f'{n(size)}){" (bold yes)" if bold else ""}{_color(color)}) (justify {j} bottom)) '
                         f'(uuid {q(U("t", sheet_path, s, x, y))}))')
            elif t == "rect":
                _, x1, y1, x2, y2, dashed, color, width = it
                o.append(f'\t(rectangle (start {n(x1)} {n(y1)}) (end {n(x2)} {n(y2)}) (stroke (width {n(width)}) '
                         f'(type {"dash" if dashed else "default"}){_color(color)}) (fill (type none)) '
                         f'(uuid {q(U("r", sheet_path, x1, y1))}))')
        return head, o


def _title_block(info, page_title=""):
    c = [f'(comment 1 {q(info.get("comment") or "Generated by hwtool - verify every pinout against the datasheet")})',
         f'(comment 2 {q(info.get("drawn_by", ""))})', f'(comment 3 {q(info.get("checked_by", ""))})',
         f'(comment 4 {q(info.get("doc_number", ""))})', f'(comment 5 {q(page_title)})']
    return (f'\t(title_block (title {q(info.get("title") or "")}) (date {q(info.get("date"))}) '
            f'(rev {q(info.get("rev", "A"))}) (company {q(info.get("company", ""))}) ' + " ".join(c) + ")")


def plan(d, paper=None):
    """Blocks and pages (deterministic): [(paper, W, H, [(title, canvas, dx, dy)])].
    Without an explicit paper: the smallest of A4/A3 that holds everything on one sheet, else A3 sheets."""
    syms = {r: make_symbol(c) for r, c in d.components.items()}
    if getattr(d, "sch_lib_symbols", False):  # spec "library_symbols": true -> official KiCad symbols where exact
        from .. import libsym
        for r, c in d.components.items():
            if syms[r].kind == "ic" and kind(c) in ("ic", "transistor"):
                try:
                    ls = libsym.drawing_symbol(c)
                except OSError:
                    ls = None
                if ls is not None:
                    syms[r] = ls
    blocks = []
    groups = list(_blocks(d))
    nets_of = [{p.net for r in refs for p in d.components[r].pins.values() if p.net} for _, refs in groups]
    for i, (t, refs) in enumerate(groups):
        outside = set().union(*(n for j, n in enumerate(nets_of) if j != i)) if len(groups) > 1 else set()
        anchor = refs[0]
        refs = sorted(refs, key=lambda r: (r != anchor, _cell_rank(d.components[r], kind(d.components[r])),
                                           natural_key(r)))
        fl = flag_nets(d) if not blocks else []
        blocks.append((t, build_block(d, t, refs, syms, _flags_cell(fl) if fl else None, outside=outside)))
    if paper:
        return _pack_pages(blocks, paper)
    for p in ("A4", "A3"):
        pages = _pack_pages(blocks, p)
        if len(pages) == 1 and pages[0][0] == p:
            return pages
    return _pack_pages(blocks, "A3")


def _uuid_fn(proj):
    def U(*k):
        return str(uuid.uuid5(NS, proj + "|" + "|".join(map(str, k))))
    return U


def _page_title(items):
    ts = [t for t, *_ in items]
    return ", ".join(ts[:3]) + (" ..." if len(ts) > 3 else "")


def _child(stem, i, items):
    """(sheet name, file name) of page i (0-based) in a multi-sheet design."""
    return f"{i + 2}. {_page_title(items)}".replace("/", "-")[:60], f"{stem}_p{i + 2}.kicad_sch"


def symbol_paths(d, paper=None, stem=None):
    """{ref: (symbol path, sheet name, sheet file)} exactly as write_kicad_sch writes them (links footprints to
    symbols). paper defaults to d.sch_paper when the caller set it from the spec."""
    U = _uuid_fn(d.name)
    stem = stem or d.name
    pages = plan(d, paper or getattr(d, "sch_paper", None))
    out = {}
    for i, (_, _, _, items) in enumerate(pages):
        if len(pages) == 1:
            pre, sname, sfile = "", "Root", f"{stem}.kicad_sch"
        else:
            pre = "/" + U("sheet", i + 2)
            sname, sfile = _child(stem, i, items)
        for _, cv, _, _ in items:
            for it in cv.items:
                if it[0] == "sym":
                    out[it[1]["ref"]] = (f"{pre}/{U('sym', it[1]['ref'])}", sname, sfile)
    return out


def write_kicad_sch(d, path, title=None, rev="A", company="", info=None):
    """Write the schematic (one file, or a cover sheet + one file per page). Returns (root_uuid, U);
    U.sheets = [(uuid, name, file)], U.paths = {ref: symbol path}."""
    from pathlib import Path
    path = Path(path)
    proj = d.name
    U = _uuid_fn(proj)
    info = dict(info or {})
    info.setdefault("title", title or proj)
    info.setdefault("rev", rev)
    info.setdefault("company", company)
    info["date"] = info.get("date") or datetime.date.today().isoformat()
    pages = plan(d, info.get("paper"))
    root = U("root")
    W_ = _Writer(proj, U, root)
    multi = len(pages) > 1
    net_pages = defaultdict(set)
    for i, (_, _, _, items) in enumerate(pages):
        for _, cv, _, _ in items:
            for it in cv.items:
                if it[0] == "label":
                    net_pages[it[1]].add(i)
    global_nets = {nn for nn, s in net_pages.items() if len(s) > 1}
    U.sheets, U.paths = [(root, "Root", path.name)], {}
    U.pathinfo = {}

    def page_items(items):
        allit = []
        for _, cv, dx, dy in items:
            allit += cv.shifted(dx, dy).items
        return allit

    def header(paper_name, sheet_uuid, page_title):
        return ["(kicad_sch", "\t(version 20231120)", '\t(generator "hwtool")', '\t(generator_version "8.0")',
                f"\t(uuid {q(sheet_uuid)})", f"\t(paper {q(paper_name)})", _title_block(info, page_title)]

    page_title_of = _page_title

    if not multi:
        paper_name, W, H, items = pages[0]
        allit = page_items(items)
        head, body = W_.sheet(allit, "/" + root, global_nets, None)
        for it in allit:
            if it[0] == "sym":
                U.paths[it[1]["ref"]] = "/" + U("sym", it[1]["ref"])
                U.pathinfo[it[1]["ref"]] = ("/", "/", U("sym", it[1]["ref"]))
        txt = header(paper_name, root, page_title_of(items)) + head + body + \
            ['\t(sheet_instances (path "/" (page "1")))', ")"]
        path.write_text("\n".join(txt) + "\n", encoding="utf-8", newline="\n")
        return root, U

    # cover / index sheet + one child file per page
    stem = path.stem
    children = []
    for i, (paper_name, W, H, items) in enumerate(pages):
        su = U("sheet", i + 2)
        ptitle = page_title_of(items)
        sname, fname = _child(stem, i, items)
        children.append((su, sname, fname, items))
        allit = page_items(items)
        spath = f"/{root}/{su}"
        head, body = W_.sheet(allit, spath, global_nets, None)
        for it in allit:
            if it[0] == "sym":
                U.paths[it[1]["ref"]] = f"/{su}/{U('sym', it[1]['ref'])}"
                U.pathinfo[it[1]["ref"]] = (f"/{sname}/", f"/{su}/", U("sym", it[1]["ref"]))
        txt = header(paper_name, U("file", i + 2), ptitle) + head + body + [")"]
        (path.parent / fname).write_text("\n".join(txt) + "\n", encoding="utf-8", newline="\n")
        U.sheets.append((su, children[-1][1], fname))
    cover = _cover(info, children, d)
    head, body = W_.sheet(cover.items, "/" + root, global_nets, None)
    sheets = []
    for (su, name, fname, items), (x, y, w, h) in zip(children, _cover_slots(len(children))):
        sheets.append(
            f'\t(sheet (at {n(x)} {n(y)}) (size {n(w)} {n(h)}) (fields_autoplaced yes) (stroke (width 0.1524) '
            f'(type solid)) (fill (color 255 255 225 1)) (uuid {q(su)})\n'
            f'\t\t(property "Sheetname" {q(name)} (at {n(x)} {n(y - 0.7)} 0) (effects (font (size 1.524 1.524) (bold yes)) '
            f'(justify left bottom)))\n'
            f'\t\t(property "Sheetfile" {q(fname)} (at {n(x)} {n(y + h + 0.6)} 0) (effects (font (size 1.27 1.27)) '
            f'(justify left top)))\n'
            f'\t\t(instances (project {q(proj)} (path {q("/" + root)} (page {q(str(len(sheets) + 2))}))))\n\t)')
    txt = header("A3", root, "Cover sheet and index") + head + body + sheets + \
        ['\t(sheet_instances (path "/" (page "1")))', ")"]
    path.write_text("\n".join(txt) + "\n", encoding="utf-8", newline="\n")
    return root, U


def _cover_slots(k):
    """Sheet-symbol boxes on the cover (A3): a grid in the lower-left area."""
    out, cols = [], 3
    w, h = 80.0, 22.86
    for i in range(k):
        r, c = divmod(i, cols)
        out.append((snap(25.4 + c * (w + 12.7)), snap(132.08 + r * (h + 12.7)), w, h))
    return out


def _cover(info, children, d):
    cv = Canvas()
    cv.text(info.get("title") or d.name, 25.4, 38.1, 6.0, bold=True, color=(0, 0, 132))
    sub = info.get("subtitle") or info.get("description") or ""
    if sub:
        cv.text(sub[:110], 25.4, 46.99, 2.54, color=(60, 60, 60))
    rows = [("Project", d.name), ("Revision", info.get("rev", "A")), ("Date", info.get("date", "")),
            ("Company", info.get("company", "")), ("Drawn by", info.get("drawn_by", "")),
            ("Checked by", info.get("checked_by", "")), ("Document no.", info.get("doc_number", ""))]
    y = 58.42
    cv.rect(25.4, y - 5.08, 165.1, y + len(rows) * 5.08 - 2.54, dashed=False, color=(0, 0, 0), width=0.2)
    for k, v in rows:
        cv.text(k, 27.94, y, 1.8, bold=True)
        cv.text(str(v), 63.5, y, 1.8)
        y += 5.08
    # sheet index
    cv.text("SHEET INDEX", 190.5, 53.34, 2.54, bold=True, color=(194, 0, 194))
    y = 60.96
    cv.text("1", 190.5, y, 1.8, bold=True)
    cv.text("Cover sheet, index, notes", 200.66, y, 1.8)
    for i, (_, name, fname, items) in enumerate(children):
        y += 5.08
        cv.text(str(i + 2), 190.5, y, 1.8, bold=True)
        cv.text(", ".join(t for t, *_ in items)[:95], 200.66, y, 1.8)
    # notes + revision history
    notes = [s.strip() for s in re.split(r"(?<=[.;])\s+", info.get("notes", "") or "") if s.strip()]
    notes += ["Unless otherwise specified: resistors in ohms, capacitors in farads (values as marked).",
              "Power and ground symbols with the same name are connected across all sheets.",
              "Net labels with flag outlines (global labels) continue on the sheets listed in the index.",
              "Generated by hwtool: verify every IC pinout against its datasheet before layout."]
    y = max(y + 12.7, 101.6)
    y = min(y, 101.6)
    cv.text("NOTES", 190.5, 101.6, 2.54, bold=True, color=(194, 0, 194))
    yy = 109.22
    for i, s in enumerate(notes[:8]):
        cv.text(f"{i + 1}. {s}"[:120], 190.5, yy, 1.6)
        yy += 4.32
    cv.text("SHEETS", 25.4, 124.46, 2.54, bold=True, color=(194, 0, 194))
    cv.text("REVISION HISTORY", 190.5, 152.4 + 22.86, 2.54, bold=True, color=(194, 0, 194))
    ry = 182.88
    cv.rect(190.5, ry - 5.08, 393.7, ry + 7.62, dashed=False, color=(0, 0, 0), width=0.2)
    for x, t in ((193.04, "Rev"), (210.82, "Date"), (243.84, "Description"), (350.52, "Approved")):
        cv.text(t, x, ry - 1.27, 1.8, bold=True)
    for x, t in ((193.04, info.get("rev", "A")), (210.82, info.get("date", "")),
                 (243.84, "Initial release"), (350.52, info.get("checked_by", ""))):
        cv.text(str(t), x, ry + 5.08, 1.8)
    for i, (_, name, fname, items) in enumerate(children):
        x, yb, w, h = _cover_slots(len(children))[i]
        for j, t in enumerate([t for t, *_ in items][:4]):
            cv.text("- " + t[:40], x + 2.54, yb + 5.08 + j * 4.32, 1.5, color=(60, 60, 60))
    return cv


def write_kicad_pro(path, proj, root_uuid, sheets=None):
    import json
    data = {"meta": {"filename": f"{proj}.kicad_pro", "version": 1}, "boards": [], "libraries": {},
            "sheets": [[u, nm] for u, nm, *_ in (sheets or [(root_uuid, "Root")])], "text_variables": {}}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
