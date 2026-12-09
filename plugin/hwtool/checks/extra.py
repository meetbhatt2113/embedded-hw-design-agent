"""Check packs: I/O voltage compatibility (S040), MCU strapping pins (S041), test-point coverage (S042),
reverse-polarity protection (S043), debug access (S044), assembly spacing (P030), fiducials (P031), double-sided
assembly (P032)."""
from __future__ import annotations

import math
import re
from collections import defaultdict

from ..classify import is_ground, is_power, is_unconnected, kind
from . import Finding
from .power import net_v

IO_SUPPLY = re.compile(r"^(VDDIO|VCCIO|IOVDD|VIO|DVDD|VDD_?IO\d*)$", re.I)
CORE_SUPPLY = re.compile(r"^(VDD|VCC|VDD33|VCC33|3V3|V3|VDDA?|AVDD|VDD\d*|VCC\d*|VBAT)$", re.I)
TRANSLATOR = re.compile(r"TXS0|TXB0|TXU0|LSF0|PCA9306|SN74LVC1T45|SN74LVC2T45|74AVC|NTB0|ADUM|ISO7|SI86|"
                        r"LEVEL.?SHIFT|TRANSLAT", re.I)
DRIVE = ("output", "bidirectional", "tri_state", "power_out")
RECEIVE = ("input", "bidirectional")


def _f(*a, **k):
    return Finding(*a, **k)


def _io_rail(d, c):
    """I/O supply voltage of an IC (VDDIO-type pins first, then VDD/VCC); None if unknown."""
    for pat in (IO_SUPPLY, CORE_SUPPLY):
        vs = [net_v(d, p.net) for p in c.pins.values() if p.net and pat.match((p.name or "").strip())
              and is_power(p.net)]
        vs = [v for v in vs if v]
        if vs:
            return max(vs)
    return None


def chk_io_levels(c):
    d = c.d
    rails = {}
    for ref, comp in d.components.items():
        if c.kind.get(ref) == "ic" and not TRANSLATOR.search(f"{comp.value} {comp.mpn} {comp.description}") \
                and not c.is_reg(ref):
            rails[ref] = _io_rail(d, comp)
    over, weak = [], []
    for net, nodes in d.nets.items():
        if is_power(net) or is_ground(net):
            continue
        drv, rcv = [], []
        for ref, num in nodes:
            v = rails.get(ref)
            if v is None:
                continue
            t = (d.components[ref].pins[num].type or "").split("+")[0]
            if t in DRIVE:
                drv.append((ref, num, v))
            if t in RECEIVE:
                rcv.append((ref, num, v))
        for dr, dn, vd in drv:
            for rr, rn, vr in rcv:
                if rr == dr:
                    continue
                if vd > vr + 0.5:
                    over.append((net, f"{dr}.{dn} ({vd:g} V) drives {rr}.{rn} ({vr:g} V)", [dr, rr]))
                elif vd < 0.7 * vr - 0.05:
                    weak.append((net, f"{dr}.{dn} ({vd:g} V) drives {rr}.{rn} ({vr:g} V)", [dr, rr]))
    out = []
    if over:
        out.append(_f("S040", "error", f"{len(over)} signal(s) drive an input above its supply voltage",
                      "; ".join(f"{n}: {t}" for n, t, _ in over[:15]) + ". Unless the input is 5 V tolerant (check the "
                      "datasheet 'FT' pin column / absolute max VIN), current flows into the protection diodes: latch-up, "
                      "back-powering the lower rail, or a damaged pin.",
                      "Add a level translator (e.g. TXS0108E, SN74LVC1T45), a resistor divider for slow inputs, or a series "
                      "resistor plus a 5 V tolerant input.", sorted({r for _, _, rs in over for r in rs}),
                      sorted({n for n, _, _ in over})))
    if weak:
        out.append(_f("S040", "warning", f"{len(weak)} signal(s) may not reach the receiver's logic-high level",
                      "; ".join(f"{n}: {t}" for n, t, _ in weak[:15]) + ". CMOS VIH is typically 0.7 x VCC: a 3.3 V output "
                      "is below that for a 5 V CMOS input.",
                      "Use a receiver with TTL-compatible thresholds (74HCT/ACT), a level translator, or run both at the "
                      "same voltage.", sorted({r for _, _, rs in weak for r in rs}), sorted({n for n, _, _ in weak})))
    return out


