"""Schematic / netlist rule checks (ERC-plus: things a senior hardware engineer looks for)."""
import re
from collections import defaultdict

from ..classify import (is_ground, is_power, is_unconnected, voltage, kind, parse_value, fmt_si, norm, REG_RE,
                        PWR_PIN_RE, GND_PIN_RE, ESD_RE)
from . import Finding

I2C_RE = re.compile(r"(^|[^A-Z])(I2C\d*_?|TWI\d*_?)?(SDA|SCL)\d*($|[^A-Z])")
RST_RE = re.compile(r"(^|[_\-])(N_?)?(RST|RESET|MCLR)(_?N|_?B)?($|[_\-\d])")
CC_RE = re.compile(r"(^|[^A-Z])CC\d?($|[^A-Z])")
USB_D_RE = re.compile(r"(^|[^A-Z])(USB_?)?(D[+\-PN]|DP|DM)($|[^A-Z])")
BOOT_RE = re.compile(r"(^|[^A-Z])BOOT[01]?($|[^A-Z0-9])")


class Ctx:
    def __init__(self, d):
        self.d = d
        self.kind = {r: kind(c) for r, c in d.components.items()}
        self.gnd = {n for n in d.nets if is_ground(n)}
        self.pwr = {n for n in d.nets if is_power(n)}

    def of_kind(self, net, *k):
        return [r for r in self.d.net_comps(net) if self.kind.get(r) in k]

    def bridging(self, net, k, pred):
        return [r for r in self.of_kind(net, k) if any(pred(o) for o in self.d.comp_nets(r) - {net})]

    def caps_to_gnd(self, net):
        return self.bridging(net, "capacitor", lambda o: o in self.gnd)

    def res_to(self, net, nets):
        return self.bridging(net, "resistor", lambda o: o in nets)

    def is_reg(self, ref):
        comp = self.d.components[ref]
        return self.kind.get(ref) == "ic" and bool(REG_RE.search(f"{comp.value} {comp.mpn} {comp.description}"))

    def v(self, ref):
        return parse_value(self.d.components[ref].value)

    def real_nets(self):
        return [n for n in self.d.nets if not is_unconnected(n)]


def _f(*a, **k):
    return Finding(*a, **k)


def chk_duplicates(c):
    if c.d.duplicate_refs:
        dups = sorted(set(c.d.duplicate_refs))
        return [_f("S007", "error", "Duplicate reference designators", f"{', '.join(dups)} appear more than once. "
                   "Netlist import, BOM and assembly will merge or drop parts.",
                   "Re-annotate the schematic (KiCad: Tools > Annotate; Altium: Tools > Annotation).", dups)]
    return []


def chk_missing_fields(c):
    out = []
    parts = [r for r, k in c.kind.items() if k not in ("virtual", "mechanical", "testpoint")]
    nofp = [r for r in parts if not c.d.components[r].footprint]
    noval = [r for r in parts if not c.d.components[r].value]
    if nofp and (c.d.fmt != "bom_csv" or len(nofp) < len(parts)):
        out.append(_f("S008", "warning", f"{len(nofp)} component(s) without footprint",
                      "Parts without a footprint cannot be transferred to the PCB.",
                      "Assign footprints (KiCad: Tools > Assign Footprints; Altium: Footprint Manager).", nofp))
    if noval:
        out.append(_f("S008", "warning", f"{len(noval)} component(s) without value",
                      "BOM/assembly cannot be generated reliably.", "Fill in the Value/Comment field.", noval))
    return out


def chk_ground(c):
    if not c.gnd and c.d.nets:
        return [_f("S016", "error", "No ground net found", "No net named GND/VSS/AGND/... exists.",
                   "Connect all ground pins to a single net named GND (use AGND/PGND only with a defined star point).")]
    return []


