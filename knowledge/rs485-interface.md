<!-- kb {"topic": "RS-485 interface (THVD1410 and general practice)", "applies_to": "RS-?485|THVD14|MAX3?48[5-9]|SN75176|SP348|ISL83", "kind": ["schematic", "layout"], "sources": [
 {"id": "THVD1410-PP", "title": "TI THVD1410 product page (datasheet THVD14xx Rev. E, May 2019)", "url": "https://www.ti.com/product/THVD1410", "retrieved": "2026-12-08", "verified": true},
 {"id": "SLLA272", "title": "TI application report SLLA272 'The RS-485 Design Guide'", "url": "https://www.ti.com/lit/pdf/slla272", "retrieved": "2026-12-08", "verified": false, "note": "PDF could not be read on 2026-12-08: rules citing it are general practice, still to be confirmed from the document"}
]} -->
# RS-485

## Schematic
- [S] THVD1410: 3-5.5 V supply, half duplex, 500 kbps max, 1/8 unit load (up to 256 nodes), extended common-mode range +/-15 V. (src: THVD1410-PP sec. Features)
- [S] THVD1410 has open, short and idle-bus fail-safe built in: external fail-safe bias resistors are not needed for idle-bus detection. (src: THVD1410-PP sec. Features)
- [S] THVD1410 bus pins are rated +/-18 kV IEC 61000-4-2 contact and +/-4 kV IEC 61000-4-4 EFT; an external TVS (e.g. SM712) is still advisable for surge (IEC 61000-4-5) on long or outdoor cables. (src: THVD1410-PP sec. Features; surge advice unverified)
- [S] (unverified) Terminate with 120 ohm only at the two physical ends of the bus; nodes in between must not terminate. (src: SLLA272)
- [S] (unverified) Keep stubs short compared with the signal rise time; use daisy-chain topology, not star. (src: SLLA272)

## Layout
- [L] (unverified) Route A/B as a tightly coupled pair; place the TVS and termination close to the connector. (src: SLLA272)
