"""Run KiCad's own checks (ERC on schematics, DRC + schematic parity on boards) through kicad-cli.

hwtool's review finds design problems; this proves the files are valid KiCad documents that KiCad itself accepts.
"""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from .parsers.kicad import find_kicad_cli

INSTALL_HINT = ("kicad-cli was not found. Install KiCad 8 or 9 (https://www.kicad.org/download/) - on Windows the "
                "default C:\\Program Files\\KiCad\\<version>\\bin is found automatically - then run hwtool verify "
                "again.")


def _roots(paths):
    """Root .kicad_sch files (not sub-sheets) and .kicad_pcb files under the given paths."""
    sch, pcb = [], []
    for raw in paths:
        p = Path(raw)
        files = sorted(p.rglob("*")) if p.is_dir() else [p]
        files = [f for f in files if "-backups" not in str(f)]
        s = [f for f in files if f.suffix == ".kicad_sch"]
        subs = {(f.parent / m).resolve() for f in s
                for m in re.findall(r'"Sheetfile"\s+"([^"]+)"', f.read_text(encoding="utf-8", errors="replace"))}
        sch += [f for f in s if f.resolve() not in subs]
        pcb += [f for f in files if f.suffix == ".kicad_pcb"]
    return sch, pcb


def _items(report):
    out = []
    for sheet in report.get("sheets", []):
        out += [(v.get("severity", "?"), v.get("type", "?"), v.get("description", ""), sheet.get("path", "/"))
                for v in sheet.get("violations", [])]
    for key in ("violations", "unconnected_items", "schematic_parity"):
        out += [(v.get("severity", "error"), v.get("type", key), v.get("description", ""), key)
                for v in report.get(key, [])]
    return out


def run(paths, cli=None):
    """-> list of (file, kind, [(severity, type, description, where)]) ; raises FileNotFoundError without KiCad."""
    cli = cli or find_kicad_cli()
    if not cli:
        raise FileNotFoundError(INSTALL_HINT)
    sch, pcb = _roots(paths)
    results = []
    with tempfile.TemporaryDirectory() as td:
        for f in sch + pcb:
            out = Path(td) / (f.stem + ".json")
            if f.suffix == ".kicad_sch":
                cmd, kind = [cli, "sch", "erc", "--format", "json", "--severity-all", "-o", str(out), str(f)], "ERC"
            else:
                cmd, kind = [cli, "pcb", "drc", "--format", "json", "--severity-all", "--schematic-parity", "-o",
                             str(out), str(f)], "DRC"
            r = subprocess.run(cmd, capture_output=True, text=True)
            if not out.exists():
                results.append((f, kind, [("error", "kicad_cli_failed", (r.stderr or r.stdout).strip()[:500], "")]))
                continue
            results.append((f, kind, _items(json.loads(out.read_text(encoding="utf-8")))))
    return results


def to_markdown(results):
    o = ["# KiCad verification (ERC / DRC)", ""]
    for f, kind, items in results:
        c = Counter(s for s, *_ in items)
        o += [f"## {kind}: `{f}`", "", f"{c.get('error', 0)} error(s), {c.get('warning', 0)} warning(s)", ""]
        by_type = Counter((s, t) for s, t, *_ in items)
        if by_type:
            o += ["| Severity | Type | Count | Example |", "|---|---|---|---|"]
            for (s, t), n in by_type.most_common():
                ex = next(d for s2, t2, d, _ in items if (s2, t2) == (s, t))
                o.append(f"| {s} | {t} | {n} | {ex.replace('|', '/')[:120]} |")
            o.append("")
    return "\n".join(o)
