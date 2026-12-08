"""Builds designs/esp32_led_relay/spec.json. Run: python designs/esp32_led_relay/make_spec.py designs/esp32_led_relay/spec.json"""
import json
import sys

R0603 = "Resistor_SMD:R_0603_1608Metric"
C0402 = "Capacitor_SMD:C_0402_1005Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
C1206 = "Capacitor_SMD:C_1206_3216Metric"
LED0603 = "LED_SMD:LED_0603_1608Metric"
SOT23 = "Package_TO_SOT_SMD:SOT-23"
TB2 = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal"
TB3 = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-3-5.08_1x03_P5.08mm_Horizontal"
TB3_MAINS = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-3-3-5.08_1x03_P5.08mm_Horizontal"
SW = "Button_Switch_SMD:SW_SPST_TL3342"

DS = {
    "esp": "https://www.espressif.com/sites/default/files/documentation/esp32-wroom-32e_esp32-wroom-32ue_datasheet_en.pdf",
    "ams": "http://www.advanced-monolithic.com/pdf/ds1117.pdf",
    "relay": "https://www.songlerelay.com/Public/Uploads/20161104/581c81ac16e36.pdf",
    "bc547": "https://www.onsemi.com/pdf/datasheet/bc546-d.pdf",
    "1n4007": "https://www.vishay.com/docs/88503/1n4001.pdf",
    "ao3401": "https://www.aosmd.com/res/datasheets/AO3401A.pdf",
    "esd5z": "https://www.onsemi.com/pdf/datasheet/esd5z2.5t1-d.pdf",
    "smaj": "https://www.littelfuse.com/assetdocs/littelfuse-tvs-diode-smaj-datasheet",
    "ptc": "https://www.littelfuse.com/assetdocs/littelfuse-ptc-1206l-datasheet",
    "jack": "https://www.cuidevices.com/product/resource/pj-102ah.pdf",
}
comps = []


def add(**kw):
    comps.append(kw)


def P(num, name, net, typ="passive"):
    return {"num": str(num), "name": name, "net": net, "type": typ}


def R(ref, val, a, b, desc, block, **kw):
    add(ref=ref, value=val, footprint=R0603, mpn=f"{val} 1% 0603 thick film (generic)", description=desc,
        nets=[a, b], block=block, **kw)


def C(ref, val, a, b, desc, block, fp=C0603, **kw):
    add(ref=ref, value=val, footprint=fp, mpn=f"{val} MLCC (generic)", description=desc, nets=[a, b], block=block, **kw)


# 1 ------------------------------------------------------------- Power stage
B = "1 Power Stage - 5V In, Reverse Protection, 3V3 LDO"
add(ref="J1", value="DC 5V jack", footprint="Connector_BarrelJack:BarrelJack_CUI_PJ-102AH_Horizontal", mpn="PJ-102AH",
    manufacturer="CUI Devices", datasheet=DS["jack"], block=B,
    description="5 V DC input, 2.1 mm centre-positive (1 = centre +, 2 = sleeve GND, 3 = switch)",
    pins=[P(1, "+", "DC_JACK"), P(2, "-", "GND"), P(3, "SW", "NC")])
add(ref="F1", value="PTC 1.1A", footprint="Fuse:Fuse_1206_3216Metric", mpn="1206L110THYR", manufacturer="Littelfuse",
    datasheet=DS["ptc"], block=B, description="Resettable fuse 1.1 A hold, 6 V", nets=["DC_JACK", "DC_FUSED"])
add(ref="D1", value="SMAJ5.0A", footprint="Diode_SMD:D_SMA", mpn="SMAJ5.0A", datasheet=DS["smaj"], block=B,
    description="5 V input TVS (unidirectional; also clamps a reversed supply after F1)",
    pins=[P(1, "K", "DC_FUSED"), P(2, "A", "GND")])
add(ref="Q1", value="AO3401A", footprint=SOT23, mpn="AO3401A", manufacturer="Alpha & Omega", lcsc="C15127",
    datasheet=DS["ao3401"], block=B,
    description="Reverse-polarity P-MOSFET (ideal diode), -30 V 4 A, ~60 mohm at VGS -4.5 V",
    pins=[P(1, "G", "RP_GATE"), P(2, "S", "+5V"), P(3, "D", "DC_FUSED")])
