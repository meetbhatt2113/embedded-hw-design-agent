# Hardware Design Review - rp2040_minimal

_Generated 2026-12-09 12:23 by hwtool 0.8.0 | fab profile: `jlcpcb_2layer`_

| Source | Format | Contents |
|---|---|---|
| `examples/rp2040_minimal/spec.json` | spec | 40 components, 55 nets |

## Summary

| Errors | Warnings | Info | Waived | Verdict |
|---|---|---|---|---|
| 0 | 0 | 10 | 0 | **No automated issues found** |

## Findings

| # | Severity | Rule | Issue | Where |
|---|---|---|---|---|
| 1 | INFO | B010 | 10 part(s) not in the parts library | J1, J2, J3, J4, SW1, U1 |
| 2 | INFO | B015 | 3 part(s) in the library but not yet verified | D1, F1, SW2 |
| 3 | INFO | S006 | Crystal Y1: effective load ~11.5pF | Y1 |
| 4 | INFO | S009 | Connector J1: 2 signal(s) without ESD protection | J1, CC1, CC2 |
| 5 | INFO | S009 | Connector J2: 2 signal(s) without ESD protection | J2, SWCLK, SWDIO |
| 6 | INFO | S009 | Connector J3: 16 signal(s) without ESD protection | J3, GPIO0, GPIO1, GPIO10 |
| 7 | INFO | S009 | Connector J4: 13 signal(s) without ESD protection | J4, GPIO16, GPIO17, GPIO18 |
| 8 | INFO | S034 | Regulator temperature not checked: rail current unknown | U2 |
| 9 | INFO | S035 | Power budget | U2 |
| 10 | INFO | S042 | No test points | - |

## Details and fixes

### 1. [INFO] B010 - 10 part(s) not in the parts library
- **Parts:** J1, J2, J3, J4, SW1, U1, U2, U3, U4, Y1
- **Problem:** J1 (USB4105-GF-A), J2 (SWD), J3 (GPIO 0-15), J4 (GPIO 16-29), SW1 (BOOTSEL), U1 (RP2040), U2 (AP2112K-3.3TRG1), U3 (USBLC6-2SC6), U4 (W25Q16JVSSIQ), Y1 (ABM8-272-T3)
- **Fix:** Prefer library parts. For new parts: `hwtool parts import <spec.json>`, verify the pinout, then approve.

### 2. [INFO] B015 - 3 part(s) in the library but not yet verified
- **Parts:** D1, F1, SW2
- **Problem:** D1, F1, SW2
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

### 5. [INFO] S009 - Connector J2: 2 signal(s) without ESD protection
- **Parts:** J2
- **Nets:** SWCLK, SWDIO
- **Problem:** Nets: SWCLK, SWDIO. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 6. [INFO] S009 - Connector J3: 16 signal(s) without ESD protection
- **Parts:** J3
- **Nets:** GPIO0, GPIO1, GPIO10, GPIO11, GPIO12, GPIO13, GPIO14, GPIO15, GPIO2, GPIO3, GPIO4, GPIO5, GPIO6, GPIO7, GPIO8, GPIO9
- **Problem:** Nets: GPIO0, GPIO1, GPIO10, GPIO11, GPIO12, GPIO13, GPIO14, GPIO15, GPIO2, GPIO3, GPIO4, GPIO5, GPIO6, GPIO7, GPIO8. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 7. [INFO] S009 - Connector J4: 13 signal(s) without ESD protection
- **Parts:** J4
- **Nets:** GPIO16, GPIO17, GPIO18, GPIO19, GPIO20, GPIO21, GPIO22, GPIO23, GPIO24, GPIO26, GPIO27, GPIO28, GPIO29
- **Problem:** Nets: GPIO16, GPIO17, GPIO18, GPIO19, GPIO20, GPIO21, GPIO22, GPIO23, GPIO24, GPIO26, GPIO27, GPIO28, GPIO29. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 8. [INFO] S034 - Regulator temperature not checked: rail current unknown
- **Parts:** U2
- **Problem:** U2 (+3V3)
- **Fix:** Add "rails": {"<net>": {"current_a": ...}} to hwtool.json or spec.json.

### 9. [INFO] S035 - Power budget
- **Parts:** U2
- **Problem:** +3V3 from U2 AP2112K-3.3: 0 mA of 0.6 A (datasheet rating) (lower bound: loads unknown). No current figure for: U1 on +3V3, U4 on +3V3.
- **Fix:** Give the missing figures as "load_ma" on the spec component or "loads": {"U1": 120} (mA) in hwtool.json; use each datasheet's maximum active current.

### 10. [INFO] S042 - No test points
- **Problem:** 40 parts, rails +1V1, +3V3, +5V, VBUS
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
