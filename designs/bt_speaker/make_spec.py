"""Builds designs/bt_speaker/spec.json.

Run: python designs/bt_speaker/make_spec.py designs/bt_speaker/spec.json

Portable mono Bluetooth speaker, rev A prototype:
USB-C (5V sink, Rd 5.1k) -> PTC -> TVS -> MCP73831 1S Li-ion charger -> cell with DW01A + FS8205A protection.
Load sharing (Microchip AN1149): VBUS -> SS34 -> VSYS, VBAT -> AO3401A (gate = VBUS, 100k pull-down) -> VSYS.
Slide switch -> AO3401A high-side switch -> VSYS_SW -> TLV75733P (ESP32) and TPS61023 5.0 V boost (amp).
ESP32-WROOM-32E (Classic BT A2DP sink) -> I2S -> MAX98357A filterless Class-D -> 4 ohm speaker.
All IC pin numbers are from the manufacturer datasheets listed in DS (see design_notes.md).
"""
import json
import sys

R0402 = "Resistor_SMD:R_0402_1005Metric"
R0603 = "Resistor_SMD:R_0603_1608Metric"
C0402 = "Capacitor_SMD:C_0402_1005Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
LED0603 = "LED_SMD:LED_0603_1608Metric"
SOT23 = "Package_TO_SOT_SMD:SOT-23"
TACT = "Button_Switch_SMD:SW_SPST_TL3342"
TP = "TestPoint:TestPoint_Pad_D1.5mm"

DS = {
    "esp": "https://www.espressif.com/sites/default/files/documentation/esp32-wroom-32e_esp32-wroom-32ue_datasheet_en.pdf",
    "max98357": "https://www.analog.com/media/en/technical-documentation/data-sheets/MAX98357A-MAX98357B.pdf",
    "mcp73831": "https://ww1.microchip.com/downloads/en/DeviceDoc/MCP73831-Family-Data-Sheet-DS20001984H.pdf",
    "an1149": "https://ww1.microchip.com/downloads/en/AppNotes/01149c.pdf",
    "dw01a": "https://hmsemi.com/downfile/DW01A.PDF",
    "fs8205a": "https://www.lcsc.com/datasheet/lcsc_datasheet_Fortune-Semicon-FS8205A_C16052.pdf",
    "tps61023": "https://www.ti.com/lit/ds/symlink/tps61023.pdf",
    "tlv757p": "https://www.ti.com/lit/ds/symlink/tlv757p.pdf",
    "tlv803": "https://www.ti.com/lit/ds/symlink/tlv803.pdf",
    "ao3401": "https://www.aosmd.com/res/datasheets/AO3401A.pdf",
    "ss34": "https://www.onsemi.com/pdf/datasheet/ss34-d.pdf",
    "smaj": "https://www.littelfuse.com/assetdocs/littelfuse-tvs-diode-smaj-datasheet",
    "ptc": "https://www.littelfuse.com/assetdocs/littelfuse-ptc-1206l-datasheet",
    "usbc": "https://datasheet.lcsc.com/lcsc/1811131825_Korean-Hroparts-Elec-TYPE-C-31-M-12_C165948.pdf",
    "we_mapi": "https://www.we-online.com/components/products/datasheet/74438357010.pdf",
    "pcm12": "https://www.ckswitches.com/media/1424/pcm.pdf",
    "tl3342": "https://www.e-switch.com/wp-content/uploads/2022/06/TL3342.pdf",
    "jst_ph": "https://www.jst-mfg.com/product/pdf/eng/ePH.pdf",
    "jst_xh": "https://www.jst-mfg.com/product/pdf/eng/eXH.pdf",
}
comps = []


def add(**kw):
    comps.append(kw)


def P(num, name, net, typ="passive"):
    return {"num": str(num), "name": name, "net": net, "type": typ}


def R(ref, val, a, b, desc, block, fp=R0603, **kw):
    add(ref=ref, value=val, footprint=fp, mpn=f"{val} 1% {fp.split('_')[2]} thick film (generic)", description=desc,
        nets=[a, b], block=block, **kw)


