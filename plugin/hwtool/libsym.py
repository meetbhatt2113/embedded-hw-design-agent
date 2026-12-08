"""Official KiCad symbol library lookup: verify pinouts and reuse real library symbols.

Symbols come from a local KiCad install (KICAD8_SYMBOL_DIR / KICAD9_SYMBOL_DIR / the default install folder) or
are downloaded once from the official repository (tag 8.0.9) into the footprint cache folder. Only the few
libraries that match a part's family are fetched (keyword map below), so the first lookup takes seconds, not
minutes. Nothing about your design is sent anywhere: only library file names are requested.
"""
from __future__ import annotations

import glob
import json
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path

from . import sexpr
from .sexpr import find, findall, val
from .gen.footprints import CACHE as FP_CACHE

TAG = "8.0.9"
RAW = "https://gitlab.com/kicad/libraries/kicad-symbols/-/raw/{tag}/{lib}.kicad_sym"
TREE = ("https://gitlab.com/api/v4/projects/kicad%2Flibraries%2Fkicad-symbols/repository/tree"
        "?ref={tag}&per_page=100&page={page}")
CACHE = FP_CACHE.parent / f"kicad-symbols-{TAG}"

FAMILIES = [  # (regex on value/mpn/description, library name patterns)
    (r"ESP32-(WROOM|WROVER|MINI|SOLO|PICO)|ESP-?\d\d|WROOM|NINA-|RFM9|E22-|HC-0[56]|SIM800|BC66|RAK", ["RF_Module"]),
    (r"ESP32|ESP8266", ["MCU_Espressif"]),
    (r"STM32([A-Z]\d)", ["MCU_ST_STM32{1}"]), (r"STM8", ["MCU_ST_STM8"]),
    (r"ATMEGA|ATTINY|AVR", ["MCU_Microchip_ATmega", "MCU_Microchip_ATtiny"]),
    (r"ATSAMD|SAMD|SAML|ATSAM", ["MCU_Microchip_SAMD", "MCU_Microchip_SAML", "MCU_Microchip_SAME"]),
    (r"PIC1\d|PIC18|PIC24|PIC32", ["MCU_Microchip_PIC16", "MCU_Microchip_PIC18", "MCU_Microchip_PIC32"]),
    (r"RP2040|RP2350", ["MCU_RaspberryPi"]), (r"NRF5", ["MCU_Nordic"]),
    (r"GD32", ["MCU_GigaDevice"]), (r"CH32V", ["MCU_WCH"]),
    (r"CH340|CH341|CH9102|CP210|FT232|FT231|FT2232|PL2303|MCP2221", ["Interface_USB"]),
    (r"RS-?485|RS-?422|THVD|MAX3?48[5-9]|SN75176|SP348|ISL83|MAX13|ADM248|RS-?232|MAX3?232|SP3232",
     ["Interface_UART"]),
    (r"\bCAN\b|SN65HVD2[3-5]|TCAN|TJA1|MCP25[56]|ISO1050|LIN\b", ["Interface_CAN_LIN"]),
    (r"W5500|ENC28|LAN87|KSZ8|DP83|ETHERNET", ["Interface_Ethernet"]),
    (r"TPD\d|USBLC|ESD|TVS|PRTR|SP05|SRV05|IP4220|NUP2|SM712|PESD|RCLAMP", ["Power_Protection", "Diode"]),
    (r"1117|AP21|AP7|XC6[12]|MCP17|LM317|LM78|LDO|LP59|TLV7|RT90|HT7|ME62|SPX|LM29|TPS7|NCP1117",
     ["Regulator_Linear"]),
    (r"BUCK|BOOST|AP63|AP6|TPS5|TPS6|MP1584|MP2|LMR|LM2596|XL\d|SY8|RT8|MT36|DC-?DC", ["Regulator_Switching"]),
    (r"TP4056|MCP738|BQ2|LTC40|CN3", ["Battery_Management"]),
    (r"AO3|2N7002|BSS|DMG|DMN|DMP|SI23|IRLML|IRF|MOSFET|FET", ["Transistor_FET"]),
    (r"MMBT|BC8[0-5]|S80[5]0|S8550|2N39|2N22|PNP|NPN", ["Transistor_BJT"]),
    (r"1N4|1N5|SS\d|BAT|BAV|BZT|BZX|MMSZ|SMAJ|SMBJ|SMCJ|SK\d|ES1|US1|MBR", ["Diode"]),
    (r"LM358|LM324|MCP60|TLV9|OPA\d|LMV3|AD86", ["Amplifier_Operational"]),
    (r"24LC|AT24|EEPROM", ["Memory_EEPROM"]), (r"W25Q|FLASH|GD25|IS25", ["Memory_Flash"]),
    (r"PCF85|DS13|DS32|RV-", ["Timer_RTC"]), (r"NE555|TLC555|LM555", ["Timer"]),
    (r"TXS|TXB|74LVC|SN74|74HC", ["Logic_LevelTranslator", "74xx", "74xGxx"]),
    (r"PC817|EL817|TLP|6N13|ISO7|ADUM|SI86", ["Isolator"]),
    (r"BME|BMP|SHT\d|HDC|AHT|LIS|MPU|ICM|LSM|ADXL", ["Sensor", "Sensor_Humidity", "Sensor_Pressure",
                                                     "Sensor_Motion"]),
    (r"ULN2|DRV8|L293|L298|TB6612|A4988", ["Driver_Motor", "Driver_Relay"]),
]


