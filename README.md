# Embedded HW Design Agent

AI-assisted embedded hardware design: KiCad schematic generation, PCB layout planning, and rule-based design
review for KiCad and Altium.

Design schematics, plan PCB layouts and review any design with Claude Code, across KiCad, Altium,
OrCAD/Allegro, PADS and EAGLE. It has two parts:

- **Agents and skills** for Claude Code: `/do-well`, `/hw-design`, `/review`, `/hw-review`, `/hw-layout`.
- **`hwtool`**, the Python engine they run. It also works on its own from the command line. Standard library only;
  Python 3.10 or newer.

---

## 1. Setup (once per engineer)

**Needed:** Python 3.10+ and [Claude Code](https://claude.com/claude-code). **Optional:** KiCad 8/9 (to open
and route the generated designs; hwtool doesn't need it).

### Option A: work inside this repository (recommended for the hardware team)
```bash
git clone https://github.com/meetbhatt2113/embedded-hw-design-agent.git
cd embedded-hw-design-agent
pip install -e .          # gives you the `hwtool` command; `git pull` updates it
hwtool doctor             # checks Python, KiCad, the footprint cache, and runs a self-test
claude                    # start Claude Code here: the agents and skills load automatically
```
No pip? Use `python hw.py <command>` instead of `hwtool <command>` everywhere.

### Option B: use the plugin in your own project folders
To use the agents inside your own KiCad/Altium project repos, add this repository as a plugin marketplace once:
```text
/plugin marketplace add meetbhatt2113/embedded-hw-design-agent
/plugin install hw-agent@hw-tools
```
The plugin includes the engine. The skills are then available in every folder as `/hw-agent:do-well`,
`/hw-agent:review`, `/hw-agent:hw-design`, and so on (or just `/do-well` when no other skill has that name).
Optional: `pip install <path to AI_Embedded>` also gives you the plain `hwtool` command.
Update later with `/plugin marketplace update hw-tools`.

---

## 2. Everyday use (inside Claude Code)
| You type | What happens |
|---|---|
| `/do-well <what to build>` | Full flow: design the schematic, review it independently, fix and re-review (up to 3 rounds), then the layout plan |
| `/review <file or folder>` | Schematic review: problem / why it matters / fix table; reports saved in `reviews/` |
| `/hw-design STM32G0 board, USB-C power, 2x RS485, 4 relays, 24V input` | Picks the architecture and parts, writes `designs/<p>/spec.json`, generates the KiCad schematic, netlists, BOM and PDFs, then self-reviews until clean |
| `/hw-layout <project>` | Stackup, net classes, `.kicad_dru` rules, floorplan, placement plan, routing guide |
| `/hw-layout my_board.kicad_pcb` | Reviews a routed board (DFM, unrouted nets, decoupling distance, crystal, edges, USB pair...) |
| `/hw-review path/to/design` | Full review of anything: KiCad project, Altium project (SchDoc + PcbDoc), OrCAD/PADS netlist, BOM, PDFs, screenshots |
| `/hw-diff <old> <new>` | ECO review: every change between two revisions, judged against the change request |

Plain language works too: "review this schematic PDF", "design a LiPo charger + ESP32-C3 board".

## 3. Command line (no AI needed)
```bash
hwtool review path/to/kicad_or_altium_project --fab jlcpcb_4layer -o reviews/my_board.md
hwtool example -o designs/my_board/spec.json     # start a new design from the reference spec
hwtool generate designs/my_board/spec.json       # schematic, board, netlists, BOM, PDFs, review
hwtool pdf designs/my_board                      # (re)make every PDF in a folder
hwtool gerber designs/my_board/output/my_board.kicad_pcb --spec designs/my_board/spec.json
hwtool calc trace --current 3                    # also: led, divider, xtal, via
hwtool formats                                   # supported input formats
hwtool doctor                                    # installation check
```

### Professional review tools
| Command | What it does |
|---|---|
| `hwtool pins <spec.json or schematic>` | Checks every IC/transistor pinout against the official KiCad symbol library |
| `hwtool verify <folder>` | Runs KiCad's own ERC/DRC (needs KiCad installed) |
| `hwtool bom-check <design> [--online]` | Sourcing: missing MPNs, banned/NRND parts, second sources, LCSC; Mouser stock/lifecycle with `--online` |
| `hwtool parts list / show / import / approve` | Company parts library (`parts/library.json`) with verified pinouts |
| `hwtool waive <folder> --rule S004 --nets X --reason "..." --by "Name"` | Accept a finding with a recorded reason and approver |
| `hwtool bench` | Measures the reviewer on the benchmark cases in `bench/` |
| `hwtool calc impedance --target 90 --gap 0.15 --h 0.2` | Trace width for a single-ended or differential impedance |
| `hwtool diff <old> <new>` | Revision / ECO comparison: parts, values, footprints, pin connections |
| `hwtool redline <design>` | Review PDF: drawings with every finding marked + numbered fix list (KiCad and Altium) |
| `hwtool dashboard [--pdf]` | Team status page of all designs (`reviews/DASHBOARD.md`) |
| `hwtool pdf <Altium .PrjPcb / .SchDoc / .PcbDoc>` | Schematic and layout drawing set from Altium files |
| `hwtool kb list / for <design> / show <topic> / lint` | Team knowledge base: sourced design rules and lessons for the parts in a design |
| `hwtool blocks list / extract / add / prove` | Reusable circuit blocks; `proven` = built and tested on a real board |
| `hwtool lesson add --title ... --board ... --keywords ...` | Record a hardware problem as a lesson + benchmark case |

**Per-design settings** go in `designs/<project>/hwtool.json` (see `examples/hwtool.example.json`): rail currents
(regulator temperature checks), mains/HV nets with insulation class (creepage/clearance), ambient temperature,
fab profile, waivers and sign-off. Your own fab houses go in `fab_profiles/` (copy `_TEMPLATE_my_fab.json`).
Data handling: see `docs/SECURITY_AND_DATA.md`.

### How the agents learn
Before designing or reviewing, the agents run `hwtool kb for <design>` and follow the sourced rules in `knowledge/` (datasheets, app notes, Espressif/IPC guides, team lessons), reuse proven blocks from `blocks/`, and look up anything new on the web in this order: manufacturer documents, standards and vendor guides, reputable open designs (licence respected), forums only as hints. What they learn is saved back to `knowledge/` with its source URL and date; anything not confirmed from a source is marked `(unverified)`, and `hwtool kb lint` refuses rules without a source. Problems found on real boards go in with `hwtool lesson add`, so every later design with the same parts gets the warning.

## 4. Supported inputs
| Tool | Give hwtool | Export needed |
|---|---|---|
| KiCad 6-9 | `.kicad_sch` (all sheets), `.kicad_pcb`, project folder, `.net` | none |
| Altium Designer | `.PrjPcb` / project folder, `.SchDoc` (binary or ASCII), `.PcbDoc`; or a Protel `.NET` | none |
| OrCAD / Allegro | Telesis netlist | Tools > Create Netlist > PCB |
| PADS / DipTrace / EasyEDA | PADS ASCII netlist | File > Export > Netlist (PADS) |
| EAGLE / Fusion | `.sch`, `.brd` | none |
| Anything | schematic/layout PDF or PNG | reviewed visually by the reviewer agent |

## 5. What `generate` produces (`designs/<p>/output/`)
| File | What it is |
|---|---|
| `<p>.kicad_pro`, `<p>.kicad_sch` (+ `<p>_p2..`) | KiCad 8/9 project and schematic. A cover sheet + A3 sheets when the design doesn't fit on one sheet |
| `<p>_schematic.pdf` | Schematic set: real symbols, power/ground symbols, titled functional blocks, zone border, title block |
| `<p>.kicad_pcb` | Initial board: real KiCad footprints, all pads on their nets, block placement, outline, GND pour. **Not routed** |
| `<p>_layout.pdf` | Assembly drawings with dimensions, every copper layer, fabrication drawing with drill table and notes |
| `<p>.net`, `<p>_protel.NET` | Netlists for KiCad and for Altium / PADS / OrCAD / EasyEDA |
| `<p>_bom.csv`, `<p>.kicad_dru`, `review.md`, `<p>_pcb_report.md` | BOM, fab design rules, automatic review, footprint/pin check |

Title-block fields come from the spec (`title`, `rev`, `company`, `drawn_by`, `checked_by`, `doc_number`,
`paper`). Put `"block": "Power Supply"` on components to choose the functional blocks; otherwise they are grouped
automatically.

After routing in KiCad, `hwtool gerber` writes the JLCPCB zip (Gerbers + drill files) and the assembly BOM/CPL.
It refuses unrouted boards (`--force` makes a preview labelled `_UNROUTED_PREVIEW`).

## 6. Repository layout
```
hwtool/                 engine (parsers, checks, generators, PDF renderer)       <- source
.claude/agents/         hw-schematic-designer, hw-layout-designer, hw-design-reviewer  <- source
.claude/skills/         /do-well /hw-design /review /hw-review /hw-layout          <- source
hw.py                   run the engine without installing:  python hw.py <command>
pyproject.toml          pip install -e .  ->  `hwtool` command
plugin/                 GENERATED Claude Code plugin (python tools/build_plugin.py) - don't edit
.claude-plugin/         marketplace entry that points at plugin/
tools/build_plugin.py   builds plugin/ from the sources
tests/                  python -m unittest discover -s tests -v
bench/                  reviewer benchmark cases (expect.json per case) - `hwtool bench`
parts/library.json      company parts library (status, verified pinouts, ratings)
datasheets/pinmaps/     pin tables extracted from datasheets (with page reference), used by `hwtool pins`
knowledge/              sourced design and layout rules per part/topic + lessons.md (`hwtool kb`)
blocks/                 reusable circuit blocks (block.json; draft / reviewed / proven)
fab_profiles/           your fab houses' capabilities (*.json)
.github/, .gitlab-ci.yml  CI: tests, plugin sync, benchmark, review of changed designs
tools/review_changed.py reviews the design folders a change touches (used by CI)
designs/<project>/      team designs: spec.json, output/, layout/, reviews/, design_notes.md
reviews/                review reports
examples/               esp32_sensor (clean reference), bad_stm32, mini_pcb, altium_demo (planted bugs)
docs/CONTRIBUTING.md    how to change checks, generators and agents; releases
CHANGELOG.md            what changed per version
```

## 7. Troubleshooting
| Problem | Fix |
|---|---|
| `hwtool: command not found` | `pip install -e .` in this folder, or use `python hw.py ...` |
| Footprints missing / placeholder footprints | `hwtool doctor`; the first run downloads footprints from gitlab.com/kicad (needs internet) and caches them. Set `HWTOOL_CACHE` to move the cache; set `KICAD8_FOOTPRINT_DIR` to use a local KiCad library |
| Skill not found when using the plugin | Use the namespaced name, e.g. `/hw-agent:review`; check `/plugin` shows hw-agent enabled |
| Claude asks permission for every hwtool run | Allow `hwtool` and `python hw.py` commands in your Claude Code permissions (see docs/CONTRIBUTING.md) |
| Results look wrong for a design | Run `hwtool info <file>` to see what was read, then report it with the file to the tool owner |

## 8. Limits
- Generated schematics are auto-drawn: real symbols and blocks, but parts inside a block connect through net labels
  rather than drawn wires (except shared power rails). Check footprints and pinouts before layout.
- The generated board is placed by function block, not routed. Route in KiCad (Freerouting is fine for
  non-critical nets after hand-routing power, USB, RF and mains).
- Altium: harnesses, repeated (multi-channel) sheets, bus-only cross-sheet nets and variants are not traced;
  pours and planes are treated as fully poured.
- Heuristic checks depend on sensible net names. The reviewer agent confirms each finding.
