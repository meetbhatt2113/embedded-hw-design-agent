---
name: hw-layout
description: Plan a PCB layout (stackup, rules, floorplan, placement, routing guide) for a design, or check a routed board. Usage - /hw-layout <project|spec.json|netlist|.kicad_pcb> [constraints]
---

<!-- engine -->
**Engine:** run `hwtool <command>` (installed once with `pip install -e .` in the AI_Embedded folder). If `hwtool` is not found, run `python hw.py <command>` from the AI_Embedded folder instead. Paths like `designs/` and `reviews/` are relative to the current working folder.
<!-- /engine -->

Delegate to the **hw-layout-designer** agent (Agent tool, subagent_type `hw-layout-designer`) with `$ARGUMENTS`.
If the argument is a bare project name, use `designs/<name>/spec.json` (or `designs/<name>/output/`).

If a `.kicad_pcb` or `.brd` is given, ask the agent for a layout review (the schematic too, if it can be found,
for the cross-check). Otherwise ask for a layout plan.

Report back the files produced, the key decisions (layer count, net-class widths, critical placement), and for
reviews the errors and their fixes.
