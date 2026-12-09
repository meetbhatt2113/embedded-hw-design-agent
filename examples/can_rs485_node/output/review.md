# Hardware Design Review - can_rs485_node

_Generated 2026-12-09 12:23 by hwtool 0.8.0 | fab profile: `jlcpcb_2layer`_

| Source | Format | Contents |
|---|---|---|
| `examples/can_rs485_node/spec.json` | spec | 51 components, 31 nets |

## Summary

| Errors | Warnings | Info | Waived | Verdict |
|---|---|---|---|---|
| 0 | 0 | 10 | 0 | **No automated issues found** |

## Findings

| # | Severity | Rule | Issue | Where |
|---|---|---|---|---|
| 1 | INFO | B010 | 14 part(s) not in the parts library | D2, F1, FB1, J1, J2, J3 |
| 2 | INFO | B015 | 6 part(s) in the library but not yet verified | D1, D3, D4, SW1, U2, U3 |
| 3 | INFO | S006 | Crystal Y1: effective load ~11.5pF | Y1 |
| 4 | INFO | S009 | Connector JP1: 1 signal(s) without ESD protection | JP1, CAN_TERM |
| 5 | INFO | S009 | Connector JP2: 2 signal(s) without ESD protection | JP2, RS485_B, RS485_TERM |
| 6 | INFO | S009 | Connector J3: 2 signal(s) without ESD protection | J3, RS485_A, RS485_B |
| 7 | INFO | S009 | Connector J4: 3 signal(s) without ESD protection | J4, NRST, SWCLK, SWDIO |
| 8 | INFO | S034 | Regulator temperature not checked: rail current unknown | U5 |
| 9 | INFO | S035 | Power budget | U2, U5 |
| 10 | INFO | S042 | No test points | - |

## Details and fixes

### 1. [INFO] B010 - 14 part(s) not in the parts library
- **Parts:** D2, F1, FB1, J1, J2, J3, J4, JP1, JP2, L1, U1, U4, U5, Y1
- **Problem:** D2 (SMAJ33A), F1 (1A), FB1 (BLM18KG601SN1D), J1 (12-24V IN), J2 (CAN), J3 (RS-485), J4 (SWD), JP1 (CAN term), JP2 (RS485 term), L1 (NR5040T4R7N), U1 (STM32F103C8T6), U4 (MAX3485ESA+), U5 (AP2112K-3.3TRG1), Y1 (8MHz)
- **Fix:** Prefer library parts. For new parts: `hwtool parts import <spec.json>`, verify the pinout, then approve.

### 2. [INFO] B015 - 6 part(s) in the library but not yet verified
- **Parts:** D1, D3, D4, SW1, U2, U3
- **Problem:** D1, D3, D4, SW1, U2, U3
- **Fix:** Have someone check pinout and footprint against the datasheet, then `hwtool parts approve <MPN> --by <name>`.

### 3. [INFO] S006 - Crystal Y1: effective load ~11.5pF
- **Parts:** Y1
- **Problem:** With 15pF / 15pF and ~4 pF stray. Must match the crystal's specified CL.
- **Fix:** Pick caps so (C1*C2)/(C1+C2) + Cstray = CL from the crystal datasheet; use NP0/C0G dielectric.

### 4. [INFO] S009 - Connector JP1: 1 signal(s) without ESD protection
- **Parts:** JP1
- **Nets:** CAN_TERM
- **Problem:** Nets: CAN_TERM. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 5. [INFO] S009 - Connector JP2: 2 signal(s) without ESD protection
- **Parts:** JP2
- **Nets:** RS485_B, RS485_TERM
- **Problem:** Nets: RS485_B, RS485_TERM. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 6. [INFO] S009 - Connector J3: 2 signal(s) without ESD protection
- **Parts:** J3
- **Nets:** RS485_A, RS485_B
- **Problem:** Nets: RS485_A, RS485_B. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 7. [INFO] S009 - Connector J4: 3 signal(s) without ESD protection
- **Parts:** J4
- **Nets:** NRST, SWCLK, SWDIO
- **Problem:** Nets: NRST, SWCLK, SWDIO. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 8. [INFO] S034 - Regulator temperature not checked: rail current unknown
- **Parts:** U5
- **Problem:** U5 (+3V3)
- **Fix:** Add "rails": {"<net>": {"current_a": ...}} to hwtool.json or spec.json.

### 9. [INFO] S035 - Power budget
- **Parts:** U2, U5
- **Problem:** +5V from U2 AP63205WU-7: 0 mA of 2 A (datasheet pin map) (lower bound: loads unknown); +3V3 from U5 AP2112K-3.3: 0 mA of 0.6 A (datasheet rating) (lower bound: loads unknown). No current figure for: U1 on +3V3, U3 on +3V3, U4 on +3V3.
- **Fix:** Give the missing figures as "load_ma" on the spec component or "loads": {"U1": 120} (mA) in hwtool.json; use each datasheet's maximum active current.

### 10. [INFO] S042 - No test points
- **Problem:** 51 parts, rails +3V3, +3V3A, +5V, +VIN, VIN_F, VIN_RAW
- **Fix:** Add a test point on every rail, GND and key signals (reset, UART, enable) for bring-up and production test.

## Team knowledge that applies (read before signing off)

- `knowledge/ap63205-buck.md`: AP63200/AP63201/AP63203/AP63205 synchronous buck (Diodes Inc.) (12 rules)
- `knowledge/mains-hv-spacing.md`: Mains / high-voltage spacing (creepage and clearance) (4 rules)
- `knowledge/rs485-interface.md`: RS-485 interface (THVD1410 and general practice) (6 rules)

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
