# Hardware Design Review - bad_stm32_protel

_Generated 2026-12-08 10:05 by hwtool | fab profile: `jlcpcb_2layer`_

| Source | Format | Contents |
|---|---|---|
| `examples\bad_stm32\bad_stm32_protel.NET` | protel_netlist (Altium) | 11 components, 17 nets |

## Summary

| Errors | Warnings | Info | Verdict |
|---|---|---|---|
| 6 | 14 | 5 | **NOT READY - fix errors first** |

## Findings

| # | Severity | Rule | Issue | Where |
|---|---|---|---|---|
| 1 | ERROR | S002 | No decoupling capacitor on rail '+3V3A' | U1, +3V3A |
| 2 | ERROR | S002 | No decoupling capacitor on rail 'VBAT' | U1, VBAT |
| 3 | ERROR | S006 | Crystal Y1 (8MHz) net 'OSC_IN' has no load capacitor | Y1, OSC_IN |
| 4 | ERROR | S006 | Crystal Y1 (8MHz) net 'OSC_OUT' has no load capacitor | Y1, OSC_OUT |
| 5 | ERROR | S012 | USB-C J1: CC1 and CC2 tied together on 'CC' | J1, CC |
| 6 | ERROR | S015 | Regulator U2 (AMS1117-3.3) has no input capacitor on 'VBUS' | U2, VBUS |
| 7 | WARNING | S001 | Net '+3V3A' has only one connection (U1.9) | U1, +3V3A |
| 8 | WARNING | S001 | Net '3.3V' has only one connection (R2.1) | R2, 3.3V |
| 9 | WARNING | S001 | Net 'SDA' has only one connection (U1.43) | U1, SDA |
| 10 | WARNING | S001 | Net 'SDA1' has only one connection (J2.4) | J2, SDA1 |
| 11 | WARNING | S001 | Net 'BOOT0' has only one connection (U1.44) | U1, BOOT0 |
| 12 | WARNING | S001 | Net 'NRST' has only one connection (U1.7) | U1, NRST |
| 13 | WARNING | S001 | Net 'VBAT' has only one connection (U1.1) | U1, VBAT |
| 14 | WARNING | S001 | Net 'D3_K' has only one connection (D3.2) | D3, D3_K |
| 15 | WARNING | S004 | I2C line 'SCL' has no pull-up resistor | U1, J2, SCL |
| 16 | WARNING | S009 | USB connector J1 line 'VBUS' has no ESD/TVS protection | J1, VBUS |
| 17 | WARNING | S010 | Possible split rail: +3V3, +3V3A, 3.3V | +3V3, +3V3A, 3.3V |
| 18 | WARNING | S011 | LED D1 has no series current-limiting resistor | D1, GND, LED |
| 19 | WARNING | S013 | Boot strap net 'BOOT0' has no pull resistor | U1, BOOT0 |
| 20 | WARNING | S015 | U2 (AMS1117-3.3) output capacitance only 1uF | U2, C1, C2, +3V3 |
| 21 | INFO | S002 | '+3V3': 3 IC supply pins but only 2 decoupling cap(s) | U1, C1, C2, +3V3 |
| 22 | INFO | S005 | Reset/enable net 'NRST' has no pull-up resistor | U1, NRST |
| 23 | INFO | S005 | Reset net 'NRST' has no filter capacitor | U1, NRST |
| 24 | INFO | S009 | Connector J1: 1 signal(s) without ESD protection | J1, CC |
| 25 | INFO | S009 | Connector J2: 2 signal(s) without ESD protection | J2, SCL, SDA1 |

## Details and fixes

### 1. [ERROR] S002 - No decoupling capacitor on rail '+3V3A'
- **Parts:** U1
- **Nets:** +3V3A
- **Problem:** U1 draw from +3V3A (1 supply pin(s)) but there is no capacitor from +3V3A to GND. Expect noise, resets and EMI failures.
- **Fix:** Add one 100 nF X7R (0402/0603) per supply pin, placed at the pin, plus one 4.7-10 uF bulk capacitor per rail. Follow each IC datasheet's 'power supply scheme' section.

### 2. [ERROR] S002 - No decoupling capacitor on rail 'VBAT'
- **Parts:** U1
- **Nets:** VBAT
- **Problem:** U1 draw from VBAT (1 supply pin(s)) but there is no capacitor from VBAT to GND. Expect noise, resets and EMI failures.
- **Fix:** Add one 100 nF X7R (0402/0603) per supply pin, placed at the pin, plus one 4.7-10 uF bulk capacitor per rail. Follow each IC datasheet's 'power supply scheme' section.

