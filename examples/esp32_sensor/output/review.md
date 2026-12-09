# Hardware Design Review - esp32_sensor

_Generated 2026-12-09 12:23 by hwtool 0.8.0 | fab profile: `jlcpcb_2layer`_

| Source | Format | Contents |
|---|---|---|
| `examples/esp32_sensor/spec.json` | spec | 22 components, 14 nets |

## Summary

| Errors | Warnings | Info | Waived | Verdict |
|---|---|---|---|---|
| 0 | 0 | 6 | 0 | **No automated issues found** |

## Findings

| # | Severity | Rule | Issue | Where |
|---|---|---|---|---|
| 1 | INFO | B015 | 10 part(s) in the library but not yet verified | D1, D2, F1, J1, J2, J3 |
| 2 | INFO | S009 | Connector J1: 2 signal(s) without ESD protection | J1, CC1, CC2 |
| 3 | INFO | S009 | Connector J2: 2 signal(s) without ESD protection | J2, I2C_SCL, I2C_SDA |
| 4 | INFO | S009 | Connector J3: 2 signal(s) without ESD protection | J3, ESP_RXD, ESP_TXD |
| 5 | INFO | S035 | Power budget | U2 |
| 6 | INFO | S042 | No test points | - |

## Details and fixes

### 1. [INFO] B015 - 10 part(s) in the library but not yet verified
- **Parts:** D1, D2, F1, J1, J2, J3, SW1, SW2, U1, U2
- **Problem:** D1, D2, F1, J1, J2, J3, SW1, SW2, U1, U2
- **Fix:** Have someone check pinout and footprint against the datasheet, then `hwtool parts approve <MPN> --by <name>`.

### 2. [INFO] S009 - Connector J1: 2 signal(s) without ESD protection
- **Parts:** J1
- **Nets:** CC1, CC2
- **Problem:** Nets: CC1, CC2. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 3. [INFO] S009 - Connector J2: 2 signal(s) without ESD protection
- **Parts:** J2
- **Nets:** I2C_SCL, I2C_SDA
- **Problem:** Nets: I2C_SCL, I2C_SDA. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 4. [INFO] S009 - Connector J3: 2 signal(s) without ESD protection
- **Parts:** J3
- **Nets:** ESP_RXD, ESP_TXD
- **Problem:** Nets: ESP_RXD, ESP_TXD. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 5. [INFO] S035 - Power budget
- **Parts:** U2
- **Problem:** +3V3 from U2 AMS1117-3.3: 500 mA of 1 A (datasheet rating).
- **Fix:** Give the missing figures as "load_ma" on the spec component or "loads": {"U1": 120} (mA) in hwtool.json; use each datasheet's maximum active current.

### 6. [INFO] S042 - No test points
- **Problem:** 22 parts, rails +3V3, +5V, VBUS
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