def C(ref, val, a, b, desc, block, fp=C0603, **kw):
    add(ref=ref, value=val, footprint=fp, mpn=f"{val} MLCC (generic)", description=desc, nets=[a, b], block=block, **kw)


def LED(ref, val, mpn, k, a, desc, block):
    add(ref=ref, value=val, footprint=LED0603, mpn=mpn, description=desc, block=block,
        pins=[P(1, "K", k), P(2, "A", a)])


def TPT(ref, net, block):
    add(ref=ref, value=f"TP {net}", footprint=TP, mpn="test pad (no part)", description=f"Test point {net}",
        block=block, pins=[P(1, "TP", net)])


# 1 ------------------------------------------------------------- USB-C power input
B = "1 USB-C 5V Input + Protection"
add(ref="J1", value="USB-C receptacle (power only)", footprint="Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
    mpn="TYPE-C-31-M-12", manufacturer="Korean Hroparts (HRO)", lcsc="C165948", datasheet=DS["usbc"], block=B,
    description="USB-C sink, 5 V only (no data: ESP32 has no USB). CC1/CC2 each 5.1k Rd to GND",
    pins=[P("A1", "GND", "GND", "power_in"), P("B12", "GND", "GND", "power_in"),
          P("B1", "GND", "GND", "power_in"), P("A12", "GND", "GND", "power_in"),
          P("A4", "VBUS", "VBUS_IN", "power_out"), P("A9", "VBUS", "VBUS_IN", "power_out"),
          P("B4", "VBUS", "VBUS_IN", "power_out"), P("B9", "VBUS", "VBUS_IN", "power_out"),
          P("A5", "CC1", "USB_CC1", "bidirectional"), P("B5", "CC2", "USB_CC2", "bidirectional"),
          P("A6", "D+", "NC", "bidirectional"), P("B6", "D+", "NC", "bidirectional"),
          P("A7", "D-", "NC", "bidirectional"), P("B7", "D-", "NC", "bidirectional"),
          P("A8", "SBU1", "NC", "bidirectional"), P("B8", "SBU2", "NC", "bidirectional"),
          P("S1", "SHIELD", "GND", "passive")])
R("R1", "5.1k", "USB_CC1", "GND", "CC1 Rd pull-down (USB-C sink, separate per CC)", B)
R("R2", "5.1k", "USB_CC2", "GND", "CC2 Rd pull-down (USB-C sink, separate per CC)", B)
add(ref="F1", value="1.5A hold PTC", footprint="Fuse:Fuse_1206_3216Metric", mpn="1206L150THYR", manufacturer="Littelfuse",
    datasheet=DS["ptc"], block=B, description="Resettable fuse 1.5 A hold / 3.0 A trip, 6 V", nets=["VBUS_IN", "VBUS"])
add(ref="D1", value="SMAJ5.0A", footprint="Diode_SMD:D_SMA", mpn="SMAJ5.0A", manufacturer="Littelfuse",
    datasheet=DS["smaj"], block=B, description="VBUS TVS 5.0 V standoff at the connector, unidirectional (ESD / hot-plug surge)",
    pins=[P(1, "K", "VBUS_IN"), P(2, "A", "GND")])
TPT("TP1", "VBUS", B)

# 2 ------------------------------------------------------------- Charger
B = "2 Li-ion Charger MCP73831 (500 mA)"
add(ref="U1", value="MCP73831-2-OT", footprint="Package_TO_SOT_SMD:SOT-23-5", mpn="MCP73831T-2ACI/OT",
    manufacturer="Microchip", datasheet=DS["mcp73831"], block=B, load_ma=500,
    description="1S Li-ion/Li-Po linear charger, 4.20 V, I = 1000/RPROG(k) mA",
    pins=[P(1, "STAT", "CHG_STAT", "tri_state"), P(2, "VSS", "GND", "power_in"), P(3, "VBAT", "VBAT", "power_out"),
          P(4, "VDD", "VBUS", "power_in"), P(5, "PROG", "CHG_PROG", "input")])