def chk_single_pin(c):
    out, unc = [], []
    for net, nodes in c.d.nets.items():
        if len(nodes) != 1:
            continue
        ref, pin = nodes[0]
        p = c.d.components[ref].pins.get(pin)
        if p is not None and p.no_connect:
            continue
        if is_unconnected(net) or net.startswith("Net-("):
            unc.append(f"{ref}.{pin}")
        else:
            out.append(_f("S001", "warning", f"Net '{net}' has only one connection ({ref}.{pin})",
                          "A named net with a single pin usually means a typo in a label, a missing wire, or a "
                          "signal that goes nowhere.",
                          "Check label spelling / connect the other end; if intentionally unused, delete the label "
                          "and place a No-Connect flag.", [ref], [net]))
    if unc:
        out.append(_f("S001", "info", f"{len(unc)} pin(s) left unconnected without a No-Connect flag",
                      "Pins: " + ", ".join(unc[:40]) + (" ..." if len(unc) > 40 else ""),
                      "Confirm each is intentionally unused (per datasheet unused-pin guidance) and add No-Connect "
                      "flags so ERC stays clean.", sorted({u.split('.')[0] for u in unc})))
    return out


def chk_ic_power_pins(c):
    out = []
    for ref, k in c.kind.items():
        if k != "ic":
            continue
        for p in c.d.components[ref].pins.values():
            pw = bool(PWR_PIN_RE.match(p.name or "")) or bool(GND_PIN_RE.match(p.name or "")) or p.type.startswith(
                "power_in")
            if not pw or p.no_connect:
                continue
            if p.net is None or is_unconnected(p.net) or len(c.d.nets.get(p.net, [])) <= 1:
                out.append(_f("S014", "error", f"{ref} power/ground pin {p.num} ({p.name or p.type}) is not connected",
                              "Every supply and ground pin of an IC must be connected; a floating VDD/VSS/VBAT/EP "
                              "pin causes brown-outs, latch-up or a dead part.",
                              "Connect it to the correct rail/GND (e.g. tie VBAT to VDD if no backup battery, connect "
                              "the exposed pad to GND with thermal vias).", [ref], [p.net or ""]))
    return out


def chk_decoupling(c):
    out = []
    for net in sorted(c.pwr):
        ics = [r for r in c.of_kind(net, "ic") if not c.is_reg(r)]
        if not ics:
            continue  # regulator-only nets are covered by S015
        caps = c.caps_to_gnd(net)
        npins = sum(1 for r, _ in c.d.nets[net] if r in ics)
        if not caps:
            out.append(_f("S002", "error", f"No decoupling capacitor on rail '{net}'",
                          f"{', '.join(ics)} draw from {net} ({npins} supply pin(s)) but there is no capacitor from "
                          f"{net} to GND. Expect noise, resets and EMI failures.",
                          f"Add one 100 nF X7R (0402/0603) per supply pin, placed at the pin, plus one 4.7-10 uF bulk "
                          f"capacitor per rail. Follow each IC datasheet's 'power supply scheme' section.", ics, [net]))
            continue
        vals = [c.v(r) for r in caps]
        if npins > len(caps):
            out.append(_f("S002", "info", f"'{net}': {npins} IC supply pins but only {len(caps)} decoupling cap(s)",
                          f"ICs: {', '.join(ics)}. Caps: {', '.join(caps)}.",
                          "Datasheets normally ask for one 100 nF per VDD pin; add caps so each pin has its own.",
                          ics + caps, [net]))
        if not any(v is not None and v >= 1e-6 for v in vals):
            out.append(_f("S003", "warning", f"No bulk capacitor (>=1 uF) on rail '{net}'",
                          f"Only small caps ({', '.join(c.d.components[r].value for r in caps)}) on {net}.",
                          "Add a 4.7-22 uF ceramic bulk capacitor near the load / regulator output.", caps, [net]))
    return out


