# AI_Embedded - hardware design agent workspace

AI-assisted schematic creation, PCB layout planning and design review for embedded hardware.

## Pieces
- `hwtool/`: Python engine (stdlib only, Python 3.10+). Run as `hwtool <command>` (after `pip install -e .`)
  or `python hw.py <command>`; `hwtool doctor` checks the setup, `hwtool example` prints a reference spec
  - `review <file|folder> [--fab P] [-o report.md] [--json]`: rule checks on schematic / netlist / PCB / BOM
  - `generate <spec.json>`: KiCad schematic + project + initial .kicad_pcb (placed, unrouted) + schematic/layout
    PDFs + KiCad netlist + Protel netlist + BOM + .kicad_dru + review. `pcb <spec>` = board only
  - Footprints come from the local KiCad install or are downloaded (KiCad library tag 8.0.9) into `libs/`
    (user cache folder outside a repo checkout; `HWTOOL_CACHE` overrides)
  - `pdf <file|folder>`: professional drawing set from hwtool/pdfgen.py. Schematic (.kicad_sch, all sheets: zone
    border, title block, sheet x of y); layout (.kicad_pcb: assembly top/bottom, each copper layer, fab drawing
    with drill table); documents (.md). `--kicad` plots with kicad-cli instead
  - Schematic generator (hwtool/gen/kicad_sch.py + symbols.py): real symbols, power ports, functional blocks
    (spec `block` field or automatic), one sheet or cover + A3 sheets; must round-trip to the spec netlist
  - `gerber <board.kicad_pcb> [--spec s.json] [--force]`: JLCPCB Gerber/drill zip + assembly BOM/CPL (hwtool/gerber.py);
    refuses unrouted boards
  - `info <file>`, `calc trace|led|divider|xtal|via`, `formats`
  - Altium is read natively (hwtool/parsers/altium.py + cfb.py): `.PrjPcb`/folder merges all `.SchDoc` sheets and
    cross-checks the `.PcbDoc`. Binary record layouts follow KiCad's Altium importer
- `.claude/agents/`: `hw-schematic-designer`, `hw-layout-designer`, `hw-design-reviewer`
- `.claude/skills/`: `/do-well` (design -> independent review -> fix loop -> layout plan), `/review` (schematic review),
  `/hw-design`, `/hw-layout`, `/hw-review`
- `designs/<project>/`: work created by the agents (spec.json, output/, layout/, design_notes.md)
- `reviews/`: review reports
- `examples/`: `esp32_sensor` (clean reference spec), `bad_stm32` (Altium netlist with planted bugs),
  `mini_pcb` (KiCad board with planted layout bugs), `altium_demo` (native SchDoc/PcbDoc/PrjPcb with planted
  bugs, built by `python tests/altium_fixtures.py examples/altium_demo`)

- `plugin/` + `.claude-plugin/marketplace.json`: GENERATED Claude Code plugin `hw-agent` for use in other folders.
  Never edit by hand: change the sources (`hwtool/`, `hw.py`, `.claude/`) and run `python tools/build_plugin.py`
- `docs/CONTRIBUTING.md` (team rules, releases), `CHANGELOG.md`, `docs/SECURITY_AND_DATA.md`
- Professional checks: `hwtool.json` per design (rails, hv_nets, waivers, signoff; hwtool/config.py), power
  derating S030-S034 (checks/power.py), HV spacing P021 (checks/hv.py), parts library B010-B015
  (parts/library.json, hwtool/parts.py), `hwtool pins` (hwtool/libsym.py), `hwtool verify` (kicad-cli ERC/DRC),
  `hwtool bom-check`, `hwtool bench` (bench/ cases must all pass), CI in .github/ and .gitlab-ci.yml
- Learning: `knowledge/*.md` sourced rules + lessons (hwtool/kb.py, `hwtool kb`, `hwtool lesson add`; lint
  requires a source per rule, `(unverified)` when not confirmed), `blocks/` reusable circuits (hwtool/blocks.py,
  `hwtool blocks`), P040 module antenna at board edge (checks/extra.py), RF module body flush with board edge +
  antenna keep-out zone in gen/kicad_pcb.py
- Review workflow: `hwtool diff` (hwtool/diff.py), `hwtool redline` (hwtool/redline.py), datasheet pin maps in
  datasheets/pinmaps/, check packs S040-S042 / P030-P032 (checks/extra.py), Altium PDFs (hwtool/altium_pdf.py),
  Altium DRC/ERC import A001/A002 (hwtool/altium_reports.py), `hwtool dashboard` (hwtool/dashboard.py),
  HV-aware placement (gen/kicad_pcb.py hv_layout)

## Conventions
- Run hwtool from the repo root (`hwtool ...` or `python hw.py ...`). In agents/skills write `hwtool <command>`,
  keep the `<!-- engine -->` block, never `python -m hwtool`.
- After changing `hwtool/` or `.claude/`: run the tests and `python tools/build_plugin.py` (a test checks the
  plugin is in sync). Bump `hwtool/__init__.py` `__version__` + CHANGELOG.md for releases.
- Rule IDs: S0xx schematic, P0xx PCB, X0xx schematic vs PCB, B0xx BOM. New checks go in
  `hwtool/checks/{schematic,pcb,cross}.py` and get a test in `tests/test_hwtool.py`.
- Never guess IC pin numbers. Use datasheets and record the URL in the spec's `datasheet` field.
- Tests: `python -m unittest discover -s tests -v` (must pass before changing checks or generators).
