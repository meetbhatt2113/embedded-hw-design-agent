"""Builds designs/esp32_relay/spec.json (run from repo root, arg = output path)."""
import json
import sys

R0603 = "Resistor_SMD:R_0603_1608Metric"
R0805 = "Resistor_SMD:R_0805_2012Metric"
C0402 = "Capacitor_SMD:C_0402_1005Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
C1206 = "Capacitor_SMD:C_1206_3216Metric"
LED0603 = "LED_SMD:LED_0603_1608Metric"
SOT23 = "Package_TO_SOT_SMD:SOT-23"
TB2 = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal"
TB3 = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-3-5.08_1x03_P5.08mm_Horizontal"
TB3_MAINS = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-3-3-5.08_1x03_P5.08mm_Horizontal"

DS = {
    "esp": "https://www.espressif.com/sites/default/files/documentation/esp32-wroom-32e_esp32-wroom-32ue_datasheet_en.pdf",
    "ch340": "https://datasheet.lcsc.com/szlcsc/Jiangsu-Qin-Heng-CH340C_C84681.pdf",
    "buck": "https://www.diodes.com/assets/Datasheets/AP63200-AP63201-AP63203-AP63205.pdf",
    "ldo": "https://www.diodes.com/assets/Datasheets/AP2114.pdf",
    "rs485": "https://www.ti.com/lit/ds/symlink/thvd1410.pdf",
    "can": "https://www.ti.com/lit/ds/symlink/sn65hvd230.pdf",
    "usblc6": "https://www.st.com/resource/en/datasheet/usblc6-2.pdf",
    "ao3400": "https://www.aosmd.com/res/datasheets/AO3400A.pdf",
    "ao3401": "https://www.aosmd.com/res/datasheets/AO3401A.pdf",
    "relay": "https://www.farnell.com/datasheets/3668.pdf",
    "tpd2e2u06": "https://www.ti.com/lit/ds/symlink/tpd2e2u06.pdf",
    "ptc": "https://www.littelfuse.com/products/polyswitch-resettable-pptcs/surface-mount/1812l.aspx",
    "usbc": "https://datasheet.lcsc.com/lcsc/1811131825_Korean-Hroparts-Elec-TYPE-C-31-M-12_C165948.pdf",
    "sm712": "https://www.littelfuse.com/products/tvs-diodes/surface-mount/sm712.aspx",
    "nup2105": "https://www.onsemi.com/pdf/datasheet/nup2105l-d.pdf",
    "dmg2305": "https://www.diodes.com/assets/Datasheets/DMG2305UX.pdf",
    "esd5z": "https://www.onsemi.com/pdf/datasheet/esd5z2.5t1-d.pdf",
    "mmbt3904": "https://www.onsemi.com/pdf/datasheet/mmbt3904lt1-d.pdf",
}

comps = []


def add(**kw):
    comps.append(kw)


LCSC_R0603 = {"10k": "C25804", "100k": "C25803", "1k": "C21190", "5.1k": "C23186", "4.7k": "C23162",
             "1.5k": "C22843", "100R": "C22775", "0R": "C21189", "390R": "C23151"}


def R(ref, val, a, b, desc="", fp=R0603, **kw):
    if fp == R0603 and val in LCSC_R0603:
        kw.setdefault("lcsc", LCSC_R0603[val])
    size = "0603" if fp == R0603 else "0805"
    kw.setdefault("mpn", f"{val} 1% {size} thick film (generic)")
    add(ref=ref, value=val, footprint=fp, description=(desc + f"; 1% {size}").lstrip("; "), nets=[a, b], **kw)


LCSC_C = {("100nF 50V X7R", C0603): "C14663", ("100nF 16V X7R", C0402): "C1525",
          ("4.7nF 50V X7R", C0603): "C53987", ("10uF 25V X7R", C1206): "C13585"}


def C(ref, val, a, b="GND", desc="", fp=C0603, **kw):
    if (val, fp) in LCSC_C:
        kw.setdefault("lcsc", LCSC_C[(val, fp)])
    kw.setdefault("mpn", f"{val} {fp.split(':')[1].split('_')[1]} MLCC (generic)")
    add(ref=ref, value=val, footprint=fp, description=desc, nets=[a, b], **kw)


