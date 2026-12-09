# Hardware Design Review - bt_speaker

_Generated 2026-12-09 14:25 by hwtool 0.8.0 | fab profile: `jlcpcb_2layer`_

| Source | Format | Contents |
|---|---|---|
| `designs/bt_speaker/spec.json` | spec | 79 components, 47 nets |

## Summary

| Errors | Warnings | Info | Waived | Verdict |
|---|---|---|---|---|
| 0 | 2 | 7 | 0 | **Review warnings before release** |

## Findings

| # | Severity | Rule | Issue | Where |
|---|---|---|---|---|
| 1 | WARNING | S003 | No bulk capacitor (>=1 uF) on rail 'PROT_VCC' | C3, PROT_VCC |
| 2 | WARNING | S010 | Possible split rail: +5V_AMP, VBUS | +5V_AMP, VBUS |
| 3 | INFO | B010 | 14 part(s) not in the parts library | D5, F1, J2, J3, J4, L1 |
| 4 | INFO | B015 | 13 part(s) in the library but not yet verified | D1, D2, D3, D4, J1, Q2 |
| 5 | INFO | S009 | Connector J1: 2 signal(s) without ESD protection | J1, USB_CC1, USB_CC2 |
| 6 | INFO | S009 | Connector J3: 4 signal(s) without ESD protection | J3, EN, IO0, PROG_RXD |
| 7 | INFO | S009 | Connector J4: 2 signal(s) without ESD protection | J4, SPK_N, SPK_P |
| 8 | INFO | S035 | Power budget | U3, U6 |
| 9 | INFO | S042 | 3 rail(s) without a test point | PROT_VCC, PWR_G, VBUS_IN |

## Details and fixes

### 1. [WARNING] S003 - No bulk capacitor (>=1 uF) on rail 'PROT_VCC'
- **Parts:** C3
- **Nets:** PROT_VCC
- **Problem:** Only small caps (100nF 16V X7R) on PROT_VCC.
- **Fix:** Add a 4.7-22 uF ceramic bulk capacitor near the load / regulator output.

### 2. [WARNING] S010 - Possible split rail: +5V_AMP, VBUS
- **Nets:** +5V_AMP, VBUS
- **Problem:** These nets all look like a 5 V rail but form 2 unconnected islands (VBUS; +5V_AMP). Islands with no regulator: VBUS; +5V_AMP - those are probably unpowered. Usually a label typo ('+3V3' vs '3.3V') or a missing ferrite/0R.
- **Fix:** Use one net name for one rail. For a filtered analog rail feed it from the main rail through a ferrite bead (e.g. 600 ohm@100MHz) + 1 uF/100 nF, and name it e.g. +3V3A.

### 3. [INFO] B010 - 14 part(s) not in the parts library
- **Parts:** D5, F1, J2, J3, J4, L1, Q1, SW1, U1, U2, U3, U4, U6, U7
- **Problem:** D5 (KT-0603B), F1 (1206L150THYR), J2 (S2B-PH-K-S), J3 (2.54 mm 2x03 male header (generic)), J4 (B2B-XH-A), L1 (74438357010), Q1 (FS8205A), SW1 (PCM12SMTR), U1 (MCP73831T-2ACI/OT), U2 (DW01A), U3 (TLV75733PDBVR), U4 (TLV803SDBZR), U6 (TPS61023DRLR), U7 (MAX98357AETE+T)
- **Fix:** Prefer library parts. For new parts: `hwtool parts import <spec.json>`, verify the pinout, then approve.

### 4. [INFO] B015 - 13 part(s) in the library but not yet verified
- **Parts:** D1, D2, D3, D4, J1, Q2, Q3, SW2, SW3, SW4, SW5, SW6, U5
- **Problem:** D1, D2, D3, D4, J1, Q2, Q3, SW2, SW3, SW4, SW5, SW6, U5
- **Fix:** Have someone check pinout and footprint against the datasheet, then `hwtool parts approve <MPN> --by <name>`.

### 5. [INFO] S009 - Connector J1: 2 signal(s) without ESD protection
- **Parts:** J1
- **Nets:** USB_CC1, USB_CC2
- **Problem:** Nets: USB_CC1, USB_CC2. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 6. [INFO] S009 - Connector J3: 4 signal(s) without ESD protection
- **Parts:** J3
- **Nets:** EN, IO0, PROG_RXD, PROG_TXD
- **Problem:** Nets: EN, IO0, PROG_RXD, PROG_TXD. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 7. [INFO] S009 - Connector J4: 2 signal(s) without ESD protection
- **Parts:** J4
- **Nets:** SPK_N, SPK_P
- **Problem:** Nets: SPK_N, SPK_P. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 8. [INFO] S035 - Power budget
- **Parts:** U3, U6
- **Problem:** +3V3 from U3 TLV75733PDBV: 500 mA of 1 A (datasheet pin map); +5V_AMP from U6 TPS61023: 750 mA of 1.5 A (datasheet pin map).
- **Fix:** Give the missing figures as "load_ma" on the spec component or "loads": {"U1": 120} (mA) in hwtool.json; use each datasheet's maximum active current.

### 9. [INFO] S042 - 3 rail(s) without a test point
- **Nets:** PROT_VCC, PWR_G, VBUS_IN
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
