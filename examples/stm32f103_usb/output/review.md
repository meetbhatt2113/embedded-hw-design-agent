# Hardware Design Review - stm32f103_usb

_Generated 2026-12-09 12:23 by hwtool 0.8.0 | fab profile: `jlcpcb_2layer`_

| Source | Format | Contents |
|---|---|---|
| `examples/stm32f103_usb/spec.json` | spec | 34 components, 48 nets |

## Summary

| Errors | Warnings | Info | Waived | Verdict |
|---|---|---|---|---|
| 0 | 0 | 10 | 0 | **No automated issues found** |

## Findings

| # | Severity | Rule | Issue | Where |
|---|---|---|---|---|
| 1 | INFO | B010 | 9 part(s) not in the parts library | FB1, J1, J2, J3, J4, U1 |
| 2 | INFO | B015 | 3 part(s) in the library but not yet verified | D1, F1, SW1 |
| 3 | INFO | S006 | Crystal Y1: effective load ~11.5pF | Y1 |
| 4 | INFO | S009 | Connector J1: 2 signal(s) without ESD protection | J1, CC1, CC2 |
| 5 | INFO | S009 | Connector J2: 3 signal(s) without ESD protection | J2, NRST, SWCLK, SWDIO |
| 6 | INFO | S009 | Connector J3: 12 signal(s) without ESD protection | J3, PA0, PA1, PA10 |
| 7 | INFO | S009 | Connector J4: 15 signal(s) without ESD protection | J4, PB0, PB1, PB10 |
| 8 | INFO | S034 | Regulator temperature not checked: rail current unknown | U2 |
| 9 | INFO | S035 | Power budget | U2 |
| 10 | INFO | S042 | No test points | - |

## Details and fixes

### 1. [INFO] B010 - 9 part(s) not in the parts library
- **Parts:** FB1, J1, J2, J3, J4, U1, U2, U3, Y1
- **Problem:** FB1 (BLM18KG601SN1D), J1 (USB4105-GF-A), J2 (SWD), J3 (Port A), J4 (Port B), U1 (STM32F103C8T6), U2 (AP2112K-3.3TRG1), U3 (USBLC6-2SC6), Y1 (8MHz)
- **Fix:** Prefer library parts. For new parts: `hwtool parts import <spec.json>`, verify the pinout, then approve.

### 2. [INFO] B015 - 3 part(s) in the library but not yet verified
- **Parts:** D1, F1, SW1
- **Problem:** D1, F1, SW1
- **Fix:** Have someone check pinout and footprint against the datasheet, then `hwtool parts approve <MPN> --by <name>`.

### 3. [INFO] S006 - Crystal Y1: effective load ~11.5pF
- **Parts:** Y1
- **Problem:** With 15pF / 15pF and ~4 pF stray. Must match the crystal's specified CL.
- **Fix:** Pick caps so (C1*C2)/(C1+C2) + Cstray = CL from the crystal datasheet; use NP0/C0G dielectric.

### 4. [INFO] S009 - Connector J1: 2 signal(s) without ESD protection
- **Parts:** J1
- **Nets:** CC1, CC2
- **Problem:** Nets: CC1, CC2. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 5. [INFO] S009 - Connector J2: 3 signal(s) without ESD protection
- **Parts:** J2
- **Nets:** NRST, SWCLK, SWDIO
- **Problem:** Nets: NRST, SWCLK, SWDIO. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 6. [INFO] S009 - Connector J3: 12 signal(s) without ESD protection
- **Parts:** J3
- **Nets:** PA0, PA1, PA10, PA15, PA2, PA3, PA4, PA5, PA6, PA7, PA8, PA9
- **Problem:** Nets: PA0, PA1, PA10, PA15, PA2, PA3, PA4, PA5, PA6, PA7, PA8, PA9. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 7. [INFO] S009 - Connector J4: 15 signal(s) without ESD protection
- **Parts:** J4
- **Nets:** PB0, PB1, PB10, PB11, PB12, PB13, PB14, PB15, PB3, PB4, PB5, PB6, PB7, PB8, PB9
- **Problem:** Nets: PB0, PB1, PB10, PB11, PB12, PB13, PB14, PB15, PB3, PB4, PB5, PB6, PB7, PB8, PB9. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 8. [INFO] S034 - Regulator temperature not checked: rail current unknown
- **Parts:** U2
- **Problem:** U2 (+3V3)
- **Fix:** Add "rails": {"<net>": {"current_a": ...}} to hwtool.json or spec.json.

### 9. [INFO] S035 - Power budget
- **Parts:** U2
- **Problem:** +3V3 from U2 AP2112K-3.3: 0 mA of 0.6 A (datasheet rating) (lower bound: loads unknown). No current figure for: U1 on +3V3.
- **Fix:** Give the missing figures as "load_ma" on the spec component or "loads": {"U1": 120} (mA) in hwtool.json; use each datasheet's maximum active current.

### 10. [INFO] S042 - No test points
- **Problem:** 34 parts, rails +3V3, +3V3A, +5V, VBUS
- **Fix:** Add a test point on every rail, GND and key signals (reset, UART, enable) for bring-up and production test.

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