# ESP32 family strapping pins: (pin-name regex, what is wrong, severity, condition) per family
STRAPS = {
    "esp32": [(r"^(IO|GPIO)12$|^MTDI$", "pull-up", "error",
               "GPIO12 (MTDI) selects the flash voltage at reset: high = 1.8 V. With a pull-up the module's 3.3 V "
               "flash browns out and the ESP32 does not boot."),
              (r"^(IO|GPIO)2$", "pull-up", "warning",
               "GPIO2 must be low or floating to enter download mode; a pull-up blocks flashing over UART."),
              (r"^(IO|GPIO)0$", "pull-down", "warning",
               "GPIO0 low at reset always enters download mode: the application never starts.")],
    "esp32-s3": [(r"^(IO|GPIO)45$", "pull-up", "error",
                  "GPIO45 selects VDD_SPI voltage: high = 1.8 V. With 3.3 V flash/PSRAM the module will not boot."),
                 (r"^(IO|GPIO)46$", "pull-up", "warning",
                  "GPIO46 must be low for download mode (with GPIO0 low)."),
                 (r"^(IO|GPIO)0$", "pull-down", "warning", "GPIO0 low at reset enters download mode.")],
    "esp32-c3": [(r"^(IO|GPIO)8$", "pull-down", "warning",
                  "GPIO8 must be high for UART download mode."),
                 (r"^(IO|GPIO)9$", "pull-down", "warning", "GPIO9 low at reset enters download mode.")],
}


def _family(comp):
    t = f"{comp.value} {comp.mpn}".upper()
    if re.search(r"ESP32-?S3", t):
        return "esp32-s3"
    if re.search(r"ESP32-?C3|ESP32-?C6|ESP8685", t):
        return "esp32-c3"
    if re.search(r"ESP32(?!-?[SCH]\d)", t):
        return "esp32"
    return None


def _pulls(c, net):
    """('pull-up' | 'pull-down', resistor ref) for resistors from the net to a rail / ground."""
    out = []
    for r in c.of_kind(net, "resistor"):
        others = c.d.comp_nets(r) - {net}
        if any(is_power(o) for o in others):
            out.append(("pull-up", r))
        elif any(is_ground(o) for o in others):
            out.append(("pull-down", r))
    return out


def chk_strapping(c):
    out = []
    for ref, comp in sorted(c.d.components.items()):
        fam = _family(comp)
        if not fam or c.kind.get(ref) != "ic":
            continue
        for p in comp.pins.values():
            if not p.net:
                continue
            for pat, bad, sev, why in STRAPS[fam]:
                if not re.match(pat, (p.name or "").strip(), re.I):
                    continue
                hits = [r for kind_, r in _pulls(c, p.net) if kind_ == bad]
                tied = (bad == "pull-up" and is_power(p.net)) or (bad == "pull-down" and is_ground(p.net))
                if hits or tied:
                    out.append(_f("S041", sev, f"{ref} strapping pin {p.name} has a {bad}",
                                  why + (f" Found: {', '.join(hits)} on {p.net}." if hits else f" Pin tied to {p.net}."),
                                  "Remove the strap or move the function to a non-strapping GPIO; if the strap is "
                                  "intentional, document it and waive this finding.", [ref] + hits, [p.net]))
    return out


def chk_test_points(c):
    d = c.d
    tps = [r for r, k in c.kind.items() if k == "testpoint"]
    rails = sorted(n for n in d.nets if is_power(n) and len(d.nets[n]) > 1)
    if not tps:
        if len(d.components) >= 20 and rails:
            return [_f("S042", "info", "No test points", f"{len(d.components)} parts, rails {', '.join(rails[:10])}",
                       "Add a test point on every rail, GND and key signals (reset, UART, enable) for bring-up and "
                       "production test.")]
        return []
    probed = {n for r in tps for n in d.comp_nets(r)}
    missing = [n for n in rails if n not in probed]
    if missing:
        return [_f("S042", "info", f"{len(missing)} rail(s) without a test point", ", ".join(missing),
                   "Add a test point (or an accessible pad) on each rail so it can be measured in production test.",
                   [], missing)]
    return []


