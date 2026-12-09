# Hardware Design Review - esp32s3_usb

_Generated 2026-12-09 12:23 by hwtool 0.8.0 | fab profile: `jlcpcb_2layer`_

| Source | Format | Contents |
|---|---|---|
| `examples/esp32s3_usb/spec.json` | spec | 21 components, 41 nets |

## Summary

| Errors | Warnings | Info | Waived | Verdict |
|---|---|---|---|---|
| 0 | 0 | 8 | 0 | **No automated issues found** |

## Findings

| # | Severity | Rule | Issue | Where |
|---|---|---|---|---|
| 1 | INFO | B010 | 6 part(s) not in the parts library | J1, J2, J3, J4, U1, U3 |
| 2 | INFO | B015 | 5 part(s) in the library but not yet verified | D1, F1, SW1, SW2, U2 |
| 3 | INFO | S009 | Connector J1: 2 signal(s) without ESD protection | J1, CC1, CC2 |
| 4 | INFO | S009 | Connector J2: 2 signal(s) without ESD protection | J2, ESP_RXD, ESP_TXD |
| 5 | INFO | S009 | Connector J3: 13 signal(s) without ESD protection | J3, IO1, IO10, IO11 |
| 6 | INFO | S009 | Connector J4: 14 signal(s) without ESD protection | J4, IO16, IO17, IO18 |
| 7 | INFO | S035 | Power budget | U2 |
| 8 | INFO | S042 | No test points | - |

## Details and fixes

### 1. [INFO] B010 - 6 part(s) not in the parts library
- **Parts:** J1, J2, J3, J4, U1, U3
- **Problem:** J1 (USB4105-GF-A), J2 (UART0), J3 (GPIO A), J4 (GPIO B), U1 (ESP32-S3-WROOM-1-N8R2), U3 (USBLC6-2SC6)
- **Fix:** Prefer library parts. For new parts: `hwtool parts import <spec.json>`, verify the pinout, then approve.

### 2. [INFO] B015 - 5 part(s) in the library but not yet verified
- **Parts:** D1, F1, SW1, SW2, U2
- **Problem:** D1, F1, SW1, SW2, U2
- **Fix:** Have someone check pinout and footprint against the datasheet, then `hwtool parts approve <MPN> --by <name>`.

### 3. [INFO] S009 - Connector J1: 2 signal(s) without ESD protection
- **Parts:** J1
- **Nets:** CC1, CC2
- **Problem:** Nets: CC1, CC2. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 4. [INFO] S009 - Connector J2: 2 signal(s) without ESD protection
- **Parts:** J2
- **Nets:** ESP_RXD, ESP_TXD
- **Problem:** Nets: ESP_RXD, ESP_TXD. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 5. [INFO] S009 - Connector J3: 13 signal(s) without ESD protection
- **Parts:** J3
- **Nets:** IO1, IO10, IO11, IO12, IO13, IO14, IO15, IO4, IO5, IO6, IO7, IO8, IO9
- **Problem:** Nets: IO1, IO10, IO11, IO12, IO13, IO14, IO15, IO4, IO5, IO6, IO7, IO8, IO9. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 6. [INFO] S009 - Connector J4: 14 signal(s) without ESD protection
- **Parts:** J4
- **Nets:** IO16, IO17, IO18, IO21, IO35, IO36, IO37, IO38, IO39, IO40, IO41, IO42, IO47, IO48
- **Problem:** Nets: IO16, IO17, IO18, IO21, IO35, IO36, IO37, IO38, IO39, IO40, IO41, IO42, IO47, IO48. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 7. [INFO] S035 - Power budget
- **Parts:** U2
- **Problem:** +3V3 from U2 AMS1117-3.3: 500 mA of 1 A (datasheet rating).
- **Fix:** Give the missing figures as "load_ma" on the spec component or "loads": {"U1": 120} (mA) in hwtool.json; use each datasheet's maximum active current.

### 8. [INFO] S042 - No test points
- **Problem:** 21 parts, rails +3V3, +5V, VBUS
- **Fix:** Add a test point on every rail, GND and key signals (reset, UART, enable) for bring-up and production test.

## Team knowledge that applies (read before signing off)

- `knowledge/esp32-module.md`: ESP32 module (ESP32-WROOM-32 / -32E / WROVER) (14 rules)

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
