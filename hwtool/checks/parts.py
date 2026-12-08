"""B01x: parts against the company parts library (status, pinout, footprint)."""
from ..classify import kind
from .. import parts as partslib
from . import Finding

CHECKED_KINDS = ("ic", "transistor", "diode", "tvs", "led", "crystal", "connector", "switch", "fuse", "ferrite",
                 "inductor", "battery")


def run(designs, cfg):
    lib = partslib.load(cfg)
    if not len(lib):
        return []
    out = []
    has_logical = any(d.has_connectivity and not d.has_layout for d in designs)
    for d in designs:
        if not d.has_connectivity and d.fmt != "bom_csv":
            continue
        if d.has_layout and has_logical:  # schematic + board: report parts once, from the schematic
            continue
        unknown, unverified, nrnd, banned = [], [], [], []
        for ref, c in sorted(d.components.items()):
            k = kind(c)
            if k not in CHECKED_KINDS:
                continue
            e = lib.lookup(c)
            if e is None:
                unknown.append(ref)
                continue
            st = (e.get("status") or "unverified").lower()
            if st == "banned":
                banned.append(f"{ref} ({e['mpn']}: {e.get('notes', '') or 'banned'})")
            elif st in ("nrnd", "eol"):
                nrnd.append(f"{ref} ({e['mpn']} {st.upper()})")
            elif st != "approved" or not e.get("verified_by"):
                unverified.append(ref)
            mism = compare_pins(c, e) if not d.has_layout else []
            if mism:
                out.append(Finding("B013", "error", f"{ref} pinout differs from the parts library ({e['mpn']})",
                                   "; ".join(f"pin {n}: design '{a}' vs library '{b}'" for n, a, b in mism[:12]) +
                                   (" ..." if len(mism) > 12 else "") +
                                   f". Library entry verified by {e.get('verified_by') or 'nobody yet'}.",
                                   "Correct the pin numbers in the schematic/spec (or fix the library entry if it "
                                   "is the one that is wrong, with a datasheet reference).", [ref], source=d.name))
            fp_lib = (e.get("footprint") or "").split(":")[-1]
            fp_des = (c.footprint or "").split(":")[-1]
            if fp_lib and fp_des and fp_lib.upper() != fp_des.upper():
                out.append(Finding("B014", "warning", f"{ref} footprint differs from the parts library",
                                   f"Design: {c.footprint}; library ({e['mpn']}): {e['footprint']}.",
                                   "Use the library footprint unless the package was deliberately changed.", [ref],
                                   source=d.name))
        if banned:
            out.append(Finding("B011", "error", f"{len(banned)} banned part(s) used", "; ".join(banned),
                               "Replace with an approved alternative from the parts library.",
                               [b.split(" ")[0] for b in banned], source=d.name))
        if nrnd:
            out.append(Finding("B012", "warning", f"{len(nrnd)} part(s) not recommended for new designs / end of life",
                               "; ".join(nrnd), "Choose an active part (see second_source in the library).",
                               [b.split(" ")[0] for b in nrnd], source=d.name))
        if unverified:
            out.append(Finding("B015", "info", f"{len(unverified)} part(s) in the library but not yet verified",
                               ", ".join(unverified[:40]),
                               "Have someone check pinout and footprint against the datasheet, then "
                               "`hwtool parts approve <MPN> --by <name>`.", unverified, source=d.name))
        if unknown:
            out.append(Finding("B010", "info", f"{len(unknown)} part(s) not in the company parts library",
                               ", ".join(f"{r} ({d.components[r].mpn or d.components[r].value})" for r in unknown[:30]),
                               "Prefer library parts. For new parts: `hwtool parts import <spec.json>`, verify the "
                               "pinout, then approve.", unknown, source=d.name))
    return out


def compare_pins(c, e):
    return partslib.compare_pins(c, e)
