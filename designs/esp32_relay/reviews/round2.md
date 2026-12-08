# esp32_relay - Independent review, round 2

Date: 2026-12-08. Reviewed: `output/esp32_relay.kicad_sch` (netlist cross-checked with `esp32_relay_protel.NET` and `make_spec.py`), `output/esp32_relay.kicad_pcb` (placed, unrouted), `output/esp32_relay_pcb_report.md`, `output/esp32_relay_bom.csv`, `design_notes.md` (changelog sections 0, 7, 8, 10), cached KiCad 8.0.9 footprints in `libs/kicad-footprints-8.0.9`.
Machine report: `reviews/round2_hwtool.md`, schematic (0 errors, 0 warnings, 7 info). A PCB run of hwtool (scratch only) gave 1 error (79 nets unrouted, expected at this stage), 1 warning (14 decoupling caps far from their pins) and 9 info (no mounting holes, USB on 2-layer, S009 connector items).

## 1. Verdict

**Not ready.**
- **Schematic:** ready after 2 Major fixes. All round-1 fixes are electrically correct and verified against datasheets.
- **PCB placement:** not ready. It violates mains-to-SELV spacing (C1) and must be redone before any routing.

| Critical | Major | Minor | Note |
|---|---|---|---|
| 1 | 2 | 8 | 9 |

## 2. Round-1 finding status

| R1 # | Topic | Status | Evidence / comment |
|---|---|---|---|
| M1 | RS485 idle fail-safe | **Fixed** | U6 = THVD1450DR. TI SLLSEY3: D package 1 R, 2 /RE, 3 DE, 4 D, 5 GND, 6 A, 7 B, 8 VCC, which matches the netlist. Datasheet confirms "open, short, and idle bus failsafe". R24/R25 390R DNP is correct. R23 RO pull-up and R22 DE pull-down kept (redundant with internal 2 M, harmless). |
| M2 | USB-only headroom | **Fixed** | Q8 DMG2305UX: Diodes datasheet SOT23 pinout 1 G, 2 S, 3 D. VGS(th) -0.5 to -0.9 V, VGS +/-8 V, Rds(on) 52 mohm max at -4.5 V. Netlist: G = +5V_BUCK, S = +5V, D = +5V_USB, R39 10k from +5V_BUCK to GND. Correct (truth table in section 4). F2 MF-MSMF110: Bourns table, 1.10 A hold, R1max 0.18-0.21 ohm. Headroom at 575 mA: 4.75 - 0.12 - 0.04 - 0.43 = 4.16 V, against the 3.3 V output, which leaves about 0.85 V of margin at 4.75 V VBUS and about 0.5 V at 4.40 V. |
| M3 | Mains insulation | **Fixed in schematic, open in layout** | Finder 40.61: "8 mm, 6 kV (1.2/50 us) between coil and contacts", 16 A 250 VAC, copper-side view "A1 12 11 14 / A2 22 21 24" with doubled contacts paralleled (21 with 11, 24 with 14, 22 with 12). The footprint (A1 (0,0), A2 (0,7.5), 12/22 at x=15, 11/21 at x=20, 14/24 at x=25) matches that order, and the netlist ties the doubled pins correctly. The placement breaks the spacing: see **C1**. The order code has a sourcing/RoHS problem: see **M4**. |
| m1 | Fuse inrush | **Fixed** | 0452002.MRL (NANO2 452 time-lag, 2 A). A 125 V rating is more than enough on a 12 V supply. |
| m2 | C1 voltage | **Fixed** | EEE-FK1V101P 100 uF / 35 V, `CP_Elec_8x10.5`. |
| m3 | C8 effective C | **Fixed** | 10 uF 16 V X7R 1206. |
| m4 | CH340C back-drive | **Accepted by designer; reopened as M5** | R38 100k does not do what its description says. VBUS still floats at about 2.6 V when unplugged, which matters for USB-C hosts. See M5. (My round-1 rating of Minor was too low.) |
| m5 | CC / J9 ESD | **Fixed** (CC); J9 **accepted** | D18/D19 ESD5Z5.0T1G: onsemi SOD-523, pin 1 cathode = CC, pin 2 anode = GND. Correct. J9 accepted as an internal header with 100R series resistors. That is reasonable. |
| m6 | Power LED | **Fixed** | Green LED with 1.5 k, about 0.8 mA. |
| m7 | SM712 MPN | **Fixed** | Littelfuse SM712-02HTG; pins 1/2 lines, 3 common. |
| m8 | PESD2CAN lifecycle | **Fixed** | NUP2105LT1G: onsemi SOT-23, pins 1/2 = lines, 3 = common, bidirectional, VRWM 24 V, 350 W. Correct. |
| m9 | BOM MPNs | **Fixed (verify LCSC)** | MPNs and voltage/dielectric added. The designer says the LCSC numbers are from memory, so verify each before ordering. |
| m10 | USB OVP | **Accepted** | The rationale (Rd-only sink, no PD/QC handshake) is sound for a service port. |

