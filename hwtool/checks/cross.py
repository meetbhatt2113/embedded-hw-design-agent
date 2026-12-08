"""Schematic <-> PCB consistency."""
from ..classify import kind
from . import Finding


def run(designs):
    sch = [d for d in designs if d.has_connectivity and not d.has_layout]
    pcb = [d for d in designs if d.has_layout]
    out = []
    for s in sch:
        for p in pcb:
            sr = {r for r, c in s.components.items() if kind(c) not in ("virtual",)}
            pr = {r for r, c in p.components.items() if kind(c) not in ("virtual", "mechanical")}
            miss = sorted(sr - pr - {r for r in sr if kind(s.components[r]) == "mechanical"})
            extra = sorted(pr - sr)
            if miss:
                out.append(Finding("X001", "error", f"{len(miss)} schematic part(s) missing on PCB",
                                   ", ".join(miss[:40]), "Update PCB from schematic (KiCad F8 / Altium ECO).", miss))
            if extra:
                out.append(Finding("X001", "warning", f"{len(extra)} PCB footprint(s) not in schematic",
                                   ", ".join(extra[:40]), "Delete them or add them to the schematic.", extra))
            diff = [r for r in sorted(sr & pr) if s.components[r].value and p.components[r].value
                    and s.components[r].value != p.components[r].value]
            if diff:
                out.append(Finding("X002", "warning", f"{len(diff)} value mismatch(es) schematic vs PCB",
                                   "; ".join(f"{r}: {s.components[r].value} vs {p.components[r].value}" for r in diff[:20]),
                                   "Update PCB from schematic.", diff))
            fpd = [r for r in sorted(sr & pr) if s.components[r].footprint and p.components[r].footprint
                   and s.components[r].footprint.split(":")[-1] != p.components[r].footprint.split(":")[-1]]
            if fpd:
                out.append(Finding("X003", "warning", f"{len(fpd)} footprint mismatch(es) schematic vs PCB",
                                   "; ".join(f"{r}: {s.components[r].footprint} vs {p.components[r].footprint}"
                                             for r in fpd[:20]), "Update PCB from schematic.", fpd))
    return out
