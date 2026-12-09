import datetime
import json
from collections import Counter
from dataclasses import asdict

LABEL = {"error": "ERROR", "warning": "WARNING", "info": "INFO"}


def display_path(path):
    """Path for reports: relative to the current folder when inside it, else just the file name.

    Keeps user names, company folders and drive layouts out of reports that get committed or shared."""
    import os
    from pathlib import Path
    if not path:
        return path
    try:
        p = Path(str(path)).resolve()
        rel = os.path.relpath(p, Path.cwd())
    except (ValueError, OSError):
        return Path(str(path)).name
    return Path(str(path)).name if rel.startswith("..") else Path(rel).as_posix()

MANUAL_CHECKLIST = """\
## Manual review checklist (not machine-checkable - the reviewer agent covers these)
- Pin numbers / pin functions of every IC match the datasheet (and the footprint pad numbering)
- Footprints match the exact package & MPN (SOT-23 pinout variants, QFN exposed pad, connector mating side)
- Voltage levels between ICs are compatible (3.3 V vs 5 V I/O, level shifters where needed)
- Absolute-max ratings: capacitor voltage rating (>= 1.5-2x rail; MLCC DC-bias derating), resistor power, diode current
- Power budget: regulator dissipation (Vin-Vout) x I, thermal pad, current rating of connectors/fuses
- Reverse-polarity, over-voltage and inrush protection on the power input
- Programming / debug access (SWD/JTAG/UART + BOOT/RESET), test points on rails and key signals
- Strapping pins at correct levels during boot (ESP32 GPIO0/2/12/15, STM32 BOOT0, etc.)
- Analog: ADC reference filtering, separate AGND return, anti-alias RC
- RF: antenna keep-out (no copper under module antenna), 50 ohm feed, matching network
- Layout: return paths over solid GND, no splits under high-speed signals, thermal vias, creepage/clearance for HV
"""


def to_markdown(designs, findings, fab, title=None, waived=None, signoff=None):
    c = Counter(f.severity for f in findings)
    name = title or " + ".join(d.name for d in designs)
    from . import __version__
    o = [f"# Hardware Design Review - {name}", "",
         f"_Generated {datetime.datetime.now():%Y-%m-%d %H:%M} by hwtool {__version__} | fab profile: "
         f"`{fab['name']}`_", ""]
    if signoff:
        o += [f"**Sign-off:** {signoff.get('status', '?')} by {signoff.get('reviewed_by', '?')} "
              f"on {signoff.get('date', '?')}" + (" - **stale: new errors since sign-off**" if c["error"] else ""), ""]
    o += [

         "| Source | Format | Contents |", "|---|---|---|"]
    for d in designs:
        o.append(f"| `{display_path(d.source)}` | {d.fmt} | {d.summary()} |")
    verdict = "NOT READY - fix errors first" if c["error"] else (
        "Review warnings before release" if c["warning"] else "No automated issues found")
    nw = len(waived or [])
    o += ["", "## Summary", "", "| Errors | Warnings | Info | Waived | Verdict |", "|---|---|---|---|---|",
          f"| {c['error']} | {c['warning']} | {c['info']} | {nw} | **{verdict}** |", ""]
    if findings:
        o += ["## Findings", "", "| # | Severity | Rule | Issue | Where |", "|---|---|---|---|---|"]
        for i, f in enumerate(findings, 1):
            where = ", ".join((f.refs or [])[:6] + (f.nets or [])[:3]) or "-"
            o.append(f"| {i} | {LABEL[f.severity]} | {f.id} | {f.title.replace('|', '/')} | {where.replace('|', '/')} |")
        o += ["", "## Details and fixes", ""]
        for i, f in enumerate(findings, 1):
            o.append(f"### {i}. [{LABEL[f.severity]}] {f.id} - {f.title}")
            if f.refs:
                o.append(f"- **Parts:** {', '.join(f.refs[:30])}")
            if f.nets:
                o.append(f"- **Nets:** {', '.join(f.nets[:30])}")
            if len(designs) > 1 and f.source:
                o.append(f"- **Source:** {display_path(f.source)}")
            o.append(f"- **Problem:** {f.detail}")
            o.append(f"- **Fix:** {f.fix}")
            o.append("")
    if waived:
        o += ["## Waived findings (accepted with a reason - not counted above)", "",
              "| Rule | Issue | Where | Reason | Approved by | Date |", "|---|---|---|---|---|---|"]
        for f, w in waived:
            where = ", ".join((f.refs or [])[:4] + (f.nets or [])[:3]) or "-"
            o.append(f"| {f.id} | {f.title.replace('|', '/')} | {where.replace('|', '/')} | "
                     f"{str(w.get('reason', '')).replace('|', '/')} | {w.get('approved_by', '')} | {w.get('date', '')} |")
        o.append("")
    try:
        from . import kb
        topics = {}
        for d in designs:
            for t, rules in kb.for_design(d):
                topics[t.path.name] = (t, len(rules))
        if topics:
            o += ["## Team knowledge that applies (read before signing off)", ""]
            o += [f"- `knowledge/{name}`: {t.title} ({n} rules)" for name, (t, n) in sorted(topics.items())]
            o.append("")
    except Exception:  # noqa: BLE001 - the report must never fail because of the knowledge base
        pass
    o.append(MANUAL_CHECKLIST)
    return "\n".join(o)


def to_json(designs, findings, fab, waived=None, signoff=None):
    fab = dict(fab)
    if fab.get("source") and fab["source"] != "built-in":
        fab["source"] = display_path(fab["source"])
    return json.dumps({"fab": fab, "sources": [{"source": display_path(d.source), "format": d.fmt,
                                                "summary": d.summary()}
                                               for d in designs],
                       "findings": [asdict(f) for f in findings],
                       "waived": [dict(asdict(f), waiver=w) for f, w in (waived or [])],
                       "signoff": signoff}, indent=2)
