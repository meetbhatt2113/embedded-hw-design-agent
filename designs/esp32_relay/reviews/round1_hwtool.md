# Hardware Design Review - esp32_relay

_Generated 2026-12-08 10:26 by hwtool | fab profile: `jlcpcb_2layer`_

| Source | Format | Contents |
|---|---|---|
| `designs\esp32_relay\output\esp32_relay.kicad_sch` | kicad_sch (native parser) | 111 components, 105 nets |

## Summary

| Errors | Warnings | Info | Verdict |
|---|---|---|---|
| 0 | 0 | 8 | **No automated issues found** |

## Findings

| # | Severity | Rule | Issue | Where |
|---|---|---|---|---|
| 1 | INFO | S009 | Connector J2: 2 signal(s) without ESD protection | J2, USB_CC1, USB_CC2 |
| 2 | INFO | S009 | Connector J9: 4 signal(s) without ESD protection | J9, EXP_IO13, EXP_IO14, EXP_IO21 |
| 3 | INFO | S009 | Connector J3: 3 signal(s) without ESD protection | J3, RLY1_COM, RLY1_NC, RLY1_NO |
| 4 | INFO | S009 | Connector J4: 3 signal(s) without ESD protection | J4, RLY2_COM, RLY2_NC, RLY2_NO |
| 5 | INFO | S009 | Connector J5: 3 signal(s) without ESD protection | J5, RLY3_COM, RLY3_NC, RLY3_NO |
| 6 | INFO | S009 | Connector J6: 3 signal(s) without ESD protection | J6, RLY4_COM, RLY4_NC, RLY4_NO |
| 7 | INFO | S009 | Connector JP1: 1 signal(s) without ESD protection | JP1, RS485_TERM |
| 8 | INFO | S009 | Connector JP2: 1 signal(s) without ESD protection | JP2, CAN_TERM_H |

## Details and fixes

### 1. [INFO] S009 - Connector J2: 2 signal(s) without ESD protection
- **Parts:** J2
- **Nets:** USB_CC1, USB_CC2
- **Problem:** Nets: USB_CC1, USB_CC2. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 2. [INFO] S009 - Connector J9: 4 signal(s) without ESD protection
- **Parts:** J9
- **Nets:** EXP_IO13, EXP_IO14, EXP_IO21, EXP_IO22
- **Problem:** Nets: EXP_IO13, EXP_IO14, EXP_IO21, EXP_IO22. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 3. [INFO] S009 - Connector J3: 3 signal(s) without ESD protection
- **Parts:** J3
- **Nets:** RLY1_COM, RLY1_NC, RLY1_NO
- **Problem:** Nets: RLY1_COM, RLY1_NC, RLY1_NO. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 4. [INFO] S009 - Connector J4: 3 signal(s) without ESD protection
- **Parts:** J4
- **Nets:** RLY2_COM, RLY2_NC, RLY2_NO
- **Problem:** Nets: RLY2_COM, RLY2_NC, RLY2_NO. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 5. [INFO] S009 - Connector J5: 3 signal(s) without ESD protection
- **Parts:** J5
- **Nets:** RLY3_COM, RLY3_NC, RLY3_NO
- **Problem:** Nets: RLY3_COM, RLY3_NC, RLY3_NO. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 6. [INFO] S009 - Connector J6: 3 signal(s) without ESD protection
- **Parts:** J6
- **Nets:** RLY4_COM, RLY4_NC, RLY4_NO
- **Problem:** Nets: RLY4_COM, RLY4_NC, RLY4_NO. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 7. [INFO] S009 - Connector JP1: 1 signal(s) without ESD protection
- **Parts:** JP1
- **Nets:** RS485_TERM
- **Problem:** Nets: RS485_TERM. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 8. [INFO] S009 - Connector JP2: 1 signal(s) without ESD protection
- **Parts:** JP2
- **Nets:** CAN_TERM_H
- **Problem:** Nets: CAN_TERM_H. Fine for internal board-to-board links; not for external user-facing connectors.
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
