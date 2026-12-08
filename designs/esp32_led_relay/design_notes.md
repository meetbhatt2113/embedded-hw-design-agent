# ESP32 LED + Relay Controller - Design Notes (Rev A)

Spec: `spec.json` (built by `make_spec.py`). Outputs: `output/`. Firmware: `firmware/esp32_led_relay.ino`.

## Assumptions
- 5 V DC input from a 2.1 mm centre-positive barrel jack (>= 1 A adapter). USB is not used for power; programming
  is through a 3.3 V USB-UART adapter on J2 (manual BOOT + RESET buttons).
- The relay load is either mains (<= 250 VAC) or low-voltage DC (<= 30 VDC), <= 5 A continuous (derated from 10 A).
- Buttons are external normally-open push buttons wired to screw terminal J3 (short cable, < 2 m).
- Fab: JLCPCB 2-layer. Mixed SMD + THT (relay, BC547, 1N4007, jack, terminals).

## Architecture (schematic blocks)
1. **Power stage**: J1 jack -> F1 PTC 1.1 A -> D1 SMAJ5.0A TVS -> Q1 AO3401A P-MOSFET reverse-polarity
   protection -> +5V (C1 100 uF, C2 10 uF) -> U1 AMS1117-3.3 -> +3V3 (C3 22 uF tantalum, C4 100 nF). Power LED D2.
   Test points TP1-3 (+5V, +3V3, GND).
2. **MCU**: U2 ESP32-WROOM-32E, C5 22 uF + C6 100 nF, EN 10 k / 1 uF + RESET SW1, GPIO0 10 k pull-up + BOOT SW2,
   J2 UART header (TX, RX, GND) with 470 R series resistors.
3. **Inputs**: J3 terminal, D3/D4 ESD, 10 k pull-ups to 3V3, 1 k + 100 nF RC debounce into GPIO34/GPIO35.
4. **LED output**: GPIO25 -> R11 330 R -> D5 (~4 mA).
5. **Relay driver**: GPIO26 -> R12 1 k -> Q2 BC547B (R13 10 k base pull-down), K1 SRD-05VDC-SL-C coil from +5V,
   D6 1N4007 flyback, D7 status LED (+5V -> R14 1.5 k -> D7 -> collector: lit when coil is on).
6. **Load terminal**: J4 (COM, NO, NC), Phoenix MKDS 3/3-5,08 rated 400 V / 24 A.

## Pin map
| ESP32 GPIO | Module pin | Net | Function | Notes |
|---|---|---|---|---|
| GPIO34 | 6 | BTN_LED | Button 1 (toggle LED), active low | Input-only, no internal pull-up -> R7 10 k external |
| GPIO35 | 7 | BTN_RLY | Button 2 (toggle relay), active low | Input-only, no internal pull-up -> R9 10 k external |
| GPIO25 | 10 | LED_CTRL | LED output (D5) | Not a strapping pin |
| GPIO26 | 11 | RLY_CTRL | Relay driver (Q2 base) | Not a strapping pin; R13 keeps relay off at boot |
| GPIO0 | 25 | IO0 | BOOT button | Strapping, 10 k pull-up |
| EN | 3 | EN | RESET button | 10 k / 1 uF |
| TXD0 (GPIO1) | 35 | ESP_TXD | J2-1 via R5 | |
| RXD0 (GPIO3) | 34 | ESP_RXD | J2-2 via R6 | |
GPIO 2, 12, 15 (strapping) and 6-11 (flash) are unused/NC.

## Power budget
| Load | Rail | Typ | Max |
|---|---|---|---|
| ESP32-WROOM-32E (Wi-Fi TX peaks) | 3V3 | 80 mA | 350 mA (peak) |
| LEDs D2, D5 | 3V3 | 5 mA | 5 mA |
| Button pull-ups (pressed) | 3V3 | 0 | 0.7 mA |
| Relay coil K1 (70 ohm) | 5V | 71 mA | 75 mA |
| Relay LED D7 | 5V | 2 mA | 2 mA |
| **+3V3 total** | | 85 mA | 0.35 A |
| **+5V total (incl. 3V3)** | | 160 mA | 0.43 A |

