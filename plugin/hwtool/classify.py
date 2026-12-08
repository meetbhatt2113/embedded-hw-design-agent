"""Heuristics that turn names (nets, refdes, values) into engineering meaning."""
import re

_GND_RE = re.compile(r"(^|[^A-Z])(A|D|P|S|SIG|CHASSIS|EARTH|ISO)?_?(GND[ADP]?|VSSA?|VEE|GROUND)(\d*)($|[^A-Z])")
_PWR_RE = re.compile(
    r"(^|[^A-Z])(VCCINT|VCCAUX|VCCIO|VCCA|VCC|VDDIO|VDDA|VDDQ|VDD|AVDD|DVDD|IOVDD|PVDD|VBATT|VBAT|VBUS|VIN|VSYS|"
    r"VSUP|VPP|VMOT|VLED|VREF|VPWR|VM)(?![A-Z])|^\+?PWR(?![A-Z])"
)
_VOLT_RE = re.compile(
    r"([+-]?)(?:(?:VCC|VDD|VIN|VOUT|VBUS|VSYS|VREG|PWR|REG|P|V)_?)?(\d+)(?:[.,](\d+))?V(\d*)(?:[_-]?[A-Z0-9]+)?"
)

ESD_RE = re.compile(
    r"ESD|TVS|USBLC|PESD|SMAJ|SMBJ|SMCJ|SMF\d|TPD\d|PRTR|SP0\d|SRV05|RCLAMP|IP4220|SM712|NUP\d|CDSOT|ESDA|SD05|PUSB", re.I
)
REG_RE = re.compile(
    r"AMS1117|LM1117|NCP1117|LD1117|AZ1117|SPX1117|TLV1117|REG1117|AP2112|AP2114|XC6206|XC6220|MCP1700|MCP1702|"
    r"MCP1703|MCP1711|MCP1725|MCP1826|LM7\d{3}|L78|\b78L?\d\d|LM317|LM2937|AP7361|AP7365|RT9013|RT9080|LP5907|"
    r"LP2985|LP38\d|MIC5219|MIC5504|TPS7\d|TLV7\d|HT7\d33|SPX3819|ME6211|TC1262|LT1763|ADP1\d\d|\bLDO\b",
    re.I,
)
PWR_PIN_RE = re.compile(r"^(VDD|VCC|VDDA|VDDIO|AVDD|DVDD|VBAT|VIN|VBUS|VCCA|VCCIO|IOVDD|PVDD|3V3)", re.I)
GND_PIN_RE = re.compile(r"^(GND|VSS|VSSA|AGND|DGND|PGND|EP$|EPAD|THERMAL|EXPOSED)", re.I)


def norm(net):
    n = (net or "").strip()
    if "/" in n and not n.upper().startswith("NET-"):
        n = n.rstrip("/").split("/")[-1] or n
    return n.replace("~{", "").replace("}", "").upper()


def is_unconnected(net):
    n = (net or "").lower()
    return n.startswith("unconnected-") or n.startswith("unconnected_") or n in ("nc", "n/c", "no_connect")


def is_ground(net):
    n = norm(net)
    return bool(n) and not is_unconnected(net) and (n in ("0V", "0", "EARTH", "PE") or bool(_GND_RE.search(n)))


def voltage(net):
    if re.fullmatch(r"\+?(USB_)?VBUS\d*|\+?USB_5V", norm(net)):
        return 5.0
    m = _VOLT_RE.fullmatch(norm(net))
    if not m:
        return None
    sign, whole, frac, frac2 = m.groups()
    v = float(whole + "." + (frac or frac2 or "0"))
    return -v if sign == "-" else v


def is_power(net):
    if not net or is_ground(net) or is_unconnected(net):
        return False
    n = norm(net)
    return bool(_PWR_RE.search(n)) or voltage(net) is not None


def prefix(ref):
    m = re.match(r"[A-Za-z#_]+", ref or "")
    return m.group(0).upper() if m else ""


def kind(c):
    p = prefix(c.ref)
    v = f"{c.value} {c.footprint} {c.description} {c.mpn}".upper()
    if p.startswith("#"):
        return "virtual"
    if p in ("TP",):
        return "testpoint"
    if p == "FB" or "FERRITE" in v or re.search(r"\bBEAD\b", v):
        return "ferrite"
    if p == "LED" or (p == "D" and re.search(r"(^|[^A-Z])LED", v)):
        return "led"
    if p in ("Y", "XTAL", "XT") or (p in ("X", "Q") and re.search(r"CRYSTAL|XTAL|\d\s*[MK]HZ", v)):
        return "crystal"
    if p in ("R", "RN", "RV", "RA"):
        return "resistor"
    if p in ("C", "CP"):
        return "capacitor"
    if p == "L":
        return "inductor"
    if p in ("D", "TVS", "ZD", "CR"):
        return "tvs" if ESD_RE.search(v) else "diode"
    if p == "Q":
        return "transistor"
    if p in ("J", "P", "CN", "CON", "USB", "X", "JP"):
        return "connector"
    if p in ("SW", "S", "BTN", "KEY"):
        return "switch"
    if p in ("F", "PTC"):
        return "fuse"
    if p in ("U", "IC", "M", "MOD", "A", "OSC"):
        return "tvs" if ESD_RE.search(v) else "ic"
    if p == "BT":
        return "battery"
    if p in ("H", "MH", "MK", "FID", "LOGO", "G", "REF"):
        return "mechanical"
    return "other"


_MULT = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "μ": 1e-6, "m": 1e-3, "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9,
         "R": 1.0, "r": 1.0, "E": 1.0}


def parse_value(s):
    """'4k7' -> 4700, '100nF' -> 1e-7, '10uF/16V' -> 1e-5, '2R2' -> 2.2. Returns None if not numeric."""
    if not s:
        return None
    m = re.match(r"\s*(\d+(?:[.,]\d+)?)\s*([pnuµμmkKMGRrE])?(\d+)?", str(s))
    if not m:
        return None
    a, unit, tail = m.groups()
    a = a.replace(",", ".")
    num = float(f"{a}.{tail}") if (unit and tail and "." not in a) else float(a)
    return num * _MULT.get(unit, 1.0) if unit else num


def fmt_si(v, unit=""):
    if v is None:
        return "?"
    for m, s in ((1e9, "G"), (1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "u"), (1e-9, "n"), (1e-12, "p")):
        if abs(v) >= m * 0.999:
            return f"{v / m:.3g}{s}{unit}"
    return f"{v:.3g}{unit}"
