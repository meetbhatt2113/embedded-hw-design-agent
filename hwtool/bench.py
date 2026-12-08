"""Reviewer benchmark: run every case in bench/ and measure what the automated checks catch.

bench/<case>/expect.json:
{
  "description": "...",
  "inputs": ["design files or folders, relative to the case folder"],
  "fab": "jlcpcb_2layer",                        # optional
  "config": {"hv_nets": {...}, "rails": {...}},  # optional, same keys as hwtool.json
  "must_find": [{"rule": "S002", "severity": "error", "refs": ["U1"], "nets": ["+3V3"], "title": "text"}],
  "allow": ["S009"],                             # rules that may fire without counting as false positives
  "max_errors": 0, "max_warnings": 0              # optional (clean designs)
}
Errors/warnings whose rule is neither expected nor allowed count as false positives. Add a case for every bug
that escaped to a real board: the benchmark then proves the tool would catch it next time.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import config as cfgmod
from .checks import run_checks
from .fab import get_profile
from .parsers import load_inputs


def _hit(spec, f):
    if spec.get("rule") and spec["rule"] != f.id:
        return False
    if spec.get("severity") and spec["severity"] != f.severity:
        return False
    if spec.get("title") and spec["title"].lower() not in f.title.lower():
        return False
    if spec.get("refs") and not set(spec["refs"]) & set(f.refs or []):
        return False
    if spec.get("nets") and not set(spec["nets"]) & set(f.nets or []):
        return False
    return True


def run_case(case_dir):
    case_dir = Path(case_dir)
    exp = json.loads((case_dir / "expect.json").read_text(encoding="utf-8"))
    inputs = [str((case_dir / i).resolve()) for i in exp["inputs"]]
    designs = load_inputs(inputs, use_cli=False)
    cfg = dict(exp.get("config") or {})
    cfg.setdefault("parts_library", str(case_dir / "__no_library__.json"))  # results must not depend on team data
    cfgmod.apply(designs, cfg)
    findings = run_checks(designs, get_profile(exp.get("fab")))
    missed = [m for m in exp.get("must_find", []) if not any(_hit(m, f) for f in findings)]
    expected_rules = {m.get("rule") for m in exp.get("must_find", [])} | set(exp.get("allow", []))
    fps = [f for f in findings if f.severity in ("error", "warning") and f.id not in expected_rules]
    errs = sum(1 for f in findings if f.severity == "error")
    warns = sum(1 for f in findings if f.severity == "warning")
    limit_fail = []
    if "max_errors" in exp and errs > exp["max_errors"]:
        limit_fail.append(f"{errs} errors > {exp['max_errors']}")
    if "max_warnings" in exp and warns > exp["max_warnings"]:
        limit_fail.append(f"{warns} warnings > {exp['max_warnings']}")
    return {"case": case_dir.name, "description": exp.get("description", ""),
            "expected": len(exp.get("must_find", [])), "found": len(exp.get("must_find", [])) - len(missed),
            "missed": missed, "false_positives": [(f.id, f.severity, f.title) for f in fps],
            "limits": limit_fail, "passed": not missed and not limit_fail}


def run(bench_dir):
    cases = sorted(p.parent for p in Path(bench_dir).glob("*/expect.json")
                   if not json.loads(p.read_text(encoding="utf-8")).get("todo"))
    return [run_case(c) for c in cases]


def to_text(results):
    lines = [f"{'case':24} {'result':6} {'detected':>9} {'false pos':>9}  notes", "-" * 80]
    tot_e = tot_f = tot_fp = 0
    for r in results:
        tot_e += r["expected"]
        tot_f += r["found"]
        tot_fp += len(r["false_positives"])
        notes = []
        if r["missed"]:
            notes.append("missed " + ", ".join(m.get("rule", "?") + (f"({m['title']})" if m.get("title") else "")
                                               for m in r["missed"]))
        notes += r["limits"]
        if r["false_positives"]:
            notes.append("FP " + ", ".join(sorted({f"{i}/{s[0].upper()}" for i, s, _ in r["false_positives"]})))
        lines.append(f"{r['case']:24} {'PASS' if r['passed'] else 'FAIL':6} {r['found']:>4}/{r['expected']:<4} "
                     f"{len(r['false_positives']):>9}  {'; '.join(notes)}")
    rate = 100.0 * tot_f / tot_e if tot_e else 100.0
    lines += ["-" * 80, f"Detection rate {rate:.1f} % ({tot_f}/{tot_e} planted problems), {tot_fp} unexpected "
                        f"error/warning finding(s), {sum(r['passed'] for r in results)}/{len(results)} cases pass"]
    return "\n".join(lines)
