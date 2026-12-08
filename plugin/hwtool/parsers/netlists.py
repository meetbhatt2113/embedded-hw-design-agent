"""Text netlists exported by other EDA tools.

* Protel / Altium netlist (.NET)      - Altium Designer: Design > Netlist For Project > Protel
* Telesis / Allegro netlist (.net)    - OrCAD Capture / Cadence Allegro / many others
* PADS-PCB ASCII netlist (.asc/.net)  - PADS, DipTrace, EasyEDA export, OrCAD
"""
import re
from pathlib import Path

from ..model import Design


def load_protel(path, text):
    d = Design(name=Path(path).stem, source=str(path), fmt="protel_netlist (Altium)", has_connectivity=True)
    lines = [l.strip() for l in text.splitlines()]
    i = 0
    while i < len(lines):
        if lines[i] == "[":
            body = []
            i += 1
            while i < len(lines) and lines[i] != "]":
                body.append(lines[i])
                i += 1
            body = [b for b in body]
            if body and body[0]:
                ref = body[0]
                if ref in d.components:
                    d.duplicate_refs.append(ref)
                c = d.comp(ref)
                c.footprint = body[1] if len(body) > 1 else ""
                c.value = body[2] if len(body) > 2 else ""
        elif lines[i] == "(":
            body = []
            i += 1
            while i < len(lines) and lines[i] != ")":
                if lines[i]:
                    body.append(lines[i])
                i += 1
            if body:
                net = body[0]
                for node in body[1:]:
                    if "-" in node:
                        ref, pin = node.split("-", 1)
                        d.connect(net, ref, pin)
        i += 1
    return d


def _unq(s):
    s = s.strip()
    return s[1:-1] if len(s) >= 2 and s[0] == s[-1] == "'" else s


def load_telesis(path, text):
    d = Design(name=Path(path).stem, source=str(path), fmt="telesis_netlist (OrCAD/Allegro)", has_connectivity=True)
    section, buf = None, ""
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("$"):
            section = line.upper().split()[0]
            continue
        if not line:
            continue
        buf += " " + line
        if buf.rstrip().endswith(","):
            buf = buf.rstrip()[:-1]
            continue
        entry, buf = buf.strip(), ""
        if ";" not in entry:
            continue
        left, right = entry.split(";", 1)
        if section == "$PACKAGES":
            parts = [_unq(p) for p in left.split("!")]
            fp, value = parts[0], parts[-1] if len(parts) > 1 else ""
            for ref in re.split(r"[\s,]+", right.strip()):
                if ref:
                    c = d.comp(ref)
                    c.footprint, c.value = fp, value
        elif section == "$NETS":
            net = _unq(left)
            for node in re.split(r"[\s,]+", right.strip()):
                if "." in node:
                    ref, pin = node.split(".", 1)
                    d.connect(net, ref, pin)
    return d


def load_pads(path, text):
    d = Design(name=Path(path).stem, source=str(path), fmt="pads_netlist", has_connectivity=True)
    section, net = None, None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        up = line.upper()
        if up.startswith("*SIGNAL*"):
            section, net = "NET", line.split(None, 1)[1].strip() if len(line.split(None, 1)) > 1 else "?"
            continue
        if up.startswith("*PART*"):
            section = "PART"
            continue
        if up.startswith("*NET*"):
            section = "NET"
            continue
        if up.startswith("*"):
            section = None if up.startswith("*END") else section
            continue
        if section == "PART":
            toks = line.split()
            ref = toks[0]
            if ref in d.components:
                d.duplicate_refs.append(ref)
            c = d.comp(ref)
            if len(toks) > 1:
                part = toks[1]
                if "@" in part:
                    c.value, c.footprint = part.split("@", 1)
                else:
                    c.footprint = part
        elif section == "NET" and net:
            for node in line.split():
                if "." in node:
                    ref, pin = node.split(".", 1)
                    d.connect(net, ref, pin)
    return d
