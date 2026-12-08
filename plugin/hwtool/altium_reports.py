"""Import Altium's own check results into the hwtool review (A001 DRC, A002 ERC).

Altium runs ERC/DRC only inside Altium Designer, so the engineer saves the reports there and hwtool reads them:
* DRC: Tools > Design Rule Check > Run (creates "Design Rule Check - <board>.html"; keep it next to the design)
* ERC: Project > Validate PCB Project, then in the Messages panel right-click > Export / Copy (save as .txt or
  .csv next to the design), or the project's ERC report file.
Reports are found automatically in the reviewed folders, or passed with `hwtool review ... --report <file>`.
The parser is tolerant (HTML tables or plain text); unknown layouts simply yield no findings.
"""
from __future__ import annotations

import html
import re
from collections import OrderedDict
from pathlib import Path

from .checks import Finding

DRC_HINT = re.compile(r"Design Rule Verification|Rule Violations|Design Rule Check", re.I)
ERC_LINE = re.compile(r"\[(Fatal Error|Error|Warning)\]\s*[,;\t ]*(.*)", re.I)
RULE_LINE = re.compile(r"^(.*?(?:Constraint|Clearance|Width|Hole|Short-Circuit|Un-Routed|UnRouted|Antennae|Silk|"
                       r"Mask|Height|Via|Acute|Differential|Length|Matched|Room|Courtyard|Net)[^\n]*?)\s+(\d+)\s*$",
                       re.I)
WARN_RULES = re.compile(r"silk|antenna|height|acute|room", re.I)


def _text(path):
    raw = Path(path).read_text(encoding="utf-8", errors="replace")
    if "<" in raw and re.search(r"<(td|tr|table|html)", raw, re.I):
        raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
        raw = re.sub(r"(?i)</(tr|p|div|h\d|li)>|<br\s*/?>", "\n", raw)
        raw = re.sub(r"(?i)</t[dh]>", "\t", raw)
        raw = html.unescape(re.sub(r"<[^>]+>", "", raw))
    return [re.sub(r"[ \t]+", " ", ln).strip() for ln in raw.splitlines() if ln.strip()]


def parse(path):
    lines = _text(path)
    name = Path(path).name
    out = []
    joined = "\n".join(lines[:200])
    if DRC_HINT.search(joined):
        rules = OrderedDict()
        for ln in lines:
            m = RULE_LINE.match(ln)
            if m and int(m.group(2)) > 0 and not re.match(r"(?i)^(total|violations detected|rule violations)", ln):
                rules[m.group(1).strip()] = int(m.group(2))
        for rule, n in rules.items():
            examples = [ln for ln in lines if ln.lower().startswith(rule.split("(")[0].strip().lower() + ":")][:3]
            out.append(Finding("A001", "warning" if WARN_RULES.search(rule) else "error",
                               f"Altium DRC: {rule} ({n} violation{'s' if n != 1 else ''})",
                               (" | ".join(examples) or f"Reported in {name}.") + " (from Altium's DRC report)",
                               "Fix in Altium (double-click the violation in the Messages panel to zoom to it), or "
                               "relax the rule only if the fab and the design really allow it.", source=name))
    groups = OrderedDict()
    for ln in lines:
        m = ERC_LINE.search(ln)
        if not m:
            continue
        sev = "error" if "error" in m.group(1).lower() else "warning"
        msg = re.sub(r"^\S+\.(SchDoc|PcbDoc|PrjPcb)\s*", "", m.group(2), flags=re.I)
        msg = re.sub(r"^(Compiler|Messages)\s*", "", msg, flags=re.I).strip(" ,;\t")
        kind = re.sub(r"(#\s*)+", "# ", re.sub(r"\S*\d\S*", "#", msg)).strip()[:80]  # same message type
        g = groups.setdefault((sev, kind), [])
        g.append(msg)
    for (sev, _k), msgs in groups.items():
        out.append(Finding("A002", sev, f"Altium ERC: {msgs[0][:90]}" + (f" (+{len(msgs) - 1} similar)" if len(msgs) > 1 else ""),
                           "; ".join(msgs[:8]) + f" (from {name})",
                           "Fix the connection in the schematic, or set the ERC matrix / add a No-ERC marker only "
                           "when the condition is intentional.", source=name))
    return out


def find(inputs):
    """Report files in the reviewed folders (and next to reviewed files)."""
    seen, out = set(), []
    for raw in inputs:
        p = Path(raw)
        folder = p if p.is_dir() else p.parent
        for f in list(folder.glob("*")) + list(folder.glob("*/*")):
            if not f.is_file() or f.suffix.lower() not in (".html", ".htm", ".txt", ".csv", ".rep", ".drc", ".erc"):
                continue
            if f.resolve() in seen or f.stat().st_size > 20_000_000:
                continue
            head = f.read_text(encoding="utf-8", errors="replace")[:20000]
            if DRC_HINT.search(head) or ERC_LINE.search(head):
                seen.add(f.resolve())
                out.append(f)
    return out
