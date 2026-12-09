"""Per-design review configuration: hwtool.json (and review-relevant fields of spec.json).

hwtool.json lives next to the design (searched upwards from the reviewed file, up to 3 folders):
{
  "fab": "jlcpcb_2layer",
  "ambient_c": 40,                                    # for regulator temperature checks
  "rails": {"+3V3": {"current_a": 0.6}, "+5V": {"current_a": 1.2}},
  "hv_nets": {"RLY*_COM": {"v": 250, "insulation": "reinforced"},   # fnmatch patterns, case-insensitive
              "AC_*": {"v": 250, "insulation": "basic"}},
  "parts_library": "../parts/library.json",          # optional: team library (default: repo parts/library.json)
  "waivers": [{"rule": "S004", "nets": ["AUX_I2C_SCL"], "reason": "pull-ups on the panel side",
               "approved_by": "A. Engineer", "date": "2026-12-08"}],
  "signoff": {"status": "approved", "reviewed_by": "...", "date": "..."}
}
insulation: "functional" (IPC-2221B spacing only), "basic" or "reinforced" (IEC 60664-1 / 62368-1 style).
"""
from __future__ import annotations

import fnmatch
import json
from pathlib import Path

CONFIG_NAME = "hwtool.json"
SPEC_KEYS = ("fab", "ambient_c", "rails", "loads", "hv_nets", "waivers", "signoff", "parts_library")


def find_files(inputs, levels=3):
    """(hwtool.json, spec.json) nearest to the inputs, searching upwards."""
    cfg = spec = None
    for raw in inputs:
        p = Path(raw).resolve()
        d = p if p.is_dir() else p.parent
        for _ in range(levels + 1):
            if cfg is None and (d / CONFIG_NAME).is_file():
                cfg = d / CONFIG_NAME
            if spec is None and (d / "spec.json").is_file():
                spec = d / "spec.json"
            if d.parent == d:
                break
            d = d.parent
    return cfg, spec


def load(inputs=(), explicit=None):
    """Merged config dict; '_dir' = folder of the config file (for relative paths)."""
    out = {}
    cfg_path, spec_path = (Path(explicit), None) if explicit else find_files(inputs)
    if spec_path:
        try:
            spec = json.loads(spec_path.read_text(encoding="utf-8"))
            out.update({k: spec[k] for k in SPEC_KEYS if k in spec})
            out["_dir"] = str(spec_path.parent)
        except (OSError, ValueError):
            pass
    if cfg_path and cfg_path.is_file():
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        out.update(data)
        out["_dir"] = str(cfg_path.parent)
        out["_file"] = str(cfg_path)
    return out


def apply(designs, cfg):
    """Attach rails / HV nets / ambient to each design (attributes read by the checks)."""
    for d in designs:
        d.cfg = cfg
        d.rail_current = {n: float(v.get("current_a", 0)) for n, v in (cfg.get("rails") or {}).items()
                          if isinstance(v, dict) and v.get("current_a")}
        d.ambient_c = float(cfg.get("ambient_c", 40))
        hv = {}
        for pat, spec in (cfg.get("hv_nets") or {}).items():
            spec = spec if isinstance(spec, dict) else {"v": float(spec)}
            for net in d.nets:
                if fnmatch.fnmatchcase(net.upper(), pat.upper()):
                    hv[net] = {"v": float(spec.get("v", 0)), "insulation": spec.get("insulation", "functional")}
        d.hv_nets = hv
    return designs


def _matches(w, f):
    if w.get("rule") and w["rule"] != f.id:
        return False
    if w.get("source") and w["source"] != f.source:
        return False
    refs, nets = set(w.get("refs") or []), set(w.get("nets") or [])
    if not refs and not nets:
        return True
    return bool(refs & set(f.refs or [])) or bool(nets & set(f.nets or []))


def apply_waivers(findings, waivers):
    """-> (active, waived[(finding, waiver)]). A waiver needs a reason and an approver to count."""
    active, waived = [], []
    good = [w for w in (waivers or []) if w.get("rule") and w.get("reason") and w.get("approved_by")]
    for f in findings:
        w = next((w for w in good if _matches(w, f)), None)
        if w:
            waived.append((f, w))
        else:
            active.append(f)
    return active, waived


def add_waiver(cfg_file, waiver):
    p = Path(cfg_file)
    data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    data.setdefault("waivers", []).append(waiver)
    p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return p
