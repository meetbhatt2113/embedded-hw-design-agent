"""Minimal S-expression reader used by KiCad files (.kicad_sch, .kicad_pcb, .net)."""
import re

_TOK = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))', re.S)
_ESC = {"n": "\n", "t": "\t", "r": "\r"}


def _unescape(s):
    return re.sub(r"\\(.)", lambda m: _ESC.get(m.group(1), m.group(1)), s)


class Q(str):
    """A string that was quoted in the source (kept so files can be written back faithfully)."""


def parse(text):
    stack = [[]]
    for m in _TOK.finditer(text):
        lp, rp, q, atom = m.groups()
        if lp:
            node = []
            stack[-1].append(node)
            stack.append(node)
        elif rp:
            if len(stack) == 1:
                raise ValueError("unbalanced ')' in s-expression")
            stack.pop()
        elif q is not None:
            stack[-1].append(Q(_unescape(q)))
        elif atom is not None:
            stack[-1].append(atom)
    if len(stack) != 1:
        raise ValueError("unbalanced '(' in s-expression")
    root = stack[0]
    return root[0] if len(root) == 1 else root


def find(node, key):
    for c in node[1:]:
        if isinstance(c, list) and c and c[0] == key:
            return c
    return None


def findall(node, key):
    return [c for c in node[1:] if isinstance(c, list) and c and c[0] == key]


def val(node, key, default=None, idx=1):
    c = find(node, key)
    if c is not None and len(c) > idx and not isinstance(c[idx], list):
        return c[idx]
    return default


def quote(s):
    s = str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{s}"'


def _atom(a):
    if isinstance(a, Q):
        return quote(a)
    if isinstance(a, float):
        t = f"{a:.6f}".rstrip("0").rstrip(".")
        return t if t not in ("-0", "") else "0"
    return str(a)


def dumps(node, depth=0):
    """Serialise a parsed tree back to KiCad-style s-expression text (child order preserved)."""
    if not isinstance(node, list):
        return _atom(node)
    simple = not any(isinstance(c, list) and any(isinstance(g, list) for g in c) for c in node)
    if simple and len(node) <= 8:
        return "(" + " ".join(dumps(c) for c in node) + ")"
    pad = "\t" * (depth + 1)
    out, i = "(", 0
    while i < len(node) and not isinstance(node[i], list):
        out += ("" if i == 0 else " ") + _atom(node[i])
        i += 1
    for c in node[i:]:
        out += "\n" + pad + dumps(c, depth + 1)
    return out + "\n" + "\t" * depth + ")"
