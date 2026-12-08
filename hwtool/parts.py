"""Company parts library: reviewed parts with verified pinouts, footprints, ratings and status.

File: parts/library.json in the repository (team-shared), or the path in hwtool.json "parts_library", or the
HWTOOL_PARTS environment variable.

{
  "parts": [
    {"mpn": "AMS1117-3.3", "manufacturer": "Advanced Monolithic Systems", "category": "regulator_ldo",
     "value": "AMS1117-3.3", "footprint": "Package_TO_SOT_SMD:SOT-223-3_TabPin2",
     "datasheet": "https://...", "pins": {"1": "GND", "2": "VOUT", "3": "VIN"},
     "ratings": {"v_max": 15, "i_max": 1.0},          # optional: used by the derating checks
     "status": "approved",                              # approved | unverified | nrnd | eol | banned
     "verified_by": "A. Engineer", "verified_on": "2026-12-08",
     "second_source": ["LM1117-3.3"], "lcsc": "C6186", "notes": "..."}
  ]
}
A part only counts as verified when status is "approved" and verified_by is filled in.
"""
from __future__ import annotations

import datetime
import json
import os
import re
from pathlib import Path

STATUSES = ("approved", "unverified", "nrnd", "eol", "banned")
PKG_ROOT = Path(__file__).resolve().parents[1]


def default_path(cfg=None):
    cfg = cfg or {}
    if cfg.get("parts_library"):
        p = Path(cfg["parts_library"])
        return p if p.is_absolute() else Path(cfg.get("_dir", ".")) / p
    if os.environ.get("HWTOOL_PARTS"):
        return Path(os.environ["HWTOOL_PARTS"])
    return PKG_ROOT / "parts" / "library.json"


def norm(s):
    return re.sub(r"[\s_]+", "", str(s or "")).upper()


def pin_norm(s):
    s = str(s or "").upper().replace("~{", "").replace("}", "").replace("~", "")
    return re.sub(r"[^A-Z0-9+\-]", "", s)


class Library:
    def __init__(self, path=None, data=None):
        self.path = Path(path) if path else None
        if data is None and self.path and self.path.is_file():
            data = json.loads(self.path.read_text(encoding="utf-8"))
        self.parts = list((data or {}).get("parts", []))
        self._by = {}
        for p in self.parts:
            for k in [p.get("mpn")] + list(p.get("aliases", [])):
                if k:
                    self._by[norm(k)] = p

    def __len__(self):
        return len(self.parts)

    def get(self, *keys):
        for k in keys:
            if k and norm(k) in self._by:
                return self._by[norm(k)]
        return None

    def lookup(self, comp):
        return self.get(comp.mpn, comp.value)

    def save(self, path=None):
        path = Path(path or self.path)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {"parts": sorted(self.parts, key=lambda p: norm(p.get("mpn")))}
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return path

    def add(self, entry):
        if self.get(entry.get("mpn")):
            return False
        self.parts.append(entry)
        self._by[norm(entry["mpn"])] = entry
        return True


def load(cfg=None, path=None):
    return Library(path or default_path(cfg))


def entry_from_component(c, status="unverified"):
    from .classify import kind
    return {"mpn": c.mpn or c.value, "manufacturer": c.props.get("manufacturer", ""), "category": kind(c),
            "value": c.value, "footprint": c.footprint, "datasheet": c.props.get("datasheet", ""),
            "pins": {p.num: p.name for p in sorted(c.pins.values(), key=lambda p: _nk(p.num)) if p.name},
            "status": status, "verified_by": "", "verified_on": "", "second_source": [],
            "lcsc": c.props.get("lcsc", ""), "notes": c.description}


def _nk(s):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", str(s))]


def approve(lib, mpn, by):
    p = lib.get(mpn)
    if p is None:
        raise SystemExit(f"{mpn} is not in {lib.path}")
    p["status"], p["verified_by"], p["verified_on"] = "approved", by, datetime.date.today().isoformat()
    return p


NAMES_ARE_LABELS = ("connector", "switch", "fuse", "battery", "mechanical", "testpoint")


def compare_pins(comp, entry):
    """[(pin, design name, library name)] where names differ, plus pins missing on either side.
    For connectors/switches/fuses the pin names are just signal labels: only the pin numbers are compared."""
    from .classify import kind
    lib_pins = {str(k): v for k, v in (entry.get("pins") or {}).items()}
    if not lib_pins:
        return []
    if kind(comp) in NAMES_ARE_LABELS or entry.get("category") in NAMES_ARE_LABELS:
        lib_pins = {k: "" for k in lib_pins}
    out = []
    for num, p in comp.pins.items():
        if num not in lib_pins:
            out.append((num, p.name or "?", "(no such pin)"))
        elif p.name and lib_pins[num] and pin_norm(p.name) != pin_norm(lib_pins[num]) and \
                not _alias(pin_norm(p.name), pin_norm(lib_pins[num])):
            out.append((num, p.name, lib_pins[num]))
    for num, nm in lib_pins.items():
        if num not in comp.pins:
            out.append((num, "(missing)", nm))
    return out


_ALIASES = [{"GND", "VSS", "EP", "EPAD", "PAD", "GNDPAD", "THERMALPAD"}, {"VIN", "IN", "VI"},
            {"VDD", "VCC", "3V3", "VDD33", "VCC33", "33V", "VDDIO", "VIO", "IOVDD", "DVDD"},
            {"RST", "RESET", "NRST", "RSTN", "RESETN", "MCLR"}, {"EN", "CHIPEN", "CHPU", "CHEN"},
            {"VOUT", "OUT", "VO"}, {"EN", "ENABLE", "CE", "SHDN"}, {"NC", "DNC"}]


def _alias(a, b):
    """Same pin function under a different name. Numbered names must keep their number (IO0 != IO2)."""
    a2, b2 = re.sub(r"\d+$", "", a), re.sub(r"\d+$", "", b)
    if a2 == b2 and (a == a2 or b == b2):           # GND vs GND1, TXD vs TXD0
        return True
    short, long_ = sorted((a, b), key=len)
    if len(short) >= 2 and short in long_:           # SDA vs I2CSDA, IO1 vs GPIO1 - but not IO1 vs IO12
        extra = long_.replace(short, "", 1)
        if re.search(r"[A-Z]", extra) and not (long_.startswith(short) and extra[:1].isdigit()):
            return True
    return any(({a, a2} & s) and ({b, b2} & s) for s in _ALIASES)
