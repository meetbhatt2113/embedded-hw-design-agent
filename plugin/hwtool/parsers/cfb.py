"""Minimal Microsoft Compound File Binary (OLE2) reader and writer, stdlib only.

Altium .SchDoc / .PcbDoc / .SchLib / .PcbLib files are compound files: a small FAT file system whose
"streams" hold the real records. read_cfb() returns {"Storage/Stream": bytes}. write_cfb() builds a
version-3 compound file; it is used by the tests to make Altium fixtures.
"""
import struct

MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
FREESECT, ENDOFCHAIN, FATSECT, DIFSECT = 0xFFFFFFFF, 0xFFFFFFFE, 0xFFFFFFFD, 0xFFFFFFFC
NOSTREAM = 0xFFFFFFFF


def is_cfb(data: bytes) -> bool:
    return data[:8] == MAGIC


def read_cfb(data: bytes) -> dict:
    if not is_cfb(data):
        raise ValueError("not a compound file (OLE2)")
    (ssz_shift, msz_shift) = struct.unpack_from("<HH", data, 0x1E)
    ssz, msz = 1 << ssz_shift, 1 << msz_shift
    n_fat, dir_start, _, cutoff, mfat_start, n_mfat, dif_start, n_dif = struct.unpack_from("<IIIIIIII", data, 0x2C)

    def sector(i):
        off = (i + 1) * ssz
        return data[off:off + ssz]

    fat_secs = [s for s in struct.unpack_from("<109I", data, 0x4C) if s not in (FREESECT, ENDOFCHAIN)]
    s, guard = dif_start, 0
    while s not in (FREESECT, ENDOFCHAIN) and guard < n_dif + 1:
        ids = struct.unpack(f"<{ssz // 4}I", sector(s))
        fat_secs += [x for x in ids[:-1] if x not in (FREESECT, ENDOFCHAIN)]
        s, guard = ids[-1], guard + 1
    fat = []
    for fs in fat_secs[:n_fat]:
        fat.extend(struct.unpack(f"<{ssz // 4}I", sector(fs)))

    def chain(start, table):
        out, seen = [], set()
        while start < len(table) and start not in seen and start not in (ENDOFCHAIN, FREESECT):
            seen.add(start)
            out.append(start)
            start = table[start]
        return out

    def read_big(start, size=None):
        buf = b"".join(sector(i) for i in chain(start, fat))
        return buf if size is None else buf[:size]

    dir_bytes = read_big(dir_start)
    entries = []
    for off in range(0, len(dir_bytes) - 127, 128):
        e = dir_bytes[off:off + 128]
        nlen = struct.unpack_from("<H", e, 64)[0]
        name = e[:max(0, nlen - 2)].decode("utf-16-le", "replace")
        typ = e[66]
        left, right, child = struct.unpack_from("<III", e, 68)
        start, size = struct.unpack_from("<IQ", e, 116)
        if ssz == 512:
            size &= 0xFFFFFFFF
        entries.append({"name": name, "type": typ, "left": left, "right": right, "child": child,
                        "start": start, "size": size})
    if not entries:
        return {}
    root = entries[0]
    mini_stream = read_big(root["start"], root["size"]) if root["start"] != ENDOFCHAIN else b""
    mfat = []
    for ms in chain(mfat_start, fat)[:n_mfat or None]:
        mfat.extend(struct.unpack(f"<{ssz // 4}I", sector(ms)))

    def read_stream(e):
        if e["size"] < cutoff:
            return b"".join(mini_stream[i * msz:(i + 1) * msz] for i in chain(e["start"], mfat))[:e["size"]]
        return read_big(e["start"], e["size"])

    out = {}

    def walk(idx, prefix, depth=0):
        stack, seen = [idx], set()
        while stack:
            i = stack.pop()
            if i == NOSTREAM or i >= len(entries) or i in seen or depth > 32:
                continue
            seen.add(i)
            e = entries[i]
            stack += [e["left"], e["right"]]
            path = prefix + e["name"]
            if e["type"] == 2:
                out[path] = read_stream(e)
            elif e["type"] == 1:
                walk(e["child"], path + "/", depth + 1)

    walk(root["child"], "")
    return out