def local_dirs():
    dirs = [Path(os.environ[e]) for e in ("KICAD9_SYMBOL_DIR", "KICAD8_SYMBOL_DIR", "KICAD_SYMBOL_DIR")
            if os.environ.get(e)]
    for pat in (r"C:\Program Files\KiCad\*\share\kicad\symbols", "/usr/share/kicad/symbols",
                "/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols"):
        dirs += [Path(p) for p in sorted(glob.glob(pat), reverse=True)]
    return [d for d in dirs if d.is_dir()]


def _get(url, timeout=30):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "hwtool"}), timeout=timeout) as r:
        return r.read().decode("utf-8")


def library_names(online=True):
    for d in local_dirs():
        names = sorted(p.stem for p in d.glob("*.kicad_sym"))
        if names:
            return names
    idx = CACHE / "_libraries.json"
    if idx.exists():
        return json.loads(idx.read_text(encoding="utf-8"))
    if not online:
        return []
    names, page = [], 1
    while True:
        items = json.loads(_get(TREE.format(tag=TAG, page=page)))
        if not items:
            break
        names += [e["name"][:-10] for e in items if e["name"].endswith(".kicad_sym")]
        page += 1
    CACHE.mkdir(parents=True, exist_ok=True)
    idx.write_text(json.dumps(sorted(names)), encoding="utf-8")
    return sorted(names)


def _lib_text(lib, online=True):
    for d in local_dirs():
        f = d / f"{lib}.kicad_sym"
        if f.exists():
            return f.read_text(encoding="utf-8")
    f = CACHE / f"{lib}.kicad_sym"
    if f.exists():
        return f.read_text(encoding="utf-8")
    if not online:
        return None
    text = _get(RAW.format(tag=TAG, lib=urllib.parse.quote(lib)), timeout=60)
    CACHE.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding="utf-8")
    return text


_PARSED = {}


def library(lib, online=True):
    """{symbol name: symbol node} for one library (derived symbols resolved to their parent's units)."""
    if lib in _PARSED:
        return _PARSED[lib]
    text = _lib_text(lib, online)
    if text is None:
        return {}
    root = sexpr.parse(text)
    syms = {s[1]: s for s in findall(root, "symbol")}
    _PARSED[lib] = syms
    return syms


def pins_of(syms, name):
    """{pin number: pin name} of a library symbol (all units, following 'extends')."""
    s = syms.get(name)
    seen = 0
    while s is not None and val(s, "extends") and seen < 5:
        s = syms.get(val(s, "extends"))
        seen += 1
    if s is None:
        return {}
    out = {}
    for sub in findall(s, "symbol"):
        for p in findall(sub, "pin"):
            out[str(val(p, "number", ""))] = str(val(p, "name", ""))
    return out


