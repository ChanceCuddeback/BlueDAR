"""Generate the KiCad symbol + footprint for the u-blox NINA-B406-00B.

Pad geometry comes from the LCSC/EasyEDA footprint (C6614838), checked
against NINA-B40 datasheet UBX-19049405 Table 22. One correction applied:
the antenna-row pads (11-15) sit 8.925 mm from pin 1 per the datasheet
(EasyEDA had 9.0 mm). The antenna keep-out follows the NINA-B4 system
integration manual UBX-19052230 Figure 8: 8.0 mm wide x 3.1 mm deep, all
copper layers, module's antenna edge flush with the host board edge.

Run:  python tools/gen_nina_lib.py   (from tag/)
Writes tag/lib/tag.kicad_sym and tag/lib/tag.pretty/NINA-B406.kicad_mod
"""
import json
import math
import os
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "..", "tag", "lib")
PADS_JSON = os.path.join(HERE, "nina_b406_pads.json")

# ---------------------------------------------------------------- pinout
# (pin, name, electrical type, nRF52833 pin)
PINS = [
    ("1", "GPIO_1", "bidirectional", "P0.13"),
    ("2", "XL1/GPIO_2", "passive", "P0.00"),
    ("3", "XL2/GPIO_3", "passive", "P0.01"),
    ("4", "GPIO_4", "bidirectional", "P0.16"),
    ("5", "GPIO_5", "bidirectional", "P0.17"),
    ("6", "GND", "power_in", None),
    ("7", "GPIO_7", "bidirectional", "P1.01"),
    ("8", "SWO/GPIO_8", "bidirectional", "P1.00"),
    ("9", "VCC_IO", "power_in", None),
    ("10", "VCC", "power_in", None),
    ("11", "SWDCLK", "input", None),
    ("12", "GND", "power_in", None),
    ("13", "ANT", "no_connect", None),
    ("14", "GND", "power_in", None),
    ("15", "SWDIO", "bidirectional", None),
    ("16", "GPIO_16", "bidirectional", "P0.03"),
    ("17", "GPIO_17", "bidirectional", "P0.28"),
    ("18", "GPIO_18", "bidirectional", "P0.02"),
    ("19", "RESET_N", "bidirectional", "P0.18"),
    ("20", "GPIO_20", "bidirectional", "P0.31"),
    ("21", "GPIO_21", "bidirectional", "P0.23"),
    ("22", "GPIO_22", "bidirectional", "P1.05"),
    ("23", "GPIO_23", "bidirectional", "P0.29"),
    ("24", "GPIO_24", "bidirectional", "P0.30"),
    ("25", "GPIO_25", "bidirectional", "P0.04"),
    ("26", "GND", "power_in", None),
    ("27", "GPIO_27", "bidirectional", "P0.05"),
    ("28", "NFC1/GPIO_28", "bidirectional", "P0.09"),
    ("29", "NFC2/GPIO_29", "bidirectional", "P0.10"),
    ("30", "GND", "power_in", None),
    ("31", "VBUS", "power_in", None),
    ("32", "GPIO_32", "bidirectional", "P0.11"),
    ("33", "GPIO_33", "bidirectional", "P1.09"),
    ("34", "GPIO_34", "bidirectional", "P0.14"),
    ("35", "GPIO_35", "bidirectional", "P1.04"),
    ("36", "GPIO_36", "bidirectional", "P1.02"),
    ("37", "GPIO_37", "bidirectional", "P1.06"),
    ("38", "GPIO_38", "bidirectional", "P0.25"),
    ("39", "GPIO_39", "bidirectional", "P1.07"),
    ("40", "GPIO_40", "bidirectional", "P0.19"),
    ("41", "GPIO_41", "bidirectional", "P1.03"),
    ("42", "GPIO_42", "bidirectional", "P0.26"),
    ("43", "GPIO_43", "bidirectional", "P0.15"),
    ("44", "GPIO_44", "bidirectional", "P0.27"),
    ("45", "GPIO_45", "bidirectional", "P0.07"),
    ("46", "GPIO_46", "bidirectional", "P0.12"),
    ("47", "GPIO_47", "bidirectional", "P0.06"),
    ("48", "GPIO_48", "bidirectional", "P0.21"),
    ("49", "GPIO_49", "bidirectional", "P0.22"),
    ("50", "GPIO_50", "bidirectional", "P0.20"),
    ("51", "GPIO_51", "bidirectional", "P1.08"),
    ("52", "GPIO_52", "bidirectional", "P0.08"),
    ("53", "GND", "power_in", None),
    ("54", "USB_DP", "bidirectional", None),
    ("55", "USB_DM", "bidirectional", None),
    ("EGP", "GND", "power_in", None),
    ("EAGP", "GND", "power_in", None),
]
BYNUM = {p[0]: p for p in PINS}