def write_cfb(streams: dict) -> bytes:
    """Build a v3 compound file from {"Storage/Stream": bytes}. Every stream goes in the regular FAT
    (cutoff is set to 0 so no mini stream is needed), which every reader accepts."""
    ssz = 512
    # directory tree: storage path -> list of child names
    nodes = {"": {"type": 5, "children": []}}
    for path in streams:
        parts = path.split("/")
        for k in range(1, len(parts) + 1):
            p = "/".join(parts[:k])
            if p not in nodes:
                nodes[p] = {"type": 2 if k == len(parts) else 1, "children": []}
                nodes["/".join(parts[:k - 1])]["children"].append(p)
    order = list(nodes)
    index = {p: i for i, p in enumerate(order)}

    sectors, fat = [], []

    def alloc(payload):
        if not payload:
            return ENDOFCHAIN
        n = (len(payload) + ssz - 1) // ssz
        first = len(sectors)
        for k in range(n):
            sectors.append(payload[k * ssz:(k + 1) * ssz].ljust(ssz, b"\0"))
            fat.append(first + k + 1 if k < n - 1 else ENDOFCHAIN)
        return first

    starts = {p: alloc(streams[p]) for p in order if nodes[p]["type"] == 2}

    def sort_key(p):
        n = p.split("/")[-1].upper()
        return (len(n), n)

    left, right, child = {}, {}, {}
    for p in order:
        kids = sorted(nodes[p]["children"], key=sort_key)
        if kids:  # simple degenerate (right-linked) tree: valid as long as every node is black
            child[p] = index[kids[0]]
            for a, b in zip(kids, kids[1:]):
                right[a] = index[b]

    dir_blob = b""
    for p in order:
        n = nodes[p]
        name = "Root Entry" if p == "" else p.split("/")[-1]
        nm = name.encode("utf-16-le") + b"\0\0"
        e = nm.ljust(64, b"\0") + struct.pack("<HBB", len(nm), n["type"], 1)
        e += struct.pack("<III", left.get(p, NOSTREAM), right.get(p, NOSTREAM), child.get(p, NOSTREAM))
        e += b"\0" * 16 + b"\0" * 4 + b"\0" * 16
        size = len(streams[p]) if n["type"] == 2 else 0
        start = starts.get(p, ENDOFCHAIN) if n["type"] == 2 else ENDOFCHAIN
        e += struct.pack("<IQ", start, size)
        dir_blob += e
    while len(dir_blob) % ssz:
        dir_blob += (b"\0" * 64 + struct.pack("<HBB", 0, 0, 0) + struct.pack("<III", NOSTREAM, NOSTREAM, NOSTREAM)
                     + b"\0" * 52)
    dir_start = alloc(dir_blob)
    # FAT sectors: each holds 128 entries and must account for itself
    n_fat = 1
    while (len(sectors) + n_fat) > n_fat * (ssz // 4):
        n_fat += 1
    if n_fat > 109:
        raise ValueError("write_cfb: file too large for this minimal writer")
    fat_first = len(sectors)
    fat += [FATSECT] * n_fat
    fat += [FREESECT] * (n_fat * (ssz // 4) - len(fat))
    fat_bytes = struct.pack(f"<{len(fat)}I", *fat)
    for k in range(n_fat):
        sectors.append(fat_bytes[k * ssz:(k + 1) * ssz])
    difat = [fat_first + k for k in range(n_fat)] + [FREESECT] * (109 - n_fat)
    hdr = MAGIC + b"\0" * 16 + struct.pack("<HHHHH", 0x3E, 3, 0xFFFE, 9, 6) + b"\0" * 6
    hdr += struct.pack("<IIIIIIIII", 0, n_fat, dir_start, 0, 0, ENDOFCHAIN, 0, ENDOFCHAIN, 0)
    hdr += struct.pack("<109I", *difat)
    assert len(hdr) == 512
    return hdr + b"".join(sectors)
