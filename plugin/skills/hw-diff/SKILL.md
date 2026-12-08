---
name: hw-diff
description: ECO / revision review - compare two versions of a design (KiCad, Altium, spec, netlist) and review every change. Usage - /hw-diff <old design> <new design> [what the change was supposed to do]
---

<!-- engine -->
**Engine (plugin):** run `hwtool <command>` if `hwtool --version` works. Otherwise run `python "<PLUGIN_ROOT>/hw.py" <command>`, where `<PLUGIN_ROOT>` is two folders above this skill's base directory (the folder that contains `hw.py`). Pass this exact engine command to every agent you start. Work files (`designs/`, `reviews/`) go in the user's current project folder.
<!-- /engine -->

Input: `$ARGUMENTS`

1. Run `hwtool diff <old> <new> -o reviews/<name>_diff.md`. Folders, KiCad/Altium projects, specs and netlists all
   work; compare like with like (schematic with schematic).
2. For every change, decide: intended by the ECO request, a side effect, or a mistake. Pins that moved between
   nets without a reason are the usual source of new bugs.
3. Review the new revision as usual (`hwtool review <new>`), then look closely at every block the diff touched
   (power, connectors, MCU pins).
4. Make the redline: `hwtool redline <new> -o reviews/<name>_redline.pdf`.
5. Answer with: a table of changes (part / field or pin / old / new / verdict: intended, side effect, mistake),
   the review findings that concern changed areas, and the report paths.
