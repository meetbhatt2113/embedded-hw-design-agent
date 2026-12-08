# esp32_relay - Independent schematic review, round 1

Date: 2026-12-08. Reviewed: `output/esp32_relay.kicad_sch` (111 parts, netlist cross-checked against `esp32_relay_protel.NET` and `spec.json`/`make_spec.py`), `output/esp32_relay_bom.csv`, `output/esp32_relay_schematic.pdf`, `design_notes.md`.
Machine report: `reviews/round1_hwtool.md` (0 errors, 0 warnings, 8 info).

## 1. Verdict

**Ready for layout after fixes.** No Critical findings: every IC pinout I checked against the datasheet is correct, and every feature the user asked for is present. Three Major findings need a fix or a decision before layout.

| Critical | Major | Minor | Note |
|---|---|---|---|
| 0 | 3 | 10 | 11 |

### Requirement compliance
| Requirement | Implemented | Status |
|---|---|---|
| ESP32 | ESP32-WROOM-32E-N4, 1 A LDO rail | OK |
| USB-C | HRO TYPE-C-31-M-12, separate 5.1 k Rd per CC line, CH340C bridge, auto-program | OK (see M2 for USB-only headroom) |
| 4 relays | 4x SRD-12VDC-SL-C, AO3400A low-side, flyback, LED | OK functionally (see M3 if the contacts switch mains) |
| 12 V input | Terminal, 2 A fuse, SMBJ15CA, AO3401A reverse-polarity FET | OK. 12 V systems only: the 15 V TVS standoff and 12 V coils rule out 24 V |
| RS485 | SP3485, 10 R + SM712, 120 R jumper, bias | OK except fail-safe bias (M1) |
| CAN | SN65HVD230 on TWAI IO32/IO33, PESD2CAN, split termination | OK |
| Voltages/currents | 12 V peak ~0.41 A against a 2 A fuse; buck 0.6 A peak against 2 A; LDO 0.575 A peak against 1 A | OK |

## 2. Pinout verification (against datasheets)

