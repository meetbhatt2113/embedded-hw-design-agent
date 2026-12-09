"""S03x power / derating checks: component voltage and power ratings against the rails they sit on.

Net voltages come from rail names (+3V3, +12V, VBUS ...), from hv_nets in hwtool.json (AC rms -> peak), and rail
currents from "rails" in hwtool.json / spec.json. Part ratings come from the value text ("10uF 25V"), the company
parts library ("ratings": {"v_max": .., "p_max": ..}) or a small table of common parts below.
"""
import math
import re

from ..classify import is_ground, voltage, parse_value, REG_RE, kind
from . import Finding

# conservative maximum voltages (V) of common discretes when nothing better is known
KNOWN_VMAX = {
    "1N4148": 75, "1N4148W": 75, "1N914": 75, "LL4148": 75, "1N4001": 50, "1N4007": 1000, "SS14": 40, "SS24": 40,
    "SS34": 40, "SS54": 40, "1N5817": 20, "1N5818": 30, "1N5819": 40, "B5819W": 40, "BAT54": 30, "BAT54S": 30,
    "BAT54C": 30, "MBR0520": 20, "MBR0530": 30, "SK34": 40, "ES1J": 600, "US1M": 1000, "BAV99": 70,
    "AO3400": 30, "AO3400A": 30, "AO3401": 30, "AO3401A": 30, "AO3407": 30, "2N7002": 60, "2N7002K": 60,
    "BSS138": 50, "BSS84": 50, "SI2301": 20, "SI2302": 20, "SI2305": 8, "DMG2305UX": 20, "IRLML2502": 20,
    "IRLML6402": 20, "IRLML0030": 30, "DMN3404L": 30, "MMBT3904": 40, "MMBT3906": 40, "BC847": 45, "BC857": 45,
    "BC817": 45, "BC807": 45, "S8050": 25, "S8550": 25, "2N3904": 40, "2N3906": 40, "MMBT2222A": 40,
}
RES_POWER = {"0201": 0.05, "0402": 0.063, "0603": 0.1, "0805": 0.125, "1206": 0.25, "1210": 0.5, "2010": 0.75,
             "2512": 1.0}
THETA_JA = [  # (footprint regex, degC/W) - typical on a modest 2-layer board
    (r"SOT-?223", 60), (r"TO-?252|DPAK", 50), (r"TO-?263|D2PAK", 40), (r"TO-?220", 62), (r"SOT-?89", 110),
    (r"SOT-?23|SC-?70|SOT-?353|SOT-?553", 200), (r"SOIC|SO-?8", 120), (r"MSOP|TSSOP", 150),
    (r"DFN|QFN|SON", 60), (r"TSOT", 180)]
TVS_RE = re.compile(r"(?:SMAJ|SMBJ|SMCJ|SMDJ|SMF|SMLJ|SA|ESD5Z|ESD9X|PESD)(\d+(?:\.\d+)?)", re.I)
BREAKDOWN_RE = re.compile(r"(?:P6KE|P4KE|1\.5KE|P6SMB|1SMB)(\d+(?:\.\d+)?)", re.I)
ZENER_RE = re.compile(r"(?:BZT52|BZX84|BZX79|MMSZ|BZX55|BZX585)-?[A-C]?(\d+)(?:V(\d+))?", re.I)
RATING_RE = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*V(?:DC)?(?![A-Za-z0-9])")


def _f(*a, **k):
    return Finding(*a, **k)


def net_v(d, net):
    """Highest voltage of a net against ground (peak for AC hv nets); None if unknown."""
    if net is None:
        return None
    if is_ground(net):
        return 0.0
    hv = getattr(d, "hv_nets", {}).get(net)
    if hv and hv.get("v"):
        return hv["v"] * math.sqrt(2)
    v = voltage(net)
    return abs(v) if v is not None else None


def _two_nets(c):
    nets = [p.net for p in c.pins.values()]
    return nets if len(nets) == 2 else None


def _across(d, c):
    """Voltage across a two-pin part, if both ends are known."""
    nets = _two_nets(c)
    if not nets:
        return None
    va, vb = net_v(d, nets[0]), net_v(d, nets[1])
    if va is None or vb is None:
        return None
    return abs(va - vb)


def _lib_rating(lib, c, key):
    e = lib.lookup(c) if lib is not None else None
    r = (e or {}).get("ratings") or {}
    return r.get(key)


def _vmax_known(c):
    for k in (c.mpn, c.value):
        k = re.sub(r"[-_ ].*$", "", (k or "").upper())
        for cand in (k, k.rstrip("A"), re.sub(r"(-7|-TP|LT1G|T1G|WT1G|DW)$", "", k)):
            if cand in KNOWN_VMAX:
                return KNOWN_VMAX[cand]
    return None


