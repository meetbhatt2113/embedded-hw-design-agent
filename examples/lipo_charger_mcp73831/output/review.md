# Hardware Design Review - lipo_charger_mcp73831

_Generated 2026-12-09 11:33 by hwtool 0.7.0 | fab profile: `jlcpcb_2layer`_

| Source | Format | Contents |
|---|---|---|
| `examples/lipo_charger_mcp73831/spec.json` | spec | 15 components, 10 nets |

## Summary

| Errors | Warnings | Info | Waived | Verdict |
|---|---|---|---|---|
| 0 | 0 | 3 | 0 | **No automated issues found** |

## Findings

| # | Severity | Rule | Issue | Where |
|---|---|---|---|---|
| 1 | INFO | B010 | 5 part(s) not in the parts library | D1, F1, J2, J3, U1 |
| 2 | INFO | B015 | 3 part(s) in the library but not yet verified | D2, D3, J1 |
| 3 | INFO | S009 | Connector J1: 2 signal(s) without ESD protection | J1, CC1, CC2 |

## Details and fixes

### 1. [INFO] B010 - 5 part(s) not in the parts library
- **Parts:** D1, F1, J2, J3, U1
- **Problem:** D1 (LED red), F1 (1206L075/16WR), J2 (Battery), J3 (Output), U1 (MCP73831T-2ACI/OT)
- **Fix:** Prefer library parts. For new parts: `hwtool parts import <spec.json>`, verify the pinout, then approve.

### 2. [INFO] B015 - 3 part(s) in the library but not yet verified
- **Parts:** D2, D3, J1
- **Problem:** D2, D3, J1
- **Fix:** Have someone check pinout and footprint against the datasheet, then `hwtool parts approve <MPN> --by <name>`.

### 3. [INFO] S009 - Connector J1: 2 signal(s) without ESD protection
- **Parts:** J1
- **Nets:** CC1, CC2
- **Problem:** Nets: CC1, CC2. Fine for internal board-to-board links; not for external user-facing connectors.
- **Fix:** For external connectors add TVS/ESD diodes at the connector and/or series resistors (22-100 ohm) on I/O lines.

## Manual review checklist (not machine-checkable - the reviewer agent covers these)
- Pin numbers / pin functions of every IC match the datasheet (and the footprint pad numbering)
- Footprints match the exact package & MPN (SOT-23 pinout variants, QFN exposed pad, connector mating side)
- Voltage levels between ICs are compatible (3.3 V vs 5 V I/O, level shifters where needed)
- Absolute-max ratings: capacitor voltage rating (>= 1.5-2x rail; MLCC DC-bias derating), resistor power, diode current
- Power budget: regulator dissipation (Vin-Vout) x I, thermal pad, current rating of connectors/fuses
- Reverse-polarity, over-voltage and inrush protection on the power input
- Programming / debug access (SWD/JTAG/UART + BOOT/RESET), test points on rails and key signals
- Strapping pins at correct levels during boot (ESP32 GPIO0/2/12/15, STM32 BOOT0, etc.)
- Analog: ADC reference filtering, separate AGND return, anti-alias RC
- RF: antenna keep-out (no copper under module antenna), 50 ohm feed, matching network
- Layout: return paths over solid GND, no splits under high-speed signals, thermal vias, creepage/clearance for HV