C("C1", "4.7uF 10V X5R", "VBUS", "GND", "Charger VDD bypass (>= 4.7 uF per datasheet)", B)
C("C2", "4.7uF 10V X5R", "VBAT", "GND", "Charger VBAT bypass (>= 4.7 uF, loop stability without battery)", B)
R("R3", "2k", "CHG_PROG", "GND", "RPROG: 1000/2k = 500 mA fast charge", B)
R("R4", "1k", "VBUS", "LED_CHG_A", "Red LED series R (~3 mA)", B)
LED("D2", "LED red CHG", "KT-0603R", "CHG_STAT", "LED_CHG_A", "Charging (STAT low)", B)
R("R5", "1k", "CHG_STAT", "LED_FULL_A", "Green LED series R (~1.3 mA)", B)
LED("D3", "LED green FULL", "KT-0603G", "GND", "LED_FULL_A", "Charge complete (STAT high)", B)

# 3 ------------------------------------------------------------- Battery + protection
B = "3 1S Li-ion Battery + Protection (DW01A/FS8205A)"
add(ref="J2", value="BATTERY 1S", footprint="Connector_JST:JST_PH_S2B-PH-K_1x02_P2.00mm_Horizontal", mpn="S2B-PH-K-S",
    manufacturer="JST", datasheet=DS["jst_ph"], block=B,
    description="1S Li-ion/Li-Po 3.7 V, >= 2000 mAh: 1 = BAT+ (red), 2 = BAT- (black). CHECK CELL POLARITY",
    pins=[P(1, "BAT+", "VBAT"), P(2, "BAT-", "GND_BAT")])
add(ref="U2", value="DW01A", footprint="Package_TO_SOT_SMD:SOT-23-6", mpn="DW01A", manufacturer="Fortune / H&M Semi",
    datasheet=DS["dw01a"], block=B,
    description="1-cell protection: overcharge 4.3 V, overdischarge 2.4 V, overcurrent 150 mV/(2xRds) ~3 A",
    pins=[P(1, "OD", "PROT_OD", "output"), P(2, "CS", "PROT_CS", "input"), P(3, "OC", "PROT_OC", "output"),
          P(4, "TD", "NC", "passive"), P(5, "VCC", "PROT_VCC", "power_in"), P(6, "GND", "GND_BAT", "power_in")])
R("R6", "470R", "VBAT", "PROT_VCC", "DW01A VCC filter R (470-1k per DW01A sheets)", B)
C("C3", "100nF 16V X7R", "PROT_VCC", "GND_BAT", "DW01A VCC filter C", B)
R("R7", "1k", "PROT_CS", "GND", "DW01A CS series R (charger-detect / latch-up)", B)
add(ref="Q1", value="FS8205A", footprint="Package_SO:TSSOP-8_4.4x3mm_P0.65mm", mpn="FS8205A", manufacturer="Fortune Semiconductor",
    lcsc="C16052", datasheet=DS["fs8205a"], block=B,
    description="Dual N-MOSFET, common drain, 20 V, 25 mohm @4.5 V: FET1 discharge (OD), FET2 charge (OC)",
    pins=[P(1, "D", "PROT_D"), P(8, "D", "PROT_D"), P(2, "S1", "GND_BAT"), P(3, "S1", "GND_BAT"),
          P(4, "G1", "PROT_OD", "input"), P(5, "G2", "PROT_OC", "input"), P(6, "S2", "GND"), P(7, "S2", "GND")])
R("R8", "470k", "VBAT", "BAT_ADC", "Battery divider top (ADC, 4.5 uA drain)", B)
R("R9", "470k", "BAT_ADC", "GND", "Battery divider bottom (VBAT/2 -> IO34)", B)
C("C4", "100nF 16V X7R", "BAT_ADC", "GND", "ADC sampling reservoir", B)
TPT("TP2", "VBAT", B)