def P(num, name, net, typ="passive"):
    return {"num": str(num), "name": name, "net": net, "type": typ}


# ---------------------------------------------------------------- 12 V input
add(ref="J1", value="12V DC IN", footprint=TB2, mpn="1715721", manufacturer="Phoenix Contact",
    description="12 V DC input, pin1 +12V, pin2 GND",
    pins=[P(1, "+12V", "+12V_IN"), P(2, "GND", "GND")])
add(ref="F1", value="Fuse 2A slow", footprint="Fuse:Fuse_Littelfuse-NANO2-451_453", mpn="0452002.MRL",
    manufacturer="Littelfuse", description="12 V input fuse, 2 A time-lag (NANO2 452), 125 V; rides through ~130 uF inrush",
    nets=["+12V_IN", "+12V_F"])
add(ref="D1", value="SMBJ15CA", footprint="Diode_SMD:D_SMB", mpn="SMBJ15CA",
    description="Bidirectional TVS on 12 V input (15 V standoff, ~24 V clamp), protects vs surge in both polarities",
    pins=[P(1, "A1", "+12V_F"), P(2, "A2", "GND")])
add(ref="Q1", value="AO3401A", footprint=SOT23, mpn="AO3401A", manufacturer="Alpha & Omega", lcsc="C15127",
    datasheet=DS["ao3401"], description="Reverse-polarity P-MOSFET ideal diode (-30 V, 4 A)",
    pins=[P(1, "G", "RP_GATE"), P(2, "S", "+12V"), P(3, "D", "+12V_F")])
R("R1", "100k", "RP_GATE", "GND", "Q1 gate pull-down (turns PMOS on)")
add(ref="D2", value="BZT52C10", footprint="Diode_SMD:D_SOD-123", mpn="BZT52C10",
    description="Q1 gate clamp 10 V (AO3401A VGS max +/-12 V)",
    pins=[P(1, "K", "+12V"), P(2, "A", "RP_GATE")])
add(ref="C1", value="100uF 35V", footprint="Capacitor_SMD:CP_Elec_8x10.5", mpn="EEE-FK1V101P",
    manufacturer="Panasonic", description="12 V bulk electrolytic, 35 V (TVS clamps ~24 V), 8x10.2 mm", pins=[P(1, "+", "+12V"), P(2, "-", "GND")])
C("C2", "100nF 50V X7R", "+12V", desc="12 V HF decoupling")

# ---------------------------------------------------------------- 12 V -> 5 V buck
add(ref="U1", value="AP63205WU-7", footprint="Package_TO_SOT_SMD:SOT-23-6", mpn="AP63205WU-7",
    manufacturer="Diodes Inc", datasheet=DS["buck"],
    description="Sync buck 3.8-32 V in, fixed 5 V / 2 A, 1.1 MHz (pins per DS41326 table: 1 FB 2 EN 3 VIN 4 GND 5 SW 6 BST)",
    pins=[P(1, "FB", "+5V_BUCK", "input"), P(2, "EN", "+12V", "input"), P(3, "VIN", "+12V", "power_in"),
          P(4, "GND", "GND", "power_in"), P(5, "SW", "BUCK_SW", "power_out"), P(6, "BST", "BUCK_BST", "passive")])
C("C3", "10uF 25V X7R", "+12V", desc="Buck input cap (datasheet C1)", fp=C1206)
C("C4", "10uF 25V X7R", "+12V", desc="Buck input cap #2 (DC-bias derating at 12 V)", fp=C1206)
C("C5", "100nF 50V X7R", "BUCK_BST", "BUCK_SW", desc="Bootstrap cap BST-SW (datasheet C3)")
add(ref="L1", value="4.7uH", footprint="Inductor_SMD:L_Sunlord_SWPA5040S", mpn="SWPA5040S4R7MT", manufacturer="Sunlord",
    description="Buck inductor 4.7 uH (datasheet Table 3), shielded 5x5x4 mm, Isat >= 2 A", nets=["BUCK_SW", "+5V_BUCK"])
