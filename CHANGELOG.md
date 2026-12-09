# Changelog

## Unreleased
### Added
- Staged design flow (requirements -> schematic -> validation -> layout -> manufacturing -> test):
  - `hwtool reqs init | check <design>`: stage 0 `requirements.json` with measurable targets, priority, proof
    method, implementing parts/nets and linked bench tests; `check` validates it against the spec and writes
    `traceability.md` (requirement -> parts -> proof -> test -> status).
  - `hwtool testplan <design>`: `bringup_test_plan.md` with inspection, rail-to-GND resistance, first power-up
    (expected voltage per rail, the regulator that makes it, its test points, current limit), programming, the
    functional tests and requirement sign-off.
  - `hwtool dashboard` shows requirements met / total per design.
  - The designer writes requirements before any part is chosen and design notes in stages (Key takeaways,
    Requirements, Architecture, Schematic, Validation, Layout, Manufacturing, Test, VERIFY, FAQ, Sources); the
    reviewer checks the design against requirements.json.

## 0.8.0 - 2026-12-09
### Added
- `hwtool route`: autorouting with Freerouting. hwtool writes the Specctra DSN itself (pads, planes, net classes
  from the fab profile), runs Freerouting headless in offline mode, imports the SES into `<board>_routed.kicad_pcb`
  and reviews it. `--dsn-only` / `--import` for routing in Freerouting's window. CI routes the RP2040 example with
  the checksum-verified Freerouting CLI.
- Power budget S035: loads per rail ("load_ma" / hwtool.json "loads", LEDs from their resistor, ESP32 modules
  500 mA) carried through LDOs and bucks (85 % efficiency) and series diodes / fuses / ferrites, against each
  regulator's rating (datasheet pin map, parts library, or headline rating). Complete rails feed S034.
- KiCad IPC API plugin (`hwtool kicad-plugin --ipc`, KiCad 9+; default for KiCad 11 where SWIG plugins are gone):
  plugin.json per KiCad's schema, kicad-python dependency, report in the browser.
- Generated schematics draw wires inside a block where a clear orthogonal path exists, instead of label pairs.
- Reference designs `examples/esp32s3_usb` (native USB) and `examples/can_rs485_node` (12-24 V input with
  reverse-polarity protection, AP63205 buck, STM32F103 with CAN and RS-485).
- CI: pull requests run the Action with `new-only` and a PR comment; GitHub Pages site in `docs/`.
- Agents use the HTML report, `--baseline`, the power budget, `--jlc-parts` and `hwtool route`.
### Fixed
- Parts library: AP63205WU-7 footprint is TSOT-23-6 (TSOT26 per the datasheet pin map), not SOT-23-6.
- `tools/specgen.py` `ldo_3v3()` takes the reference designators, so it can sit next to other parts named U2/C1/C2.
- `hwtool route` passes the fab's minimum track width to Freerouting (`--router.neck_width_um`): no necked traces
  below it.
### Known limits
- Autorouting a generated board is not complete yet: in CI, 30 passes route the RP2040 example to 527 segments and
  108 vias with 23 nets left. Placement (connector edges, part rotation) is the next step; hand-route or route
  more passes, and always finish with a zone refill and DRC in KiCad.

## 0.7.0 - 2026-12-09
### Added
- KiCad plugin: `hwtool kicad-plugin` installs a "Review with hwtool" button in KiCad's PCB editor (KiCad 6-9). It
  reviews the saved project, writes and opens an HTML report and shows the counts.
- HTML report: `hwtool review ... -o report.html` (one file, filter by severity, search).
- `hwtool review --baseline old.json` (only new findings), `--github` (Actions annotations), `--per-folder`.
- GitHub Action: errors and warnings as annotations on the design files (`annotations`), `new-only` on pull
  requests (compares with the base branch), HTML report in the artifact.
- pre-commit hook `hwtool-review` (`.pre-commit-hooks.yaml`).
- `hwtool bom-check --jlc-parts parts.csv --boards N`: JLCPCB stock, Basic/Extended and LCSC numbers from the parts
  list you download (offline; JLCPCB has no public API).
- Rules S043 (DC supply input without reverse-polarity protection) and S044 (MCU debug interface not reachable),
  with benchmark cases `reverse_polarity` and `debug_access`.
