# RadarGun AoA tag

A cut-down custom tag based on the u-blox C209 (XPLR-AOA-3), meant to be as
small as one CR2032 cell allows. It runs a trimmed build of
[u-blox/c209-aoa-tag](https://github.com/u-blox/c209-aoa-tag) and is tracked
by the ANT-B10 anchor on the radar. The firmware is in
[`tag-software/`](tag-software/README.md) (Zephyr / NCS v3.4.0, flashed with
a Black Magic Probe through J1).

KiCad 10 project: `tag/` · project library: `tag/lib/` (made by
`tools/gen_nina_lib.py`) · fab: JLCPCB 4-layer, PCBA Standard tier, top-side SMT only.

## Design decisions

| Topic | Decision | Why |
|---|---|---|
| Power | CR2032 straight to VCC. No regulator. | NINA-B40 runs on 1.7–3.6 V, and VCC_IO is tied to VCC inside the module. |
| Probe power | B5819W Schottky (D1) in series with the battery only. TC2030 VCC connects straight to the VCC rail. | A probe that supplies VCC can't back-feed (charge) the coin cell, and a probe that only senses VTref still sees the rail. The diode drops about 0.1–0.25 V at tag currents. |
| Bulk caps | 2× 22 µF 0603 + 100 nF at the module | The coin cell's high internal resistance needs buffering for TX peaks (UBX-19052230 §2.2.1). |
| External flash | Leave it out | U9 is DNI on the C209. The firmware keeps its NVS in the nRF52833's internal flash. |
| 32 kHz clock | No crystal. Tie XL1/XL2 (pins 2/3) to GND. | The firmware uses the RC oscillator (`CONFIG_CLOCK_CONTROL_NRF_K32SRC_RC=y`), and the SIM §1.9.2 says to ground XL1/XL2 in that case. |
| USB | VBUS, USB_DP/DM not connected | Not used |
| SWD | Tag-Connect TC2030-IDC-NL pads: VCC, SWDIO, RESET_N, SWDCLK, GND, (SWO) | No part cost, small footprint. RESET_N has an internal pull-up. |
| Edge I/O | Pads for GND, VCC, UART TX, UART RX, plus 2 spare GPIO | The firmware's AT host is on uart0. Logic level equals VCC, which works with the Pi's 3.3 V UART. |
| Debug | One red LED + 1 kΩ | Keeps the firmware's LED code; the other LED nodes get stubbed in the devicetree. |
| Antenna | Antenna end flush with the board edge. 8.0 × 3.1 mm copper keep-out on all layers (in the footprint). GND strips down both sides to the 4 EAGP pads. | UBX-19052230 §2.6.2.1, Fig. 8 |

## Antenna compromises (accepted for size)

The integration manual recommends at least 10 mm of ground plane on each side
of the module, keeping tall or large parts 10 mm from the antenna, and 10 mm
between the antenna and the enclosure. A board the size of a coin cell can't
meet any of these. Expect some loss of range compared with the C209. Keep the
cell holder out of the antenna keep-out, and keep the enclosure plastic
(ABS/PC, no metallic paint).

## Parts (JLCPCB / LCSC)

| Ref | Part | MPN | LCSC | JLC type |
|---|---|---|---|---|
| U1 | BLE module | NINA-B406-00B | C6614838 | Extended |
| BT1 | CR2032 holder, THT, back side | Kinghelm KH-CR2032-2-1 | C5365915 | Extended (THT: hand-solder or JLC THT assembly) |
| D1 | Schottky 40 V 1 A, SOD-123 | B5819W SL | C8598 | Basic |
| C1, C2 | 22 µF 6.3 V X5R 0603 | CL10A226MQ8NRNC | C59461 | Basic |
| C3 | 100 nF 16 V X7R 0402 | CL05B104KO5NNNC | C1525 | Basic |
| R1 | 1 kΩ 1 % 0402 | 0402WGF1001TCE | C11702 | Basic |
| LED1 | Red LED 0603 (Vf 1.8–2.4 V; green needs ~3 V, too much for a coin cell behind D1) | Hubei KENTO KT-0603R | C2286 | Basic |
| J1 | SWD (TC2030-IDC-NL footprint, no part) | — | — | — |
| J2 | 6 SMD edge pads, 2.0 mm pitch (no part) | — | — | — |

## Pin map (U1 → net)

| NINA pin | nRF52833 | Net | Goes to |
|---|---|---|---|
| 1 GPIO_1 | P0.13 | LED | R1 → LED1 (active high) |
| 8 SWO/GPIO_8 | P1.00 | SWO | J1.6 |
| 11 / 15 / 19 | SWDCLK / SWDIO / P0.18 | SWDCLK / SWDIO / RESET_N | J1.4 / J1.2 / J1.3 |
| 22 GPIO_22 | P1.05 | UART_TX | J2.3 (same as the C209/EVK uart0 TX) |
| 23 GPIO_23 | P0.29 | UART_RX | J2.4 |
| 24 GPIO_24 | P0.30 | GPIO_24 | J2.5 (analog capable) |
| 25 GPIO_25 | P0.04 | GPIO_25 | J2.6 (analog capable) |
| 2, 3 XL1/XL2 | P0.00/P0.01 | GND | RC LF clock |
| 9, 10 | — | VCC | |
| all other GPIO, VBUS, USB, ANT | — | NC | |

J2 order: 1 VCC, 2 GND, 3 TX, 4 RX, 5 GPIO_24, 6 GPIO_25.

The datasheet says pins 22–25 are standard-drive, low-frequency GPIO, best kept
under 10 kHz. The C209 still runs its UART on 22/23 at 115200 baud, so we
follow it. If the UART proves flaky, move TX/RX to full-drive pins such as
GPIO_42/43/44.

## Board layout

- **Size and shape:** 25.7 × 26.7 mm, 4 layers. The top corners have a 1 mm radius and the bottom corners 6 mm, roughly following the cell.
- **Stackup:**
  - F.Cu: all SMD parts, signals, and a GND pour.
  - In1: solid GND.
  - In2: GND pour, plus VCC as a 0.3 mm trace tree with no loops. Tag currents are µA–mA, so a VCC plane bought nothing, and an extra ground layer helps the antenna counterpoise. It also gives the B.Cu SWD runs a ground reference.
  - B.Cu: GND pour, three SWD runs (SWDIO, SWDCLK, RESET_N), and the coin holder.
- **Coin holder:** BT1 (KH-CR2032-2-1, THT) is on the back, with the cell centred at local (0, 0). Hand-solder its 2 pins, or order JLCPCB THT assembly.
- **U1 placement:** rotated 180° so the antenna end is flush with the top edge. The 8 × 3.1 mm keep-out is clear on all four layers, with GND strips and a via down each side to the EAGP pads.
- **U1 ground escapes:**
  - Pins 12/14 and the SWD pins (11/15) drop to vias in the free channel between the antenna pad row and the inner pad ring.
  - Pins 26/30 escape inward with 0.12 mm traces to vias in the gaps of the centre (EGP) pad grid.
- **J1 (Tag-Connect TC2030-NL):** in the top-right corner. Its three alignment holes are all clear of the holder body, so the guide pins can pass through.
- **J2 edge pads:** 6 SMD pads at 2.0 mm pitch on the left edge (no through-holes, because the holder is underneath).
- **Tooling holes:** TH1–TH3, 1.152 mm non-plated JLCPCB PCBA tooling holes, are board-only footprints (`tag:ToolingHole_JLC_1.152mm`) at top-left, bottom-right and bottom-left. Each has a copper keep-out ring on every layer, and all three clear the coin holder's body on the back.
- **Rules:** JLCPCB 4-layer limits in `tag/tag.kicad_dru`.
  - Netclasses: Default is 0.15 mm track / 0.12 mm clearance. Power (VCC, GND, VBAT) is 0.3 mm. Vias are 0.3/0.5 mm.
  - No via-in-pad is used.
- **GPIO fan-out:** the J2 → U1 runs step down at 1.0 mm pitch, so the GND pour fills between them. Each gap gets a GND via: 3 between the J2 pad rows, 3 in the column gaps, and 3 right beside U1 pins 22–25.
- **Stitching:** all vias are through vias, tying F.Cu / In1 / In2 / B.Cu ground together.
  - A perimeter fence at ~3 mm pitch (under λ/20 at 2.4 GHz).
  - A ~4 mm interior grid outside the module footprint.
  - `gen_pcb.py` checks each candidate against every pad, track, via, hole and the antenna keep-out, and skips any that collide. Current count: fan-out 9/9, fence 19/31, grid 11/24.
- **Return paths:** every F.Cu signal has In1 (solid GND) directly below it, so voids in the top pour don't affect signal return.
- **Antenna compromise:** the cell's top edge is about 2 mm below the antenna keep-out. That's the size-vs-range trade-off accepted above.

## Regenerating

Run these from `tag/`:

```
python tools/gen_nina_lib.py                                   # library
python tools/gen_schematic.py                                  # tag/tag.kicad_sch
"C:/Program Files/KiCad/10.0/bin/python.exe" tools/gen_pcb.py  # tag/tag.kicad_pcb (needs pcbnew)
"C:/Program Files/KiCad/10.0/bin/kicad-cli.exe" pcb drc tag/tag.kicad_pcb --refill-zones --save-board --schematic-parity
python tools/make_fab.py                                       # fab/: Gerbers zip, JLC BOM + CPL (DRC-gated)
```

Order settings and the rotation checklist are in [fab/README.md](fab/README.md).

The PCB script reads the netlist from the schematic, so the footprints stay
linked to their symbols. Zones are filled by the `kicad-cli` step, because
filling them from a standalone pcbnew script crashes.

Once you start hand-editing either file in KiCad, stop running its generator,
because it overwrites the file.

Check stock at order time. Each Extended part adds JLCPCB's per-part feeder fee.
