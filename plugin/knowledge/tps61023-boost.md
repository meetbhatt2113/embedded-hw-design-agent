<!-- kb {"topic": "TPS61023 synchronous boost (TI)", "applies_to": "TPS61023", "kind": ["schematic", "layout"], "sources": [
 {"id": "TPS61023-DS", "title": "TI TPS61023 datasheet SLVSF14B (Aug 2020)", "url": "https://www.ti.com/lit/ds/symlink/tps61023.pdf", "retrieved": "2026-12-09", "verified": true}
]} -->
# TPS61023 boost

## Schematic
- [S] SOT563 (DRL) pinout: 1 FB, 2 EN, 3 VIN, 4 GND, 5 SW, 6 VOUT. (src: TPS61023-DS sec. 5 Pin Configuration and Functions)
- [S] VREF 0.595 V; R1 = (VOUT / VREF - 1) x R2 with R2 < 300 k; 732 k / 100 k gives 5 V (Li-ion to 5 V 1.5 A reference design, 1 uH, 10 uF in, 2 x 22 uF out). (src: TPS61023-DS sec. 8.2 Typical Application / 8.2.2.1)
- [S] Inductor 0.37-2.9 uH, saturation current above the calculated peak (3.7 A valley limit plus ripple); recommended 1 uH parts include Wurth 74438357010 and Coilcraft XEL4030-102ME. (src: TPS61023-DS sec. 8.2.2.2, Table 8-2)
- [S] Output capacitance 4-1000 uF effective after DC-bias derating (X5R/X7R). (src: TPS61023-DS sec. 8.2.2.3)
- [S] True input-output disconnect in shutdown (EN < 0.4 V), pass-through when VIN > VOUT, output OVP 5.7 V. (src: TPS61023-DS sec. Features / 7.3)

## Layout
- [L] Minimise SW node area; input cap close to VIN and GND; output cap close to VOUT and GND (the switching loop FET -> rectifier -> COUT -> GND is the critical path); solid ground plane under the converter; enlarge pin copper for heat. (src: TPS61023-DS sec. 10.1 Layout Guidelines)
