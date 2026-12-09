"""Builds examples/stm32f103_usb/spec.json - STM32F103C8 board with USB-C, after ST AN2586 "Getting started with
STM32F10xxx hardware development". IC pin numbers come from the official KiCad symbols (tools/specgen.py).

    python examples/stm32f103_usb/make_spec.py
    hwtool generate examples/stm32f103_usb/spec.json
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from specgen import Spec, R0402, C0402, C0805, SW, header  # noqa: E402

AN2586 = "https://www.st.com/resource/en/application_note/an2586-getting-started-with-stm32f10xxx-hardware-development-stmicroelectronics.pdf"
s = Spec()
s.usb_c_data()
s.ldo_3v3()

# ---- STM32F103C8 -----------------------------------------------------------------------------------------------
porta = [f"PA{i}" for i in range(16)]
portb = [f"PB{i}" for i in range(16)]
nets = {p: p for p in porta + portb}
nets.update({"VDD": "+3V3", "VSS": "GND", "VBAT": "+3V3", "VDDA": "+3V3A", "VSSA": "GND", "NRST": "NRST",
             "BOOT0": "BOOT0", "PB2": "BOOT1", "PD0": "OSC_IN", "PD1": "OSC_OUT", "PC13": "LED_K", "PC14": "NC",
             "PC15": "NC", "PA11": "USB_DM", "PA12": "USB_DP", "PA13": "SWDIO", "PA14": "SWCLK"})
types = {p: "bidirectional" for p in porta + portb}
types.update({"VDD": "power_in", "VSS": "power_in", "VBAT": "power_in", "VDDA": "power_in", "VSSA": "power_in",
              "NRST": "input", "BOOT0": "input", "PD0": "input", "PD1": "output", "PC13": "bidirectional",
              "PC14": "bidirectional", "PC15": "bidirectional"})
s.ic("U1", "STM32F103C8Tx", "MCU_ST_STM32F1", "STM32F103C8Tx", "Package_QFP:LQFP-48_7x7mm_P0.5mm",
     "STM32F103C8T6", "https://www.st.com/resource/en/datasheet/stm32f103c8.pdf", nets, types, "STM32",
     "Cortex-M3 72 MHz, 64 KB flash, USB full-speed device")
for i, n in enumerate(range(3, 6)):
    s.two(f"C{n}", "100nF", C0402, "+3V3", "GND", f"VDD decoupling, one per VDD/VSS pair ({i + 1} of 3)", "STM32")
s.two("C6", "4.7uF", C0805, "+3V3", "GND", "VDD bulk (AN2586: 4.7 uF)", "STM32")
s.two("C7", "100nF", C0402, "+3V3", "GND", "VBAT decoupling (VBAT tied to 3V3: no backup battery)", "STM32")
s.two("FB1", "600R@100MHz", "Inductor_SMD:L_0603_1608Metric", "+3V3", "+3V3A", "Ferrite bead: VDDA filter",
      "STM32", mpn="BLM18KG601SN1D")
s.two("C8", "10nF", C0402, "+3V3A", "GND", "VDDA decoupling (AN2586: 10 nF + 1 uF)", "STM32")
s.two("C9", "1uF", C0402, "+3V3A", "GND", "VDDA decoupling (AN2586: 10 nF + 1 uF)", "STM32")
s.two("R3", "10k", R0402, "+3V3", "NRST", "NRST pull-up (an internal one exists; external = more noise margin)",
      "STM32")
s.two("C10", "100nF", C0402, "NRST", "GND", "NRST filter capacitor (AN2586)", "STM32")
s.two("SW1", "RESET", SW, "NRST", "GND", "Reset button", "STM32")
s.two("R4", "10k", R0402, "BOOT0", "GND", "BOOT0 pull-down: boot from flash", "STM32")
s.two("R5", "10k", R0402, "BOOT1", "GND", "BOOT1 (PB2) pull-down", "STM32")

# ---- 8 MHz HSE crystal (USB needs an accurate clock: 8 MHz x PLL 9 = 72 MHz, USB 48 MHz) -------------------------
s.crystal("Y1", "8MHz", "OSC_IN", "OSC_OUT_X", "8 MHz, 3225, CL 10 pF: 15 pF caps = 2 x (CL - ~2.5 pF stray)", "Clock")
s.two("R6", "220R", R0402, "OSC_OUT", "OSC_OUT_X", "HSE drive-level resistor (AN2867); 0R if the crystal allows",
      "Clock")
s.two("C11", "15pF", C0402, "OSC_IN", "GND", "Crystal load capacitor, C0G", "Clock")
s.two("C12", "15pF", C0402, "OSC_OUT_X", "GND", "Crystal load capacitor, C0G", "Clock")

# ---- USB: the F103 has no internal D+ pull-up -------------------------------------------------------------------
s.two("R7", "22R", R0402, "USB_DP_C", "USB_DP", "USB D+ series resistor", "USB")
s.two("R8", "22R", R0402, "USB_DM_C", "USB_DM", "USB D- series resistor", "USB")
s.two("R9", "1.5k", R0402, "+3V3", "USB_DP", "D+ pull-up: full-speed device attach (no internal pull-up on F103)",
      "USB")

# ---- LED, SWD, GPIO headers -------------------------------------------------------------------------------------
s.two("R10", "1k", R0402, "+3V3", "LED_A", "LED current limit; PC13 sinks (3 mA max on PC13-15)", "I/O")
s.led("D1", "LED_A", "LED_K", "User LED, on when PC13 is low", "I/O")
s.conn("J2", "SWD", header(5), {"1": "+3V3", "2": "SWDIO", "3": "SWCLK", "4": "NRST", "5": "GND"},
       "Debug: 3V3 / SWDIO / SWCLK / NRST / GND (ST-LINK)", "I/O")
pa = [p for p in porta if p not in ("PA11", "PA12", "PA13", "PA14")]
j3 = {"1": "+3V3", "2": "GND"}
j3.update({str(3 + i): p for i, p in enumerate(pa)})
s.conn("J3", "Port A", header(len(j3)), j3, "PA0-PA10, PA15", "I/O")
pb = [p for p in portb if p != "PB2"]
j4 = {"1": "+5V", "2": "GND"}
j4.update({str(3 + i): p for i, p in enumerate(pb)})
s.conn("J4", "Port B", header(len(j4)), j4, "PB0-PB1, PB3-PB15", "I/O")

if __name__ == "__main__":
    s.write({"project": "stm32f103_usb", "title": "STM32F103 USB board, USB-C", "rev": "A", "fab": "jlcpcb_2layer",
             "datasheet": AN2586,
             "notes": ("USB-C (5.1k CC, USBLC6 ESD, PTC) -> AP2112K-3.3 -> STM32F103C8: 3x 100 nF + 4.7 uF on VDD, "
                       "ferrite + 10 nF + 1 uF on VDDA, NRST 10k + 100 nF + button, BOOT0/BOOT1 pull-downs, 8 MHz "
                       "HSE, 1.5k D+ pull-up, SWD header, LED on PC13, ports A and B on headers. IC pin numbers come "
                       "from the official KiCad symbols. Follows ST AN2586.")},
            Path(__file__).resolve().parent, sys.argv)
