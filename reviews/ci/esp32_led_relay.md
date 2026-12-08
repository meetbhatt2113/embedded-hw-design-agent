# Hardware Design Review - esp32_led_relay + esp32_led_relay

_Generated 2026-12-08 17:30 by hwtool 0.3.0 | fab profile: `jlcpcb_2layer`_

| Source | Format | Contents |
|---|---|---|
| `C:\Users\administrator\OneDrive - Tirex Transmission Private Limited\Documents\AI_Embedded\designs\esp32_led_relay\output\esp32_led_relay.kicad_sch` | kicad_sch (native parser) | 45 components, 53 nets |
| `C:\Users\administrator\OneDrive - Tirex Transmission Private Limited\Documents\AI_Embedded\designs\esp32_led_relay\output\esp32_led_relay.kicad_pcb` | kicad_pcb | 45 components, 26 nets, 2-layer layout, 0 tracks, 0 vias |

## Summary

| Errors | Warnings | Info | Waived | Verdict |
|---|---|---|---|---|
| 1 | 1 | 6 | 0 | **NOT READY - fix errors first** |

## Findings

| # | Severity | Rule | Issue | Where |
|---|---|---|---|---|
| 1 | ERROR | P006 | 25 net(s) not fully routed | +3V3, +5V, EN |
| 2 | WARNING | P007 | 6 decoupling capacitor(s) far from their IC supply pin | C1, C2, C3, C4, C5, C6 |
| 3 | INFO | B010 | 8 part(s) not in the company parts library | D3, D4, D6, D7, F1, J1 |
| 4 | INFO | B015 | 10 part(s) in the library but not yet verified | D1, D2, D5, J3, J4, Q1 |
| 5 | INFO | P010 | No mounting holes found | - |
| 6 | INFO | S009 | Connector J1: 1 signal(s) without ESD protection | J1, DC_JACK |
| 7 | INFO | S009 | Connector J2: 2 signal(s) without ESD protection | J2, PROG_RX, PROG_TX |
| 8 | INFO | S009 | Connector J4: 3 signal(s) without ESD protection | J4, LOAD_COM, LOAD_NC, LOAD_NO |

## Details and fixes

### 1. [ERROR] P006 - 25 net(s) not fully routed
- **Nets:** +3V3, +5V, EN, BTN1_EXT, BTN2_EXT, RLY_DRV, IO0, BTN_LED, BTN_RLY, DC_FUSED, RLY_B, D2_A, LED_A, RLY_LED_A, DC_JACK, PROG_TX, PROG_RX, LOAD_COM, LOAD_NO, LOAD_NC, RP_GATE, ESP_TXD, ESP_RXD, LED_CTRL, RLY_CTRL
- **Source:** esp32_led_relay
- **Problem:** +3V3 (13 islands); +5V (8 islands); EN (5 islands); BTN1_EXT (4 islands); BTN2_EXT (4 islands); RLY_DRV (4 islands); IO0 (4 islands); BTN_LED (3 islands); BTN_RLY (3 islands); DC_FUSED (3 islands); RLY_B (3 islands); D2_A (2 islands); LED_A (2 islands); RLY_LED_A (2 islands); DC_JACK (2 islands); PROG_TX (2 islands); PROG_RX (2 islands); LOAD_COM (2 islands); LOAD_NO (2 islands); LOAD_NC (2 islands); RP_GATE (2 islands); ESP_TXD (2 islands); ESP_RXD (2 islands); LED_CTRL (2 islands); RLY_CTRL (2 islands). (Zone connectivity is approximated - confirm with the tool's DRC/unrouted count.)
- **Fix:** Finish routing (ratsnest must be empty) and refill zones before generating Gerbers.

### 2. [WARNING] P007 - 6 decoupling capacitor(s) far from their IC supply pin
- **Parts:** C1, C2, C3, C4, C5, C6
- **Source:** esp32_led_relay
- **Problem:** C3 on +3V3: 23.9 mm; C6 on +3V3: 22.3 mm; C4 on +3V3: 21.0 mm; C5 on +3V3: 20.9 mm; C2 on +5V: 9.0 mm; C1 on +5V: 5.9 mm. Target <= 3.0 mm; loop inductance grows with distance and kills HF decoupling.
- **Fix:** Place each 100 nF directly at its VDD pin (same layer if possible), with a via to GND right at the cap pad; route supply -> cap -> pin.

### 3. [INFO] B010 - 8 part(s) not in the company parts library
- **Parts:** D3, D4, D6, D7, F1, J1, J2, Q2
- **Source:** esp32_led_relay
- **Problem:** D3 (ESD5Z3.3T1G), D4 (ESD5Z3.3T1G), D6 (1N4007), D7 (KT-0603Y), F1 (1206L110THYR), J1 (PJ-102AH), J2 (2.54 mm 1x03 male header (generic)), Q2 (BC547BTA)
- **Fix:** Prefer library parts. For new parts: `hwtool parts import <spec.json>`, verify the pinout, then approve.

### 4. [INFO] B015 - 10 part(s) in the library but not yet verified
- **Parts:** D1, D2, D5, J3, J4, Q1, SW1, SW2, U1, U2
- **Source:** esp32_led_relay
- **Problem:** D1, D2, D5, J3, J4, Q1, SW1, SW2, U1, U2
- **Fix:** Have someone check pinout and footprint against the datasheet, then `hwtool parts approve <MPN> --by <name>`.

### 5. [INFO] P010 - No mounting holes found
- **Source:** esp32_led_relay
- **Problem:** Board has no recognised mounting holes.
- **Fix:** Add M2.5/M3 mounting holes if the board will be fixed in an enclosure.

### 6. [INFO] S009 - Connector J1: 1 signal(s) without ESD protection
- **Parts:** J1
- **Nets:** DC_JACK
- **Source:** esp32_led_relay
- **Problem:** Nets: DC_JACK. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 7. [INFO] S009 - Connector J2: 2 signal(s) without ESD protection
- **Parts:** J2
- **Nets:** PROG_RX, PROG_TX
- **Source:** esp32_led_relay
- **Problem:** Nets: PROG_RX, PROG_TX. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 8. [INFO] S009 - Connector J4: 3 signal(s) without ESD protection
- **Parts:** J4
- **Nets:** LOAD_COM, LOAD_NC, LOAD_NO
- **Source:** esp32_led_relay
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
