<!-- kb {"topic": "AP63200/AP63201/AP63203/AP63205 synchronous buck (Diodes Inc.)", "applies_to": "AP6320[0135]", "kind": ["schematic", "layout"], "sources": [
 {"id": "AP632-DS", "title": "AP63200/AP63201/AP63203/AP63205 datasheet, DS41326 Rev. 3-2, November 2024", "url": "https://www.diodes.com/assets/Datasheets/AP63200-AP63201-AP63203-AP63205.pdf", "retrieved": "2026-12-08", "verified": true}
]} -->
# AP6320x 2 A buck converter

## Schematic
- [S] VIN 3.8 V to 32 V (absolute max 35 V DC, 40 V for 400 ms); 2 A continuous; AP63203 = 3.3 V fixed, AP63205 = 5.0 V fixed, 1.1 MHz. (src: AP632-DS sec. Features, Absolute Maximum Ratings, p.1 and p.4)
- [S] Pins (TSOT26): 1 FB, 2 EN, 3 VIN, 4 GND, 5 SW, 6 BST. On the fixed-output parts FB connects to the output. (src: AP632-DS sec. Pin Descriptions, p.2; Figure 21, p.9)
- [S] AP63205 recommended parts: L = 4.7 uH, C_IN = 10 uF, C_OUT = 2 x 22 uF, C_BST = 100 nF (AP63203: L = 3.9 uH). (src: AP632-DS sec. Table 3 / Table 2, p.13)
- [S] Bootstrap: a 100 nF ceramic capacitor between BST and SW is required. (src: AP632-DS sec. 13 Bootstrap Capacitor, p.14)
- [S] Inductor: 2.2-10 uH, DC rating >= 1.35 x max load current, DCR < 100 mohm; ripple 30-50 % of 2 A. (src: AP632-DS sec. 10 Inductor, p.13)
- [S] Input capacitor: low-ESR ceramic > 10 uF, RMS rating > half the max load current; tantalum only if surge-rated. (src: AP632-DS sec. 11 Input Capacitor, p.13)
- [S] EN: internal 1.5 uA pull-up (leave open or tie to VIN for auto start); threshold 1.18 V rising; external divider sets a higher UVLO (Eq. 1-2); a capacitor on EN delays start (Cd[nF] = 1.27 x t[ms]). (src: AP632-DS sec. 3 Enable, p.10-11)
- [S] Thermal: theta_JA = 89 C/W (TSOT26, single-layer FR-4, 2 oz); keep TJ <= 125 C in the design. (src: AP632-DS sec. Thermal Resistance p.4; sec. 8 Power Derating p.12)

## Layout
- [L] Place the VIN capacitors as close to the device as possible. (src: AP632-DS sec. Layout item 4, p.15)
- [L] Place the feedback components as close to FB as possible. (src: AP632-DS sec. Layout item 5, p.15)
- [L] Heat: 2 oz copper top and bottom recommended at 2 A; a large GND layer under the device; plenty of vias at the GND side of the input and output capacitors. (src: AP632-DS sec. Layout items 1-3, p.15)
- [L] Follow the recommended layout: VIN cap, GND and VOUT cap in a tight row below the IC, SW node copper small, BST cap next to pins 5-6. (src: AP632-DS sec. Figure 25, p.15)