### 3. [ERROR] S006 - Crystal Y1 (8MHz) net 'OSC_IN' has no load capacitor
- **Parts:** Y1
- **Nets:** OSC_IN
- **Problem:** Without load caps the oscillator runs off-frequency or won't start.
- **Fix:** Add load caps to GND on both pins: C = 2 x (CL - Cstray), e.g. CL=12 pF, Cstray~4 pF -> 2 x 16 pF... use 15-18 pF NP0/C0G (unless the MCU has internal load caps - check).

### 4. [ERROR] S006 - Crystal Y1 (8MHz) net 'OSC_OUT' has no load capacitor
- **Parts:** Y1
- **Nets:** OSC_OUT
- **Problem:** Without load caps the oscillator runs off-frequency or won't start.
- **Fix:** Add load caps to GND on both pins: C = 2 x (CL - Cstray), e.g. CL=12 pF, Cstray~4 pF -> 2 x 16 pF... use 15-18 pF NP0/C0G (unless the MCU has internal load caps - check).

### 5. [ERROR] S012 - USB-C J1: CC1 and CC2 tied together on 'CC'
- **Parts:** J1
- **Nets:** CC
- **Problem:** With one shared Rd an e-marked (active) cable presents Ra on the other CC and many chargers then refuse to supply 5 V (the Raspberry Pi 4 rev 1.1 bug).
- **Fix:** Give CC1 and CC2 each their own 5.1 kohm resistor to GND.

### 6. [ERROR] S015 - Regulator U2 (AMS1117-3.3) has no input capacitor on 'VBUS'
- **Parts:** U2
- **Nets:** VBUS
- **Problem:** LDOs need input and output capacitors for stability and transient response; without them they oscillate or overshoot.
- **Fix:** Add the datasheet input capacitor (typ. 1-10 uF ceramic, X5R/X7R, rated >= 1.5x the rail voltage) right at the input pin.

### 7. [WARNING] S001 - Net '+3V3A' has only one connection (U1.9)
- **Parts:** U1
- **Nets:** +3V3A
- **Problem:** A named net with a single pin usually means a typo in a label, a missing wire, or a signal that goes nowhere.
- **Fix:** Check label spelling / connect the other end; if intentionally unused, delete the label and place a No-Connect flag.

### 8. [WARNING] S001 - Net '3.3V' has only one connection (R2.1)
- **Parts:** R2
- **Nets:** 3.3V
- **Problem:** A named net with a single pin usually means a typo in a label, a missing wire, or a signal that goes nowhere.
- **Fix:** Check label spelling / connect the other end; if intentionally unused, delete the label and place a No-Connect flag.

### 9. [WARNING] S001 - Net 'SDA' has only one connection (U1.43)
- **Parts:** U1
- **Nets:** SDA
- **Problem:** A named net with a single pin usually means a typo in a label, a missing wire, or a signal that goes nowhere.
- **Fix:** Check label spelling / connect the other end; if intentionally unused, delete the label and place a No-Connect flag.

### 10. [WARNING] S001 - Net 'SDA1' has only one connection (J2.4)
- **Parts:** J2
- **Nets:** SDA1
- **Problem:** A named net with a single pin usually means a typo in a label, a missing wire, or a signal that goes nowhere.
- **Fix:** Check label spelling / connect the other end; if intentionally unused, delete the label and place a No-Connect flag.

### 11. [WARNING] S001 - Net 'BOOT0' has only one connection (U1.44)
- **Parts:** U1
- **Nets:** BOOT0
- **Problem:** A named net with a single pin usually means a typo in a label, a missing wire, or a signal that goes nowhere.
- **Fix:** Check label spelling / connect the other end; if intentionally unused, delete the label and place a No-Connect flag.

### 12. [WARNING] S001 - Net 'NRST' has only one connection (U1.7)
- **Parts:** U1
- **Nets:** NRST
- **Problem:** A named net with a single pin usually means a typo in a label, a missing wire, or a signal that goes nowhere.
- **Fix:** Check label spelling / connect the other end; if intentionally unused, delete the label and place a No-Connect flag.

### 13. [WARNING] S001 - Net 'VBAT' has only one connection (U1.1)
- **Parts:** U1
- **Nets:** VBAT
- **Problem:** A named net with a single pin usually means a typo in a label, a missing wire, or a signal that goes nowhere.
- **Fix:** Check label spelling / connect the other end; if intentionally unused, delete the label and place a No-Connect flag.

### 14. [WARNING] S001 - Net 'D3_K' has only one connection (D3.2)
- **Parts:** D3
- **Nets:** D3_K
- **Problem:** A named net with a single pin usually means a typo in a label, a missing wire, or a signal that goes nowhere.
- **Fix:** Check label spelling / connect the other end; if intentionally unused, delete the label and place a No-Connect flag.

