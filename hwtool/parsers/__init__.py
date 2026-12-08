"""Format auto-detection: load(path) -> Design."""
from pathlib import Path

from .kicad import load_kicad_net, load_kicad_sch, load_kicad_pcb
from .netlists import load_protel, load_telesis, load_pads
from .eagle import load_eagle
from .bom import load_bom
from .altium import load_altium, load_altium_project
from .cfb import is_cfb

FORMATS = [
    ("KiCad schematic", ".kicad_sch", "native, all hierarchical sheets"),
    ("KiCad board", ".kicad_pcb", "netlist + tracks, vias, zones, outline, placement"),
    ("KiCad netlist", ".net (s-expr)", "Eeschema: File > Export > Netlist"),
    ("KiCad project folder", "<dir> with .kicad_pro", "loads schematic + board and cross-checks them"),
    ("Altium schematic", ".SchDoc", "native (binary or ASCII); no export needed"),
    ("Altium board", ".PcbDoc", "native: netlist, tracks, arcs, vias, fills, pours, outline, stackup, placement"),
    ("Altium project", ".PrjPcb or <dir>", "merges every sheet into one netlist and cross-checks it with the PcbDoc"),
    ("Altium / Protel netlist", ".NET", "Altium: Design > Netlist For Project > Protel"),
    ("OrCAD / Allegro (Telesis)", ".net / .tel", "OrCAD Capture: Tools > Create Netlist > PCB (Allegro)"),
    ("PADS ASCII netlist", ".asc / .net", "PADS / DipTrace / EasyEDA / OrCAD export"),
    ("EAGLE / Fusion Electronics", ".sch / .brd (XML)", "native"),
    ("BOM", ".csv", "any tool; BOM-level checks only"),
    ("Schematic PDF / image", ".pdf .png .jpg", "reviewed visually by the hw-design-reviewer agent, not by hwtool"),
]

SUPPORTED_EXT = {".kicad_sch", ".kicad_pcb", ".net", ".tel", ".asc", ".sch", ".brd", ".csv", ".txt"}
ALTIUM_EXT = {".schdoc", ".pcbdoc"}


def load(path, use_cli=True):
    p = Path(path)
    ext = p.suffix.lower()
    if ext == ".kicad_sch":
        return load_kicad_sch(p, use_cli=use_cli)
    if ext == ".kicad_pcb":
        return load_kicad_pcb(p)
    if ext in ALTIUM_EXT:
        return load_altium(p)
    if ext == ".prjpcb":
        return load_altium_project(p)[0]
    with open(p, "rb") as fh:
        if is_cfb(fh.read(8)):
            return load_altium(p)
    text = p.read_text(encoding="utf-8", errors="replace")
    head = text.lstrip()[:4000]
    if ext == ".json" and '"components"' in text:  # hwtool spec: review it before generating anything
        import json
        from ..gen.spec import spec_to_design
        spec = json.loads(text)
        d, errors = spec_to_design(spec, p)
        d.fmt = "hwtool spec"
        d.notes += [f"spec: {e}" for e in errors]
        return d
    if head.startswith("(export"):
        return load_kicad_net(p, text)
    if head.startswith("<?xml") or head.startswith("<eagle"):
        return load_eagle(p, text)
    up = head.upper()
    if "$PACKAGES" in up or "$NETS" in up:
        return load_telesis(p, text)
    if "*PADS" in up or "*PART*" in up:
        return load_pads(p, text)
    if any(l.strip() == "[" for l in head.splitlines()) and "(" in head:
        return load_protel(p, text)
    if ext == ".csv" or ext == ".txt":
        return load_bom(p, text)
    raise ValueError(f"Unrecognised file format: {p.name}")


def _is_altium_dir(p):
    return not any(p.glob("*.kicad_pro")) and (any(p.glob("*.[Pp]rj[Pp]cb")) or any(
        f.suffix.lower() in ALTIUM_EXT for f in p.iterdir()))


def load_inputs(paths, use_cli=True):
    """Expand directories (KiCad projects) and load every file."""
    designs = []
    for raw in paths:
        p = Path(raw)
        if p.suffix.lower() == ".prjpcb" or (p.is_dir() and _is_altium_dir(p)):
            designs += load_altium_project(p)
        elif p.is_dir():
            pros = sorted(p.glob("*.kicad_pro"))
            files = []
            if pros:
                stem = pros[0].stem
                files = [f for f in (p / f"{stem}.kicad_sch", p / f"{stem}.kicad_pcb") if f.exists()]
            if not files:
                files = sorted(f for f in p.iterdir() if f.suffix.lower() in SUPPORTED_EXT)
            designs += [load(f, use_cli) for f in files]
        else:
            designs.append(load(p, use_cli))
    return designs
