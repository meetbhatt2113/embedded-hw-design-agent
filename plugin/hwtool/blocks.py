"""Library of reusable circuit blocks (blocks/<name>/block.json), so new designs start from circuits that
already worked instead of from scratch.

block.json:
{
  "name": "usb_c_sink_5v", "title": "USB-C 5 V sink input", "description": "...",
  "status": "draft" | "reviewed" | "proven",          # proven = built and tested on a real board
  "proven_on": [{"board": "esp32_relay", "rev": "B", "date": "...", "by": "...", "notes": "..."}],
  "ports": {"VBUS_OUT": "external net name used inside the block", ...},   # interface nets
  "components": [ ...spec components, nets named with the port names or internal names... ],
  "sources": ["knowledge/..md", "datasheet URLs"], "extracted_from": "designs/x/spec.json"
}

    hwtool blocks list
    hwtool blocks extract <spec.json> --block "<block title>" --name <name>   (or --refs R1,C2,U3)
    hwtool blocks add <name> --into <spec.json> [--map PORT=NET ...]
    hwtool blocks prove <name> --board <board> --rev <rev> --by <name> [--notes ...]
"""
from __future__ import annotations

import copy
import datetime
import json
import os
import re
from pathlib import Path

from .gen.spec import spec_to_design
from .classify import is_ground, is_power


def blocks_dir():
    if os.environ.get("HWTOOL_BLOCKS"):
        return Path(os.environ["HWTOOL_BLOCKS"])
    local = Path.cwd() / "blocks"
    return local if local.is_dir() else Path(__file__).resolve().parents[1] / "blocks"


def _nets_of(c):
    pins = c.get("pins")
    if isinstance(pins, dict):
        return list(pins.values())
    if isinstance(pins, list):
        return [p.get("net") for p in pins]
    return list(c.get("nets", []))


def _rename_nets(c, fn):
    c = copy.deepcopy(c)
    if isinstance(c.get("pins"), dict):
        c["pins"] = {k: fn(v) for k, v in c["pins"].items()}
    elif isinstance(c.get("pins"), list):
        for p in c["pins"]:
            p["net"] = fn(p.get("net"))
    if "nets" in c:
        c["nets"] = [fn(n) for n in c["nets"]]
    return c


def extract(spec_path, name, block_title=None, refs=None, title=None, folder=None):
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    comps = spec["components"]
    if refs:
        chosen = [c for c in comps if c["ref"] in set(refs)]
    else:
        if not any(c.get("block") for c in comps):  # no named blocks: use the schematic's automatic grouping
            from .gen.kicad_sch import _blocks
            d = spec_to_design(spec)[0]
            groups = dict(_blocks(d))
            if block_title not in groups:
                raise SystemExit(f"No block '{block_title}'. Blocks: {', '.join(groups)}")
            want = set(groups[block_title])
        else:
            want = {c["ref"] for c in comps if c.get("block") == block_title}
        chosen = [c for c in comps if c["ref"] in want]
    if not chosen:
        raise SystemExit("Nothing selected")
    inside = {c["ref"] for c in chosen}
    outside_nets = {n for c in comps if c["ref"] not in inside for n in _nets_of(c) if n not in (None, "NC")}
    ports = sorted({n for c in chosen for n in _nets_of(c) if n not in (None, "NC") and
                    (n in outside_nets or is_power(n) or is_ground(n))})
    block = {"name": name, "title": title or block_title or name,
             "description": f"Extracted from {Path(spec_path).as_posix()}",
             "status": "draft", "proven_on": [], "ports": {p: p for p in ports},
             "components": [{k: v for k, v in c.items() if k != "block"} for c in chosen],
             "sources": [], "extracted_from": Path(spec_path).as_posix(),
             "extracted_on": datetime.date.today().isoformat()}
    out = Path(folder or blocks_dir()) / name / "block.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(block, indent=2) + "\n", encoding="utf-8")
    return out, block


def load(name, folder=None):
    p = Path(folder or blocks_dir()) / name / "block.json"
    if not p.exists():
        raise SystemExit(f"No block '{name}' in {p.parent.parent}")
    return json.loads(p.read_text(encoding="utf-8")), p


def list_blocks(folder=None):
    folder = Path(folder or blocks_dir())
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*/block.json"))] \
        if folder.is_dir() else []


def add(name, spec_path, mapping=None, folder=None):
    """Insert a block into a spec: fresh reference designators, ports mapped to the design's nets, internal
    nets made unique. Returns the list of new refs."""
    block, _ = load(name, folder)
    spec_path = Path(spec_path)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    mapping = dict(mapping or {})
    used_refs = {c["ref"] for c in spec["components"]}
    used_nets = {n for c in spec["components"] for n in _nets_of(c) if n}
    nextnum = {}

    def new_ref(old):
        m = re.match(r"([A-Za-z_#]+)(\d*)", old)
        pre = m.group(1)
        n = nextnum.get(pre) or 1 + max([int(re.sub(r"\D", "", r) or 0) for r in used_refs
                                          if re.match(rf"{re.escape(pre)}\d+$", r)] or [0])
        while f"{pre}{n}" in used_refs:
            n += 1
        nextnum[pre] = n + 1
        used_refs.add(f"{pre}{n}")
        return f"{pre}{n}"

    ports = block.get("ports", {})
    internal = {n for c in block["components"] for n in _nets_of(c) if n and n not in ports and n != "NC"}
    rename = {}
    for n in internal:
        new, k = n, 2
        while new in used_nets:
            new = f"{n}_{k}"
            k += 1
        rename[n] = new
    for p, default in ports.items():
        rename[p] = mapping.get(p, default)
    added = []
    for c in block["components"]:
        c2 = _rename_nets(c, lambda n: rename.get(n, n) if n else n)
        c2["ref"] = new_ref(c["ref"])
        c2["block"] = block.get("title", name)
        if block.get("status") == "proven":
            c2.setdefault("notes", f"from proven block {name}")
        spec["components"].append(c2)
        added.append(c2["ref"])
    spec_path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    return added, rename


def prove(name, board, rev, by, notes="", folder=None):
    block, p = load(name, folder)
    block["status"] = "proven"
    block.setdefault("proven_on", []).append({"board": board, "rev": rev, "by": by, "notes": notes,
                                              "date": datetime.date.today().isoformat()})
    p.write_text(json.dumps(block, indent=2) + "\n", encoding="utf-8")
    return block
