"""Requirements, traceability and bring-up test plan for a design folder.

    hwtool reqs init <design>        write designs/<p>/requirements.json (template to fill in)
    hwtool reqs check <design>       validate it against the spec, write traceability.md
    hwtool testplan <design>         write bringup_test_plan.md (power-up checks from the spec + the tests)

Stage 0 of every design: the requirements are written first, with measurable targets, and approved by a person
before the schematic is drawn. Each requirement names the parts that implement it (`implemented_by`), how it is
proven (`verify`: analysis / review / inspection / test), the evidence (a design_notes.md section or a check),
and the bench tests that confirm it on the real board (`tests`). The test plan turns that into a checklist.

requirements.json
-----------------
{
  "project": "bt_speaker", "approved_by": "", "approved_date": "",
  "rails": {"VBAT": "3.0-4.2 V"},                       # optional: expected voltage for rails without one in the name
  "requirements": [
    {"id": "R-01", "category": "audio", "priority": "must",
     "text": "Play music from Android and iPhone over Bluetooth", "target": "A2DP sink, SBC + AAC",
     "implemented_by": ["U1"], "nets": [], "verify": "test", "evidence": "design_notes.md 1. Requirements",
     "tests": ["T-10"], "status": "designed"}],
  "tests": [
    {"id": "T-10", "stage": "functional", "title": "Pair and play from a phone",
     "steps": ["Pair an Android phone", "Play a 1 kHz tone"], "expect": "Clean tone, no dropouts for 10 min",
     "equipment": ["Android phone", "iPhone"]}]
}
status: open (not designed yet) / designed (in the schematic, not yet tested) / met (passed on the board) /
not_met (failed) / waived (agreed with the approver; give "waiver_reason").
"""
from __future__ import annotations

import datetime
import json
from pathlib import Path

from .classify import is_power, voltage
from .gen.spec import natural_key
from .report import display_path

FILE = "requirements.json"
PRIORITIES = ("must", "should", "could")
METHODS = ("analysis", "review", "inspection", "test")
STATUSES = ("open", "designed", "met", "not_met", "waived")
STAGES = ("inspection", "power", "programming", "functional", "rf", "performance", "environmental", "compliance")
CATEGORIES = ("power", "electrical", "audio", "rf", "interface", "firmware", "mechanical", "thermal",
              "regulatory", "usability", "cost", "manufacturing", "other")


def design_paths(target):
    """(folder, spec.json, requirements.json) from a design folder, its spec or its requirements file."""
    p = Path(target)
    folder = p if p.is_dir() else p.parent
    return folder, folder / "spec.json", folder / FILE


def template(project):
    return {
        "project": project, "approved_by": "", "approved_date": "",
        "rails": {},
        "requirements": [
            {"id": "R-01", "category": "power", "priority": "must", "text": "What the product must do (one need)",
             "target": "Measurable target with units, e.g. '3 W into 4 ohm at 1 % THD'", "implemented_by": [],
             "nets": [], "verify": "test", "evidence": "design_notes.md section that proves it", "tests": ["T-01"],
             "status": "open"}],
        "tests": [
            {"id": "T-01", "stage": "functional", "title": "Short test name",
             "steps": ["What to do, step by step"], "expect": "Pass criterion with numbers", "equipment": []}],
    }


def init(target):
    folder, spec_path, req_path = design_paths(target)
    if req_path.exists():
        raise SystemExit(f"{display_path(req_path)} already exists")
    project = folder.name
    if spec_path.exists():
        project = json.loads(spec_path.read_text(encoding="utf-8")).get("project", project)
    folder.mkdir(parents=True, exist_ok=True)
    req_path.write_text(json.dumps(template(project), indent=2) + "\n", encoding="utf-8")
    return req_path


def load(target):
    """(requirements dict, Design or None) for a design folder."""
    folder, spec_path, req_path = design_paths(target)
    if not req_path.exists():
        raise SystemExit(f"No {FILE} in {display_path(folder)}: start with `hwtool reqs init {display_path(folder)}`")
    reqs = json.loads(req_path.read_text(encoding="utf-8"))
    design = None
    if spec_path.exists():
        from .gen.spec import load_spec
        design = load_spec(spec_path)[1]
    return reqs, design