def chk_regulators(c):
    out = []
    for ref, k in c.kind.items():
        comp = c.d.components[ref]
        if k != "ic" or not REG_RE.search(f"{comp.value} {comp.mpn} {comp.description}"):
            continue
        pins = comp.pins.values()
        vin = [p.net for p in pins if re.match(r"^(VIN|IN|VI|INPUT|VCC)$", p.name or "", re.I)]
        vout = [p.net for p in pins if re.match(r"^(VOUT|OUT|VO|OUTPUT)$", p.name or "", re.I)]
        rails = sorted({p.net for p in pins if p.net in c.pwr},
                       key=lambda n: voltage(n) if voltage(n) is not None else 1e9)
        if not vin and len(rails) >= 2:
            vin = [rails[-1]]
        if not vout and rails:
            vout = [rails[0]] if len(rails) >= 2 else []
        for label, nets, need in (("input", vin, 1e-6), ("output", vout, 1e-6)):
            for net in {n for n in nets if n}:
                caps = c.caps_to_gnd(net)
                if not caps:
                    out.append(_f("S015", "error", f"Regulator {ref} ({comp.value}) has no {label} capacitor on '{net}'",
                                  "LDOs need input and output capacitors for stability and transient response; without"
                                  " them they oscillate or overshoot.",
                                  f"Add the datasheet {label} capacitor (typ. 1-10 uF ceramic, X5R/X7R, rated >= 1.5x "
                                  f"the rail voltage) right at the {label} pin.", [ref], [net]))
                elif label == "output" and re.search(r"1117", comp.value + comp.mpn):
                    big = max((c.v(r) or 0) for r in caps)
                    if big < 10e-6:
                        out.append(_f("S015", "warning", f"{ref} ({comp.value}) output capacitance only {fmt_si(big, 'F')}",
                                      "1117-family LDOs are only stable with >=10 uF (datasheet: 22 uF tantalum) and an "
                                      "ESR in a specific window; small MLCCs alone can make them oscillate.",
                                      "Use 22 uF tantalum (or 10-22 uF MLCC + ~0.5 ohm series R), or switch to an "
                                      "MLCC-stable LDO such as AP2112, XC6220, TLV757 or AP7361.", [ref] + caps, [net]))
        en = [p for p in pins if re.match(r"^(EN|CE|SHDN|ON)$", p.name or "", re.I)]
        for p in en:
            if p.net is None or is_unconnected(p.net) or len(c.d.nets.get(p.net, [])) <= 1:
                out.append(_f("S015", "error", f"Regulator {ref} enable pin {p.num} floating",
                              "A floating EN pin gives random on/off behaviour.",
                              "Tie EN to VIN (directly or via 100k) or drive it from a GPIO with a defined pull.", [ref]))
    return out


def chk_i2c(c):
    out = []
    for net in c.real_nets():
        if not I2C_RE.search(norm(net)) or not c.of_kind(net, "ic", "connector"):
            continue
        if len(c.d.nets[net]) < 2:
            continue
        pu = c.res_to(net, c.pwr)
        if not pu:
            out.append(_f("S004", "warning", f"I2C line '{net}' has no pull-up resistor",
                          "I2C is open-drain; without pull-ups the bus never goes high (internal MCU pull-ups of "
                          "30-50k are too weak above ~10 kHz).",
                          "Add one pull-up per line to the I/O rail: 4.7k for 100 kHz, 2.2k for 400 kHz (size from bus "
                          "capacitance). Only one set per bus.", c.d.net_comps(net), [net]))
        else:
            vals = [c.v(r) for r in pu if c.v(r)]
            if vals and (min(vals) < 1e3 or max(vals) > 10e3):
                out.append(_f("S004", "info", f"I2C pull-up on '{net}' is {fmt_si(min(vals), 'ohm')}",
                              "Typical range is 1k-10k (2.2k-4.7k for 100-400 kHz).",
                              "Recalculate from bus capacitance: Rmax = tr / (0.847 * Cbus).", pu, [net]))
            if len(pu) > 1:
                out.append(_f("S004", "info", f"Multiple pull-ups ({len(pu)}) on '{net}'",
                              f"{', '.join(pu)} are in parallel; combined value may exceed 3 mA sink limit.",
                              "Keep a single pull-up per line (DNP the others).", pu, [net]))
    return out