def resolved(syms, name):
    s = syms.get(name)
    seen = 0
    while s is not None and val(s, "extends") and seen < 5:
        s = syms.get(val(s, "extends"))
        seen += 1
    return s


def candidate_libs(comp, names):
    txt = f"{comp.value} {comp.mpn} {comp.description}".upper()
    out = []
    for pat, libs in FAMILIES:
        m = re.search(pat, txt, re.I)
        if not m:
            continue
        for lib in libs:
            if "{1}" in lib:
                lib = lib.replace("{1}", m.group(1).upper())
            out += [n for n in names if n == lib or (lib.endswith("_") and n.startswith(lib))]
    seen = []
    for n in out:
        if n not in seen:
            seen.append(n)
    return seen[:6]


def _norm(s):
    return re.sub(r"[\s_]", "", str(s or "")).upper()


def match_symbol(comp, syms):
    """Best library symbol name for a component, or None. KiCad's lowercase 'x' is a wildcard character."""
    keys = [k for k in (_norm(comp.mpn), _norm(comp.value)) if k]
    best, score = None, 0
    for name in syms:
        pat = "".join("[A-Z0-9]" if ch == "x" else re.escape(ch.upper()) for ch in re.sub(r"[\s_]", "", name))
        for k in keys:
            if re.fullmatch(pat, k):
                return name
            m = re.match(pat, k)
            if m and len(name) >= 5 and len(name) > score:
                best, score = name, len(name)
    return best


def lookup(comp, online=True):
    """-> (library, symbol name, {num: name}) or None."""
    names = library_names(online)
    for lib in candidate_libs(comp, names):
        try:
            syms = library(lib, online)
        except OSError:
            continue
        name = match_symbol(comp, syms)
        if name:
            return lib, name, pins_of(syms, name)
    return None


PINMAP_DIRS = ("datasheets/pinmaps",)


def load_pinmaps(extra=None):
    """Datasheet pin maps: {normalised MPN: entry}. Searched in <cwd>/datasheets/pinmaps, the repository's
    datasheets/pinmaps and any extra file/folder given. Entry format (one JSON file per part):
    {"mpn": "AP2114H-3.3", "datasheet": "https://...", "source": "Table 1 'Pin Description', page 3",
     "pins": {"1": "GND", "2": "VOUT", "3": "VIN"}, "extracted_by": "...", "checked_by": "..."}"""
    from .parts import PKG_ROOT
    places = [Path.cwd() / d for d in PINMAP_DIRS] + [PKG_ROOT / d for d in PINMAP_DIRS]
    if extra:
        places.insert(0, Path(extra))
    out = {}
    for place in places:
        files = [place] if place.is_file() else sorted(place.glob("*.json")) if place.is_dir() else []
        for f in files:
            try:
                e = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            for e1 in (e if isinstance(e, list) else [e]):
                if e1.get("mpn") and e1.get("pins"):
                    e1.setdefault("_file", str(f))
                    for key in [e1["mpn"]] + list(e1.get("aliases", [])):
                        out.setdefault(_norm(key), e1)
    return out


def _compare(c, pins, label):
    from .parts import pin_norm, _alias
    bad = []
    for num, p in c.pins.items():
        if num not in pins:
            bad.append(f"pin {num} ({p.name}) does not exist in {label}")
        elif p.name and pins[num] and pin_norm(p.name) != pin_norm(pins[num]) and \
                not _alias(pin_norm(p.name), pin_norm(pins[num])):
            bad.append(f"pin {num}: design '{p.name}' vs {label} '{pins[num]}'")
    missing = [n for n in pins if n not in c.pins]
    if missing and len(missing) <= 8:
        bad.append(f"pins in {label} but not in the design: {', '.join(missing)}")
    elif missing:
        bad.append(f"{len(missing)} pins of {label} not in the design")
    return bad