## 3. New findings

| # | Severity | Where | Problem | Why it matters | Fix (exact values / part numbers) |
|---|---|---|---|---|---|
| C1 | **Critical** | PCB placement: K1-K4, D12-D15, GND zone, slots, DRC rules | (a) The relays sit side by side in one row, each with the coil on the left and contacts on the right. K(n) NO pads 14/24 end up **2.70 mm** edge-to-edge from K(n+1) coil pads A1/A2 (+12V / RLYn_DRV). (b) Relay LEDs D12-D15 (RLYn_DRV, SELV) are **2.64 mm** from COM pad 21. (c) The GND zone covers the whole board (100-257.9 x 60-195.7 mm, both layers) with no rule area over the mains strip, so when filled it surrounds the contact pads at 0.3 mm. (d) No routed slots in Edge.Cuts. (e) `.kicad_dru` has no mains clearance rule. Required: >= 8 mm reinforced (design_notes section 8). | Shock hazard. Mains reaches the coil rail, the logic and the USB-connected PC through only 0.3-2.7 mm of FR-4 surface. The design cannot pass IEC 62368-1 / 60730-1, and it cannot be fixed after routing without redoing the layout. | Re-place before routing: (1) rotate all relays 90 degrees so A1/A2 face the logic side and contacts face the terminal edge. Pitch >= 20 mm (body 12.4 mm + >= 3 mm between channels + slot). Coil-to-contact inside the footprint is 15 mm centre / **12.2 mm pad edge**, so 8 mm is achievable. (2) Move D8-D15 and R12/R15/R18/R21 to the coil side. (3) Put a continuous routed slot (>= 2 mm) between the coil row and the contact row across the whole relay strip. (4) Add a rule area (no copper pour, no tracks or vias of other nets) over the contact/terminal strip plus 8 mm. (5) Add a `Mains` netclass (RLY*_COM/NO/NC) and a DRC rule: `(rule "Mains-SELV" (condition "A.hasNetclass('Mains') && !B.hasNetclass('Mains')") (constraint clearance (min 8mm)))`. KiCad 8 has no creepage check, so measure creepage across slots by hand. |
| M4 | **Major** | K1-K4 order code 40.61.7.012.0000 | Per the Finder ordering key, contact code A = 0 on the 40.61 is **AgCdO**. Finder announced the end of production for all AgCdO products at end-2023, and distributors list this code as obsolete or no longer available. Cadmium contacts also depend on a RoHS Annex III exemption that is limited to certain relay types. | It cannot be procured for production, and it is a RoHS/CE compliance risk. | Order the cadmium-free AgSnO2 variant (A = 4). Preferred: **40.61.9.012.4000** (standard 12 V DC coil, 0.65 W, 220 ohm, 55 mA, Umin 0.73 UN = 8.8 V), which also fixes m12. Alternative: 40.61.7.012.4000. Confirm both codes against the current Finder datasheet and stock. The footprint is unchanged. 12 V budget with the standard coil: 4 x 55 = 220 mA, total about 510 mA peak, against F1 2 A, Q1 4 A and AO3400A. OK. |
| M5 | **Major** | U5 CH340C (always on +3V3) + U2 USBLC6 pin 5 + R38 | With the board powered from 12 V and the cable unplugged, CH340C's internal 1.5 k pull-up holds UD+ at 3.3 V. That current flows through U2's I/O1-to-VBUS steering diode into the VBUS net. With only R38 = 100 k as load, **VBUS = (3.3 - 0.6) x 100k / 101.5k = 2.6 V**. The Type-C state machine only moves AttachWait.SRC to Attached.SRC when VBUS is at **vSafe0V (< 0.8 V)**. | A compliant USB-C host or charger (laptop USB-C port, C-to-C cable) may never turn on VBUS or attach, so the service port fails in the normal commissioning case: board already on 12 V in the cabinet, then a laptop is plugged in. USB-A hosts with A-to-C cables are unaffected, so the fault looks intermittent. | Preferred: replace U2 with a D+/D- ESD array **that has no VBUS/rail pin**, e.g. **Littelfuse SP0502BAHTG** (SOT-23, IO1/IO2/GND) or **TI TPD2E2U06**. Verify capacitance (< 30 pF is fine for full speed) and pinout. Then R38 = 100 k keeps VBUS at < 0.1 V (Q8 IDSS <= 1 uA). Alternative: switch the CH340C supply from +3V3 with a P-FET enabled by VBUS (e.g. DMG2305UX high-side, gate pulled down by a 2N7002 whose gate is driven from VBUS through 10k/10k), and add 1 k series resistors on ESP_TXD/ESP_RXD. Measure VBUS at J2 with 12 V on and the cable unplugged: it must be < 0.8 V. |
| m11 | Minor | L2 1812CAN-513 (DNP) pin mapping | In the KiCad footprint, pads 1 and 4 sit at the **same end** of the body (y = -1.84) and pads 2/3 at the other end (body long axis = y). A bifilar drum CMC winding runs from one flange to the other, so "1-4 / 2-3 windings" is very likely wrong. As wired (CANH on 1, CANH_BUS on 4, CANL on 2, CANL_BUS on 3), fitting L2 would short or swap CANH/CANL. | The bus fails if anyone fits L2. | Get the winding diagram from Coilcraft doc 1201 (1812can.pdf). It is most likely 1-2 / 4-3, which gives CANH on 1, CANH_BUS on 2, CANL on 4, CANL_BUS on 3. Fix the netlist before L2 is ever populated, and add a "DO NOT FIT until verified" note. |
| m12 | Minor | Relay coil vs 12 V input range | The 40.61 sensitive coil needs Umin = **0.8 UN = 9.6 V** (Finder footnote for 40.61, cold coil). Pick-up voltage rises about 0.4 %/K with coil temperature, so at 50 C ambient plus self-heating it nears 11 V. Assumption A1 allows 10.5 V input. | At low input on a hot cabinet, relays may not pull in or may chatter. | Use the standard coil, **40.61.9.012.4000** (8.8 V cold), as in M4. Or tighten the input spec to 11.5-14 V. |
| m13 | Minor | K footprint, J3-J6 | COM-NO and COM-NC pad edges are **2.2 mm** on the relay (2.8 mm pads at 5 mm pitch) and about 2.5 mm on the MKDS 3 terminal (2.6 mm pads at 5.08 mm). Functional creepage for 250 V, PD2, material group III is 2.5 mm (IEC 60664-1). | It is functional insulation only (open-contact flashover switches the load on), but the margin is thin with tinned or contaminated boards. | Reduce relay contact pads to 2.4 mm round (1.5 mm drill leaves 0.45 mm annular) or use 2.0 x 2.8 mm ovals oriented along the row. Keep solder mask between pads. Conformal coat if needed. |
| m14 | Minor | F2 MF-MSMF110-2 | Bourns marks some MF-MSMF models "not recommended for new designs", and the notes report distributors showing LTB/obsolete. | Sourcing. | Pick an active 1812 PTC: Ihold >= 1.1 A, R1max <= 0.25 ohm, Vmax >= 6 V. For example **Littelfuse 1812L110PR** (verify R1max). The footprint is unchanged. |
| m15 | Minor | U6 THVD1450 | 50 Mbps part with ns edges on a bus that will most likely run Modbus at <= 115 kbit/s. | Higher EMI, and more sensitive to reflections on stubs. | **TI THVD1410DR** (500 kbps, slew-limited, same SOIC-8 pinout and open/short/idle fail-safe; verify pinout). Or keep THVD1450 if > 1 Mbit/s is really needed. |
| m16 | Minor | PCB | No mounting holes (hwtool P010). | With metal standoffs, a hole near the mains strip becomes a creepage path to an earthed enclosure. | Add 4x M3 holes, NPTH or plated to GND, each >= 8 mm from any mains copper. Treat a plated GND hole as SELV. |
| m17 | Minor | Documentation | (a) `output/esp32_relay_schematic.pdf` (10:24, round-1 content) sits next to the new `esp32_relay_schematic_r1.pdf`. (b) The relay description says 288 ohm / 42 mA, but the Finder table for 7.012 gives 300 ohm / 40 mA. (c) R38's description claims it keeps VBUS near 0 V (untrue, see M5). | Wrong files or values reach fab or test. | Delete or regenerate the stale PDF and correct the descriptions. |
| m18 | Minor | PCB placement (hwtool P007) | 14 decoupling capacitors are far from their supply pins (C1-C4, C6, C7 among them). | Fix while re-placing for C1, before routing. | Place C3/C4 at U1 VIN/GND (< 2 mm), C6/C7 at L1/U1 GND, C11 at U4 pin 2, C13/C15/C16 at their IC VCC pins. |