C("C6", "22uF 10V X5R", "+5V_BUCK", desc="Buck output cap (datasheet 2x22uF)", fp=C1206)
C("C7", "22uF 10V X5R", "+5V_BUCK", desc="Buck output cap #2", fp=C1206)
add(ref="D3", value="SS34", footprint="Diode_SMD:D_SMA", mpn="SS34", lcsc="C8678",
    description="5 V OR-ing Schottky, buck path (3 A)", pins=[P(1, "K", "+5V"), P(2, "A", "+5V_BUCK")])

# ---------------------------------------------------------------- USB-C
usb_pins = [P("A1", "GND", "GND"), P("A4", "VBUS", "VBUS"), P("A5", "CC1", "USB_CC1"), P("A6", "DP1", "USB_DP"),
            P("A7", "DN1", "USB_DN"), P("A8", "SBU1", "NC"), P("A9", "VBUS", "VBUS"), P("A12", "GND", "GND"),
            P("B1", "GND", "GND"), P("B4", "VBUS", "VBUS"), P("B5", "CC2", "USB_CC2"), P("B6", "DP2", "USB_DP"),
            P("B7", "DN2", "USB_DN"), P("B8", "SBU2", "NC"), P("B9", "VBUS", "VBUS"), P("B12", "GND", "GND"),
            P("S1", "SHIELD", "GND")]
add(ref="J2", value="USB_C_Receptacle_USB2.0_16P", footprint="Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
    mpn="TYPE-C-31-M-12", manufacturer="HRO (Korean Hroparts)", lcsc="C165948", datasheet=DS["usbc"],
    description="USB-C sink: programming/debug + bench 5 V", pins=usb_pins)
R("R2", "5.1k", "USB_CC1", "GND", "CC1 Rd (sink), 1%")
R("R3", "5.1k", "USB_CC2", "GND", "CC2 Rd (sink), 1%")
add(ref="D18", value="ESD5Z5.0T1G", footprint="Diode_SMD:D_SOD-523", mpn="ESD5Z5.0T1G", manufacturer="onsemi",
    datasheet=DS["esd5z"], description="CC1 ESD (5 V VRWM)", pins=[P(1, "K", "USB_CC1"), P(2, "A", "GND")])
add(ref="D19", value="ESD5Z5.0T1G", footprint="Diode_SMD:D_SOD-523", mpn="ESD5Z5.0T1G", manufacturer="onsemi",
    datasheet=DS["esd5z"], description="CC2 ESD (5 V VRWM)", pins=[P(1, "K", "USB_CC2"), P(2, "A", "GND")])
R("R38", "100k", "VBUS", "GND", "VBUS bleeder: discharges VBUS/D4/connector leakage so VBUS reads ~0 V when unplugged (vSafe0V for C sources)")
add(ref="D4", value="SMAJ5.0A", footprint="Diode_SMD:D_SMA", mpn="SMAJ5.0A", description="VBUS TVS",
    pins=[P(1, "K", "VBUS"), P(2, "A", "GND")])
add(ref="U2", value="TPD2E2U06", footprint="Package_TO_SOT_SMD:SOT-553", mpn="TPD2E2U06DRLR",
    manufacturer="Texas Instruments", datasheet=DS["tpd2e2u06"],
    description="USB D+/D- ESD, 2 ch, 1.5 pF, no VBUS pin (no back-feed path into VBUS). DRL: 1 NC 2 NC 3 IO1 4 GND 5 IO2",
    pins=[P(1, "NC", "NC"), P(2, "NC", "NC"), P(3, "IO1", "USB_DP"), P(4, "GND", "GND"), P(5, "IO2", "USB_DN")])
add(ref="F2", value="PTC 1.1A", footprint="Fuse:Fuse_1812_4532Metric", mpn="1812L110PR", manufacturer="Littelfuse",
    lcsc="C163516", datasheet=DS["ptc"], description="USB VBUS resettable fuse, 1.1 A hold / 2.2 A trip, 6-8 V, R1max 0.21 ohm",
    nets=["VBUS", "+5V_USB"])
