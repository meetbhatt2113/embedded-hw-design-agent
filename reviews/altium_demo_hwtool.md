# Hardware Design Review - demo + demo

_Generated 2026-12-08 14:54 by hwtool | fab profile: `jlcpcb_2layer`_

| Source | Format | Contents |
|---|---|---|
| `examples\altium_demo\demo.PrjPcb` | altium_sch | 7 components, 11 nets |
| `examples\altium_demo\demo.PcbDoc` | altium_pcb | 3 components, 3 nets, 2-layer layout, 4 tracks, 2 vias |

## Summary

| Errors | Warnings | Info | Verdict |
|---|---|---|---|
| 7 | 5 | 3 | **NOT READY - fix errors first** |

## Findings

| # | Severity | Rule | Issue | Where |
|---|---|---|---|---|
| 1 | ERROR | P001 | Track width 0.1 mm below fab minimum 0.127 mm | +3V3 |
| 2 | ERROR | P003 | Via drill [0.2] mm below fab minimum 0.3 mm | - |
| 3 | ERROR | P003 | Via annular ring [0.125] mm below 0.13 mm | - |
| 4 | ERROR | P006 | 1 net(s) not fully routed | LED |
| 5 | ERROR | S007 | Duplicate reference designators | R2 |
| 6 | ERROR | S014 | U1 power/ground pin 4 (VDD2) is not connected | U1, unconnected-(U1-Pad4) |
| 7 | ERROR | X001 | 4 schematic part(s) missing on PCB | D1, R1, R2, U2 |
| 8 | WARNING | P002 | 1 power/ground net(s) routed with thin tracks | +3V3 |
| 9 | WARNING | S001 | Net 'LED_K' has only one connection (R1.2) | R1, LED_K |
| 10 | WARNING | S001 | Net 'LED_KK' has only one connection (D1.A) | D1, LED_KK |
| 11 | WARNING | S003 | No bulk capacitor (>=1 uF) on rail '+3V3' | C1, +3V3 |
| 12 | WARNING | S011 | LED D1 has no series current-limiting resistor | D1, GND, LED_KK |
| 13 | INFO | N000 | Parser note | - |
| 14 | INFO | P010 | No mounting holes found | - |
| 15 | INFO | S001 | 5 pin(s) left unconnected without a No-Connect flag | J1, R2, U1, U2 |

## Details and fixes

### 1. [ERROR] P001 - Track width 0.1 mm below fab minimum 0.127 mm
- **Nets:** +3V3
- **Source:** demo
- **Problem:** Nets: +3V3. The fab (jlcpcb_2layer) cannot reliably etch this.
- **Fix:** Widen to >= 0.127 mm, or move to a fab profile/process that supports it.

### 2. [ERROR] P003 - Via drill [0.2] mm below fab minimum 0.3 mm
- **Source:** demo
- **Problem:** Fab will reject the job or charge for an advanced process.
- **Fix:** Use >= 0.3 mm drill (e.g. 0.3/0.6 mm via).

### 3. [ERROR] P003 - Via annular ring [0.125] mm below 0.13 mm
- **Source:** demo
- **Problem:** Drill wander will break out of the pad -> open circuits.
- **Fix:** Increase via diameter to drill + 2 x 0.13 mm (e.g. 0.3 mm drill / 0.6 mm pad).