# 4 ------------------------------------------------------------- Power path + switch
B = "4 Load Sharing + Power Switch"
add(ref="D4", value="SS34", footprint="Diode_SMD:D_SMA", mpn="SS34", manufacturer="onsemi", datasheet=DS["ss34"], block=B,
    description="Schottky 40 V 3 A: VBUS feeds the system while USB is plugged (AN1149)",
    pins=[P(1, "K", "VSYS"), P(2, "A", "VBUS")])
add(ref="Q2", value="AO3401A", footprint=SOT23, mpn="AO3401A", manufacturer="Alpha & Omega", datasheet=DS["ao3401"],
    block=B, description="Load-sharing P-FET: ON from battery when VBUS absent; body diode VBAT->VSYS",
    pins=[P(1, "G", "VBUS"), P(2, "S", "VSYS"), P(3, "D", "VBAT")])
R("R10", "100k", "VBUS", "GND", "Q2 gate pull-down when USB is absent (AN1149 RPULL)", B)
C("C5", "10uF 10V X5R", "VSYS", "GND", "VSYS bulk", B, fp=C0805)
add(ref="Q3", value="AO3401A", footprint=SOT23, mpn="AO3401A", manufacturer="Alpha & Omega", datasheet=DS["ao3401"],
    block=B, description="Main power switch, high side (gate pulled to GND by SW1 = ON)",
    pins=[P(1, "G", "PWR_G"), P(2, "S", "VSYS"), P(3, "D", "VSYS_SW")])
R("R11", "100k", "VSYS", "PWR_G", "Q3 gate pull-up (OFF when SW1 open)", B)
add(ref="SW1", value="POWER", footprint="Button_Switch_SMD:SW_SPDT_PCM12", mpn="PCM12SMTR", manufacturer="C&K",
    datasheet=DS["pcm12"], block=B, description="Slide power switch: 2 (common) to 1 = ON (gate to GND)",
    pins=[P(1, "A", "GND"), P(2, "C", "PWR_G"), P(3, "B", "NC")])
C("C6", "22uF 10V X5R", "VSYS_SW", "GND", "Switched rail bulk", B, fp=C0805)
R("R12", "100k", "VBUS", "USB_DET", "USB present divider top (-> IO35)", B)
R("R13", "100k", "USB_DET", "GND", "USB present divider bottom", B)
TPT("TP3", "VSYS_SW", B)
TPT("TP7", "VSYS", B)

# 5 ------------------------------------------------------------- 3V3 LDO + supervisor
B = "5 3V3 LDO TLV75733P + Reset Supervisor"
add(ref="U3", value="TLV75733PDBV", footprint="Package_TO_SOT_SMD:SOT-23-5", mpn="TLV75733PDBVR", manufacturer="Texas Instruments",
    datasheet=DS["tlv757p"], block=B, description="1 A LDO 3.3 V, dropout 300 mV typ / 450 max @1 A, stable with >= 1 uF MLCC",
    pins=[P(1, "VIN", "VSYS_SW", "power_in"), P(2, "GND", "GND", "power_in"), P(3, "EN", "VSYS_SW", "input"),
          P(4, "NC", "NC", "passive"), P(5, "VOUT", "+3V3", "power_out")])
C("C7", "1uF 16V X7R", "VSYS_SW", "GND", "LDO input cap at pin 1 (>= 1 uF per TI)", B)
C("C8", "10uF 10V X5R", "+3V3", "GND", "LDO output cap", B, fp=C0805)
add(ref="U4", value="TLV803S", footprint=SOT23, mpn="TLV803SDBZR", manufacturer="Texas Instruments",
    datasheet=DS["tlv803"], block=B, load_ma=1, description="Supervisor 2.93 V, open-drain RESET, 200 ms: holds ESP32 EN low",
    pins=[P(1, "GND", "GND", "power_in"), P(2, "RESET", "EN", "open_collector"), P(3, "VDD", "+3V3", "power_in")])
C("C9", "100nF 16V X7R", "+3V3", "GND", "TLV803 VDD bypass", B, fp=C0402)
TPT("TP4", "+3V3", B)

