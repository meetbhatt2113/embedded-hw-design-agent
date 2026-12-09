<!-- kb {"topic": "1S Li-ion charging, load sharing and cell protection (MCP73831, AN1149, DW01A + FS8205A)", "applies_to": "MCP7383|DW01|FS8205|8205A", "kind": ["schematic", "layout"], "sources": [
 {"id": "MCP73831-DS", "title": "Microchip MCP73831/2 datasheet DS20001984H", "url": "https://ww1.microchip.com/downloads/en/DeviceDoc/MCP73831-Family-Data-Sheet-DS20001984H.pdf", "retrieved": "2026-12-09", "verified": true},
 {"id": "AN1149", "title": "Microchip AN1149 Li-Ion charger and load sharing (DS01149C)", "url": "https://ww1.microchip.com/downloads/en/AppNotes/01149c.pdf", "retrieved": "2026-12-09", "verified": true},
 {"id": "DW01-DS", "title": "DW01 one-cell Li-ion protection IC datasheet (DW01-EV, DigiKey-hosted copy)", "url": "https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/7158/5272_DW01.pdf", "retrieved": "2026-12-09", "verified": true, "note": "DW01A second sources differ; the Pingjing DW01A sheet asks R1 >= 470 ohm (seen in search snippet only)"},
 {"id": "FS8205A-DS", "title": "Fortune FS8205A datasheet Rev 1.2 (Aug 2009)", "url": "https://www.ic-fortune.com/upload/Download/FS8205A-DS-12_EN.pdf", "retrieved": "2026-12-09", "verified": true, "note": "pin assignment is a drawing; numbering cross-checked with the Hi-Sincerity 8205A sheet"}
]} -->
# 1S Li-ion charge / load sharing / protection

## Schematic
- [S] MCP73831 SOT-23-5 pinout: 1 STAT, 2 VSS, 3 VBAT, 4 VDD, 5 PROG. (src: MCP73831-DS sec. Table 3-1)
- [S] MCP73831 VDD absolute max 7.0 V, operating 3.75-6 V: a VBUS TVS must clamp low enough, or the charger relies on its own ESD rating (4 kV HBM). (src: MCP73831-DS sec. Absolute Maximum Ratings / DC Characteristics)
- [S] MCP73831 fast-charge current IREG(mA) = 1000 / RPROG(kohm): 2 k = 500 mA; PROG floating disables charging. (src: MCP73831-DS sec. 5.1.2 Current Regulation Set)
- [S] MCP73831 needs >= 4.7 uF on VDD and >= 4.7 uF on VBAT (stability with no battery). (src: MCP73831-DS sec. 3.1 / 3.2)
- [S] MCP73831 STAT: low while charging, high when complete, high-Z in shutdown / no battery; drives one or two LEDs directly. (src: MCP73831-DS sec. Table 5-1)
- [S] MCP73831 SOT-23-5 theta_JA 230 C/W: at 500 mA from 5 V the die runs into thermal regulation and charges slower; give it copper. (src: MCP73831-DS sec. Temperature Specifications)
- [S] Load sharing: system fed from VIN through a Schottky and from the battery through a P-MOSFET whose gate is tied to VIN with a 100 k pull-down, so the load does not flow through the charger and the charger can terminate. (src: AN1149 sec. Connecting the System Load / Selecting the Pull-Down Resistor / Selecting the MOSFET)
- [S] DW01 pinout SOT-23-6: 1 OD (discharge FET gate), 2 CS, 3 OC (charge FET gate), 4 TD (test, leave open), 5 VCC, 6 GND (cell negative). (src: DW01-DS sec. Pin Configuration)
- [S] DW01 typical circuit: VCC via ~100 ohm from cell+ with 0.1 uF to cell-, CS via 1 k to pack- (P-); overcharge 4.30 V, overdischarge 2.40 V, overcurrent 150 mV across the two FETs. Some DW01A second sources want R1 >= 470 ohm, so 470 ohm suits both. (src: DW01-DS sec. Typical Application / Electrical Characteristics)
- [S] FS8205A TSSOP-8: 1/8 common drain, 2/3 S1, 4 G1, 5 G2, 6/7 S2; 20 V, VGS +/-12 V, 25 mohm max at 4.5 V. Source 1 to cell-, source 2 to pack-/system GND. (src: FS8205A-DS sec. 4 Pin Assignment / 5 Absolute Maximum Ratings)
- [S] Overcurrent trip of DW01 + FS8205A is about 150 mV / (2 x Rds(on)) = ~3 A: size the cell (>= 1C at peak load) and connector for that. (src: DW01-DS sec. Electrical Characteristics)

## Layout
- [L] MCP73831 DFN/SOT: add vias from the VSS/EP copper to the other layer for heat. (src: MCP73831-DS sec. 3.6 Exposed Thermal Pad)
