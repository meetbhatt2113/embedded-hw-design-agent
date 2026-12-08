"""Redlined review PDF: the design's schematic and layout drawings with every error/warning marked (numbered red
rings on the parts and net labels concerned), followed by the numbered findings list with problem and fix.

    hwtool redline <design folder or files> [-o review_redline.pdf] [--fab P]
"""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from .parsers import load_inputs

ALTIUM_SCH, ALTIUM_PCB = (".schdoc",), (".pcbdoc",)


def drawing_files(inputs):
    """(kicad schematics (roots), kicad boards, altium sheets, altium boards) found in the inputs."""
    from .verify import _roots
    ks, kp = _roots(inputs)
    asch, apcb = [], []
    for raw in inputs:
        p = Path(raw)
        if p.suffix.lower() == ".prjpcb":
            from .parsers.altium import project_documents
            s_, b_ = project_documents(p)
            asch += s_
            apcb += b_
            continue
        files = sorted(p.rglob("*")) if p.is_dir() else [p]
        prj = [f for f in files if f.suffix.lower() == ".prjpcb"]
        if prj and p.is_dir():
            from .parsers.altium import project_documents
            s_, b_ = project_documents(prj[0])
            asch += s_
            apcb += b_
            continue
        asch += [f for f in files if f.suffix.lower() in ALTIUM_SCH]
        apcb += [f for f in files if f.suffix.lower() in ALTIUM_PCB]
    return ks, kp, asch, apcb


def make(inputs, out, fab=None, config=None):
    from .cli import review_designs
    from .pdfgen import PDF, render_schematic, render_pcb, findings_pages
    designs = load_inputs(inputs, use_cli=False)
    findings, waived, fabp, cfg = review_designs(designs, inputs, fab, config)
    ordered = [f for f in findings if f.severity in ("error", "warning")] + \
              [f for f in findings if f.severity == "info"]
    numbered = list(enumerate(ordered, 1))
    marks = {"refs": defaultdict(list), "nets": defaultdict(list)}
    for n, f in numbered:
        if f.severity == "info":
            continue
        for r in f.refs or []:
            marks["refs"][r].append(n)
        for net in f.nets or []:
            marks["nets"][net].append(n)
    title = " + ".join(d.name for d in designs) or "design"
    pdf = PDF(f"{title} redline review")
    ks, kp, asch, apcb = drawing_files(inputs)
    for f in ks:
        render_schematic(f, None, marks, pdf)
    for f in kp:
        render_pcb(f, None, fabp, marks, pdf)
    if asch or apcb:
        from . import altium_pdf
        if asch:
            altium_pdf.render_schdocs(asch, pdf, marks)
        for f in apcb:
            altium_pdf.render_pcbdoc(f, pdf, fabp, marks)
    findings_pages(pdf, title, numbered, waived)
    pdf.save(out)
    drawn = len(ks) + len(kp) + len(asch) + len(apcb)
    return out, len(numbered), drawn