- Reference designs `examples/stm32f103_usb` (ST AN2586) and `examples/lipo_charger_mcp73831` (MCP73831
  datasheet); `tools/specgen.py` reads IC pins from the KiCad symbols. A test regenerates every reference spec.
- Release workflow: manual run publishes an existing tag to PyPI; releases are titled "hwtool v<version>".
### Changed
- Board generator: a crystal wired to an IC is placed with that IC; decoupling capacitors are placed around the IC,
  each beside a supply pin of its rail (RP2040 example: caps further than 3 mm from their pin 15 -> 2), never on
  the antenna edge of an RF module.
- GitHub actions updated to their Node 24 versions (checkout v7, setup-python v7, upload-artifact v7,
  download-artifact v8).
### Fixed
- S018 flagged several pins of one part on the same net (4x VBUS on a USB-C connector) as fighting power outputs;
  only drivers on different parts count now.

## 0.6.2 - 2026-12-09
### Added
- GitHub Action input `artifact-name` (default `hwtool-review`), so the Action can run more than once in a job.

## 0.6.1 - 2026-12-09
### Fixed
- `action.yml` did not load on GitHub (an unquoted description contained `: `). Use the Action at `@v0.6.1` or
  later.

## 0.6.0 - 2026-12-09
### Added
- MIT license; PyPI package metadata (`pip install hwtool` once published) and a `release` workflow that tests,
  builds, publishes to PyPI (trusted publishing, opt-in via the `PUBLISH_PYPI` variable) and creates the GitHub
  release from this changelog when a `v*` tag is pushed.
- Reusable GitHub Action (`action.yml`): review hardware in any repository, job summary, artifact, optional
  pull-request comment, `fail-on` error / warning / never. CI runs it on the examples.
- `docs/RULES.md`: reference of every review rule, generated from the check code by `tools/gen_rules_doc.py`; a
  test keeps it in sync.
- Fab profiles shipped with the package (`hwtool/data/fab_profiles/`): `oshpark_2layer`, `oshpark_4layer`,
  `eurocircuits_6B`, each with its capability-page URL and check date.
- Example `examples/rp2040_minimal`: RP2040 + QSPI flash + USB-C board after Raspberry Pi's minimal design; IC pin
  numbers are read from the official KiCad symbols by `make_spec.py`. Reviews at 0 errors / 0 warnings (tested).
- README: quick start, screenshots, GitHub Action usage; CONTRIBUTING: easy first contributions, release steps.
### Changed
- Reports no longer contain absolute paths: sources (Markdown, JSON and `hwtool diff`) and custom fab-profile
  paths are shown relative to the current folder, or as the file name when outside it.
- `reviews/ci/` (CI output) is no longer committed.

## 0.5.0 - 2026-12-08
### Added
- Knowledge base `knowledge/` with sourced rules: ESP32 module (Espressif schematic checklist and PCB layout
  guide), AP6320x buck (DS41326 Rev. 3-2), AP2114 LDO (Rev. 2.2), RS-485/THVD1410, mains spacing (IPC-2221B /
  IEC 60664-1, marked unverified), lessons.md. `hwtool kb list|show|for|lint`; review reports list the topics
  that apply.
- `hwtool blocks list|extract|add|prove`: reusable circuit blocks with ports, refs renumbered and nets mapped on
  insert. Six draft blocks seeded from esp32_relay (not yet proven on hardware).
- `hwtool lesson add`: lesson in knowledge/lessons.md plus a benchmark case skeleton (bench skips `todo` cases).
- P040: RF module antenna must be at the board edge.
- Pin map `datasheets/pinmaps/AP63205.json`; S034 uses the datasheet theta_JA when a pin map or library entry has one.
- Agents: research step with source ranking and citations, knowledge/blocks first, save findings, lessons loop.
### Changed
- Board generator: RF modules are placed with the body flush to the top board edge (the library courtyard's
  antenna keep-out lies outside the board) and get an antenna keep-out rule area on both copper layers.
- The plugin ships `knowledge/` and `blocks/`.

## 0.4.0 - 2026-12-08
- **Revision / ECO review:** `hwtool diff <old> <new>` (parts, values, footprints, MPNs, DNP, pin-connection
  changes; auto-generated net names ignored), `/hw-diff` skill.
- **Redlined review PDF:** `hwtool redline <design>` marks every error/warning on the schematic and layout
  drawings (numbered red rings) and appends the numbered findings with fixes. KiCad and Altium.
