"""Helpers for scripts that build reference-design specs (examples/*/make_spec.py).

IC pin NUMBERS are never typed in a reference design: `Spec.ic()` reads them by pin NAME from the official KiCad
symbol (the same reference `hwtool pins` checks against) and refuses a symbol pin that has no net.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from hwtool import libsym  # noqa: E402

R0402 = "Resistor_SMD:R_0402_1005Metric"
C0402 = "Capacitor_SMD:C_0402_1005Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
LED0603 = "LED_SMD:LED_0603_1608Metric"
SW = "Button_Switch_SMD:SW_SPST_TL3342"


def symbol_pins(lib, name):
    pins = libsym.pins_of(libsym.library(lib), name)
    if not pins:
        raise SystemExit(f"KiCad symbol {lib}:{name} not found (needs internet once, or a local KiCad install)")
    return pins


def header(n):
    return f"Connector_PinHeader_2.54mm:PinHeader_1x{n:02d}_P2.54mm_Vertical"


class Spec:
    def __init__(self):
        self.comps = []

    def ic(self, ref, value, lib, sym, footprint, mpn, datasheet, nets, types=None, block="", desc=""):
        """nets / types: {symbol pin name: net / pin type}. Every symbol pin needs a net ('NC' = no-connect)."""
        types = types or {}
        pins = []
        for num, name in sorted(symbol_pins(lib, sym).items(), key=lambda kv: (len(kv[0]), kv[0])):
            if name not in nets:
                raise SystemExit(f"{ref}: symbol pin {num} '{name}' has no net assigned")
            pins.append({"num": num, "name": name, "net": nets[name], "type": types.get(name, "passive")})
        self.comps.append(dict(ref=ref, value=value, footprint=footprint, mpn=mpn, datasheet=datasheet,
                               description=desc, block=block, pins=pins))

    def two(self, ref, value, footprint, a, b, desc, block, **kw):
        self.comps.append(dict(ref=ref, value=value, footprint=footprint, description=desc, block=block, nets=[a, b],
                               **kw))

    def led(self, ref, anode, cathode, desc, block, colour="green"):
        self.comps.append(dict(ref=ref, value=f"LED {colour}", footprint=LED0603, description=desc, block=block,
                               pins=[{"num": "1", "name": "K", "net": cathode, "type": "passive"},
                                     {"num": "2", "name": "A", "net": anode, "type": "passive"}]))

    def conn(self, ref, value, footprint, pins, desc, block, **kw):
        self.comps.append(dict(ref=ref, value=value, footprint=footprint, description=desc, block=block, pins=pins,
                               **kw))

    def crystal(self, ref, value, xin, xout, desc, block, mpn=None):
        """4-pad 3225 crystal, KiCad Crystal_GND24 symbol: pins 1/3 = crystal, 2/4 = case (GND)."""
        assert set(symbol_pins("Device", "Crystal_GND24")) == {"1", "2", "3", "4"}
        c = dict(ref=ref, value=value, footprint="Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm", description=desc,
                 block=block, pins=[{"num": "1", "name": "1", "net": xin, "type": "passive"},
                                    {"num": "2", "name": "2", "net": "GND", "type": "passive"},
                                    {"num": "3", "name": "3", "net": xout, "type": "passive"},
                                    {"num": "4", "name": "4", "net": "GND", "type": "passive"}])
        if mpn:
            c["mpn"] = mpn
        self.comps.append(c)

    def usb_c_data(self, block="USB-C and power", dp="USB_DP_C", dm="USB_DM_C"):
        """USB 2.0 device receptacle: 5.1k CC pull-downs, USBLC6 ESD on the data pair, PTC on VBUS -> +5V."""
        self.ic("J1", "USB_C_Receptacle_USB2.0_16P", "Connector", "USB_C_Receptacle_USB2.0_16P",
                "Connector_USB:USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal", "USB4105-GF-A",
                "https://gct.co/files/drawings/usb4105.pdf",
                {"GND": "GND", "VBUS": "VBUS", "CC1": "CC1", "CC2": "CC2", "D+": dp, "D-": dm, "SBU1": "NC",
                 "SBU2": "NC", "SHIELD": "GND"}, {}, block, "USB 2.0 device, 5 V sink (connector pins are passive)")
        self.two("R1", "5.1k", R0402, "CC1", "GND", "CC1 pull-down: UFP/sink advertisement", block)
        self.two("R2", "5.1k", R0402, "CC2", "GND", "CC2 pull-down (separate resistor per CC pin)", block)
        self.ic("U3", "USBLC6-2SC6", "Power_Protection", "USBLC6-2SC6", "Package_TO_SOT_SMD:SOT-23-6", "USBLC6-2SC6",
                "https://www.st.com/resource/en/datasheet/usblc6-2.pdf",
                {"I/O1": dp, "I/O2": dm, "GND": "GND", "VBUS": "VBUS"}, {"GND": "power_in", "VBUS": "power_in"},
                block, "USB data line ESD protection at the connector")
        self.two("F1", "PTC 500mA", "Fuse:Fuse_1206_3216Metric", "VBUS", "+5V", "Resettable fuse on VBUS", block,
                 mpn="1206L050YR")

    def ldo_3v3(self, block="USB-C and power", ref="U2", cin="C1", cout="C2"):
        """AP2112K-3.3 (600 mA) from +5V, enable tied to the input, 1 uF in / 10 uF out."""
        self.ic(ref, "AP2112K-3.3", "Regulator_Linear", "AP2112K-3.3", "Package_TO_SOT_SMD:SOT-23-5",
                "AP2112K-3.3TRG1", "https://www.diodes.com/assets/Datasheets/AP2112.pdf",
                {"VIN": "+5V", "GND": "GND", "EN": "+5V", "NC": "NC", "VOUT": "+3V3"},
                {"VIN": "power_in", "GND": "power_in", "EN": "input", "VOUT": "power_out"}, block,
                "600 mA LDO, 5 V -> 3.3 V")
        self.two(cin, "1uF", C0402, "+5V", "GND", "LDO input, 10 V X5R", block)
        self.two(cout, "10uF", C0805, "+3V3", "GND", "LDO output / 3V3 bulk, 10 V X5R", block)

    def write(self, spec, here, argv):
        spec["components"] = self.comps
        out = Path(argv[1]) if len(argv) > 1 else Path(here) / "spec.json"
        out.write_text(json.dumps(spec, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"Wrote {out} ({len(self.comps)} components)")
