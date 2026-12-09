# Embedded HW Design Agent

AI-assisted embedded hardware design: KiCad schematic generation, PCB layout planning, autorouting and rule-based
design review for KiCad and Altium. Free and open source (MIT). No AI is needed for the review itself.

![Generated schematic](images/schematic.png)

## What it does
- **Reviews** schematics, boards and BOMs (KiCad, Altium, OrCAD/Allegro, PADS, EAGLE) against the
  [review rules](RULES.md): missing decoupling, floating enables, USB-C CC mistakes, I2C pull-ups, regulator
  overheating and overload (power budget), reverse polarity, debug access, fab limits, HV creepage and more. Every
  finding says what is wrong, why it matters and how to fix it.
- **Generates** a KiCad schematic, placed board, netlists, BOM and PDF drawing set from a JSON spec, and
  **autoroutes** the board with Freerouting (`hwtool route`).
- **Runs where you work:** command line, KiCad PCB editor button, GitHub Action with annotations and
  pull-request comments, pre-commit hook, Claude Code agents.

## Start
```bash
pip install git+https://github.com/meetbhatt2113/embedded-hw-design-agent.git
hwtool review path/to/kicad_project -o review.html
```

| Read | |
|---|---|
| [README](https://github.com/meetbhatt2113/embedded-hw-design-agent#readme) | Setup, every command, the KiCad plugin, the GitHub Action, pre-commit |
| [Review rules](RULES.md) | Every check: what it catches, why, how to fix |
| [Contributing](CONTRIBUTING.md) | Add a design rule, a fab profile, a reference design or a check |
| [Design data](SECURITY_AND_DATA.md) | What stays on your computer, what Claude sees |
| [Reference designs](https://github.com/meetbhatt2113/embedded-hw-design-agent/tree/main/examples) | RP2040, STM32F103 USB, ESP32-S3 USB, CAN + RS-485 node, Li-Po charger |
