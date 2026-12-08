"""Review every design folder touched by a change (for CI and pre-push checks).

    python tools/review_changed.py                 # compare with origin/main (or main)
    python tools/review_changed.py --base HEAD~3   # any git ref
    python tools/review_changed.py --all           # every folder under designs/

Writes reviews/ci/<project>.md and reviews/ci/SUMMARY.md and exits 1 when a changed design has errors that
are not waived in its hwtool.json. Waivers need a reason and an approver, so a red pipeline can only be made
green by fixing the design or by an explicit, recorded decision.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hwtool.cli import review_designs  # noqa: E402
from hwtool.parsers import load_inputs  # noqa: E402
from hwtool.report import to_markdown  # noqa: E402


def changed_designs(base):
    for ref in ([base] if base else ["origin/main", "main", "origin/master", "master"]):
        r = subprocess.run(["git", "diff", "--name-only", f"{ref}...HEAD"], cwd=ROOT, capture_output=True, text=True)
        if r.returncode == 0:
            files = r.stdout.split()
            break
    else:
        files = []
    r = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True)
    files += [ln[3:] for ln in r.stdout.splitlines() if ln[3:]]
    return sorted({Path(f).parts[1] for f in files if f.startswith("designs/") and len(Path(f).parts) > 2})


from hwtool.dashboard import targets_for  # noqa: E402,F401  (shared with the dashboard)


def review_folder(proj):
    from hwtool.dashboard import review_folder as rf
    return rf(ROOT / "designs" / proj)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    projects = sorted(p.name for p in (ROOT / "designs").iterdir() if p.is_dir()) if a.all else changed_designs(a.base)
    outdir = ROOT / "reviews" / "ci"
    outdir.mkdir(parents=True, exist_ok=True)
    rows, failed = ["# Design review - changed designs", "", "| Design | Errors | Warnings | Waived | Result |",
                    "|---|---|---|---|---|"], False
    for proj in projects:
        res = review_folder(proj)
        if res is None:
            continue
        designs, findings, waived, fab, cfg = res
        (outdir / f"{proj}.md").write_text(to_markdown(designs, findings, fab, waived=waived,
                                                       signoff=cfg.get("signoff")), encoding="utf-8")
        c = Counter(f.severity for f in findings)
        ok = c["error"] == 0
        failed |= not ok
        rows.append(f"| {proj} | {c['error']} | {c['warning']} | {len(waived)} | {'PASS' if ok else 'FAIL'} |")
    if len(rows) == 4:
        rows.append("| (no design folders changed) | | | | PASS |")
    (outdir / "SUMMARY.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print("\n".join(rows))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
