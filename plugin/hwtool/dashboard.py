"""Team dashboard: one page with the review status of every design in designs/.

    hwtool dashboard [designs_folder] [-o reviews/DASHBOARD.md] [--pdf]

Per design: what was reviewed (KiCad / Altium / spec), errors / warnings / waived, sign-off, whether the board
is routed, parts not yet verified in the library, and the last change. Plus the reviewer benchmark status.
"""
from __future__ import annotations

import datetime
from collections import Counter
from pathlib import Path

ALTIUM = ("*.PrjPcb", "*.prjpcb", "*.SchDoc", "*.schdoc", "*.PcbDoc", "*.pcbdoc")


def targets_for(folder):
    """What to review in a design folder: generated KiCad output, a KiCad or Altium project, or the spec."""
    folder = Path(folder)
    for cand in (folder / "output", folder):
        if any(cand.glob("*.kicad_pro")):
            return [cand]
    for cand in [folder] + sorted(p for p in folder.rglob("*") if p.is_dir() and "-backups" not in str(p)):
        prj = sorted(cand.glob("*.PrjPcb")) + sorted(cand.glob("*.prjpcb"))
        if prj:
            return [prj[0]]
        if any(f for pat in ALTIUM for f in cand.glob(pat)):
            return [cand]
    return [folder / "spec.json"] if (folder / "spec.json").exists() else []


def review_folder(folder):
    from .cli import review_designs
    from .parsers import load_inputs
    targets = targets_for(folder)
    if not targets:
        return None
    designs = load_inputs([str(t) for t in targets], use_cli=False)
    findings, waived, fab, cfg = review_designs(designs, [str(folder)])
    return designs, findings, waived, fab, cfg


def _last_change(folder):
    times = [f.stat().st_mtime for f in Path(folder).rglob("*") if f.is_file() and "-backups" not in str(f)]
    return datetime.datetime.fromtimestamp(max(times)).strftime("%Y-%m-%d") if times else "-"


def build(designs_dir, bench_dir=None):
    rows = []
    for folder in sorted(p for p in Path(designs_dir).iterdir() if p.is_dir()):
        try:
            res = review_folder(folder)
        except Exception as e:  # noqa: BLE001 - one broken design must not hide the others
            rows.append({"name": folder.name, "error": str(e)[:120]})
            continue
        if res is None:
            continue
        designs, findings, waived, fab, cfg = res
        c = Counter(f.severity for f in findings)
        ids = Counter(f.id for f in findings)
        unverified = sum(len(f.refs or []) for f in findings if f.id in ("B010", "B015"))
        kinds = sorted({d.fmt.split()[0] for d in designs})
        board = "-" if not any(d.has_layout for d in designs) else ("NOT routed" if ids.get("P006") else "routed")
        so = cfg.get("signoff") or {}
        reqs = "-"
        if (folder / "requirements.json").exists():
            import json
            from . import reqs as reqmod
            try:
                sm = reqmod.summary(json.loads((folder / "requirements.json").read_text(encoding="utf-8")))
                reqs = f"{sm['met']}/{sm['total']} met" + (f", {sm['not_met']} failed" if sm["not_met"] else "")
            except (ValueError, OSError):
                reqs = "unreadable"
        rows.append({"name": folder.name, "formats": ", ".join(kinds), "errors": c["error"], "warnings": c["warning"],
                     "waived": len(waived), "board": board, "unverified": unverified, "reqs": reqs,
                     "signoff": f"{so.get('status', '-')} ({so.get('reviewed_by', '')})" if so else "-",
                     "changed": _last_change(folder),
                     "status": "FAIL" if c["error"] else ("CHECK" if c["warning"] else "PASS")})
    bench = None
    if bench_dir and Path(bench_dir).is_dir():
        from . import bench as benchmod
        res = benchmod.run(bench_dir)
        if res:
            found = sum(r["found"] for r in res)
            exp = sum(r["expected"] for r in res)
            fps = sum(len(r["false_positives"]) for r in res)
            bench = (found, exp, fps, sum(r["passed"] for r in res), len(res))
    return rows, bench


def to_markdown(rows, bench):
    o = [f"# Hardware design dashboard", "", f"_Updated {datetime.datetime.now():%Y-%m-%d %H:%M} by hwtool_", "",
         "| Design | Status | Errors | Warnings | Waived | Board | Parts to verify | Requirements | Sign-off | Last change "
         "| Source |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        if "error" in r:
            o.append(f"| {r['name']} | ERROR | | | | | | | | | could not be read: {r['error']} |")
            continue
        o.append(f"| {r['name']} | **{r['status']}** | {r['errors']} | {r['warnings']} | {r['waived']} | {r['board']} | "
                 f"{r['unverified']} | {r['reqs']} | {r['signoff']} | {r['changed']} | {r['formats']} |")
    if not rows:
        o.append("| (no designs found) | | | | | | | | | | |")
    o.append("")
    if bench:
        found, exp, fps, ok, n = bench
        o += [f"**Reviewer benchmark:** {found}/{exp} planted problems detected "
              f"({100.0 * found / exp if exp else 100:.0f} %), {fps} unexpected findings, {ok}/{n} cases pass.", ""]
    o += ["Requirements = met on the board / total (requirements.json, `hwtool reqs check`). PASS = no errors or warnings; CHECK = warnings to review; FAIL = errors (fix, or waive with a reason in the "
          "design's hwtool.json). Details: `hwtool review designs/<name>` or `hwtool redline designs/<name>`."]
    return "\n".join(o)