LEFT = ["10", "9", "31", None, "19", "15", "11", None, "54", "55", "13", None,
        "2", "3", None, "1", "4", "5", "7", "8", "16", "17", "18", "20", "21"]
RIGHT = ["22", "23", "24", "25", "27", "28", "29", "32", "33", "34", "35", "36",
         "37", "38", "39", "40", "41", "42", "43", "44", "45", "46", "47", "48",
         "49", "50", "51", "52"]
BOTTOM = ["6", "12", "14", "26", "30", "53", "EGP", "EAGP"]

G = 2.54
U = lambda: str(uuid.uuid4())


def q(s):
    return '"' + s.replace('"', '\\"') + '"'


def pin_label(num):
    _, name, _, nrf = BYNUM[num]
    return f"{name}({nrf})" if nrf else name


def sym_pin(num, x, y, angle):
    _, _, etype, _ = BYNUM[num]
    return (f'\t\t\t(pin {etype} line (at {x:.2f} {y:.2f} {angle}) (length 2.54)\n'
            f'\t\t\t\t(name {q(pin_label(num))} (effects (font (size 1.27 1.27))))\n'
            f'\t\t\t\t(number {q(num)} (effects (font (size 1.27 1.27))))\n\t\t\t)\n')


def gen_symbol():
    rows = max(len(LEFT), len(RIGHT))
    half_w = 20.32
    top = (rows // 2) * G + G
    bot = top - (rows + 1) * G
    pins = []
    for i, n in enumerate(LEFT):
        if n:
            pins.append(sym_pin(n, -half_w - G, top - G * (i + 1), 0))
    for i, n in enumerate(RIGHT):
        pins.append(sym_pin(n, half_w + G, top - G * (i + 1), 180))
    x0 = -G * (len(BOTTOM) - 1) / 2
    for i, n in enumerate(BOTTOM):
        pins.append(sym_pin(n, x0 + i * G, bot - G, 90))
    props = [
        ("Reference", "U", 0, top + 2.54, False),
        ("Value", "NINA-B406-00B", 0, top + 0.6, False),
        ("Footprint", "tag:NINA-B406", 0, bot - 8, True),
        ("Datasheet", "https://www.u-blox.com/en/docs/UBX-19049405", 0, bot - 10, True),
        ("Description", "u-blox NINA-B406 Bluetooth 5.1 LE module, nRF52833, PCB trace antenna, open CPU", 0, bot - 12, True),
        ("MPN", "NINA-B406-00B", 0, bot - 14, True),
        ("LCSC", "C6614838", 0, bot - 16, True),
    ]
    out = ['(kicad_symbol_lib\n\t(version 20241209)\n\t(generator "tag_gen")\n\t(generator_version "1.0")\n',
           '\t(symbol "NINA-B406"\n\t\t(exclude_from_sim no)\n\t\t(in_bom yes)\n\t\t(on_board yes)\n']
    for name, val, x, y, hide in props:
        h = " (hide yes)" if hide else ""
        out.append(f'\t\t(property {q(name)} {q(val)} (at {x} {y:.2f} 0) (effects (font (size 1.27 1.27)){h}))\n')
    out.append('\t\t(property "ki_keywords" "BLE bluetooth nRF52833 u-blox AoA direction finding" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))\n')
    out.append('\t\t(symbol "NINA-B406_0_1"\n')
    out.append(f'\t\t\t(rectangle (start {-half_w} {top}) (end {half_w} {bot}) (stroke (width 0.254) (type default)) (fill (type background)))\n')
    out.append('\t\t)\n\t\t(symbol "NINA-B406_1_1"\n')
    out.extend(pins)
    out.append('\t\t)\n\t\t(embedded_fonts no)\n\t)\n)\n')
    return "".join(out)


# ------------------------------------------------------------- footprint
def gen_footprint():
    pads = json.load(open(PADS_JSON))
    L = []
    L.append('(footprint "NINA-B406"\n\t(version 20241229)\n\t(generator "tag_gen")\n\t(generator_version "1.0")\n\t(layer "F.Cu")\n')
    L.append('\t(descr "u-blox NINA-B406 (10x15 mm, PCB trace antenna). Antenna end (+Y) must be flush with the board edge. Keep-out per UBX-19052230 Fig. 8. Pads per UBX-19049405 Table 22.")\n')
    L.append('\t(tags "NINA-B4 NINA-B406 u-blox BLE module")\n')
    L.append('\t(property "Reference" "REF**" (at 0 -8.6 0) (layer "F.SilkS") (uuid "%s") (effects (font (size 0.8 0.8) (thickness 0.12))))\n' % U())
    L.append('\t(property "Value" "NINA-B406" (at 0 -1.2 0) (layer "F.Fab") (uuid "%s") (effects (font (size 0.8 0.8) (thickness 0.12))))\n' % U())
    L.append('\t(property "Datasheet" "https://www.u-blox.com/en/docs/UBX-19049405" (at 0 0 0) (layer "F.Fab") (hide yes) (uuid "%s") (effects (font (size 1 1))))\n' % U())
    L.append('\t(attr smd)\n')

    def line(layer, x1, y1, x2, y2, w):
        L.append(f'\t(fp_line (start {x1} {y1}) (end {x2} {y2}) (stroke (width {w}) (type solid)) (layer "{layer}") (uuid "{U()}"))\n')

    def rect(layer, x1, y1, x2, y2, w):
        L.append(f'\t(fp_rect (start {x1} {y1}) (end {x2} {y2}) (stroke (width {w}) (type solid)) (fill no) (layer "{layer}") (uuid "{U()}"))\n')

    # Fab outline + antenna region marker
    rect("F.Fab", -5, -7.5, 5, 7.5, 0.1)
    line("F.Fab", -5, 4.4, 5, 4.4, 0.1)
    L.append(f'\t(fp_text user "ANTENNA" (at 0 5.95 0) (layer "F.Fab") (uuid "{U()}") (effects (font (size 0.6 0.6) (thickness 0.1))))\n')
    L.append(f'\t(fp_text user "ANT EDGE = BOARD EDGE" (at 0 8.4 0) (layer "Cmts.User") (uuid "{U()}") (effects (font (size 0.5 0.5) (thickness 0.08))))\n')
    L.append(f'\t(fp_text user "${{REFERENCE}}" (at 0 1.6 0) (layer "F.Fab") (uuid "{U()}") (effects (font (size 0.8 0.8) (thickness 0.12))))\n')
    # Silk: outline around the pad field, kept clear of pads; nothing on the antenna end
    s = 5.11
    line("F.SilkS", -s, -7.61, s, -7.61, 0.12)
    line("F.SilkS", -s, -7.61, -s, -6.4, 0.12)
    line("F.SilkS", s, -7.61, s, -6.4, 0.12)
    L.append(f'\t(fp_circle (center -5.6 -5.7) (end -5.35 -5.7) (stroke (width 0.12) (type solid)) (fill yes) (layer "F.SilkS") (uuid "{U()}"))\n')
    # Courtyard
    rect("F.CrtYd", -5.25, -7.75, 5.25, 7.75, 0.05)

    for num, x, y, rot, w, h in pads:
        if num == "56":
            num = "EGP"
        elif num in ("57", "58", "59", "60"):
            num = "EAGP"
        elif num in ("11", "12", "13", "14", "15"):
            y = round(-5.7001 + 8.925, 4)  # datasheet R = 8.925 mm from pin 1
        # EasyEDA stores (w,h) then rotates; KiCad: give final size, no rotation
        if rot in (90, 270):
            w, h = h, w
        L.append(f'\t(pad "{num}" smd rect (at {x} {y}) (size {w} {h}) (layers "F.Cu" "F.Paste" "F.Mask") (uuid "{U()}"))\n')

    # Antenna keep-out (UBX-19052230 Fig. 8): 8.0 x 3.1 mm at the antenna end, all copper layers.
    L.append('\t(zone (net 0) (net_name "") (layers "*.Cu") (uuid "%s") (name "NINA antenna keep-out") (hatch edge 0.5)\n'
             '\t\t(connect_pads (clearance 0))\n\t\t(min_thickness 0.25)\n\t\t(filled_areas_thickness no)\n'
             '\t\t(keepout (tracks not_allowed) (vias not_allowed) (pads not_allowed) (copperpour not_allowed) (footprints allowed))\n'
             '\t\t(placement (enabled no) (sheetname ""))\n\t\t(fill (thermal_gap 0.5) (thermal_bridge_width 0.5))\n'
             '\t\t(polygon (pts (xy -4 4.4) (xy 4 4.4) (xy 4 7.5) (xy -4 7.5)))\n\t)\n' % U())
    L.append('\t(embedded_fonts no)\n)\n')
    return "".join(L)


def gen_battery():
    """Kinghelm KH-CR2032-2-1 (LCSC C5365915), THT CR2032 holder.

    Geometry from the EasyEDA official library footprint BAT-TH_KH-CR2032-2-1
    (JLCEDA/EasyEDA official library, https://easyeda.com): pins on 20.0 mm
    centres, 1.2 mm drill; round body r = 11.29 mm centred at (-2.36, -0.11)
    plus a contact tab at x = 8.2..11.2 mm, y = +/-3.6 mm. Pin 1 = +.
    """
    cx, cy, r = -2.362, -0.106, 11.29
    L = ['(footprint "BatteryHolder_Kinghelm_KH-CR2032-2-1"\n\t(version 20241229)\n\t(generator "tag_gen")\n\t(generator_version "1.0")\n\t(layer "F.Cu")\n',
         '\t(descr "Kinghelm KH-CR2032-2-1 CR2032 holder, THT, LCSC C5365915. Geometry: JLCEDA/EasyEDA official library (https://easyeda.com).")\n',
         '\t(tags "CR2032 coin cell battery holder")\n',
         f'\t(property "Reference" "REF**" (at {cx} {-r - 1.2:.2f} 0) (layer "F.SilkS") (uuid "{U()}") (effects (font (size 1 1) (thickness 0.15))))\n',
         f'\t(property "Value" "KH-CR2032-2-1" (at {cx} 0 0) (layer "F.Fab") (uuid "{U()}") (effects (font (size 1 1) (thickness 0.15))))\n',
         '\t(attr through_hole)\n']
    # body outline (fab), coin outline (fab), courtyard
    L.append(f'\t(fp_circle (center {cx} {cy}) (end {cx + r} {cy}) (stroke (width 0.1) (type solid)) (fill no) (layer "F.Fab") (uuid "{U()}"))\n')
    L.append(f'\t(fp_circle (center {cx} {cy}) (end {cx + 10} {cy}) (stroke (width 0.1) (type dash)) (fill no) (layer "F.Fab") (uuid "{U()}"))\n')
    L.append(f'\t(fp_rect (start 8.17 -3.62) (end 11.16 3.62) (stroke (width 0.1) (type solid)) (fill no) (layer "F.Fab") (uuid "{U()}"))\n')
    L.append(f'\t(fp_circle (center {cx} {cy}) (end {cx + r + 0.25} {cy}) (stroke (width 0.05) (type solid)) (fill no) (layer "F.CrtYd") (uuid "{U()}"))\n')
    L.append(f'\t(fp_rect (start 8.0 -3.87) (end 11.41 3.87) (stroke (width 0.05) (type solid)) (fill no) (layer "F.CrtYd") (uuid "{U()}"))\n')
    # silk: arc of the body away from the pads, plus "+" by pin 1
    L.append(f'\t(fp_arc (start {cx + r * math.cos(math.radians(150)):.3f} {cy - r * math.sin(math.radians(150)):.3f}) '
             f'(mid {cx:.3f} {cy - r:.3f}) (end {cx + r * math.cos(math.radians(30)):.3f} {cy - r * math.sin(math.radians(30)):.3f}) '
             f'(stroke (width 0.12) (type solid)) (layer "F.SilkS") (uuid "{U()}"))\n')
    L.append(f'\t(fp_text user "+" (at 10 -2.2 0) (layer "F.SilkS") (uuid "{U()}") (effects (font (size 1.2 1.2) (thickness 0.18))))\n')
    for num, x in (("1", 10.0), ("2", -10.0)):
        shape = "rect" if num == "1" else "circle"
        L.append(f'\t(pad "{num}" thru_hole {shape} (at {x} 0) (size 2.0 2.0) (drill 1.2) (layers "*.Cu" "*.Mask") (uuid "{U()}"))\n')
    L.append('\t(embedded_fonts no)\n)\n')
    return "".join(L)


def gen_edgepads(n=6, pitch=2.0, w=1.8, h=1.3):
    """Top-side SMD solder/pogo pads along a board edge (no through-holes: the coin holder is underneath)."""
    L = [f'(footprint "EdgePads_1x{n:02d}_P{pitch:.2f}mm"\n\t(version 20241229)\n\t(generator "tag_gen")\n\t(generator_version "1.0")\n\t(layer "F.Cu")\n',
         f'\t(descr "{n} SMD edge pads, {pitch} mm pitch, {w}x{h} mm, for wires or pogo pins")\n\t(tags "edge pads test points")\n',
         f'\t(property "Reference" "REF**" (at 0 -1.6 0) (layer "F.SilkS") (hide yes) (uuid "{U()}") (effects (font (size 0.8 0.8) (thickness 0.12))))\n',
         f'\t(property "Value" "EDGE" (at 0 {pitch * n:.2f} 0) (layer "F.Fab") (uuid "{U()}") (effects (font (size 0.8 0.8) (thickness 0.12))))\n',
         '\t(attr smd exclude_from_bom)\n',
         f'\t(fp_rect (start {-w / 2 - 0.25:.2f} {-h / 2 - 0.25:.2f}) (end {w / 2 + 0.25:.2f} {pitch * (n - 1) + h / 2 + 0.25:.2f}) '
         f'(stroke (width 0.05) (type solid)) (fill no) (layer "F.CrtYd") (uuid "{U()}"))\n']
    for i in range(n):
        L.append(f'\t(pad "{i + 1}" smd rect (at 0 {i * pitch:.2f}) (size {w} {h}) (layers "F.Cu" "F.Paste" "F.Mask") (uuid "{U()}"))\n')
    L.append('\t(embedded_fonts no)\n)\n')
    return "".join(L)


def gen_tooling_hole(drill=1.152, mask_margin=0.148, keepout_r=0.95):
    """JLCPCB PCBA tooling hole: 1.152 mm NPTH, solder mask opened 0.148 mm past the hole
    (https://jlcpcb.com/help/article/how-to-add-tooling-holes-for-pcb-assembly-order).
    Board-only (not in the schematic, BOM or position files). A round copper keep-out
    on every layer gives the isolation ring JLC asks for on inner layers."""
    L = ['(footprint "ToolingHole_JLC_1.152mm"\n\t(version 20241229)\n\t(generator "tag_gen")\n\t(generator_version "1.0")\n\t(layer "F.Cu")\n',
         '\t(descr "JLCPCB PCBA tooling hole, 1.152 mm NPTH, mask +0.148 mm, copper keep-out on all layers")\n',
         '\t(tags "tooling hole fiducial JLCPCB")\n',
         f'\t(property "Reference" "TH**" (at 0 -1.6 0) (layer "F.SilkS") (hide yes) (uuid "{U()}") (effects (font (size 0.8 0.8) (thickness 0.12))))\n',
         f'\t(property "Value" "ToolingHole" (at 0 1.6 0) (layer "F.Fab") (uuid "{U()}") (effects (font (size 0.8 0.8) (thickness 0.12))))\n',
         '\t(attr board_only exclude_from_pos_files exclude_from_bom)\n',
         f'\t(fp_circle (center 0 0) (end {keepout_r + 0.25:.3f} 0) (stroke (width 0.05) (type solid)) (fill no) (layer "F.CrtYd") (uuid "{U()}"))\n',
         f'\t(pad "" np_thru_hole circle (at 0 0) (size {drill} {drill}) (drill {drill}) (layers "*.Cu" "*.Mask") '
         f'(solder_mask_margin {mask_margin}) (uuid "{U()}"))\n']
    pts = " ".join(f"(xy {keepout_r * math.cos(2 * math.pi * i / 24):.4f} {keepout_r * math.sin(2 * math.pi * i / 24):.4f})" for i in range(24))
    L.append(f'\t(zone (net 0) (net_name "") (layers "*.Cu") (uuid "{U()}") (name "tooling hole isolation") (hatch edge 0.5)\n'
             '\t\t(connect_pads (clearance 0))\n\t\t(min_thickness 0.25)\n\t\t(filled_areas_thickness no)\n'
             '\t\t(keepout (tracks not_allowed) (vias not_allowed) (pads allowed) (copperpour not_allowed) (footprints allowed))\n'
             '\t\t(placement (enabled no) (sheetname ""))\n\t\t(fill (thermal_gap 0.5) (thermal_bridge_width 0.5))\n'
             f'\t\t(polygon (pts {pts}))\n\t)\n')
    L.append('\t(embedded_fonts no)\n)\n')
    return "".join(L)


if __name__ == "__main__":
    os.makedirs(os.path.join(LIB, "tag.pretty"), exist_ok=True)
    out = {
        "tag.kicad_sym": gen_symbol(),
        "tag.pretty/NINA-B406.kicad_mod": gen_footprint(),
        "tag.pretty/BatteryHolder_Kinghelm_KH-CR2032-2-1.kicad_mod": gen_battery(),
        "tag.pretty/EdgePads_1x06_P2.00mm.kicad_mod": gen_edgepads(),
        "tag.pretty/ToolingHole_JLC_1.152mm.kicad_mod": gen_tooling_hole(),
    }
    for name, text in out.items():
        with open(os.path.join(LIB, name), "w", newline="\n") as f:
            f.write(text)
    print("wrote", os.path.abspath(LIB))


