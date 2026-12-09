"""Build docs/RULES.md - the reference of every hwtool review rule - from the check code itself.

Each rule is a Finding(id, severity, title, detail, fix, ...) created in hwtool/. This script reads those calls
with the ast module (nothing is imported or run), so the reference always matches the code.

    python tools/gen_rules_doc.py           # rewrite docs/RULES.md
    python tools/gen_rules_doc.py --check   # exit 1 when docs/RULES.md is out of date (used by the tests)
"""
import ast
import re
import sys
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "RULES.md"
RULE_ID = re.compile(r"^[SPXBA]0\d\d$")
SEV = {"error", "warning", "info"}

GROUPS = [
    ("S", "Schematic (S0xx)", "Connectivity, power, interfaces and part usage, from any schematic or netlist."),
    ("P", "PCB layout (P0xx)", "Fab limits, routing, placement and spacing, from a .kicad_pcb, .PcbDoc or .brd."),
    ("X", "Schematic vs PCB (X0xx)", "Run when a review gets both the schematic and the board."),
    ("B", "BOM and parts (B0xx)", "Part data, sourcing and the parts library."),
    ("A", "Imported Altium reports (A0xx)", "Altium's own DRC / ERC results read from its report files."),
]


def render(node):
    """Text of a string expression; f-string fields and other runtime values become '...'."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "..." for v in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return render(node.left) + render(node.right)
    if isinstance(node, ast.IfExp):
        return render(node.body)
    return "..."


def tidy(text):
    text = re.sub(r"\.\.\.(\s*\.\.\.)+", "...", text).strip()
    return text.replace("|", "/").replace("\n", " ")


def collect():
    rules = {}
    for path in sorted((ROOT / "hwtool").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or len(node.args) < 2:
                continue
            first, second = node.args[0], node.args[1]
            if not (isinstance(first, ast.Constant) and isinstance(first.value, str) and RULE_ID.match(first.value)):
                continue
            r = rules.setdefault(first.value, {"severity": set(), "titles": [], "detail": "", "fix": "",
                                               "files": set()})
            if isinstance(second, ast.Constant) and second.value in SEV:
                r["severity"].add(second.value)
            else:
                r["severity"].add("varies")
            args = list(node.args) + [None] * 5
            title, detail, fix = (tidy(render(a)) if a is not None else "" for a in args[2:5])
            if title and title not in r["titles"]:
                r["titles"].append(title)
            if detail and detail != "..." and len(detail) > len(r["detail"]):
                r["detail"] = detail
            if fix and fix != "..." and len(fix) > len(r["fix"]):
                r["fix"] = fix
            r["files"].add(path.relative_to(ROOT).as_posix())
    return OrderedDict(sorted(rules.items()))


def build():
    rules = collect()
    sev_order = ["error", "warning", "info", "varies"]
    o = ["# hwtool review rules", "",
         "Every automatic check `hwtool review` runs. Severity is the default; some rules raise or lower it depending",
         "on what they find. Accept a finding you have checked with `hwtool waive` (it is recorded in `hwtool.json`).",
         "", "_Generated from the check code by `python tools/gen_rules_doc.py` - do not edit by hand._", ""]
    o += ["| Group | Rules |", "|---|---|"]
    for prefix, name, _ in GROUPS:
        ids = [k for k in rules if k.startswith(prefix)]
        if ids:
            o.append(f"| [{name}](#{re.sub(r'[^a-z0-9 -]', '', name.lower()).replace(' ', '-')}) | {len(ids)} |")
    o.append("")
    for prefix, name, blurb in GROUPS:
        ids = [k for k in rules if k.startswith(prefix)]
        if not ids:
            continue
        o += [f"## {name}", "", blurb, "", "| Rule | Severity | What it catches |", "|---|---|---|"]
        for k in ids:
            r = rules[k]
            sev = "/".join(s for s in sev_order if s in r["severity"])
            o.append(f"| [{k}](#{k.lower()}) | {sev} | {r['titles'][0] if r['titles'] else ''} |")
        o.append("")
        for k in ids:
            r = rules[k]
            o += [f"### {k}", ""]
            if len(r["titles"]) > 1:
                o += ["**Reports:**", ""] + [f"- {t}" for t in r["titles"][:6]] + [""]
            elif r["titles"]:
                o += [f"**Reports:** {r['titles'][0]}", ""]
            if r["detail"]:
                o += [f"**Why it matters:** {r['detail']}", ""]
            if r["fix"]:
                o += [f"**Fix:** {r['fix']}", ""]
            o += ["**Code:** " + ", ".join(f"`{f}`" for f in sorted(r["files"])), ""]
    return "\n".join(o).rstrip() + "\n"


def main():
    text = build()
    if "--check" in sys.argv:
        current = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        if current != text:
            print("docs/RULES.md is out of date: run python tools/gen_rules_doc.py")
            return 1
        print("docs/RULES.md is up to date")
        return 0
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"Wrote {OUT.relative_to(ROOT)} ({len(collect())} rules)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
