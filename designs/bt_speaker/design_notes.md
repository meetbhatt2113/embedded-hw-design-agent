# Portable Bluetooth Speaker (mono 3 W, 1S Li-ion, USB-C): design notes, rev A

Project folder: `designs/bt_speaker/` | Spec: `spec.json` (built by `make_spec.py`) | Outputs: `output/`
Status: schematic rev A, self-reviewed (0 errors). **Not yet reviewed by a human. Do not order boards before the
"VERIFY BEFORE LAYOUT" list (section 12) is cleared.**

---

## 0. Summary in plain language

- **Protocol:** use **Bluetooth Classic with A2DP** for the music. LE Audio (LC3) is newer and better on paper, but
  **iPhones cannot stream LE Audio to a third-party speaker** today, and only recent Android phones can. Classic A2DP works
  with every phone. You still get Bluetooth Low Energy: the chosen chip runs BLE at the same time for an app,
  battery level or settings.
- **Chip:** **Espressif ESP32-WROOM-32E** module (about USD 3-4, on JLCPCB). It is one of the few cheap, well-documented
  parts that can be an A2DP *sink* (receiver), the free ESP-IDF SDK has a ready "A2DP sink" example, and the module
  is already FCC/CE certified.
- **Audio path:** phone -> Bluetooth A2DP (SBC, or AAC with the newer ESP-IDF example) -> ESP32 decodes to PCM ->
  I2S (3 wires) -> **MAX98357A** (DAC + 3.2 W Class-D amplifier in one chip) -> **4 ohm speaker**.
- **3 W from one Li-ion cell:** a bridge-tied amplifier gives at most P = V^2 / (2 R). From the cell directly (3.7 V
  typical) a 4 ohm speaker gets only about 1.7 W (2.2 W at a full 4.2 V cell). An 8 ohm speaker would need 6.9 V, more
  than the amp allows. So the design uses a **4 ohm speaker and a 5.0 V boost converter (TPS61023)** for the amp:
  that gives 2.5 W clean (1 % distortion) and 3.2 W at the onset of clipping (10 %), constant over the whole battery
  discharge. Section 3 shows the maths.

---

## 1. Requirements and assumptions

