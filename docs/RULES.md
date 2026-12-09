# hwtool review rules

Every automatic check `hwtool review` runs. Severity is the default; some rules raise or lower it depending
on what they find. Accept a finding you have checked with `hwtool waive` (it is recorded in `hwtool.json`).

_Generated from the check code by `python tools/gen_rules_doc.py` - do not edit by hand._

| Group | Rules |
|---|---|
| [Schematic (S0xx)](#schematic-s0xx) | 31 |
| [PCB layout (P0xx)](#pcb-layout-p0xx) | 18 |
| [Schematic vs PCB (X0xx)](#schematic-vs-pcb-x0xx) | 3 |
| [BOM and parts (B0xx)](#bom-and-parts-b0xx) | 8 |
| [Imported Altium reports (A0xx)](#imported-altium-reports-a0xx) | 2 |

## Schematic (S0xx)

Connectivity, power, interfaces and part usage, from any schematic or netlist.

| Rule | Severity | What it catches |
|---|---|---|
| [S001](#s001) | warning/info | ... pin(s) left unconnected without a No-Connect flag |
| [S002](#s002) | error/info | No decoupling capacitor on rail '...' |
| [S003](#s003) | warning | No bulk capacitor (>=1 uF) on rail '...' |
| [S004](#s004) | warning/info | I2C line '...' has no pull-up resistor |
| [S005](#s005) | warning/info/varies | Reset/enable net '...' has no pull-up resistor |
| [S006](#s006) | error/info | Crystal ... (...) net '...' has no load capacitor |
| [S007](#s007) | error | Duplicate reference designators |
| [S008](#s008) | warning | ... component(s) without footprint |
| [S009](#s009) | warning/info | Connector ...: ... signal(s) without ESD protection |
| [S010](#s010) | warning | Possible split rail: ... |
| [S011](#s011) | varies | LED ... has no series current-limiting resistor |
| [S012](#s012) | error/warning | USB-C ...: CC1 and CC2 tied together on '...' |
| [S013](#s013) | warning | Boot strap net '...' has no pull resistor |
| [S014](#s014) | error | ... power/ground pin ... (...) is not connected |
| [S015](#s015) | error/warning | Regulator ... enable pin ... floating |
| [S016](#s016) | error | No ground net found |
| [S017](#s017) | info | MOSFET ... gate '...' has no pull resistor |
| [S018](#s018) | error/warning | Two or more outputs drive net '...' |
| [S019](#s019) | warning | Net '...' has inputs but no driver |
| [S020](#s020) | warning/info | ... (...) has no ground connection |
| [S030](#s030) | error/warning/info | ... capacitor(s) rated below their working voltage |
| [S031](#s031) | error/warning | ... resistor(s) dissipate more than their rating |
| [S032](#s032) | error | ... TVS/zener with standoff below the rail voltage |
| [S033](#s033) | error/warning | ... diode/transistor(s) above their voltage rating |
| [S034](#s034) | error/warning/info | ... linear regulator(s) will overheat |
| [S035](#s035) | error/warning/info | Power budget |
| [S040](#s040) | error/warning | ... signal(s) drive an input above its supply voltage |
| [S041](#s041) | varies | ... strapping pin ... has a ... |
| [S042](#s042) | info | ... rail(s) without a test point |
| [S043](#s043) | warning | Supply input ... '...' has no reverse-polarity protection |
| [S044](#s044) | warning/info | ... (...) debug pins are not connected |

### S001

**Reports:**

- ... pin(s) left unconnected without a No-Connect flag
- Net '...' has only one connection (....)

**Why it matters:** A named net with a single pin usually means a typo in a label, a missing wire, or a signal that goes nowhere.

**Fix:** Confirm each is intentionally unused (per datasheet unused-pin guidance) and add No-Connect flags so ERC stays clean.

**Code:** `hwtool/checks/schematic.py`

### S002

**Reports:**

- No decoupling capacitor on rail '...'
- '...': ... IC supply pins but only ... decoupling cap(s)

**Why it matters:** ... draw from ... (... supply pin(s)) but there is no capacitor from ... to GND. Expect noise, resets and EMI failures.

**Fix:** Add one 100 nF X7R (0402/0603) per supply pin, placed at the pin, plus one 4.7-10 uF bulk capacitor per rail. Follow each IC datasheet's 'power supply scheme' section.

**Code:** `hwtool/checks/schematic.py`

### S003

**Reports:** No bulk capacitor (>=1 uF) on rail '...'

**Why it matters:** Only small caps (...) on ....

**Fix:** Add a 4.7-22 uF ceramic bulk capacitor near the load / regulator output.

**Code:** `hwtool/checks/schematic.py`

### S004

**Reports:**

- I2C line '...' has no pull-up resistor
- I2C pull-up on '...' is ...
- Multiple pull-ups (...) on '...'

**Why it matters:** I2C is open-drain; without pull-ups the bus never goes high (internal MCU pull-ups of 30-50k are too weak above ~10 kHz).

**Fix:** Add one pull-up per line to the I/O rail: 4.7k for 100 kHz, 2.2k for 400 kHz (size from bus capacitance). Only one set per bus.

**Code:** `hwtool/checks/schematic.py`

### S005

**Reports:**

- Reset/enable net '...' has no pull-up resistor
- ESP32 EN net '...' lacks the RC delay capacitor
- Reset net '...' has no filter capacitor

**Why it matters:** Espressif requires an RC on CHIP_PU/EN (10k + 1 uF) so EN rises after the supply is stable; without it the module may fail to boot on slow power-up.

**Fix:** Add 1 uF (min 0.1 uF) from EN to GND next to the module, with 10k pull-up to 3V3.

**Code:** `hwtool/checks/schematic.py`

### S006

**Reports:**

- Crystal ... (...) net '...' has no load capacitor
- Crystal ...: effective load ~...

**Why it matters:** With ... / ... and ~4 pF stray. Must match the crystal's specified CL.

**Fix:** Add load caps to GND on both pins: C = 2 x (CL - Cstray), e.g. CL=12 pF, Cstray~4 pF -> 2 x 16 pF... use 15-18 pF NP0/C0G (unless the MCU has internal load caps - check).

**Code:** `hwtool/checks/schematic.py`

### S007

**Reports:** Duplicate reference designators

**Why it matters:** ... appear more than once. Netlist import, BOM and assembly will merge or drop parts.

**Fix:** Re-annotate the schematic (KiCad: Tools > Annotate; Altium: Tools > Annotation).

**Code:** `hwtool/checks/schematic.py`

### S008

**Reports:**

- ... component(s) without footprint
- ... component(s) without value

**Why it matters:** Parts without a footprint cannot be transferred to the PCB.

**Fix:** Assign footprints (KiCad: Tools > Assign Footprints; Altium: Footprint Manager).

**Code:** `hwtool/checks/schematic.py`

### S009

**Reports:**

- Connector ...: ... signal(s) without ESD protection
- USB connector ... line '...' has no ESD/TVS protection

**Why it matters:** USB ports are user-touchable; IEC 61000-4-2 (+/-8 kV contact) will kill an unprotected MCU/PHY.

**Fix:** Add a low-capacitance ESD array at the connector (e.g. USBLC6-2SC6, TPD2E2U06, PRTR5V0U2X) and a TVS on VBUS (e.g. SMAJ5.0A / ESD9B5.0).

**Code:** `hwtool/checks/schematic.py`

### S010

**Reports:** Possible split rail: ...

**Why it matters:** These nets all look like a ... V rail but form ... unconnected islands (...). Islands with no regulator: ... - those are probably unpowered. Usually a label typo ('+3V3' vs '3.3V') or a missing ferrite/0R.

**Fix:** Use one net name for one rail. For a filtered analog rail feed it from the main rail through a ferrite bead (e.g. 600 ohm@100MHz) + 1 uF/100 nF, and name it e.g. +3V3A.

**Code:** `hwtool/checks/schematic.py`

### S011

**Reports:** LED ... has no series current-limiting resistor

**Why it matters:** An LED driven directly from a rail or GPIO draws uncontrolled current: burns the LED and/or the GPIO.

**Fix:** Add a series resistor: R = (Vsupply - Vf) / If, e.g. (3.3-2.0)/2 mA = 680 ohm (`hwtool calc led --vs 3.3 --vf 2.0 --ma 2`).

**Code:** `hwtool/checks/schematic.py`

### S012

**Reports:**

- USB-C ...: CC1 and CC2 tied together on '...'
- USB-C ...: '...' has no 5.1 kohm pull-down (Rd)
- USB-C ...: Rd on '...' is not 5.1 kohm

**Why it matters:** With one shared Rd an e-marked (active) cable presents Ra on the other CC and many chargers then refuse to supply 5 V (the Raspberry Pi 4 rev 1.1 bug).

**Fix:** Add 5.1 kohm (1%) from each CC pin to GND (or use a PD controller).

**Code:** `hwtool/checks/schematic.py`

### S013

**Reports:** Boot strap net '...' has no pull resistor

**Why it matters:** A floating BOOT pin can randomly start the bootloader instead of your firmware.

**Fix:** Pull BOOT0 to GND with 10k (STM32) and add a jumper/button to VDD if you need the bootloader.

**Code:** `hwtool/checks/schematic.py`

### S014

**Reports:** ... power/ground pin ... (...) is not connected

**Why it matters:** Every supply and ground pin of an IC must be connected; a floating VDD/VSS/VBAT/EP pin causes brown-outs, latch-up or a dead part.

**Fix:** Connect it to the correct rail/GND (e.g. tie VBAT to VDD if no backup battery, connect the exposed pad to GND with thermal vias).

**Code:** `hwtool/checks/schematic.py`

### S015

**Reports:**

- Regulator ... enable pin ... floating
- Regulator ... (...) has no ... capacitor on '...'
- ... (...) output capacitance only ...

**Why it matters:** 1117-family LDOs are only stable with >=10 uF (datasheet: 22 uF tantalum) and an ESR in a specific window; small MLCCs alone can make them oscillate.

**Fix:** Use 22 uF tantalum (or 10-22 uF MLCC + ~0.5 ohm series R), or switch to an MLCC-stable LDO such as AP2112, XC6220, TLV757 or AP7361.

**Code:** `hwtool/checks/schematic.py`

### S016

**Reports:** No ground net found

**Why it matters:** No net named GND/VSS/AGND/... exists.

**Fix:** Connect all ground pins to a single net named GND (use AGND/PGND only with a defined star point).

**Code:** `hwtool/checks/schematic.py`

### S017

**Reports:** MOSFET ... gate '...' has no pull resistor

**Why it matters:** MCU pins float during reset/boot; the FET can turn on unexpectedly.

**Fix:** Add 10k-100k gate-to-source (pull-down for N-ch, pull-up to source rail for P-ch), and consider a 10-100 ohm series gate resistor.

**Code:** `hwtool/checks/schematic.py`

### S018

**Reports:**

- Two or more outputs drive net '...'
- Several power outputs on net '...'

**Why it matters:** Outputs: .... Push-pull outputs fighting = short circuit when they disagree.

**Fix:** Use ideal-diode / power-mux ORing, or confirm the parts support paralleling.

**Code:** `hwtool/checks/schematic.py`

### S019

**Reports:** Net '...' has inputs but no driver

**Why it matters:** Only input pins: .... A floating CMOS input toggles randomly and draws shoot-through current.

**Fix:** Drive it, or tie it high/low through a resistor as the datasheet recommends.

**Code:** `hwtool/checks/schematic.py`

### S020

**Reports:**

- ... (...) has no ground connection
- ... (...) has no recognised supply net

**Why it matters:** None of its nets look like a power rail. May be correct (e.g. powered via an unusually named net) - verify.

**Fix:** Connect its GND/VSS/EP pins to GND; rename the net if it is a ground with a custom name.

**Code:** `hwtool/checks/schematic.py`

### S030

**Reports:**

- ... capacitor(s) rated below their working voltage
- ... capacitor(s) with too little voltage margin
- ... capacitor(s) on >= 10 V rails without a voltage rating

**Why it matters:** .... MLCC capacitance drops sharply with DC bias; tantalum fails short when overstressed.

**Fix:** Write the rating in the value (e.g. '10uF 25V X7R') or add ratings.v_max in the parts library so it can be checked.

**Code:** `hwtool/checks/power.py`

### S031

**Reports:**

- ... resistor(s) dissipate more than their rating
- ... resistor(s) above 50 % of rated power

**Fix:** Use a larger package / higher-power resistor, or raise the value.

**Code:** `hwtool/checks/power.py`

### S032

**Reports:** ... TVS/zener with standoff below the rail voltage

**Why it matters:** .... It conducts in normal operation: overheats and loads the rail.

**Fix:** Choose a standoff (VRWM) >= the maximum rail voltage, e.g. SMAJ5.0A for 5 V, SMBJ15A for 12 V.

**Code:** `hwtool/checks/power.py`

### S033

**Reports:**

- ... diode/transistor(s) above their voltage rating
- ... diode/transistor(s) with < 20 % voltage margin

**Fix:** Derate semiconductors to <= 80 % of their voltage rating.

**Code:** `hwtool/checks/power.py`

### S034

**Reports:**

- ... linear regulator(s) will overheat
- ... linear regulator(s) running hot
- Regulator temperature not checked: rail current unknown

**Why it matters:** ... (ambient ... C).

**Fix:** Use a buck converter, drop Vin (pre-regulator), or a larger package with copper/thermal vias.

**Code:** `hwtool/checks/power.py`

### S035

**Reports:**

- Power budget
- ... regulator(s) loaded beyond their rating
- ... regulator(s) above 80 % of their rating

**Why it matters:** .... No current figure for: ....

**Fix:** Use a regulator rated for the load with margin (>= 125 %), split the rail, or reduce the load. Check the load figures ('load_ma' / hwtool.json 'loads').

**Code:** `hwtool/checks/budget.py`

### S040

**Reports:**

- ... signal(s) drive an input above its supply voltage
- ... signal(s) may not reach the receiver's logic-high level

**Why it matters:** .... Unless the input is 5 V tolerant (check the datasheet 'FT' pin column / absolute max VIN), current flows into the protection diodes: latch-up, back-powering the lower rail, or a damaged pin.

**Fix:** Add a level translator (e.g. TXS0108E, SN74LVC1T45), a resistor divider for slow inputs, or a series resistor plus a 5 V tolerant input.

**Code:** `hwtool/checks/extra.py`

### S041

**Reports:** ... strapping pin ... has a ...

**Why it matters:** ... Found: ... on ....

**Fix:** Remove the strap or move the function to a non-strapping GPIO; if the strap is intentional, document it and waive this finding.

**Code:** `hwtool/checks/extra.py`

### S042

**Reports:**

- ... rail(s) without a test point
- No test points

**Why it matters:** ... parts, rails ...

**Fix:** Add a test point on every rail, GND and key signals (reset, UART, enable) for bring-up and production test.

**Code:** `hwtool/checks/extra.py`

### S043

**Reports:** Supply input ... '...' has no reverse-polarity protection

**Why it matters:** ... feeds '...' to the board with nothing in series that blocks a reversed supply. A swapped barrel plug or terminal wiring drives current backwards through every IC's ESD diodes and reverse-biases polarised capacitors: the board is usually destroyed.

**Fix:** Add a series Schottky diode (simple, ~0.3-0.5 V drop), a P-MOSFET with gate to GND through a resistor (zener gate clamp above ~12 V), or an ideal-diode controller for high current. A TVS alone does not protect against reverse polarity at supply currents.

**Code:** `hwtool/checks/extra.py`

### S044

**Reports:**

- ... (...) debug pins are not connected
- ... (...) debug interface has no header or test point

**Why it matters:** Debug pins ... are left open: the board can only be programmed through a bootloader, and a bricked or locked part cannot be recovered.

**Fix:** Bring SWDIO, SWCLK, NRST, GND and VREF to a header or test pads (Tag-Connect footprint costs no parts), even if production uses the bootloader.

**Code:** `hwtool/checks/extra.py`

## PCB layout (P0xx)

Fab limits, routing, placement and spacing, from a .kicad_pcb, .PcbDoc or .brd.

| Rule | Severity | What it catches |
|---|---|---|
| [P001](#p001) | error | Track width ... mm below fab minimum ... mm |
| [P002](#p002) | warning | ... power/ground net(s) routed with thin tracks |
| [P003](#p003) | error | Via drill ... mm below fab minimum ... mm |
| [P004](#p004) | error | No board outline (Edge.Cuts) found |
| [P005](#p005) | warning | No ground pour / plane |
| [P006](#p006) | error | ... net(s) not fully routed |
| [P007](#p007) | warning | ... decoupling capacitor(s) far from their IC supply pin |
| [P008](#p008) | warning | Crystal ... is ... mm from the MCU oscillator pins |
| [P009](#p009) | warning | ... part(s) closer than ... mm to the board edge |
| [P010](#p010) | info | No mounting holes found |
| [P011](#p011) | warning | USB pair length mismatch ... mm |
| [P012](#p012) | info | USB on a 2-layer 1.6 mm board |
| [P020](#p020) | info | HV nets declared but no HV copper found on the board |
| [P021](#p021) | error | ... HV spacing violation(s) (creepage/clearance) |
| [P030](#p030) | varies | ... part pair(s) with pads closer than 0.2 mm |
| [P031](#p031) | info | Fine-pitch parts but no fiducials |
| [P032](#p032) | info | ... part(s) on the bottom side |
| [P040](#p040) | warning | ... antenna is ~... mm inside the board edge |

### P001

**Reports:** Track width ... mm below fab minimum ... mm

**Why it matters:** Nets: .... The fab (...) cannot reliably etch this.

**Fix:** Widen to >= ... mm, or move to a fab profile/process that supports it.

**Code:** `hwtool/checks/pcb.py`

### P002

**Reports:** ... power/ground net(s) routed with thin tracks

**Why it matters:** .... IPC-2221: 1 A on 1 oz outer copper (10 C rise) needs ~... mm.

**Fix:** Size power tracks for the real current (`hwtool calc trace --current <A>`), typ. >= 0.4-0.5 mm for 1 A, or use pours/planes.

**Code:** `hwtool/checks/pcb.py`

### P003

**Reports:**

- Via drill ... mm below fab minimum ... mm
- Via annular ring ... mm below ... mm

**Why it matters:** Fab will reject the job or charge for an advanced process.

**Fix:** Increase via diameter to drill + 2 x ... mm (e.g. 0.3 mm drill / 0.6 mm pad).

**Code:** `hwtool/checks/pcb.py`

### P004

**Reports:** No board outline (Edge.Cuts) found

**Why it matters:** The fab cannot manufacture a board without an outline.

**Fix:** Draw a closed outline on Edge.Cuts (KiCad) / Board Shape (Altium) / Dimension layer (EAGLE).

**Code:** `hwtool/checks/pcb.py`

### P005

**Reports:** No ground pour / plane

**Why it matters:** Without a continuous ground reference, return paths are long: more EMI, ground bounce and signal-integrity problems.

**Fix:** 2-layer: solid GND pour on the bottom layer (and stitch top GND with vias). 4-layer: SIG/GND/PWR/SIG stackup with an unbroken GND plane on layer 2.

**Code:** `hwtool/checks/pcb.py`

### P006

**Reports:** ... net(s) not fully routed

**Why it matters:** .... (Zone connectivity is approximated - confirm with the tool's DRC/unrouted count.)

**Fix:** Finish routing (ratsnest must be empty) and refill zones before generating Gerbers.

**Code:** `hwtool/checks/pcb.py`

### P007

**Reports:** ... decoupling capacitor(s) far from their IC supply pin

**Why it matters:** .... Target <= ... mm; loop inductance grows with distance and kills HF decoupling.

**Fix:** Place each 100 nF directly at its VDD pin (same layer if possible), with a via to GND right at the cap pad; route supply -> cap -> pin.

**Code:** `hwtool/checks/pcb.py`

### P008

**Reports:** Crystal ... is ... mm from the MCU oscillator pins

**Why it matters:** Long crystal traces pick up noise and add capacitance -> frequency error or no start.

**Fix:** Place the crystal and its load caps within ~... mm of the OSC pins, keep traces short and symmetric, surround with GND, no signals underneath.

**Code:** `hwtool/checks/pcb.py`

### P009

**Reports:** ... part(s) closer than ... mm to the board edge

**Why it matters:** ... (bounding-box approximation of the outline).

**Fix:** Move parts inward; keep >= 0.5 mm (>= 1 mm for MLCCs, which crack during depaneling) from routed/V-scored edges.

**Code:** `hwtool/checks/pcb.py`

### P010

**Reports:** No mounting holes found

**Why it matters:** Board has no recognised mounting holes.

**Fix:** Add M2.5/M3 mounting holes if the board will be fixed in an enclosure.

**Code:** `hwtool/checks/pcb.py`

### P011

**Reports:** USB pair length mismatch ... mm

**Why it matters:** ...: ... mm, ...: ... mm.

**Fix:** Route D+/D- as a 90 ohm differential pair, length-matched within ~1.25 mm (FS) / 0.15 mm (HS), over unbroken GND.

**Code:** `hwtool/checks/pcb.py`

### P012

**Reports:** USB on a 2-layer 1.6 mm board

**Why it matters:** 90 ohm differential on 1.6 mm 2-layer needs very wide traces; Full-Speed USB tolerates it, High-Speed may not.

**Fix:** Use the fab's impedance calculator; consider 4-layer or 0.8-1.0 mm board for HS USB.

**Code:** `hwtool/checks/pcb.py`

### P020

**Reports:** HV nets declared but no HV copper found on the board

**Fix:** Check the hv_nets patterns in hwtool.json.

**Code:** `hwtool/checks/hv.py`

### P021

**Reports:** ... HV spacing violation(s) (creepage/clearance)

**Why it matters:** .... Too little spacing means arcing, tracking over time and a failed safety test.

**Fix:** Increase the copper-to-copper distance to the value shown, or add a milled slot (>= 1 mm wide) between HV and low-voltage copper; give the HV net class this clearance in the EDA rules.

**Code:** `hwtool/checks/hv.py`

### P030

**Reports:** ... part pair(s) with pads closer than 0.2 mm

**Why it matters:** .... Pads of different parts this close bridge with solder and block rework / AOI.

**Fix:** Keep >= 0.25 mm pad-to-pad between parts (>= 0.5 mm next to tall or THT parts); check courtyards in the EDA DRC.

**Code:** `hwtool/checks/extra.py`

### P031

**Reports:** Fine-pitch parts but no fiducials

**Fix:** Add 3 global fiducials (1 mm copper, 2-3 mm mask opening) in an L pattern, plus local fiducials next to <= 0.5 mm pitch parts, for pick-and-place accuracy.

**Code:** `hwtool/checks/extra.py`

### P032

**Reports:** ... part(s) on the bottom side

**Why it matters:** .... Double-sided assembly needs a second reflow pass (or hand/wave soldering) and usually costs more.

**Fix:** Move parts to the top side if space allows; keep heavy parts on top.

**Code:** `hwtool/checks/extra.py`

### P040

**Reports:** ... antenna is ~... mm inside the board edge

**Why it matters:** The antenna end of ... (...) points to the ... and ends about ... mm inside the board outline. Copper and FR-4 around a PCB antenna detune it and cut range; Espressif: place the antenna outside the base board, feed point at the edge, never in the middle of the board (knowledge/esp32-module.md).

**Fix:** Move ... so its antenna overhangs the ... board edge (or cut the board away under and beside the antenna), with no copper on any layer under the antenna.

**Code:** `hwtool/checks/extra.py`

## Schematic vs PCB (X0xx)

Run when a review gets both the schematic and the board.

| Rule | Severity | What it catches |
|---|---|---|
| [X001](#x001) | error/warning | ... schematic part(s) missing on PCB |
| [X002](#x002) | warning | ... value mismatch(es) schematic vs PCB |
| [X003](#x003) | warning | ... footprint mismatch(es) schematic vs PCB |

### X001

**Reports:**

- ... schematic part(s) missing on PCB
- ... PCB footprint(s) not in schematic

**Fix:** Update PCB from schematic (KiCad F8 / Altium ECO).

**Code:** `hwtool/checks/cross.py`

### X002

**Reports:** ... value mismatch(es) schematic vs PCB

**Fix:** Update PCB from schematic.

**Code:** `hwtool/checks/cross.py`

### X003

**Reports:** ... footprint mismatch(es) schematic vs PCB

**Fix:** Update PCB from schematic.

**Code:** `hwtool/checks/cross.py`

## BOM and parts (B0xx)

Part data, sourcing and the parts library.

| Rule | Severity | What it catches |
|---|---|---|
| [B001](#b001) | warning | ... key part(s) without manufacturer part number |
| [B002](#b002) | info | No ESD/TVS protection parts in the BOM |
| [B010](#b010) | info | ... part(s) not in the parts library |
| [B011](#b011) | error | ... banned part(s) used |
| [B012](#b012) | warning | ... part(s) not recommended for new designs / end of life |
| [B013](#b013) | error | ... pinout differs from the parts library (...) |
| [B014](#b014) | warning | ... footprint differs from the parts library |
| [B015](#b015) | info | ... part(s) in the library but not yet verified |

### B001

**Reports:** ... key part(s) without manufacturer part number

**Why it matters:** ICs, connectors, crystals and protection parts must be locked to an MPN; 'generic' values get substituted by the assembler.

**Fix:** Add an MPN (and ideally a second source) to each.

**Code:** `hwtool/checks/schematic.py`

### B002

**Reports:** No ESD/TVS protection parts in the BOM

**Why it matters:** The design has connectors but no recognised ESD/TVS devices.

**Fix:** Add ESD protection on every external connector.

**Code:** `hwtool/checks/schematic.py`

### B010

**Reports:** ... part(s) not in the parts library

**Fix:** Prefer library parts. For new parts: `hwtool parts import <spec.json>`, verify the pinout, then approve.

**Code:** `hwtool/checks/parts.py`

### B011

**Reports:** ... banned part(s) used

**Fix:** Replace with an approved alternative from the parts library.

**Code:** `hwtool/checks/parts.py`

### B012

**Reports:** ... part(s) not recommended for new designs / end of life

**Fix:** Choose an active part (see second_source in the library).

**Code:** `hwtool/checks/parts.py`

### B013

**Reports:** ... pinout differs from the parts library (...)

**Why it matters:** .... Library entry verified by ....

**Fix:** Correct the pin numbers in the schematic/spec (or fix the library entry if it is the one that is wrong, with a datasheet reference).

**Code:** `hwtool/checks/parts.py`

### B014

**Reports:** ... footprint differs from the parts library

**Why it matters:** Design: ...; library (...): ....

**Fix:** Use the library footprint unless the package was deliberately changed.

**Code:** `hwtool/checks/parts.py`

### B015

**Reports:** ... part(s) in the library but not yet verified

**Fix:** Have someone check pinout and footprint against the datasheet, then `hwtool parts approve <MPN> --by <name>`.

**Code:** `hwtool/checks/parts.py`

## Imported Altium reports (A0xx)

Altium's own DRC / ERC results read from its report files.

| Rule | Severity | What it catches |
|---|---|---|
| [A001](#a001) | varies | Altium DRC: ... (... violation...) |
| [A002](#a002) | varies | Altium ERC: ... (+... similar) |

### A001

**Reports:** Altium DRC: ... (... violation...)

**Why it matters:** ... (from Altium's DRC report)

**Fix:** Fix in Altium (double-click the violation in the Messages panel to zoom to it), or relax the rule only if the fab and the design really allow it.

**Code:** `hwtool/altium_reports.py`

### A002

**Reports:** Altium ERC: ... (+... similar)

**Why it matters:** ... (from ...)

**Fix:** Fix the connection in the schematic, or set the ERC matrix / add a No-ERC marker only when the condition is intentional.

**Code:** `hwtool/altium_reports.py`