def chk_reset(c):
    out = []
    for net in c.real_nets():
        n = norm(net)
        if not (RST_RE.search(n) or n in ("EN", "CHIP_EN", "CHIP_PU", "ESP_EN")):
            continue
        ics = c.of_kind(net, "ic")
        if not ics:
            continue
        esp = any(re.search(r"ESP32|ESP8266|ESP-", c.d.components[r].value, re.I) for r in ics)
        pu, caps = c.res_to(net, c.pwr), c.caps_to_gnd(net)
        if not pu:
            sev = "info" if ("NRST" in n and not esp) else "warning"
            out.append(_f("S005", sev, f"Reset/enable net '{net}' has no pull-up resistor",
                          "Relying only on a weak internal pull-up makes reset noise-sensitive (ESD, long cables).",
                          "Add 10k to the I/O rail (check whether the IC has an internal pull-up).", ics, [net]))
        if esp and (not caps or max((c.v(r) or 0) for r in caps) < 0.47e-6):
            out.append(_f("S005", "warning", f"ESP32 EN net '{net}' lacks the RC delay capacitor",
                          "Espressif requires an RC on CHIP_PU/EN (10k + 1 uF) so EN rises after the supply is "
                          "stable; without it the module may fail to boot on slow power-up.",
                          "Add 1 uF (min 0.1 uF) from EN to GND next to the module, with 10k pull-up to 3V3.", ics,
                          [net]))
        elif not caps and not esp:
            out.append(_f("S005", "info", f"Reset net '{net}' has no filter capacitor",
                          "A 100 nF cap on reset filters glitches (many MCU datasheets recommend it).",
                          "Add 100 nF from reset to GND close to the MCU pin.", ics, [net]))
    return out


def chk_crystals(c):
    out = []
    for ref, k in c.kind.items():
        if k != "crystal":
            continue
        comp = c.d.components[ref]
        sig = [n for n in comp.nets() if n not in c.gnd and not is_unconnected(n)]
        caps_all = []
        for net in sig:
            caps = c.caps_to_gnd(net)
            caps_all.append(caps)
            if not caps:
                out.append(_f("S006", "error", f"Crystal {ref} ({comp.value}) net '{net}' has no load capacitor",
                              "Without load caps the oscillator runs off-frequency or won't start.",
                              "Add load caps to GND on both pins: C = 2 x (CL - Cstray), e.g. CL=12 pF, Cstray~4 pF "
                              "-> 2 x 16 pF... use 15-18 pF NP0/C0G (unless the MCU has internal load caps - check).",
                              [ref], [net]))
        if len(caps_all) == 2 and all(caps_all):
            c1, c2 = c.v(caps_all[0][0]), c.v(caps_all[1][0])
            if c1 and c2:
                cl = (c1 * c2) / (c1 + c2) + 4e-12
                out.append(_f("S006", "info", f"Crystal {ref}: effective load ~{fmt_si(cl, 'F')}",
                              f"With {fmt_si(c1, 'F')} / {fmt_si(c2, 'F')} and ~4 pF stray. Must match the crystal's "
                              f"specified CL.", "Pick caps so (C1*C2)/(C1+C2) + Cstray = CL from the crystal datasheet; "
                              "use NP0/C0G dielectric.", [ref]))
    return out


def chk_esd(c):
    out, generic = [], defaultdict(list)
    tvs_nets = {n for r, k in c.kind.items() if k == "tvs" for n in c.d.comp_nets(r)}
    for ref, k in c.kind.items():
        if k != "connector":
            continue
        comp = c.d.components[ref]
        usb = bool(re.search(r"USB", f"{ref} {comp.value} {comp.footprint}", re.I))
        for net in sorted(comp.nets()):
            if net in c.gnd or is_unconnected(net) or net in tvs_nets:
                continue
            if net in c.pwr and not usb:
                continue
            if CC_RE.search(norm(net)) or "SBU" in norm(net):
                generic[ref].append(net)
            elif usb or USB_D_RE.search(norm(net)):
                out.append(_f("S009", "warning", f"USB connector {ref} line '{net}' has no ESD/TVS protection",
                              "USB ports are user-touchable; IEC 61000-4-2 (+/-8 kV contact) will kill an unprotected "
                              "MCU/PHY.",
                              "Add a low-capacitance ESD array at the connector (e.g. USBLC6-2SC6, TPD2E2U06, "
                              "PRTR5V0U2X) and a TVS on VBUS (e.g. SMAJ5.0A / ESD9B5.0).", [ref], [net]))
            else:
                generic[ref].append(net)
    for ref, nets in generic.items():
        out.append(_f("S009", "info", f"Connector {ref}: {len(nets)} signal(s) without ESD protection",
                      f"Nets: {', '.join(nets[:15])}. Fine for internal board-to-board links; not for external "
                      f"user-facing connectors.",
                      "For external connectors add TVS/ESD diodes at the connector and/or series resistors "
                      "(22-100 ohm) on I/O lines.", [ref], nets))
    return out


