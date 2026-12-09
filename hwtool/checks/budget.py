"""S035 power budget: load current per rail, carried up through the regulators, against each regulator's rating.

Loads come from, in order: "load_ma" on a spec component, "loads" in hwtool.json / spec.json ({"U1": 120, "U*": 5},
mA, wildcards allowed), LEDs (computed from the rail, the series resistor and a typical forward voltage) and a few
module figures from their datasheets. Parts with no figure are listed, and a rail with unknown loads gets a lower
bound only. Complete rails fill in the rail currents that S034 (regulator temperature) uses when hwtool.json does
not give them.
"""
from __future__ import annotations

import fnmatch
import re
from collections import defaultdict

from ..classify import REG_RE, is_ground, is_power, parse_value
from . import Finding
from .power import net_v

# maximum output current (A) from the regulator datasheets' headline rating, when no pin map / library rating
KNOWN_IMAX = [(r"AMS1117", 1.0), (r"LM1117|LD1117", 0.8), (r"AP2112", 0.6), (r"AP2114", 1.0), (r"MCP1700", 0.25),
              (r"AP63205|AP63203|AP63200", 2.0)]
# whole-module supply requirement from the module datasheet
KNOWN_LOAD_A = [(r"ESP32-(WROOM|WROVER|MINI|S3-WROOM|C3-WROOM|C3-MINI)", 0.5, "Espressif datasheet: supply >= 500 mA")]
LED_VF = [(r"red|orange|yellow|amber", 2.0), (r"green|blue|white|cyan|pink|purple|uv", 3.0)]
NO_LOAD = re.compile(r"USBLC|ESD|TVS|PESD|TPD\d|SRV05|PRTR|^NC$", re.I)
RELAY = re.compile(r"^(K|RL|RLY)\d", re.I)
SWITCHER_PINS = re.compile(r"^(SW|LX|PH|BST|BOOT)\d*$", re.I)


def _f(*a, **k):
    return Finding(*a, **k)


def _rating(comp):
    try:
        from .. import libsym, parts as partslib
        maps = libsym.load_pinmaps()
        for k in (comp.mpn, comp.value):
            e = maps.get(libsym._norm(k)) if k else None
            if e and (e.get("ratings") or {}).get("i_max"):
                return float(e["ratings"]["i_max"]), "datasheet pin map"
        e = partslib.load().lookup(comp)
        if e and (e.get("ratings") or {}).get("i_max"):
            return float(e["ratings"]["i_max"]), "parts library"
    except Exception:  # noqa: BLE001 - fall back to the table
        pass
    txt = f"{comp.value} {comp.mpn}"
    for pat, i in KNOWN_IMAX:
        if re.search(pat, txt, re.I):
            return i, "datasheet rating"
    return None, ""


def regulators(c):
    """[(ref, vin_net, vout_net, switching)] for parts with VIN / VOUT (or power_in / power_out) pins."""
    out = []
    for ref, comp in sorted(c.d.components.items()):
        if c.kind.get(ref) != "ic":
            continue
        txt = f"{comp.value} {comp.mpn} {comp.description}"
        pins = list(comp.pins.values())
        vin = next((p.net for p in pins if re.fullmatch(r"V?IN\d*|VI|V_?\{?IN\}?|VDD_?IN", p.name or "", re.I)
                    and p.net and is_power(p.net)), None)
        vout = next((p.net for p in pins if re.fullmatch(r"V?OUT\d*|VO|V_?\{?OUT\}?|FB_?OUT", p.name or "", re.I)
                     and p.net and is_power(p.net)), None)
        sw_pins = [p for p in pins if SWITCHER_PINS.match(p.name or "") and re.match(r"(?i)^(SW|LX|PH)", p.name or "")]
        if not vout and sw_pins:
            # switcher: SW -> inductor -> output rail; fixed-output parts also sense the rail on FB
            for p in sw_pins:
                for ind in c.of_kind(p.net, "inductor") if p.net else []:
                    vout = vout or next((n for n in c.d.comp_nets(ind) - {p.net} if is_power(n)), None)
            vout = vout or next((p.net for p in pins if re.fullmatch(r"FB|VFB|SENSE|VOS", p.name or "", re.I)
                                 and p.net and is_power(p.net)), None)
        if not (vin and vout) and not REG_RE.search(txt):
            continue
        if not vout:
            vout = next((p.net for p in pins if (p.type or "").startswith("power_out") and p.net and is_power(p.net)),
                        None)
        if not vin:
            vin = next((p.net for p in pins if (p.type or "").startswith("power_in") and p.net and is_power(p.net)
                        and not is_ground(p.net) and p.net != vout), None)
        if vin and vout and vin != vout:
            switching = bool(re.search(r"BUCK|BOOST|SWITCH", txt, re.I)) or any(
                SWITCHER_PINS.match(p.name or "") for p in pins)
            out.append((ref, vin, vout, switching))
    return out