| Part | Source | Result |
|---|---|---|
| CH340C (SOP-16) | WCH CH340DS1 V3C pin table | 1 GND, 2 TXD, 3 RXD, 4 V3, 5 UD+, 6 UD-, 7 NC, 8 NC/OUT#, 9 CTS#, 10 DSR#, 11 RI#, 12 DCD#, 13 DTR#, 14 RTS#, 15 R232 (internal pull-down), 16 VCC. **Matches.** V3 tied to VCC at 3.3 V is the WCH 3.3 V rule. No series R on UD+/UD- is per WCH. |
| AP63205WU (TSOT26) | Diodes DS41326 Rev 3-2 | 1 FB, 2 EN, 3 VIN, 4 GND, 5 SW, 6 BST. **Matches.** Table 3: L 4.7 uH, C1 10 uF, C2 2x22 uF, C3 100 nF. **Matches.** EN abs max 35 V, so EN tied to VIN is fine. FB tied directly to the output is correct for the fixed 5 V version. |
| AP2114H-3.3 (SOT-223 "H") | BCD/Diodes AP2114 Rev 2.2 pin drawing | 1 GND, 2 VOUT (tab), 3 VIN. **Matches** `SOT-223-3_TabPin2`. VIN 6.0 V operating max, 6.5 V abs max. Dropout 450 mV typ / 750 mV max at 1 A. Theta-JA 128 C/W. Fold-back short-circuit current 50 mA. |
| AO3401A / AO3400A | AOS datasheets | SOT-23: 1 G, 2 S, 3 D. **Matches.** AO3401A: VDS -30 V, VGS +/-12 V, Rds(on) < 50 mohm at -10 V. AO3400A: Rds(on) < 48 mohm at VGS 2.5 V. |
| MMBT3904LT1G | onsemi | 1 B, 2 E, 3 C. **Matches.** |
| ESP32-WROOM-32E | Espressif datasheet v1.8 | Pin map 1..39 **matches** (pin 8 IO32, 9 IO33, 10 IO25, 11 IO26, 12 IO27, 28 IO17, 30 IO18, 31 IO19, 34 RXD0, 35 TXD0, 37 IO23). Only IO16 is taken by PSRAM on -R2 variants, so IO17 is safe. |
| SP3485 | MaxLinear | 1 RO, 2 /RE, 3 DE, 4 DI, 5 GND, 6 A, 7 B, 8 VCC. **Matches.** Receiver threshold is +/-200 mV. |
| SN65HVD230 | TI SLOS346 | 1 D, 2 GND, 3 VCC, 4 R, 5 Vref, 6 CANL, 7 CANH, 8 Rs. **Matches.** D open = recessive (internal pull-up), so the bus stays quiet while the ESP32 is in reset. Vref may float. Rs strong pull-down = high-speed mode. |
| USBLC6-2SC6 | ST | 1/6 I/O1 (D+), 3/4 I/O2 (D-), 2 GND, 5 VBUS: flow-through. **Matches.** |
| HRO TYPE-C-31-M-12 | KiCad footprint `USB_C_Receptacle_HRO_TYPE-C-31-M-12` (downloaded) | Pads A1/A4/A5/A6/A7/A8/A9/A12/B1/B4/B5/B6/B7/B8/B9/B12 and 4x "SH". The symbol pin names (including SH) exist in the footprint. A6/B6 = D+ and A7/B7 = D- go to CH340C UD+ (5) and UD- (6) correctly. The HRO drawing itself was not opened. |
| SRD relay | KiCad `Relay:SANYOU_SRD_Form_C` symbol + `Relay_SPDT_SANYOU_SRD_Series_Form_C` footprint (downloaded) | Pad 1 (0,0) COM; pads 2/5 coil; in the symbol the armature rests on pin 4, so **4 = NC and 3 = NO**. That matches the design's mapping. The Songle drawing is graphics only, so still confirm on a physical part (Note N1). |
| SM712 | Littelfuse SM712-02HTG data (Semtech PDF did not download) | Pins 1/2 = lines, 3 = common: -7 V (pin 3 to line) / +12 V (line to pin 3). **Matches** (D16-3 to GND). |
| PESD2CAN | Nexperia datasheet copies (via search; PDF blocked) | 1 = line 1, 2 = line 2, 3 = common. The part is symmetric bidirectional, VRWM 24 V. **Matches** (D17-3 to GND). |

Circuit checks that passed:
- **Q1 reverse-polarity FET:** drain to input and source to load, so the body diode conducts in the forward direction. Gate goes to GND through 100 k. D2 cathode is on the source and its anode on the gate, which clamps VSG at about 10 V; at 20-140 uA of zener current the clamp sits at about 8-10 V, inside the +/-12 V limit. When the input is reversed, the gate sees 0 V relative to the source, so Q1 is off and its body diode is reverse-biased. The bidirectional TVS does not conduct at -12 V. Correct.
- **Flyback diodes:** D8-D11 cathode to +12V, anode to the drain. Correct. The relay LED (anode via 4.7 k from +12V, cathode to the drain) lights only when the FET is on. Correct.
- **Auto-program:** Q2 (base via 10 k from DTR, emitter RTS, collector EN) and Q3 (base via 10 k from RTS, emitter DTR, collector IO0). This is exactly the Espressif DevKitC topology. With the 10 k / 1 uF EN RC (tau 10 ms), EN crosses its threshold well within esptool's 50 ms IO0-low window.
- **UART:** CH340C TXD (2) goes to RXD0 (pin 34) and RXD (3) goes to TXD0 (pin 35). Crossover is correct. All levels are 3.3 V.
- **Strapping pins:** IO0 has a 10 k pull-up. IO2 floats (internal pull-down, which download mode needs). IO12/MTDI floats (internal pull-down, so 3.3 V flash). IO15 and IO5 float (internal pull-ups). None of the relay, RS485 or CAN pins is a strapping pin. The relays are held off by 100 k gate pull-downs while the GPIOs are high-Z.
- **AP63205:** all values match Table 3. MLCC derating: 2x22 uF 10 V 1206 at 5 V gives about 20-24 uF effective; 2x10 uF 25 V at 12 V gives about 8-10 uF. Acceptable.
- **LDO from the buck path:** +5V = 5.0 - 0.40 V (SS34 at 0.3-0.6 A) = about 4.6 V. AP2114 worst-case dropout at 0.575 A is about 0.43 V (scaled from 750 mV max at 1 A), so it needs 3.73 V. Headroom of about 0.85 V. OK.
- **LDO thermal:** (4.6 - 3.3) V x 0.27 A = 0.35 W x 128 C/W = 45 C rise on minimum pad, about 95 C junction at 50 C ambient. That is acceptable, and with the >= 2 cm2 tab copper the notes ask for it drops to about 75 C. Peaks are short.
- **CAN:** Rs 0R to GND = high-speed mode. Vref floats (allowed). Split termination 2x 60.4 R + 4.7 nF is the standard arrangement. TWAI on IO32/IO33 is valid.

