"""Revision comparison (ECO review): what changed between two versions of a design, in any supported format.

Compares components (added / removed / value / footprint / MPN / DNP changes) and connectivity. Nets are matched
by their pin sets, so a net that was only renamed is reported as a rename, not as a removal plus an addition;
pins that moved between nets are listed per component pin.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class Diff:
    added: list = field(default_factory=list)
    removed: list = field(default_factory=list)
    changed: list = field(default_factory=list)      # (ref, field, old, new)
    renamed_nets: list = field(default_factory=list)  # (old, new)
    pin_moves: list = field(default_factory=list)    # (ref.pin, old net, new net)
    nets_added: list = field(default_factory=list)
    nets_removed: list = field(default_factory=list)

    def empty(self):
        return not any((self.added, self.removed, self.changed, self.renamed_nets, self.pin_moves,
                        self.nets_added, self.nets_removed))


AUTO_NET = re.compile(r"^(Net-\(|N\$\d+$|Net[A-Z]+\d+[A-Z]?_\w+$)")


def _real(net):
    """Named by a person (auto-generated names like Net-(R1-Pad2) / NetR1_2 are compared by their pins only)."""
    from .classify import is_unconnected
    return bool(net) and not is_unconnected(net) and not AUTO_NET.match(net)


def compare(old, new):
    df = Diff()
    oc, nc = old.components, new.components
    df.added = sorted(set(nc) - set(oc))
    df.removed = sorted(set(oc) - set(nc))
    for ref in sorted(set(oc) & set(nc)):
        a, b = oc[ref], nc[ref]
        for f in ("value", "footprint", "mpn"):
            va, vb = (getattr(a, f) or "").strip(), (getattr(b, f) or "").strip()
            if va and vb and va.split(":")[-1] != vb.split(":")[-1]:
                df.changed.append((ref, f, va, vb))
        if a.dnp != b.dnp:
            df.changed.append((ref, "dnp", str(a.dnp), str(b.dnp)))
    # nets: match by identical pin sets (renames), then report pin moves on common parts
    common = set(oc) & set(nc)

    def sets(d):
        return {n: frozenset((r, p) for r, p in nodes if r in common) for n, nodes in d.nets.items()}
    so, sn = sets(old), sets(new)
    by_pins_new = {}
    for n, s in sn.items():
        if len(s) > 1:
            by_pins_new.setdefault(s, n)
    for n, s in so.items():
        m = by_pins_new.get(s)
        if m and m != n and len(s) > 1 and _real(n) and _real(m):
            df.renamed_nets.append((n, m))
    from .classify import is_unconnected

    def connected(d):
        """(ref, pin) -> net for pins that connect to something else (unused pins count as unconnected)."""
        out = {}
        for n, nodes in d.nets.items():
            if is_unconnected(n) or len(nodes) < 2:
                continue
            for r, p in nodes:
                if r in common:
                    out[(r, p)] = n
        return out
    pin_old, pin_new = connected(old), connected(new)
    renamed = dict(df.renamed_nets)
    # compare connectivity by "who else is on my net" so auto-generated net names don't matter
    for key in sorted(set(pin_old) | set(pin_new)):
        na, nb = pin_old.get(key), pin_new.get(key)
        mates_o = (so.get(na, frozenset()) - {key}) if na else frozenset()
        mates_n = (sn.get(nb, frozenset()) - {key}) if nb else frozenset()
        if mates_o != mates_n:
            df.pin_moves.append((f"{key[0]}.{key[1]}", na or "(not connected)", nb or "(not connected)"))
    names_o = {n for n in old.nets if _real(n)}
    names_n = {n for n in new.nets if _real(n)}
    df.nets_added = sorted(names_n - names_o - set(renamed.values()))
    df.nets_removed = sorted(names_o - names_n - set(renamed))
    return df


def to_markdown(old, new, df):
    from .report import display_path
    o = [f"# Revision comparison", "", f"- **Old:** `{display_path(old.source)}` ({old.summary()})",
         f"- **New:** `{display_path(new.source)}` ({new.summary()})", ""]
    if df.empty():
        return "\n".join(o + ["No differences in parts or connectivity."])
    o += ["| Change | Count |", "|---|---|", f"| Parts added | {len(df.added)} |",
          f"| Parts removed | {len(df.removed)} |", f"| Part fields changed | {len(df.changed)} |",
          f"| Pins moved to a different net | {len(df.pin_moves)} |", f"| Nets renamed | {len(df.renamed_nets)} |",
          f"| Nets added / removed | {len(df.nets_added)} / {len(df.nets_removed)} |", ""]
    if df.added:
        o += ["## Parts added", ""] + [f"- {r}: {new.components[r].value} ({new.components[r].footprint})"
                                       for r in df.added] + [""]
    if df.removed:
        o += ["## Parts removed", ""] + [f"- {r}: {old.components[r].value}" for r in df.removed] + [""]
    if df.changed:
        o += ["## Part changes", "", "| Ref | Field | Old | New |", "|---|---|---|---|"]
        o += [f"| {r} | {f} | {a} | {b} |" for r, f, a, b in df.changed] + [""]
    if df.pin_moves:
        o += ["## Connectivity changes (pins whose net partners changed)", "", "| Pin | Old net | New net |",
              "|---|---|---|"] + [f"| {p} | {a} | {b} |" for p, a, b in df.pin_moves[:300]] + [""]
    if df.renamed_nets:
        o += ["## Nets renamed (same pins)", ""] + [f"- {a} -> {b}" for a, b in df.renamed_nets] + [""]
    if df.nets_added or df.nets_removed:
        o += ["## Net names", "", f"- Added: {', '.join(df.nets_added) or '-'}",
              f"- Removed: {', '.join(df.nets_removed) or '-'}", ""]
    o += ["Review every connectivity change against the ECO request: unexplained pin moves are the usual source "
          "of new bugs between revisions."]
    return "\n".join(o)