AMS1117 dissipation: (5.0 - 3.3) V x 0.35 A = 0.60 W peak, ~0.15 W average. SOT-223 at ~60-90 C/W with >= 2 cm2
copper on the tab -> 35-55 C rise at peak, well below average. Acceptable; give U1 tab a copper pour.
Headroom: 5.0 V - PTC (~0.1 V) - Q1 (~0.03 V) = 4.87 V; AMS1117 dropout 1.1-1.3 V -> 3.3 V holds down to ~4.6 V in.
Adapter: 5 V >= 1 A. F1 1.1 A hold.
Relay drive: Ib = (3.3 - 0.75) / 1 k = 2.6 mA; Ic = 73 mA -> forced beta 28 (BC547B hFE min 200) -> saturated, VCE(sat) < 0.25 V.

## Debounce
Hardware: release rise tau = (10 k + 1 k) x 100 nF = 1.1 ms; press fall via 1 k ~ 0.1 ms. Firmware adds a 30 ms
stable-time debounce and toggles on the falling edge only.

## Safety - mains loads
- The SRD-05VDC-SL-C gives **basic** coil-contact isolation only (datasheet dielectric 1500 VAC coil-contact,
  1000 VAC between open contacts). Treat everything on the board as touchable only if the board is in a closed,
  insulated enclosure; the low-voltage side is NOT SELV-safe to touch while mains is connected unless reinforced
  isolation (>= 6 mm creepage, 3 kV) is achieved, which this relay does not guarantee.
- Layout: keep >= 6 mm creepage/clearance (>= 3 mm min for basic at 250 VAC, pollution degree 2) between the
  LOAD_* copper and every low-voltage net; add a routed slot under K1 between the coil pins (2, 5) and the contact
  pins (1, 3, 4). LOAD_* traces >= 3 mm wide (2 oz preferred) for 5 A; no GND pour in the mains area.
- Fit an external fuse in the load line (e.g. 5 A slow-blow), and a snubber/MOV across inductive AC loads.
  For DC inductive loads add a flyback diode at the load. Contacts are rated 10 A 250 VAC / 10 A 30 VDC
  (resistive); derate to 5 A for motors/lamps.
- Mains wiring must be done by a qualified person; use strain relief and a protective-earth enclosure if metal.

## Power ratings
- Input: 5 V DC, 0.45 A max (2.3 W). Q1 AO3401A: 30 V / 4 A; D1 SMAJ5.0A: 400 W, clamps 9.2 V.
- R14/R2 dissipation < 10 mW; all 0603 resistors (100 mW) are fine. D6 1N4007: 1 A / 1000 V, coil current 71 mA.
- Capacitors: C1 10 V electrolytic on 5 V; C2 16 V X7R on 5 V (~60% of nominal after DC bias, still ok);
  C3 10 V tantalum on 3.3 V (3x derating); C5 10 V X5R on 3.3 V.

## Review result
`hwtool` self-review: 0 errors, 0 warnings, 5 info (parts-library status and S009 on J1 (power, protected by
F1+D1), J2 (has 470 R series R; internal programming header) and J4 (relay contacts, ESD not applicable)).

## VERIFY BEFORE LAYOUT
1. SRD-05VDC-SL-C pin mapping 1 = COM, 2/5 = coil, 3 = NO, 4 = NC: derived from the KiCad SANYOU_SRD_Form_C symbol
   graphic; confirm against the Songle datasheet drawing and the purchased relay with a meter.
2. Barrel jack CUI PJ-102AH footprint/pin 1 = centre (+): check against the CUI drawing; confirm adapter polarity.
3. BC547B TO-92 pinout 1 C, 2 B, 3 E (onsemi BC547BTA, straight leads); other vendors/lead forms differ.
4. AMS1117 vendor (AMS vs clones): check output cap ESR requirement; C3 tantalum chosen for this reason.
5. 1N4007 / DO-41 footprint polarity (pin 1 = cathode band) and LED polarity marks on 0603 LEDs.
6. Mains creepage/slot under K1 and J4 placement (see Safety). Antenna keep-out for U2 at the board edge.
7. Phoenix part numbers 1715734 (MKDS 1,5/3) and 1711039 (MKDS 3/3) vs footprints.