# 6 ------------------------------------------------------------- MCU
B = "6 MCU ESP32-WROOM-32E (Classic BT A2DP sink)"
esp = {
    1: ("GND", "GND", "power_in"), 2: ("3V3", "+3V3", "power_in"), 3: ("EN", "EN", "input"),
    4: ("SENSOR_VP", "NC", "input"), 5: ("SENSOR_VN", "NC", "input"), 6: ("IO34", "BAT_ADC", "input"),
    7: ("IO35", "USB_DET", "input"), 8: ("IO32", "BTN_PLAY", "bidirectional"), 9: ("IO33", "BTN_VOLUP", "bidirectional"),
    10: ("IO25", "I2S_DIN_MCU", "bidirectional"), 11: ("IO26", "I2S_BCLK_MCU", "bidirectional"),
    12: ("IO27", "I2S_LRCLK_MCU", "bidirectional"), 13: ("IO14", "NC", "bidirectional"),
    14: ("IO12", "NC", "bidirectional"), 15: ("GND", "GND", "power_in"), 16: ("IO13", "BTN_VOLDN", "bidirectional"),
    17: ("NC", "NC", "passive"), 18: ("NC", "NC", "passive"), 19: ("NC", "NC", "passive"),
    20: ("NC", "NC", "passive"), 21: ("NC", "NC", "passive"), 22: ("NC", "NC", "passive"),
    23: ("IO15", "NC", "bidirectional"), 24: ("IO2", "NC", "bidirectional"), 25: ("IO0", "IO0", "bidirectional"),
    26: ("IO4", "LED_STATUS", "bidirectional"), 27: ("IO16", "NC", "bidirectional"), 28: ("IO17", "NC", "bidirectional"),
    29: ("IO5", "NC", "bidirectional"), 30: ("IO18", "NC", "bidirectional"), 31: ("IO19", "BOOST_EN", "bidirectional"),
    32: ("NC", "NC", "passive"), 33: ("IO21", "AMP_SD", "bidirectional"), 34: ("RXD0", "ESP_RXD", "input"),
    35: ("TXD0", "ESP_TXD", "output"), 36: ("IO22", "NC", "bidirectional"), 37: ("IO23", "NC", "bidirectional"),
    38: ("GND", "GND", "power_in"), 39: ("GND", "GND", "power_in"),
}
add(ref="U5", value="ESP32-WROOM-32E", footprint="RF_Module:ESP32-WROOM-32", mpn="ESP32-WROOM-32E-N4", lcsc="C701341",
    manufacturer="Espressif", datasheet=DS["esp"], block=B, load_ma=500,
    description="Dual-mode BT 4.2 BR/EDR + BLE module, 4 MB flash, PCB antenna (pin 39 = EPAD GND)",
    pins=[P(n, *esp[n]) for n in sorted(esp)])
C("C10", "22uF 10V X5R", "+3V3", "GND", "ESP32 bulk at 3V3 pin", B, fp=C0805)
C("C11", "100nF 16V X7R", "+3V3", "GND", "ESP32 decoupling at pin 2", B, fp=C0402)
R("R14", "10k", "+3V3", "EN", "EN pull-up (Espressif checklist 10k + 1uF)", B)
C("C12", "1uF 16V X7R", "EN", "GND", "EN RC delay", B)
add(ref="SW2", value="RESET", footprint=TACT, mpn="TL3342F160QG", manufacturer="E-Switch", datasheet=DS["tl3342"],
    block=B, description="Reset (EN to GND)", nets=["EN", "GND"])
R("R15", "10k", "+3V3", "IO0", "GPIO0 strap pull-up (normal boot)", B)
add(ref="SW3", value="BOOT", footprint=TACT, mpn="TL3342F160QG", manufacturer="E-Switch", datasheet=DS["tl3342"],
    block=B, description="Hold + press RESET = UART download mode", nets=["IO0", "GND"])