R("R1", "10k", "RP_GATE", "GND", "Q1 gate pull-down", B)
add(ref="C1", value="100uF 10V", footprint="Capacitor_SMD:CP_Elec_6.3x5.8", mpn="EEE-FK1A101P", manufacturer="Panasonic",
    block=B, description="5 V bulk (relay coil inrush), electrolytic 10 V", pins=[P(1, "+", "+5V"), P(2, "-", "GND")])
C("C2", "10uF 16V X7R", "+5V", "GND", "AMS1117 input cap", B, fp=C1206)
add(ref="U1", value="AMS1117-3.3", footprint="Package_TO_SOT_SMD:SOT-223-3_TabPin2", mpn="AMS1117-3.3",
    manufacturer="Advanced Monolithic Systems", lcsc="C6186", datasheet=DS["ams"], block=B,
    description="1 A LDO 3.3 V (SOT-223: 1 GND/ADJ, 2 VOUT/tab, 3 VIN)",
    pins=[P(1, "GND", "GND", "power_in"), P(2, "VOUT", "+3V3", "power_out"), P(3, "VIN", "+5V", "power_in")])
add(ref="C3", value="22uF 10V tantalum", footprint="Capacitor_Tantalum_SMD:CP_EIA-3528-21_Kemet-B", mpn="TAJB226K010RNJ",
    manufacturer="Kyocera AVX", block=B, description="AMS1117 output cap, ESR 0.3-1 ohm for stability",
    pins=[P(1, "+", "+3V3"), P(2, "-", "GND")])
C("C4", "100nF 50V X7R", "+3V3", "GND", "3V3 HF filter", B)
R("R2", "1.5k", "+3V3", "D2_A", "Power LED series R (~0.8 mA)", B)
add(ref="D2", value="LED green", footprint=LED0603, mpn="KT-0603G", lcsc="C72043", block=B, description="3V3 power LED",
    pins=[P(1, "K", "GND"), P(2, "A", "D2_A")])
for i, net in enumerate(["+5V", "+3V3", "GND"], start=1):
    add(ref=f"TP{i}", value=f"TP {net}", footprint="TestPoint:TestPoint_Pad_D1.5mm", mpn="PCB pad (no part)",
        block=B, pins={"1": net})

# 2 ------------------------------------------------------------- MCU
B = "2 MCU - ESP32-WROOM-32E"
esp = {
    1: ("GND", "GND", "power_in"), 2: ("3V3", "+3V3", "power_in"), 3: ("EN", "EN", "input"),
    4: ("SENSOR_VP", "NC", "input"), 5: ("SENSOR_VN", "NC", "input"), 6: ("IO34", "BTN_LED", "input"),
    7: ("IO35", "BTN_RLY", "input"), 8: ("IO32", "NC", "bidirectional"), 9: ("IO33", "NC", "bidirectional"),
    10: ("IO25", "LED_CTRL", "bidirectional"), 11: ("IO26", "RLY_CTRL", "bidirectional"),
    12: ("IO27", "NC", "bidirectional"), 13: ("IO14", "NC", "bidirectional"), 14: ("IO12", "NC", "bidirectional"),
    15: ("GND", "GND", "power_in"), 16: ("IO13", "NC", "bidirectional"),
    17: ("NC", "NC", "passive"), 18: ("NC", "NC", "passive"), 19: ("NC", "NC", "passive"),
    20: ("NC", "NC", "passive"), 21: ("NC", "NC", "passive"), 22: ("NC", "NC", "passive"),
    23: ("IO15", "NC", "bidirectional"), 24: ("IO2", "NC", "bidirectional"), 25: ("IO0", "IO0", "bidirectional"),
    26: ("IO4", "NC", "bidirectional"), 27: ("IO16", "NC", "bidirectional"), 28: ("IO17", "NC", "bidirectional"),
    29: ("IO5", "NC", "bidirectional"), 30: ("IO18", "NC", "bidirectional"), 31: ("IO19", "NC", "bidirectional"),
    32: ("NC", "NC", "passive"), 33: ("IO21", "NC", "bidirectional"), 34: ("RXD0", "ESP_RXD", "input"),
    35: ("TXD0", "ESP_TXD", "output"), 36: ("IO22", "NC", "bidirectional"), 37: ("IO23", "NC", "bidirectional"),
    38: ("GND", "GND", "power_in"), 39: ("GND", "GND", "power_in"),
}
add(ref="U2", value="ESP32-WROOM-32E", footprint="RF_Module:ESP32-WROOM-32", mpn="ESP32-WROOM-32E-N4", lcsc="C701341",
    manufacturer="Espressif", datasheet=DS["esp"], block=B, description="Wi-Fi/BT module, 4 MB flash (pin 39 = EPAD GND)",
    pins=[P(n, *esp[n]) for n in sorted(esp)])