def verify(design, online=True, pinmap=None, library=None):
    """[(ref, value, status, detail)] status: ok | mismatch | not_found | skipped.
    Reference order: approved company parts library > datasheet pin map > official KiCad symbol."""
    from .classify import kind
    maps = load_pinmaps(pinmap)
    out = []
    for ref, c in sorted(design.components.items()):
        if kind(c) not in ("ic", "transistor") or len(c.pins) < 3:
            continue
        e = library.lookup(c) if library is not None else None
        if e and e.get("pins") and e.get("status") == "approved" and e.get("verified_by"):
            bad = _compare(c, {str(k): v for k, v in e["pins"].items()}, "parts library")
            out.append((ref, c.value, "mismatch" if bad else "ok",
                        f"parts library ({e['mpn']}, verified by {e['verified_by']})" + ("; " + "; ".join(bad) if bad else "")))
            continue
        pm = next((maps[k] for k in (_norm(c.mpn), _norm(c.value)) if k and k in maps), None)
        if pm:
            bad = _compare(c, {str(k): v for k, v in pm["pins"].items()}, "datasheet")
            src = f"datasheet pin map ({pm.get('source', '?')}; {Path(pm['_file']).name})"
            out.append((ref, c.value, "mismatch" if bad else "ok", src + ("; " + "; ".join(bad) if bad else "")))
            continue
        try:
            hit = lookup(c, online)
        except OSError as ex:
            out.append((ref, c.value, "skipped", f"library download failed: {ex}"))
            continue
        if not hit:
            out.append((ref, c.value, "not_found", "not in the KiCad library: extract the datasheet pin table into "
                                                   "datasheets/pinmaps/<MPN>.json (see docs) and run again"))
            continue
        lib, name, pins = hit
        bad = _compare(c, pins, f"KiCad {name}")
        out.append((ref, c.value, "mismatch" if bad else "ok", f"{lib}:{name}" + ("; " + "; ".join(bad) if bad else "")))
    return out


def drawing_symbol(comp, online=True):
    """The official KiCad symbol as a hwtool Symbol (graphics + pins), when it is single-unit and its pin numbers
    are exactly the component's. Otherwise None (the generated symbol is used)."""
    from .gen.symbols import Symbol, SPin
    names = library_names(online)
    for lib in candidate_libs(comp, names):
        syms = library(lib, online)
        name = match_symbol(comp, syms)
        if not name:
            continue
        node = resolved(syms, name)
        if node is None:
            return None
        subs = findall(node, "symbol")
        units = {int(m.group(1)) for s in subs for m in [re.search(r"_(\d+)_(\d+)$", str(s[1]))] if m}
        if any(u > 1 for u in units):
            return None
        body, pins, xs, ys = [], [], [], []
        for sub in subs:
            m = re.search(r"_(\d+)_(\d+)$", str(sub[1]))
            if m and int(m.group(2)) > 1:  # alternate body styles (De Morgan)
                continue
            for g in sub[2:]:
                if not isinstance(g, list):
                    continue
                if g[0] == "pin":
                    at = find(g, "at")
                    x, y, ang = float(at[1]), float(at[2]), int(float(at[3])) if len(at) > 3 else 0
                    L = float(val(g, "length", 2.54))
                    hidden = "hide" in g or val(g, "hide") == "yes"
                    pins.append(SPin(str(val(g, "number", "")), str(val(g, "name", "")), str(g[1]), x, y, ang, L,
                                     hidden))
                    xs.append(x), ys.append(y)
                    continue
                body.append(sexpr.dumps(g).replace("\n", " ").replace("\t", ""))
                for k in ("start", "end", "center", "mid"):
                    c = find(g, k)
                    if c:
                        xs.append(float(c[1])), ys.append(float(c[2]))
                for p in findall(find(g, "pts") or ["p"], "xy"):
                    xs.append(float(p[1])), ys.append(float(p[2]))
        if {p.num for p in pins} != set(comp.pins) or not xs:
            return None
        hide_names = any(isinstance(x, list) and x[0] == "pin_names" and ("hide" in x or val(x, "hide") == "yes")
                         for x in node)
        hide_nums = any(isinstance(x, list) and x[0] == "pin_numbers" and ("hide" in x or val(x, "hide") == "yes")
                        for x in node)
        body_x = [x for x in xs]
        return Symbol("ic", body=body, pins=pins, show_names=not hide_names, show_numbers=not hide_nums,
                      bbox=(min(body_x), min(ys), max(body_x), max(ys)))
    return None