add(ref="Q8", value="DMG2305UX", footprint=SOT23, mpn="DMG2305UX-7", manufacturer="Diodes Inc", datasheet=DS["dmg2305"],
    description="USB-path ideal diode (P-FET, -20 V, VGS +/-8 V): on when the buck is off; body diode USB->+5V blocks back-feed",
    pins=[P(1, "G", "+5V_BUCK"), P(2, "S", "+5V"), P(3, "D", "+5V_USB")])
R("R39", "10k", "+5V_BUCK", "GND", "Bleeder: pulls Q8 gate low when the buck is off")
C("C8", "10uF 16V X7R", "+5V", desc="+5V OR node bulk / LDO input (AP2114 needs >=4.7uF effective)", fp=C1206)

# ---------------------------------------------------------------- 3.3 V LDO
add(ref="U3", value="AP2114H-3.3", footprint="Package_TO_SOT_SMD:SOT-223-3_TabPin2", mpn="AP2114H-3.3TRG1",
    manufacturer="Diodes Inc", datasheet=DS["ldo"],
    description="1 A LDO, MLCC-stable (4.7 uF), SOT-223 (H pkg: 1 GND, 2 VOUT/tab, 3 VIN)",
    pins=[P(1, "GND", "GND", "power_in"), P(2, "VOUT", "+3V3", "power_out"), P(3, "VIN", "+5V", "power_in")])
C("C9", "10uF 16V X5R", "+3V3", desc="LDO output cap", fp=C0805)

# ---------------------------------------------------------------- ESP32
esp_map = {
    1: ("GND", "GND", "power_in"), 2: ("3V3", "+3V3", "power_in"), 3: ("EN", "EN", "input"),
    4: ("SENSOR_VP", "NC", "input"), 5: ("SENSOR_VN", "NC", "input"), 6: ("IO34", "NC", "input"),
    7: ("IO35", "NC", "input"), 8: ("IO32", "CAN_TX", "bidirectional"), 9: ("IO33", "CAN_RX", "bidirectional"),
    10: ("IO25", "RLY2_CTRL", "bidirectional"), 11: ("IO26", "RLY3_CTRL", "bidirectional"),
    12: ("IO27", "RLY4_CTRL", "bidirectional"), 13: ("IO14", "IO14", "bidirectional"),
    14: ("IO12", "NC", "bidirectional"), 15: ("GND", "GND", "power_in"), 16: ("IO13", "IO13", "bidirectional"),
    17: ("NC", "NC", "passive"), 18: ("NC", "NC", "passive"), 19: ("NC", "NC", "passive"),
    20: ("NC", "NC", "passive"), 21: ("NC", "NC", "passive"), 22: ("NC", "NC", "passive"),
    23: ("IO15", "NC", "bidirectional"), 24: ("IO2", "NC", "bidirectional"), 25: ("IO0", "IO0", "bidirectional"),
    26: ("IO4", "STATUS_LED", "bidirectional"), 27: ("IO16", "NC", "bidirectional"),
    28: ("IO17", "RLY1_CTRL", "bidirectional"), 29: ("IO5", "NC", "bidirectional"),
    30: ("IO18", "RS485_TX", "bidirectional"), 31: ("IO19", "RS485_RX", "bidirectional"),
    32: ("NC", "NC", "passive"), 33: ("IO21", "IO21", "bidirectional"), 34: ("RXD0", "ESP_RXD", "input"),
    35: ("TXD0", "ESP_TXD", "output"), 36: ("IO22", "IO22", "bidirectional"),
    37: ("IO23", "RS485_DE", "bidirectional"), 38: ("GND", "GND", "power_in"), 39: ("GND", "GND", "power_in"),
}
add(ref="U4", value="ESP32-WROOM-32E", footprint="RF_Module:ESP32-WROOM-32", mpn="ESP32-WROOM-32E-N4", lcsc="C701341",
    manufacturer="Espressif", datasheet=DS["esp"],
    description="Wi-Fi/BT module, 4 MB flash, no PSRAM (IO16 free on -N4; pin 39 = EPAD GND)",
    pins=[P(n, *esp_map[n]) for n in sorted(esp_map)])