C("C5", "22uF 10V X5R", "+3V3", "GND", "ESP32 bulk at 3V3 pin", B, fp=C0805)
C("C6", "100nF 16V X7R", "+3V3", "GND", "ESP32 decoupling at pin 2", B, fp=C0402)
R("R3", "10k", "+3V3", "EN", "EN pull-up", B)
C("C7", "1uF 16V X7R", "EN", "GND", "EN RC delay", B)
add(ref="SW1", value="RESET", footprint=SW, mpn="TL3342F160QG", manufacturer="E-Switch", block=B, nets=["EN", "GND"])
R("R4", "10k", "+3V3", "IO0", "GPIO0 strap pull-up", B)
add(ref="SW2", value="BOOT", footprint=SW, mpn="TL3342F160QG", manufacturer="E-Switch", block=B, nets=["IO0", "GND"])
R("R5", "470R", "ESP_TXD", "PROG_TX", "TXD0 series R (header protection)", B)
R("R6", "470R", "PROG_RX", "ESP_RXD", "RXD0 series R (header protection)", B)
add(ref="J2", value="PROG UART", footprint="Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
    mpn="2.54 mm 1x03 male header (generic)", block=B,
    description="3.3 V USB-UART adapter: 1 = ESP TX -> adapter RX, 2 = ESP RX <- adapter TX, 3 = GND",
    pins=[P(1, "TX", "PROG_TX"), P(2, "RX", "PROG_RX"), P(3, "GND", "GND")])

# 3 ------------------------------------------------------------- Inputs
B = "3 Input Stage - External Buttons (GPIO34/35)"
add(ref="J3", value="BUTTONS", footprint=TB3, mpn="1715734", manufacturer="Phoenix Contact", block=B,
    description="External N.O. push buttons: 1 = BTN1 (LED), 2 = BTN2 (relay), 3 = GND",
    pins=[P(1, "BTN1", "BTN1_EXT"), P(2, "BTN2", "BTN2_EXT"), P(3, "GND", "GND")])
for n, (ext, gp, io) in enumerate([("BTN1_EXT", "BTN_LED", "IO34"), ("BTN2_EXT", "BTN_RLY", "IO35")]):
    d, rp, rs, c = f"D{3 + n}", f"R{7 + 2 * n}", f"R{8 + 2 * n}", f"C{8 + n}"
    add(ref=d, value="ESD5Z3.3T1G", footprint="Diode_SMD:D_SOD-523", mpn="ESD5Z3.3T1G", manufacturer="onsemi",
        datasheet=DS["esd5z"], block=B, description=f"ESD on button line {n + 1}",
        pins=[P(1, "K", ext), P(2, "A", "GND")])
    R(rp, "10k", "+3V3", ext, f"External pull-up ({io} has no internal pull-up)", B)
    R(rs, "1k", ext, gp, f"Series R, RC debounce with {c} (tau 1k*100nF + 10k*100nF)", B)
    C(c, "100nF 16V X7R", gp, "GND", f"Debounce cap ({io})", B)

