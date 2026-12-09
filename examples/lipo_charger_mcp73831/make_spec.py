"""Builds examples/lipo_charger_mcp73831/spec.json - single-cell Li-Po / Li-ion charger from USB-C, after the
MCP73831 datasheet's typical application. IC pin numbers come from the official KiCad symbols (tools/specgen.py).

    python examples/lipo_charger_mcp73831/make_spec.py
    hwtool generate examples/lipo_charger_mcp73831/spec.json
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from specgen import Spec, R0402, C0805, header  # noqa: E402

DS = "https://ww1.microchip.com/downloads/en/DeviceDoc/20001984g.pdf"
s = Spec()

# ---- USB-C, power only (5 V sink) -------------------------------------------------------------------------------
s.ic("J1", "USB_C_Receptacle_PowerOnly_6P", "Connector", "USB_C_Receptacle_PowerOnly_6P",
     "Connector_USB:USB_C_Receptacle_GCT_USB4125-xx-x-0190_6P_TopMnt_Horizontal", "USB4125-GF-A",
     "https://gct.co/files/drawings/usb4125.pdf",
     {"GND": "GND", "VBUS": "VBUS", "CC1": "CC1", "CC2": "CC2", "SHIELD": "GND"}, {}, "USB-C input",
     "5 V input (connector pins are passive)")
s.two("R1", "5.1k", R0402, "CC1", "GND", "CC1 pull-down: sink, up to 900 mA / 1.5 A from a Type-C source",
      "USB-C input")
s.two("R2", "5.1k", R0402, "CC2", "GND", "CC2 pull-down (separate resistor per CC pin)", "USB-C input")
s.two("F1", "PTC 750mA", "Fuse:Fuse_1206_3216Metric", "VBUS", "+5V", "Resettable fuse: hold above the 500 mA "
      "charge current", "USB-C input", mpn="1206L075/16WR")
s.conn("D3", "SMAJ5.0A", "Diode_SMD:D_SMA", [{"num": "1", "name": "K", "net": "VBUS", "type": "passive"},
                                             {"num": "2", "name": "A", "net": "GND", "type": "passive"}],
       "TVS on VBUS at the connector, before the fuse (5 V standoff)", "USB-C input", mpn="SMAJ5.0A",
       datasheet="https://www.littelfuse.com/assetdocs/littelfuse-tvs-diode-smaj-datasheet")

# ---- MCP73831-2 charger: 4.20 V regulation, Ireg = 1000 V / Rprog ------------------------------------------------
s.ic("U1", "MCP73831-2-OT", "Battery_Management", "MCP73831-2-OT", "Package_TO_SOT_SMD:SOT-23-5",
     "MCP73831T-2ACI/OT", DS,
     {"V_{DD}": "+5V", "V_{SS}": "GND", "V_{BAT}": "VBAT", "PROG": "PROG", "STAT": "STAT"},
     {"V_{DD}": "power_in", "V_{SS}": "power_in", "V_{BAT}": "power_out", "PROG": "passive", "STAT": "tri_state"},
     "Charger", "Linear Li-Po charger, 4.20 V; 500 mA set by R3")
s.two("C1", "4.7uF", C0805, "+5V", "GND", "Charger input capacitor (datasheet: 4.7 uF), 10 V X5R", "Charger")
s.two("C2", "4.7uF", C0805, "VBAT", "GND", "Charger output capacitor (datasheet: 4.7 uF), 10 V X5R", "Charger")
s.two("R3", "2k", R0402, "PROG", "GND", "Charge current: 1000 V / 2 kohm = 500 mA", "Charger")
s.two("R4", "1k", R0402, "+5V", "CHG_A", "Charge LED current limit (~3 mA)", "Charger")
s.led("D1", "CHG_A", "STAT", "Charging: on while STAT pulls low", "Charger", colour="red")
s.two("R5", "1k", R0402, "STAT", "DONE_A", "Done LED current limit (~3 mA)", "Charger")
s.led("D2", "DONE_A", "GND", "Charge done: on when STAT drives high (both LEDs off when STAT is hi-Z)", "Charger")

# ---- Battery and output -----------------------------------------------------------------------------------------
s.conn("J2", "Battery", "Connector_JST:JST_PH_B2B-PH-K_1x02_P2.00mm_Vertical",
       {"1": "VBAT", "2": "GND"}, "1-cell Li-Po with protection circuit, JST PH (check the pack's polarity!)",
       "Battery")
s.conn("J3", "Output", header(3), {"1": "+5V", "2": "VBAT", "3": "GND"},
       "USB 5 V, battery and ground to the load board", "Battery")

if __name__ == "__main__":
    s.write({"project": "lipo_charger_mcp73831", "title": "Li-Po charger MCP73831, USB-C", "rev": "A",
             "fab": "jlcpcb_2layer", "datasheet": DS,
             "notes": ("USB-C power-only sink (5.1k CC), PTC, SMAJ5.0A TVS -> MCP73831-2 linear charger (4.20 V, "
                       "500 mA via 2k PROG), 4.7 uF in/out, charging and done LEDs on STAT, JST PH battery connector "
                       "for a protected 1-cell pack, output header. IC pin numbers come from the official KiCad "
                       "symbols. Follows the MCP73831 datasheet typical application. Thermal: (5 - 3.7) V x 0.5 A = "
                       "0.65 W in SOT-23-5; the charger folds back current when hot - give U1 copper area.")},
            Path(__file__).resolve().parent, sys.argv)
