"""P02x high-voltage spacing: copper of HV nets (hwtool.json "hv_nets") against all other copper on the same layer.

Required distance = max(clearance, creepage) because on a bare PCB surface the creepage path equals the air gap
unless you mill a slot. Tables (simplified, conservative; confirm with the standard that applies to your product):
* functional insulation: IPC-2221B Table 6-1, B2 (external conductors, uncoated, sea level-3050 m), on the
  voltage difference between the nets;
* basic / reinforced insulation to everything that is not HV (SELV/logic): IEC 60664-1 style creepage for
  pollution degree 2, material group IIIb (CTI 100-175, typical FR-4), and clearance for overvoltage category II
  mains, altitude <= 2000 m. Reinforced = 2 x basic.
Pad pairs of the same component are skipped (that spacing is the part's own rating, e.g. relay coil to contact).
Copper is modelled as capsules (track segments; pads as a segment along their long side). Zones/pours are not
included - check pour clearances in the EDA DRC with a rule for the HV net class.
"""
import math
from collections import defaultdict

from . import Finding

IPC_B2 = [(15, 0.1), (30, 0.1), (50, 0.6), (100, 0.6), (150, 0.6), (170, 1.25), (250, 1.25), (300, 1.25),
          (500, 2.5)]
# working voltage Vrms -> (creepage basic mm, clearance basic mm)
IEC_BASIC = [(50, 1.2, 0.2), (100, 1.4, 0.5), (150, 1.6, 0.5), (250, 2.5, 1.5), (300, 3.2, 1.5), (400, 4.0, 3.0),
             (600, 6.3, 3.0), (800, 8.0, 5.5), (1000, 10.0, 5.5)]


def ipc_functional(v_peak):
    for lim, d in IPC_B2:
        if v_peak <= lim:
            return d
    return 2.5 + (v_peak - 500) * 0.005


def iec_required(v_rms, insulation):
    row = next((r for r in IEC_BASIC if v_rms <= r[0]), None)
    creep, clear = (row[1], row[2]) if row else (v_rms / 100.0, 8.0)
    d = max(creep, clear)
    return d * (2 if insulation == "reinforced" else 1)


def _capsules(d):
    """[(net, layer set, (x1, y1, x2, y2), radius, ref)] for every copper object."""
    out = []
    for p in d.pads:
        a = math.radians(getattr(p, "rot", 0.0))
        long_, short = (p.w, p.h) if p.w >= p.h else (p.h, p.w)
        ang = a if p.w >= p.h else a + math.pi / 2
        hl = (long_ - short) / 2
        dx, dy = hl * math.cos(ang), -hl * math.sin(ang)
        layers = {"*"} if (not p.layers or any(l.startswith("*") for l in p.layers)) else set(p.layers)
        out.append((p.net, layers, (p.x - dx, p.y - dy, p.x + dx, p.y + dy), short / 2, p.ref))
    for t in d.tracks:
        out.append((t.net, {t.layer}, (t.x1, t.y1, t.x2, t.y2), t.width / 2, ""))
    for v in d.vias:
        out.append((v.net, {"*"}, (v.x, v.y, v.x, v.y), v.size / 2, ""))
    return out


def _seg_seg(a, b):
    def pt_seg(px, py, x1, y1, x2, y2):
        dx, dy = x2 - x1, y2 - y1
        L = dx * dx + dy * dy
        t = 0 if L == 0 else max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / L))
        return math.hypot(px - x1 - t * dx, py - y1 - t * dy)
    (ax1, ay1, ax2, ay2), (bx1, by1, bx2, by2) = a, b
    return min(pt_seg(ax1, ay1, *b), pt_seg(ax2, ay2, *b), pt_seg(bx1, by1, *a), pt_seg(bx2, by2, *a))


def run(d):
    hv = getattr(d, "hv_nets", {}) or {}
    if not hv or not d.has_layout:
        return []
    caps = _capsules(d)
    hv_caps = [c for c in caps if c[0] in hv]
    if not hv_caps:
        return [Finding("P020", "info", "HV nets declared but no HV copper found on the board",
                        ", ".join(sorted(hv)[:10]), "Check the hv_nets patterns in hwtool.json.")]
    worst = {}  # (hv net, other net) -> (gap, required, where)
    grid = defaultdict(list)
    cell = 10.0
    for c in caps:
        x1, y1, x2, y2 = c[2]
        r = c[3] + 15
        for gx in range(int((min(x1, x2) - r) // cell), int((max(x1, x2) + r) // cell) + 1):
            for gy in range(int((min(y1, y2) - r) // cell), int((max(y1, y2) + r) // cell) + 1):
                grid[(gx, gy)].append(c)
    for h in hv_caps:
        net, layers, seg, rad, ref = h
        spec = hv[net]
        x1, y1, x2, y2 = seg
        cands = set()
        for gx in range(int(min(x1, x2) // cell), int(max(x1, x2) // cell) + 1):
            for gy in range(int(min(y1, y2) // cell), int(max(y1, y2) // cell) + 1):
                cands.update(id(c) for c in grid[(gx, gy)])
        for o in caps:
            if id(o) not in cands or o[0] == net or not o[0]:
                continue
            if ref and o[4] == ref:  # pad-to-pad inside one part: covered by the part's own insulation rating
                continue
            if not ("*" in layers or "*" in o[1] or layers & o[1]):
                continue
            other = hv.get(o[0])
            if other:  # HV to HV (e.g. L to N): functional insulation on the difference
                v_peak = (spec["v"] + other["v"]) * math.sqrt(2)
                need = ipc_functional(v_peak)
                ins = "functional"
            else:
                ins = spec.get("insulation", "functional")
                need = ipc_functional(spec["v"] * math.sqrt(2)) if ins == "functional" else iec_required(spec["v"], ins)
            gap = _seg_seg(seg, o[2]) - rad - o[3]
            if gap < need - 1e-3:
                key = tuple(sorted((net, o[0])))
                where = "/".join(x for x in (ref, o[4]) if x) or "tracks"
                if key not in worst or gap < worst[key][0]:
                    worst[key] = (gap, need, where, ins, (x1 + x2) / 2, (y1 + y2) / 2)
    if not worst:
        return []
    items = sorted(worst.items(), key=lambda kv: kv[1][0] - kv[1][1])
    detail = "; ".join(f"{a} <-> {b}: {max(g, 0):.2f} mm < {n:.2f} mm ({ins}, at {w}, ~({x:.1f}, {y:.1f}))"
                       for (a, b), (g, n, w, ins, x, y) in items[:20])
    nets = sorted({n for k in worst for n in k})
    return [Finding("P021", "error", f"{len(worst)} HV spacing violation(s) (creepage/clearance)",
                    detail + ". Too little spacing means arcing, tracking over time and a failed safety test.",
                    "Increase the copper-to-copper distance to the value shown, or add a milled slot (>= 1 mm wide) "
                    "between HV and low-voltage copper; give the HV net class this clearance in the EDA rules.",
                    [], nets)]
