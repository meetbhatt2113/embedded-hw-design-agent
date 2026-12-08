"""Bill of materials CSV (any tool: Altium, KiCad, OrCAD, Excel 'Save as CSV')."""
import csv
import io
import re
from pathlib import Path

from ..model import Design

_ALIASES = {
    "ref": ("designator", "designators", "reference", "references", "ref", "refdes", "ref des", "part reference",
            "reference designator"),
    "value": ("value", "comment", "val", "values"),
    "footprint": ("footprint", "package", "pcb footprint", "case", "case/package", "footprint name"),
    "mpn": ("mpn", "manufacturer part number", "mfr part", "mfr. part #", "manufacturer_part_number", "part number",
            "mfr part number", "manufacturer pn"),
    "description": ("description", "desc"),
    "qty": ("qty", "quantity", "count"),
}


def _expand(cell):
    refs = []
    for tok in re.split(r"[,;\s]+", cell.strip()):
        m = re.fullmatch(r"([A-Za-z_]+)(\d+)-(?:[A-Za-z_]+)?(\d+)", tok)
        if m:
            refs += [f"{m.group(1)}{i}" for i in range(int(m.group(2)), int(m.group(3)) + 1)]
        elif tok:
            refs.append(tok)
    return refs


def load_bom(path, text):
    d = Design(name=Path(path).stem, source=str(path), fmt="bom_csv", has_connectivity=False)
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(io.StringIO(text), dialect))
    hdr_i, cols = None, {}
    for i, row in enumerate(rows[:30]):
        low = [c.strip().lower() for c in row]
        found = {k: low.index(a) for k, al in _ALIASES.items() for a in al if a in low}
        if "ref" in found:
            hdr_i, cols = i, found
            break
    if hdr_i is None:
        raise ValueError("BOM CSV: no Designator/Reference column found")
    for row in rows[hdr_i + 1:]:
        if len(row) <= cols["ref"]:
            continue
        refs = _expand(row[cols["ref"]])
        get = lambda k: row[cols[k]].strip() if k in cols and cols[k] < len(row) else ""
        qty = get("qty")
        if qty.isdigit() and refs and int(qty) != len(refs):
            d.notes.append(f"BOM line '{row[cols['ref']]}' has Qty {qty} but {len(refs)} designators.")
        for ref in refs:
            if ref in d.components:
                d.duplicate_refs.append(ref)
            c = d.comp(ref)
            c.value, c.footprint, c.mpn, c.description = get("value"), get("footprint"), get("mpn"), get("description")
    return d