### Notes
| # | Topic | Note |
|---|---|---|
| N12 | Q8 leakage margin | With USB only, D3 (SS34) reverse leakage from +5V lifts the Q8 gate through R39 10 k. At about 100 uA (hot) that is 1 V, so VGS = -3.9 V and Q8 stays fully on. If tests show a gate voltage > 1.5 V at 70 C, drop R39 to 4.7 k (5 mW on the buck rail). |
| N13 | F1 rating | A 125 V NANO2 on a 12 V input is fine: the voltage rating is what the fuse interrupts, and the 50 A interrupting rating covers any 12 V supply. The NANO2 452 uses the same 2410 body as 451/453, so `Fuse_Littelfuse-NANO2-451_453` is fine (verify against Littelfuse). |
| N14 | 12 V budget | Sensitive coils: about 460 mA peak; standard coils: about 510 mA. F1 2 A slow, Q1 AO3401A 4 A (13-16 mW), AO3400A at 40-55 mA, 1N4148W (300 mA) and the MKDS 1,5 input terminal are all comfortable. |
| N15 | ESD5Z on CC | ESD5Z capacitance is acceptable on an Rd-only sink (no BMC/PD signalling). A 5.0 V VRWM is fine because CC never exceeds 5.5 V in this role. |
| N16 | Antenna | The U4 keep-out sits about 4 mm from the top board edge at y = 64-85 mm. Acceptable. Keep the buck (U1/L1 at x = 214-221) and the mains strip away from it, which the current placement does. |
| N17 | THVD1450 / NUP2105L / SM712 | Pinouts and netlist connections verified (section 2). THVD1450 internal ESD plus SM712 is belt-and-braces. Fine. |
| N18 | J2 shield | The cached KiCad 8.0.9 HRO footprint uses pad name "S1" (the master branch uses "SH"), so the symbol now matches the footprint. The HRO drawing was not opened. |
| N19 | hwtool S009 | J3-J6 (mains contacts) and JP1/JP2 (on-board jumpers behind SM712/NUP2105L) are false positives. J9 is accepted as internal. |
| N20 | Finder 40.61 pads | The pad order and the 7.5 mm row spacing match the Finder copper-side view. The datasheet's absolute A1-to-contact dimension is graphics only and was not extracted. Check one real relay against a 1:1 print before ordering boards. |