| Item | Given / assumed |
|---|---|
| Function | Portable mono Bluetooth speaker, stream music from Android and iPhone |
| Output | 3 W mono (given). Assumed: 3 W means "loud peaks", 1 % THD continuous is ~2.5 W |
| Supply | Single-cell rechargeable Li-ion / Li-Po (given). Assumed 3.7 V nominal, >= 2000 mAh, >= 1C discharge, with or without its own protection board |
| Charging | USB-C, 5 V only (no USB-PD), 500 mA charge (fits any USB port) |
| Protocol preference | BLE preferred by the user; see section 2 for why music still uses Classic |
| Controls | Power slide switch; PLAY/PAIR, VOL+, VOL- buttons; RESET and BOOT buttons |
| Indicators | Red = charging, green = charged, blue = Bluetooth status |
| Debug / programming | ESP-Prog compatible 2x3 header (UART + EN + IO0); any 3.3 V USB-UART also works with the buttons |
| Environment | Indoor/outdoor consumer, 0-40 C, hand-held; no IP rating assumed |
| PCB | 2-layer, JLCPCB (`jlcpcb_2layer`), about 100 x 70 mm for the initial placement (can shrink) |
| Off-board | Speaker (Dayton Audio CE48-4, 2", 4 ohm, 5 W RMS) on a JST-XH lead; cell on a JST-PH lead |

---

## 2. Bluetooth approach: LE Audio (LC3) or Classic A2DP?

| | **Classic Bluetooth A2DP** (SBC / AAC / aptX) | **Bluetooth LE Audio** (LC3, BAP unicast / Auracast broadcast) |
|---|---|---|
| Android | Every Android phone ever made | Android 13 and later, and only phones whose hardware/firmware enable it (e.g. Pixel 7/8 and later, Samsung Galaxy S23 and later). Many mid-range phones do not |
| iPhone | Yes (Apple uses AAC, falls back to SBC) | **No.** As of iOS 26 (checked Dec 2026), iOS does not stream LE Audio/LC3 to third-party speakers or headphones; Apple uses LE Audio only for its MFi hearing-aid programme. No Apple announcement says otherwise (sources: Apple developer forum community answer; Jabra Elite 10 Gen 2 page "iOS does not support LE Audio"; see section 13). Re-check with each iOS release |
| Audio quality | SBC at 328 kbit/s is "good"; AAC (iPhone) is better; aptX needs Qualcomm silicon | LC3 is better than SBC at about half the bit rate (Nordic); at the same rate it is clearly better |
| Power (speaker side) | ESP32 A2DP sink draws roughly 100-150 mA at 3.3 V (estimate, measure on the board) | LE Audio receivers (e.g. nRF5340) draw several times less radio current (estimate, unverified). But in a speaker the **amplifier draws 100-700 mA**, so the radio saving is only a few percent of battery life |
| Latency | ~100-200 ms typical (fine for music, poor for games; estimate) | Lower possible (tens of ms; estimate) |
| Development complexity | **Low**: ESP-IDF `a2dp_sink` example + I2S driver, Arduino library "ESP32-A2DP" also exists | **Medium-high**: nRF Connect SDK (Zephyr) nRF Audio application, LC3, ISO channels, BAP/CAP profiles, plus testing against a small set of phones |
| Multi-speaker sharing | Vendor-specific (party modes) | Auracast broadcast is standard (needs LE Audio phones) |

**Recommendation: Classic A2DP for streaming**, on a dual-mode chip so that you also have BLE for a companion app,
battery service or settings. For a product that must work with *both* Android and iPhone, Classic A2DP is
mandatory today. Plan LE Audio as a later "also supports" feature on a dual-mode audio SoC (section 3, option C)
when iPhone support appears.

---

## 3. Hardware: which chip or module?

| | **A. Espressif ESP32-WROOM-32E** (recommended) | **B. Nordic nRF5340** (e.g. nRF5340 Audio DK / module) | **C. Dual-mode audio SoC** (Qualcomm QCC30xx/QCC51xx family; similar: Airoha, Realtek, Actions) |
|---|---|---|---|
| Receive A2DP (Classic) | **Yes** (BR/EDR + BLE 4.2). SBC in the stack; AAC by software decode in the newer `a2dp_sink_stream_aac` ESP-IDF example | **No** (BLE only, no BR/EDR) | **Yes** (SBC, AAC, aptX family) |
| Receive LE Audio (LC3) | **No** | **Yes** (nRF Audio apps: unicast server, broadcast sink) | Yes on the LE Audio generations (check per part; Qualcomm marks QCC5171 "not recommended for new designs") |
| SDK | ESP-IDF (free, open source, GitHub) or Arduino-ESP32 | nRF Connect SDK (free; Zephyr; LC3 codec included) | Qualcomm ADK: needs a Qualcomm account/agreement, normally through a module maker or ODM |
| External audio parts | I2S DAC + amplifier (here MAX98357A, one chip) | External codec (the Audio DK uses a Cirrus CS47L63) + amplifier | Integrated DAC; still needs a Class-D power amp for 3 W |
| Certification | Module pre-certified (FCC/CE) | Modules available pre-certified | Usually via a pre-certified module |
| Beginner friendliness | High: huge community, examples, cheap dev boards | Medium | Low (access, tools, documentation under NDA) |
| Works with iPhone + Android | **Yes** | Only LE-Audio Android phones | Yes |

**Recommendation for the prototype: A, ESP32-WROOM-32E-N4** (LCSC C701341).
- It receives A2DP from every phone, and its BLE side can serve an app or battery level, which covers your BLE preference.
- SDK: ESP-IDF v5.x; start from `examples/bluetooth/bluedroid/classic_bt/a2dp_sink` (called `a2dp_sink_stream` on
  the master branch). Its default I2S pins are **GPIO26 = BCK, GPIO27 = LRCK, GPIO25 = DATA**, and this board
  uses exactly those. For better iPhone quality try `a2dp_sink_stream_aac` (SBC + AAC software decode).
- Codec: SBC (mandatory A2DP codec) in the Bluedroid stack; AAC optional in software. No aptX/LDAC.
- External audio part: one MAX98357A (I2S input, built-in DAC, 3.2 W filterless Class-D). No codec set-up over
  I2C is needed; it plays as soon as I2S clocks arrive.
- Note: only the *original* ESP32 has Classic Bluetooth. ESP32-S3/C3/C6 do **not** do A2DP.

---

## 4. Speaker impedance and supply voltage for 3 W (the maths)

The MAX98357A is a **bridge-tied load (BTL)** amplifier: OUTP and OUTN swing in opposite directions, so the speaker
sees a peak voltage of about the full supply, Vpk ~ VDD (ignoring switch losses). For a sine wave:

    P = Vrms^2 / R = (Vpk / sqrt2)^2 / R = Vpk^2 / (2 R)  ~  VDD^2 / (2 R)

| VDD | 4 ohm (ideal) | 8 ohm (ideal) | Notes |
|---|---|---|---|
| 3.0 V (empty cell) | 1.13 W | 0.56 W | |
| 3.7 V (nominal cell) | 1.71 W | 0.86 W | datasheet 8 ohm at 3.7 V: 0.77 W (1 % THD), 0.93 W (10 %) |
| 4.2 V (full cell) | 2.21 W | 1.10 W | |
| **5.0 V (boost)** | **3.13 W** | 1.56 W | datasheet at 5 V: **4 ohm 2.5 W (1 %), 3.2 W (10 %)**; 8 ohm 1.4 W / 1.8 W |

Voltage needed for 3 W: Vpk = sqrt(2 P R).
- 4 ohm: sqrt(2 x 3 x 4) = **4.9 V**: above any Li-ion cell voltage, inside the amp's 5.5 V limit.
- 8 ohm: sqrt(2 x 3 x 8) = **6.9 V**: impossible, the MAX98357A maximum is 5.5 V.

**Honest answer:** straight from the cell, 3 W is **not reachable** at either impedance (best case 2.2 W into 4 ohm on
a freshly charged cell, falling to ~1.1 W as the cell empties). With the **4 ohm speaker + 5.0 V boost** used here
you get **2.5 W clean / 3.2 W at clipping**, flat over the whole discharge. That is the practical "3 W" of every
small commercial speaker. Gain is set to 9 dB (GAIN_SLOT open): full-scale digital = 2.1 dBV + 9 dB = 11.1 dBV =
3.6 Vrms, just enough to reach the 5 V clipping point, so the firmware volume maps to the full power range.

Battery current at full power: 3 W / (0.85 amp x 0.90 boost) = 3.9 W from the cell, 1.2 A at 3.3 V, plus ~0.15 A for
the ESP32: **~1.4 A peaks**. Use a cell rated for >= 1C at 2000 mAh. Music averages 1/8 to 1/4 of peak power.

---

## 5. Architecture

```
USB-C 5V --PTC 1.5A--+--TVS SMAJ5.0A (at connector)
 (CC1/CC2 5.1k Rd)   |
                     VBUS --+-- MCP73831 charger (500 mA) --> VBAT --[J2 cell]--DW01A + FS8205A (cell- side)
                            |                                   |
                            +-- SS34 Schottky --+               +-- AO3401A load-share FET (on when no USB)
                                                |               |
                                                +---- VSYS -----+
                                                        |
                                         POWER slide switch + AO3401A high-side switch
                                                        |
                                                     VSYS_SW (3.0-4.6 V)
                                     +------------------+-------------------+
                             TLV75733P LDO 1 A                       TPS61023 boost (EN = GPIO19)
                                  +3V3                                   +5V_AMP 4.95 V
                    ESP32-WROOM-32E (+TLV803S reset)  --I2S-->      MAX98357A  ---> 4 ohm speaker
                    buttons, blue LED, ESP-Prog header   SD_MODE (GPIO21, 634k)
```

### Power budget

| Rail | Voltage | Source | Loads | Typ. | Peak (design) |
|---|---|---|---|---|---|
| VBUS | 5.0 V | USB-C (default USB power, Rd only) | charger 500 mA + system via SS34 | 0.6 A | 1.9 A (charging + full volume; needs a >= 2 A charger, see section 12) |
| VBAT | 3.0-4.2 V | cell | system when unplugged | 0.3 A | 1.4 A |
| VSYS / VSYS_SW | 3.0-4.6 V | VBAT via Q2, or VBUS via D4 | LDO + boost | 0.3 A | 1.4 A |
| +3V3 | 3.3 V | TLV75733P (1 A) | ESP32 (A2DP ~130 mA est., 500 mA Espressif design figure), TLV803, LEDs | 0.13 A | 0.5 A |
| +5V_AMP | 4.95 V | TPS61023 (1.5 A from Li-ion) | MAX98357A | 0.1-0.2 A (music) | 0.75 A (3 W into 4 ohm) |

### Dissipation ((Vin - Vout) x I and losses)

| Part | Worst case | Dissipation | Verdict |
|---|---|---|---|
| U3 TLV75733P | on USB: (4.6 - 3.3) x 0.13 A avg / 0.5 A peak | 0.17 W avg, 0.65 W burst | OK: SOT-23-5 100.8 C/W -> +17 C avg; give pin copper |
| U1 MCP73831 | (5.0 - 3.0) x 0.5 A at start of CC phase | 1.0 W -> thermal regulation | Charges slower when hot (by design, safe). Large copper on pin 2 |
| D4 SS34 | 0.45 V x 1.5 A | 0.7 W | OK for SMA 3 A part |
| Q3 AO3401A | 1.4^2 x ~0.07 ohm (Vgs -3 V) | 0.14 W | OK |
| U6 TPS61023 | 10 % of 3.9 W | 0.35 W (U6 + L1) | OK, copper on pins |
| U7 MAX98357A | 3 W x (1/0.85 - 1) | 0.53 W | OK: TQFN EP with thermal vias |

Battery life (2000 mAh, 7.4 Wh; estimates, measure on the prototype): connected and idle ~0.5 W -> ~14 h;
normal listening ~1 W -> ~7 h; full volume ~2.5 W -> ~3 h. Switched OFF: DW01A 3 uA + divider 4.5 uA +
MCP73831 < 2 uA leakage -> years.

---

## 6. Schematic, block by block (values and why)

The schematic is drawn in nine titled blocks (`output/bt_speaker_schematic.pdf`).

**1. USB-C 5V input + protection.** J1 HRO TYPE-C-31-M-12 (16-pin, JLCPCB C165948). CC1 and CC2 each get their own
**5.1 k** pull-down (R1, R2). This is the USB-C "sink" signature, so a C-to-C charger turns 5 V on. Two separate
resistors are required: one shared resistor does not work. D+/D- are not used (the ESP32 has no USB). F1 1206L150 PTC
(1.5 A hold) limits faults. D1 SMAJ5.0A TVS at the connector clamps ESD and hot-plug spikes.

**2. Charger.** U1 MCP73831-2 (4.20 V). RPROG R3 = **2 k -> 500 mA** (IREG = 1000 / RPROG). C1, C2 4.7 uF (datasheet
minimum). STAT drives red LED D2 (on while charging, STAT low) from VBUS and green LED D3 (on when full, STAT high).

**3. Battery + protection.** J2 JST-PH 2-pin. **U2 DW01A + Q1 FS8205A** sit in the cell's negative lead (net
`GND_BAT` = cell minus; `GND` = everything else). They cut charge above 4.3 V, discharge below 2.4 V, and current
above ~3 A (150 mV across 2 x 25 mohm). R6 470 ohm + C3 100 nF filter the DW01A supply, R7 1 k on CS. If your cell
already has a protection board, this is a harmless second layer. R8/R9 470 k divide VBAT by 2 for the ESP32 ADC (IO34).