### 15. [WARNING] S004 - I2C line 'SCL' has no pull-up resistor
- **Parts:** U1, J2
- **Nets:** SCL
- **Problem:** I2C is open-drain; without pull-ups the bus never goes high (internal MCU pull-ups of 30-50k are too weak above ~10 kHz).
- **Fix:** Add one pull-up per line to the I/O rail: 4.7k for 100 kHz, 2.2k for 400 kHz (size from bus capacitance). Only one set per bus.

### 16. [WARNING] S009 - USB connector J1 line 'VBUS' has no ESD/TVS protection
- **Parts:** J1
- **Nets:** VBUS
- **Problem:** USB ports are user-touchable; IEC 61000-4-2 (+/-8 kV contact) will kill an unprotected MCU/PHY.
- **Fix:** Add a low-capacitance ESD array at the connector (e.g. USBLC6-2SC6, TPD2E2U06, PRTR5V0U2X) and a TVS on VBUS (e.g. SMAJ5.0A / ESD9B5.0).

### 17. [WARNING] S010 - Possible split rail: +3V3, +3V3A, 3.3V
- **Nets:** +3V3, +3V3A, 3.3V
- **Problem:** These nets all look like a 3.3 V rail but form 3 unconnected islands (+3V3A; 3.3V; +3V3). Islands with no regulator: +3V3A; 3.3V - those are probably unpowered. Usually a label typo ('+3V3' vs '3.3V') or a missing ferrite/0R.
- **Fix:** Use one net name for one rail. For a filtered analog rail feed it from the main rail through a ferrite bead (e.g. 600 ohm@100MHz) + 1 uF/100 nF, and name it e.g. +3V3A.

### 18. [WARNING] S011 - LED D1 has no series current-limiting resistor
- **Parts:** D1
- **Nets:** GND, LED
- **Problem:** An LED driven directly from a rail or GPIO draws uncontrolled current: burns the LED and/or the GPIO.
- **Fix:** Add a series resistor: R = (Vsupply - Vf) / If, e.g. (3.3-2.0)/2 mA = 680 ohm (`python -m hwtool calc led --vs 3.3 --vf 2.0 --ma 2`).

### 19. [WARNING] S013 - Boot strap net 'BOOT0' has no pull resistor
- **Parts:** U1
- **Nets:** BOOT0
- **Problem:** A floating BOOT pin can randomly start the bootloader instead of your firmware.
- **Fix:** Pull BOOT0 to GND with 10k (STM32) and add a jumper/button to VDD if you need the bootloader.

### 20. [WARNING] S015 - U2 (AMS1117-3.3) output capacitance only 1uF
- **Parts:** U2, C1, C2
- **Nets:** +3V3
- **Problem:** 1117-family LDOs are only stable with >=10 uF (datasheet: 22 uF tantalum) and an ESR in a specific window; small MLCCs alone can make them oscillate.
- **Fix:** Use 22 uF tantalum (or 10-22 uF MLCC + ~0.5 ohm series R), or switch to an MLCC-stable LDO such as AP2112, XC6220, TLV757 or AP7361.

### 21. [INFO] S002 - '+3V3': 3 IC supply pins but only 2 decoupling cap(s)
- **Parts:** U1, C1, C2
- **Nets:** +3V3
- **Problem:** ICs: U1. Caps: C1, C2.
- **Fix:** Datasheets normally ask for one 100 nF per VDD pin; add caps so each pin has its own.

### 22. [INFO] S005 - Reset/enable net 'NRST' has no pull-up resistor
- **Parts:** U1
- **Nets:** NRST
- **Problem:** Relying only on a weak internal pull-up makes reset noise-sensitive (ESD, long cables).
- **Fix:** Add 10k to the I/O rail (check whether the IC has an internal pull-up).

### 23. [INFO] S005 - Reset net 'NRST' has no filter capacitor
- **Parts:** U1
- **Nets:** NRST
- **Problem:** A 100 nF cap on reset filters glitches (many MCU datasheets recommend it).
- **Fix:** Add 100 nF from reset to GND close to the MCU pin.

### 24. [INFO] S009 - Connector J1: 1 signal(s) without ESD protection
- **Parts:** J1
- **Nets:** CC
- **Problem:** Nets: CC. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

### 25. [INFO] S009 - Connector J2: 2 signal(s) without ESD protection
- **Parts:** J2
- **Nets:** SCL, SDA1
- **Problem:** Nets: SCL, SDA1. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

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