## 4. Detail

### Q8 ideal-diode truth table (verified)
| Condition | +5V_BUCK (gate) | +5V (source) | VGS | Q8 | Path to +5V |
|---|---|---|---|---|---|
| USB only | 0 V (R39) | ~VBUS - 0.16 V | about -4.6 V | ON (Rds about 52 mohm) | USB, about 40 mV drop |
| 12 V only | 5.0 V | ~4.6 V (via D3) | +0.4 V | OFF; body diode (D to S) reverse-biased, so no back-feed into VBUS | Buck via D3 |
| Both | 5.0 V | 4.6-4.65 V | +0.35-0.4 V | OFF; the body diode can share a little current if VBUS > +5V + 0.6 V | Buck (plus a small USB share) |
| 12 V removed with USB present | decays with C6/C7 and R39 (about 0.1-0.2 s) | body diode holds +5V at VBUS - 0.7 V = about 4.3 V, which is still above the 3.73 V the LDO needs | goes negative | turns ON | seamless |

### C1 - spacing measured from the placed PCB (pad edge to pad edge)
| Pair | Measured | Required |
|---|---|---|
| K1.14/24 (RLY1_NO) to K2.A1/A2 (+12V / RLY2_DRV), same for K2-K3 and K3-K4 | 2.70 mm | >= 8 mm reinforced |
| K(n).21 (COM) to D(11+n).1 (RLYn_DRV LED) | 2.64 mm | >= 8 mm |
| GND pour to any contact pad (when filled) | 0.3 mm (zone clearance) | >= 8 mm |
| Different channels (J4.1 to K1.24) | 8.94 mm | >= 3 mm (8 mm if mixed phases or SELV loads): OK |
| Coil to contact inside one relay footprint | 12.2 mm | >= 8 mm: OK, the footprint is fine |

