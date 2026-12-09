# Hardware Design Review - bt_speaker + bt_speaker

_Generated 2026-12-09 14:25 by hwtool 0.8.0 | fab profile: `jlcpcb_2layer`_

| Source | Format | Contents |
|---|---|---|
| `designs/bt_speaker/output/bt_speaker.kicad_sch` | kicad_sch (native parser) | 79 components, 81 nets |
| `designs/bt_speaker/output/bt_speaker.kicad_pcb` | kicad_pcb | 79 components, 47 nets, 2-layer layout, 0 tracks, 0 vias |

## Summary

| Errors | Warnings | Info | Waived | Verdict |
|---|---|---|---|---|
| 1 | 3 | 9 | 0 | **NOT READY - fix errors first** |

## Findings

| # | Severity | Rule | Issue | Where |
|---|---|---|---|---|
| 1 | ERROR | P006 | 46 net(s) not fully routed | +3V3, VBUS, VSYS_SW |
| 2 | WARNING | P007 | 6 decoupling capacitor(s) far from their IC supply pin | C2, C7, C8, C10, C15, C16 |
| 3 | WARNING | S003 | No bulk capacitor (>=1 uF) on rail 'PROT_VCC' | C3, PROT_VCC |
| 4 | WARNING | S010 | Possible split rail: +5V_AMP, VBUS | +5V_AMP, VBUS |
| 5 | INFO | B010 | 14 part(s) not in the parts library | D5, F1, J2, J3, J4, L1 |
| 6 | INFO | B015 | 13 part(s) in the library but not yet verified | D1, D2, D3, D4, J1, Q2 |
| 7 | INFO | P010 | No mounting holes found | - |
| 8 | INFO | P031 | Fine-pitch parts but no fiducials | J1, Q1, U6, U7 |
| 9 | INFO | S009 | Connector J1: 2 signal(s) without ESD protection | J1, USB_CC1, USB_CC2 |
| 10 | INFO | S009 | Connector J3: 4 signal(s) without ESD protection | J3, EN, IO0, PROG_RXD |
| 11 | INFO | S009 | Connector J4: 2 signal(s) without ESD protection | J4, SPK_N, SPK_P |
| 12 | INFO | S035 | Power budget | U3, U6 |
| 13 | INFO | S042 | 3 rail(s) without a test point | PROT_VCC, PWR_G, VBUS_IN |

## Details and fixes

