"""Generate tag/tag.kicad_sch (first pass) from a netlist description.

Connections are made with short wire stubs ending in a net label, power
symbol, or no-connect flag at each pin. That keeps the generator simple and
the result electrically unambiguous. Tidy the layout in Eeschema afterwards.

Run:  python tools/gen_schematic.py   (from tag/)
"""
import math
import os
import re
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.join(HERE, "..", "tag")
KICAD_SYM = r"C:/Program Files/KiCad/10.0/share/kicad/symbols"
ROOT_UUID = "cf335995-96fd-4af2-9995-5091a585a612"
STUB = 2.54

LIBS = {
    "Device": os.path.join(KICAD_SYM, "Device.kicad_sym"),
    "Connector": os.path.join(KICAD_SYM, "Connector.kicad_sym"),
    "Connector_Generic": os.path.join(KICAD_SYM, "Connector_Generic.kicad_sym"),
    "power": os.path.join(KICAD_SYM, "power.kicad_sym"),
    "tag": os.path.join(PROJ, "lib", "tag.kicad_sym"),
}

NS = uuid.UUID("6a1f6a52-3c1e-4b8e-9d0e-7a6a7a2c0b11")
_uid = [0]


def U():
    """Deterministic UUIDs so regenerating keeps the PCB linked to the schematic."""
    _uid[0] += 1
    return str(uuid.uuid5(NS, f"item{_uid[0]}"))


def sym_uuid(ref):
    return str(uuid.uuid5(NS, f"sym:{ref}"))


GRID = 1.27
g = lambda v: round(round(v / GRID) * GRID, 2)
_lib_text = {}


# --------------------------------------------------------- s-expr helpers
def block_at(text, start):
    """Return the balanced (...) block starting at text[start] == '('."""
    depth, i, n, in_str = 0, start, len(text), False
    while i < n:
        c = text[i]
        if in_str:
            if c == "\\":
                i += 1
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
        i += 1
    raise ValueError("unbalanced")


def lib_symbol(lib_id):
    lib, name = lib_id.split(":")
    if lib not in _lib_text:
        _lib_text[lib] = open(LIBS[lib], encoding="utf8").read()
    t = _lib_text[lib]
    m = re.search(r'\n\t\(symbol "%s"\n' % re.escape(name), t)
    if not m:
        raise KeyError(lib_id)
    blk = block_at(t, m.start() + 2)
    if "(extends" in blk:
        raise ValueError(f"{lib_id} is a derived symbol; use its base")
    # embedded copy is named "Lib:Name"; sub-units keep the bare name
    return blk.replace(f'(symbol "{name}"', f'(symbol "{lib_id}"', 1)


def lib_pins(lib_id):
    """{pin_number: (x, y, angle)} in library coordinates (y up)."""
    blk = lib_symbol(lib_id)
    pins = {}
    for m in re.finditer(r'\(pin \w+ \w+\s*\(at ([-\d.]+) ([-\d.]+) (\d+)\)', blk):
        tail = blk[m.end(): m.end() + 400]
        num = re.search(r'\(number "([^"]*)"', tail).group(1)
        pins[num] = (float(m[1]), float(m[2]), int(m[3]))
    return pins