def run(c, lib=None):
    d = c.d
    out = []
    caps_err, caps_warn, caps_unrated = [], [], []
    res_err, res_warn, tvs_err, part_err, part_warn = [], [], [], [], []
    for ref, comp in sorted(d.components.items()):
        k = c.kind.get(ref)
        across = _across(d, comp)
        if k == "capacitor" and across:
            txt = f"{comp.value} {comp.mpn}"
            m = RATING_RE.findall(txt)
            rating = _lib_rating(lib, comp, "v_max") or (max(float(x) for x in m) if m else None)
            if rating is None:
                if across >= 10:
                    caps_unrated.append(f"{ref} ({comp.value}) on {across:g} V")
                continue
            ceramic = bool(re.search(r"X5R|X7R|X6S|X7S|Y5V|Z5U|MLCC|C0G|NP0", f"{txt} {comp.footprint}", re.I)) or \
                comp.footprint.upper().startswith("CAPACITOR_SMD:C_")
            tant = bool(re.search(r"TANT|CP_TANT", f"{txt} {comp.footprint} {comp.description}", re.I))
            need = 2.0 if tant else 1.5 if ceramic and not re.search(r"C0G|NP0", txt, re.I) else 1.25
            if rating < across:
                caps_err.append(f"{ref} {comp.value}: {rating:g} V rated on {across:.3g} V")
            elif rating < across * need:
                caps_warn.append(f"{ref} {comp.value}: {rating:g} V on {across:.3g} V (want >= {across * need:.3g} V)")
        elif k == "resistor" and across:
            r = parse_value(comp.value)
            if not r:
                continue
            p = across * across / r
            m = re.search(r"(0201|0402|0603|0805|1206|1210|2010|2512)", comp.footprint)
            rating = _lib_rating(lib, comp, "p_max") or (RES_POWER[m.group(1)] if m else
                                                          0.25 if re.search(r"AXIAL|THT", comp.footprint, re.I)
                                                          else None)
            if rating is None:
                continue
            if p > rating:
                res_err.append(f"{ref} {comp.value} across {across:.3g} V: {p * 1000:.0f} mW > {rating * 1000:.0f} mW")
            elif p > rating / 2:
                res_warn.append(f"{ref} {comp.value} across {across:.3g} V: {p * 1000:.0f} mW "
                                f"(> 50 % of {rating * 1000:.0f} mW)")
        if k in ("tvs", "diode") and _two_nets(comp) and any(is_ground(n or "") for n in _two_nets(comp)):
            txt = f"{comp.value} {comp.mpn}"
            rail = max((net_v(d, n) or 0) for n in _two_nets(comp))
            stand = None
            m = TVS_RE.search(txt)
            if m:
                stand = float(m.group(1))
            elif BREAKDOWN_RE.search(txt):
                stand = float(BREAKDOWN_RE.search(txt).group(1)) * 0.85
            elif ZENER_RE.search(txt):
                z = ZENER_RE.search(txt)
                stand = float(z.group(1) + ("." + z.group(2) if z.group(2) else ""))
            if stand and rail and stand < rail * 0.98:
                tvs_err.append(f"{ref} {comp.value}: {stand:g} V standoff/zener on a {rail:.3g} V rail")
        if k in ("diode", "transistor", "led") and comp.pins:
            vmax = _lib_rating(lib, comp, "v_max") or _vmax_known(comp)
            if vmax:
                v = max((net_v(d, p.net) or 0) for p in comp.pins.values())
                if v > vmax:
                    part_err.append(f"{ref} {comp.value}: {vmax:g} V max, sees up to {v:.3g} V")
                elif v > 0.8 * vmax:
                    part_warn.append(f"{ref} {comp.value}: {vmax:g} V max, sees {v:.3g} V (> 80 %)")
    if caps_err:
        out.append(_f("S030", "error", f"{len(caps_err)} capacitor(s) rated below their working voltage",
                      "; ".join(caps_err), "Use a capacitor rated above the rail (MLCC >= 1.5-2x for DC-bias, "
                      "tantalum >= 2x, electrolytic >= 1.25x).", [x.split()[0] for x in caps_err]))
    if caps_warn:
        out.append(_f("S030", "warning", f"{len(caps_warn)} capacitor(s) with too little voltage margin",
                      "; ".join(caps_warn[:20]) + ". MLCC capacitance drops sharply with DC bias; tantalum fails "
                      "short when overstressed.", "Pick the next voltage rating up (same footprint is usually "
                      "available).", [x.split()[0] for x in caps_warn]))
    if caps_unrated:
        out.append(_f("S030", "info", f"{len(caps_unrated)} capacitor(s) on >= 10 V rails without a voltage rating",
                      "; ".join(caps_unrated[:20]), "Write the rating in the value (e.g. '10uF 25V X7R') or add "
                      "ratings.v_max in the parts library so it can be checked.", [x.split()[0] for x in caps_unrated]))
    if res_err:
        out.append(_f("S031", "error", f"{len(res_err)} resistor(s) dissipate more than their rating",
                      "; ".join(res_err), "Use a larger package / higher-power resistor, or raise the value.",
                      [x.split()[0] for x in res_err]))
    if res_warn:
        out.append(_f("S031", "warning", f"{len(res_warn)} resistor(s) above 50 % of rated power",
                      "; ".join(res_warn[:20]), "Derate resistors to <= 50 % of rated power (hot spots, drift).",
                      [x.split()[0] for x in res_warn]))
    if tvs_err:
        out.append(_f("S032", "error", f"{len(tvs_err)} TVS/zener with standoff below the rail voltage",
                      "; ".join(tvs_err) + ". It conducts in normal operation: overheats and loads the rail.",
                      "Choose a standoff (VRWM) >= the maximum rail voltage, e.g. SMAJ5.0A for 5 V, SMBJ15A for "
                      "12 V.", [x.split()[0] for x in tvs_err]))
    if part_err:
        out.append(_f("S033", "error", f"{len(part_err)} diode/transistor(s) above their voltage rating",
                      "; ".join(part_err), "Use a part rated >= 1.25x the highest voltage it sees.",
                      [x.split()[0] for x in part_err]))
    if part_warn:
        out.append(_f("S033", "warning", f"{len(part_warn)} diode/transistor(s) with < 20 % voltage margin",
                      "; ".join(part_warn), "Derate semiconductors to <= 80 % of their voltage rating.",
                      [x.split()[0] for x in part_warn]))
    from . import budget
    out += budget.run(c)          # power budget; fills rail currents for S034 where it can
    out += _regulator_thermal(c)
    return out


