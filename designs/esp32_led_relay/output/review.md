# Hardware Design Review - esp32_led_relay

_Generated 2026-12-08 16:49 by hwtool 0.3.0 | fab profile: `jlcpcb_2layer`_

| Source | Format | Contents |
|---|---|---|
| `designs/esp32_led_relay/spec.json` | spec | 45 components, 26 nets |

## Summary

| Errors | Warnings | Info | Waived | Verdict |
|---|---|---|---|---|
| 0 | 0 | 5 | 0 | **No automated issues found** |

## Findings

| # | Severity | Rule | Issue | Where |
|---|---|---|---|---|
| 1 | INFO | B010 | 8 part(s) not in the company parts library | D3, D4, D6, D7, F1, J1 |
| 2 | INFO | B015 | 10 part(s) in the library but not yet verified | D1, D2, D5, J3, J4, Q1 |
| 3 | INFO | S009 | Connector J1: 1 signal(s) without ESD protection | J1, DC_JACK |
| 4 | INFO | S009 | Connector J2: 2 signal(s) without ESD protection | J2, PROG_RX, PROG_TX |
| 5 | INFO | S009 | Connector J4: 3 signal(s) without ESD protection | J4, LOAD_COM, LOAD_NC, LOAD_NO |

## Details and fixes

### 1. [INFO] B010 - 8 part(s) not in the company parts library
- **Parts:** D3, D4, D6, D7, F1, J1, J2, Q2
- **Problem:** D3 (ESD5Z3.3T1G), D4 (ESD5Z3.3T1G), D6 (1N4007), D7 (KT-0603Y), F1 (1206L110THYR), J1 (PJ-102AH), J2 (2.54 mm 1x03 male header (generic)), Q2 (BC547BTA)
- **Fix:** Prefer library parts. For new parts: `hwtool parts import <spec.json>`, verify the pinout, then approve.

### 2. [INFO] B015 - 10 part(s) in the library but not yet verified
- **Parts:** D1, D2, D5, J3, J4, Q1, SW1, SW2, U1, U2
- **Problem:** D1, D2, D5, J3, J4, Q1, SW1, SW2, U1, U2
- **Fix:** Have someone check pinout and footprint against the datasheet, then `hwtool parts approve <MPN> --by <name>`.

### 3. [INFO] S009 - Connector J1: 1 signal(s) without ESD protection
- **Parts:** J1
- **Nets:** DC_JACK
- **Problem:** Nets: DC_JACK. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 4. [INFO] S009 - Connector J2: 2 signal(s) without ESD protection
- **Parts:** J2
- **Nets:** PROG_RX, PROG_TX
- **Problem:** Nets: PROG_RX, PROG_TX. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 5. [INFO] S009 - Connector J4: 3 signal(s) without ESD protection
- **Parts:** J4
- **Nets:** LOAD_COM, LOAD_NC, LOAD_NO
- **Problem:** Nets: LOAD_COM, LOAD_NC, LOAD_NO. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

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