# ---------------------------------------------------------------- model
class Sch:
    def __init__(self):
        self.items = []
        self.used = {}
        self.pwr_n = 0

    def _use(self, lib_id):
        if lib_id not in self.used:
            self.used[lib_id] = lib_symbol(lib_id)

    def symbol(self, lib_id, ref, value, x, y, rot=0, fields=None, ref_off=(0, -5), val_off=(0, 5),
               hide_ref=False, hide_val=False, in_bom=True, on_board=None):
        on_board = in_bom if on_board is None else on_board
        self._use(lib_id)
        x, y = g(x), g(y)
        fields = fields or {}
        pins = lib_pins(lib_id)
        props = [("Reference", ref, x + ref_off[0], y + ref_off[1], hide_ref),
                 ("Value", value, x + val_off[0], y + val_off[1], hide_val)]
        for k, v in fields.items():
            props.append((k, v, x, y, True))
        s = [f'\t(symbol\n\t\t(lib_id "{lib_id}")\n\t\t(at {x:.2f} {y:.2f} {rot})\n\t\t(unit 1)\n'
             f'\t\t(exclude_from_sim no)\n\t\t(in_bom {"yes" if in_bom else "no"})\n\t\t(on_board {"yes" if on_board else "no"})\n'
             f'\t\t(dnp no)\n\t\t(uuid "{sym_uuid(ref)}")\n']
        for k, v, px, py, hide in props:
            h = "\n\t\t\t\t(hide yes)" if hide else ""
            s.append(f'\t\t(property "{k}" "{v}"\n\t\t\t(at {px:.2f} {py:.2f} 0)\n\t\t\t(effects\n\t\t\t\t(font (size 1.27 1.27)){h}\n\t\t\t)\n\t\t)\n')
        for n in pins:
            s.append(f'\t\t(pin "{n}" (uuid "{U()}"))\n')
        s.append(f'\t\t(instances\n\t\t\t(project "tag"\n\t\t\t\t(path "/{ROOT_UUID}"\n\t\t\t\t\t(reference "{ref}")\n\t\t\t\t\t(unit 1)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n\t)\n')
        self.items.append("".join(s))
        return Placed(self, pins, x, y, rot)

    def wire(self, x1, y1, x2, y2):
        self.items.append(f'\t(wire (pts (xy {x1:.2f} {y1:.2f}) (xy {x2:.2f} {y2:.2f})) (stroke (width 0) (type default)) (uuid "{U()}"))\n')

    def label(self, name, x, y, out_ang):
        just = {0: "left bottom", 90: "left bottom", 180: "right bottom", 270: "right bottom"}[out_ang]
        self.items.append(f'\t(label "{name}" (at {x:.2f} {y:.2f} {out_ang}) (effects (font (size 1.27 1.27)) (justify {just})) (uuid "{U()}"))\n')

    def junction(self, x, y):
        self.items.append(f'\t(junction (at {x:.2f} {y:.2f}) (diameter 0) (color 0 0 0 0) (uuid "{U()}"))\n')

    def no_connect(self, x, y):
        self.items.append(f'\t(no_connect (at {x:.2f} {y:.2f}) (uuid "{U()}"))\n')

    def power(self, name, x, y, out_ang):
        # body of GND points "down" in lib (outward = 270), VCC/PWR_FLAG "up" (outward = 90)
        base = 270 if name == "GND" else 90
        rot = (out_ang - base) % 360
        self.pwr_n += 1
        self.symbol(f"power:{name}", f"#PWR{self.pwr_n:02d}", name, x, y, rot,
                    ref_off=(0, 0), val_off=self._val_off(out_ang), hide_ref=True, in_bom=False)

    def flag(self, x, y):
        self.pwr_n += 1
        self.symbol("power:PWR_FLAG", f"#FLG{self.pwr_n:02d}", "PWR_FLAG", x, y, 0,
                    ref_off=(0, 0), val_off=(0, -4), hide_ref=True, in_bom=False)

    @staticmethod
    def _val_off(a):
        return {270: (0, 6), 90: (0, -4), 0: (5, 0), 180: (-5, 0)}[a]

    def text(self, s, x, y):
        s = s.replace('"', '\\"').replace("\n", "\\n")
        self.items.append(f'\t(text "{s}" (exclude_from_sim no) (at {x:.2f} {y:.2f} 0) (effects (font (size 1.27 1.27)) (justify left bottom)) (uuid "{U()}"))\n')

    def write(self, path):
        out = ['(kicad_sch\n\t(version 20260306)\n\t(generator "eeschema")\n\t(generator_version "10.0")\n',
               f'\t(uuid "{ROOT_UUID}")\n\t(paper "A4")\n',
               '\t(title_block\n\t\t(title "RadarGun AoA tag")\n\t\t(rev "A")\n\t\t(comment 1 "NINA-B406 + CR2032, SWD via Tag-Connect TC2030-NL")\n\t)\n',
               '\t(lib_symbols\n']
        for blk in self.used.values():
            out.append("\t\t" + blk.replace("\n", "\n\t") + "\n")
        out.append('\t)\n')
        out.extend(self.items)
        out.append('\t(sheet_instances\n\t\t(path "/"\n\t\t\t(page "1")\n\t\t)\n\t)\n\t(embedded_fonts no)\n)\n')
        with open(path, "w", encoding="utf8", newline="\n") as f:
            f.write("".join(out))