R("R16", "499R", "ESP_TXD", "PROG_TXD", "U0TXD series R (Espressif checklist 499 ohm)", B)
R("R17", "499R", "PROG_RXD", "ESP_RXD", "U0RXD series R (header protection)", B)
add(ref="J3", value="PROG (ESP-Prog)", footprint="Connector_PinHeader_2.54mm:PinHeader_2x03_P2.54mm_Vertical",
    mpn="2.54 mm 2x03 male header (generic)", block=B,
    description="ESP-Prog PROG pinout: 1 EN, 2 VDD (NC: board self-powered), 3 TXD, 4 GND, 5 RXD, 6 IO0",
    pins=[P(1, "ESP_EN", "EN"), P(2, "VDD", "NC"), P(3, "ESP_TXD", "PROG_TXD"), P(4, "GND", "GND"),
          P(5, "ESP_RXD", "PROG_RXD"), P(6, "ESP_IO0", "IO0")])

# 7 ------------------------------------------------------------- UI
B = "7 Buttons + Status LED"
for i, (sw, net, name, io) in enumerate([("SW4", "BTN_PLAY", "PLAY/PAIR", "IO32"), ("SW5", "BTN_VOLUP", "VOL+", "IO33"),
                                         ("SW6", "BTN_VOLDN", "VOL-", "IO13")]):
    R(f"R{18 + i}", "10k", "+3V3", net, f"{name} pull-up ({io}, RTC GPIO: deep-sleep wake)", B)
    add(ref=sw, value=name, footprint=TACT, mpn="TL3342F160QG", manufacturer="E-Switch", datasheet=DS["tl3342"],
        block=B, description=f"{name} button to GND ({io}), firmware debounce", nets=[net, "GND"])
R("R21", "220R", "LED_STATUS", "LED_BT_A", "Blue LED series R (~2.7 mA at Vf 2.7 V)", B)
LED("D5", "LED blue BT", "KT-0603B", "GND", "LED_BT_A", "BT status (IO4): blink = pairing, on = connected", B)

# 8 ------------------------------------------------------------- 5V boost for amp
B = "8 Amp Supply 5V Boost TPS61023"
add(ref="U6", value="TPS61023", footprint="Package_TO_SOT_SMD:SOT-563", mpn="TPS61023DRLR", manufacturer="Texas Instruments",
    datasheet=DS["tps61023"], block=B, load_ma=1500,
    description="Sync boost 3.7 A valley limit, VOUT = 0.595*(1+R22/R23) = 4.95 V; true disconnect in shutdown",
    pins=[P(1, "FB", "BOOST_FB", "input"), P(2, "EN", "BOOST_EN", "input"), P(3, "VIN", "VSYS_SW", "power_in"),
          P(4, "GND", "GND", "power_in"), P(5, "SW", "BOOST_SW", "passive"), P(6, "VOUT", "+5V_AMP", "power_out")])
add(ref="L1", value="1uH 9A", footprint="Inductor_SMD:L_Wuerth_MAPI-4030", mpn="74438357010", manufacturer="Wurth Elektronik",
    datasheet=DS["we_mapi"], block=B, description="Boost inductor (TI table 8-2), Isat > 3.7 A valley + ripple",
    nets=["VSYS_SW", "BOOST_SW"])
C("C13", "10uF 10V X5R", "VSYS_SW", "GND", "Boost input cap at VIN pin (TI fig 8-1)", B, fp=C0805)
C("C14", "22uF 10V X5R", "+5V_AMP", "GND", "Boost output cap 1/2 (TI fig 8-1: 2 x 22 uF)", B, fp=C0805)
C("C15", "22uF 10V X5R", "+5V_AMP", "GND", "Boost output cap 2/2", B, fp=C0805)
R("R22", "732k", "+5V_AMP", "BOOST_FB", "FB divider top (TI fig 8-1)", B)
R("R23", "100k", "BOOST_FB", "GND", "FB divider bottom", B)
R("R24", "100k", "BOOST_EN", "GND", "Boost EN pull-down: amp rail off until firmware enables", B)
TPT("TP5", "+5V_AMP", B)