def _cfg_loads(d):
    cfg = getattr(d, "cfg", None) or {}
    return {str(k): float(v) / 1000.0 for k, v in (cfg.get("loads") or {}).items()}


def _led_current(c, ref):
    """(rail, amps) for rail -> resistor -> LED (either order), else None."""
    d = c.d
    comp = d.components[ref]
    vf = next((v for pat, v in LED_VF if re.search(pat, f"{comp.value} {comp.description}", re.I)), 2.0)
    for net in comp.nets():
        for r in c.of_kind(net, "resistor"):
            others = d.comp_nets(r) - {net}
            rail = next((o for o in others if is_power(o) and not is_ground(o) and net_v(d, o)), None)
            ohms = parse_value(d.components[r].value)
            if rail and ohms:
                return rail, max(0.0, (net_v(d, rail) - vf) / ohms)
    return None


def _load_rail(c, ref, produced):
    """Rail an IC draws from: the power_in / supply rail with most pins, ignoring rails it produces itself."""
    count = defaultdict(int)
    for p in c.d.components[ref].pins.values():
        if p.net and is_power(p.net) and not is_ground(p.net) and p.net not in produced.get(ref, ()) \
                and not (p.type or "").startswith("power_out"):
            count[p.net] += 1
    return max(count, key=count.get) if count else None


def compute(c):
    """-> {"rails": {net: {"loads": [(ref, A, source)], "unknown": [ref], "regs": [ref]}}, "regs": [...]}."""
    d = c.d
    regs = regulators(c)
    reg_refs = {r[0] for r in regs}
    produced = defaultdict(set)
    for ref, _, vout, _ in regs:
        produced[ref].add(vout)
    cfg = _cfg_loads(d)
    rails = defaultdict(lambda: {"loads": [], "unknown": [], "regs": []})
    for ref, comp in sorted(d.components.items()):
        k = c.kind.get(ref)
        if ref in reg_refs:
            continue
        if k == "led":
            got = _led_current(c, ref)
            if got:
                rails[got[0]]["loads"].append((ref, got[1], "LED estimate"))
            continue
        if k != "ic" and RELAY.match(ref):   # relay coil: a real load, but no figure without the coil resistance
            coil = next((n for n in sorted(comp.nets()) if is_power(n) and not is_ground(n)), None)
            if coil:
                rails[coil]["unknown"].append(ref)
            continue
        if k != "ic" or NO_LOAD.search(f"{comp.value} {comp.mpn}"):
            continue
        rail = _load_rail(c, ref, produced)
        if not rail:
            continue
        amps, src = None, ""
        if comp.props.get("load_ma"):
            amps, src = float(comp.props["load_ma"]) / 1000.0, "spec load_ma"
        else:
            for pat, a in cfg.items():
                if fnmatch.fnmatchcase(ref.upper(), pat.upper()):
                    amps, src = a, "hwtool.json loads"
                    break
        if amps is None:
            hit = next(((a, s) for pat, a, s in KNOWN_LOAD_A if re.search(pat, f"{comp.value} {comp.mpn}", re.I)),
                       None)
            if hit:
                amps, src = hit
        if amps is None:
            rails[rail]["unknown"].append(ref)
        else:
            rails[rail]["loads"].append((ref, amps, src))
    for ref, vin, vout, sw in regs:
        rails[vin]["regs"].append(ref)
        rails[vout]  # make sure the output rail exists
    return {"rails": rails, "regs": regs, "children": _series_links(c, regs)}


def _series_links(c, regs):
    """{rail: [downstream rails]} through series diodes (anode -> cathode), fuses, ferrites and inductors."""
    d = c.d
    outs, ins = {r[2] for r in regs}, {r[1] for r in regs}
    children = defaultdict(list)
    for ref, comp in d.components.items():
        k = c.kind.get(ref)
        if k not in ("diode", "fuse", "ferrite", "inductor"):
            continue
        nets = [n for n in comp.nets() if is_power(n) and not is_ground(n)]
        if len(nets) != 2:
            continue
        a, b = nets
        if k == "diode":
            pa = next((p.net for p in comp.pins.values() if re.fullmatch(r"A|ANODE", p.name or "", re.I)), None)
            pk = next((p.net for p in comp.pins.values() if re.fullmatch(r"K|C|CATHODE", p.name or "", re.I)), None)
            if pa in nets and pk in nets:
                children[pa].append(pk)
            continue
        if a in outs and b not in outs:
            children[a].append(b)
        elif b in outs and a not in outs:
            children[b].append(a)
        elif a in ins and b not in ins:
            children[b].append(a)
        elif b in ins and a not in ins:
            children[a].append(b)
    return children