# 4 ------------------------------------------------------------- LED output
B = "4 LED Output Stage (GPIO25)"
R("R11", "330R", "LED_CTRL", "LED_A", "LED current limit (~4 mA @ Vf 2.0 V)", B)
add(ref="D5", value="LED red 'LED1'", footprint=LED0603, mpn="KT-0603R", lcsc="C2286", block=B,
    description="Controlled LED output (it is its own status indicator)",
    pins=[P(1, "K", "GND"), P(2, "A", "LED_A")])

# 5 ------------------------------------------------------------- Relay driver
B = "5 Relay Driver Stage (GPIO26)"
R("R12", "1k", "RLY_CTRL", "RLY_B", "BC547 base R (Ib ~2.6 mA)", B)
R("R13", "10k", "RLY_B", "GND", "Base pull-down (relay off during boot/reset)", B)
add(ref="Q2", value="BC547B", footprint="Package_TO_SOT_THT:TO-92_Inline", mpn="BC547BTA", manufacturer="onsemi",
    datasheet=DS["bc547"], block=B, description="Relay coil NPN driver, 45 V 100 mA (TO-92: 1 C, 2 B, 3 E)",
    pins=[P(1, "C", "RLY_DRV"), P(2, "B", "RLY_B"), P(3, "E", "GND")])
add(ref="D6", value="1N4007", footprint="Diode_THT:D_DO-41_SOD81_P10.16mm_Horizontal", mpn="1N4007", manufacturer="Vishay",
    datasheet=DS["1n4007"], block=B, description="Coil flyback diode", pins=[P(1, "K", "+5V"), P(2, "A", "RLY_DRV")])
add(ref="K1", value="SRD-05VDC-SL-C", footprint="Relay_THT:Relay_SPDT_SANYOU_SRD_Series_Form_C", mpn="SRD-05VDC-SL-C",
    manufacturer="Songle", datasheet=DS["relay"], block=B,
    description="SPDT relay 5 V coil 70 ohm (71 mA); contacts 10 A 250 VAC / 10 A 30 VDC (UL)",
    pins=[P(1, "COM", "LOAD_COM"), P(2, "COIL1", "+5V"), P(3, "NO", "LOAD_NO"), P(4, "NC", "LOAD_NC"),
          P(5, "COIL2", "RLY_DRV")])
R("R14", "1.5k", "+5V", "RLY_LED_A", "Relay status LED series R (~1.9 mA)", B)
add(ref="D7", value="LED yellow", footprint=LED0603, mpn="KT-0603Y", lcsc="C72038", block=B,
    description="Relay ON status LED (lit when coil energised)", pins=[P(1, "K", "RLY_DRV"), P(2, "A", "RLY_LED_A")])

# 6 ------------------------------------------------------------- Load terminal
B = "6 Load Output Terminal - Relay Contacts"
add(ref="J4", value="LOAD COM/NO/NC", footprint=TB3_MAINS, mpn="1711039", manufacturer="Phoenix Contact", block=B,
    description="Relay contacts, up to 250 VAC 10 A: 1 = COM, 2 = NO, 3 = NC",
    pins=[P(1, "COM", "LOAD_COM"), P(2, "NO", "LOAD_NO"), P(3, "NC", "LOAD_NC")])

spec = {
    "project": "esp32_led_relay",
    "title": "ESP32 LED + relay controller, external push buttons",
    "rev": "A", "company": "", "drawn_by": "hw-schematic-designer (AI)", "checked_by": "", "doc_number": "ELR-001",
    "fab": "jlcpcb_2layer",
    "notes": "5V jack -> PTC -> TVS -> PMOS reverse protection -> +5V (relay coil) -> AMS1117-3.3 -> +3V3. "
             "ESP32-WROOM-32E; BTN1 GPIO34 toggles LED on GPIO25; BTN2 GPIO35 toggles relay on GPIO26 (BC547 + SRD-05VDC).",
    "rails": {"+3V3": {"current_a": 0.35}, "+5V": {"current_a": 0.45}},
    "hv_nets": {"LOAD_*": {"v": 250, "insulation": "basic"}},
    "components": comps,
}
with open(sys.argv[1], "w", encoding="utf-8") as f:
    json.dump(spec, f, indent=1)
print(len(comps), "components")
