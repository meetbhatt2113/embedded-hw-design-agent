<!-- kb {"topic": "AP2114 1 A LDO (Diodes / BCD)", "applies_to": "AP2114", "kind": ["schematic", "layout"], "sources": [
 {"id": "AP2114-DS", "title": "AP2114 datasheet Rev. 2.2, Jan. 2013 (BCD Semiconductor / Diodes)", "url": "https://www.diodes.com/assets/Datasheets/AP2114.pdf", "retrieved": "2026-12-08", "verified": true}
]} -->
# AP2114 LDO

## Schematic
- [S] Pinout depends on the ordering suffix: SOT-223 "H" = 1 GND, 2 VOUT (tab), 3 VIN; SOT-223 "HA" = 1 VIN, 2 GND, 3 VOUT. Check the exact part number. (src: AP2114-DS sec. Pin Descriptions p.3, Figure 2 p.2)
- [S] VIN absolute max 6.5 V; recommended operating VIN 2.5-6.0 V. Not for 12 V rails. (src: AP2114-DS sec. Absolute Maximum Ratings / Recommended Operating Conditions, p.7)
- [S] Stable with 4.7 uF input and output capacitors (ceramic, tantalum or aluminium). (src: AP2114-DS sec. Features p.1, Typical Application p.25)
- [S] EN has an internal 3 Mohm pull-down: drive it high (or tie to VIN) or the regulator stays off. (src: AP2114-DS sec. Electrical Characteristics, EN pull-down resistor, p.12)
- [S] 3.3 V version dropout 450 mV typ / 750 mV max at 1 A: VIN must stay >= 4.05 V for full load. (src: AP2114-DS sec. AP2114-3.3 Electrical Characteristics, p.12)
- [S] theta_JA (no heatsink): SOT-223 128 C/W, TO-252 90 C/W, SOIC-8 144 C/W; derate by at least 30 %. (src: AP2114-DS sec. Absolute Maximum Ratings p.7, Note 4 p.22)

## Layout
- [L] Give the SOT-223 tab (VOUT on the H variant) a generous copper area for heat spreading; place C_IN/C_OUT at the pins. (src: AP2114-DS sec. Typical Performance, Figure 37 copper heat spreader 100 mm2, p.22)
