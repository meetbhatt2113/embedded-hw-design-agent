"""Builds examples/esp32s3_usb/spec.json - ESP32-S3-WROOM-1 board with native USB on USB-C (no USB-UART bridge).
Module pin numbers come from the official KiCad symbol (tools/specgen.py); support parts follow the module
datasheet's peripheral schematic and the existing examples/esp32_sensor choices.

    python examples/esp32s3_usb/make_spec.py
    hwtool generate examples/esp32s3_usb/spec.json
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from specgen import Spec, R0402, C0402, C0603, C0805, SW, header  # noqa: E402

DS = "https://www.espressif.com/sites/default/files/documentation/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf"
s = Spec()
s.usb_c_data(dp="USB_DP", dm="USB_DM")     # ESP32-S3 USB pins straight to the connector (ESD at the connector)

# ---- 3.3 V: AMS1117-3.3 (1 A) - the module needs >= 500 mA ------------------------------------------------------
PWR = "USB-C and power"
s.ic("U2", "AMS1117-3.3", "Regulator_Linear", "AMS1117-3.3", "Package_TO_SOT_SMD:SOT-223-3_TabPin2", "AMS1117-3.3",
     "http://www.diodes.com/datasheets/AP1117.pdf", {"GND": "GND", "VO": "+3V3", "VI": "+5V"},
     {"GND": "power_in", "VO": "power_out", "VI": "power_in"}, PWR, "1 A LDO, 5 V -> 3.3 V")
s.two("C1", "10uF", C0805, "+5V", "GND", "LDO input, 16 V X5R", PWR)
s.conn("C2", "22uF", "Capacitor_Tantalum_SMD:CP_EIA-3528-21_Kemet-B",
       [{"num": "1", "name": "+", "net": "+3V3", "type": "passive"},
        {"num": "2", "name": "-", "net": "GND", "type": "passive"}],
       "LDO output, tantalum 10 V (AMS1117 stability needs an ESR in range)", PWR)

# ---- ESP32-S3-WROOM-1 -------------------------------------------------------------------------------------------
MOD = "ESP32-S3"
io = ["IO1", "IO2", "IO3", "IO4", "IO5", "IO6", "IO7", "IO8", "IO9", "IO10", "IO11", "IO12", "IO13", "IO14", "IO15",
      "IO16", "IO17", "IO18", "IO21", "IO35", "IO36", "IO37", "IO38", "IO39", "IO40", "IO41", "IO42", "IO45", "IO46",
      "IO47", "IO48"]
spare = [p for p in io if p not in ("IO2", "IO3", "IO45", "IO46")]      # IO3/45/46: strapping pins, left at default
nets = {p: p for p in spare}
nets.update({"GND": "GND", "3V3": "+3V3", "EN": "EN", "IO0": "IO0", "IO2": "LED", "IO3": "NC", "IO45": "NC",
             "IO46": "NC", "USB_D-": "USB_DM", "USB_D+": "USB_DP", "RXD0": "ESP_RXD", "TXD0": "ESP_TXD"})
types = {p: "bidirectional" for p in io + ["IO0"]}
types.update({"GND": "power_in", "3V3": "power_in", "EN": "input", "RXD0": "input", "TXD0": "output",
              "USB_D-": "bidirectional", "USB_D+": "bidirectional"})
s.ic("U1", "ESP32-S3-WROOM-1", "RF_Module", "ESP32-S3-WROOM-1", "RF_Module:ESP32-S3-WROOM-1", "ESP32-S3-WROOM-1-N8R2",
     DS, nets, types, MOD, "Dual-core Wi-Fi + BLE module, native USB (CDC / JTAG / DFU on GPIO19/20)")
s.two("C3", "22uF", C0805, "+3V3", "GND", "Module 3V3 bulk (module datasheet peripheral schematic)", MOD)
s.two("C4", "100nF", C0402, "+3V3", "GND", "Module 3V3 decoupling, at pin 2", MOD)
s.two("R3", "10k", R0402, "+3V3", "EN", "EN pull-up (RC delay: chip starts after the rail settles)", MOD)
s.two("C5", "1uF", C0603, "EN", "GND", "EN RC delay", MOD)
s.two("SW1", "RESET", SW, "EN", "GND", "Reset button", MOD)
s.two("R4", "10k", R0402, "+3V3", "IO0", "IO0 pull-up: normal boot", MOD)
s.two("SW2", "BOOT", SW, "IO0", "GND", "Hold at reset for the ROM download mode (USB or UART)", MOD)

# ---- LED, UART, GPIO --------------------------------------------------------------------------------------------
s.two("R5", "1k", R0402, "LED", "LED_A", "LED current limit", "I/O")
s.led("D1", "LED_A", "GND", "User LED on IO2", "I/O")
s.conn("J2", "UART0", header(3), {"1": "ESP_TXD", "2": "ESP_RXD", "3": "GND"}, "UART0 console / fallback flashing",
       "I/O")
half = len(spare) // 2
j3 = {"1": "+3V3", "2": "GND"}
j3.update({str(3 + i): p for i, p in enumerate(spare[:half])})
s.conn("J3", "GPIO A", header(len(j3)), j3, ", ".join(spare[:half]), "I/O")
j4 = {"1": "+5V", "2": "GND"}
j4.update({str(3 + i): p for i, p in enumerate(spare[half:])})
s.conn("J4", "GPIO B", header(len(j4)), j4, ", ".join(spare[half:]), "I/O")

if __name__ == "__main__":
    s.write({"project": "esp32s3_usb", "title": "ESP32-S3 native USB board, USB-C", "rev": "A",
             "fab": "jlcpcb_2layer", "datasheet": DS,
             "notes": ("USB-C (5.1k CC, USBLC6 ESD, PTC) -> AMS1117-3.3 (1 A) -> ESP32-S3-WROOM-1 with its USB pins "
                       "on the connector (flash / debug / CDC over USB, no bridge chip), EN RC reset, BOOT button on "
                       "IO0, strapping pins IO3/IO45/IO46 left at their defaults, UART0 header, LED on IO2, spare "
                       "GPIO on two headers. Antenna at the board edge with nothing under it. Module pin numbers come "
                       "from the official KiCad symbol.")},
            Path(__file__).resolve().parent, sys.argv)