class Placed:
    def __init__(self, sch, pins, x, y, rot):
        self.sch, self.pins, self.x, self.y, self.rot = sch, pins, x, y, rot

    def end(self, num):
        """(x, y, outward_angle) of a pin's connection point, schematic coords (y down)."""
        px, py, pa = self.pins[num]
        r = math.radians(self.rot)
        rx = px * math.cos(r) - py * math.sin(r)
        ry = px * math.sin(r) + py * math.cos(r)
        out = (pa + 180 + self.rot) % 360
        return round(self.x + rx, 2), round(self.y - ry, 2), out

    def _stub(self, num, length=STUB):
        x, y, a = self.end(num)
        dx = {0: length, 180: -length}.get(a, 0)
        dy = {90: -length, 270: length}.get(a, 0)
        self.sch.wire(x, y, x + dx, y + dy)
        return x + dx, y + dy, a

    def net(self, num, name, stub=STUB):
        x, y, a = self._stub(num, stub)
        if name in ("GND", "VCC"):
            self.sch.power(name, x, y, a)
        else:
            self.sch.label(name, x, y, a)

    def group(self, nums, name):
        """Tie same-net pins on one side together and hang a single power symbol off them."""
        ends = [self._stub(n) for n in nums]
        a = ends[0][2]
        horiz = a in (90, 270)  # pins point up/down -> stub ends lie in a row
        ends.sort(key=lambda e: e[0] if horiz else e[1])
        for (x1, y1, _), (x2, y2, _) in zip(ends, ends[1:]):
            self.sch.wire(x1, y1, x2, y2)
        for x, y, _ in ends[1:-1]:
            self.sch.junction(x, y)
        if horiz:
            x, y, _ = ends[len(ends) // 2]
            self.sch.power(name, x, y, a)
        else:
            x, y, _ = ends[0] if name != "GND" else ends[-1]
            self.sch.power(name, x, y, 90 if name != "GND" else 270)

    def wire_to(self, num, other, onum):
        x1, y1, _ = self.end(num)
        x2, y2, _ = other.end(onum)
        if x1 != x2 and y1 != y2:
            self.sch.wire(x1, y1, x2, y1)
            self.sch.wire(x2, y1, x2, y2)
        else:
            self.sch.wire(x1, y1, x2, y2)

    def nc(self, num):
        x, y, _ = self.end(num)
        self.sch.no_connect(x, y)


# --------------------------------------------------------------- design
def build():
    s = Sch()

    # ---- U1 NINA-B406
    u1 = s.symbol("tag:NINA-B406", "U1", "NINA-B406-00B", 160, 105,
                  fields={"Footprint": "tag:NINA-B406", "Datasheet": "https://www.u-blox.com/en/docs/UBX-19049405", "MPN": "NINA-B406-00B", "LCSC": "C6614838"},
                  ref_off=(0, -41), val_off=(0, -39))
    conn = {
        "10": "VCC", "9": "VCC",
        "2": "GND", "3": "GND",              # XL1/XL2 grounded: RC LF clock (SIM 1.9.2)
        "19": "RESET_N", "15": "SWDIO", "11": "SWDCLK", "8": "SWO",
        "1": "LED",
        "22": "UART_TX", "23": "UART_RX",    # same pins as C209 / EVK-NINA-B4 uart0
        "24": "GPIO_24", "25": "GPIO_25",    # spare, analog capable (P0.30 / P0.04)
        "6": "GND", "12": "GND", "14": "GND", "26": "GND", "30": "GND", "53": "GND",
        "EGP": "GND", "EAGP": "GND",
    }
    groups = [["10", "9"], ["2", "3"], ["6", "12", "14", "26", "30", "53", "EGP", "EAGP"]]
    grouped = {n for gp in groups for n in gp}
    for gp in groups:
        u1.group(gp, conn[gp[0]])
    for num in u1.pins:
        if num in grouped:
            continue
        if num in conn:
            u1.net(num, conn[num])
        else:
            u1.nc(num)

    # ---- Power: CR2032 -> D1 -> VCC, bulk caps
    s.text("POWER: CR2032 via series Schottky.\nD1 stops a probe that supplies VCC\nfrom back-feeding the coin cell.", 20, 22)
    bt1 = s.symbol("Device:Battery_Cell", "BT1", "CR2032", 25, 45,
                   fields={"Footprint": "tag:BatteryHolder_Kinghelm_KH-CR2032-2-1", "MPN": "KH-CR2032-2-1", "LCSC": "C5365915"},
                   ref_off=(5, -1), val_off=(5, 1.5))
    bt1.net("1", "VBAT")
    bt1.net("2", "GND")
    d1 = s.symbol("Device:D_Schottky", "D1", "B5819W", 50, 40, rot=180,
                  fields={"Footprint": "Diode_SMD:D_SOD-123", "MPN": "B5819W SL", "LCSC": "C8598"},
                  ref_off=(0, -4), val_off=(0, 4))
    d1.net("2", "VBAT")   # anode
    d1.net("1", "VCC")    # cathode
    caps = [("C1", "22u", "Capacitor_SMD:C_0603_1608Metric", "CL10A226MQ8NRNC", "C59461"),
            ("C2", "22u", "Capacitor_SMD:C_0603_1608Metric", "CL10A226MQ8NRNC", "C59461"),
            ("C3", "100n", "Capacitor_SMD:C_0402_1005Metric", "CL05B104KO5NNNC", "C1525")]
    for i, (ref, val, fp, mpn, lcsc) in enumerate(caps):
        c = s.symbol("Device:C", ref, val, 75 + 12 * i, 45,
                     fields={"Footprint": fp, "MPN": mpn, "LCSC": lcsc},
                     ref_off=(3, -1.5), val_off=(3, 1.5))
        c.net("1", "VCC")
        c.net("2", "GND")
    # power flags (VCC and GND are driven only by passive pins)
    for fx, net in ((g(25), "GND"), (g(45), "VCC")):
        fy = g(70)
        s.flag(fx, fy)
        s.wire(fx, fy, fx + 10.16, fy)
        s.power(net, fx + 10.16, fy, 270 if net == "GND" else 90)

    # ---- SWD: Tag-Connect TC2030-NL
    s.text("SWD: Tag-Connect TC2030-IDC-NL (pads only)", 20, 92)
    j1 = s.symbol("Connector:Conn_ARM_SWD_TagConnect_TC2030", "J1", "TC2030-NL", 40, 112,
                  fields={"Footprint": "Connector:Tag-Connect_TC2030-IDC-NL_2x03_P1.27mm_Vertical"},
                  ref_off=(-8, -12), val_off=(-8, 12), in_bom=False, on_board=True)
    swd = {"VCC": "VCC", "GND": "GND", "SWDIO": "SWDIO", "~{RESET}": "RESET_N", "SWCLK": "SWDCLK", "SWO": "SWO"}
    names = pin_names("Connector:Conn_ARM_SWD_TagConnect_TC2030")
    for num, nm in names.items():
        j1.net(num, swd[nm])

    # ---- Debug LED (active high)
    s.text("Debug LED (active high on GPIO_1 / P0.13). Red: Vf ~1.9 V works from a coin cell", 20, 140)
    r1 = s.symbol("Device:R", "R1", "1k", 35, 150, rot=90,
                  fields={"Footprint": "Resistor_SMD:R_0402_1005Metric", "MPN": "0402WGF1001TCE", "LCSC": "C11702"},
                  ref_off=(0, -3), val_off=(0, 3))
    led = s.symbol("Device:LED", "LED1", "red", 55, 150, rot=180,
                   fields={"Footprint": "LED_SMD:LED_0603_1608Metric", "MPN": "KT-0603R", "LCSC": "C2286"},
                   ref_off=(0, -4), val_off=(0, 4))
    r1.net("1", "LED")
    r1.wire_to("2", led, "2")  # R1 -> LED anode
    led.net("1", "GND")    # cathode

    # ---- Edge I/O
    s.text("Edge I/O (serial + spare GPIO).\nLogic level = VCC (2.0-3.3 V)", 225, 92)
    j2 = s.symbol("Connector_Generic:Conn_01x06", "J2", "EDGE", 240, 115,
                  fields={"Footprint": "tag:EdgePads_1x06_P2.00mm"},
                  ref_off=(0, -10), val_off=(0, 12), in_bom=False, on_board=True)
    for num, n in zip(["1", "2", "3", "4", "5", "6"], ["VCC", "GND", "UART_TX", "UART_RX", "GPIO_24", "GPIO_25"]):
        j2.net(num, n, stub=10.16 if n == "GND" else STUB)

    s.text("U1 notes: VBUS/USB/ANT unused. XL1/XL2 grounded (RC 32k clock).\n"
           "Antenna end of U1 flush with board edge; keep-out is in the footprint.", 120, 172)
    s.write(os.path.join(PROJ, "tag.kicad_sch"))


def pin_names(lib_id):
    blk = lib_symbol(lib_id)
    out = {}
    for m in re.finditer(r'\(name "([^"]*)"[\s\S]{0,200}?\(number "([^"]*)"', blk):
        out[m[2]] = m[1]
    return out


if __name__ == "__main__":
    build()
    print("wrote", os.path.abspath(os.path.join(PROJ, "tag.kicad_sch")))