C("C10", "22uF 10V X5R", "+3V3", desc="ESP32 bulk at module 3V3 pin (Espressif ref: 22uF + 0.1uF)", fp=C0805)
C("C11", "100nF 16V X7R", "+3V3", desc="ESP32 3V3 decoupling at pin 2", fp=C0402)
R("R4", "10k", "+3V3", "EN", "EN pull-up")
C("C12", "1uF 16V X7R", "EN", desc="EN RC delay (10k/1uF)")
add(ref="SW1", value="EN/RESET", footprint="Button_Switch_SMD:SW_SPST_TL3342", mpn="TL3342F160QG", manufacturer="E-Switch",
    description="Tactile switch 4.2x3.2 mm, 50 mA 12 V", nets=["EN", "GND"])
R("R5", "10k", "+3V3", "IO0", "IO0 strap pull-up (normal boot)")
add(ref="SW2", value="BOOT", footprint="Button_Switch_SMD:SW_SPST_TL3342", mpn="TL3342F160QG", manufacturer="E-Switch",
    description="Tactile switch 4.2x3.2 mm, 50 mA 12 V", nets=["IO0", "GND"])
R("R6", "1k", "STATUS_LED", "LED_STAT_A", "Status LED series R (~1.3 mA)")
add(ref="D6", value="LED green", footprint=LED0603, mpn="KT-0603G", lcsc="C72043", description="Status LED on IO4, green 0603",
    pins=[P(1, "K", "GND"), P(2, "A", "LED_STAT_A")])
R("R7", "1.5k", "+3V3", "LED_PWR_A", "Power LED series R (~0.8 mA, green Vf ~2.1 V)")
add(ref="D7", value="LED green", footprint=LED0603, mpn="KT-0603G", lcsc="C72043", description="3V3 power LED, green 0603",
    pins=[P(1, "K", "GND"), P(2, "A", "LED_PWR_A")])

# ---------------------------------------------------------------- USB-UART + auto-program
add(ref="U5", value="CH340C", footprint="Package_SO:SOIC-16_3.9x9.9mm_P1.27mm", mpn="CH340C", lcsc="C84681",
    manufacturer="WCH", datasheet=DS["ch340"],
    description="USB-UART, internal oscillator; 3.3 V mode (V3 tied to VCC) so TXD is 3.3 V for ESP32",
    pins=[P(1, "GND", "GND", "power_in"), P(2, "TXD", "ESP_RXD", "output"), P(3, "RXD", "ESP_TXD", "input"),
          P(4, "V3", "+3V3", "power_in"), P(5, "UD+", "USB_DP", "bidirectional"),
          P(6, "UD-", "USB_DN", "bidirectional"), P(7, "NC", "NC"), P(8, "NC", "NC"),
          P(9, "~CTS", "NC", "input"), P(10, "~DSR", "NC", "input"), P(11, "~RI", "NC", "input"),
          P(12, "~DCD", "NC", "input"), P(13, "~DTR", "DTR", "output"), P(14, "~RTS", "RTS", "output"),
          P(15, "R232", "GND", "input"), P(16, "VCC", "+3V3", "power_in")])
C("C13", "100nF 16V X7R", "+3V3", desc="CH340C VCC/V3 decoupling", fp=C0402)
R("R8", "10k", "DTR", "Q2_B", "Auto-program: Q2 base R")
R("R9", "10k", "RTS", "Q3_B", "Auto-program: Q3 base R")
add(ref="Q2", value="MMBT3904", footprint=SOT23, mpn="MMBT3904LT1G", manufacturer="onsemi", lcsc="C20526",
    datasheet=DS["mmbt3904"], description="Auto-program NPN: DTR->EN",
    pins=[P(1, "B", "Q2_B"), P(2, "E", "RTS"), P(3, "C", "EN")])
add(ref="Q3", value="MMBT3904", footprint=SOT23, mpn="MMBT3904LT1G", manufacturer="onsemi", lcsc="C20526",
    datasheet=DS["mmbt3904"], description="Auto-program NPN: RTS->IO0",
    pins=[P(1, "B", "Q3_B"), P(2, "E", "DTR"), P(3, "C", "IO0")])