## 3. Findings

| # | Severity | Where | Problem | Why it matters | Fix (exact values / part numbers) |
|---|---|---|---|---|---|
| M1 | Major | R24, R25, R28, U6 (RS485 bias) | With both bus ends terminated (60 ohm), 680 R / 680 R bias gives Vid = 3.3 x 60 / (680+680+60) = **139 mV**, below the SP3485 +/-200 mV threshold. The design notes admit this (~150 mV) but the values were kept. | On an idle bus (every driver off) RO is undefined, so the UART sees noise as start bits: garbage bytes and framing errors between frames. This is the normal state of a Modbus RTU network. | Either (a) R24/R25 = **390 R 1 % 0603**, giving 3.3 x 60 / 840 = 236 mV (about 13 mW total), or (b) better, replace U6 with a true fail-safe transceiver in the same SOIC-8 pinout, **TI THVD1450DR** (3-5.5 V; open/short/idle-bus fail-safe), and keep R24/R25 as DNP options. Verify the THVD1450 pinout before swapping. Fit bias on one node only. |
| M2 | Major | J2, F2, D5, U3 (USB-only power path) | The notes claim ">1 V headroom" but leave out the PTC. Worst case at the 575 mA Wi-Fi peak: VBUS 4.75 V - F2 (1206L050, R1max 0.7 ohm) 0.40 V - D5 SS34 about 0.42 V = **3.93 V**, against the 3.73 V the LDO needs. Only 0.2 V margin with a perfect cable. At 4.40 V (USB 2.0 minimum at the device) or with a 0.5 ohm cable loop, +3V3 falls to about 3.0 V or lower. F2 hold current is 0.5 A at 23 C, which is below the 575 mA peak and derates further at 50 C. | Brownout resets or Wi-Fi disconnects during TX bursts when the board runs from USB alone, especially with RS485 driving (+35 mA). Assumption A2 promises that the ESP32, RS485, CAN and USB-UART all work on USB alone. | (1) Replace D5 with a P-FET ideal diode: **DMG2305UX** (SOT-23, -20 V). D = +5V_USB, S = +5V, G = +5V_BUCK, and add **10 k from +5V_BUCK to GND** as a bleeder. USB-only: VGS = -5 V, so it is on (about 25 mV drop). Buck present: VGS = about 0 V, so it is off, and the body diode blocks +5V from feeding VBUS. (2) Change F2 to a part with Ihold >= 0.75 A at 50 C and R1max <= 0.25 ohm, for example **Bourns MF-MSMF110-2** (1812, 1.1 A hold; verify R1max and footprint), or drop F2 and rely on the host's port current limit. Together these give about 0.9 V headroom at 4.75 V VBUS. |
| M3 | Major (only if the contacts switch mains, which assumption A6 says they may) | K1-K4 SRD-12VDC-SL-C, footprint | The SRD datasheet gives **1500 VAC coil-to-contact** dielectric strength, which is basic insulation only. On the KiCad footprint, COM (pad 1, 3 mm) sits about **3.6 mm edge-to-edge** from coil pad 2/5 (2.5 mm), measured from pad coordinates. The low-voltage side is user-accessible and is earthed through the USB-C host PC and the RS485/CAN cables. 230 VAC to accessible SELV needs reinforced insulation: 3000 VAC test, about 5 mm creepage at PD2 (8 mm in many product standards), 3 mm clearance. | One insulation fault inside the relay or on the PCB puts mains on the USB shield, the PC and the field-bus wiring. This fails IEC 62368-1 / 60730 and is a safety hazard. A routed slot can fix PCB creepage but not the relay's own insulation. | Decide whether this is a mains product. If yes: use a relay with reinforced coil-to-contact insulation, for example **Hongfa HF115F/012-1ZS3** (5 kVAC coil-contact, >= 10 mm creepage, 16 A) or **Finder 40.61 series, 12 V DC coil** (verify the ordering code). Re-footprint, slot under each relay, and keep >= 8 mm between contact nets and SELV copper. If no: state "contacts <= 30 VAC / 42 VDC SELV only" on the silkscreen and in the design notes. |
| m1 | Minor | F1 0466002.NR | Very-fast-acting 2 A fuse feeding about 130 uF of bulk, with no inrush limit. Q1's body diode bypasses any gate soft-start. On a hot-plug from a stiff supply the inrush I2t (about 0.05-0.1 A2s) approaches the fuse's melting I2t. | Nuisance blows when the board is plugged into a live 12 V bus. | Use a 2 A time-lag fuse rated >= 32 V DC, e.g. **Littelfuse 0452002.MRL** (NANO2 Slo-Blo; larger footprint, verify), or a 1206 slow-blow equivalent. Verify the I2t against a measured hot-plug. |
| m2 | Minor | C1 EEE-FK1E101P (25 V) | The SMBJ15CA clamps at about 24.4 V at Ipp, leaving 0.6 V of margin on a 25 V electrolytic. | Repeated surges age the capacitor. | Use 100 uF / **35 V** (Panasonic EEE-FK1V101P, 8x10.2 mm: verify the size code and update the footprint). |
| m3 | Minor | C8 10 uF 10 V 0805 | At 4.6 V an X5R 0805 keeps about 4-5 uF. AP2114 needs >= 4.7 uF at its input, and C8 is the only LDO input cap when the buck path is through D3. | LDO input is marginal: ringing on load steps. | **10 uF 16 V X7R 1206** (about 7-8 uF effective; still under the USB 10 uF VBUS limit). |
| m4 | Minor | U5 CH340C, U2, J2 (back-powering) | CH340C runs from +3V3 even when USB is unplugged. Its internal 1.5 k D+ pull-up drives the cable or an unpowered host, and leaks through U2's I/O-to-VBUS diode, so the VBUS pin floats at about 2.5-4 V. SS34 reverse leakage (up to mA when hot) adds to this. | Violates USB 2.0 7.1.5 (no D+ drive without VBUS). Can confuse hubs or partially power an off host. | Power CH340C from VBUS-derived 3.3 V, or use its 5 V-tolerant lot plus a VBUS sense. Minimum fix: add **100 k from VBUS to GND** as a bleeder. Accept as a known limitation if USB is only used for service. |
| m5 | Minor | J2 CC1/CC2; J9 | No ESD protection on CC1/CC2 (only the 5.1 k Rd) or on the expansion header (100 R only). hwtool S009 items 1 and 2: valid. | ESD at the USB-C plug-in goes straight into the board through CC. J9 is user-accessible. | CC: add a 2-line low-cap TVS such as **TPD2E2U06** (SOT-553) or **ESD5Z5.0** per line. J9: **TPD4E05U06** or 4x ESD5Z3.3 if J9 goes off-board. |
| m6 | Minor | D7 + R7 (power LED) | Blue LED (Vf about 2.6-3.0 V) from 3.3 V through 1.5 k gives 0.2-0.47 mA, not the 0.9 mA the notes state. | Very dim, and the brightness varies from unit to unit. | Use a green LED with **1.5 k** (about 0.8 mA), or keep blue with **330 R** (about 1-2 mA). |
| m7 | Minor | D16 BOM | MPN "SM712-02HTG" is a **Littelfuse** part number, but the spec lists Semtech as manufacturer. Semtech's is SM712.TCT. | Ordering confusion. | Pick one: **Littelfuse SM712-02HTG** (600 W) or **Semtech SM712.TCT**. Both have the same pinout. |
| m8 | Minor | D17 PESD2CAN,215 | Nexperia marks PESD2CAN "Not for design in". | Lifecycle risk. | Use a current SOT-23 part with the same pinning, e.g. **Nexperia PESD2CANFD24LT-Q** or **PESD1CAN** (verify pinning). |
| m9 | Minor | BOM | No MPN or LCSC number for any passive, LED, switch, header or jumper. Several capacitor values have no voltage or dielectric (C2/C5 merged in one line with "50 V" while C5 is described as 16 V; C11-C16 0402; C12 1 uF). | JLC assembly cannot be quoted, and wrong-voltage capacitors could be substituted. | Add LCSC numbers and full values (for example "100nF 50V X7R 0603"). Mark L2 DNP in assembly files (already DNP in the BOM). |
| m10 | Minor | U3 input vs USB overvoltage | D4 SMAJ5.0A clamps at up to 9.2 V, but AP2114 abs max is 6.5 V. | A faulty or non-compliant 9-12 V USB source destroys U3, and with it the 3V3 rail. | Accept for a service port, or add a VBUS OVP switch, e.g. **TI TPS25940** / a simple **NCP349** OVP (6.x V threshold), before F2. |