So the chosen footprints can meet the mains spacing, but the current placement does not.

### M5 - why the 100 k bleeder does not work
The source is the CH340C UD+ pull-up: 1.5 k to its internal 3.3 V. U2 conducts from I/O1 to pin 5 (VBUS) at about 0.6 V. With only 100 k on VBUS, I = 2.7 V / 101.5 k = 27 uA and VBUS = 2.66 V. Getting VBUS below vSafe0V with a resistor alone would need <= 600 ohm, which is 40 mW of permanent USB load and still fragile. Removing the rail diode path (a rail-less ESD array) or switching the CH340C supply removes the cause.

## 5. What was not checked
- **Routing:** the board is unrouted. Track widths for 10 A contacts, the USB pair, buck loops and slot geometry will need a layout review.
- **Coilcraft 1812CAN:** the winding diagram could not be downloaded (403). m11 is based on the physical layout of the footprint.
- **Phoenix 1711039 (MKDS 3/3-5,08):** the 400 V / 24 A rating was not verified (the datasheet API was blocked).
- **Not verified from datasheets:** Littelfuse NANO2 452 datasheet, Sunlord SWPA5040S4R7MT (Isat/DCR), current Finder AgSnO2 order codes and stock, and the LCSC numbers.
- **Proposed replacements** (SP0502BAHTG, TPD2E2U06, THVD1410DR, 1812L110PR, 40.61.9.012.4000): verify the datasheet, pinout and footprint before adopting.
- **Bench tests still required:** USB-only brownout at 4.4 V; VBUS < 0.8 V at J2 with 12 V on and USB unplugged; relay pull-in at 10.5 V input with hot coils; AP2114 cold start; auto-program.

## 6. Good practices observed
- Every round-1 finding was answered, with a changelog and a written rationale for each accepted item (m4, m10, J9).
- The Q8 ideal diode is wired exactly right, and the USB-only headroom is recalculated with a real PTC R1max.
- A relay with real reinforced insulation (6 kV / 8 mm), doubled contact pins paralleled for 16 A, and 400 V-class terminals.
- A thorough mains-safety section for layout (8 mm, slots, no pour, trace widths, silkscreen, installer notes) and an honest VERIFY list.
- The PCB generator uses real footprints (115/115), with an antenna keep-out rule area already in the ESP32 footprint.