def check(reqs, design=None):
    """Problems as (level, item id, message); level is error / warning / info."""
    out = []
    items = reqs.get("requirements") or []
    tests = {t.get("id"): t for t in reqs.get("tests") or []}
    if not items:
        out.append(("error", "-", "no requirements listed"))
    if not reqs.get("approved_by"):
        out.append(("warning", "-", "not approved: a person fills in approved_by / approved_date before the "
                                    "schematic is final"))
    seen = set()
    covered = set()
    for r in items:
        rid = r.get("id") or "?"
        if rid in seen:
            out.append(("error", rid, "duplicate requirement id"))
        seen.add(rid)
        for key in ("text", "target"):
            if not str(r.get(key, "")).strip():
                out.append(("error", rid, f"missing '{key}'"))
        if r.get("priority", "must") not in PRIORITIES:
            out.append(("warning", rid, f"priority '{r.get('priority')}' is not one of {', '.join(PRIORITIES)}"))
        if r.get("category") and r["category"] not in CATEGORIES:
            out.append(("info", rid, f"category '{r['category']}' is not a standard one ({', '.join(CATEGORIES)})"))
        status = r.get("status", "open")
        if status not in STATUSES:
            out.append(("error", rid, f"status '{status}' is not one of {', '.join(STATUSES)}"))
        method = r.get("verify")
        if method not in METHODS:
            out.append(("error", rid, f"verify must be one of {', '.join(METHODS)} (got '{method}')"))
        rtests = r.get("tests") or []
        for t in rtests:
            if t not in tests:
                out.append(("error", rid, f"test {t} is not defined in tests"))
            covered.add(t)
        if method == "test" and not rtests:
            out.append(("error", rid, "verify is 'test' but no test is linked"))
        if method in ("analysis", "review") and not str(r.get("evidence", "")).strip():
            out.append(("warning", rid, f"verify is '{method}' but no evidence is named"))
        if status in ("designed", "met") and not (r.get("implemented_by") or r.get("nets")) \
                and r.get("category") not in ("firmware", "cost", "regulatory", "usability"):
            out.append(("warning", rid, "status says designed but no part or net implements it"))
        if status == "open" and r.get("priority", "must") == "must":
            out.append(("warning", rid, "must-have requirement is still open (not in the design)"))
        if status == "not_met":
            level = "error" if r.get("priority", "must") == "must" else "warning"
            out.append((level, rid, "requirement not met"))
        if status == "waived" and not r.get("waiver_reason"):
            out.append(("error", rid, "waived without a waiver_reason"))
        if design is not None:
            missing = [x for x in r.get("implemented_by") or [] if x not in design.components]
            if missing:
                out.append(("error", rid, f"parts not in the spec: {', '.join(missing)}"))
            missing = [n for n in r.get("nets") or [] if n not in design.nets]
            if missing:
                out.append(("error", rid, f"nets not in the spec: {', '.join(missing)}"))
    for tid, t in tests.items():
        if tid not in covered:
            out.append(("info", tid, "test is not linked to any requirement"))
        if not t.get("steps") or not str(t.get("expect", "")).strip():
            out.append(("warning", tid, "test needs steps and a pass criterion (expect)"))
        if t.get("stage") and t["stage"] not in STAGES:
            out.append(("info", tid, f"stage '{t['stage']}' is not a standard one ({', '.join(STAGES)})"))
    return out


def summary(reqs):
    items = reqs.get("requirements") or []
    n = {s: sum(1 for r in items if r.get("status", "open") == s) for s in STATUSES}
    return {"total": len(items), **n}