### Notes
| # | Where | Note |
|---|---|---|
| N1 | K1-K4 | NO = 3 / NC = 4 matches the KiCad symbol and footprint pair (the armature is drawn resting on pin 4). Still confirm with a meter on the actual Songle lot before layout. |
| N2 | U1 | The part is TSOT26; the footprint is SOT-23-6. The land patterns are compatible. |
| N3 | U3 | AP2114 has a 50 mA fold-back short-circuit limit. The datasheet says to apply input before a current-source load. Bench-test cold start from both USB and 12 V with about 33 uF output capacitance and the ESP32 load. |
| N4 | J2 shield | SH is tied directly to GND. That is acceptable. For EMC flexibility, add a 0R/DNP option or 1 M // 4.7 nF to GND. |
| N5 | USB | The ESP32 boots with Wi-Fi before USB enumeration, so it draws > 100 mA unconfigured (USB 2.0 limit). This is universal practice and acceptable for a service port. |
| N6 | U7 Rs | Rs is hard-tied to GND. If CAN standby is wanted later, route Rs to a spare GPIO (e.g. IO13) through 0R. |
| N7 | RS485/CAN | Non-isolated: bus GND = 12 V negative. Correctly documented. Isolated options are listed in the notes. |
| N8 | Relay contacts | No on-board fusing or snubbing of the loads. State on the label/manual that the installer must fuse each contact circuit at <= 10 A and fit an RC snubber or MOV on inductive loads. |
| N9 | Input | 12 V systems only (15 V TVS standoff, 12 V coils). A 24 V supply blows F1 through D1, which is safe but should be stated on the label. |
| N10 | hwtool S009 | J3-J6 (relay contacts) and JP1/JP2 (on-board jumpers whose bus-side pins are already protected by SM712/PESD2CAN) are **false positives**. J2 CC and J9 are valid (m5). |
| N11 | Schematic PDF | The PDF is a label-only block drawing (no wires). It is readable for connectivity but poor for design intent. Consider adding functional-block sheets or wires for the power path before release. |

