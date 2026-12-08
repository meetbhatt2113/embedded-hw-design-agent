---
name: hw-layout
description: Plan a PCB layout (stackup, rules, floorplan, placement, routing guide) for a design, or check a routed board. Usage - /hw-layout <project|spec.json|netlist|.kicad_pcb> [constraints]
---

<!-- engine -->
**Engine (plugin):** run `hwtool <command>` if `hwtool --version` works. Otherwise run `python "<PLUGIN_ROOT>/hw.py" <command>`, where `<PLUGIN_ROOT>` is two folders above this skill's base directory (the folder that contains `hw.py`). Pass this exact engine command to every agent you start. Work files (`designs/`, `reviews/`) go in the user's current project folder.
<!-- /engine -->

Delegate to the **hw-layout-designer** agent (Agent tool, subagent_type `hw-layout-designer` (installed as `hw-agent:hw-layout-designer`; use the name the Agent tool lists)) with `$ARGUMENTS`.
If the argument is a bare project name, use `designs/<name>/spec.json` (or `designs/<name>/output/`).

If a `.kicad_pcb` or `.brd` is given, ask the agent for a layout review (the schematic too, if it can be found,
for the cross-check). Otherwise ask for a layout plan.

Report back the files produced, the key decisions (layer count, net-class widths, critical placement), and for
reviews the errors and their fixes.
