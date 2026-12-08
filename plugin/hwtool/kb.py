"""Team knowledge base: sourced design rules (knowledge/*.md) that agents read before designing and reviewing.

Each file starts with a header comment holding JSON:
    <!-- kb {"topic": "...", "applies_to": "<regex on part value/MPN/description/footprint>",
             "kind": ["schematic", "layout"], "sources": [{"id": "...", "title": "...", "url": "...",
             "retrieved": "YYYY-MM-DD", "verified": true}]} -->
and rules as bullet lines:  - [S] rule text (src: <source id> § section)   ([S] schematic, [L] layout, [P] process)
A rule that is not backed by a fetched source says "(unverified)" in its text. `hwtool kb lint` enforces this.

    hwtool kb list                      topics and rule counts
    hwtool kb for <spec|design>         the rules that apply to a design (by its parts)
    hwtool kb show <topic file>         one topic
    hwtool kb lint                      every rule has a known source; unverified rules are marked
"""
from __future__ import annotations

import datetime
import json
import os
import re
from pathlib import Path

HEADER = re.compile(r"<!--\s*kb\s*(\{.*?\})\s*-->", re.S)
RULE = re.compile(r"^-\s*\[([SLP])\]\s*(.+)$")
SRC = re.compile(r"\(src:\s*([A-Za-z0-9_.\-]+)")


def kb_dir():
    if os.environ.get("HWTOOL_KB"):
        return Path(os.environ["HWTOOL_KB"])
    local = Path.cwd() / "knowledge"
    return local if local.is_dir() else Path(__file__).resolve().parents[1] / "knowledge"


class Topic:
    def __init__(self, path):
        self.path = Path(path)
        text = self.path.read_text(encoding="utf-8")
        m = HEADER.search(text)
        self.meta = json.loads(m.group(1)) if m else {}
        self.title = self.meta.get("topic", self.path.stem)
        self.sources = {s["id"]: s for s in self.meta.get("sources", []) if s.get("id")}
        self.rules = []
        section = ""
        for line in text.splitlines():
            if line.startswith("## "):
                section = line[3:].strip()
            m = RULE.match(line.strip())
            if m:
                src = SRC.search(m.group(2))
                self.rules.append({"kind": m.group(1), "text": m.group(2).strip(), "section": section,
                                   "source": src.group(1) if src else None,
                                   "unverified": "(unverified)" in m.group(2).lower()})

    def applies(self, text):
        pat = self.meta.get("applies_to")
        return bool(pat) and re.search(pat, text, re.I) is not None


def load_all(folder=None):
    folder = Path(folder) if folder else kb_dir()
    return [Topic(p) for p in sorted(folder.glob("*.md"))] if folder.is_dir() else []


def lint(folder=None):
    """[(file, problem)] - empty when every rule is traceable."""
    out = []
    for t in load_all(folder):
        if not t.meta:
            out.append((t.path.name, "missing <!-- kb {...} --> header"))
            continue
        for s in t.sources.values():
            for k in ("title", "url", "retrieved"):
                if not s.get(k):
                    out.append((t.path.name, f"source {s['id']}: missing {k}"))
        for r in t.rules:
            if not r["source"]:
                out.append((t.path.name, f"rule without (src: ...): {r['text'][:70]}"))
                continue
            src = t.sources.get(r["source"])
            if src is None and not r["source"].startswith("lesson-"):
                out.append((t.path.name, f"unknown source id {r['source']}: {r['text'][:60]}"))
            elif src is not None and not src.get("verified") and not r["unverified"]:
                out.append((t.path.name, f"source {r['source']} is not verified, so the rule must say "
                                         f"(unverified): {r['text'][:60]}"))
    return out


def for_design(d, folder=None):
    """[(topic, [rules])] relevant to a design: topics whose applies_to matches a part, plus matching lessons."""
    texts = [f"{c.value} {c.mpn} {c.description} {c.footprint} {r}" for r, c in d.components.items()]
    nets = " ".join(d.nets)
    blob = "\n".join(texts) + "\n" + nets
    out = []
    for t in load_all(folder):
        if t.path.stem == "lessons":
            rules = [r for r in t.rules if _lesson_matches(r["text"], blob)]
            if rules:
                out.append((t, rules))
        elif t.applies(blob):
            out.append((t, t.rules))
    return out


def _lesson_matches(text, blob):
    m = re.search(r"keywords:\s*([^)\]]+)", text, re.I)
    if not m:
        return False
    keys = [k.strip() for k in re.split(r"[,;]", m.group(1)) if k.strip()]
    return any(re.search(re.escape(k), blob, re.I) for k in keys)


def to_text(items, kinds=("S", "L", "P")):
    lines = []
    for t, rules in items:
        lines.append(f"## {t.title}   ({t.path.name})")
        for r in rules:
            if r["kind"] in kinds:
                src = t.sources.get(r["source"] or "", {})
                where = f" -> {src.get('url', '')}" if src.get("url") else ""
                lines.append(f"- [{r['kind']}] {r['text']}{where}")
        lines.append("")
    return "\n".join(lines) or "No knowledge-base topics apply to this design yet."


def add_lesson(title, board, symptom, cause, fix, keywords, rule=None, folder=None):
    """Append a lesson to knowledge/lessons.md; returns its source id."""
    folder = Path(folder) if folder else kb_dir()
    path = folder / "lessons.md"
    if not path.exists():
        path.write_text('<!-- kb {"topic": "Lessons learned (team)", "applies_to": ".*", "kind": ["process"], '
                        '"sources": []} -->\n# Lessons learned\n\n## Lessons\n', encoding="utf-8")
    text = path.read_text(encoding="utf-8")
    n = len(re.findall(r"\(src: lesson-", text)) + 1
    sid = f"lesson-{datetime.date.today().isoformat()}-{n}"
    entry = (f"- [P] {title}. Seen on {board}: {symptom}. Cause: {cause}. Fix / rule: {fix}."
             f"{' Check: ' + rule + '.' if rule else ''} (keywords: {', '.join(keywords)}) (src: {sid})\n")
    path.write_text(text.rstrip("\n") + "\n" + entry, encoding="utf-8")
    return sid