# ---------------------------------------------------------------- relays x4
gpio = {1: "IO17", 2: "IO25", 3: "IO26", 4: "IO27"}
for n in range(1, 5):
    base = 10 + (n - 1) * 3  # R10.. ; three resistors per channel
    ctrl, g, drv, la = f"RLY{n}_CTRL", f"RLY{n}_G", f"RLY{n}_DRV", f"RLY{n}_LED_A"
    R(f"R{base}", "100R", ctrl, g, f"Relay {n} gate series R ({gpio[n]})")
    R(f"R{base + 1}", "100k", g, "GND", f"Relay {n} gate pull-down (off during boot)")
    add(ref=f"Q{3 + n}", value="AO3400A", footprint=SOT23, mpn="AO3400A", manufacturer="Alpha & Omega", lcsc="C20917",
        datasheet=DS["ao3400"], description=f"Relay {n} low-side driver (30 V, logic level)",
        pins=[P(1, "G", g), P(2, "S", "GND"), P(3, "D", drv)])
    add(ref=f"K{n}", value="Finder 40.61 12VDC", footprint="Relay_THT:Relay_SPDT_Finder_40.61",
        mpn="40.61.9.012.4000", manufacturer="Finder", datasheet=DS["relay"],
        description=f"Relay {n}: SPDT 16 A 250 VAC, AgSnO2 contacts, 12 V standard DC coil 220 ohm (55 mA, 0.65 W, "
                    f"pull-in 8.8 V), reinforced coil-contact "
                    f"insulation 6 kV / 8 mm; contact pins doubled (11+21, 12+22, 14+24) for >10 A",
        pins=[P("11", "COM", f"RLY{n}_COM"), P("21", "COM", f"RLY{n}_COM"), P("12", "NC", f"RLY{n}_NC"),
              P("22", "NC", f"RLY{n}_NC"), P("14", "NO", f"RLY{n}_NO"), P("24", "NO", f"RLY{n}_NO"),
              P("A1", "COIL+", "+12V"), P("A2", "COIL-", drv)])
    add(ref=f"D{7 + n}", value="1N4148W", footprint="Diode_SMD:D_SOD-123", mpn="1N4148W", lcsc="C81598",
        description=f"Relay {n} coil flyback diode", pins=[P(1, "K", "+12V"), P(2, "A", drv)])
    R(f"R{base + 2}", "4.7k", "+12V", la, f"Relay {n} LED series R (~2 mA from 12 V)")
    add(ref=f"D{11 + n}", value="LED red", footprint=LED0603, mpn="KT-0603R", lcsc="C2286",
        description=f"Relay {n} ON indicator, red 0603",
        pins=[P(1, "K", drv), P(2, "A", la)])
    add(ref=f"J{2 + n}", value=f"RELAY{n} COM/NO/NC", footprint=TB3_MAINS, mpn="1711039", manufacturer="Phoenix Contact",
        description=f"Relay {n} contacts - MAINS 230/120 VAC. MKDS 3/3-5,08: 400 V / 24 A (IEC), 2.5 mm2 wire",
        pins=[P(1, "COM", f"RLY{n}_COM"), P(2, "NO", f"RLY{n}_NO"), P(3, "NC", f"RLY{n}_NC")])
C("C14", "10uF 25V X7R", "+12V", desc="Relay coil rail local bulk", fp=C1206)

# ---------------------------------------------------------------- RS485
add(ref="U6", value="THVD1410DR", footprint="Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", mpn="THVD1410DR",
    manufacturer="Texas Instruments", datasheet=DS["rs485"],
    description="3-5.5 V half-duplex RS485, 500 kbps slew-limited (EMI), open/short/idle-bus fail-safe, +/-18 kV IEC ESD (D pkg pins 1 R 2 /RE 3 DE 4 D 5 GND 6 A 7 B 8 VCC)",
    pins=[P(1, "RO", "RS485_RX", "output"), P(2, "~RE", "RS485_DE", "input"), P(3, "DE", "RS485_DE", "input"),
          P(4, "DI", "RS485_TX", "input"), P(5, "GND", "GND", "power_in"), P(6, "A", "RS485_A", "bidirectional"),
          P(7, "B", "RS485_B", "bidirectional"), P(8, "VCC", "+3V3", "power_in")])