## 4. Detail for Major findings

### M1 - RS485 idle-bus fail-safe
- Termination seen on a properly terminated bus: 120 // 120 = 60 ohm.
- Current design: Vid = 3.3 V x 60 / (680 + 60 + 680) = 0.139 V. SP3485 receiver threshold VTH = -200 mV to +200 mV, so the output is undefined.
- R = 390 ohm: 3.3 x 60 / (390 + 60 + 390) = 0.236 V (> 200 mV, 18 % margin). Bias current 3.9 mA. Dissipation 6 mW per resistor, 0603 is fine.
- Only one node per bus should fit R24/R25 (the notes already say so). Keep them on 3V3 and GND on the transceiver side of R26/R27 as now.
- A true fail-safe receiver (THVD1450, or similar ones with a -200/-50 mV threshold window) makes the bias optional and is the more robust fix.

### M2 - USB-only supply headroom
| Element | Drop at 0.575 A |
|---|---|
| Cable + connector (good cable) | 0.05-0.25 V |
| F2 1206L050, R between Rmin 0.15 and R1max 0.7 ohm | 0.09-0.40 V |
| D5 SS34 (25 C typ) | 0.40-0.45 V |
| AP2114 dropout (scaled max) | 0.43 V |
| **Required VBUS for 3.3 V out** | **4.27-4.83 V** |

