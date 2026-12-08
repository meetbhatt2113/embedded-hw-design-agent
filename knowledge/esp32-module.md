<!-- kb {"topic": "ESP32 module (ESP32-WROOM-32 / -32E / WROVER)", "applies_to": "ESP32-WROOM|ESP32-WROVER|ESP32-SOLO|ESP32-MINI|ESP-WROOM|\\bESP32\\b", "kind": ["schematic", "layout"], "sources": [
 {"id": "ESP-SCH", "title": "Espressif ESP32 Hardware Design Guidelines - Schematic Checklist", "url": "https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32/schematic-checklist.html", "retrieved": "2026-12-08", "verified": true, "note": "no version on the page; footer (c) 2023-2026"},
 {"id": "ESP-PCB", "title": "Espressif ESP32 Hardware Design Guidelines - PCB Layout Design", "url": "https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32/pcb-layout-design.html", "retrieved": "2026-12-08", "verified": true}
]} -->
# ESP32 module

Scope: the guide is written for the ESP32 chip and its reference designs; module-specific pin levels and antenna
keep-out dimensions must be checked in the module datasheet (e.g. ESP32-WROOM-32E datasheet).

## Schematic
- [S] Supply 3.3 V with at least 500 mA available; at least 10 uF at the main power entrance, plus an ESD diode there. (src: ESP-SCH sec. Power Supply)
- [S] 0.1 uF close to the digital supply pins; 10 uF on the analog rail together with the 1 uF capacitors. (src: ESP-SCH sec. Digital Power Supply / Analog Power Supply)
- [S] CHIP_PU (EN) reset RC: R = 10 kohm, C = 1 uF (adjust to the supply ramp); CHIP_PU must not be left floating. (src: ESP-SCH sec. Chip Power-up and Reset Timing)
- [S] Slow or unstable supplies (battery charging, frequent power cycling, solar): the RC alone may fail; use a supply supervisor with a threshold around 3.0 V. (src: ESP-SCH sec. Chip Power-up and Reset Timing)
- [S] Boot strapping: GPIO0 = 1 and GPIO2 = 0 for normal boot; GPIO0 = 0 and GPIO2 = 0 for UART download. Place a pull-up on GPIO0; do not put large capacitors on GPIO0 (it may enter download mode). (src: ESP-SCH sec. Strapping Pins)
- [S] MTDI (GPIO12) selects the VDD_SDIO (flash) voltage: MTDI = 1 gives 1.8 V. Do not pull it high on 3.3 V flash modules. (src: ESP-SCH sec. Digital Power Supply)
- [S] Internal defaults at power-up: GPIO0 and MTDO weak pull-up, GPIO2 and GPIO5 weak pull-down. (src: ESP-SCH sec. GPIO)
- [S] UART0 (U0TXD GPIO1, U0RXD GPIO3) is the download/log port; add a 499 ohm series resistor on U0TXD. (src: ESP-SCH sec. UART)

## Layout
- [L] Module PCB antenna: place it outside the base board, with the antenna feed point close to the board edge. If it cannot overhang, keep the feed point as close to the edge as possible and cut the base board on both sides of and below the antenna; never place the module in the middle of the board. (src: ESP-PCB sec. General Principles of PCB Layout for Modules)
- [L] Keep at least 15 mm clearance around the antenna in all directions in the housing. (src: ESP-PCB sec. General Principles of PCB Layout for Modules)
- [L] Keep USB, USB-to-serial chips, UART lines, crystals and fast clocks as far as possible from the antenna. (src: ESP-PCB sec. RF Layout on Four-layer PCB)
- [L] 3.3 V main power trace >= 25 mil, VDD3P3 traces >= 20 mil; a 10 uF capacitor where the power trace enters the chip. (src: ESP-PCB sec. Power Supply)
- [L] Ground pads make full contact with the ground pour (not via traces); chip ground pad with at least nine vias to the ground plane. (src: ESP-PCB sec. Power Supply)
- [L] Keep U0TXD/U0RXD traces short, surrounded by ground copper with stitching vias; the U0TXD series resistor close to the chip. (src: ESP-PCB sec. UART)