### 4. [ERROR] P006 - 1 net(s) not fully routed
- **Nets:** LED
- **Source:** demo
- **Problem:** LED (2 islands). (Zone connectivity is approximated - confirm with the tool's DRC/unrouted count.)
- **Fix:** Finish routing (ratsnest must be empty) and refill zones before generating Gerbers.

### 5. [ERROR] S007 - Duplicate reference designators
- **Parts:** R2
- **Source:** demo
- **Problem:** R2 appear more than once. Netlist import, BOM and assembly will merge or drop parts.
- **Fix:** Re-annotate the schematic (KiCad: Tools > Annotate; Altium: Tools > Annotation).

### 6. [ERROR] S014 - U1 power/ground pin 4 (VDD2) is not connected
- **Parts:** U1
- **Nets:** unconnected-(U1-Pad4)
- **Source:** demo
- **Problem:** Every supply and ground pin of an IC must be connected; a floating VDD/VSS/VBAT/EP pin causes brown-outs, latch-up or a dead part.
- **Fix:** Connect it to the correct rail/GND (e.g. tie VBAT to VDD if no backup battery, connect the exposed pad to GND with thermal vias).

### 7. [ERROR] X001 - 4 schematic part(s) missing on PCB
- **Parts:** D1, R1, R2, U2
- **Problem:** D1, R1, R2, U2
- **Fix:** Update PCB from schematic (KiCad F8 / Altium ECO).

### 8. [WARNING] P002 - 1 power/ground net(s) routed with thin tracks
- **Nets:** +3V3
- **Source:** demo
- **Problem:** +3V3: min 0.1 mm. IPC-2221: 1 A on 1 oz outer copper (10 C rise) needs ~0.30 mm.
- **Fix:** Size power tracks for the real current (`python -m hwtool calc trace --current <A>`), typ. >= 0.4-0.5 mm for 1 A, or use pours/planes.

### 9. [WARNING] S001 - Net 'LED_K' has only one connection (R1.2)
- **Parts:** R1
- **Nets:** LED_K
- **Source:** demo
- **Problem:** A named net with a single pin usually means a typo in a label, a missing wire, or a signal that goes nowhere.
- **Fix:** Check label spelling / connect the other end; if intentionally unused, delete the label and place a No-Connect flag.

### 10. [WARNING] S001 - Net 'LED_KK' has only one connection (D1.A)
- **Parts:** D1
- **Nets:** LED_KK
- **Source:** demo
- **Problem:** A named net with a single pin usually means a typo in a label, a missing wire, or a signal that goes nowhere.
- **Fix:** Check label spelling / connect the other end; if intentionally unused, delete the label and place a No-Connect flag.

### 11. [WARNING] S003 - No bulk capacitor (>=1 uF) on rail '+3V3'
- **Parts:** C1
- **Nets:** +3V3
- **Source:** demo
- **Problem:** Only small caps (100nF) on +3V3.
- **Fix:** Add a 4.7-22 uF ceramic bulk capacitor near the load / regulator output.

### 12. [WARNING] S011 - LED D1 has no series current-limiting resistor
- **Parts:** D1
- **Nets:** GND, LED_KK
- **Source:** demo
- **Problem:** An LED driven directly from a rail or GPIO draws uncontrolled current: burns the LED and/or the GPIO.
- **Fix:** Add a series resistor: R = (Vsupply - Vf) / If, e.g. (3.3-2.0)/2 mA = 680 ohm (`python -m hwtool calc led --vs 3.3 --vf 2.0 --ma 2`).

### 13. [INFO] N000 - Parser note
- **Source:** demo
- **Problem:** Altium project: 1 schematic sheet(s): demo.SchDoc
- **Fix:** -

### 14. [INFO] P010 - No mounting holes found
- **Source:** demo
- **Problem:** Board has no recognised mounting holes.
- **Fix:** Add M2.5/M3 mounting holes if the board will be fixed in an enclosure.

### 15. [INFO] S001 - 5 pin(s) left unconnected without a No-Connect flag
- **Parts:** J1, R2, U1, U2
- **Source:** demo
- **Problem:** Pins: U1.4, J1.1, U2.1, U2.2, R2.1
- **Fix:** Confirm each is intentionally unused (per datasheet unused-pin guidance) and add No-Connect flags so ERC stays clean.

## Manual review checklist (not machine-checkable - the reviewer agent covers these)
- Pin numbers / pin functions of every IC match the datasheet (and the footprint pad numbering)
- Footprints match the exact package & MPN (SOT-23 pinout variants, QFN exposed pad, connector mating side)
- Voltage levels between ICs are compatible (3.3 V vs 5 V I/O, level shifters where needed)
- Absolute-max ratings: capacitor voltage rating (>= 1.5-2x rail; MLCC DC-bias derating), resistor power, diode current
- Power budget: regulator dissipation (Vin-Vout) x I, thermal pad, current rating of connectors/fuses
- Reverse-polarity, over-voltage and inrush protection on the power input
- Programming / debug access (SWD/JTAG/UART + BOOT/RESET), test points on rails and key signals
- Strapping pins at correct levels during boot (ESP32 GPIO0/2/12/15, STM32 BOOT0, etc.)
- Analog: ADC reference filtering, separate AGND return, anti-alias RC
- RF: antenna keep-out (no copper under module antenna), 50 ohm feed, matching network
- Layout: return paths over solid GND, no splits under high-speed signals, thermal vias, creepage/clearance for HV
