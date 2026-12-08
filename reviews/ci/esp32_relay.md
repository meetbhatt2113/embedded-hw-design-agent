# Hardware Design Review - esp32_relay + esp32_relay

_Generated 2026-12-08 17:30 by hwtool 0.3.0 | fab profile: `jlcpcb_2layer`_

| Source | Format | Contents |
|---|---|---|
| `C:\Users\administrator\OneDrive - Tirex Transmission Private Limited\Documents\AI_Embedded\designs\esp32_relay\output\esp32_relay.kicad_sch` | kicad_sch (native parser) | 119 components, 107 nets |
| `C:\Users\administrator\OneDrive - Tirex Transmission Private Limited\Documents\AI_Embedded\designs\esp32_relay\output\esp32_relay.kicad_pcb` | kicad_pcb | 119 components, 80 nets, 2-layer layout, 0 tracks, 0 vias |

## Summary

| Errors | Warnings | Info | Waived | Verdict |
|---|---|---|---|---|
| 2 | 1 | 12 | 0 | **NOT READY - fix errors first** |

## Findings

| # | Severity | Rule | Issue | Where |
|---|---|---|---|---|
| 1 | ERROR | P006 | 79 net(s) not fully routed | +12V, +3V3, +5V_BUCK |
| 2 | ERROR | P030 | 1 part pair(s) with pads closer than 0.2 mm | F2, H1 |
| 3 | WARNING | P007 | 14 decoupling capacitor(s) far from their IC supply pin | C1, C2, C3, C4, C6, C7 |
| 4 | INFO | B015 | 50 part(s) in the library but not yet verified | D1, D10, D11, D12, D13, D14 |
| 5 | INFO | P012 | USB on a 2-layer 1.6 mm board | - |
| 6 | INFO | P031 | Fine-pitch parts but no fiducials | J2 |
| 7 | INFO | S009 | Connector J9: 4 signal(s) without ESD protection | J9, EXP_IO13, EXP_IO14, EXP_IO21 |
| 8 | INFO | S009 | Connector JP2: 1 signal(s) without ESD protection | JP2, CAN_TERM_H |
| 9 | INFO | S009 | Connector JP1: 1 signal(s) without ESD protection | JP1, RS485_TERM |
| 10 | INFO | S009 | Connector J3: 3 signal(s) without ESD protection | J3, RLY1_COM, RLY1_NC, RLY1_NO |
| 11 | INFO | S009 | Connector J4: 3 signal(s) without ESD protection | J4, RLY2_COM, RLY2_NC, RLY2_NO |
| 12 | INFO | S009 | Connector J5: 3 signal(s) without ESD protection | J5, RLY3_COM, RLY3_NC, RLY3_NO |
| 13 | INFO | S009 | Connector J6: 3 signal(s) without ESD protection | J6, RLY4_COM, RLY4_NC, RLY4_NO |
| 14 | INFO | S034 | Regulator temperature not checked: rail current unknown | U3 |
| 15 | INFO | S042 | 4 rail(s) without a test point | +12V_F, +12V_IN, +5V_USB |

## Details and fixes

