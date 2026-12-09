"""KiCad PCB-editor plugin: a "Review with hwtool" toolbar button.

`hwtool kicad-plugin` installs it into KiCad's scripting plugin folder: a `hwtool_review/` package with the plugin
code and a copy of the hwtool engine (standard library only, so KiCad's bundled Python runs it). The button reviews
the saved project (schematic + board), writes `<board>_hwtool_review.html` next to the board, opens it and shows a
summary. KiCad 6-9 (pcbnew Python "action plugins").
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


def kicad_plugin_dirs():
    """Existing KiCad scripting plugin folders, newest KiCad version first."""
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
            found.append(ver / "scripting" / "plugins")
    return found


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


def install(dest=None):
    """Write the plugin (with a copy of the engine) into dest or the newest KiCad plugin folder. -> plugin folder."""
    if dest is None:
        dirs = kicad_plugin_dirs()
        if not dirs:
            raise SystemExit("No KiCad settings folder found. Start KiCad once, or give the folder with --dest "
                             "(KiCad: Tools > External Plugins > Open Plugin Directory).")
        dest = dirs[0]
    target = Path(dest) / PLUGIN_DIR_NAME
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    src = Path(__file__).resolve().parent
    shutil.copytree(src, target / "hwtool", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    (target / "__init__.py").write_text(PLUGIN_INIT, encoding="utf-8")
    (target / "icon.png").write_bytes(_icon_png())
    return target


def main(dest=None, show_dirs=False):
    if show_dirs:
        for d in kicad_plugin_dirs():
            print(d)
        return 0
    target = install(dest)
    print(f"Installed the KiCad plugin in {target}")
    print("In the PCB editor: Tools > External Plugins > Refresh Plugins, then click 'Review with hwtool' "
          "(toolbar) or use Tools > External Plugins.", file=sys.stderr)
    return 0
