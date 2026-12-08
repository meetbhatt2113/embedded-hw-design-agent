<!-- kb {"topic": "Mains / high-voltage spacing (creepage and clearance)", "applies_to": "RELAY|RLY|MAINS|AC_|230V|240V|120V|HV|\\bK\\d+\\b|FINDER|SRD-|G5LE|OMRON", "kind": ["layout", "schematic"], "sources": [
 {"id": "IPC2221B", "title": "IPC-2221B Generic Standard on Printed Board Design, Table 6-1 Electrical Conductor Spacing", "url": "https://www.ipc.org/TOC/IPC-2221B.pdf", "retrieved": "2026-12-08", "verified": false, "note": "values used by hwtool checks/hv.py; confirm against your copy of the standard"},
 {"id": "IEC60664", "title": "IEC 60664-1 Insulation coordination for equipment within low-voltage systems (creepage Table F.5, clearance Table F.2)", "url": "https://webstore.iec.ch/publication/59671", "retrieved": "2026-12-08", "verified": false, "note": "paywalled; hwtool uses a simplified PD2 / material group IIIb / OVC II table"}
]} -->
# Mains spacing

## Layout
- [L] (unverified) Functional spacing between conductors, external uncoated, sea level: 0.6 mm up to 150 V peak, 1.25 mm up to 300 V, 2.5 mm up to 500 V. (src: IPC2221B)
- [L] (unverified) 250 Vrms mains to SELV/logic, pollution degree 2, material group IIIb (FR-4): basic insulation about 2.5 mm creepage, reinforced (double) about 5.0 mm. hwtool's P021 check uses these values. (src: IEC60664)
- [L] (unverified) Mains parts belong in their own board area, with no GND pour, no low-voltage parts and no LV traces inside the spacing; add a milled slot (>= 1 mm wide) where the distance is short. hwtool's placer and P021 check apply this. (src: IEC60664)
- [L] (unverified) Relay coil-to-contact insulation is the relay's own rating (see its datasheet); the PCB must keep the same distance between the coil-drive copper and the contact copper. (src: IEC60664)