### 1. [ERROR] P006 - 46 net(s) not fully routed
- **Nets:** +3V3, VBUS, VSYS_SW, +5V_AMP, VBAT, EN, VSYS, VBUS_IN, GND_BAT, IO0, BAT_ADC, BTN_PLAY, BTN_VOLUP, BTN_VOLDN, PROT_VCC, CHG_STAT, PWR_G, USB_DET, BOOST_FB, BOOST_EN, LED_CHG_A, LED_FULL_A, LED_BT_A, USB_CC1, USB_CC2, PROG_TXD, PROG_RXD, SPK_P, SPK_N, BOOST_SW
- **Source:** bt_speaker
- **Problem:** +3V3 (13 islands); VBUS (9 islands); VSYS_SW (9 islands); +5V_AMP (9 islands); VBAT (7 islands); EN (7 islands); VSYS (6 islands); VBUS_IN (6 islands); GND_BAT (5 islands); IO0 (5 islands); BAT_ADC (4 islands); BTN_PLAY (4 islands); BTN_VOLUP (4 islands); BTN_VOLDN (4 islands); PROT_VCC (3 islands); CHG_STAT (3 islands); PWR_G (3 islands); USB_DET (3 islands); BOOST_FB (3 islands); BOOST_EN (3 islands); LED_CHG_A (2 islands); LED_FULL_A (2 islands); LED_BT_A (2 islands); USB_CC1 (2 islands); USB_CC2 (2 islands) .... (Zone connectivity is approximated - confirm with the tool's DRC/unrouted count.)
- **Fix:** Finish routing (ratsnest must be empty) and refill zones before generating Gerbers.

### 2. [WARNING] P007 - 6 decoupling capacitor(s) far from their IC supply pin
- **Parts:** C2, C7, C8, C10, C15, C16
- **Source:** bt_speaker
- **Problem:** C10 on +3V3: 17.6 mm; C8 on +3V3: 4.0 mm; C15 on +5V_AMP: 4.0 mm; C16 on +5V_AMP: 3.9 mm; C7 on VSYS_SW: 3.5 mm; C2 on VBAT: 3.5 mm. Target <= 3.0 mm; loop inductance grows with distance and kills HF decoupling.
- **Fix:** Place each 100 nF directly at its VDD pin (same layer if possible), with a via to GND right at the cap pad; route supply -> cap -> pin.

### 3. [WARNING] S003 - No bulk capacitor (>=1 uF) on rail 'PROT_VCC'
- **Parts:** C3
- **Nets:** PROT_VCC
- **Source:** bt_speaker
- **Problem:** Only small caps (100nF 16V X7R) on PROT_VCC.
- **Fix:** Add a 4.7-22 uF ceramic bulk capacitor near the load / regulator output.

### 4. [WARNING] S010 - Possible split rail: +5V_AMP, VBUS
- **Nets:** +5V_AMP, VBUS
- **Source:** bt_speaker
- **Problem:** These nets all look like a 5 V rail but form 2 unconnected islands (VBUS; +5V_AMP). Islands with no regulator: VBUS; +5V_AMP - those are probably unpowered. Usually a label typo ('+3V3' vs '3.3V') or a missing ferrite/0R.
- **Fix:** Use one net name for one rail. For a filtered analog rail feed it from the main rail through a ferrite bead (e.g. 600 ohm@100MHz) + 1 uF/100 nF, and name it e.g. +3V3A.

### 5. [INFO] B010 - 14 part(s) not in the parts library
- **Parts:** D5, F1, J2, J3, J4, L1, Q1, SW1, U1, U2, U3, U4, U6, U7
- **Source:** bt_speaker
- **Problem:** D5 (KT-0603B), F1 (1206L150THYR), J2 (S2B-PH-K-S), J3 (2.54 mm 2x03 male header (generic)), J4 (B2B-XH-A), L1 (74438357010), Q1 (FS8205A), SW1 (PCM12SMTR), U1 (MCP73831T-2ACI/OT), U2 (DW01A), U3 (TLV75733PDBVR), U4 (TLV803SDBZR), U6 (TPS61023DRLR), U7 (MAX98357AETE+T)
- **Fix:** Prefer library parts. For new parts: `hwtool parts import <spec.json>`, verify the pinout, then approve.

### 6. [INFO] B015 - 13 part(s) in the library but not yet verified
- **Parts:** D1, D2, D3, D4, J1, Q2, Q3, SW2, SW3, SW4, SW5, SW6, U5
- **Source:** bt_speaker
- **Problem:** D1, D2, D3, D4, J1, Q2, Q3, SW2, SW3, SW4, SW5, SW6, U5
- **Fix:** Have someone check pinout and footprint against the datasheet, then `hwtool parts approve <MPN> --by <name>`.

### 7. [INFO] P010 - No mounting holes found
- **Source:** bt_speaker
- **Problem:** Board has no recognised mounting holes.
- **Fix:** Add M2.5/M3 mounting holes if the board will be fixed in an enclosure.

### 8. [INFO] P031 - Fine-pitch parts but no fiducials
- **Parts:** J1, Q1, U6, U7
- **Source:** bt_speaker
- **Problem:** J1 (0.50 mm), Q1 (0.65 mm), U6 (0.50 mm), U7 (0.44 mm)
- **Fix:** Add 3 global fiducials (1 mm copper, 2-3 mm mask opening) in an L pattern, plus local fiducials next to <= 0.5 mm pitch parts, for pick-and-place accuracy.

### 9. [INFO] S009 - Connector J1: 2 signal(s) without ESD protection
- **Parts:** J1
- **Nets:** USB_CC1, USB_CC2
- **Source:** bt_speaker
- **Problem:** Nets: USB_CC1, USB_CC2. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 10. [INFO] S009 - Connector J3: 4 signal(s) without ESD protection
- **Parts:** J3
- **Nets:** EN, IO0, PROG_RXD, PROG_TXD
- **Source:** bt_speaker
- **Problem:** Nets: EN, IO0, PROG_RXD, PROG_TXD. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 11. [INFO] S009 - Connector J4: 2 signal(s) without ESD protection
- **Parts:** J4
- **Nets:** SPK_N, SPK_P
- **Source:** bt_speaker
- **Problem:** Nets: SPK_N, SPK_P. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 12. [INFO] S035 - Power budget
- **Parts:** U3, U6
- **Source:** bt_speaker
- **Problem:** +3V3 from U3 TLV75733PDBV: 500 mA of 1 A (datasheet pin map); +5V_AMP from U6 TPS61023: 750 mA of 1.5 A (datasheet pin map). No current figure for: U4 on +3V3, U7 on +5V_AMP.
- **Fix:** Give the missing figures as "load_ma" on the spec component or "loads": {"U1": 120} (mA) in hwtool.json; use each datasheet's maximum active current.

### 13. [INFO] S042 - 3 rail(s) without a test point
- **Nets:** PROT_VCC, PWR_G, VBUS_IN
- **Source:** bt_speaker
- **Problem:** PROT_VCC, PWR_G, VBUS_IN
- **Fix:** Add a test point (or an accessible pad) on each rail so it can be measured in production test.

## Team knowledge that applies (read before signing off)

- `knowledge/bt-audio-sink.md`: Bluetooth audio sink choice (Classic A2DP vs LE Audio) and ESP32 A2DP sink (5 rules)
- `knowledge/esp32-module.md`: ESP32 module (ESP32-WROOM-32 / -32E / WROVER) (14 rules)
- `knowledge/li-ion-1s-charge-protect.md`: 1S Li-ion charging, load sharing and cell protection (MCP73831, AN1149, DW01A + FS8205A) (12 rules)
- `knowledge/max98357a-amp.md`: MAX98357A/B I2S Class-D amplifier (Analog Devices / Maxim) (10 rules)
- `knowledge/tps61023-boost.md`: TPS61023 synchronous boost (TI) (6 rules)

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