def chk_rail_names(c):
    by_v = defaultdict(list)
    for net in c.pwr:
        v = voltage(net)
        if v is not None:
            by_v[v].append(net)
    out = []
    for v, nets in by_v.items():
        if len(nets) < 2:
            continue
        parent = {n: n for n in nets}

        def f(a):
            while parent[a] != a:
                a = parent[a]
            return a

        for r, k in c.kind.items():
            if k in ("ferrite", "inductor", "resistor", "fuse", "diode", "switch", "transistor") or                     (k == "ic" and re.search(r"LOAD.?SWITCH|TPS22|AP22|SY62|MOSFET", c.d.components[r].value, re.I)):
                hit = [n for n in c.d.comp_nets(r) if n in parent]
                for a in hit[1:]:
                    parent[f(a)] = f(hit[0])
        groups = defaultdict(list)
        for n in nets:
            groups[f(n)].append(n)
        if len(groups) < 2:
            continue
        sourced = {n for n in nets if any(c.is_reg(r) for r in c.of_kind(n, "ic"))}
        unsourced = [g for g in groups.values() if not (set(g) & sourced)]
        if not unsourced:
            continue  # each island has its own regulator: intentional separate rails
        out.append(_f("S010", "warning", f"Possible split rail: {', '.join(sorted(nets))}",
                      f"These nets all look like a {v:g} V rail but form {len(groups)} unconnected islands "
                      f"({'; '.join(', '.join(sorted(g)) for g in groups.values())}). Islands with no regulator: "
                      f"{'; '.join(', '.join(sorted(g)) for g in unsourced)} - those are probably unpowered. Usually a "
                      f"label typo ('+3V3' vs '3.3V') or a missing ferrite/0R.",
                      "Use one net name for one rail. For a filtered analog rail feed it from the main rail through a "
                      "ferrite bead (e.g. 600 ohm@100MHz) + 1 uF/100 nF, and name it e.g. +3V3A.", [], sorted(nets)))
    return out


def chk_leds(c):
    out = []
    for ref, k in c.kind.items():
        if k != "led":
            continue
        nets = c.d.comp_nets(ref)
        sig = [n for n in nets if n not in c.gnd and n not in c.pwr]
        res = [r for n in sig for r in c.of_kind(n, "resistor")]
        drv = [r for n in sig for r in c.of_kind(n, "ic", "transistor")]
        if not res and not any(re.search(r"LED|DRIVER|WS28|SK68", c.d.components[r].value, re.I) for r in drv):
            sev = "error" if (nets & c.pwr and nets & c.gnd) else "warning"
            out.append(_f("S011", sev, f"LED {ref} has no series current-limiting resistor",
                          "An LED driven directly from a rail or GPIO draws uncontrolled current: burns the LED and/or "
                          "the GPIO.",
                          "Add a series resistor: R = (Vsupply - Vf) / If, e.g. (3.3-2.0)/2 mA = 680 ohm "
                          "(`hwtool calc led --vs 3.3 --vf 2.0 --ma 2`).", [ref], sorted(nets)))
    return out


