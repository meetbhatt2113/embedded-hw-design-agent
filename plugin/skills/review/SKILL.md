---
name: review
description: Schematic review. Finds what is wrong in a schematic (KiCad, Altium, OrCAD, PADS, EAGLE, netlist, BOM, PDF or image) and gives the fix for each problem. Usage - /review <file or folder> [fab] [notes about the board]
---

<!-- engine -->
**Engine (plugin):** run `hwtool <command>` if `hwtool --version` works. Otherwise run `python "<PLUGIN_ROOT>/hw.py" <command>`, where `<PLUGIN_ROOT>` is two folders above this skill's base directory (the folder that contains `hw.py`). Pass this exact engine command to every agent you start. Work files (`designs/`, `reviews/`) go in the user's current project folder.
<!-- /engine -->

# /review - schematic review

Input: `$ARGUMENTS`

## 1. Find the design
- If a path was given, use it. If none was given, search the current folder and `designs/` for
  `*.kicad_sch *.kicad_pro *.PrjPcb *.SchDoc *.PcbDoc *.NET *.net *.tel *.asc *.sch *.csv *.pdf *.png *.jpg`. If several unrelated designs
  turn up, ask which one.
- Altium: pass the `.PrjPcb` (or its folder) so every sheet is merged into one netlist; hwtool reads
  `.SchDoc`/`.PcbDoc` natively, no export needed.

## 2. Run the review
Delegate to the **hw-design-reviewer** agent (Agent tool, subagent_type `hw-design-reviewer` (installed as `hw-agent:hw-design-reviewer`; use the name the Agent tool lists)). Tell it:
- the file paths and any board context the user gave (purpose, input voltage, environment, fab),
- **scope: schematic review** (skip layout unless a `.kicad_pcb`/`.brd`/`.PcbDoc` was also given),
- to run `hwtool review <files> -o reviews/<name>_hwtool.md`, to confirm or drop every automated
  finding, to do the full manual block-by-block review (power, MCU, clocks, reset/boot, interfaces, protection,
  analog, discretes, BOM), and to write `reviews/<name>_review.md`.

If the agent can't be used, do these steps yourself following the hw-design-reviewer agent's instructions.

## 3. Answer the user
Reply in this format:

**Verdict:** Ready / Ready after fixes / Not ready (Critical: n, Major: n, Minor: n)

| # | Severity | Where (parts / nets) | Problem | Fix |
|---|---|---|---|---|

Then:
- the full detail for Critical and Major items (why it matters, the exact values and part numbers for the fix),
- what could not be checked and why,
- the report paths,
- an offer: "Shall I apply these fixes?" If the design came from `designs/<p>/spec.json`, fixing means editing
  the spec, running `hwtool generate`, and reviewing again.
