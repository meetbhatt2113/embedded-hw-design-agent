"""BOM health: sourcing risks per line item.

Offline (always): missing MPN, parts-library status (banned / NRND / EOL / unverified), no second source for
active parts, no LCSC number when assembling at JLCPCB.
Online (opt-in, --online): Mouser Search API for stock, lifecycle and price - needs MOUSER_API_KEY (free key from
mouser.com/api-hub). Only manufacturer part numbers are sent; no design data.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import urllib.request
from collections import OrderedDict

from .classify import kind
from . import parts as partslib

PASSIVE = ("resistor", "capacitor", "inductor", "ferrite")
SKIP = ("virtual", "mechanical", "testpoint")
MOUSER_URL = "https://api.mouser.com/api/v1/search/partnumber?apiKey={key}"


def mouser_lookup(mpn, key, timeout=20):
    """-> dict(stock, lifecycle, price_100, manufacturer) or {'error': ...}. Untested without a key."""
    body = json.dumps({"SearchByPartRequest": {"mouserPartNumber": mpn, "partSearchOptions": "Exact"}}).encode()
    req = urllib.request.Request(MOUSER_URL.format(key=key), data=body, method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "hwtool"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)[:120]}
    if data.get("Errors"):
        return {"error": "; ".join(str(e.get("Message", e)) for e in data["Errors"])[:120]}
    found = (data.get("SearchResults") or {}).get("Parts") or []
    found = [p for p in found if (p.get("ManufacturerPartNumber") or "").upper() == mpn.upper()] or found
    if not found:
        return {"error": "not found at Mouser"}
    p = found[0]
    price = ""
    breaks = sorted(p.get("PriceBreaks") or [], key=lambda b: b.get("Quantity", 0))
    for b in breaks:
        if b.get("Quantity", 0) <= 100:
            price = f"{b.get('Price', '')}"
    stock = p.get("AvailabilityInStock") or re.sub(r"\D", "", p.get("Availability") or "") or "0"
    return {"stock": int(stock) if str(stock).isdigit() else stock, "lifecycle": p.get("LifecycleStatus") or "Active",
            "price_100": price, "manufacturer": p.get("Manufacturer", "")}


def check(design, cfg=None, online=False, fab=None):
    """-> (rows, problems). rows: one per BOM line (grouped by MPN/value)."""
    lib = partslib.load(cfg)
    key = os.environ.get("MOUSER_API_KEY", "")
    lines = OrderedDict()
    for ref, c in sorted(design.components.items()):
        k = kind(c)
        if k in SKIP or c.dnp:
            continue
        ident = c.mpn or (c.value if k not in PASSIVE else f"{c.value}|{c.footprint}")
        lines.setdefault(ident, {"refs": [], "c": c, "kind": k})["refs"].append(ref)
    rows, problems = [], []
    for ident, ln in lines.items():
        c, k = ln["c"], ln["kind"]
        e = lib.lookup(c)
        issues = []
        if not c.mpn and k not in PASSIVE:
            issues.append("no MPN")
        if e:
            st = (e.get("status") or "unverified").lower()
            if st in ("banned", "nrnd", "eol"):
                issues.append(f"library status {st.upper()}")
            elif st != "approved":
                issues.append("not verified in library")
            if k not in PASSIVE and not e.get("second_source"):
                issues.append("no second source")
        elif k not in PASSIVE:
            issues.append("not in parts library")
        if fab and fab.startswith("jlcpcb") and not c.props.get("lcsc") and not (e or {}).get("lcsc"):
            issues.append("no LCSC number")
        online_info = {}
        if online and c.mpn:
            if not key:
                online_info = {"error": "MOUSER_API_KEY not set"}
            else:
                online_info = mouser_lookup(c.mpn, key)
                lc = str(online_info.get("lifecycle", "")).lower()
                if any(w in lc for w in ("end of life", "obsolete", "not recommended", "nrnd")):
                    issues.append(f"Mouser lifecycle: {online_info['lifecycle']}")
                if isinstance(online_info.get("stock"), int) and online_info["stock"] < 10 * len(ln["refs"]):
                    issues.append(f"low stock ({online_info['stock']})")
        rows.append({"refs": ln["refs"], "qty": len(ln["refs"]), "value": c.value, "mpn": c.mpn,
                     "footprint": c.footprint, "status": (e or {}).get("status", "-"), "issues": issues,
                     **{k2: v for k2, v in online_info.items()}})
        if issues:
            problems.append((ln["refs"], c.mpn or c.value, issues))
    return rows, problems


def to_markdown(name, rows, online, jlc_extended=None):
    jlc = jlc_extended is not None
    o = [f"# BOM health - {name}", "", "| Refs | Qty | Value | MPN | Library | " +
         ("Stock | Lifecycle | Price@100 | " if online else "") + ("JLC type | JLC stock | " if jlc else "") +
         "Issues |",
         "|---|---|---|---|---|" + ("---|---|---|" if online else "") + ("---|---|" if jlc else "") + "---|"]
    for r in rows:
        refs = ", ".join(r["refs"][:6]) + (" ..." if len(r["refs"]) > 6 else "")
        extra = (f"{r.get('stock', r.get('error', '-'))} | {r.get('lifecycle', '-')} | {r.get('price_100', '-')} | "
                 if online else "")
        if jlc:
            extra += f"{r.get('jlc_type', '-')} | {r.get('jlc_stock', '-')} | "
        o.append(f"| {refs} | {r['qty']} | {r['value'].replace('|', '/')} | {r['mpn'] or '-'} | {r['status']} | "
                 f"{extra}{'; '.join(r['issues']) or 'OK'} |")
    n = sum(1 for r in rows if r["issues"])
    o += ["", f"{len(rows)} BOM lines, {n} with sourcing issues."]
    if jlc:
        o.append(f"JLCPCB: {jlc_extended} Extended part(s); each unique Extended part adds a loading fee per order "
                 "(Basic parts do not). Stock is from the parts list file, so download a fresh one before ordering.")
    if not online:
        o.append("Run with --online (and MOUSER_API_KEY set) for stock, lifecycle and price.")
    return "\n".join(o)


# ---- JLCPCB assembly parts list (offline) -------------------------------------------------------------------------
# JLCPCB has no public parts API; its parts list can be downloaded from the website (save it as CSV). Column names
# differ between exports, so the common spellings are accepted.
JLC_COLUMNS = {
    "lcsc": ("lcsc part", "lcsc part #", "lcsc", "lcsc part number", "c number", "jlcpcb part #"),
    "mpn": ("mfr.part", "mfr.part #", "mfr part", "mfr. part", "manufacturer part", "manufacturer part number", "mpn"),
    "type": ("library type", "type", "library", "basic/extended"),
    "stock": ("stock", "stock qty", "qty in stock", "inventory"),
}


def load_jlc_parts(path):
    """-> {"lcsc": {C-number: part}, "mpn": {MPN upper: part}} from a JLCPCB parts list CSV."""
    import csv
    text = Path(path).read_text(encoding="utf-8-sig", errors="replace")
    reader = csv.DictReader(text.splitlines())
    cols = {}
    for field in reader.fieldnames or []:
        low = field.strip().lower()
        for key, names in JLC_COLUMNS.items():
            if key not in cols and low in names:
                cols[key] = field
    if "lcsc" not in cols and "mpn" not in cols:
        raise SystemExit(f"{path}: no 'LCSC Part' or 'MFR.Part' column found (columns: {reader.fieldnames})")
    by_lcsc, by_mpn = {}, {}
    for row in reader:
        part = {"lcsc": (row.get(cols.get("lcsc"), "") or "").strip().upper(),
                "mpn": (row.get(cols.get("mpn"), "") or "").strip(),
                "type": (row.get(cols.get("type"), "") or "").strip().capitalize() or "?"}
        stock = (row.get(cols.get("stock"), "") or "").replace(",", "").strip()
        part["stock"] = int(float(stock)) if stock.replace(".", "", 1).isdigit() else None
        if part["lcsc"]:
            by_lcsc[part["lcsc"]] = part
        if part["mpn"]:
            by_mpn.setdefault(part["mpn"].upper(), part)
    return {"lcsc": by_lcsc, "mpn": by_mpn}


def check_jlc(rows, design, jlc, boards=1):
    """Adds jlc_* fields and issues to bom rows; -> number of Extended parts (each adds a loading fee)."""
    extended = 0
    for r in rows:
        c = design.components[r["refs"][0]]
        lcsc = str(c.props.get("lcsc") or "").strip().upper()
        part = jlc["lcsc"].get(lcsc) if lcsc else None
        if part is None and r["mpn"]:
            part = jlc["mpn"].get(r["mpn"].upper())
        if part is None:
            if lcsc or r["mpn"]:
                r["issues"].append("not in the JLCPCB parts list")
            r["jlc_type"], r["jlc_stock"] = "-", "-"
            continue
        r["jlc_type"], r["jlc_stock"] = part["type"], part["stock"] if part["stock"] is not None else "?"
        if part["type"].lower() == "extended":
            extended += 1
        if part["stock"] is not None and part["stock"] < r["qty"] * boards:
            r["issues"].append(f"JLCPCB stock {part['stock']} < {r['qty'] * boards} needed")
        if not lcsc and part["lcsc"]:
            r["issues"] = [i for i in r["issues"] if i != "no LCSC number"] + [f"add LCSC number {part['lcsc']}"]
    return extended