def rail_totals(c, budget):
    """{net: (amps, complete)} with regulator input currents carried upstream (switchers at 85 % efficiency)."""
    d = c.d
    rails, regs, children = budget["rails"], budget["regs"], budget.get("children", {})
    by_out = defaultdict(list)
    for r in regs:
        by_out[r[2]].append(r)
    memo = {}

    def total(net, stack=()):
        if net in memo:
            return memo[net]
        if net in stack:
            return 0.0, False
        info = rails.get(net) or {"loads": [], "unknown": [], "regs": []}
        amps = sum(a for _, a, _ in info["loads"])
        complete = not info["unknown"]
        for child in children.get(net, []):        # rails fed through a series diode / fuse / ferrite
            i_c, ok = total(child, stack + (net,))
            amps += i_c
            complete = complete and ok
        for ref, vin, vout, sw in regs:
            if vin != net:
                continue
            i_out, ok = total(vout, stack + (net,))
            vi, vo = net_v(d, vin), net_v(d, vout)
            amps += (vo * i_out / (vi * 0.85)) if (sw and vi and vo) else i_out
            complete = complete and ok
        memo[net] = (amps, complete)
        return memo[net]

    return {net: total(net) for net in set(rails) | {r[1] for r in regs} | {r[2] for r in regs}}


def _downstream(budget, net, seen=None):
    """The rail, the rails fed from it through series parts and the outputs of regulators it feeds."""
    seen = seen if seen is not None else set()
    if net in seen:
        return seen
    seen.add(net)
    for child in budget.get("children", {}).get(net, []):
        _downstream(budget, child, seen)
    for ref, vin, vout, sw in budget["regs"]:
        if vin == net:
            _downstream(budget, vout, seen)
    return seen


def run(c):
    """S035 findings; fills d.rail_current for complete rails hwtool.json does not set (used by S034)."""
    d = c.d
    budget = compute(c)
    if not budget["regs"]:
        return []
    totals = rail_totals(c, budget)
    given = dict(getattr(d, "rail_current", {}) or {})
    auto = {}
    over, near, lines, unknown = [], [], [], []
    for ref, vin, vout, sw in budget["regs"]:
        amps, complete = totals.get(vout, (0.0, False))
        if vout in given:
            amps, complete = given[vout], True
        elif complete and amps > 0:
            auto[vout] = amps
        comp = d.components[ref]
        imax, src = _rating(comp)
        unk = sorted({f"{u} on {net}" for net in _downstream(budget, vout)
                      for u in budget["rails"].get(net, {}).get("unknown", [])})
        bound = "" if complete else " (lower bound: loads unknown)"
        rated = f" of {imax:g} A ({src})" if imax else " (rating unknown)"
        lines.append(f"{vout} from {ref} {comp.value}: {amps * 1000:.0f} mA{rated}{bound}")
        if unk:
            unknown.extend(u for u in unk if u not in unknown)
        if imax and amps > imax:
            over.append(f"{ref} {comp.value}: {vout} needs {amps * 1000:.0f} mA{bound}, rated {imax * 1000:.0f} mA")
        elif imax and complete and amps > 0.8 * imax:
            near.append(f"{ref} {comp.value}: {vout} {amps * 1000:.0f} mA = {amps / imax:.0%} of {imax * 1000:.0f} mA")
    for net, amps in auto.items():
        d.rail_current = dict(getattr(d, "rail_current", {}) or {}, **{net: amps})
    out = []
    if over:
        out.append(_f("S035", "error", f"{len(over)} regulator(s) loaded beyond their rating", "; ".join(over) + ".",
                      "Use a regulator rated for the load with margin (>= 125 %), split the rail, or reduce the "
                      "load. Check the load figures ('load_ma' / hwtool.json 'loads').",
                      [x.split()[0] for x in over]))
    if near:
        out.append(_f("S035", "warning", f"{len(near)} regulator(s) above 80 % of their rating", "; ".join(near) + ".",
                      "Leave margin for start-up and load transients: pick a larger regulator or reduce the load.",
                      [x.split()[0] for x in near]))
    out.append(_f("S035", "info", "Power budget", "; ".join(lines) + "." + (
        f" No current figure for: {', '.join(unknown)}." if unknown else ""),
        'Give the missing figures as "load_ma" on the spec component or "loads": {"U1": 120} (mA) in hwtool.json; '
        "use each datasheet's maximum active current.", sorted({r for r, *_ in budget["regs"]})))
    return out
