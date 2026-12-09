---
name: hw-design
description: Create a new embedded hardware schematic from a requirement (e.g. "/hw-design ESP32-S3 board with USB-C, 2x relays, RS485"). Produces a KiCad schematic, Altium/OrCAD/PADS netlists, BOM and a self-review.
---

<!-- engine -->
**Engine:** run `hwtool <command>` (installed once with `pip install -e .` in the AI_Embedded folder). If `hwtool` is not found, run `python hw.py <command>` from the AI_Embedded folder instead. Paths like `designs/` and `reviews/` are relative to the current working folder.
<!-- /engine -->

Delegate to the **hw-schematic-designer** agent (Agent tool, subagent_type `hw-schematic-designer`). Pass along
the user's full requirement text: `$ARGUMENTS`, any files they mentioned, and their target EDA tool and fab if
they gave them.

When it returns, give the user:
- the output folder and how to open it (KiCad: open `<project>.kicad_pro`; Altium: import `<project>_protel.NET`
  or use File > Import Wizard > KiCad; OrCAD/PADS/EasyEDA: import the Protel netlist),
- the requirements (stage 0, `requirements.json`): how many the design meets, which are open, and that a person
  must approve them; plus `traceability.md` and the bring-up checklist `bringup_test_plan.md`,
- the self-review result (errors/warnings left and why),
- the "VERIFY BEFORE LAYOUT" list,
- the next step: `/hw-layout <project>`.
