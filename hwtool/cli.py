"""hwtool command line.

  python -m hwtool review  <file|dir> [more files] [--fab P] [-o report.md] [--json]
  python -m hwtool info    <file>
  python -m hwtool generate <spec.json> [-o outdir] [--fab P] [--no-pcb]
  python -m hwtool pcb <spec.json> [-o board.kicad_pcb]    (placed, unrouted board with real footprints)
  python -m hwtool calc trace --current 2 [--rise 10] [--oz 1] [--internal]
  python -m hwtool calc led --vs 3.3 --vf 2.0 --ma 5
  python -m hwtool calc divider --vin 12 --rtop 100k --rbot 10k
  python -m hwtool calc xtal --cl 12 [--stray 4]
  python -m hwtool pdf <file.kicad_sch|file.kicad_pcb|doc.md|folder> [-o out.pdf]
  python -m hwtool gerber <board.kicad_pcb> [--spec spec.json] [--force]   (JLCPCB Gerber/drill zip + BOM/CPL)
  python -m hwtool formats
  python -m hwtool example > spec.json     (complete reference spec to start from)
  python -m hwtool doctor                  (check the installation and run a quick self-test)

Installed with pip (pip install -e <repo>) the same commands are just `hwtool ...`.
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from .checks import run_checks
from .fab import get_profile, kicad_dru, PROFILES, DEFAULT, all_profiles
from .parsers import load_inputs, load, FORMATS
from .report import to_markdown, to_json, display_path
from .classify import parse_value, is_power, is_ground, kind, fmt_si
from . import calc
from .gen.spec import load_spec


def _out(text, path):
    if path:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(text, encoding="utf-8")
        print(f"Report written to {path}")
    else:
        sys.stdout.write(text + "\n")


def review_designs(designs, inputs, fab_name=None, config_file=None, reports=None):
    """Load hwtool.json / spec.json settings, run every check, split off waived findings.
    -> (active findings, waived [(finding, waiver)], fab profile, config)."""
    from . import config as cfgmod
    from .checks import parts as parts_chk
    cfg = cfgmod.load(inputs, config_file)
    cfgmod.apply(designs, cfg)
    fab = get_profile(fab_name or cfg.get("fab"))
    findings = run_checks(designs, fab)
    findings += parts_chk.run(designs, cfg)
    from . import altium_reports
    for rep in list(altium_reports.find(inputs)) + [Path(r) for r in (reports or [])]:
        findings += altium_reports.parse(rep)
    from .checks import SEV_ORDER
    findings.sort(key=lambda f: (SEV_ORDER.get(f.severity, 9), f.id))
    active, waived = cfgmod.apply_waivers(findings, cfg.get("waivers"))
    return active, waived, fab, cfg


def review_folders(inputs):
    """--per-folder: group the inputs by folder -> [(label, [inputs to review together])].

    A KiCad / Altium file stands for its whole project folder (schematic and board are cross-checked); other files
    (spec.json, netlists, BOMs) are reviewed together with the other given files of the same folder."""
    groups = {}
    for raw in inputs:
        p = Path(raw)
        if p.is_dir() or p.suffix.lower() == ".prjpcb":
            groups.setdefault(p, {"whole": True, "files": []})["whole"] = True
            continue
        g = groups.setdefault(p.parent, {"whole": False, "files": []})
        if p.suffix.lower() in (".kicad_sch", ".kicad_pcb", ".kicad_pro", ".schdoc", ".pcbdoc"):
            g["whole"] = True
        g["files"].append(str(raw))
    return [(folder.as_posix(), [str(folder)] if g["whole"] else g["files"]) for folder, g in groups.items()]


def cmd_review(a):
    if getattr(a, "per_folder", False):
        if a.output:
            raise SystemExit("--per-folder writes to the console; leave out -o")
        rc = 0
        for label, group in review_folders(a.inputs):
            print(f"\n=== {label}", file=sys.stderr)
            sub = argparse.Namespace(**dict(vars(a), inputs=group, per_folder=False))
            rc = max(rc, cmd_review(sub))
        return rc
    from .report import split_baseline, to_github_annotations, to_html
    designs = load_inputs(a.inputs, use_cli=not a.no_cli)
    findings, waived, fab, cfg = review_designs(designs, a.inputs, a.fab, a.config, a.report)
    signoff = cfg.get("signoff")
    known = 0
    if a.baseline:
        base = Path(a.baseline)
        findings, known = split_baseline(findings, base.read_text(encoding="utf-8") if base.exists() else "{}")
    if a.json:
        text = to_json(designs, findings, fab, waived, signoff)
    elif a.output and a.output.lower().endswith((".html", ".htm")):
        text = to_html(designs, findings, fab, waived=waived, signoff=signoff)
    else:
        text = to_markdown(designs, findings, fab, waived=waived, signoff=signoff)
        if a.baseline:
            text = text.replace("\n## Summary", f"\n_Only findings that are new compared with the baseline: {known} "
                                f"earlier finding(s) not shown._\n\n## Summary", 1)
    if a.github:
        print(to_github_annotations(designs, findings))
    if a.output or not a.github:
        _out(text, a.output)
    c = Counter(f.severity for f in findings)
    extra = (f", {len(waived)} waived" if waived else "") + (f", {known} already in the baseline" if a.baseline else "")
    print(f"\n{c['error']} error(s), {c['warning']} warning(s), {c['info']} info{extra}", file=sys.stderr)
    return 1 if (a.strict and c["error"]) else 0


def cmd_waive(a):
    import datetime
    from . import config as cfgmod
    target = Path(a.folder)
    cfg_file = target / cfgmod.CONFIG_NAME if target.is_dir() else target
    w = {"rule": a.rule, "reason": a.reason, "approved_by": a.by, "date": datetime.date.today().isoformat()}
    if a.refs:
        w["refs"] = a.refs.split(",")
    if a.nets:
        w["nets"] = a.nets.split(",")
    print(f"Waiver added to {cfgmod.add_waiver(cfg_file, w)}: {w}")
    return 0


def cmd_info(a):
    d = load(a.input, use_cli=not a.no_cli)
    print(f"{d.source}  [{d.fmt}]  {d.summary()}")
    kinds = Counter(kind(c) for c in d.components.values())
    print("Parts by kind: " + ", ".join(f"{k}={v}" for k, v in kinds.most_common()))
    pw = sorted(n for n in d.nets if is_power(n))
    gn = sorted(n for n in d.nets if is_ground(n))
    print("Power nets: " + (", ".join(pw) or "-"))
    print("Ground nets: " + (", ".join(gn) or "-"))
    for ref, c in sorted(d.components.items()):
        if kind(c) == "ic":
            print(f"  {ref:6} {c.value:28} {c.footprint}")
    for n in d.notes:
        print("note:", n)
    return 0


def cmd_generate(a):
    from .gen.spec import load_spec
    from .gen.kicad_sch import write_kicad_sch, write_kicad_pro
    from .gen.exports import write_kicad_net, write_protel_net, write_bom

    spec, d, errors = load_spec(a.spec)
    for e in errors:
        print("spec error:", e, file=sys.stderr)
    out = Path(a.output) if a.output else Path(a.spec).parent / "output"
    out.mkdir(parents=True, exist_ok=True)
    name = d.name
    fab = get_profile(a.fab or spec.get("fab"))
    from .gen.spec import sheet_info
    for old in out.glob(f"{name}_p*.kicad_sch"):  # sheets of an earlier, larger revision
        old.unlink()
    root, U = write_kicad_sch(d, out / f"{name}.kicad_sch", spec.get("title"), spec.get("rev", "A"),
                              spec.get("company", ""), info=sheet_info(spec))
    write_kicad_pro(out / f"{name}.kicad_pro", name, root, U.sheets)
    write_kicad_net(d, out / f"{name}.net", U)
    write_protel_net(d, out / f"{name}_protel.NET")
    write_bom(d, out / f"{name}_bom.csv")
    (out / f"{name}.kicad_dru").write_text(kicad_dru(fab), encoding="utf-8")
    findings, waived, _fab, cfg = review_designs([d], [a.spec], fab["name"])
    (out / "review.md").write_text(to_markdown([d], findings, fab, waived=waived, signoff=cfg.get("signoff")),
                                   encoding="utf-8")
    from .pdfgen import to_pdf
    try:
        to_pdf(out / f"{name}.kicad_sch", out / f"{name}_schematic.pdf")
    except Exception as e:  # PDF is a convenience; never fail generation because of it
        print(f"warning: schematic PDF not created: {e}", file=sys.stderr)
    if not a.no_pcb:
        pcb = out / f"{name}.kicad_pcb"
        if pcb.exists() and not a.overwrite_pcb and "hwtool initial placement" not in pcb.read_text(
                encoding="utf-8", errors="replace"):
            print(f"note: {pcb.name} was edited in KiCad - not overwritten (use --overwrite-pcb)", file=sys.stderr)
        else:
            _make_pcb(d, pcb)
            try:
                to_pdf(pcb, out / f"{name}_layout.pdf")
            except Exception as e:
                print(f"warning: layout PDF not created: {e}", file=sys.stderr)
    c = Counter(f.severity for f in findings)
    print(f"Generated in {out}:")
    for f in sorted(out.iterdir()):
        print(f"  {f.name}")
    print(f"Self-review: {c['error']} error(s), {c['warning']} warning(s), {c['info']} info -> {out / 'review.md'}")
    return 1 if errors else 0


def _make_pcb(d, path):
    from .gen.kicad_pcb import write_kicad_pcb
    rep = write_kicad_pcb(d, path)
    lines = [f"# Initial PCB report - {d.name}", "",
             f"- Board (initial): {rep['board_mm'][0]} x {rep['board_mm'][1]} mm, 2 layers, GND pour on both layers "
             f"(press B in Pcbnew to fill)",
             f"- Real footprints: {rep['downloaded_or_found']} of {len(d.components)}",
             "- Status: **placed, NOT routed** - route following layout/layout_plan.md (or Freerouting for "
             "non-critical nets after hand-routing power, USB, RF, crystal and mains).", ""]
    if rep["placeholders"]:
        lines += ["## Placeholder footprints (replace in KiCad)", ""] + [f"- {p}" for p in rep["placeholders"]] + [""]
    if rep["pin_mismatch"]:
        lines += ["## Pin numbers in the schematic that do not exist on the footprint (MUST FIX)", ""]
        lines += [f"- {r}: pins {', '.join(m)}" for r, m in rep["pin_mismatch"].items()] + [""]
    lines += ["## Placement blocks", ""] + [f"- {a}: {', '.join(m)}" for a, m in rep["blocks"].items()]
    Path(path).with_name(f"{d.name}_pcb_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"PCB: {Path(path).name} ({rep['board_mm'][0]} x {rep['board_mm'][1]} mm, "
          f"{len(rep['placeholders'])} placeholder footprint(s), {len(rep['pin_mismatch'])} pin mismatch(es))")
    return rep


def cmd_pcb(a):
    from .gen.spec import load_spec
    from .pdfgen import to_pdf
    _, d, errors = load_spec(a.spec)
    from . import config as cfgmod
    cfgmod.apply([d], cfgmod.load([a.spec]))  # hv_nets etc. drive the HV-aware placement
    out = Path(a.output) if a.output else Path(a.spec).parent / "output" / f"{d.name}.kicad_pcb"
    out.parent.mkdir(parents=True, exist_ok=True)
    _make_pcb(d, out)
    print(to_pdf(out, out.with_name(f"{d.name}_layout.pdf"))[0])
    return 0


def cmd_calc(a):
    if a.what == "trace":
        w, area = calc.trace_width_ipc2221(a.current, a.rise, a.oz, a.internal)
        print(f"IPC-2221 {'internal' if a.internal else 'external'} layer, {a.oz} oz Cu, {a.rise} C rise, "
              f"{a.current} A -> min width {w:.3f} mm ({w / 0.0254:.1f} mil), area {area:.1f} mil^2")
        print("Add margin (x1.5) and check voltage drop for long runs.")
    elif a.what == "led":
        r, p = calc.led_resistor(a.vs, a.vf, a.ma)
        print(f"R = {r:.0f} ohm (choose next E24 value up), resistor dissipation {p * 1000:.1f} mW")
    elif a.what == "divider":
        rt, rb = parse_value(a.rtop), parse_value(a.rbot)
        vo = calc.divider(a.vin, rt, rb)
        print(f"Vout = {vo:.4f} V, divider current {a.vin / (rt + rb) * 1e6:.1f} uA")
    elif a.what == "xtal":
        print(f"Each load capacitor = 2 x (CL - Cstray) = {calc.crystal_load_cap(a.cl, a.stray):.1f} pF "
              f"(use nearest NP0/C0G value)")
    elif a.what == "impedance":
        kind_ = "stripline" if a.stripline else "microstrip"
        if a.target:
            w, z = calc.solve_width(a.target, a.h, a.er, a.t, kind_, a.gap)
            print(f"{kind_}{' differential (gap ' + str(a.gap) + ' mm)' if a.gap else ''}: width {w:.3f} mm "
                  f"({w / 0.0254:.1f} mil) -> {z:.1f} ohm  [h={a.h} mm, er={a.er}, t={a.t} mm]")
        else:
            z0 = calc.z_microstrip(a.w, a.h, a.er, a.t) if kind_ == "microstrip" else calc.z_stripline(a.w, a.h, a.er, a.t)
            msg = f"{kind_}: w={a.w} mm, h={a.h} mm, er={a.er} -> Z0 {z0:.1f} ohm"
            if a.gap:
                msg += f", differential (gap {a.gap} mm) {calc.z_diff(z0, a.gap, a.h, kind_):.1f} ohm"
            print(msg)
        print("IPC-2141 closed form (+/-10 %). Confirm with the fab's stackup and field-solver before ordering "
              "controlled impedance.")
    elif a.what == "via":
        print(f"Via {a.drill} mm drill: ~{calc.via_current_ipc2221(a.drill):.2f} A (10 C rise, 25 um plating)")
    return 0


def cmd_pdf(a):
    from .pdfgen import to_pdf
    files = []
    for raw in a.inputs:
        p = Path(raw)
        if p.is_dir():
            found = sorted(f for f in p.rglob("*") if f.suffix.lower() in (".kicad_sch", ".kicad_pcb", ".md")
                           and "-backups" not in str(f))
            import re as _re
            subs = {(f.parent / m).resolve() for f in found if f.suffix.lower() == ".kicad_sch"
                    for m in _re.findall(r'"Sheetfile"\s+"([^"]+)"', f.read_text(encoding="utf-8", errors="replace"))}
            files += [f for f in found if f.resolve() not in subs]  # sub-sheets print inside their root
            prj = sorted(f for f in p.rglob("*") if f.suffix.lower() == ".prjpcb")
            if prj:   # Altium: one PDF per project (all sheets + boards)
                files += prj
            else:
                files += sorted(f for f in p.rglob("*") if f.suffix.lower() in (".schdoc", ".pcbdoc"))
        else:
            files.append(p)
    if a.output and len(files) != 1:
        raise SystemExit("-o works with a single input file")
    for f in files:
        out, engine = to_pdf(f, a.output, prefer_kicad=a.kicad)
        print(f"{out}  ({engine})")
    return 0


def cmd_gerber(a):
    from .gerber import make_fab_package
    lcsc = {}
    if a.spec:
        import json
        for c in json.loads(Path(a.spec).read_text(encoding="utf-8")).get("components", []):
            v = c.get("lcsc") or c.get("LCSC") or ""
            if v:
                lcsc[c["ref"]] = v
    r = make_fab_package(a.board, a.output, a.force, lcsc, prefer_kicad=not a.no_cli)
    print(f"Fab package ({r['engine']}): {r['zip']}")
    print(f"  board {r['size'][0]:.1f} x {r['size'][1]:.1f} mm, {r['layers']} copper layers")
    print(f"  files: {', '.join(f.name for f in r['files'])}")
    print(f"  JLCPCB assembly: {r['bom'].name}, {r['cpl'].name}")
    for w in r["warnings"]:
        print("  ! " + w)
    print("Upload the zip at jlcpcb.com > Order now > Add gerber file; check the online Gerber viewer before paying.")
    return 0


def cmd_formats(_a):
    print(f"{'Format':30} {'Files':26} Notes")
    for f, ext, note in FORMATS:
        print(f"{f:30} {ext:26} {note}")
    print("\nFab profiles: " + ", ".join(all_profiles()) + f" (default {DEFAULT}; add yours in fab_profiles/)")
    return 0


def cmd_parts(a):
    from . import parts as partslib
    from . import config as cfgmod
    lib = partslib.load(cfgmod.load([a.target] if getattr(a, "target", None) else []), a.library)
    if a.action == "list":
        rows = [p for p in lib.parts if not a.status or (p.get("status") or "") == a.status]
        for p in rows:
            print(f"{p.get('status', '?'):10} {p['mpn']:28} {p.get('category', ''):12} {p.get('footprint', '')}"
                  f"{'  verified by ' + p['verified_by'] if p.get('verified_by') else ''}")
        print(f"{len(rows)} part(s) in {lib.path}")
    elif a.action == "show":
        e = lib.get(a.target)
        print(json.dumps(e, indent=2) if e else f"{a.target} not found in {lib.path}")
        return 0 if e else 1
    elif a.action == "import":
        from .gen.spec import load_spec
        _, d, _ = load_spec(a.target) if a.target.endswith(".json") else (None, load(a.target), None)
        from .checks.parts import CHECKED_KINDS
        added = [c.ref for c in d.components.values() if kind(c) in CHECKED_KINDS and (c.mpn or c.value)
                 and lib.add(partslib.entry_from_component(c))]
        lib.save()
        print(f"Added {len(added)} part(s) as 'unverified' to {lib.path}: {', '.join(added)}")
        print("Verify each pinout/footprint against its datasheet, then: hwtool parts approve <MPN> --by <name>")
    elif a.action == "approve":
        if not a.by:
            raise SystemExit("--by <name> is required to approve a part")
        e = partslib.approve(lib, a.target, a.by)
        lib.save()
        print(f"Approved {e['mpn']} (verified by {a.by})")
    return 0


def cmd_pins(a):
    from . import libsym
    d = load_spec(a.input)[1] if a.input.endswith(".json") else load(a.input)
    from . import parts as partslib
    from . import config as cfgmod
    rows = libsym.verify(d, online=not a.offline, pinmap=a.pinmap,
                         library=partslib.load(cfgmod.load([a.input])))
    icon = {"ok": "OK      ", "mismatch": "MISMATCH", "not_found": "NOT FOUND", "skipped": "SKIPPED "}
    for ref, value, st, detail in rows:
        print(f"{icon[st]}  {ref:6} {value[:28]:28} {detail}")
    n = {k: sum(1 for r in rows if r[2] == k) for k in icon}
    src = {"parts library": 0, "datasheet pin map": 0, "KiCad library": 0}
    for _r, _v, st, detail in rows:
        if st == "ok":
            key = "parts library" if detail.startswith("parts library") else \
                "datasheet pin map" if detail.startswith("datasheet") else "KiCad library"
            src[key] += 1
    print(f"\n{n['ok']} verified ({', '.join(f'{v} by {k}' for k, v in src.items() if v) or 'none'}), "
          f"{n['mismatch']} mismatch(es), {n['not_found']} with no reference yet (write a datasheet pin map), "
          f"{n['skipped']} skipped")
    return 1 if n["mismatch"] else 0


def cmd_verify(a):
    from . import verify
    try:
        results = verify.run(a.inputs)
    except FileNotFoundError as e:
        print(e, file=sys.stderr)
        return 2
    _out(verify.to_markdown(results), a.output)
    errs = sum(1 for _, _, items in results for s_, *_ in items if s_ == "error")
    warns = sum(1 for _, _, items in results for s_, *_ in items if s_ == "warning")
    print(f"\nKiCad: {errs} error(s), {warns} warning(s) in {len(results)} file(s)", file=sys.stderr)
    return 1 if errs else 0


def cmd_bomcheck(a):
    from . import bomcheck
    from . import config as cfgmod
    d = load(a.input)
    cfg = cfgmod.load([a.input])
    fab = a.fab or cfg.get("fab") or "jlcpcb_2layer"
    rows, problems = bomcheck.check(d, cfg, online=a.online, fab=fab)
    extended = None
    if a.jlc_parts:
        extended = bomcheck.check_jlc(rows, d, bomcheck.load_jlc_parts(a.jlc_parts), a.boards)
        problems = [r for r in rows if r["issues"]]
    _out(bomcheck.to_markdown(d.name, rows, a.online, extended), a.output)
    print(f"\n{len(rows)} BOM line(s), {len(problems)} with sourcing issues", file=sys.stderr)
    return 0


def cmd_route(a):
    from . import config as cfgmod
    from . import route
    board = Path(a.board)
    cfg = cfgmod.load([str(board)])
    fab = get_profile(a.fab or cfg.get("fab"))
    out = Path(a.output) if a.output else board.with_name(board.stem + "_routed.kicad_pcb")
    if a.dsn_only:
        dsn, s = route.export_dsn(board, fab)
        print(f"Wrote {dsn} ({s['components']} parts, {s['nets']} nets, layers {', '.join(s['layers'])}). Route it "
              f"in Freerouting, save the session (.ses), then: hwtool route {board} --import <file.ses>")
        return 0
    if a.ses:
        counts = route.import_ses(board, a.ses, out)
    else:
        res = route.run(board, fab, out, passes=a.passes, freerouting=a.freerouting)
        counts = {k: res[k] for k in ("segments", "vias")}
    print(f"Routed board: {out} ({counts['segments']} track segments, {counts['vias']} vias)")
    d = load(str(out))
    findings = run_checks([d], fab)
    unrouted = [f for f in findings if f.id == "P006"]
    c = Counter(f.severity for f in findings)
    print(f"Review of the routed board: {c['error']} error(s), {c['warning']} warning(s)"
          + (f" - {unrouted[0].title}" if unrouted else " - all nets routed"), file=sys.stderr)
    print("Open it in KiCad, refill the zones (B), run DRC, then: hwtool gerber " + str(out), file=sys.stderr)
    return 1 if unrouted else 0


def cmd_bench(a):
    from . import bench
    folder = Path(a.folder) if a.folder else Path(__file__).resolve().parents[1] / "bench"
    results = bench.run(folder)
    if not results:
        print(f"No cases (*/expect.json) in {folder}", file=sys.stderr)
        return 2
    print(bench.to_text(results))
    return 0 if all(r["passed"] for r in results) else 1


def cmd_diff(a):
    from . import diff

    def one(path):  # a folder/project: compare its schematic (the logical design), else its board
        ds = load_inputs([path], use_cli=False)
        return next((d for d in ds if d.has_connectivity and not d.has_layout), ds[0])
    old, new = one(a.old), one(a.new)
    df = diff.compare(old, new)
    _out(diff.to_markdown(old, new, df), a.output)
    print(f"\n{len(df.added)} added, {len(df.removed)} removed, {len(df.changed)} changed part field(s), "
          f"{len(df.pin_moves)} pin connection change(s), {len(df.renamed_nets)} net rename(s)", file=sys.stderr)
    return 0 if df.empty() else 1


def cmd_redline(a):
    from . import redline
    first = Path(a.inputs[0])
    if a.output:
        out = Path(a.output)
    elif first.is_dir():
        out = first / f"{first.resolve().name}_redline.pdf"
    else:
        out = first.with_name(first.stem + "_redline.pdf")
    path, n, drawn = redline.make(a.inputs, out, a.fab, a.config)
    print(f"{path}  ({n} numbered finding(s), {drawn} drawing file(s) marked)")
    return 0


def cmd_dashboard(a):
    from . import dashboard
    root = Path(__file__).resolve().parents[1]
    designs = Path(a.folder) if a.folder else Path("designs")
    rows, bench = dashboard.build(designs, root / "bench")
    md = dashboard.to_markdown(rows, bench)
    out = Path(a.output) if a.output else Path("reviews") / "DASHBOARD.md"
    _out(md, out)
    if a.pdf:
        from .pdfgen import to_pdf
        print(to_pdf(out, out.with_suffix(".pdf"))[0])
    return 1 if any(r.get("status") == "FAIL" for r in rows) else 0


def cmd_kb(a):
    from . import kb
    if a.action == "list":
        for t in kb.load_all():
            n_unv = sum(r["unverified"] for r in t.rules)
            print(f"{t.path.name:26} {len(t.rules):3} rules ({n_unv} unverified)  {t.title}")
    elif a.action == "show":
        t = next((t for t in kb.load_all() if t.path.stem == Path(a.target).stem), None)
        if t is None:
            raise SystemExit(f"No topic {a.target}")
        print(kb.to_text([(t, t.rules)]))
    elif a.action == "for":
        d = load_spec(a.target)[1] if a.target.endswith(".json") else load_inputs([a.target], use_cli=False)[0]
        print(kb.to_text(kb.for_design(d)))
    elif a.action == "lint":
        problems = kb.lint()
        for f, msg in problems:
            print(f"{f}: {msg}")
        print("knowledge base OK" if not problems else f"{len(problems)} problem(s)")
        return 1 if problems else 0
    return 0


def cmd_blocks(a):
    from . import blocks
    if a.action == "list":
        for b in blocks.list_blocks():
            proven = ", ".join(f"{p['board']} rev {p['rev']}" for p in b.get("proven_on", []))
            print(f"{b['name']:24} {b.get('status', '?'):9} {len(b['components']):3} parts  ports: "
                  f"{', '.join(b.get('ports', {}))}{'  proven on ' + proven if proven else ''}")
    elif a.action == "extract":
        refs = a.refs.split(",") if a.refs else None
        out, b = blocks.extract(a.target, a.name, a.block, refs)
        print(f"{out}: {len(b['components'])} parts, ports {', '.join(b['ports'])} (status draft)")
    elif a.action == "add":
        mapping = dict(m.split("=", 1) for m in (a.map or []))
        added, rename = blocks.add(a.target, a.into, mapping)
        changed = ", ".join(f"{k}->{v}" for k, v in rename.items() if k != v)
        print(f"Added {', '.join(added)} to {a.into}; net names {('changed: ' + changed) if changed else 'kept'}")
    elif a.action == "prove":
        b = blocks.prove(a.target, a.board, a.rev, a.by, a.notes or "")
        print(f"{b['name']} is now proven ({len(b['proven_on'])} board(s))")
    return 0


def cmd_lesson(a):
    from . import kb
    sid = kb.add_lesson(a.title, a.board, a.symptom, a.cause, a.fix, a.keywords.split(","), a.rule)
    case = Path(__file__).resolve().parents[1] / "bench" / f"lesson_{sid.replace('-', '_')}"
    case.mkdir(parents=True, exist_ok=True)
    (case / "expect.json").write_text(json.dumps({
        "description": f"{a.title} ({a.board})", "todo": True,
        "inputs": [], "must_find": [{"rule": a.rule}] if a.rule else [],
        "note": "Add the design files (or a minimal reproduction) to this folder, list them in inputs, describe the "
                "finding that must appear in must_find, then remove todo."}, indent=2) + "\n", encoding="utf-8")
    print(f"Lesson {sid} added to knowledge/lessons.md; benchmark case skeleton: {case}")
    return 0


def cmd_reqs(a):
    from . import reqs
    if a.action == "init":
        path = reqs.init(a.target)
        print(f"{display_path(path)}: fill in the requirements (measurable targets) and have them approved")
        return 0
    data, design = reqs.load(a.target)
    problems = reqs.check(data, design)
    folder, _spec, req_path = reqs.design_paths(a.target)
    for lv, item, msg in problems:
        print(f"{lv.upper():7} {item:6} {msg}")
    s = reqs.summary(data)
    print(f"{s['total']} requirements: {s['met']} met, {s['designed']} designed, {s['open']} open, "
          f"{s['not_met']} not met, {s['waived']} waived")
    out = Path(a.output) if a.output else folder / "traceability.md"
    _out(reqs.trace_markdown(data, problems, req_path), out)
    return 1 if any(p[0] == "error" for p in problems) else 0


def cmd_testplan(a):
    from . import reqs
    folder, spec_path, req_path = reqs.design_paths(a.target)
    if not spec_path.exists():
        raise SystemExit(f"No spec.json in {display_path(folder)}")
    spec, design, _errors = load_spec(spec_path)
    data = reqs.load(a.target)[0] if req_path.exists() else None
    out = Path(a.output) if a.output else folder / "bringup_test_plan.md"
    _out(reqs.testplan_markdown(design, data, spec), out)
    return 0


def cmd_example(a):
    from importlib import resources
    text = resources.files("hwtool").joinpath("data/example_spec.json").read_text(encoding="utf-8")
    _out(text.rstrip(), a.output)
    return 0


def cmd_doctor(a):
    """Installation check for new users: Python, KiCad, footprint cache, and a generate -> read-back self-test."""
    import os
    import platform
    import tempfile
    from . import __version__
    from .parsers.kicad import find_kicad_cli
    from .gen import footprints
    ok = True

    def line(status, what, detail=""):
        print(f"  [{status:>4}] {what}{(': ' + detail) if detail else ''}")

    print(f"hwtool {__version__}  ({Path(__file__).resolve().parent})")
    py = sys.version_info
    good = py >= (3, 10)
    ok &= good
    line("ok" if good else "FAIL", "Python", f"{platform.python_version()} on {platform.system()} "
                                             f"{'(3.10+ required)' if not good else ''}".strip())
    cli = find_kicad_cli()
    line("ok" if cli else "info", "KiCad kicad-cli", cli or "not found (optional: used by 'pdf --kicad' and "
                                                             "for Gerber plotting when installed)")
    local = footprints._local_dirs()
    line("ok" if local else "info", "Local KiCad footprints", str(local[0]) if local else
         "none - footprints are downloaded once from gitlab.com/kicad and cached")
    cache = footprints.CACHE
    try:
        cache.mkdir(parents=True, exist_ok=True)
        writable = os.access(cache, os.W_OK)
    except OSError:
        writable = False
    ok &= writable
    line("ok" if writable else "FAIL", "Footprint cache", f"{cache}" + ("" if writable else
                                                                         " is not writable - set HWTOOL_CACHE"))
    try:
        from .gen.spec import spec_to_design
        from .gen.kicad_sch import write_kicad_sch
        from importlib import resources
        spec = json.loads(resources.files("hwtool").joinpath("data/example_spec.json").read_text(encoding="utf-8"))
        d, errs = spec_to_design(spec)
        with tempfile.TemporaryDirectory() as td:
            sch = Path(td) / "selftest.kicad_sch"
            write_kicad_sch(d, sch)
            back = load(sch, use_cli=False)
            same = {frozenset(v) for v in back.nets.values() if len(v) > 1} ==                 {frozenset(v) for v in d.nets.values() if len(v) > 1}
            from .pdfgen import to_pdf
            pdf, _ = to_pdf(sch, Path(td) / "selftest.pdf")
            same &= pdf.exists() and not errs
        ok &= same
        line("ok" if same else "FAIL", "Self-test", "example spec -> schematic -> PDF -> read back: "
                                                     + ("netlist identical" if same else "MISMATCH"))
    except Exception as e:  # noqa: BLE001
        ok = False
        line("FAIL", "Self-test", repr(e))
    print("Ready." if ok else "Problems found - see FAIL lines above.")
    return 0 if ok else 1


def main(argv=None):
    from . import __version__
    ap = argparse.ArgumentParser(prog="hwtool", description="Embedded hardware schematic/layout generator & reviewer")
    ap.add_argument("--version", action="version", version=f"hwtool {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("review", help="review schematic / netlist / PCB / BOM files")
    r.add_argument("inputs", nargs="+")
    r.add_argument("--fab", default=None, help="fab profile (hwtool formats lists them)")
    r.add_argument("-o", "--output", help="report file: .md (default) or .html")
    r.add_argument("--json", action="store_true")
    r.add_argument("--strict", action="store_true", help="exit 1 if errors")
    r.add_argument("--no-cli", action="store_true", help="don't use kicad-cli even if installed")
    r.add_argument("--config", help="hwtool.json to use (default: searched upwards from the inputs)")
    r.add_argument("--report", action="append", help="Altium DRC/ERC report to include (also found automatically)")
    r.add_argument("--baseline", help="JSON of an earlier review (--json): report only findings that are new")
    r.add_argument("--github", action="store_true",
                   help="print GitHub Actions annotations (errors/warnings shown on the design files)")
    r.add_argument("--per-folder", action="store_true",
                   help="review each input's folder separately (for pre-commit / many changed files)")
    r.set_defaults(fn=cmd_review)
    wv = sub.add_parser("waive", help="accept a finding with a reason: adds a waiver to <folder>/hwtool.json")
    wv.add_argument("folder", help="design folder (or a hwtool.json path)")
    wv.add_argument("--rule", required=True, help="rule id, e.g. S004")
    wv.add_argument("--refs", help="comma-separated refs the waiver covers (default: all of that rule)")
    wv.add_argument("--nets", help="comma-separated nets the waiver covers")
    wv.add_argument("--reason", required=True)
    wv.add_argument("--by", required=True, help="who approves it")
    wv.set_defaults(fn=cmd_waive)
    i = sub.add_parser("info", help="summarise a design file")
    i.add_argument("input")
    i.add_argument("--no-cli", action="store_true")
    i.set_defaults(fn=cmd_info)
    g = sub.add_parser("generate", help="generate KiCad schematic + netlists + BOM from a JSON spec")
    g.add_argument("spec")
    g.add_argument("-o", "--output")
    g.add_argument("--fab")
    g.add_argument("--no-pcb", action="store_true", help="skip the initial .kicad_pcb (needs footprint download)")
    g.add_argument("--overwrite-pcb", action="store_true", help="replace a board that was edited in KiCad")
    g.set_defaults(fn=cmd_generate)
    pc = sub.add_parser("pcb", help="initial placed (unrouted) KiCad board with real footprints")
    pc.add_argument("spec")
    pc.add_argument("-o", "--output")
    pc.set_defaults(fn=cmd_pcb)
    c = sub.add_parser("calc", help="engineering calculators")
    c.add_argument("what", choices=["trace", "led", "divider", "xtal", "via", "impedance"])
    c.add_argument("--w", type=float, default=0.2, help="impedance: trace width mm")
    c.add_argument("--h", type=float, default=0.2, help="impedance: dielectric height (stripline: plane spacing) mm")
    c.add_argument("--er", type=float, default=4.3, help="impedance: dielectric constant")
    c.add_argument("--t", type=float, default=0.035, help="impedance: copper thickness mm")
    c.add_argument("--gap", type=float, help="impedance: differential pair gap mm")
    c.add_argument("--target", type=float, help="impedance: solve the width for this impedance")
    c.add_argument("--stripline", action="store_true")
    c.add_argument("--current", type=float, default=1.0)
    c.add_argument("--rise", type=float, default=10.0)
    c.add_argument("--oz", type=float, default=1.0)
    c.add_argument("--internal", action="store_true")
    c.add_argument("--vs", type=float, default=3.3)
    c.add_argument("--vf", type=float, default=2.0)
    c.add_argument("--ma", type=float, default=5.0)
    c.add_argument("--vin", type=float, default=5.0)
    c.add_argument("--rtop", default="10k")
    c.add_argument("--rbot", default="10k")
    c.add_argument("--cl", type=float, default=12.0)
    c.add_argument("--stray", type=float, default=4.0)
    c.add_argument("--drill", type=float, default=0.3)
    c.set_defaults(fn=cmd_calc)
    pd = sub.add_parser("pdf", help="PDF of a schematic (.kicad_sch), PCB layout (.kicad_pcb) or document (.md)")
    pd.add_argument("inputs", nargs="+")
    pd.add_argument("-o", "--output")
    pd.add_argument("--kicad", action="store_true",
                    help="plot with KiCad's kicad-cli instead of hwtool's drawing set (cover sheet, zone border, "
                         "title block, assembly + fabrication drawings)")
    pd.add_argument("--no-cli", action="store_true", help=argparse.SUPPRESS)
    pd.set_defaults(fn=cmd_pdf)
    gb = sub.add_parser("gerber", help="JLCPCB fabrication zip (Gerber + drill) and assembly BOM/CPL from a routed board")
    gb.add_argument("board")
    gb.add_argument("-o", "--output", help="folder for the Gerber files (default: <board dir>/gerbers)")
    gb.add_argument("--spec", help="spec.json to take LCSC part numbers from")
    gb.add_argument("--force", action="store_true", help="allow an unrouted board (preview only - do not order)")
    gb.add_argument("--no-cli", action="store_true")
    gb.set_defaults(fn=cmd_gerber)
    rt = sub.add_parser("route", help="autoroute a board with Freerouting (DSN export, route, SES import, review)")
    rt.add_argument("board", help=".kicad_pcb (placed)")
    rt.add_argument("-o", "--output", help="routed board (default: <board>_routed.kicad_pcb)")
    rt.add_argument("--fab", help="fab profile for track width / clearance / via (default: hwtool.json or jlcpcb_2layer)")
    rt.add_argument("--passes", type=int, default=100, help="maximum autorouter passes (default 100)")
    rt.add_argument("--freerouting", help="freerouting-cli executable or freerouting.jar (default: HWTOOL_FREEROUTING "
                                          "or PATH)")
    rt.add_argument("--dsn-only", action="store_true", help="only write <board>.dsn (route it in Freerouting's GUI)")
    rt.add_argument("--import", dest="ses", help="import a Freerouting .ses into a copy of the board, no routing")
    rt.set_defaults(fn=cmd_route)
    f = sub.add_parser("formats", help="list supported file formats")
    f.set_defaults(fn=cmd_formats)
    pa = sub.add_parser("parts", help="parts library: list | show MPN | import spec.json/design | approve MPN")
    pa.add_argument("action", choices=["list", "show", "import", "approve"])
    pa.add_argument("target", nargs="?", help="MPN (show/approve) or spec.json / design file (import)")
    pa.add_argument("--status", help="list only this status (approved, unverified, nrnd, eol, banned)")
    pa.add_argument("--by", help="your name (approve)")
    pa.add_argument("--library", help="library file (default: hwtool.json parts_library, HWTOOL_PARTS, repo parts/)")
    pa.set_defaults(fn=cmd_parts)
    df_ = sub.add_parser("diff", help="compare two revisions (parts, values, footprints, connectivity)")
    df_.add_argument("old")
    df_.add_argument("new")
    df_.add_argument("-o", "--output")
    df_.set_defaults(fn=cmd_diff)
    rl = sub.add_parser("redline", help="review PDF: schematic/layout drawings with every finding marked + fix list")
    rl.add_argument("inputs", nargs="+", help="design folder or files (KiCad or Altium)")
    rl.add_argument("-o", "--output")
    rl.add_argument("--fab")
    rl.add_argument("--config")
    rl.set_defaults(fn=cmd_redline)
    db = sub.add_parser("dashboard", help="team status page of every design (reviews/DASHBOARD.md)")
    db.add_argument("folder", nargs="?", help="designs folder (default: designs/)")
    db.add_argument("-o", "--output")
    db.add_argument("--pdf", action="store_true", help="also write a PDF of the dashboard")
    db.set_defaults(fn=cmd_dashboard)
    kbp = sub.add_parser("kb", help="team knowledge base: list | show <topic> | for <design> | lint")
    kbp.add_argument("action", choices=["list", "show", "for", "lint"])
    kbp.add_argument("target", nargs="?")
    kbp.set_defaults(fn=cmd_kb)
    bl = sub.add_parser("blocks", help="reusable circuit blocks: list | extract <spec> | add <block> | prove <block>")
    bl.add_argument("action", choices=["list", "extract", "add", "prove"])
    bl.add_argument("target", nargs="?", help="spec.json (extract) or block name (add/prove)")
    bl.add_argument("--name", help="extract: name of the new block")
    bl.add_argument("--block", help="extract: block title in the spec / schematic")
    bl.add_argument("--refs", help="extract: comma-separated refs instead of a block title")
    bl.add_argument("--into", help="add: spec.json to add the block to")
    bl.add_argument("--map", action="append", help="add: PORT=NET (repeatable)")
    bl.add_argument("--board")
    bl.add_argument("--rev")
    bl.add_argument("--by")
    bl.add_argument("--notes")
    bl.set_defaults(fn=cmd_blocks)
    ls = sub.add_parser("lesson", help="record a lesson learned (knowledge + benchmark case skeleton)")
    ls.add_argument("action", choices=["add"])
    ls.add_argument("--title", required=True)
    ls.add_argument("--board", required=True, help="board and revision where it was seen")
    ls.add_argument("--symptom", required=True)
    ls.add_argument("--cause", required=True)
    ls.add_argument("--fix", required=True)
    ls.add_argument("--keywords", required=True, help="comma-separated part numbers / net names it applies to")
    ls.add_argument("--rule", help="hwtool rule id that catches it, if any")
    ls.set_defaults(fn=cmd_lesson)
    vf = sub.add_parser("verify", help="run KiCad's own ERC / DRC (needs KiCad's kicad-cli)")
    vf.add_argument("inputs", nargs="+", help=".kicad_sch / .kicad_pcb files or folders")
    vf.add_argument("-o", "--output")
    vf.set_defaults(fn=cmd_verify)
    bc = sub.add_parser("bom-check", help="BOM sourcing health (offline; --online adds Mouser stock/lifecycle)")
    bc.add_argument("input", help="spec.json, schematic, netlist or BOM")
    bc.add_argument("--online", action="store_true", help="query Mouser (needs MOUSER_API_KEY; sends MPNs only)")
    bc.add_argument("--fab", help="fab profile (jlcpcb* also checks LCSC numbers)")
    bc.add_argument("--jlc-parts", help="JLCPCB parts list saved as CSV: in stock? Basic or Extended? (offline)")
    bc.add_argument("--boards", type=int, default=1, help="boards to build, for the stock check (default 1)")
    bc.add_argument("-o", "--output")
    bc.set_defaults(fn=cmd_bomcheck)
    be = sub.add_parser("bench", help="measure the reviewer on the benchmark cases (default: repo bench/)")
    be.add_argument("folder", nargs="?")
    be.set_defaults(fn=cmd_bench)
    pn = sub.add_parser("pins", help="verify IC/transistor pinouts against the official KiCad symbol library")
    pn.add_argument("input", help="spec.json or a schematic/netlist")
    pn.add_argument("--offline", action="store_true", help="use only local KiCad / cached libraries")
    pn.add_argument("--pinmap", help="datasheet pin map file or folder (default: datasheets/pinmaps/)")
    pn.set_defaults(fn=cmd_pins)
    rq = sub.add_parser("reqs", help="requirements: init | check <design> (validates, writes traceability.md)")
    rq.add_argument("action", choices=["init", "check"])
    rq.add_argument("target", help="design folder (designs/<project>) or its requirements.json")
    rq.add_argument("-o", "--output", help="traceability report (default <design>/traceability.md)")
    rq.set_defaults(fn=cmd_reqs)
    tp = sub.add_parser("testplan", help="bring-up and test plan from the spec + requirements.json")
    tp.add_argument("target", help="design folder (designs/<project>)")
    tp.add_argument("-o", "--output", help="default <design>/bringup_test_plan.md")
    tp.set_defaults(fn=cmd_testplan)
    ex = sub.add_parser("example", help="print a complete reference spec.json to start a new design from")
    ex.add_argument("-o", "--output", help="write to this file instead of the screen")
    ex.set_defaults(fn=cmd_example)
    dr = sub.add_parser("doctor", help="check the installation (Python, KiCad, footprint cache) and self-test")
    dr.set_defaults(fn=cmd_doctor)
    kp = sub.add_parser("kicad-plugin", help="install the 'Review with hwtool' button into KiCad's PCB editor")
    kp.add_argument("--dest", help="KiCad scripting plugin folder (default: the newest KiCad version found)")
    kp.add_argument("--list", action="store_true", help="only list the KiCad version folders found")
    kp.add_argument("--ipc", action="store_true",
                    help="install the IPC API plugin (KiCad 9+; default for KiCad 11+, where SWIG plugins are gone)")
    kp.set_defaults(fn=lambda a: __import__("hwtool.kicad_plugin", fromlist=["main"]).main(a.dest, a.list, a.ipc))
    a = ap.parse_args(argv)
    return a.fn(a)