- **Datasheet pin maps:** `datasheets/pinmaps/<MPN>.json` (written by the agent from the datasheet pin table,
  with page reference); `hwtool pins` checks parts library > pin maps > KiCad library. Example: AP2114H vs HA.
- **New checks:** I/O voltage compatibility (S040), ESP32 / S3 / C3 strapping pins (S041), test-point coverage
  (S042), pad-to-pad assembly spacing (P030), fiducials for fine pitch (P031), double-sided assembly (P032).
- **Altium:** schematic and layout PDFs from .SchDoc/.PcbDoc/.PrjPcb (`hwtool pdf`), Altium DRC/ERC reports
  imported into reviews (A001/A002, found automatically or `--report`).
- **HV-aware board placement:** parts with mains/HV pads go to a separate area at the creepage distance, their
  low-voltage helpers stay on the LV side, the GND pour stops before the HV area, boundary marked on Cmts.User.
- **Team dashboard:** `hwtool dashboard` -> reviews/DASHBOARD.md (+ `--pdf`).
- Fixed: circular courtyards (mounting holes) were measured at half size, so the placer could overlap them.

## 0.3.0 - 2026-12-08
- **Design settings and sign-off:** per-design `hwtool.json` (rails, HV nets, ambient, fab, waivers, sign-off),
  found automatically. `hwtool waive` records an accepted finding with reason and approver; reports list waived
  findings separately and show sign-off status.
- **Power checks:** capacitor voltage margin (MLCC/tantalum/electrolytic), resistor power, TVS/zener standoff vs
  rail, diode/MOSFET/BJT voltage margin, LDO junction temperature (S030-S034).
- **HV safety:** creepage/clearance between mains/HV copper and everything else on the PCB (P021; IPC-2221B
  functional, IEC 60664-1-style basic/reinforced).
- **Company parts library** (`parts/library.json`, `hwtool parts list|show|import|approve`): status, verified
  pinouts and footprints, ratings, second sources; review checks B010-B015; spec `"part": "<MPN>"`.
- **Pinout verification** against the official KiCad symbol library (`hwtool pins`); optional official symbols
  in generated drawings (`"library_symbols": true`).
- **KiCad verification** (`hwtool verify`: KiCad ERC/DRC through kicad-cli); generated schematics now carry
  PWR_FLAGs so ERC passes on power nets.
- **BOM health** (`hwtool bom-check`, `--online` for Mouser stock/lifecycle/price).
- **Reviewer benchmark** (`hwtool bench`, `bench/` cases; 34/34 planted problems detected, 0 false positives).
- **CI**: GitHub Actions and GitLab CI (tests, plugin sync, benchmark, review of changed designs via
  `tools/review_changed.py`).
- Custom fab profiles (`fab_profiles/*.json`), `hwtool calc impedance`, `hwtool review` accepts a spec.json.
- Docs: `docs/SECURITY_AND_DATA.md`, `examples/hwtool.example.json`.

## 0.2.0 - 2026-12-08
- **Team packaging:** `pip install -e .` gives the `hwtool` command; `python hw.py` runs without installing;
  Claude Code plugin `hw-agent` (marketplace `hw-tools`) built from the repo by `tools/build_plugin.py`.
- **New commands:** `hwtool doctor` (installation check + self-test), `hwtool example` (reference spec),
  `hwtool --version`.
- **Altium:** native `.SchDoc` (binary and ASCII), `.PcbDoc` and `.PrjPcb` review, no export needed.
- **Professional schematics:** real symbols, power/ground ports, titled functional blocks (spec `block` field),
  zone border and full title block, cover sheet + A3 sheets for large designs (hierarchical KiCad sheets).
- **Professional layout PDFs:** assembly drawings with dimensions, each copper layer, fabrication drawing with
  drill table and notes.
- KiCad reader follows hierarchical sub-sheets natively.
- Routing check: a track running over a pad or via now counts as connected (fixed false "unrouted" errors).
- The footprint cache moves to the user cache folder when hwtool isn't run from a repository checkout
  (`HWTOOL_CACHE` overrides).

## 0.1.0
- First version: KiCad/Protel/OrCAD/PADS/EAGLE/BOM review, spec -> KiCad schematic/board/netlists/BOM, JLCPCB
  Gerbers, calculators, agents and skills.
