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


# ---- baseline: report only findings that are new compared with an earlier review --------------------------------

def finding_key(f):
    """Identity of a finding across two reviews: rule + parts + nets (titles carry counts, so they are not used)."""
    g = f if isinstance(f, dict) else asdict(f)
    return (g["id"], tuple(sorted(g.get("refs") or [])), tuple(sorted(g.get("nets") or [])))


def split_baseline(findings, baseline_json):
    """-> (new findings, number already in the baseline). baseline_json: text of an earlier `hwtool review --json`."""
    try:
        old = {finding_key(f) for f in json.loads(baseline_json).get("findings", [])}
    except (ValueError, AttributeError):
        old = set()
    new = [f for f in findings if finding_key(f) not in old]
    return new, len(findings) - len(new)


# ---- GitHub Actions annotations ----------------------------------------------------------------------------------

def _gh_escape(text, prop=False):
    text = str(text).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return text.replace(":", "%3A").replace(",", "%2C") if prop else text


def to_github_annotations(designs, findings, include_info=False):
    """Workflow commands that show each finding on its design file in the run and the pull request's Files tab."""
    paths = {d.name: display_path(d.source) for d in designs}
    level = {"error": "error", "warning": "warning", "info": "notice"}
    out = []
    for f in findings:
        if f.severity == "info" and not include_info:
            continue
        props = [f"title={_gh_escape(f'{f.id} {f.title}', True)}"]
        path = paths.get(f.source) or (display_path(designs[0].source) if len(designs) == 1 else "")
        if path:
            props.insert(0, f"file={_gh_escape(path, True)}")
        where = ", ".join((f.refs or [])[:8] + (f.nets or [])[:4])
        msg = f"{f.detail}\nFix: {f.fix}" + (f"\nWhere: {where}" if where else "")
        out.append(f"::{level.get(f.severity, 'warning')} {','.join(props)}::{_gh_escape(msg)}")
    return "\n".join(out)


# ---- HTML report: one self-contained file, filter by severity / rule / text --------------------------------------

def to_html(designs, findings, fab, waived=None, signoff=None, title=None):
    import html
    from . import __version__
    e = html.escape
    c = Counter(f.severity for f in findings)
    name = title or " + ".join(d.name for d in designs)
    verdict = "NOT READY - fix errors first" if c["error"] else (
        "Review warnings before release" if c["warning"] else "No automated issues found")
    rows = []
    for i, f in enumerate(findings, 1):
        where = ", ".join((f.refs or [])[:12] + (f.nets or [])[:6])
        rows.append(
            f'<tr class="f {e(f.severity)}" data-rule="{e(f.id)}"><td>{i}</td><td><span class="sev {e(f.severity)}">'
            f'{e(LABEL.get(f.severity, f.severity))}</span></td><td><a href="https://github.com/meetbhatt2113/'
            f'embedded-hw-design-agent/blob/main/docs/RULES.md#{e(f.id.lower())}" target="_blank">{e(f.id)}</a></td>'
            f'<td><details><summary>{e(f.title)}</summary><p><b>Problem:</b> {e(f.detail)}</p>'
            f'<p><b>Fix:</b> {e(f.fix)}</p></details></td><td>{e(where)}</td></tr>')
    srcs = "".join(f"<tr><td><code>{e(display_path(d.source))}</code></td><td>{e(d.fmt)}</td><td>{e(d.summary())}</td></tr>"
                   for d in designs)
    wv = "".join(f"<tr><td>{e(f.id)}</td><td>{e(f.title)}</td><td>{e(str(w.get('reason', '')))}</td>"
                 f"<td>{e(str(w.get('by', '')))}</td></tr>" for f, w in (waived or []))
    so = (f"<p><b>Sign-off:</b> {e(str(signoff.get('status', '?')))} by {e(str(signoff.get('reviewed_by', '?')))} on "
          f"{e(str(signoff.get('date', '?')))}</p>") if signoff else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Design review - {e(name)}</title>