# ------------------------------------------------------------------ PCB / assembly
def pcb_checks(d):
    out = []
    if not d.has_layout or not d.pads:
        return out
    from .hv import _seg_seg
    pads = []
    for p in d.pads:
        if not p.ref:
            continue
        a = math.radians(getattr(p, "rot", 0.0))
        long_, short = (p.w, p.h) if p.w >= p.h else (p.h, p.w)
        ang = a if p.w >= p.h else a + math.pi / 2
        hl = (long_ - short) / 2
        dx, dy = hl * math.cos(ang), -hl * math.sin(ang)
        side = "*" if (not p.layers or any(l.startswith("*") for l in p.layers)) else \
            ("B" if any(l.startswith("B.") for l in p.layers) else "F")
        pads.append((p.ref, side, (p.x - dx, p.y - dy, p.x + dx, p.y + dy), short / 2, p))
    grid, cell = defaultdict(list), 5.0
    for i, q in enumerate(pads):
        x1, y1, x2, y2 = q[2]
        for gx in range(int(min(x1, x2) // cell) - 1, int(max(x1, x2) // cell) + 2):
            for gy in range(int(min(y1, y2) // cell) - 1, int(max(y1, y2) // cell) + 2):
                grid[(gx, gy)].append(i)
    close = {}
    for i, q in enumerate(pads):
        x1, y1, x2, y2 = q[2]
        cands = set()
        for gx in range(int(min(x1, x2) // cell), int(max(x1, x2) // cell) + 1):
            for gy in range(int(min(y1, y2) // cell), int(max(y1, y2) // cell) + 1):
                cands.update(j for j in grid[(gx, gy)] if j > i)
        for j in cands:
            o = pads[j]
            if o[0] == q[0] or not (q[1] == o[1] or "*" in (q[1], o[1])):
                continue
            if q[4].net and q[4].net == o[4].net:
                continue
            gap = _seg_seg(q[2], o[2]) - q[3] - o[3]
            if gap < 0.2:
                key = tuple(sorted((q[0], o[0])))
                close[key] = min(gap, close.get(key, 9))
    if close:
        items = sorted(close.items(), key=lambda kv: kv[1])
        out.append(_f("P030", "warning" if items[0][1] >= 0 else "error",
                      f"{len(items)} part pair(s) with pads closer than 0.2 mm",
                      "; ".join(f"{a}-{b}: {max(g, 0):.2f} mm" + (" (OVERLAP)" if g < 0 else "") for (a, b), g in items[:20]) +
                      ". Pads of different parts this close bridge with solder and block rework / AOI.",
                      "Keep >= 0.25 mm pad-to-pad between parts (>= 0.5 mm next to tall or THT parts); check courtyards "
                      "in the EDA DRC.", sorted({r for k in close for r in k})))
    # fiducials: fine pitch without fiducials
    fine = []
    by_ref = defaultdict(list)
    for p in d.pads:
        if p.ref:
            by_ref[p.ref].append(p)
    for ref, ps in by_ref.items():
        if len(ps) < 6:
            continue
        dists = [math.hypot(a.x - b.x, a.y - b.y) for i, a in enumerate(ps) for b in ps[i + 1:]
                 if a.num != b.num]
        dists = [x for x in dists if x > 0.05]  # stacked pads (same pin twice, split thermal pads) are not pitch
        pitch = min(dists, default=9)
        if pitch < 0.66:
            fine.append(f"{ref} ({pitch:.2f} mm)")
    has_fid = any(re.match(r"FID", r, re.I) or "FIDUCIAL" in (c.footprint or "").upper()
                  for r, c in d.components.items())
    if fine and not has_fid:
        out.append(_f("P031", "info", "Fine-pitch parts but no fiducials", ", ".join(fine[:10]),
                      "Add 3 global fiducials (1 mm copper, 2-3 mm mask opening) in an L pattern, plus local fiducials "
                      "next to <= 0.5 mm pitch parts, for pick-and-place accuracy.", [f.split()[0] for f in fine]))
    out += antenna_edge(d)
    bottom = sorted(r for r, c in d.components.items() if (c.layer or "").startswith("B"))
    if bottom:
        out.append(_f("P032", "info", f"{len(bottom)} part(s) on the bottom side",
                      ", ".join(bottom[:30]) + ". Double-sided assembly needs a second reflow pass (or hand/wave "
                      "soldering) and usually costs more.",
                      "Move parts to the top side if space allows; keep heavy parts on top.", bottom))
    return out


RF_MODULE = re.compile(r"WROOM|WROVER|ESP32-[CS]\d-MINI|ESP-12|NINA-|RFM9|\bE22-|HC-0[56]", re.I)


def antenna_edge(d):
    """P040: a module's PCB antenna must sit at (or over) the board edge, never inside the board.
    The antenna side is the module side without pads; its end lies ~7.5 mm beyond the last pad row (WROOM)."""
    if not d.outline:
        return []
    x0, y0, x1, y1 = d.outline
    out = []
    for ref, c in sorted(d.components.items()):
        if not RF_MODULE.search(f"{c.value} {c.footprint} {c.mpn}"):
            continue
        ps = [p for p in d.pads if p.ref == ref]
        if len(ps) < 6:
            continue
        px0, px1 = min(p.x for p in ps), max(p.x for p in ps)
        py0, py1 = min(p.y for p in ps), max(p.y for p in ps)
        sides = {"top": sum(abs(p.y - py0) < 1.0 for p in ps), "bottom": sum(abs(p.y - py1) < 1.0 for p in ps),
                 "left": sum(abs(p.x - px0) < 1.0 for p in ps), "right": sum(abs(p.x - px1) < 1.0 for p in ps)}
        side = min(sides, key=sides.get)
        gap = {"top": py0 - y0, "bottom": y1 - py1, "left": px0 - x0, "right": x1 - px1}[side]
        inside = gap - 7.5
        if inside > 1.5:
            out.append(_f("P040", "warning", f"{ref} antenna is ~{inside:.0f} mm inside the board edge",
                          f"The antenna end of {ref} ({c.value}) points to the {side} and ends about {inside:.1f} mm "
                          "inside the board outline. Copper and FR-4 around a PCB antenna detune it and cut range; "
                          "Espressif: place the antenna outside the base board, feed point at the edge, never in the "
                          "middle of the board (knowledge/esp32-module.md).",
                          f"Move {ref} so its antenna overhangs the {side} board edge (or cut the board away under "
                          "and beside the antenna), with no copper on any layer under the antenna.", [ref]))
    return out


# ---- S043: DC input without reverse-polarity protection ---------------------------------------------------------
POWER_IN_CONN = re.compile(r"barrel|jack|dc.?in|terminal|screw|power|pwr|supply|vin|batt|BarrelJack|TerminalBlock",
                           re.I)
POWER_IN_NET = re.compile(r"(^|[^A-Z])(VIN|V_?IN|IN|EXT|DC|VSUP|VSUPPLY|VCC_?IN|PWR_?IN|BAT|VBAT_?IN)([^A-Z]|$)", re.I)
REG_OUT_PIN = re.compile(r"^(VOUT|VO|OUT|OUTPUT|SW|LX|V_?BAT|BAT)$", re.I)
PASS_THROUGH = ("fuse", "ferrite", "inductor")


def _driven(c, net, seen=None):
    """Is the rail driven from inside the board (regulator / charger output) or from a USB connector?"""
    d = c.d
    seen = seen or set()
    if net in seen:
        return False
    seen.add(net)
    for r, p in d.nets.get(net, []):
        comp, pin = d.components[r], d.components[r].pins[p]
        if (pin.type or "").startswith("power_out") or (c.kind.get(r) == "ic" and REG_OUT_PIN.match(pin.name or "")):
            return True
        if c.kind.get(r) == "connector" and re.search(r"USB", f"{r} {comp.value} {comp.footprint}", re.I):
            return True
        if c.kind.get(r) in PASS_THROUGH:
            for other in d.comp_nets(r) - {net}:
                if not is_ground(other) and _driven(c, other, seen):
                    return True
    return False


def _series_protected(c, net, seen=None):
    """A series diode or transistor (P-FET / ideal diode) on the input path, looking through fuses / ferrites."""
    d = c.d
    seen = seen or set()
    if net in seen:
        return False
    seen.add(net)
    for r in d.net_comps(net):
        k = c.kind.get(r)
        others = {o for o in d.comp_nets(r) - {net} if not is_ground(o)}
        if k in ("diode", "transistor") and others:
            return True
        comp = d.components[r]
        if k == "ic" and re.search(r"ideal.?diode|LM7480|LM5050|LTC4359|LTC4412|MAX40200|TPS2121|reverse",
                                   f"{comp.value} {comp.mpn} {comp.description}", re.I):
            return True
        if k in PASS_THROUGH and any(_series_protected(c, o, seen) for o in others):
            return True
    return False


def chk_reverse_polarity(c):
    d = c.d
    out = []
    for ref, k in c.kind.items():
        if k != "connector":
            continue
        comp = d.components[ref]
        text = f"{ref} {comp.value} {comp.footprint} {comp.description}"
        nets = comp.nets()
        if re.search(r"USB", text, re.I) or not (nets & c.gnd):
            continue  # USB is keyed; a supply input needs a ground pin
        for net in sorted(n for n in nets if n in c.pwr and n not in c.gnd):
            if _driven(c, net):
                continue  # an output of this board (header / battery charger output), not a supply input
            if not (POWER_IN_CONN.search(text) or POWER_IN_NET.search(net)):
                continue
            if not any(c.kind.get(r) == "ic" for n in [net] + [o for r in c.of_kind(net, *PASS_THROUGH)
                                                                for o in d.comp_nets(r)] for r in d.net_comps(n)):
                continue  # nothing powered from it (e.g. a pass-through terminal)
            if _series_protected(c, net):
                continue
            out.append(_f("S043", "warning", f"Supply input {ref} '{net}' has no reverse-polarity protection",
                          f"{ref} feeds '{net}' to the board with nothing in series that blocks a reversed supply. A "
                          "swapped barrel plug or terminal wiring drives current backwards through every IC's ESD "
                          "diodes and reverse-biases polarised capacitors: the board is usually destroyed.",
                          "Add a series Schottky diode (simple, ~0.3-0.5 V drop), a P-MOSFET with gate to GND through "
                          "a resistor (zener gate clamp above ~12 V), or an ideal-diode controller for high current. "
                          "A TVS alone does not protect against reverse polarity at supply currents.",
                          [ref], [net]))
    return out


# ---- S044: MCU debug / programming interface not reachable ------------------------------------------------------
DEBUG_RE = re.compile(r"^(SWDIO|SWD|SWCLK|SWCK|SWO|TCK|TMS|TDI|TDO|JTCK|JTMS|JTDI|JTDO|NTRST)$", re.I)
# MCUs whose symbols name the debug pins by port: STM32 (all families) PA13 = SWDIO, PA14 = SWCLK
DEBUG_PIN_ALIASES = [(r"^STM32", {"PA13": "SWDIO", "PA14": "SWCLK"})]


def _reaches_access(c, net, seen=None):
    """Net reaches a connector or test point, directly or through one series resistor."""
    d = c.d
    if any(c.kind.get(r) in ("connector", "testpoint") for r in d.net_comps(net)):
        return True
    for r in c.of_kind(net, "resistor"):
        for o in d.comp_nets(r) - {net}:
            if o not in c.pwr and o not in c.gnd and any(c.kind.get(x) in ("connector", "testpoint")
                                                         for x in d.net_comps(o)):
                return True
    return False


def chk_debug_access(c):
    d = c.d
    out = []
    for ref, k in c.kind.items():
        if k != "ic":
            continue
        comp = d.components[ref]
        alias = next((m for pat, m in DEBUG_PIN_ALIASES if re.search(pat, f"{comp.value} {comp.mpn}", re.I)), {})
        dbg = [(alias.get((p.name or "").upper(), p.name), p.net) for p in comp.pins.values()
               if DEBUG_RE.match((p.name or "").strip()) or (p.name or "").upper() in alias
               or (p.net and DEBUG_RE.match(p.net.strip().lstrip("/")))]
        if not dbg:
            continue
        used = [(n, net) for n, net in dbg if net and not is_unconnected(net)]
        if not used:
            out.append(_f("S044", "info", f"{ref} ({comp.value}) debug pins are not connected",
                          f"Debug pins {', '.join(sorted({n for n, _ in dbg}))} are left open: the board can only "
                          "be programmed through a bootloader, and a bricked or locked part cannot be recovered.",
                          "Bring SWDIO, SWCLK, NRST, GND and VREF to a header or test pads (Tag-Connect footprint "
                          "costs no parts), even if production uses the bootloader.", [ref]))
            continue
        if not any(_reaches_access(c, net) for _, net in used):
            out.append(_f("S044", "warning", f"{ref} ({comp.value}) debug interface has no header or test point",
                          f"Debug nets {', '.join(sorted({net for _, net in used}))} do not reach any connector or "
                          "test point: there is no way to attach a probe to program or debug the board.",
                          "Route SWDIO / SWCLK (or JTAG) with NRST, GND and VREF to a header, a Tag-Connect footprint "
                          "or test pads.", [ref], sorted({net for _, net in used})))
    return out


def schematic_checks(c):
    return chk_io_levels(c) + chk_strapping(c) + chk_test_points(c) + chk_reverse_polarity(c) + chk_debug_access(c)