**4. Load sharing + power switch** (Microchip AN1149). With USB plugged in, VBUS feeds the system through Schottky D4
and holds P-FET Q2 off (gate = VBUS), so the charger only charges the cell and can finish properly. Unplugged, R10
pulls Q2's gate low and the cell powers the system. Q3 is the main switch: SW1 pulls its gate to GND = ON; open = R11
holds it OFF. A slide switch cannot carry 1.4 A peaks itself, so it only drives the FET gate. R12/R13 tell the ESP32
(IO35) that USB is present.

**5. 3V3 LDO + reset supervisor.** U3 TLV75733P (1 A, dropout 300 mV typ at 1 A, about 100 mV at the ESP32's current):
the ESP32 keeps running until the cell is down to ~3.3 V. U4 TLV803S (2.93 V, open drain) holds EN low while
3V3 is too low and releases it 200 ms after recovery. The Espressif checklist asks for a supervisor on
battery-powered boards.

**6. MCU.** ESP32-WROOM-32E: 22 uF + 100 nF at pin 2; EN with 10 k + 1 uF (Espressif checklist); GPIO0 10 k pull-up +
BOOT button; RESET button; 499 ohm in U0TXD (Espressif) and U0RXD. Strapping pins IO2, IO5, IO12, IO15 are left
open (internal defaults give normal boot and 3.3 V flash). J3 = ESP-Prog "PROG" pinout (1 EN, 2 VDD not connected,
3 TXD, 4 GND, 5 RXD, 6 IO0).

**7. Buttons + LED.** PLAY/PAIR (IO32), VOL+ (IO33), VOL- (IO13): 10 k pull-ups, button to GND. All three are RTC GPIOs,
so they can wake the ESP32 from deep sleep. Blue LED on IO4 with 220 ohm (~2.7 mA).

**8. 5 V boost.** U6 TPS61023, exactly TI's Li-ion-to-5 V reference: L1 1 uH (Wurth 74438357010), 10 uF in, 2 x 22 uF out,
FB 732 k / 100 k -> 0.595 x (1 + 7.32) = **4.95 V**. EN on IO19 with 100 k pull-down: the amp rail is off until the
firmware wants sound. TPS61023 fully disconnects its output in shutdown (0.1 uA).

**9. Amplifier.** U7 MAX98357AETE+ (TQFN-16). 33 ohm series resistors on BCLK/LRCLK/DIN at the ESP32 end damp edges.
SD_MODE is driven from IO21 through **634 k** (datasheet Table 6, 3.3 V logic): GPIO high = (L+R)/2 mono mix, GPIO
low = shutdown (0.6 uA). GAIN_SLOT open = 9 dB. 10 uF + 100 nF at VDD. J4 JST-XH (a different connector type from the
battery, so they cannot be swapped). **Neither speaker wire is ground.**

---

## 7. Signal path: phone to speaker

1. The phone encodes music as **SBC** (Android default, iPhone fallback) or **AAC** (iPhone preferred) and sends it
   over **Bluetooth Classic A2DP** at 2.4 GHz.
2. The ESP32 radio receives it through the module's PCB antenna. Bluedroid's A2DP sink decodes SBC (or the AAC example
   decodes AAC) into 16-bit stereo PCM at 44.1 or 48 kHz. AVRCP carries play/pause and volume both ways.
3. The firmware applies volume and sends the PCM over **I2S**: BCLK (IO26), LRCLK (IO27), DATA (IO25), through 33 ohm
   resistors.
4. The **MAX98357A** mixes left + right to mono ((L+R)/2, set by SD_MODE), converts to analog in its DAC, and its
   Class-D stage switches OUTP/OUTN at ~330 kHz from the 4.95 V rail.
5. The **speaker coil** (> 10 uH) filters the switching; the cone reproduces the music. No LC output filter is needed.

---

## 8. Pin-to-pin connection tables (reproduce in KiCad)

Every IC, connector, switch and transistor below shows each pin's net and the other pins on that net. Two-pin parts
(R, C, LED, diode) are in the net table after it and in the BOM. The same data is in `output/bt_speaker.net` (KiCad)
and `output/bt_speaker_protel.NET` (Altium / OrCAD / PADS / EasyEDA). Simplest route: open
`output/bt_speaker.kicad_pro` in KiCad 8.


**J1 - USB-C receptacle (power only)** (TYPE-C-31-M-12, `USB_C_Receptacle_HRO_TYPE-C-31-M-12`)

| Pin | Name | Net | Connects to |
|---|---|---|---|
| A1 | GND | GND | R1.2, R2.2, D1.2, U1.2, C1.2, C2.2, R3.2, D3.1 (+42 more on GND) |
| B12 | GND | GND | R1.2, R2.2, D1.2, U1.2, C1.2, C2.2, R3.2, D3.1 (+42 more on GND) |
| B1 | GND | GND | R1.2, R2.2, D1.2, U1.2, C1.2, C2.2, R3.2, D3.1 (+42 more on GND) |
| A12 | GND | GND | R1.2, R2.2, D1.2, U1.2, C1.2, C2.2, R3.2, D3.1 (+42 more on GND) |
| A4 | VBUS | VBUS_IN | F1.1, D1.1 |
| A9 | VBUS | VBUS_IN | F1.1, D1.1 |
| B4 | VBUS | VBUS_IN | F1.1, D1.1 |
| B9 | VBUS | VBUS_IN | F1.1, D1.1 |
| A5 | CC1 | USB_CC1 | R1.1 |
| B5 | CC2 | USB_CC2 | R2.1 |
| A6 | D+ | NC | no connect (NC flag) |
| B6 | D+ | NC | no connect (NC flag) |
| A7 | D- | NC | no connect (NC flag) |
| B7 | D- | NC | no connect (NC flag) |
| A8 | SBU1 | NC | no connect (NC flag) |
| B8 | SBU2 | NC | no connect (NC flag) |
| S1 | SHIELD | GND | R1.2, R2.2, D1.2, U1.2, C1.2, C2.2, R3.2, D3.1 (+42 more on GND) |

**U1 - MCP73831-2-OT** (MCP73831T-2ACI/OT, `SOT-23-5`)

| Pin | Name | Net | Connects to |
|---|---|---|---|
| 1 | STAT | CHG_STAT | D2.1, R5.1 |
| 2 | VSS | GND | J1.A1, J1.B12, J1.B1, J1.A12, J1.S1, R1.2, R2.2, D1.2 (+46 more on GND) |
| 3 | VBAT | VBAT | C2.1, J2.1, R6.1, R8.1, TP2.1, Q2.3 |
| 4 | VDD | VBUS | F1.2, TP1.1, C1.1, R4.1, D4.2, Q2.1, R10.1, R12.1 |
| 5 | PROG | CHG_PROG | R3.1 |

**J2 - BATTERY 1S** (S2B-PH-K-S, `JST_PH_S2B-PH-K_1x02_P2.00mm_Horizontal`)

| Pin | Name | Net | Connects to |
|---|---|---|---|
| 1 | BAT+ | VBAT | U1.3, C2.1, R6.1, R8.1, TP2.1, Q2.3 |
| 2 | BAT- | GND_BAT | U2.6, C3.2, Q1.2, Q1.3 |

**U2 - DW01A** (DW01A, `SOT-23-6`)

| Pin | Name | Net | Connects to |
|---|---|---|---|
| 1 | OD | PROT_OD | Q1.4 |
| 2 | CS | PROT_CS | R7.1 |
| 3 | OC | PROT_OC | Q1.5 |
| 4 | TD | NC | no connect (NC flag) |
| 5 | VCC | PROT_VCC | R6.2, C3.1 |
| 6 | GND | GND_BAT | J2.2, C3.2, Q1.2, Q1.3 |

**Q1 - FS8205A** (FS8205A, `TSSOP-8_4.4x3mm_P0.65mm`)

| Pin | Name | Net | Connects to |
|---|---|---|---|
| 1 | D | PROT_D |  |
| 8 | D | PROT_D |  |
| 2 | S1 | GND_BAT | J2.2, U2.6, C3.2 |
| 3 | S1 | GND_BAT | J2.2, U2.6, C3.2 |
| 4 | G1 | PROT_OD | U2.1 |
| 5 | G2 | PROT_OC | U2.3 |
| 6 | S2 | GND | J1.A1, J1.B12, J1.B1, J1.A12, J1.S1, R1.2, R2.2, D1.2 (+45 more on GND) |
| 7 | S2 | GND | J1.A1, J1.B12, J1.B1, J1.A12, J1.S1, R1.2, R2.2, D1.2 (+45 more on GND) |

**Q2 - AO3401A** (AO3401A, `SOT-23`)

| Pin | Name | Net | Connects to |
|---|---|---|---|
| 1 | G | VBUS | F1.2, TP1.1, U1.4, C1.1, R4.1, D4.2, R10.1, R12.1 |
| 2 | S | VSYS | D4.1, C5.1, Q3.2, R11.1, TP7.1 |
| 3 | D | VBAT | U1.3, C2.1, J2.1, R6.1, R8.1, TP2.1 |

**Q3 - AO3401A** (AO3401A, `SOT-23`)

| Pin | Name | Net | Connects to |
|---|---|---|---|
| 1 | G | PWR_G | R11.2, SW1.2 |
| 2 | S | VSYS | D4.1, Q2.2, C5.1, R11.1, TP7.1 |
| 3 | D | VSYS_SW | C6.1, TP3.1, U3.1, U3.3, C7.1, U6.3, L1.1, C13.1 |

**SW1 - POWER** (PCM12SMTR, `SW_SPDT_PCM12`)

| Pin | Name | Net | Connects to |
|---|---|---|---|
| 1 | A | GND | J1.A1, J1.B12, J1.B1, J1.A12, J1.S1, R1.2, R2.2, D1.2 (+46 more on GND) |
| 2 | C | PWR_G | Q3.1, R11.2 |
| 3 | B | NC | no connect (NC flag) |

**U3 - TLV75733PDBV** (TLV75733PDBVR, `SOT-23-5`)

| Pin | Name | Net | Connects to |
|---|---|---|---|
| 1 | VIN | VSYS_SW | Q3.3, C6.1, TP3.1, C7.1, U6.3, L1.1, C13.1 |
| 2 | GND | GND | J1.A1, J1.B12, J1.B1, J1.A12, J1.S1, R1.2, R2.2, D1.2 (+46 more on GND) |
| 3 | EN | VSYS_SW | Q3.3, C6.1, TP3.1, C7.1, U6.3, L1.1, C13.1 |
| 4 | NC | NC | no connect (NC flag) |
| 5 | VOUT | +3V3 | C8.1, U4.3, C9.1, TP4.1, U5.2, C10.1, C11.1, R14.1 (+4 more on +3V3) |

**U4 - TLV803S** (TLV803SDBZR, `SOT-23`)

| Pin | Name | Net | Connects to |
|---|---|---|---|
| 1 | GND | GND | J1.A1, J1.B12, J1.B1, J1.A12, J1.S1, R1.2, R2.2, D1.2 (+46 more on GND) |
| 2 | RESET | EN | U5.3, R14.2, C12.1, SW2.1, J3.1 |
| 3 | VDD | +3V3 | U3.5, C8.1, C9.1, TP4.1, U5.2, C10.1, C11.1, R14.1 (+4 more on +3V3) |

**U5 - ESP32-WROOM-32E** (ESP32-WROOM-32E-N4, `ESP32-WROOM-32`)

| Pin | Name | Net | Connects to |
|---|---|---|---|
| 1 | GND | GND | J1.A1, J1.B12, J1.B1, J1.A12, J1.S1, R1.2, R2.2, D1.2 (+43 more on GND) |
| 2 | 3V3 | +3V3 | U3.5, C8.1, U4.3, C9.1, TP4.1, C10.1, C11.1, R14.1 (+4 more on +3V3) |
| 3 | EN | EN | U4.2, R14.2, C12.1, SW2.1, J3.1 |
| 4 | SENSOR_VP | NC | no connect (NC flag) |
| 5 | SENSOR_VN | NC | no connect (NC flag) |
| 6 | IO34 | BAT_ADC | R8.2, R9.1, C4.1 |
| 7 | IO35 | USB_DET | R12.2, R13.1 |
| 8 | IO32 | BTN_PLAY | R18.2, SW4.1 |
| 9 | IO33 | BTN_VOLUP | R19.2, SW5.1 |
| 10 | IO25 | I2S_DIN_MCU | R27.1 |
| 11 | IO26 | I2S_BCLK_MCU | R25.1 |
| 12 | IO27 | I2S_LRCLK_MCU | R26.1 |
| 13 | IO14 | NC | no connect (NC flag) |
| 14 | IO12 | NC | no connect (NC flag) |
| 15 | GND | GND | J1.A1, J1.B12, J1.B1, J1.A12, J1.S1, R1.2, R2.2, D1.2 (+43 more on GND) |
| 16 | IO13 | BTN_VOLDN | R20.2, SW6.1 |
| 17 | NC | NC | no connect (NC flag) |
| 18 | NC | NC | no connect (NC flag) |
| 19 | NC | NC | no connect (NC flag) |
| 20 | NC | NC | no connect (NC flag) |
| 21 | NC | NC | no connect (NC flag) |
| 22 | NC | NC | no connect (NC flag) |
| 23 | IO15 | NC | no connect (NC flag) |
| 24 | IO2 | NC | no connect (NC flag) |
| 25 | IO0 | IO0 | R15.2, SW3.1, J3.6 |
| 26 | IO4 | LED_STATUS | R21.1 |
| 27 | IO16 | NC | no connect (NC flag) |
| 28 | IO17 | NC | no connect (NC flag) |
| 29 | IO5 | NC | no connect (NC flag) |
| 30 | IO18 | NC | no connect (NC flag) |
| 31 | IO19 | BOOST_EN | U6.2, R24.1 |
| 32 | NC | NC | no connect (NC flag) |
| 33 | IO21 | AMP_SD | R28.1 |
| 34 | RXD0 | ESP_RXD | R17.2 |
| 35 | TXD0 | ESP_TXD | R16.1 |
| 36 | IO22 | NC | no connect (NC flag) |
| 37 | IO23 | NC | no connect (NC flag) |
| 38 | GND | GND | J1.A1, J1.B12, J1.B1, J1.A12, J1.S1, R1.2, R2.2, D1.2 (+43 more on GND) |
| 39 | GND | GND | J1.A1, J1.B12, J1.B1, J1.A12, J1.S1, R1.2, R2.2, D1.2 (+43 more on GND) |

**J3 - PROG (ESP-Prog)** (2.54 mm 2x03 male header (generic), `PinHeader_2x03_P2.54mm_Vertical`)

| Pin | Name | Net | Connects to |
|---|---|---|---|
| 1 | ESP_EN | EN | U4.2, U5.3, R14.2, C12.1, SW2.1 |
| 2 | VDD | NC | no connect (NC flag) |
| 3 | ESP_TXD | PROG_TXD | R16.2 |
| 4 | GND | GND | J1.A1, J1.B12, J1.B1, J1.A12, J1.S1, R1.2, R2.2, D1.2 (+46 more on GND) |
| 5 | ESP_RXD | PROG_RXD | R17.1 |
| 6 | ESP_IO0 | IO0 | U5.25, R15.2, SW3.1 |

**U6 - TPS61023** (TPS61023DRLR, `SOT-563`)

| Pin | Name | Net | Connects to |
|---|---|---|---|
| 1 | FB | BOOST_FB | R22.2, R23.1 |
| 2 | EN | BOOST_EN | U5.31, R24.1 |
| 3 | VIN | VSYS_SW | Q3.3, C6.1, TP3.1, U3.1, U3.3, C7.1, L1.1, C13.1 |
| 4 | GND | GND | J1.A1, J1.B12, J1.B1, J1.A12, J1.S1, R1.2, R2.2, D1.2 (+46 more on GND) |
| 5 | SW | BOOST_SW | L1.2 |
| 6 | VOUT | +5V_AMP | C14.1, C15.1, R22.1, TP5.1, U7.7, U7.8, C16.1, C17.1 |

**U7 - MAX98357A** (MAX98357AETE+T, `TQFN-16-1EP_3x3mm_P0.5mm_EP1.23x1.23mm`)

| Pin | Name | Net | Connects to |
|---|---|---|---|
| 1 | DIN | I2S_DIN | R27.2 |
| 2 | GAIN_SLOT | NC | no connect (NC flag) |
| 3 | GND | GND | J1.A1, J1.B12, J1.B1, J1.A12, J1.S1, R1.2, R2.2, D1.2 (+43 more on GND) |
| 4 | SD_MODE | AMP_SDMODE | R28.2 |
| 5 | N.C. | NC | no connect (NC flag) |
| 6 | N.C. | NC | no connect (NC flag) |
| 7 | VDD | +5V_AMP | U6.6, C14.1, C15.1, R22.1, TP5.1, C16.1, C17.1 |
| 8 | VDD | +5V_AMP | U6.6, C14.1, C15.1, R22.1, TP5.1, C16.1, C17.1 |
| 9 | OUTP | SPK_P | J4.1 |
| 10 | OUTN | SPK_N | J4.2 |
| 11 | GND | GND | J1.A1, J1.B12, J1.B1, J1.A12, J1.S1, R1.2, R2.2, D1.2 (+43 more on GND) |
| 12 | N.C. | NC | no connect (NC flag) |
| 13 | N.C. | NC | no connect (NC flag) |
| 14 | LRCLK | I2S_LRCLK | R26.2 |
| 15 | GND | GND | J1.A1, J1.B12, J1.B1, J1.A12, J1.S1, R1.2, R2.2, D1.2 (+43 more on GND) |
| 16 | BCLK | I2S_BCLK | R25.2 |
| 17 | EP | GND | J1.A1, J1.B12, J1.B1, J1.A12, J1.S1, R1.2, R2.2, D1.2 (+43 more on GND) |

**J4 - SPEAKER 4R** (B2B-XH-A, `JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical`)

| Pin | Name | Net | Connects to |
|---|---|---|---|
| 1 | SPK+ | SPK_P | U7.9 |
| 2 | SPK- | SPK_N | U7.10 |

### Net table (every connection)

| Net | Pins (Ref.Pin) |
|---|---|
| GND | J1.A1, J1.B12, J1.B1, J1.A12, J1.S1, R1.2, R2.2, D1.2, U1.2, C1.2, C2.2, R3.2, D3.1, R7.2, Q1.6, Q1.7, R9.2, C4.2, R10.2, C5.2, SW1.1, C6.2, R13.2, U3.2, C7.2, C8.2, U4.1, C9.2, U5.1, U5.15, U5.38, U5.39, C10.2, C11.2, C12.2, SW2.2, SW3.2, J3.4, SW4.2, SW5.2, SW6.2, D5.1, U6.4, C13.2, C14.2, C15.2, R23.2, R24.2, U7.3, U7.11, U7.15, U7.17, C16.2, C17.2, TP6.1 |
| +3V3 | U3.5, C8.1, U4.3, C9.1, TP4.1, U5.2, C10.1, C11.1, R14.1, R15.1, R18.1, R19.1, R20.1 |
| +5V_AMP | U6.6, C14.1, C15.1, R22.1, TP5.1, U7.7, U7.8, C16.1, C17.1 |
| AMP_SD | U5.33, R28.1 |
| AMP_SDMODE | U7.4, R28.2 |
| BAT_ADC | R8.2, R9.1, C4.1, U5.6 |
| BOOST_EN | U5.31, U6.2, R24.1 |
| BOOST_FB | U6.1, R22.2, R23.1 |
| BOOST_SW | U6.5, L1.2 |
| BTN_PLAY | U5.8, R18.2, SW4.1 |
| BTN_VOLDN | U5.16, R20.2, SW6.1 |
| BTN_VOLUP | U5.9, R19.2, SW5.1 |
| CHG_PROG | U1.5, R3.1 |
| CHG_STAT | U1.1, D2.1, R5.1 |
| EN | U4.2, U5.3, R14.2, C12.1, SW2.1, J3.1 |
| ESP_RXD | U5.34, R17.2 |
| ESP_TXD | U5.35, R16.1 |
| GND_BAT | J2.2, U2.6, C3.2, Q1.2, Q1.3 |
| I2S_BCLK | R25.2, U7.16 |
| I2S_BCLK_MCU | U5.11, R25.1 |
| I2S_DIN | R27.2, U7.1 |
| I2S_DIN_MCU | U5.10, R27.1 |
| I2S_LRCLK | R26.2, U7.14 |
| I2S_LRCLK_MCU | U5.12, R26.1 |
| IO0 | U5.25, R15.2, SW3.1, J3.6 |
| LED_BT_A | R21.2, D5.2 |
| LED_CHG_A | R4.2, D2.2 |
| LED_FULL_A | R5.2, D3.2 |
| LED_STATUS | U5.26, R21.1 |
| PROG_RXD | R17.1, J3.5 |
| PROG_TXD | R16.2, J3.3 |
| PROT_CS | U2.2, R7.1 |
| PROT_D | Q1.1, Q1.8 |
| PROT_OC | U2.3, Q1.5 |
| PROT_OD | U2.1, Q1.4 |
| PROT_VCC | U2.5, R6.2, C3.1 |
| PWR_G | Q3.1, R11.2, SW1.2 |
| SPK_N | U7.10, J4.2 |
| SPK_P | U7.9, J4.1 |
| USB_CC1 | J1.A5, R1.1 |
| USB_CC2 | J1.B5, R2.1 |
| USB_DET | R12.2, R13.1, U5.7 |
| VBAT | U1.3, C2.1, J2.1, R6.1, R8.1, TP2.1, Q2.3 |
| VBUS | F1.2, TP1.1, U1.4, C1.1, R4.1, D4.2, Q2.1, R10.1, R12.1 |
| VBUS_IN | J1.A4, J1.A9, J1.B4, J1.B9, F1.1, D1.1 |
| VSYS | D4.1, Q2.2, C5.1, Q3.2, R11.1, TP7.1 |
| VSYS_SW | Q3.3, C6.1, TP3.1, U3.1, U3.3, C7.1, U6.3, L1.1, C13.1 |

### ESP32 GPIO map

| GPIO (pin) | Net | Use |
|---|---|---|
| IO26 (11) | I2S_BCLK_MCU | I2S bit clock -> R25 -> U7.16 |
| IO27 (12) | I2S_LRCLK_MCU | I2S word select -> R26 -> U7.14 |
| IO25 (10) | I2S_DIN_MCU | I2S data -> R27 -> U7.1 |
| IO21 (33) | AMP_SD | amp on (high, mono mix) / shutdown (low), via 634 k |
| IO19 (31) | BOOST_EN | 5 V boost enable (high) |
| IO32 (8) / IO33 (9) / IO13 (16) | BTN_PLAY / BTN_VOLUP / BTN_VOLDN | buttons, active low |
| IO4 (26) | LED_STATUS | blue LED, active high |
| IO34 (6) | BAT_ADC | VBAT / 2 (ADC1_CH6, use 11 dB attenuation) |
| IO35 (7) | USB_DET | VBUS / 2, high = USB connected |
| TXD0 (35) / RXD0 (34) | ESP_TXD / ESP_RXD | programming + log UART via J3 |
| IO0 (25), EN (3) | IO0, EN | boot strap / reset (buttons + J3) |

---

## 9. Bill of materials

Machine BOM: `output/bt_speaker_bom.csv` (grouped by value/footprint). Key parts:

| Ref | Part number | Maker | Why |
|---|---|---|---|
| U5 | ESP32-WROOM-32E-N4 (LCSC C701341) | Espressif | Dual-mode BT (A2DP sink + BLE), certified module, free SDK |
| U7 | MAX98357AETE+T | Analog Devices | I2S DAC + 3.2 W Class-D in one chip, no codec config, filterless |
| U6 | TPS61023DRLR | TI | 5 V 1.5 A from 1S, 3.7 A switch, true shutdown disconnect |
| L1 | 74438357010 (1 uH, MAPI 4030) | Wurth | TI-recommended inductor |
| U3 | TLV75733PDBVR | TI | 1 A LDO, low dropout, MLCC stable |
| U4 | TLV803SDBZR | TI | 2.93 V reset supervisor (Espressif guidance for battery boards) |
| U1 | MCP73831T-2ACI/OT | Microchip | Simple 4.2 V charger, 500 mA, status LED pin |
| U2 / Q1 | DW01A / FS8205A (LCSC C16052) | Fortune (and second sources) | Standard 1-cell protection pair |
| Q2, Q3 | AO3401A | Alpha & Omega | P-FET load sharing + power switch |
| D4 | SS34 | onsemi (generic) | Schottky VBUS -> VSYS |
| D1 | SMAJ5.0A | Littelfuse | VBUS TVS |
| F1 | 1206L150THYR | Littelfuse | 1.5 A PTC |
| J1 | TYPE-C-31-M-12 (LCSC C165948) | HRO | USB-C 16-pin, JLCPCB stock |
| J2 | S2B-PH-K-S | JST | Battery (PH 2.0 mm, side entry) |
| J4 | B2B-XH-A | JST | Speaker (XH 2.5 mm, cannot be confused with J2) |
| J3 | 2x3 2.54 mm header | generic | ESP-Prog PROG |
| SW1 | PCM12SMTR | C&K | Slide power switch (gate only) |
| SW2-SW6 | TL3342F160QG | E-Switch | Tactile buttons |
| D2/D3/D5 | 0603 red / green / blue LED | generic (KT-0603x) | Status |
| Passives | 0402/0603/0805, 1 %, X5R/X7R as listed in the BOM | generic | |
| Off-board | Dayton Audio CE48-4 (2", 4 ohm, 5 W RMS) | Dayton Audio | 4 ohm needed for 3 W (section 4) |
| Off-board | 1S Li-ion/Li-Po 3.7 V >= 2000 mAh, >= 1C, JST-PH lead | any reputable maker | Check polarity on J2 |

All MLCCs are rated at least 2x the rail voltage (10 V on 5 V rails, 16 V on the 100 nF/1 uF parts). The 22 uF
10 V X5R 0805 on +5V_AMP keeps roughly half its value at 5 V DC bias (~11 uF each, ~22 uF together), above the 4 uF
TI minimum.

---

## 10. PCB layout guidance

**Antenna (ESP32 module)** (Espressif PCB layout guide; `knowledge/esp32-module.md`):
- Put the module **at a board edge with the antenna overhanging** the board, or at least with the antenna feed at the
  edge and **no copper on any layer under the antenna** (the generated board already places it at the edge with a
  keep-out).
- Keep **>= 15 mm clearance** around the antenna in the enclosure. Keep the **speaker magnet/basket, the battery and
  any metal** away from the antenna: put them at the opposite end of the box. Never put the antenna behind the
  speaker.
- Keep the boost converter (SW node, L1), the amp outputs and the UART lines away from the antenna.
- ESP32 GND pad: full contact with the ground pour, >= 9 vias to the bottom plane.

**Amplifier** (MAX98357A datasheet, Layout and Grounding):
- U7 close to J4. **OUTP/OUTN short, wide (>= 0.8 mm) and run side by side** to the connector: 100 mohm of trace
  costs ~5 % of the power. Keep them away from the antenna and from the ADC/divider nodes. Twist the speaker leads.
- 10 uF + 100 nF right at pins 7/8 with short vias to GND. EP: solder to a GND pad with 4-5 thermal vias.
- I2S lines over unbroken ground, with ground fill around them; 33 ohm resistors next to the ESP32.

**Power** (TPS61023 section 10.1, MCP73831, AN1149):
- Boost: C13 at VIN/GND, C14/C15 at VOUT/GND, the SW-node copper (pin 5 to L1) as small as possible, solid ground
  under U6/L1. This loop is the main EMI source on the board: keep it compact and far from the antenna.
- High-current path J2 -> Q1 -> VBAT -> Q2/Q3 -> U6/L1 and the GND return: **>= 1.0 mm traces** (IPC-2221: 2 A, 1 oz,
  10 C rise = 0.78 mm minimum) or copper pours.
- **`GND_BAT` (cell minus) is not GND.** It connects only J2.2, U2.6, C3 and Q1.2/3. Do not let the GND pour touch it;
  give it its own short copper island between J2 and Q1.
- MCP73831 and TLV75733P: generous copper on the GND/VOUT pins for heat. D1 (TVS) right at J1. USB-C shield to GND.
- Test points TP1-TP7 (VBUS, VBAT, VSYS_SW, +3V3, +5V_AMP, GND, VSYS) reachable from the top.

---

## 11. Firmware starting point (ESP-IDF)

1. Install ESP-IDF v5.x and build `examples/bluetooth/bluedroid/classic_bt/a2dp_sink` (`a2dp_sink_stream` on master).
   In menuconfig choose the external I2S codec output; pins BCK = 26, LRCK = 27, DATA = 25 (the defaults).
2. Before the first audio: set **GPIO19 high** (boost on), wait ~1 ms, then **GPIO21 high** (amp on, mono mix). On
   pause or disconnect, ramp the samples to zero, then drive GPIO21 low, then GPIO19 low (avoids pops).
3. Buttons: AVRCP play/pause and volume (`avrcp_absolute_volume` example). Long-press PLAY = pairing mode.
4. Battery: read IO34 (x2) every few seconds; at < 3.4 V (under load) warn, at < 3.3 V shut the amp and sleep.
5. BLE: the same chip can advertise a GATT battery service or settings in parallel with A2DP (dual mode). Budget
   RAM, and test that streaming stays smooth with BLE active.
6. Flashing: plug USB-C for power, connect ESP-Prog to J3 (or any 3.3 V USB-UART to pins 3/4/5; then hold BOOT, tap
   RESET).

---

## 12. Self-review result and VERIFY BEFORE LAYOUT

`hwtool pins`: 10 of 10 ICs/transistors verified (4 by KiCad symbols, 6 by datasheet pin maps in
`datasheets/pinmaps/`). `hwtool review`: **0 errors, 2 warnings** (both accepted, below), 7 info.

Accepted warnings (not waived in tooling: a waiver needs a human approver):
- **S003 PROT_VCC has no >= 1 uF bulk.** The DW01A supply is a 470 ohm + 100 nF filter by datasheet design; a big cap
  would slow its detection. Correct as drawn.
- **S010 "possible split rail +5V_AMP / VBUS".** These are two deliberately separate 5 V rails (USB input vs boost
  output for the amp). Correct as drawn.
- Info items: parts not yet in the team parts library (B010/B015, for a human to approve); connectors J1 CC, J3, J4 without
  ESD (internal or low-risk: CC lines are behind 5.1 k, J3 is a service header, J4 is inside the box); test points
  not on PROT_VCC / PWR_G / VBUS_IN (internal nodes, VBUS has TP1).

Full-folder review (`hwtool review designs/bt_speaker/output`, report `reviews/bt_speaker_review.md`) adds only
layout-stage items for the *initial, unrouted* board: P006 nets not routed (expected), P007 six decoupling caps
(C2, C7, C8, C10, C15, C16) placed too far from their pins (move them during layout), P010 no mounting holes,
P031 no fiducials (add both for assembly).

### VERIFY BEFORE LAYOUT
1. **FS8205A pinout**: the Fortune pin drawing is an image. Numbering (1/8 D, 2/3 S1, 4 G1, 5 G2, 6/7 S2) is taken from a
   second-source (Hi-Sincerity 8205A) text table and search results. Check it against the PDF drawing of the exact
   vendor you buy.
2. **DW01A vendor**: many second sources; thresholds and the minimum R6 (some need >= 470 ohm) vary. Read the sheet of
   the part JLCPCB actually places. Also note KiCad's DW01A datasheet link (hmsemi) was a damaged PDF; values came
   from the DW01 datasheet.
3. **MAX98357A footprint**: KiCad `TQFN-16-1EP_3x3mm_P0.5mm_EP1.23x1.23mm` is drawn for Maxim outline 21-0136
   T1633-5; the MAX98357A is T1633+4 (same outline document, land pattern 90-0031). Compare the EP size with the
   Maxim land pattern.
4. **Battery connector polarity**: J2 pin 1 = BAT+. Hobby cells with JST-PH leads come in both polarities. A reversed
   cell destroys the board (no reverse-battery FET: the protection FETs and the charger need current both ways).
   Check with a meter before plugging in.
5. **USB VBUS capacitance and source current**: with the switch ON, ~100 uF hangs behind D4 at plug-in (USB-C asks
   <= 10 uF at attach). Fine with real chargers; not USB-IF compliant. Charging + full volume needs ~1.9 A: use a
   >= 2 A charger, or the ESP32 should limit volume while charging (USB_DET).
6. **TVS clamp vs MCP73831 7 V abs max**: SMAJ5.0A clamps ~9 V at its rated pulse current. Consider a lower-clamp
   USB TVS (e.g. ESD-rated 5 V TVS with < 7 V clamp at 1 A) if ESD testing shows charger failures.
7. **PTC 1206L150THYR**: confirm its 6 V rating and hold current at 40 C. Littelfuse/JST/C&K/E-Switch/Wurth datasheet
   links in the spec could not be fetched (sites block scripts). Open them by hand.
8. **SS34 datasheet link**: generic part from many makers; confirm Vf at 1.5 A and the package (SMA) of the chosen MPN.
9. **ESP32 current**: the 130 mA A2DP figure is an estimate; measure. If brownouts happen at full volume on a low
   cell, increase C10 or lower the shutdown threshold.
10. **iPhone LE Audio status** was checked in Dec 2026 from secondary sources only (no Apple statement). It does not
    affect this design, which uses Classic A2DP.
11. **AO3401A at low gate drive**: Q3 sees Vgs of only -3.0 V on an empty cell; confirm Rds(on) at -2.5 V in the AOS
    datasheet (about 70-85 mohm expected) and that the drop is acceptable at 1.4 A.
12. Run `hwtool verify designs/bt_speaker/output` once KiCad is installed (ERC), and have a human sign `checked_by`.

---

## 13. Sources (retrieved 2026-12-09)

- Espressif ESP32-WROOM-32E/32UE datasheet v2.1: https://www.espressif.com/sites/default/files/documentation/esp32-wroom-32e_esp32-wroom-32ue_datasheet_en.pdf (module pinout; BR/EDR + BLE)
- Espressif ESP32 hardware design guidelines (schematic checklist, PCB layout): https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32/ (EN 10 k + 1 uF, 499 ohm TXD, supervisor on battery boards, antenna at edge, 15 mm clearance)
- ESP-IDF A2DP sink example (default I2S pins 26/27/25): https://github.com/espressif/esp-idf/tree/master/examples/bluetooth/bluedroid/classic_bt/a2dp_sink_stream ; AAC variant: .../a2dp_sink_stream_aac
- ESP-Prog user guide (PROG header pinout): https://docs.espressif.com/projects/esp-dev-kits/en/latest/other/esp-prog/user_guide.html
- MAX98357A/B datasheet 19-6779 Rev 7: https://www.analog.com/media/en/technical-documentation/data-sheets/MAX98357A-MAX98357B.pdf (pinout p.15; output power p.5; SD_MODE Table 5/6; gain Table 8; layout section)
- TI TPS61023 datasheet SLVSF14B: https://www.ti.com/lit/ds/symlink/tps61023.pdf (pinout section 5; Li-ion to 5 V design section 8.2; layout section 10)
- TI TLV757P datasheet SBVS322C: https://www.ti.com/lit/ds/symlink/tlv757p.pdf (DBV pinout, dropout, caps >= 1 uF)
- TI TLV803 datasheet SBVS157E: https://www.ti.com/lit/ds/symlink/tlv803.pdf (DBZ pinout, 2.93 V S option, open drain)
- Microchip MCP73831/2 datasheet DS20001984H: https://ww1.microchip.com/downloads/en/DeviceDoc/MCP73831-Family-Data-Sheet-DS20001984H.pdf (pinout, RPROG, STAT, caps)
- Microchip AN1149 (load sharing): https://ww1.microchip.com/downloads/en/AppNotes/01149c.pdf
- DW01 datasheet (DigiKey copy): https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/7158/5272_DW01.pdf ; KiCad symbol Battery_Management:DW01A
- Fortune FS8205A datasheet Rev 1.2: https://www.ic-fortune.com/upload/Download/FS8205A-DS-12_EN.pdf ; LCSC C16052
- AOS AO3401A: https://www.aosmd.com/res/datasheets/AO3401A.pdf ; KiCad symbol Transistor_FET:AO3401A
- Nordic nRF5340 Audio DK (LC3, CS47L63 codec, Auracast): https://www.nordicsemi.com/Products/Development-hardware/nRF5340-Audio-DK ; nRF Audio apps (unicast server/client, broadcast source/sink): https://nrfconnectdocs.nordicsemi.com/ncs/latest/nrf/applications/nrf_audio/index.html
- Qualcomm QCC5171 product page (status, LE Audio family): https://www.qualcomm.com/audio/products/qualcomm-s5-series/qcc5171 ; QCC5100 series brief: https://qualcomm.com/content/dam/qcomm-martech/dm-assets/documents/Qualcomm-QCC5100-Series-Bluetooth-Audio-SoCs.pdf
- iPhone LE Audio status (secondary): Apple Developer Forums https://developer.apple.com/forums/thread/829759 ; Apple Community https://discussions.apple.com/thread/256293988 ; Jabra Elite 10 Gen 2 https://www.jabra.com/jabra-elite-10-gen2
- Android LE Audio: Google blog https://blog.google/products/android/le-audio-auracast-support ; GSMArena (Android 13 LC3, Pixel 7) https://www.gsmarena.com/new_pixel_7_series_to_support_bluetooth_le_audio_lc3_codec-news-55590.php
- Dayton Audio CE48-4 speaker: https://daytonaudio.com/product/1924/ce48-4-2-full-range-speaker-driver-5w-4-ohm
- Team knowledge written for this design: `knowledge/max98357a-amp.md`, `knowledge/li-ion-1s-charge-protect.md`,
  `knowledge/tps61023-boost.md`, `knowledge/bt-audio-sink.md`