<style>
:root{{--bg:#fff;--fg:#1d2330;--mut:#5d6675;--line:#e3e6eb;--err:#c62828;--warn:#b26a00;--info:#2f6db3}}
@media (prefers-color-scheme:dark){{:root{{--bg:#15181d;--fg:#e6e8eb;--mut:#9aa3ad;--line:#2b3038;--err:#ef6b6b;
--warn:#f0a842;--info:#6ea8ef}}}}
body{{font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--fg);
margin:0 auto;max-width:1200px;padding:24px}}
h1{{font-size:24px;margin:0 0 4px}} .meta{{color:var(--mut);font-size:13px;margin-bottom:20px}}
.cards{{display:flex;gap:12px;flex-wrap:wrap;margin:16px 0}}
.card{{border:1px solid var(--line);border-radius:8px;padding:10px 16px;min-width:110px}}
.card b{{display:block;font-size:26px}} .card.error b{{color:var(--err)}} .card.warning b{{color:var(--warn)}}
.card.info b{{color:var(--info)}} .verdict{{font-weight:600}}
.bar{{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:16px 0}}
.bar button{{border:1px solid var(--line);background:transparent;color:var(--fg);border-radius:6px;padding:4px 12px;
cursor:pointer}} .bar button.on{{background:var(--fg);color:var(--bg)}}
.bar input{{flex:1;min-width:200px;padding:5px 10px;border:1px solid var(--line);border-radius:6px;
background:transparent;color:var(--fg)}}
table{{border-collapse:collapse;width:100%}} th,td{{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line);
vertical-align:top}} th{{font-size:12px;text-transform:uppercase;color:var(--mut)}}
.sev{{font-size:12px;font-weight:700}} .sev.error{{color:var(--err)}} .sev.warning{{color:var(--warn)}}
.sev.info{{color:var(--info)}} summary{{cursor:pointer}} details p{{margin:6px 0;color:var(--mut)}}
a{{color:var(--info)}} h2{{font-size:17px;margin-top:28px}} code{{font-size:13px}}
</style></head><body>
<h1>Hardware design review - {e(name)}</h1>
<div class="meta">Generated by hwtool {e(__version__)} | fab profile <code>{e(str(fab.get('name', '')))}</code></div>
{so}
<div class="cards"><div class="card error"><b>{c['error']}</b>errors</div><div class="card warning"><b>{c['warning']}</b>
warnings</div><div class="card info"><b>{c['info']}</b>info</div><div class="card"><b>{len(waived or [])}</b>waived</div>
<div class="card"><span class="verdict">{e(verdict)}</span></div></div>
<h2>Findings</h2>
<div class="bar"><button class="on" data-s="all">All</button><button data-s="error">Errors</button>
<button data-s="warning">Warnings</button><button data-s="info">Info</button>
<input id="q" placeholder="Filter by rule, part, net or text"></div>
<table><thead><tr><th>#</th><th>Severity</th><th>Rule</th><th>Issue (click for problem and fix)</th><th>Where</th></tr>
</thead><tbody>{''.join(rows) or '<tr><td colspan="5">No findings.</td></tr>'}</tbody></table>
<h2>Sources</h2><table><thead><tr><th>File</th><th>Format</th><th>Contents</th></tr></thead><tbody>{srcs}</tbody></table>
{f'<h2>Waived findings</h2><table><thead><tr><th>Rule</th><th>Issue</th><th>Reason</th><th>By</th></tr></thead><tbody>{wv}</tbody></table>' if wv else ''}
<script>
let sev="all";const rows=[...document.querySelectorAll("tr.f")],q=document.getElementById("q");
function apply(){{const t=q.value.toLowerCase();rows.forEach(r=>{{r.hidden=!((sev==="all"||r.classList.contains(sev))&&
r.textContent.toLowerCase().includes(t))}})}}
document.querySelectorAll(".bar button").forEach(b=>b.onclick=()=>{{sev=b.dataset.s;
document.querySelectorAll(".bar button").forEach(x=>x.classList.toggle("on",x===b));apply()}});q.oninput=apply;
</script></body></html>
"""
