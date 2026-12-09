"""Design spec (JSON) -> Design.

Spec format
-----------
{
  "project": "esp32_sensor", "title": "...", "rev": "A", "fab": "jlcpcb_2layer",
  "components": [
    {"ref": "U1", "value": "ESP32-WROOM-32E", "footprint": "RF_Module:ESP32-WROOM-32", "mpn": "...",
     "datasheet": "https://...", "description": "...",
     "pins": [{"num": "1", "name": "GND", "net": "GND", "type": "power_in"}, ...]},   # full form
    {"ref": "C1", "value": "100nF", "footprint": "Capacitor_SMD:C_0603_1608Metric", "nets": ["+3V3", "GND"]},  # 2-pin
    {"ref": "J2", "value": "Conn_01x04", "pins": {"1": "+3V3", "2": "GND", "3": "SCL", "4": "SDA"}},           # dict form
    {"ref": "U2", "part": "AMS1117-3.3", "pins": {"1": "GND", "2": "+3V3", "3": "+5V"}}   # from the parts library
  ]
}
Optional for the schematic PDF / title block: "company", "drawn_by", "checked_by", "doc_number", "paper" (A4..A0),
"description"; and "block": "Power Supply" on any component to choose the functional block it is drawn in.
net "NC" (or null) = intentionally unconnected -> No-Connect flag.
pin types: power_in power_out input output bidirectional tri_state passive open_collector open_emitter free
           (aliases: power/pwr, in, out, io/bidir, oc/od, nc)
"""
import json
import re
from pathlib import Path

from ..model import Design, Pin

TYPE_ALIASES = {"power": "power_in", "pwr": "power_in", "in": "input", "out": "output", "io": "bidirectional",
                "bidir": "bidirectional", "oc": "open_collector", "od": "open_collector", "nc": "no_connect",
                "tristate": "tri_state"}
VALID_TYPES = {"input", "output", "bidirectional", "tri_state", "passive", "free", "unspecified", "power_in",
               "power_out", "open_collector", "open_emitter", "no_connect"}


def natural_key(s):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", str(s))]


def _pins(c):
    if "pins" in c:
        pins = c["pins"]
        if isinstance(pins, dict):
            return [{"num": str(k), "net": v} for k, v in pins.items()]
        return [dict(p, num=str(p["num"])) for p in pins]
    if "nets" in c:
        return [{"num": str(i + 1), "net": n} for i, n in enumerate(c["nets"])]
    return []


def _library_for(spec, source):
    from .. import parts as partslib
    cfg = {}
    if spec.get("parts_library"):
        cfg = {"parts_library": spec["parts_library"], "_dir": str(Path(str(source)).parent)}
    return partslib.load(cfg)


def _expand_part(c, lib, errors):
    """"part": "MPN" pulls value, footprint, mpn, datasheet and pin names from the parts library (parts/library.json)."""
    if not c.get("part"):
        return c
    e = lib.get(c["part"])
    if e is None:
        errors.append(f"{c.get('ref')}: part '{c['part']}' is not in the parts library ({lib.path})")
        return c
    c = dict(c)
    for k_spec, k_lib in (("value", "value"), ("footprint", "footprint"), ("mpn", "mpn"), ("datasheet", "datasheet"),
                          ("lcsc", "lcsc"), ("manufacturer", "manufacturer")):
        if not c.get(k_spec) and e.get(k_lib):
            c[k_spec] = e[k_lib]
    names = {str(k): v for k, v in (e.get("pins") or {}).items()}
    pins = c.get("pins")
    if isinstance(pins, dict):
        c["pins"] = [{"num": str(n), "net": net, "name": names.get(str(n), "")} for n, net in pins.items()]
    elif isinstance(pins, list):
        c["pins"] = [dict(p, name=p.get("name") or names.get(str(p["num"]), "")) for p in pins]
    return c


def spec_to_design(spec, source="spec"):
    errors = []
    d = Design(name=spec.get("project", "design"), source=str(source), fmt="spec", has_connectivity=True)
    lib = _library_for(spec, source) if any(c.get("part") for c in spec.get("components", [])) else None
    for c in spec.get("components", []):
        c = _expand_part(c, lib, errors) if lib is not None else c
        ref = c.get("ref")
        if not ref:
            errors.append(f"component without ref: {c}")
            continue
        if ref in d.components:
            d.duplicate_refs.append(ref)
        comp = d.comp(ref)
        comp.value = c.get("value", "")
        comp.footprint = c.get("footprint", "")
        comp.mpn = c.get("mpn", "")
        comp.description = c.get("description", "")
        comp.dnp = bool(c.get("dnp"))
        comp.props = {k: str(v) for k, v in c.items() if k in ("datasheet", "lcsc", "manufacturer", "notes", "block", "load_ma")}
        seen = set()
        for p in _pins(c):
            num = p["num"]
            if num in seen:
                errors.append(f"{ref}: pin {num} listed twice")
            seen.add(num)
            t = TYPE_ALIASES.get(str(p.get("type", "passive")).lower(), str(p.get("type", "passive")).lower())
            if t not in VALID_TYPES:
                errors.append(f"{ref}.{num}: unknown pin type '{p.get('type')}', using passive")
                t = "passive"
            net = p.get("net")
            name = str(p.get("name", "") or "")
            if net in (None, "", "NC", "nc", "N/C") or t == "no_connect":
                comp.pins[num] = Pin(num, name, ("passive" if t == "no_connect" else t) + "+no_connect", None)
            else:
                d.connect(str(net), ref, num, name, t)
    return d, errors


SHEET_KEYS = ("title", "rev", "company", "drawn_by", "checked_by", "doc_number", "paper", "notes", "description",
              "date")


def sheet_info(spec):
    """Title-block / cover-sheet fields from a spec."""
    info = {k: spec[k] for k in SHEET_KEYS if spec.get(k)}
    info.setdefault("drawn_by", spec.get("author", ""))
    return info


def load_spec(path):
    spec = json.loads(Path(path).read_text(encoding="utf-8"))
    d, errors = spec_to_design(spec, path)
    d.sch_paper = spec.get("paper")
    d.sch_lib_symbols = bool(spec.get("library_symbols"))
    return spec, d, errors