C("C15", "100nF 16V X7R", "+3V3", desc="THVD1410 decoupling", fp=C0402)
R("R22", "10k", "RS485_DE", "GND", "DE/~RE pull-down: driver off, receiver on during boot")
R("R23", "10k", "+3V3", "RS485_RX", "RO pull-up (RO is Hi-Z while transmitting)")
R("R24", "390R", "+3V3", "RS485_A", "Optional bias A to 3V3 (DNP: THVD1410 is true fail-safe; fit for legacy nodes)", dnp=True)
R("R25", "390R", "RS485_B", "GND", "Optional bias B to GND (DNP: THVD1410 is true fail-safe; fit for legacy nodes)", dnp=True)
R("R26", "10R", "RS485_A", "RS485_A_BUS", "A series R (surge current limit into transceiver)", fp=R0805)
R("R27", "10R", "RS485_B", "RS485_B_BUS", "B series R", fp=R0805)
add(ref="D16", value="SM712", footprint=SOT23, mpn="SM712-02HTG", manufacturer="Littelfuse", datasheet=DS["sm712"],
    description="RS485 asymmetric TVS (-7/+12 V)",
    pins=[P(1, "IO1", "RS485_A_BUS"), P(2, "IO2", "RS485_B_BUS"), P(3, "COM", "GND")])
add(ref="JP1", value="RS485 TERM", footprint="Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
    mpn="2.54 mm 1x02 male header + shunt (generic)", description="Fit jumper to enable 120 ohm termination (end-of-line node only)",
    pins=[P(1, "1", "RS485_A_BUS"), P(2, "2", "RS485_TERM")])
R("R28", "120R", "RS485_TERM", "RS485_B_BUS", "RS485 termination 120 ohm, 0805 0.125 W (90 mW max)", fp=R0805)
add(ref="J7", value="RS485 A/B/GND", footprint=TB3, mpn="1715734", manufacturer="Phoenix Contact",
    description="RS485 bus terminal", pins=[P(1, "A", "RS485_A_BUS"), P(2, "B", "RS485_B_BUS"), P(3, "GND", "GND")])

# ---------------------------------------------------------------- CAN (TWAI)
add(ref="U7", value="SN65HVD230DR", footprint="Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", mpn="SN65HVD230DR", lcsc="C12084",
    manufacturer="Texas Instruments", datasheet=DS["can"], description="3.3 V CAN transceiver, up to 1 Mbps",
    pins=[P(1, "D", "CAN_TX", "input"), P(2, "GND", "GND", "power_in"), P(3, "VCC", "+3V3", "power_in"),
          P(4, "R", "CAN_RX", "output"), P(5, "Vref", "NC", "output"), P(6, "CANL", "CANL", "bidirectional"),
          P(7, "CANH", "CANH", "bidirectional"), P(8, "Rs", "CAN_RS", "input")])
C("C16", "100nF 16V X7R", "+3V3", desc="SN65HVD230 decoupling", fp=C0402)
R("R29", "0R", "CAN_RS", "GND", "Rs strong pull-down = high-speed mode (fit 10k-100k for slope control)")
add(ref="L2", value="1812CAN-513", footprint="Inductor_SMD:L_CommonModeChoke_Coilcraft_1812CAN", mpn="1812CAN-513NRC",
    manufacturer="Coilcraft", dnp=True,
    description="Optional CAN common-mode choke 51 uH, 300 mA (DNP; R30/R31 0R bypass fitted). Windings 1->2 (CANH), 4->3 (CANL): pads 1/4 at one end, 2/3 at the other",
    pins=[P(1, "1", "CANH"), P(2, "2", "CANH_BUS"), P(3, "3", "CANL_BUS"), P(4, "4", "CANL")])