USB 2.0 guarantees only 4.75 V at a host port and 4.40 V at the device end. With the P-FET (about 0.03 V) and a 0.2 ohm PTC (0.12 V), the requirement falls to about 3.9-4.1 V. Circuit for the P-FET: DMG2305UX, drain on +5V_USB, source on +5V, gate on +5V_BUCK, 10 k bleeder from +5V_BUCK to GND (so the gate goes low quickly when 12 V is removed). Keep D3 SS34 on the buck side; it is needed to stop VBUS back-feeding the AP63205 SW body diode.

### M3 - Mains insulation of the relay stage
- SRD datasheet: "Between coil & contact 1500VAC 50/60Hz (1 minute)". That is basic insulation. Reinforced insulation for 230 V mains needs 3000 VAC.
- Footprint geometry from pad coordinates: COM pad 1 at (0, 0), dia 3.0 mm; coil pad 2 at (1.95, 6.05), dia 2.5 mm. Centre distance 6.36 mm, so about 3.6 mm edge-to-edge on the PCB before any slot.
- The SELV side is not floating: USB-C connects to a PC (often earthed), and RS485/CAN run to other equipment.
- Fix options: a relay with reinforced insulation (HF115F, Finder 40.61, Omron G5RL-family; verify each datasheet's "reinforced" claim) plus >= 8 mm creepage/clearance on the PCB with slots. Or restrict the contact rating to SELV and mark it so.

## 5. What was not checked
- **PCB:** no layout exists yet. Antenna keep-out, buck loop, creepage slots, thermal copper and track widths are unverified.
- **SM712 and PESD2CAN:** the manufacturer PDFs would not download (403/HTML). Pinouts were confirmed from the Littelfuse SM712 datasheet and from search excerpts of the Nexperia datasheet.
- **HRO TYPE-C-31-M-12:** the manufacturer drawing was not opened. Only the KiCad footprint pad naming was checked.
- **Songle SRD:** the contact mapping comes from the KiCad symbol and footprint, not from the Songle drawing, which is graphics only.
- **1206L050YR** figures (0.5 A hold, R1max 0.7 ohm, 6 V) come from Littelfuse/distributor listings via search, not from the PDF.
- **Fuse 0466002.NR:** voltage rating and I2t were not verified (PDF not downloadable). **SS34:** only the Vf max (0.5 V at 3 A) was checked; the 0.4 V at 0.5 A figure is a typical-curve estimate.
- **Replacement parts proposed here** (THVD1450, DMG2305UX, MF-MSMF110-2, HF115F, Finder 40.61, TPD2E2U06, PESD2CANFD24LT-Q, 0452002.MRL, NCP349): verify the datasheet, pinout and footprint before adoption.
- Firmware aspects (TWAI/UART RS485 mode configuration) were not checked.

## 6. Good practices observed
- Correct, documented reverse-polarity P-FET with a gate zener clamp, and a bidirectional input TVS placed after the fuse.
- Fixed-output buck with exactly the datasheet Table 3 values, and an LDO with a SOT-223 thermal path. The LDO dissipation is calculated.
- Schottky OR-ing that prevents both back-feed paths, with the reasoning written down.
- Correct DevKitC auto-program circuit and EN RC. Strapping pins are handled deliberately. IO16 is avoided for PSRAM variants.
- 100 k gate pull-downs, so the relays stay off during boot. Logic-level FETs verified at 2.5 V. Flyback diodes on every coil.
- Separate 5.1 k Rd per CC line, which is the correct USB-C sink implementation (no shared resistor).
- Interface protection on every field connector (SM712 + 10 R, PESD2CAN, USBLC6, SMAJ5.0A). Termination is jumper-selectable, CAN uses split termination, and there is an optional CMC footprint.
- An honest "VERIFY BEFORE LAYOUT" list in the design notes, and test points on every rail.
