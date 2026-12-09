<!-- kb {"topic": "MAX98357A/B I2S Class-D amplifier (Analog Devices / Maxim)", "applies_to": "MAX98357", "kind": ["schematic", "layout"], "sources": [
 {"id": "MAX98357-DS", "title": "MAX98357A/MAX98357B datasheet 19-6779 Rev 7 (2/16)", "url": "https://www.analog.com/media/en/technical-documentation/data-sheets/MAX98357A-MAX98357B.pdf", "retrieved": "2026-12-09", "verified": true, "note": "text read from the Adafruit-hosted copy of the same revision (cdn-shop.adafruit.com/product-files/3006/), analog.com timed out"}
]} -->
# MAX98357A I2S Class-D amplifier

## Schematic
- [S] TQFN-16 pinout: 1 DIN, 2 GAIN_SLOT, 3/11/15 GND, 4 SD_MODE, 7/8 VDD, 9 OUTP, 10 OUTN, 14 LRCLK, 16 BCLK, 5/6/12/13 N.C.; EP is not internally connected, tie it to the ground plane for heat. (src: MAX98357-DS sec. Pin Description p.15)
- [S] VDD 2.5-5.5 V; absolute max 6 V on VDD, LRCLK, BCLK and DIN; all other pins (SD_MODE, GAIN_SLOT) max VDD + 0.3 V. (src: MAX98357-DS sec. Absolute Maximum Ratings / Electrical Characteristics)
- [S] Bypass VDD with 0.1 uF + 10 uF to GND; add bulk if the supply trace is long. (src: MAX98357-DS sec. Power-Supply Input)
- [S] Output power at VDD = 5 V: 4 ohm 3.2 W (10 % THD+N) / 2.5 W (1 %); 8 ohm 1.8 W / 1.4 W; at VDD = 3.7 V into 8 ohm only 0.93 W / 0.77 W. 3 W from a 1S cell needs a 4 ohm speaker AND a ~5 V boost rail. (src: MAX98357-DS sec. Electrical Characteristics, Output Power p.5)
- [S] SD_MODE: low = shutdown (0.6 uA); internal 100 k pull-down; channel set by the voltage: > 1.4 V left, 0.77-1.4 V right, 0.16-0.77 V (L+R)/2. From a 3.3 V push-pull GPIO use RLARGE = 634 k for (L+R)/2 mono or RSMALL = 210 k for right. (src: MAX98357-DS sec. SD_MODE and Shutdown Operation, Table 5, Table 6)
- [S] GAIN_SLOT sets gain re 2.1 dBV full scale: 100 k to GND 15 dB, GND 12 dB, open 9 dB, VDD 6 dB, 100 k to VDD 3 dB. (src: MAX98357-DS sec. Gain Selection, Table 8)
- [S] Speaker must have > 10 uH series inductance (filterless output); speaker terminals are a bridge-tied load, neither side may be grounded. (src: MAX98357-DS sec. Filterless Class D Operation)
- [S] No volume ramp on shutdown: ramp the digital data down before pulling SD_MODE low to avoid a pop. (src: MAX98357-DS sec. Click-and-Pop Suppression)

## Layout
- [L] Wide, low-resistance OUTP/OUTN, VDD and GND traces: 100 mohm of speaker trace loses ~5 % of 2 W into 4 ohm. Keep output trace capacitance low (adds VDD x 330 kHz x C quiescent current). (src: MAX98357-DS sec. Layout and Grounding)
- [L] Add ground fill around all signal traces on top and bottom layers. (src: MAX98357-DS sec. Layout and Grounding)
