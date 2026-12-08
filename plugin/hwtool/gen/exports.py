"""Cross-tool exports: KiCad netlist, Protel netlist (Altium/PADS/OrCAD PCB import), BOM CSV."""
import csv
from collections import OrderedDict

from ..sexpr import quote as q
from .spec import natural_key


def write_kicad_net(d, path, sym_uuid=None):
    """KiCad s-expression netlist; Pcbnew: File > Import > Netlist."""
    o = ['(export (version "E")', f'  (design (source {q(d.name + ".kicad_sch")}) (tool "hwtool"))', "  (components"]
    for c in sorted(d.components.values(), key=lambda c: natural_key(c.ref)):
        info = getattr(sym_uuid, "pathinfo", {}).get(c.ref) if sym_uuid else None
        names, stamps, ts = info or ("/", "/", sym_uuid("sym", c.ref) if sym_uuid else "")
        o.append(f"    (comp (ref {q(c.ref)}) (value {q(c.value)}) (footprint {q(c.footprint)})"
                 f' (libsource (lib "hwgen") (part {q(c.ref)}) (description {q(c.description)}))'
                 f' (sheetpath (names {q(names)}) (tstamps {q(stamps)})) (tstamps {q(ts)}))')
    o.append("  )")
    o.append("  (nets")
    for i, (net, nodes) in enumerate(sorted(d.nets.items()), 1):
        o.append(f"    (net (code {q(i)}) (name {q(net)})")
        for ref, pin in nodes:
            p = d.components[ref].pins[pin]
            o.append(f"      (node (ref {q(ref)}) (pin {q(pin)}) (pinfunction {q(p.name)}) "
                     f"(pintype {q((p.type or 'passive').split('+')[0])}))")
        o.append("    )")
    o.append("  )\n)")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(o) + "\n")


def write_protel_net(d, path):
    """Protel 2 netlist - imports into Altium Designer, PADS, OrCAD PCB Editor, DipTrace, EasyEDA."""
    o = []
    for c in sorted(d.components.values(), key=lambda c: natural_key(c.ref)):
        fp = c.footprint.split(":")[-1]
        o += ["[", c.ref, fp, c.value, "", "", "]"]
    for net, nodes in sorted(d.nets.items()):
        o += ["(", net] + [f"{r}-{p}" for r, p in nodes] + [")"]
    with open(path, "w", encoding="utf-8", newline="\r\n") as fh:
        fh.write("\n".join(o) + "\n")


def write_bom(d, path):
    groups = OrderedDict()
    for c in sorted(d.components.values(), key=lambda c: natural_key(c.ref)):
        if c.ref.startswith("#"):
            continue
        groups.setdefault((c.value, c.footprint, c.mpn, c.dnp), []).append(c)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Item", "Qty", "Designator", "Value", "Footprint", "MPN", "Description", "DNP"])
        for i, ((val, fp, mpn, dnp), cs) in enumerate(groups.items(), 1):
            w.writerow([i, len(cs), ", ".join(c.ref for c in cs), val, fp, mpn, cs[0].description,
                        "DNP" if dnp else ""])
