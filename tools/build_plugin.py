"""Build the Claude Code plugin (plugin/) from this repository.

    python tools/build_plugin.py            # rebuild plugin/ after changing hwtool/ or .claude/
    python tools/build_plugin.py --check    # exit 1 if plugin/ is out of date (the tests run this too)

Source of truth: hwtool/, hw.py, .claude/agents/*.md, .claude/skills/*/SKILL.md. Never edit plugin/ by hand.
The plugin is self-contained (engine included), so engineers can use /hw-design, /review, ... in any folder.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = "hw-agent"
MARKETPLACE = "hw-tools"

SKILL_ENGINE = (
    "<!-- engine -->\n**Engine (plugin):** run `hwtool <command>` if `hwtool --version` works. Otherwise run "
    "`python \"<PLUGIN_ROOT>/hw.py\" <command>`, where `<PLUGIN_ROOT>` is two folders above this skill's base "
    "directory (the folder that contains `hw.py`). Pass this exact engine command to every agent you start. Work "
    "files (`designs/`, `reviews/`) go in the user's current project folder.\n<!-- /engine -->\n")
AGENT_ENGINE = (
    "<!-- engine -->\n**Engine (plugin):** use the engine command you were given. If none was given, try "
    "`hwtool --version`; if that fails, find the plugin's `hw.py` (Glob `**/hw-agent/**/hw.py` under "
    "`~/.claude/plugins`) and run `python \"<that path>\" <command>`. Work files (`designs/`, `reviews/`) go in "
    "the current project folder.\n<!-- /engine -->\n")
ENGINE_RE = re.compile(r"<!-- engine -->.*?<!-- /engine -->\n", re.S)
AGENT_RE = re.compile(r"subagent_type `(hw-[a-z-]+)`")


def _version():
    m = re.search(r'__version__\s*=\s*"([^"]+)"', (ROOT / "hwtool" / "__init__.py").read_text(encoding="utf-8"))
    return m.group(1)


def _files():
    """{relative path in plugin/: bytes} - the whole plugin, deterministic."""
    out = {}
    for f in sorted((ROOT / "hwtool").rglob("*")):
        if f.is_file() and "__pycache__" not in f.parts and f.suffix in (".py", ".json"):
            out["hwtool/" + f.relative_to(ROOT / "hwtool").as_posix()] = f.read_bytes()
    out["hw.py"] = (ROOT / "hw.py").read_bytes()
    for folder in ("parts", "fab_profiles", "datasheets/pinmaps"):  # team data travels with the plugin
        for f in sorted((ROOT / folder).glob("*.json")):
            out[f"{folder}/{f.name}"] = f.read_bytes()
    for f in sorted((ROOT / "knowledge").glob("*.md")):
        out[f"knowledge/{f.name}"] = f.read_bytes()
    for f in sorted((ROOT / "blocks").glob("*/block.json")):
        out[f"blocks/{f.parent.name}/block.json"] = f.read_bytes()
    for f in sorted((ROOT / ".claude" / "agents").glob("*.md")):
        text = ENGINE_RE.sub(lambda _m: AGENT_ENGINE, f.read_text(encoding="utf-8"))
        out[f"agents/{f.name}"] = text.encode("utf-8")
    for f in sorted((ROOT / ".claude" / "skills").glob("*/SKILL.md")):
        text = ENGINE_RE.sub(lambda _m: SKILL_ENGINE, f.read_text(encoding="utf-8"))
        text = AGENT_RE.sub(lambda m: f"subagent_type `{m.group(1)}` (installed as `{PLUGIN}:{m.group(1)}`; use the "
                                      f"name the Agent tool lists)", text)
        out[f"skills/{f.parent.name}/SKILL.md"] = text.encode("utf-8")
    manifest = {
        "name": PLUGIN,
        "version": _version(),
        "description": "Embedded hardware agents: design schematics (KiCad + Altium/OrCAD/PADS netlists, professional "
                       "PDFs), review any schematic or layout (KiCad, Altium SchDoc/PcbDoc, OrCAD, PADS, EAGLE), plan "
                       "PCB layout. Skills: /do-well /hw-design /review /hw-review /hw-layout.",
        "author": {"name": "Hardware team"},
        "keywords": ["hardware", "schematic", "pcb", "kicad", "altium", "design-review", "embedded"],
    }
    out[".claude-plugin/plugin.json"] = (json.dumps(manifest, indent=2) + "\n").encode("utf-8")
    out["README.md"] = (
        f"# {PLUGIN} (generated - do not edit)\n\n"
        "Built from https://github.com/meetbhatt2113/embedded-hw-design-agent by `python tools/build_plugin.py`. Edit the sources there:\n"
        "`hwtool/`, `hw.py`, `.claude/agents/`, `.claude/skills/`.\n\n"
        f"Install: `/plugin marketplace add meetbhatt2113/embedded-hw-design-agent`, then `/plugin install {PLUGIN}@{MARKETPLACE}`.\n"
        "Optional, for a plain `hwtool` command: `pip install <repo path>`.\n").encode("utf-8")
    return out


def _marketplace():
    data = {"name": MARKETPLACE, "owner": {"name": "Hardware team"},
            "description": "Internal hardware engineering tools for Claude Code: schematic design, design review and "
                           "PCB layout agents",
            "plugins": [{"name": PLUGIN, "source": "./plugin", "version": _version(),
                         "description": "Embedded hardware design, review and layout agents (hwtool engine included)"}]}
    return (json.dumps(data, indent=2) + "\n").encode("utf-8")


def write(dest: Path):
    if dest.exists():
        if not (dest / ".claude-plugin" / "plugin.json").exists() and any(dest.iterdir()):
            raise SystemExit(f"{dest} exists and is not a generated plugin - refusing to overwrite it")
        shutil.rmtree(dest)
    for rel, data in _files().items():
        f = dest / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
    (ROOT / ".claude-plugin").mkdir(exist_ok=True)
    (ROOT / ".claude-plugin" / "marketplace.json").write_bytes(_marketplace())


def stale(dest: Path):
    """List of differences between plugin/ and what the sources would build (empty = up to date)."""
    want = _files()
    have = {f.relative_to(dest).as_posix(): f.read_bytes() for f in dest.rglob("*")
            if f.is_file() and "__pycache__" not in f.parts} if dest.exists() else {}
    diffs = [f"changed: {k}" for k in want if k in have and have[k] != want[k]]
    diffs += [f"missing: {k}" for k in want if k not in have]
    diffs += [f"extra:   {k}" for k in have if k not in want]
    mp = ROOT / ".claude-plugin" / "marketplace.json"
    if not mp.exists() or mp.read_bytes() != _marketplace():
        diffs.append("changed: .claude-plugin/marketplace.json")
    return diffs


if __name__ == "__main__":
    target = ROOT / "plugin"
    if "--check" in sys.argv:
        d = stale(target)
        print("plugin/ is up to date" if not d else "plugin/ is out of date - run python tools/build_plugin.py\n  "
              + "\n  ".join(d[:30]))
        sys.exit(1 if d else 0)
    write(target)
    print(f"Built {target} ({len(_files())} files, version {_version()}) and .claude-plugin/marketplace.json")
