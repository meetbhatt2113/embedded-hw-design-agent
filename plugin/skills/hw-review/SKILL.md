---
name: hw-review
description: Review a schematic or PCB layout (KiCad, Altium, OrCAD, PADS, EAGLE, netlist, BOM, PDF or image) and report what is wrong and how to fix it. Usage - /hw-review <file or folder> [fab profile]
---

<!-- engine -->
**Engine (plugin):** run `hwtool <command>` if `hwtool --version` works. Otherwise run `python "<PLUGIN_ROOT>/hw.py" <command>`, where `<PLUGIN_ROOT>` is two folders above this skill's base directory (the folder that contains `hw.py`). Pass this exact engine command to every agent you start. Work files (`designs/`, `reviews/`) go in the user's current project folder.
<!-- /engine -->

Delegate to the **hw-design-reviewer** agent (Agent tool, subagent_type `hw-design-reviewer` (installed as `hw-agent:hw-design-reviewer`; use the name the Agent tool lists)) with the path(s)
in `$ARGUMENTS` and any context the user gave (purpose of the board, fab, operating environment).

If no path was given, look for design files in the current folder (`*.kicad_sch *.kicad_pcb *.PrjPcb *.SchDoc *.PcbDoc *.NET *.net *.sch
*.brd *.csv *.pdf`) and ask which to review if there are several unrelated ones.

When it returns, show the verdict, the Critical/Major findings with their fixes, and the path to the full report.
