"""Builds examples/rp2040_minimal/spec.json - a minimal RP2040 board in the style of the minimal design in
Raspberry Pi's "Hardware design with RP2040" guide.

IC pin NUMBERS are never typed here: they are read by pin NAME from the official KiCad symbols (the same reference
`hwtool pins` checks against), so the spec cannot drift from the library.

    python examples/rp2040_minimal/make_spec.py          # rewrite spec.json next to this file
    hwtool generate examples/rp2040_minimal/spec.json
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from hwtool import libsym  # noqa: E402

R0402 = "Resistor_SMD:R_0402_1005Metric"
C0402 = "Capacitor_SMD:C_0402_1005Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
SW = "Button_Switch_SMD:SW_SPST_TL3342"
GUIDE = "https://datasheets.raspberrypi.com/rp2040/hardware-design-with-rp2040.pdf"

comps = []


def symbol_pins(lib, name):
    pins = libsym.pins_of(libsym.library(lib), name)
    if not pins:
        raise SystemExit(f"KiCad symbol {lib}:{name} not found (needs internet once, or a local KiCad install)")
    return pins


def ic(ref, value, lib, sym, footprint, mpn, datasheet, nets, types, block, desc=""):
    """nets / types: {pin name: net / type}. Every symbol pin must be assigned (net 'NC' = no-connect)."""
    pins = []
    for num, name in sorted(symbol_pins(lib, sym).items(), key=lambda kv: (len(kv[0]), kv[0])):
        if name not in nets:
            raise SystemExit(f"{ref}: symbol pin {num} '{name}' has no net assigned")
        pins.append({"num": num, "name": name, "net": nets[name], "type": types.get(name, "passive")})
    comps.append(dict(ref=ref, value=value, footprint=footprint, mpn=mpn, datasheet=datasheet,
                      description=desc, block=block, pins=pins))


def two(ref, value, footprint, a, b, desc, block, **kw):
    comps.append(dict(ref=ref, value=value, footprint=footprint, description=desc, block=block, nets=[a, b], **kw))


# ---- USB-C connector, protection, 3.3 V regulator ---------------------------------------------------------------
ic("J1", "USB_C_Receptacle_USB2.0_16P", "Connector", "USB_C_Receptacle_USB2.0_16P",
   "Connector_USB:USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal", "USB4105-GF-A",
   "https://gct.co/files/drawings/usb4105.pdf",
   {"GND": "GND", "VBUS": "VBUS", "CC1": "CC1", "CC2": "CC2", "D+": "USB_DP_C", "D-": "USB_DM_C",
    "SBU1": "NC", "SBU2": "NC", "SHIELD": "GND"},
   {}, "USB-C and power", "USB 2.0 device, 5 V sink (connector pins are passive)")
two("R1", "5.1k", R0402, "CC1", "GND", "CC1 pull-down: UFP/sink advertisement", "USB-C and power")
two("R2", "5.1k", R0402, "CC2", "GND", "CC2 pull-down (separate resistor per CC pin)", "USB-C and power")
ic("U3", "USBLC6-2SC6", "Power_Protection", "USBLC6-2SC6", "Package_TO_SOT_SMD:SOT-23-6", "USBLC6-2SC6",
   "https://www.st.com/resource/en/datasheet/usblc6-2.pdf",
   {"I/O1": "USB_DP_C", "I/O2": "USB_DM_C", "GND": "GND", "VBUS": "VBUS"},
   {"GND": "power_in", "VBUS": "power_in"}, "USB-C and power", "USB data line ESD protection at the connector")
two("F1", "PTC 500mA", "Fuse:Fuse_1206_3216Metric", "VBUS", "+5V", "Resettable fuse on VBUS", "USB-C and power",
    mpn="1206L050YR")
ic("U2", "AP2112K-3.3", "Regulator_Linear", "AP2112K-3.3", "Package_TO_SOT_SMD:SOT-23-5", "AP2112K-3.3TRG1",
   "https://www.diodes.com/assets/Datasheets/AP2112.pdf",
   {"VIN": "+5V", "GND": "GND", "EN": "+5V", "NC": "NC", "VOUT": "+3V3"},
   {"VIN": "power_in", "GND": "power_in", "EN": "input", "VOUT": "power_out"},
   "USB-C and power", "600 mA LDO, 5 V -> 3.3 V")
two("C1", "1uF", C0402, "+5V", "GND", "LDO input, 10 V X5R", "USB-C and power")
two("C2", "10uF", C0805, "+3V3", "GND", "LDO output / 3V3 bulk, 10 V X5R", "USB-C and power")

# ---- RP2040 ---------------------------------------------------------------------------------------------------
rp_nets = {"IOVDD": "+3V3", "ADC_AVDD": "+3V3", "VREG_IN": "+3V3", "USB_VDD": "+3V3", "VREG_VOUT": "+1V1",
           "DVDD": "+1V1", "GND": "GND", "TESTEN": "GND", "XIN": "XIN", "XOUT": "XOUT", "SWCLK": "SWCLK",
           "SWD": "SWDIO", "RUN": "RUN", "USB_DM": "USB_DM", "USB_DP": "USB_DP", "QSPI_SS": "QSPI_SS",
           "QSPI_SCLK": "QSPI_SCLK", "QSPI_SD0": "QSPI_SD0", "QSPI_SD1": "QSPI_SD1", "QSPI_SD2": "QSPI_SD2",
           "QSPI_SD3": "QSPI_SD3"}
rp_types = {k: "power_in" for k in ("IOVDD", "ADC_AVDD", "VREG_IN", "USB_VDD", "DVDD", "GND")}
rp_types.update(VREG_VOUT="power_out", TESTEN="input", XIN="input", XOUT="output", SWCLK="input",
                SWD="bidirectional", RUN="input", USB_DM="bidirectional", USB_DP="bidirectional",
                QSPI_SS="bidirectional", QSPI_SCLK="output", QSPI_SD0="bidirectional", QSPI_SD1="bidirectional",
                QSPI_SD2="bidirectional", QSPI_SD3="bidirectional")
for i in range(30):
    name = f"GPIO{i}" + {26: "_ADC0", 27: "_ADC1", 28: "_ADC2", 29: "_ADC3"}.get(i, "")
    rp_nets[name] = f"GPIO{i}" if i != 25 else "LED"
    rp_types[name] = "bidirectional"
ic("U1", "RP2040", "MCU_RaspberryPi", "RP2040", "Package_DFN_QFN:QFN-56-1EP_7x7mm_P0.4mm_EP3.2x3.2mm",
   "RP2040", "https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf", rp_nets, rp_types, "RP2040",
   "Dual Cortex-M0+ 133 MHz; internal 1.1 V core regulator (VREG_VOUT -> DVDD)")
for n in range(3, 12):
    two(f"C{n}", "100nF", C0402, "+3V3", "GND",
        "RP2040 decoupling: one per IOVDD pin (x6), ADC_AVDD, USB_VDD, VREG_IN - place at each pin", "RP2040")
two("C12", "1uF", C0402, "+3V3", "GND", "VREG_IN input capacitor", "RP2040")
two("C13", "1uF", C0402, "+1V1", "GND", "VREG_VOUT output capacitor (per the RP2040 guide)", "RP2040")
two("C14", "100nF", C0402, "+1V1", "GND", "DVDD decoupling, pin 23", "RP2040")
two("C15", "100nF", C0402, "+1V1", "GND", "DVDD decoupling, pin 50", "RP2040")
two("R3", "27R", R0402, "USB_DP_C", "USB_DP", "USB D+ series termination, at the RP2040", "RP2040")
two("R4", "27R", R0402, "USB_DM_C", "USB_DM", "USB D- series termination, at the RP2040", "RP2040")
two("R5", "10k", R0402, "+3V3", "RUN", "RUN pull-up (chip enable)", "RP2040")
two("SW2", "RESET", SW, "RUN", "GND", "Reset button: pulls RUN low", "RP2040")

# ---- 12 MHz crystal (Crystal_GND24: pins 1/3 = crystal, 2/4 = case) --------------------------------------------
xtal = symbol_pins("Device", "Crystal_GND24")
assert set(xtal) == {"1", "2", "3", "4"}
comps.append(dict(ref="Y1", value="12MHz", footprint="Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm", mpn="ABM8-272-T3",
                  description="12 MHz, 10 pF load (the crystal named in the RP2040 guide)", block="Clock",
                  pins=[{"num": "1", "name": "1", "net": "XIN", "type": "passive"},
                        {"num": "2", "name": "2", "net": "GND", "type": "passive"},
                        {"num": "3", "name": "3", "net": "XTAL_OUT", "type": "passive"},
                        {"num": "4", "name": "4", "net": "GND", "type": "passive"}]))
two("R6", "1k", R0402, "XOUT", "XTAL_OUT", "Crystal drive-level limiting resistor on XOUT", "Clock")
two("C16", "15pF", C0402, "XIN", "GND", "Crystal load capacitor, C0G", "Clock")
two("C17", "15pF", C0402, "XTAL_OUT", "GND", "Crystal load capacitor, C0G", "Clock")

# ---- QSPI boot flash + BOOTSEL ---------------------------------------------------------------------------------
ic("U4", "W25Q16JVSS", "Memory_Flash", "W25Q16JVSS", "Package_SO:SOIC-8_5.23x5.23mm_P1.27mm", "W25Q16JVSSIQ",
   "https://www.winbond.com/hq/product/code-storage-flash-memory/serial-nor-flash/?__locale=en&partNo=W25Q16JV",
   {"~{CS}": "QSPI_SS", "DO(IO1)": "QSPI_SD1", "IO2": "QSPI_SD2", "GND": "GND", "DI(IO0)": "QSPI_SD0",
    "CLK": "QSPI_SCLK", "IO3": "QSPI_SD3", "VCC": "+3V3"},
   {"GND": "power_in", "VCC": "power_in", "~{CS}": "input", "CLK": "input", "DO(IO1)": "bidirectional",
    "DI(IO0)": "bidirectional", "IO2": "bidirectional", "IO3": "bidirectional"},
   "Boot flash", "16 Mbit QSPI NOR flash: the RP2040 boots from it")
two("C18", "100nF", C0402, "+3V3", "GND", "Flash decoupling", "Boot flash")
two("R7", "10k", R0402, "+3V3", "QSPI_SS", "Flash CS pull-up: keeps the flash deselected during reset", "Boot flash")
two("R8", "1k", R0402, "QSPI_SS", "BOOTSEL", "BOOTSEL series resistor (guide value)", "Boot flash")
two("SW1", "BOOTSEL", SW, "BOOTSEL", "GND", "Hold at reset/power-up for USB mass-storage boot", "Boot flash")

# ---- User LED, SWD and GPIO headers ----------------------------------------------------------------------------
two("R9", "330R", R0402, "LED", "LED_A", "LED current limit (~4 mA at 3.3 V)", "I/O")
comps.append(dict(ref="D1", value="LED green", footprint="LED_SMD:LED_0603_1608Metric", block="I/O",
                  description="User LED on GPIO25",
                  pins=[{"num": "1", "name": "K", "net": "GND", "type": "passive"},
                        {"num": "2", "name": "A", "net": "LED_A", "type": "passive"}]))
comps.append(dict(ref="J2", value="SWD", footprint="Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
                  block="I/O", description="Debug: SWCLK / GND / SWDIO",
                  pins={"1": "SWCLK", "2": "GND", "3": "SWDIO"}))
j3 = {"1": "+5V", "2": "GND", "3": "+3V3"}
j3.update({str(4 + i): f"GPIO{i}" for i in range(16)})
j3["20"] = "GND"
comps.append(dict(ref="J3", value="GPIO 0-15", block="I/O", description="GPIO0-15 and power",
                  footprint="Connector_PinHeader_2.54mm:PinHeader_1x20_P2.54mm_Vertical", pins=j3))
gp = [i for i in range(16, 30) if i != 25]
j4 = {"1": "GND"}
j4.update({str(2 + k): f"GPIO{i}" for k, i in enumerate(gp)})
j4.update({str(2 + len(gp)): "+3V3", str(3 + len(gp)): "GND"})
comps.append(dict(ref="J4", value="GPIO 16-29", block="I/O", description="GPIO16-24, GPIO26-29 (ADC0-3) and power",
                  footprint=f"Connector_PinHeader_2.54mm:PinHeader_1x{len(j4):02d}_P2.54mm_Vertical", pins=j4))

spec = {
    "project": "rp2040_minimal",
    "title": "RP2040 minimal board, USB-C",
    "rev": "A",
    "fab": "jlcpcb_2layer",
    "datasheet": GUIDE,
    "notes": ("USB-C (5.1k CC pull-downs, USBLC6 ESD, PTC) -> AP2112K-3.3 -> RP2040 with internal 1.1 V core "
              "regulator, 12 MHz crystal, W25Q16JV QSPI boot flash, BOOTSEL and RESET buttons, SWD header, LED on "
              "GPIO25, all other GPIOs on two headers. IC pin numbers come from the official KiCad symbols. Follows "
              "the minimal design in Raspberry Pi's 'Hardware design with RP2040'. Layout: keep the crystal and "
              "flash close to the RP2040, route USB D+/D- as a 90 ohm pair."),
    "components": comps,
}

if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "spec.json"
    out.write_text(json.dumps(spec, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"Wrote {out} ({len(comps)} components)")