def chk_usb_c_cc(c):
    out = []
    for ref, k in c.kind.items():
        if k != "connector":
            continue
        comp = c.d.components[ref]
        ccpins = [p for p in comp.pins.values() if re.match(r"^CC\d?$", p.name or "", re.I)
                  or (p.net and CC_RE.search(norm(p.net)))]
        if not ccpins:
            continue
        nets = defaultdict(list)
        for p in ccpins:
            if p.net:
                nets[p.net].append(p.num)
        for net, pins in nets.items():
            if len(pins) >= 2 and not c.of_kind(net, "ic"):
                out.append(_f("S012", "error", f"USB-C {ref}: CC1 and CC2 tied together on '{net}'",
                              "With one shared Rd an e-marked (active) cable presents Ra on the other CC and many "
                              "chargers then refuse to supply 5 V (the Raspberry Pi 4 rev 1.1 bug).",
                              "Give CC1 and CC2 each their own 5.1 kohm resistor to GND.", [ref], [net]))
            if c.of_kind(net, "ic"):
                continue
            rd = c.res_to(net, c.gnd)
            if not rd:
                out.append(_f("S012", "error", f"USB-C {ref}: '{net}' has no 5.1 kohm pull-down (Rd)",
                              "A USB-C sink must present Rd on CC; C-to-C chargers will not turn on VBUS without it.",
                              "Add 5.1 kohm (1%) from each CC pin to GND (or use a PD controller).", [ref], [net]))
            elif not all(4.6e3 <= (c.v(r) or 0) <= 5.7e3 for r in rd):
                out.append(_f("S012", "warning", f"USB-C {ref}: Rd on '{net}' is not 5.1 kohm",
                              f"Found {', '.join(c.d.components[r].value for r in rd)}.",
                              "Use 5.1 kohm +/-10% for a sink.", [ref] + rd, [net]))
    return out


def chk_boot(c):
    out = []
    for net in c.real_nets():
        if not BOOT_RE.search(norm(net)) or not c.of_kind(net, "ic"):
            continue
        if not c.of_kind(net, "resistor", "switch", "connector"):
            out.append(_f("S013", "warning", f"Boot strap net '{net}' has no pull resistor",
                          "A floating BOOT pin can randomly start the bootloader instead of your firmware.",
                          "Pull BOOT0 to GND with 10k (STM32) and add a jumper/button to VDD if you need the "
                          "bootloader.", c.d.net_comps(net), [net]))
    return out


def chk_mosfet_gate(c):
    out = []
    for ref, k in c.kind.items():
        if k != "transistor":
            continue
        comp = c.d.components[ref]
        gates = [p for p in comp.pins.values() if re.match(r"^(G|GATE)$", p.name or "", re.I)]
        src = {p.net for p in comp.pins.values() if re.match(r"^(S|SOURCE)$", p.name or "", re.I)}
        for g in gates:
            if not g.net or is_unconnected(g.net):
                continue
            if not c.res_to(g.net, c.gnd | src | c.pwr):
                out.append(_f("S017", "info", f"MOSFET {ref} gate '{g.net}' has no pull resistor",
                              "MCU pins float during reset/boot; the FET can turn on unexpectedly.",
                              "Add 10k-100k gate-to-source (pull-down for N-ch, pull-up to source rail for P-ch), and "
                              "consider a 10-100 ohm series gate resistor.", [ref], [g.net]))
    return out


