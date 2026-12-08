"""Locate KiCad footprints: local KiCad install -> repo cache -> download from the official KiCad library (8.0.9 tag,
KiCad 8 format, opens in KiCad 8 and 9)."""
import glob
import os
import urllib.parse
import urllib.request
from pathlib import Path

from .. import sexpr

LIB_TAG = "8.0.9"
BASE_URL = "https://gitlab.com/kicad/libraries/kicad-footprints/-/raw/{tag}/{lib}.pretty/{name}.kicad_mod"
def _cache_root():
    """HWTOOL_CACHE, else libs/ in a repository checkout, else the user's cache folder (pip / plugin installs)."""
    if os.environ.get("HWTOOL_CACHE"):
        return Path(os.environ["HWTOOL_CACHE"])
    repo = Path(__file__).resolve().parents[2]
    if (repo / "tests").is_dir() and os.access(repo, os.W_OK):
        return repo / "libs"
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    elif os.uname().sysname == "Darwin":
        base = Path.home() / "Library" / "Caches"
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    return base / "hwtool" / "libs"


CACHE = _cache_root() / f"kicad-footprints-{LIB_TAG}"


def _local_dirs():
    dirs = []
    for env in ("KICAD9_FOOTPRINT_DIR", "KICAD8_FOOTPRINT_DIR", "KICAD_FOOTPRINT_DIR"):
        if os.environ.get(env):
            dirs.append(Path(os.environ[env]))
    for pat in (r"C:\Program Files\KiCad\*\share\kicad\footprints", "/usr/share/kicad/footprints",
                "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints"):
        dirs += [Path(p) for p in sorted(glob.glob(pat), reverse=True)]
    return dirs


def load_footprint(fpid, extra_dirs=(), download=True):
    """Return (tree, source) for 'Lib:Name', or (None, reason)."""
    if ":" not in fpid:
        return None, "footprint has no library prefix"
    lib, name = fpid.split(":", 1)
    for d in list(extra_dirs) + _local_dirs() + [CACHE]:
        f = Path(d) / f"{lib}.pretty" / f"{name}.kicad_mod"
        if f.exists():
            return sexpr.parse(f.read_text(encoding="utf-8")), str(f)
    if not download:
        return None, "not found locally"
    url = BASE_URL.format(tag=LIB_TAG, lib=urllib.parse.quote(lib), name=urllib.parse.quote(name))
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "hwtool"}), timeout=30) as r:
            text = r.read().decode("utf-8")
    except Exception as e:  # noqa: BLE001
        return None, f"download failed ({e})"
    out = CACHE / f"{lib}.pretty" / f"{name}.kicad_mod"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    return sexpr.parse(text), url
