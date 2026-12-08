from dataclasses import dataclass, field

SEV_ORDER = {"error": 0, "warning": 1, "info": 2}


@dataclass
class Finding:
    id: str
    severity: str  # error | warning | info
    title: str
    detail: str  # what is wrong and why it matters
    fix: str  # concrete solution
    refs: list = field(default_factory=list)
    nets: list = field(default_factory=list)
    source: str = ""


def run_checks(designs, fab):
    """Run schematic checks on connectivity sources and PCB checks on layouts; cross-check when both exist."""
    from . import schematic, pcb, cross

    if not isinstance(designs, (list, tuple)):
        designs = [designs]
    has_logical = any(d.has_connectivity and not d.has_layout for d in designs)
    out = []
    for d in designs:
        fs = []
        if d.has_connectivity and not (d.has_layout and has_logical):
            fs += schematic.run(d)
        elif not d.has_connectivity:
            fs += schematic.run_bom(d)
        if d.has_layout:
            fs += pcb.run(d, fab)
        for f in fs:
            f.source = d.name
        out += fs
    if len(designs) > 1:
        out += cross.run(designs)
    out.sort(key=lambda f: (SEV_ORDER.get(f.severity, 9), f.id))
    return out
