"""BOM health: sourcing risks per line item.

Offline (always): missing MPN, parts-library status (banned / NRND / EOL / unverified), no second source for
active parts, no LCSC number when assembling at JLCPCB.
Online (opt-in, --online): Mouser Search API for stock, lifecycle and price - needs MOUSER_API_KEY (free key from
mouser.com/api-hub). Only manufacturer part numbers are sent; no design data.
"""
from __future__ import annotations

import json
import os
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


def to_markdown(name, rows, online):
    o = [f"# BOM health - {name}", "", "| Refs | Qty | Value | MPN | Library | " +
         ("Stock | Lifecycle | Price@100 | " if online else "") + "Issues |",
         "|---|---|---|---|---|" + ("---|---|---|" if online else "") + "---|"]
    for r in rows:
        refs = ", ".join(r["refs"][:6]) + (" ..." if len(r["refs"]) > 6 else "")
        extra = (f"{r.get('stock', r.get('error', '-'))} | {r.get('lifecycle', '-')} | {r.get('price_100', '-')} | "
                 if online else "")
        o.append(f"| {refs} | {r['qty']} | {r['value'].replace('|', '/')} | {r['mpn'] or '-'} | {r['status']} | "
                 f"{extra}{'; '.join(r['issues']) or 'OK'} |")
    n = sum(1 for r in rows if r["issues"])
    o += ["", f"{len(rows)} BOM lines, {n} with sourcing issues."]
    if not online:
        o.append("Run with --online (and MOUSER_API_KEY set) for stock, lifecycle and price.")
    return "\n".join(o)
