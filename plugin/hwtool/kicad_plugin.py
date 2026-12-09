"""KiCad PCB-editor plugin: a "Review with hwtool" toolbar button, in two flavours.

* SWIG action plugin (KiCad 6-10; KiCad removes these in 11): `hwtool kicad-plugin` writes `hwtool_review/` into
  `<KiCad documents>/<version>/scripting/plugins`, with a copy of the engine. Shows a dialog.
* IPC API plugin (KiCad 9+, required from KiCad 11): `hwtool kicad-plugin --ipc` writes
  `<KiCad documents>/<version>/plugins/hwtool-review/` with plugin.json (schema https://go.kicad.org/api/schemas/v1),
  requirements.txt (kicad-python; KiCad builds the plugin's virtualenv) and an entry script. It needs the API server
  enabled (Preferences > Plugins). Output goes to the status bar; the report opens in the browser.

Both review the saved project (schematic + board), write `<board>_hwtool_review.html` next to the board and open it.
"""
import os
import shutil
import struct
import sys
import zlib
from pathlib import Path

PLUGIN_DIR_NAME = "hwtool_review"

PLUGIN_INIT = '''"""hwtool design review - KiCad action plugin (installed by `hwtool kicad-plugin`, do not edit)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)          # the bundled hwtool engine lives next to this file

try:
    import pcbnew
except ImportError:                   # imported outside KiCad (tests, tooling)
    pcbnew = None


def _message(text, title="hwtool review", error=False):
    try:
        import wx
        wx.MessageBox(text, title, wx.OK | (wx.ICON_ERROR if error else wx.ICON_INFORMATION))
    except Exception:                 # noqa: BLE001 - no GUI available
        print(text)


if pcbnew is not None:
    class HwtoolReview(pcbnew.ActionPlugin):
        def defaults(self):
            self.name = "Review with hwtool"
            self.category = "Design review"
            self.description = ("Review the saved schematic and board with hwtool and open the report "
                                "(errors, warnings, why they matter and how to fix them)")
            self.show_toolbar_button = True
            self.icon_file_name = os.path.join(HERE, "icon.png")

        def Run(self):
            board = pcbnew.GetBoard()
            path = board.GetFileName() if board else ""
            if not path:
                _message("Save the board first: hwtool reviews the files on disk.", error=True)
                return
            try:
                from hwtool.kicad_plugin import review_board
                report, counts = review_board(path)
            except Exception as exc:  # noqa: BLE001 - show any failure to the user instead of a silent crash
                _message(f"hwtool could not review this design:\\n{exc!r}", error=True)
                return
            note = "\\n\\nReviewed the files on disk: save the board and schematic to include recent edits."
            _message(f"{counts['error']} error(s), {counts['warning']} warning(s), {counts['info']} info.\\n\\n"
                     f"Report: {report}" + note)
            import webbrowser
            webbrowser.open(report.as_uri())

    HwtoolReview().register()
'''


IPC_ID = "io.github.meetbhatt2113.hwtool-review"

IPC_ENTRY = '''"""hwtool design review - KiCad IPC API plugin entry point (installed by `hwtool kicad-plugin --ipc`)."""
import os
import sys
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)              # the bundled hwtool engine lives next to this file


def board_path(kicad):
    """Path of the board open in KiCad: project folder + board file name (kicad-python Board / Project)."""
    board = kicad.get_board()
    name = board.name
    if os.path.isabs(name):
        return name
    return os.path.join(board.get_project().path, name)


def main(kicad=None):
    if kicad is None:
        from kipy import KiCad          # kicad-python, installed by KiCad from requirements.txt
        kicad = KiCad(client_name="hwtool-review")
    from hwtool.kicad_plugin import review_board
    report, counts = review_board(board_path(kicad))
    print(f"hwtool: {counts['error']} error(s), {counts['warning']} warning(s), {counts['info']} info - report "
          f"{report} (reviews the saved files: save first to include recent edits)")
    webbrowser.open(report.as_uri())
    return report, counts


if __name__ == "__main__":
    main()
'''


def ipc_manifest():
    return {
        "$schema": "https://go.kicad.org/api/schemas/v1",
        "identifier": IPC_ID,
        "name": "hwtool design review",
        "description": "Reviews the saved schematic and board with hwtool and opens the report",
        "runtime": {"type": "python"},
        "actions": [{
            "identifier": "review",
            "name": "Review with hwtool",
            "description": "Review the saved schematic and board and open the report (errors, warnings, fixes)",
            "show-button": True,
            "scopes": ["pcb"],
            "entrypoint": "hwtool_review_ipc.py",
            "icons-light": ["icon.png"],
            "icons-dark": ["icon.png"],
        }],
    }


