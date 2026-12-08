---
name: hw-review
description: Review a schematic or PCB layout (KiCad, Altium, OrCAD, PADS, EAGLE, netlist, BOM, PDF or image) and report what is wrong and how to fix it. Usage - /hw-review <file or folder> [fab profile]
---

<!-- engine -->
**Engine:** run `hwtool <command>` (installed once with `pip install -e .` in the AI_Embedded folder). If `hwtool` is not found, run `python hw.py <command>` from the AI_Embedded folder instead. Paths like `designs/` and `reviews/` are relative to the current working folder.
<!-- /engine -->

Delegate to the **hw-design-reviewer** agent (Agent tool, subagent_type `hw-design-reviewer`) with the path(s)
in `$ARGUMENTS` and any context the user gave (purpose of the board, fab, operating environment).

If no path was given, look for design files in the current folder (`*.kicad_sch *.kicad_pcb *.PrjPcb *.SchDoc *.PcbDoc *.NET *.net *.sch
*.brd *.csv *.pdf`) and ask which to review if there are several unrelated ones.

When it returns, show the verdict, the Critical/Major findings with their fixes, and the path to the full report.
