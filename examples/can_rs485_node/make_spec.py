"""Builds examples/can_rs485_node/spec.json - industrial node: 12-24 V input with reverse-polarity protection, AP63205
buck to 5 V, AP2112K to 3.3 V, STM32F103C8 with CAN (SN65HVD230 + NUP2105L) and RS-485 (MAX3485).
IC pin numbers come from the official KiCad symbols (tools/specgen.py).

    python examples/can_rs485_node/make_spec.py
    hwtool generate examples/can_rs485_node/spec.json
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from specgen import Spec, R0402, C0402, C0805, SW, header  # noqa: E402

C1210 = "Capacitor_SMD:C_1210_3225Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
TB2 = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal"
TB3 = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-3-5.08_1x03_P5.08mm_Horizontal"
JUMPER = "Jumper:SolderJumper-2_P1.3mm_Open_TrianglePad1.0x1.5mm"
s = Spec()
PWR = "Power input"

# ---- 12-24 V input: fuse, series Schottky (reverse polarity), TVS ----------------------------------------------
s.conn("J1", "12-24V IN", TB2, {"1": "VIN_RAW", "2": "GND"}, "Supply input, 12-24 V DC", PWR)
s.two("F1", "1A", "Fuse:Fuse_1206_3216Metric", "VIN_RAW", "VIN_F", "Input fuse: 1206 fast-acting, rated >= 32 V",
      PWR)
s.conn("D1", "SS34", "Diode_SMD:D_SMA", [{"num": "1", "name": "K", "net": "+VIN", "type": "passive"},
                                         {"num": "2", "name": "A", "net": "VIN_F", "type": "passive"}],
       "Reverse-polarity protection: series Schottky, 40 V 3 A", PWR, mpn="SS34",
       datasheet="https://www.vishay.com/docs/88751/ss32.pdf")
s.conn("D2", "SMAJ33A", "Diode_SMD:D_SMA", [{"num": "1", "name": "K", "net": "+VIN", "type": "passive"},
                                            {"num": "2", "name": "A", "net": "GND", "type": "passive"}],
       "Surge clamp: 33 V standoff (24 V + 20 % margin)", PWR, mpn="SMAJ33A",
       datasheet="https://www.littelfuse.com/assetdocs/littelfuse-tvs-diode-smaj-datasheet")

# ---- AP63205 buck, 5 V (values from the AP6320x datasheet application, as in blocks/buck_5v_ap63205) ----------
BUCK = "5 V buck"
s.ic("U2", "AP63205WU-7", "Regulator_Switching", "AP63205WU", "Package_TO_SOT_SMD:TSOT-23-6", "AP63205WU-7",
     "https://www.diodes.com/assets/Datasheets/AP63200-AP63201-AP63203-AP63205.pdf",
     {"FB": "+5V", "EN": "+VIN", "IN": "+VIN", "GND": "GND", "SW": "BUCK_SW", "BST": "BUCK_BST"},
     {"FB": "input", "EN": "input", "IN": "power_in", "GND": "power_in", "SW": "power_out"}, BUCK,
     "2 A synchronous buck, fixed 5 V output, 3.8-32 V input")
s.conn("C1", "47uF 50V", "Capacitor_SMD:CP_Elec_8x10", [{"num": "1", "name": "+", "net": "+VIN", "type": "passive"},
                                                        {"num": "2", "name": "-", "net": "GND", "type": "passive"}],
       "Input bulk electrolytic, 50 V", BUCK)
s.two("C2", "10uF 50V X7R", C1210, "+VIN", "GND", "Buck input ceramic, at the IN pin", BUCK)
s.two("C3", "100nF 50V X7R", C0603, "+VIN", "GND", "Buck input HF decoupling",
      BUCK)
s.two("C4", "100nF 16V X7R", C0402, "BUCK_BST", "BUCK_SW", "Bootstrap capacitor (datasheet: 100 nF)", BUCK)
s.two("L1", "4.7uH", "Inductor_SMD:L_Taiyo-Yuden_NR-50xx", "BUCK_SW", "+5V", "Buck inductor, >= 3 A saturation",
      BUCK, mpn="NR5040T4R7N")
s.two("C5", "22uF 10V X5R", C0805, "+5V", "GND", "Buck output", BUCK)
s.two("C6", "22uF 10V X5R", C0805, "+5V", "GND", "Buck output", BUCK)

# ---- 3.3 V LDO --------------------------------------------------------------------------------------------------
s.ldo_3v3(block="3.3 V", ref="U5", cin="C19", cout="C20")

# ---- STM32F103C8 (as examples/stm32f103_usb, AN2586) ------------------------------------------------------------
MCU = "STM32"
porta = [f"PA{i}" for i in range(16)]
portb = [f"PB{i}" for i in range(16)]
nets = {p: "NC" for p in porta + portb}            # spare pins: not connected on this node
nets.update({"VDD": "+3V3", "VSS": "GND", "VBAT": "+3V3", "VDDA": "+3V3A", "VSSA": "GND", "NRST": "NRST",
             "BOOT0": "BOOT0", "PB2": "BOOT1", "PD0": "OSC_IN", "PD1": "OSC_OUT", "PC13": "LED_K", "PC14": "NC",
             "PC15": "NC", "PA13": "SWDIO", "PA14": "SWCLK",
             "PA11": "CAN_RX", "PA12": "CAN_TX",                          # CAN1 default pins
             "PA2": "RS485_TX", "PA3": "RS485_RX", "PA1": "RS485_DE"})    # USART2 + driver enable
types = {p: "bidirectional" for p in porta + portb}
types.update({"VDD": "power_in", "VSS": "power_in", "VBAT": "power_in", "VDDA": "power_in", "VSSA": "power_in",
              "NRST": "input", "BOOT0": "input", "PD0": "input", "PD1": "output", "PC13": "bidirectional",
              "PC14": "bidirectional", "PC15": "bidirectional"})
s.ic("U1", "STM32F103C8Tx", "MCU_ST_STM32F1", "STM32F103C8Tx", "Package_QFP:LQFP-48_7x7mm_P0.5mm",
     "STM32F103C8T6", "https://www.st.com/resource/en/datasheet/stm32f103c8.pdf", nets, types, MCU,
     "Cortex-M3 72 MHz with bxCAN and USART")
for i, n in enumerate(range(7, 10)):
    s.two(f"C{n}", "100nF", C0402, "+3V3", "GND", f"VDD decoupling ({i + 1} of 3)", MCU)
s.two("C10", "4.7uF", C0805, "+3V3", "GND", "VDD bulk (AN2586)", MCU)
s.two("C11", "100nF", C0402, "+3V3", "GND", "VBAT decoupling", MCU)
s.two("FB1", "600R@100MHz", "Inductor_SMD:L_0603_1608Metric", "+3V3", "+3V3A", "Ferrite bead: VDDA filter", MCU,
      mpn="BLM18KG601SN1D")
s.two("C12", "10nF", C0402, "+3V3A", "GND", "VDDA decoupling (AN2586)", MCU)
s.two("C13", "1uF", C0402, "+3V3A", "GND", "VDDA decoupling (AN2586)", MCU)
s.two("R3", "10k", R0402, "+3V3", "NRST", "NRST pull-up", MCU)
s.two("C14", "100nF", C0402, "NRST", "GND", "NRST filter (AN2586)", MCU)
s.two("SW1", "RESET", SW, "NRST", "GND", "Reset button", MCU)
s.two("R4", "10k", R0402, "BOOT0", "GND", "BOOT0 pull-down: boot from flash", MCU)
s.two("R5", "10k", R0402, "BOOT1", "GND", "BOOT1 (PB2) pull-down", MCU)
s.crystal("Y1", "8MHz", "OSC_IN", "OSC_OUT_X", "8 MHz, 3225, CL 10 pF (CAN needs an accurate clock)", "Clock")
s.two("R6", "220R", R0402, "OSC_OUT", "OSC_OUT_X", "HSE drive-level resistor (AN2867)", "Clock")
s.two("C15", "15pF", C0402, "OSC_IN", "GND", "Crystal load capacitor, C0G", "Clock")
s.two("C16", "15pF", C0402, "OSC_OUT_X", "GND", "Crystal load capacitor, C0G", "Clock")

# NUP2105L: the KiCad symbol names both line pins "K", so its pins are written out (1 = K, 2 = K, 3 = A)
# ---- CAN: SN65HVD230 (3.3 V), NUP2105L bus TVS, switchable 120 ohm termination ----------------------------------
CAN = "CAN"
s.ic("U3", "SN65HVD230", "Interface_CAN_LIN", "SN65HVD230", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "SN65HVD230DR",
     "http://www.ti.com/lit/ds/symlink/sn65hvd230.pdf",
     {"D": "CAN_TX", "GND": "GND", "VCC": "+3V3", "R": "CAN_RX", "Vref": "NC", "CANL": "CANL", "CANH": "CANH",
      "Rs": "CAN_RS"},
     {"D": "input", "GND": "power_in", "VCC": "power_in", "R": "output", "Rs": "input", "CANL": "bidirectional",
      "CANH": "bidirectional"}, CAN, "3.3 V CAN transceiver, 1 Mbit/s")
s.two("C17", "100nF", C0402, "+3V3", "GND", "Transceiver decoupling", CAN)
s.two("R7", "10k", R0402, "CAN_RS", "GND", "Rs slope control (10k = moderate slew, lower EMI)", CAN)
s.comps.append({"ref": "D3", "value": "NUP2105L", "footprint": "Package_TO_SOT_SMD:SOT-23", "mpn": "NUP2105LT1G",
                "datasheet": "https://www.onsemi.com/pub_link/Collateral/NUP2105L-D.PDF", "block": CAN,
                "description": "CAN bus TVS, both lines to GND (pins from the KiCad NUP2105L symbol)",
                "pins": [{"num": "1", "name": "K", "net": "CANH", "type": "passive"},
                         {"num": "2", "name": "K", "net": "CANL", "type": "passive"},
                         {"num": "3", "name": "A", "net": "GND", "type": "passive"}]})
s.two("R8", "120R", "Resistor_SMD:R_0805_2012Metric", "CANH", "CAN_TERM", "Bus termination (only at the ends)", CAN)
s.two("JP1", "CAN term", JUMPER, "CAN_TERM", "CANL", "Close to terminate the CAN bus at this node", CAN)
s.conn("J2", "CAN", TB3, {"1": "CANH", "2": "CANL", "3": "GND"}, "CAN bus", CAN)

# ---- RS-485: MAX3485 (3.3 V half duplex), fail-safe bias, switchable termination --------------------------------
RS = "RS-485"
s.ic("U4", "MAX3485", "Interface_UART", "MAX3485", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "MAX3485ESA+",
     "https://www.analog.com/media/en/technical-documentation/data-sheets/285012fe.pdf",
     {"RO": "RS485_RX", "~{RE}": "RS485_DE", "DE": "RS485_DE", "DI": "RS485_TX", "GND": "GND", "A": "RS485_A",
      "B": "RS485_B", "VCC": "+3V3"},
     {"RO": "output", "~{RE}": "input", "DE": "input", "DI": "input", "GND": "power_in", "VCC": "power_in",
      "A": "bidirectional", "B": "bidirectional"}, RS, "3.3 V half-duplex RS-485; DE and /RE tied: one pin turns "
     "the bus around")
s.two("C18", "100nF", C0402, "+3V3", "GND", "Transceiver decoupling", RS)
s.two("R9", "10k", R0402, "RS485_DE", "GND", "DE pull-down: receive while the MCU is in reset", RS)
s.two("R10", "680R", R0402, "+3V3", "RS485_A", "Fail-safe bias: A high when the bus is idle", RS)
s.two("R11", "680R", R0402, "RS485_B", "GND", "Fail-safe bias: B low when the bus is idle", RS)
s.two("R12", "120R", "Resistor_SMD:R_0805_2012Metric", "RS485_A", "RS485_TERM", "Bus termination", RS)
s.two("JP2", "RS485 term", JUMPER, "RS485_TERM", "RS485_B", "Close to terminate the RS-485 bus at this node", RS)
s.conn("J3", "RS-485", TB3, {"1": "RS485_A", "2": "RS485_B", "3": "GND"}, "RS-485 bus", RS)

# ---- LED, SWD ---------------------------------------------------------------------------------------------------
s.two("R13", "1k", R0402, "+3V3", "LED_A", "LED current limit; PC13 sinks", "I/O")
s.led("D4", "LED_A", "LED_K", "Status LED, on when PC13 is low", "I/O")
s.conn("J4", "SWD", header(5), {"1": "+3V3", "2": "SWDIO", "3": "SWCLK", "4": "NRST", "5": "GND"},
       "Debug: 3V3 / SWDIO / SWCLK / NRST / GND", "I/O")

if __name__ == "__main__":
    s.write({"project": "can_rs485_node", "title": "Industrial CAN + RS-485 node, 12-24 V", "rev": "A",
             "fab": "jlcpcb_2layer", "datasheet": "https://www.st.com/resource/en/datasheet/stm32f103c8.pdf",
             "notes": ("12-24 V terminal -> fuse -> SS34 series Schottky (reverse polarity) -> SMAJ33A -> AP63205 "
                       "buck 5 V -> AP2112K 3.3 V -> STM32F103C8 (AN2586 support parts, 8 MHz HSE). CAN1 on PA11/PA12 "
                       "-> SN65HVD230 with NUP2105L TVS and a solder-jumper 120 ohm terminator; USART2 PA2/PA3 + DE "
                       "on PA1 -> MAX3485 with fail-safe bias and a solder-jumper terminator. IC pin numbers come from the official KiCad symbols.")},
            Path(__file__).resolve().parent, sys.argv)