R("R30", "0R", "CANH", "CANH_BUS", "CMC bypass CANH (remove if L2 fitted)")
R("R31", "0R", "CANL", "CANL_BUS", "CMC bypass CANL (remove if L2 fitted)")
add(ref="D17", value="NUP2105L", footprint=SOT23, mpn="NUP2105LT1G", manufacturer="onsemi",
    datasheet=DS["nup2105"], description="CAN bus ESD protection, 24 V VRWM, 30 pF (pins 1/2 lines, 3 common)",
    pins=[P(1, "K1", "CANH_BUS"), P(2, "K2", "CANL_BUS"), P(3, "A", "GND")])
add(ref="JP2", value="CAN TERM", footprint="Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
    mpn="2.54 mm 1x02 male header + shunt (generic)", description="Fit jumper to enable split termination (end-of-line node only)",
    pins=[P(1, "1", "CANH_BUS"), P(2, "2", "CAN_TERM_H")])
R("R32", "60.4R", "CAN_TERM_H", "CAN_SPLIT", "CAN split termination (1%)", fp=R0805)
R("R33", "60.4R", "CAN_SPLIT", "CANL_BUS", "CAN split termination (1%)", fp=R0805)
C("C17", "4.7nF 50V X7R", "CAN_SPLIT", desc="Split-termination midpoint cap")
add(ref="J8", value="CAN H/L/GND", footprint=TB3, mpn="1715734", manufacturer="Phoenix Contact",
    description="CAN bus terminal", pins=[P(1, "CANH", "CANH_BUS"), P(2, "CANL", "CANL_BUS"), P(3, "GND", "GND")])

# ---------------------------------------------------------------- expansion + test points
R("R34", "100R", "IO21", "EXP_IO21", "Expansion series R")
R("R35", "100R", "IO22", "EXP_IO22", "Expansion series R")
R("R36", "100R", "IO13", "EXP_IO13", "Expansion series R")
R("R37", "100R", "IO14", "EXP_IO14", "Expansion series R (IO14 outputs PWM at boot)")
add(ref="J9", value="EXPANSION", footprint="Connector_PinHeader_2.54mm:PinHeader_1x06_P2.54mm_Vertical",
    mpn="2.54 mm 1x06 male header (generic)",
    description="GPIO expansion (IO21/IO22 usable as I2C - add pull-ups off-board)",
    pins={"1": "+3V3", "2": "GND", "3": "EXP_IO21", "4": "EXP_IO22", "5": "EXP_IO13", "6": "EXP_IO14"})
for i in range(1, 5):
    add(ref=f"H{i}", value="MountingHole M3", footprint="MountingHole:MountingHole_3.2mm_M3", mpn="M3 NPTH (no part)",
        description="Non-plated M3 hole, no net: place >= 8 mm from mains copper; use nylon/insulated hardware near the mains strip")
for i, net in enumerate(["+12V", "+5V", "+3V3", "GND", "+5V_BUCK"], start=1):
    add(ref=f"TP{i}", value="TestPoint", footprint="TestPoint:TestPoint_Pad_D1.5mm", mpn="PCB pad (no part)", pins={"1": net})

spec = {
    "project": "esp32_relay",
    "title": "ESP32 4-relay (mains) controller, 12 V input, USB-C programming, RS485 + CAN",
    "rev": "A",
    "fab": "jlcpcb_2layer",
    "notes": "12V terminal -> fuse -> TVS -> PMOS reverse protection -> +12V (relay coils) -> AP63205 buck -> "
             "+5V_BUCK; USB-C VBUS -> PTC -> +5V_USB; OR-ed into +5V by SS34 (buck) and DMG2305UX ideal diode (USB) -> AP2114H-3.3 -> +3V3. "
             "ESP32-WROOM-32E, CH340C + DTR/RTS auto-program, 4x Finder 40.61 reinforced mains relays on AO3400A, THVD1410 RS485, "
             "SN65HVD230 CAN (TWAI).",
    "components": comps,
}
for c in comps:
    if not c.get("description"):
        c.pop("description", None)
with open(sys.argv[1], "w", encoding="utf-8") as f:
    json.dump(spec, f, indent=1)
print(len(comps), "components")