### 1. [ERROR] P006 - 79 net(s) not fully routed
- **Nets:** +12V, +3V3, +5V_BUCK, VBUS, EN, +5V, CANH_BUS, CANL_BUS, IO0, RLY1_DRV, RLY2_DRV, RLY3_DRV, RLY4_DRV, RS485_A_BUS, RS485_B_BUS, USB_DP, USB_DN, RS485_DE, BUCK_SW, CAN_SPLIT, +12V_F, RP_GATE, USB_CC1, USB_CC2, RLY1_COM, RLY1_NO, RLY1_NC, RLY2_COM, RLY2_NO, RLY2_NC
- **Source:** esp32_relay
- **Problem:** +12V (22 islands); +3V3 (20 islands); +5V_BUCK (8 islands); VBUS (7 islands); EN (6 islands); +5V (5 islands); CANH_BUS (5 islands); CANL_BUS (5 islands); IO0 (5 islands); RLY1_DRV (4 islands); RLY2_DRV (4 islands); RLY3_DRV (4 islands); RLY4_DRV (4 islands); RS485_A_BUS (4 islands); RS485_B_BUS (4 islands); USB_DP (4 islands); USB_DN (4 islands); RS485_DE (4 islands); BUCK_SW (3 islands); CAN_SPLIT (3 islands); +12V_F (3 islands); RP_GATE (3 islands); USB_CC1 (3 islands); USB_CC2 (3 islands); RLY1_COM (3 islands) .... (Zone connectivity is approximated - confirm with the tool's DRC/unrouted count.)
- **Fix:** Finish routing (ratsnest must be empty) and refill zones before generating Gerbers.

### 2. [ERROR] P030 - 1 part pair(s) with pads closer than 0.2 mm
- **Parts:** F2, H1
- **Source:** esp32_relay
- **Problem:** F2-H1: 0.00 mm (OVERLAP). Pads of different parts this close bridge with solder and block rework / AOI.
- **Fix:** Keep >= 0.25 mm pad-to-pad between parts (>= 0.5 mm next to tall or THT parts); check courtyards in the EDA DRC.

### 3. [WARNING] P007 - 14 decoupling capacitor(s) far from their IC supply pin
- **Parts:** C1, C2, C3, C4, C6, C7, C8, C9, C10, C11, C13, C14, C15, C16
- **Source:** esp32_relay
- **Problem:** C14 on +12V: 17.3 mm; C2 on +12V: 16.0 mm; C7 on +5V_BUCK: 15.6 mm; C6 on +5V_BUCK: 14.8 mm; C4 on +12V: 14.3 mm; C16 on +3V3: 12.7 mm; C15 on +3V3: 11.0 mm; C9 on +3V3: 9.5 mm; C13 on +3V3: 9.1 mm; C10 on +3V3: 7.9 mm; C11 on +3V3: 7.8 mm; C3 on +12V: 7.7 mm; C1 on +12V: 6.7 mm; C8 on +5V: 3.6 mm. Target <= 3.0 mm; loop inductance grows with distance and kills HF decoupling.
- **Fix:** Place each 100 nF directly at its VDD pin (same layer if possible), with a via to GND right at the cap pad; route supply -> cap -> pin.

### 4. [INFO] B015 - 50 part(s) in the library but not yet verified
- **Parts:** D1, D10, D11, D12, D13, D14, D15, D16, D17, D18, D19, D2, D3, D4, D6, D7, D8, D9, F1, F2, J1, J2, J3, J4, J5, J6, J7, J8, J9, JP1
- **Source:** esp32_relay
- **Problem:** D1, D10, D11, D12, D13, D14, D15, D16, D17, D18, D19, D2, D3, D4, D6, D7, D8, D9, F1, F2, J1, J2, J3, J4, J5, J6, J7, J8, J9, JP1, JP2, L1, L2, Q1, Q2, Q3, Q4, Q5, Q6, Q7
- **Fix:** Have someone check pinout and footprint against the datasheet, then `hwtool parts approve <MPN> --by <name>`.

### 5. [INFO] P012 - USB on a 2-layer 1.6 mm board
- **Source:** esp32_relay
- **Problem:** 90 ohm differential on 1.6 mm 2-layer needs very wide traces; Full-Speed USB tolerates it, High-Speed may not.
- **Fix:** Use the fab's impedance calculator; consider 4-layer or 0.8-1.0 mm board for HS USB.

### 6. [INFO] P031 - Fine-pitch parts but no fiducials
- **Parts:** J2
- **Source:** esp32_relay
- **Problem:** J2 (0.50 mm)
- **Fix:** Add 3 global fiducials (1 mm copper, 2-3 mm mask opening) in an L pattern, plus local fiducials next to <= 0.5 mm pitch parts, for pick-and-place accuracy.

### 7. [INFO] S009 - Connector J9: 4 signal(s) without ESD protection
- **Parts:** J9
- **Nets:** EXP_IO13, EXP_IO14, EXP_IO21, EXP_IO22
- **Source:** esp32_relay
- **Problem:** Nets: EXP_IO13, EXP_IO14, EXP_IO21, EXP_IO22. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 8. [INFO] S009 - Connector JP2: 1 signal(s) without ESD protection
- **Parts:** JP2
- **Nets:** CAN_TERM_H
- **Source:** esp32_relay
- **Problem:** Nets: CAN_TERM_H. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 9. [INFO] S009 - Connector JP1: 1 signal(s) without ESD protection
- **Parts:** JP1
- **Nets:** RS485_TERM
- **Source:** esp32_relay
- **Problem:** Nets: RS485_TERM. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 10. [INFO] S009 - Connector J3: 3 signal(s) without ESD protection
- **Parts:** J3
- **Nets:** RLY1_COM, RLY1_NC, RLY1_NO
- **Source:** esp32_relay
- **Problem:** Nets: RLY1_COM, RLY1_NC, RLY1_NO. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 11. [INFO] S009 - Connector J4: 3 signal(s) without ESD protection
- **Parts:** J4
- **Nets:** RLY2_COM, RLY2_NC, RLY2_NO
- **Source:** esp32_relay
- **Problem:** Nets: RLY2_COM, RLY2_NC, RLY2_NO. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 12. [INFO] S009 - Connector J5: 3 signal(s) without ESD protection
- **Parts:** J5
- **Nets:** RLY3_COM, RLY3_NC, RLY3_NO
- **Source:** esp32_relay
- **Problem:** Nets: RLY3_COM, RLY3_NC, RLY3_NO. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 13. [INFO] S009 - Connector J6: 3 signal(s) without ESD protection
- **Parts:** J6
- **Nets:** RLY4_COM, RLY4_NC, RLY4_NO
- **Source:** esp32_relay
- **Problem:** Nets: RLY4_COM, RLY4_NC, RLY4_NO. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 14. [INFO] S034 - Regulator temperature not checked: rail current unknown
- **Parts:** U3
- **Source:** esp32_relay
- **Problem:** U3 (+3V3)
- **Fix:** Add "rails": {"<net>": {"current_a": ...}} to hwtool.json or spec.json.

### 15. [INFO] S042 - 4 rail(s) without a test point
- **Nets:** +12V_F, +12V_IN, +5V_USB, VBUS
- **Source:** esp32_relay
- **Problem:** +12V_F, +12V_IN, +5V_USB, VBUS
- **Fix:** Add a test point (or an accessible pad) on each rail so it can be measured in production test.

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