def review_board(board_path, fab=None):
    """Review the project of a .kicad_pcb (its folder: schematic + board). -> (HTML report path, severity counts)."""
    from collections import Counter
    from .cli import review_designs
    from .parsers import load_inputs
    from .report import to_html
    board = Path(board_path).resolve()
    folder = board.parent
    inputs = [str(folder)] if list(folder.glob("*.kicad_pro")) else [str(board)]
    designs = load_inputs(inputs, use_cli=False)
    findings, waived, fab_p, cfg = review_designs(designs, inputs, fab)
    old = os.getcwd()
    try:  # paths in the report relative to the project folder
        os.chdir(folder)
        html = to_html(designs, findings, fab_p, waived=waived, signoff=cfg.get("signoff"))
    finally:
        os.chdir(old)
    out = folder / f"{board.stem}_hwtool_review.html"
    out.write_text(html, encoding="utf-8")
    return out, Counter(f.severity for f in findings)


def kicad_version_dirs():
    """Existing KiCad per-version settings folders (e.g. Documents/KiCad/9.0), newest first."""
    home = Path.home()
    bases = [home / "Documents" / "KiCad", home / ".local" / "share" / "kicad"]
    if os.environ.get("OneDrive"):
        bases.insert(0, Path(os.environ["OneDrive"]) / "Documents" / "KiCad")
    found = []
    for base in bases:
        if not base.is_dir():
            continue
        for ver in sorted((p for p in base.iterdir() if p.is_dir() and p.name[:1].isdigit()),
                          key=lambda p: [int(x) for x in p.name.split(".") if x.isdigit()], reverse=True):
            found.append(ver)
    return found


def kicad_plugin_dirs(ipc=False):
    """Plugin folders: <version>/plugins for IPC plugins, <version>/scripting/plugins for SWIG plugins."""
    return [v / ("plugins" if ipc else "scripting/plugins") for v in kicad_version_dirs()]


def _major(version_dir):
    try:
        return int(str(Path(version_dir).name).split(".")[0])
    except ValueError:
        return 0


def _icon_png(size=24):
    """A small green 'check' icon as PNG bytes (no image library needed)."""
    px = []
    for y in range(size):
        row = []
        for x in range(size):
            on_check = (abs(y - (x + 6)) <= 1 and 4 <= x <= 10) or (abs(y - (26 - x)) <= 1 and 10 <= x <= 20)
            ring = 9.5 <= ((x - 11.5) ** 2 + (y - 11.5) ** 2) ** 0.5 <= 11.5
            row.append((46, 125, 50, 255) if on_check or ring else (0, 0, 0, 0))
        px.append(row)
    raw = b"".join(b"\x00" + bytes(c for p in row for c in p) for row in px)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def install(dest=None, ipc=None):
    """Write the plugin (with a copy of the engine) into dest or the newest KiCad version's plugin folder.

    ipc=None picks the IPC plugin for KiCad 11+ (SWIG plugins are gone there), the SWIG one otherwise."""
    if dest is None:
        versions = kicad_version_dirs()
        if not versions:
            raise SystemExit("No KiCad settings folder found. Start KiCad once, or give the folder with --dest "
                             "(KiCad: Tools > External Plugins > Open Plugin Directory).")
        if ipc is None:
            ipc = _major(versions[0]) >= 11
        dest = versions[0] / ("plugins" if ipc else "scripting/plugins")
    if ipc:
        return _install_ipc(Path(dest))
    target = Path(dest) / PLUGIN_DIR_NAME
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    src = Path(__file__).resolve().parent
    shutil.copytree(src, target / "hwtool", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    (target / "__init__.py").write_text(PLUGIN_INIT, encoding="utf-8")
    (target / "icon.png").write_bytes(_icon_png())
    return target


def _install_ipc(dest):
    import json
    target = dest / "hwtool-review"
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    src = Path(__file__).resolve().parent
    shutil.copytree(src, target / "hwtool", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    (target / "plugin.json").write_text(json.dumps(ipc_manifest(), indent=2) + "\n", encoding="utf-8")
    (target / "hwtool_review_ipc.py").write_text(IPC_ENTRY, encoding="utf-8")
    (target / "requirements.txt").write_text("kicad-python>=0.9\n", encoding="utf-8")
    (target / "icon.png").write_bytes(_icon_png())
    return target


def main(dest=None, show_dirs=False, ipc=False):
    if show_dirs:
        for d in kicad_version_dirs():
            print(d)
        return 0
    target = install(dest, ipc=True if ipc else None)
    print(f"Installed the KiCad plugin in {target}")
    if (target / "plugin.json").exists():
        print("IPC plugin (KiCad 9+): enable Preferences > Plugins > 'Enable KiCad API', restart KiCad; KiCad then "
              "builds the plugin's Python environment and shows 'Review with hwtool' in the PCB editor toolbar.",
              file=sys.stderr)
    else:
        print("In the PCB editor: Tools > External Plugins > Refresh Plugins, then click 'Review with hwtool' "
              "(toolbar) or use Tools > External Plugins.", file=sys.stderr)
    return 0