def _cell(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def trace_markdown(reqs, problems, req_path=None):
    s = summary(reqs)
    tests = {t.get("id"): t for t in reqs.get("tests") or []}
    errs = sum(1 for p in problems if p[0] == "error")
    o = [f"# Requirements traceability: {reqs.get('project', '')}", "",
         f"_Generated {datetime.date.today()} by hwtool from {display_path(req_path) if req_path else FILE}_", "",
         f"**Approved by:** {reqs.get('approved_by') or 'NOT APPROVED'}"
         f"{'  ' + reqs['approved_date'] if reqs.get('approved_date') else ''}", "",
         "| Requirements | Met on board | Designed (not yet tested) | Open | Not met | Waived | File problems |",
         "|---|---|---|---|---|---|---|",
         f"| {s['total']} | {s['met']} | {s['designed']} | {s['open']} | {s['not_met']} | {s['waived']} | {errs} |", "",
         "## Matrix", "",
         "Each requirement, the parts that implement it, how it is proven, and the bench test that confirms it.", "",
         "| ID | Pri | Requirement | Target | Implemented by | Proven by | Evidence | Bench test | Status |",
         "|---|---|---|---|---|---|---|---|---|"]
    for r in reqs.get("requirements") or []:
        impl = ", ".join((r.get("implemented_by") or []) + (r.get("nets") or [])) or "-"
        tl = ", ".join(f"{t} {tests[t].get('title', '')}".strip() if t in tests else t for t in r.get("tests") or [])
        o.append(f"| {_cell(r.get('id', ''))} | {_cell(r.get('priority', 'must'))} | {_cell(r.get('text', ''))} | "
                 f"{_cell(r.get('target', ''))} | {_cell(impl)} | {_cell(r.get('verify', ''))} | "
                 f"{_cell(r.get('evidence', '') or '-')} | {_cell(tl or '-')} | **{_cell(r.get('status', 'open'))}** |")
    o.append("")
    if problems:
        o += ["## Problems in the requirements file", "", "| Level | Item | Problem |", "|---|---|---|"]
        o += [f"| {lv} | {_cell(i)} | {_cell(m)} |" for lv, i, m in problems]
        o.append("")
    o += ["Status: open = not in the design yet; designed = in the schematic, not yet tested; met = passed on the "
          "board; not_met = failed; waived = agreed with the approver."]
    return "\n".join(o) + "\n"


# ---------------------------------------------------------------- bring-up test plan

def _rails(design, reqs):
    """[(net, expected text, sources, test points)] for every power net, highest voltage first."""
    given = {k: str(v) for k, v in (reqs.get("rails") or {}).items()} if reqs else {}
    rails = []
    for net, nodes in design.nets.items():
        if not (is_power(net) or net in given) or len(nodes) < 2:
            continue
        v = voltage(net)
        exp = given.get(net) or (f"{v:g} V ±5 %" if v is not None else "see design notes")
        sources = sorted({ref for ref, num in nodes
                          if (design.components[ref].pins.get(num) is not None
                              and design.components[ref].pins[num].type == "power_out")}, key=natural_key)
        tps = sorted({ref for ref, _n in nodes if ref.upper().startswith("TP")}, key=natural_key)
        rails.append((net, exp, sources, tps, v))
    rails.sort(key=lambda r: (-(r[4] or 0), r[0]))
    return [r[:4] for r in rails]


def _polarized(design):
    out = []
    for ref, c in sorted(design.components.items(), key=lambda kv: natural_key(kv[0])):
        p = ref.rstrip("0123456789").upper()
        txt = f"{c.value} {c.footprint}".lower()
        if p in ("U", "IC", "D", "LED", "Q", "BT") or ("cp_" in txt or "tantal" in txt or "elec" in txt):
            out.append(ref)
    return out


def _supply_limit(design):
    total = 0.0
    for c in design.components.values():
        try:
            total += float(c.props.get("load_ma", 0) or 0)
        except ValueError:
            pass
    return total


def testplan_markdown(design, reqs=None, spec=None):
    spec = spec or {}
    name = (reqs or {}).get("project") or spec.get("project") or design.name
    rails = _rails(design, reqs)
    load = _supply_limit(design)
    tests = (reqs or {}).get("tests") or []
    o = [f"# Bring-up and test plan: {name}", "",
         f"_Generated {datetime.date.today()} by hwtool from the spec"
         f"{' and requirements.json' if reqs else ''}. Rev {spec.get('rev', '-')}._", "",
         "Work top to bottom. Do not go to the next stage until every check in the current stage passes. Write "
         "the measured value in the table; tick Pass only when it is inside the expected range.", "",
         "Board serial: ________  Tested by: ________  Date: ________", ""]

    o += ["## Stage 1 - Inspection (no power)", "",
          "| # | Check | Expected | Measured | Pass |", "|---|---|---|---|---|",
          "| 1.1 | Visual: solder bridges, missing or tombstoned parts, flux | none found | | [ ] |"]
    pol = _polarized(design)
    if pol:
        o.append(f"| 1.2 | Orientation of polarized parts: {', '.join(pol)} | pin 1 / cathode / polarity as the "
                 "assembly drawing | | [ ] |")
    for i, (net, _exp, _s, tps) in enumerate(rails, 3):
        at = f" (at {', '.join(tps)})" if tps else ""
        o.append(f"| 1.{i} | Resistance {net} to GND{at}, meter on ohms, both polarities | not a short "
                 "(> 100 ohm; caps charge up) | | [ ] |")
    o.append("")

    o += ["## Stage 2 - First power-up", "",
          "Use a bench supply with the current limit set low"
          + (f" (about {max(50, round(load * 0.3, -1)):.0f} mA first; the design's total listed load is "
             f"{load:.0f} mA)" if load else " (50-100 mA first)")
          + ". Watch the current while turning on: if it jumps to the limit, switch off and look for a short or a "
            "reversed part. Then feel or thermal-image every IC for 30 s.", "",
          "| # | Rail | Made by | Measure at | Expected | Measured | Pass |", "|---|---|---|---|---|---|---|"]
    for i, (net, exp, src, tps) in enumerate(rails, 1):
        o.append(f"| 2.{i} | {net} | {', '.join(src) or 'input / switch'} | {', '.join(tps) or 'a pin on the net'} | "
                 f"{exp} | | [ ] |")
    o += [f"| 2.{len(rails) + 1} | Idle current from the supply | | supply display | from design notes power "
          "budget | | [ ] |",
          f"| 2.{len(rails) + 2} | No part hot to the touch after 30 s | | | < 50 °C | | [ ] |", ""]

    debug = [r for r, c in sorted(design.components.items(), key=lambda kv: natural_key(kv[0]))
             if any(k in (c.props.get("block", "") + " " + c.value + " " + c.description).lower()
                    for k in ("debug", "prog", "swd", "jtag", "uart"))
             and r.upper().startswith(("J", "P", "CN"))]
    o += ["## Stage 3 - Programming and debug", "",
          "| # | Check | Expected | Result | Pass |", "|---|---|---|---|---|",
          f"| 3.1 | Connect the programmer to {', '.join(debug) or 'the debug connector'} and read the chip ID | "
          "chip detected | | [ ] |",
          "| 3.2 | Flash a test firmware (LED blink + serial log) | LED blinks, log prints | | [ ] |",
          "| 3.3 | Reset and boot buttons work | resets / enters bootloader | | [ ] |", ""]

    by_stage = {}
    for t in tests:
        by_stage.setdefault(t.get("stage", "functional"), []).append(t)
    links = {}
    for r in (reqs or {}).get("requirements") or []:
        for t in r.get("tests") or []:
            links.setdefault(t, []).append(r.get("id", ""))
    n = 4
    for stage in [s for s in STAGES if s in by_stage and s not in ("inspection",)] + \
            [s for s in by_stage if s not in STAGES]:
        o += [f"## Stage {n} - {stage.capitalize()} tests", ""]
        for t in by_stage[stage]:
            reqs_for = ", ".join(links.get(t.get("id"), [])) or "-"
            o += [f"### {t.get('id', '')} {t.get('title', '')}", "",
                  f"Proves: {reqs_for}"
                  + (f". Equipment: {', '.join(t['equipment'])}" if t.get("equipment") else ""), ""]
            o += [f"{i}. {s}" for i, s in enumerate(t.get("steps") or [], 1)]
            o += ["", f"**Pass when:** {t.get('expect', '')}", "", "Result: ________  Pass [ ]  Fail [ ]", ""]
        n += 1
    if reqs and reqs.get("requirements"):
        o += [f"## Stage {n} - Requirement sign-off", "",
              "Set each requirement's status in requirements.json from these results (met / not_met), then run "
              "`hwtool reqs check`.", "",
              "| Requirement | Target | Tests | Result |", "|---|---|---|---|"]
        for r in reqs["requirements"]:
            o.append(f"| {_cell(r.get('id', ''))} {_cell(r.get('text', ''))} | {_cell(r.get('target', ''))} | "
                     f"{_cell(', '.join(r.get('tests') or []) or r.get('verify', ''))} | met [ ] / not met [ ] |")
        o.append("")
    if not tests:
        o += ["_No functional tests yet: add them to requirements.json (`tests`) and link each to the requirements "
              "it proves._", ""]
    return "\n".join(o)
