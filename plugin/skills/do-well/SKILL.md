---
name: do-well
description: Full design flow - make the schematic from a requirement, review it independently, fix every issue, review again until it is clean, then prepare the layout plan. Usage - /do-well <what to build> (e.g. /do-well STM32G0 board, 24V input, 2x RS485, 4 relays, USB-C debug)
---

<!-- engine -->
**Engine (plugin):** run `hwtool <command>` if `hwtool --version` works. Otherwise run `python "<PLUGIN_ROOT>/hw.py" <command>`, where `<PLUGIN_ROOT>` is two folders above this skill's base directory (the folder that contains `hw.py`). Pass this exact engine command to every agent you start. Work files (`designs/`, `reviews/`) go in the user's current project folder.
<!-- /engine -->

# /do-well - design, review, fix, repeat

Requirement: `$ARGUMENTS`

The designer and the reviewer are separate agents, so the review is an independent second opinion, not a self-check.

## Step 1 - Design
Delegate to **hw-schematic-designer** (Agent tool, subagent_type `hw-schematic-designer` (installed as `hw-agent:hw-schematic-designer`; use the name the Agent tool lists)) with the full
requirement. It must:
- research first: `hwtool kb for` the parts, reuse proven blocks (`hwtool blocks list`), look up datasheets/app notes for anything new, cite sources in design_notes.md and save new findings to `knowledge/` (`hwtool kb lint` clean),
- write the requirements first (stage 0): `designs/<project>/requirements.json` with measurable targets, a
  priority and a proof method for each, plus bench tests (`hwtool reqs init`), and state its assumptions,
- write `designs/<project>/design_notes.md` in stages (Key takeaways, 1. Requirements, 2. Architecture,
  3. Schematic, 4. Validation, 5. Layout guidance, 6. Manufacturing, 7. Test, VERIFY, FAQ, Sources),
- write `designs/<project>/spec.json` using datasheet pin numbers,
- run `hwtool generate designs/<project>/spec.json` and fix its own hwtool errors,
- trace every requirement to parts and tests: `hwtool reqs check designs/<project>` (no errors) and
  `hwtool testplan designs/<project>`,
- return the project name and the output folder.

If the requirement leaves out something that changes the architecture (supply source, MCU family, key
interfaces), ask the user one short question first. Otherwise go ahead with stated defaults.

## Step 2 - Independent review
Delegate to **hw-design-reviewer** (subagent_type `hw-design-reviewer` (installed as `hw-agent:hw-design-reviewer`; use the name the Agent tool lists)) with
`designs/<project>/output/<project>.kicad_sch`, `designs/<project>/spec.json`, `design_notes.md` and the original
requirement, plus `requirements.json` and `traceability.md`. Ask for a schematic review that also checks **that the
design meets every requirement in requirements.json** (every
requested feature is present, voltages and currents are adequate). It writes
`designs/<project>/reviews/round<N>.md`.

## Step 3 - Fix loop (at most 3 rounds)
If the review has any Critical or Major finding:
1. Send the findings to **hw-schematic-designer** (continue the same agent with SendMessage if available)
   and have it fix `spec.json`, regenerate, and list what changed for each finding (or why a finding is a false
   positive).
2. Run Step 2 again with round N+1.
Stop when there are no Critical/Major findings left, or after 3 rounds. In that case list what is still open and
why.

## Step 4 - Layout preparation
Delegate to **hw-layout-designer** (subagent_type `hw-layout-designer` (installed as `hw-agent:hw-layout-designer`; use the name the Agent tool lists)) for `designs/<project>/` to produce
`designs/<project>/layout/layout_plan.md` (stackup, net classes, rules, floorplan, placement table, routing
order) and adjust the `.kicad_dru`. Skip this step if the user only asked for a schematic.

## Step 5 - Final answer to the user
- **Result:** project folder, number of review rounds, final verdict.
- **Files:** `.kicad_pro`/`.kicad_sch` (KiCad; Altium can import via File > Import Wizard > KiCad),
  `.kicad_pcb` (initial board: real footprints, nets, block placement, outline, GND pour; not routed),
  `_protel.NET` (Altium/PADS/OrCAD/EasyEDA), `.net`, `_bom.csv`, `.kicad_dru`, `design_notes.md`,
  `requirements.json`, `traceability.md`, `bringup_test_plan.md` (first power-up and test checklist),
  `layout/layout_plan.md`, review reports, **plus PDFs**: `<project>_schematic.pdf`, `design_notes.pdf`,
  `layout/layout_plan.pdf`, `reviews/round<N>.pdf` (and `<board>_layout.pdf` once a `.kicad_pcb` exists).
  Before answering, run `hwtool pdf designs/<project>` to (re)create every PDF.
- **Requirements:** how many are met by the design, which are open or need a bench test, and that a person must
  approve `requirements.json` (approved_by) before ordering.
- **Design summary:** the blocks and the key parts with the reason for each.
- **Fixed during review:** a short list of the problems the review found and how each was fixed.
- **Sources used:** the knowledge topics, datasheets and app notes the design follows (with URLs), and any new `knowledge/` files or blocks created.
- **Still open / VERIFY before ordering:** pinouts and footprints to check against datasheets, remaining Minor
  items.
- **Checks run:** results of `hwtool pins` (pinouts vs KiCad library), `hwtool bom-check` (sourcing), and
  `hwtool verify` (KiCad ERC) if KiCad is installed.
- **Next steps:** open in KiCad, refine the placement, route, press B to fill zones, run DRC, save; then
  `hwtool gerber designs/<project>/output/<project>.kicad_pcb --spec designs/<project>/spec.json`
  for the JLCPCB zip + BOM/CPL. Then run
  `/review` (or `/hw-layout <board>.kicad_pcb`) on the routed board.