def chk_pin_conflicts(c):
    out = []
    for net, nodes in c.d.nets.items():
        types = [(r, p, (c.d.components[r].pins[p].type or "").split("+")[0]) for r, p in nodes]
        outs = [f"{r}.{p}" for r, p, t in types if t == "output"]
        pouts = [f"{r}.{p}" for r, p, t in types if t == "power_out"]
        # pins of the same part on one net (4x VBUS on a USB-C connector, 2x VOUT on a regulator) are joined inside
        # the part and cannot fight: only drivers on different parts count
        if len({o.split(".")[0] for o in outs}) >= 2:
            out.append(_f("S018", "error", f"Two or more outputs drive net '{net}'",
                          f"Outputs: {', '.join(outs)}. Push-pull outputs fighting = short circuit when they disagree.",
                          "Keep one driver per net, or use open-drain/tri-state outputs.",
                          sorted({o.split('.')[0] for o in outs}), [net]))
        if len({o.split(".")[0] for o in pouts}) >= 2:
            out.append(_f("S018", "warning", f"Several power outputs on net '{net}'",
                          f"{', '.join(pouts)}. Paralleling regulators back-feeds one into the other.",
                          "Use ideal-diode / power-mux ORing, or confirm the parts support paralleling.",
                          sorted({o.split('.')[0] for o in pouts}), [net]))
        if types and all(t == "input" for _, _, t in types) and len(types) >= 1 and not is_unconnected(net):
            if not (net in c.pwr or net in c.gnd):
                out.append(_f("S019", "warning", f"Net '{net}' has inputs but no driver",
                              f"Only input pins: {', '.join(f'{r}.{p}' for r, p, _ in types)}. A floating CMOS input "
                              "toggles randomly and draws shoot-through current.",
                              "Drive it, or tie it high/low through a resistor as the datasheet recommends.",
                              sorted({r for r, _, _ in types}), [net]))
    return out


def chk_ic_without_power(c):
    out = []
    for ref, k in c.kind.items():
        comp = c.d.components[ref]
        if k != "ic" or len(comp.pins) < 3:
            continue
        nets = comp.nets()
        if not (nets & c.gnd):
            out.append(_f("S020", "warning", f"{ref} ({comp.value}) has no ground connection",
                          "No pin of this IC connects to a ground net (or the ground net has an unusual name).",
                          "Connect its GND/VSS/EP pins to GND; rename the net if it is a ground with a custom name.",
                          [ref]))
        if not (nets & c.pwr):
            out.append(_f("S020", "info", f"{ref} ({comp.value}) has no recognised supply net",
                          "None of its nets look like a power rail. May be correct (e.g. powered via an unusually "
                          "named net) - verify.", "Check the VDD/VCC pins are connected to the right rail.", [ref]))
    return out


CHECKS = [chk_duplicates, chk_missing_fields, chk_ground, chk_single_pin, chk_ic_power_pins, chk_decoupling,
          chk_regulators, chk_i2c, chk_reset, chk_crystals, chk_esd, chk_rail_names, chk_leds, chk_usb_c_cc,
          chk_boot, chk_mosfet_gate, chk_pin_conflicts, chk_ic_without_power]


def run(d):
    from . import power
    from .. import parts as partslib
    c = Ctx(d)
    out = []
    for fn in CHECKS:
        out += fn(c)
    try:
        lib = partslib.load(getattr(d, "cfg", None))
    except (OSError, ValueError):
        lib = None
    out += power.run(c, lib)
    from . import extra
    out += extra.schematic_checks(c)
    for n in d.notes:
        out.append(_f("N000", "info", "Parser note", n, "-"))
    return out


def run_bom(d):
    c = Ctx(d)
    out = chk_duplicates(c) + chk_missing_fields(c)
    nompn = [r for r, k in c.kind.items() if k in ("ic", "connector", "crystal", "tvs") and not d.components[r].mpn]
    if nompn:
        out.append(_f("B001", "warning", f"{len(nompn)} key part(s) without manufacturer part number",
                      "ICs, connectors, crystals and protection parts must be locked to an MPN; 'generic' values get "
                      "substituted by the assembler.", "Add an MPN (and ideally a second source) to each.", nompn))
    if not any(k == "tvs" for k in c.kind.values()) and any(k == "connector" for k in c.kind.values()):
        out.append(_f("B002", "info", "No ESD/TVS protection parts in the BOM",
                      "The design has connectors but no recognised ESD/TVS devices.",
                      "Add ESD protection on every external connector.", []))
    for n in d.notes:
        out.append(_f("N000", "warning", "BOM consistency", n, "Fix the quantity / designator list."))
    out.append(_f("N001", "info", "BOM only - connectivity checks skipped",
                  "A BOM has no nets, so decoupling, pull-up, crystal, ESD-per-net... checks were not run.",
                  "Also provide a netlist (Altium: Protel .NET; OrCAD: Allegro netlist; KiCad: .kicad_sch) or a "
                  "schematic PDF for visual review."))
    return out