# 9 ------------------------------------------------------------- Class-D amp
B = "9 I2S Class-D Amp MAX98357A + Speaker"
R("R25", "33R", "I2S_BCLK_MCU", "I2S_BCLK", "BCLK series R (edge damping), at ESP32", B, fp=R0402)
R("R26", "33R", "I2S_LRCLK_MCU", "I2S_LRCLK", "LRCLK series R, at ESP32", B, fp=R0402)
R("R27", "33R", "I2S_DIN_MCU", "I2S_DIN", "DIN series R, at ESP32", B, fp=R0402)
add(ref="U7", value="MAX98357A", footprint="Package_DFN_QFN:TQFN-16-1EP_3x3mm_P0.5mm_EP1.23x1.23mm",
    mpn="MAX98357AETE+T", manufacturer="Analog Devices (Maxim)", datasheet=DS["max98357"], block=B, load_ma=750,
    description="I2S DAC + filterless Class-D, 3.2 W @5 V 4 ohm 10% THD; gain 9 dB (GAIN_SLOT open)",
    pins=[P(1, "DIN", "I2S_DIN", "input"), P(2, "GAIN_SLOT", "NC", "input"), P(3, "GND", "GND", "power_in"),
          P(4, "SD_MODE", "AMP_SDMODE", "input"), P(5, "N.C.", "NC", "passive"), P(6, "N.C.", "NC", "passive"),
          P(7, "VDD", "+5V_AMP", "power_in"), P(8, "VDD", "+5V_AMP", "power_in"), P(9, "OUTP", "SPK_P", "output"),
          P(10, "OUTN", "SPK_N", "output"), P(11, "GND", "GND", "power_in"), P(12, "N.C.", "NC", "passive"),
          P(13, "N.C.", "NC", "passive"), P(14, "LRCLK", "I2S_LRCLK", "input"), P(15, "GND", "GND", "power_in"),
          P(16, "BCLK", "I2S_BCLK", "input"), P(17, "EP", "GND", "passive")])
C("C16", "10uF 10V X5R", "+5V_AMP", "GND", "MAX98357A VDD bulk at pins 7/8", B, fp=C0805)
C("C17", "100nF 16V X7R", "+5V_AMP", "GND", "MAX98357A VDD HF bypass at pins 7/8", B, fp=C0402)
R("R28", "634k", "AMP_SD", "AMP_SDMODE", "SD_MODE RLARGE for 3.3 V GPIO: (L+R)/2 mono; GPIO low = shutdown", B)
add(ref="J4", value="SPEAKER 4R", footprint="Connector_JST:JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical", mpn="B2B-XH-A",
    manufacturer="JST", datasheet=DS["jst_xh"], block=B,
    description="Speaker 4 ohm >= 5 W (e.g. Dayton Audio CE48-4): 1 = OUTP (+), 2 = OUTN (-). Neither side is GND!",
    pins=[P(1, "SPK+", "SPK_P"), P(2, "SPK-", "SPK_N")])
TPT("TP6", "GND", B)

spec = {
    "project": "bt_speaker",
    "title": "Portable Bluetooth speaker, mono 3 W, 1S Li-ion, USB-C charging",
    "rev": "A", "company": "", "drawn_by": "hw-schematic-designer (AI)", "checked_by": "", "doc_number": "BTS-001",
    "fab": "jlcpcb_2layer",
    "notes": "USB-C 5V (Rd 5.1k) -> PTC -> TVS -> MCP73831 charger (500 mA) -> 1S cell via DW01A/FS8205A. "
             "AN1149 load sharing (SS34 + AO3401A) -> VSYS -> slide switch P-FET -> VSYS_SW -> TLV75733P (ESP32) "
             "and TPS61023 5V boost (MAX98357A). ESP32-WROOM-32E A2DP sink -> I2S (IO26 BCK, IO27 LRCK, IO25 DATA) -> "
             "MAX98357A -> 4 ohm speaker.",
    "rails": {"+5V_AMP": {"current_a": 0.75}, "+3V3": {"current_a": 0.5}},
    "components": comps,
}
with open(sys.argv[1], "w", encoding="utf-8") as f:
    json.dump(spec, f, indent=1)
print(len(comps), "components")