def _datasheet_theta(comp):
    """theta_JA from the part's datasheet pin map / parts library ratings (more accurate than the table)."""
    try:
        from .. import libsym, parts as partslib
        maps = libsym.load_pinmaps()
        for k in (comp.mpn, comp.value):
            e = maps.get(libsym._norm(k)) if k else None
            if e and (e.get("ratings") or {}).get("theta_ja_c_per_w"):
                return float(e["ratings"]["theta_ja_c_per_w"])
        e = partslib.load().lookup(comp)
        if e and (e.get("ratings") or {}).get("theta_ja_c_per_w"):
            return float(e["ratings"]["theta_ja_c_per_w"])
    except Exception:  # noqa: BLE001 - fall back to the generic table
        return None
    return None


def _regulator_thermal(c):
    d = c.d
    cur = getattr(d, "rail_current", {}) or {}
    out, hot, warm, unknown = [], [], [], []
    ta = getattr(d, "ambient_c", 40.0)
    for ref, comp in sorted(d.components.items()):
        txt = f"{comp.value} {comp.mpn} {comp.description}"
        if c.kind.get(ref) != "ic" or not REG_RE.search(txt) or re.search(r"BUCK|BOOST|SWITCH", txt, re.I):
            continue
        pins = {(p.name or "").upper(): p.net for p in comp.pins.values()}
        vin_net = next((n for k, n in pins.items() if re.fullmatch(r"V?IN\d*|VI", k)), None)
        vout_net = next((n for k, n in pins.items() if re.fullmatch(r"V?OUT\d*|VO", k)), None)
        vin, vout = net_v(d, vin_net), net_v(d, vout_net)
        if vin is None or vout is None:
            continue
        i = cur.get(vout_net)
        if not i:
            unknown.append(f"{ref} ({vout_net})")
            continue
        theta = _datasheet_theta(comp) or next((t for pat, t in THETA_JA if re.search(pat, comp.footprint, re.I)),
                                               100)
        p = (vin - vout) * i
        tj = ta + p * theta
        msg = f"{ref} {comp.value}: ({vin:g}-{vout:g} V) x {i:g} A = {p:.2f} W, ~{theta} C/W -> Tj ~{tj:.0f} C"
        if tj > 125:
            hot.append(msg)
        elif tj > 100:
            warm.append(msg)
    if hot:
        out.append(_f("S034", "error", f"{len(hot)} linear regulator(s) will overheat", "; ".join(hot) +
                      f" (ambient {ta:g} C).", "Use a buck converter, drop Vin (pre-regulator), or a larger package "
                      "with copper/thermal vias.", [x.split()[0] for x in hot]))
    if warm:
        out.append(_f("S034", "warning", f"{len(warm)} linear regulator(s) running hot", "; ".join(warm) +
                      f" (ambient {ta:g} C).", "Add copper area and thermal vias, or reduce the dropout.",
                      [x.split()[0] for x in warm]))
    if unknown:
        out.append(_f("S034", "info", "Regulator temperature not checked: rail current unknown",
                      ", ".join(unknown), 'Add "rails": {"<net>": {"current_a": ...}} to hwtool.json or spec.json.',
                      [x.split()[0] for x in unknown]))
    return out
