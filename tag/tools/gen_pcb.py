"""Generate tag/tag.kicad_pcb: outline, placement, routing, zones.

Run with KiCad's bundled Python (needs the pcbnew module):
    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/gen_pcb.py

The netlist comes from the schematic (kicad-cli), so footprints stay linked
to their symbols and "Update PCB from Schematic" keeps working.

Stackup: 4 layers. F.Cu = parts + signals + GND pour, In1 = solid GND,
In2 = VCC plane, B.Cu = a few signals + GND pour, coin holder (THT) on the
back. Board coordinates below are local (mm), with origin = coin centre and
+y = toward the bottom edge; the antenna edge is the top edge.
"""
import math
import os
import re
import subprocess
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, "..", "tag"))
SCH = os.path.join(PROJ, "tag.kicad_sch")
PCB = os.path.join(PROJ, "tag.kicad_pcb")
KICAD = r"C:/Program Files/KiCad/10.0"
CLI = os.path.join(KICAD, "bin", "kicad-cli.exe")
FPLIBS = {
    "tag": os.path.join(PROJ, "lib", "tag.pretty"),
}
STOCK_FP = os.path.join(KICAD, "share", "kicad", "footprints")

OX, OY = 100.0, 100.0          # page offset for local (0, 0)
X0, X1 = -14.0, 11.7           # board extent (local)
Y0, Y1 = -15.0, 11.7
R_TOP, R_BOT = 1.0, 6.0        # corner radii

SIG, PWR, THIN = 0.15, 0.3, 0.12
VIA_D, VIA_H = 0.5, 0.3


def mm(v):
    return pcbnew.FromMM(v)


def P(x, y):
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))


def local(v):
    return pcbnew.ToMM(v.x) - OX, pcbnew.ToMM(v.y) - OY


# ------------------------------------------------------------ netlist
def read_netlist():
    out = os.path.join(os.environ.get("TEMP", "."), "tag_gen.net")
    subprocess.run([CLI, "sch", "export", "netlist", SCH, "-o", out], check=True, capture_output=True)
    t = open(out, encoding="utf8").read()
    comps = {}
    for blk in re.split(r"\n\t\t\(comp\n", t[t.index("(components"):t.index("(libparts")])[1:]:
        ref = re.search(r'\(ref "([^"]+)"', blk)[1]
        comps[ref] = {
            "value": re.search(r'\(value "([^"]*)"', blk)[1],
            "footprint": re.search(r'\(footprint "([^"]*)"', blk)[1],
            "tstamp": re.search(r'\(tstamps "([^"]+)"', blk)[1],
            "fields": dict(re.findall(r'\(field\s*\(name "([^"]+)"\)\s*"([^"]*)"\)', blk)),
        }
    nets = {}
    for blk in re.split(r"\n\t\t\(net\n", t[t.index("\t(nets"):])[1:]:
        name = re.search(r'\(name "([^"]+)"', blk)[1]
        nets[name] = re.findall(r'\(ref "([^"]+)"\)\s*\(pin "([^"]+)"\)', blk)
    return comps, nets


def load_fp(fpid):
    lib, name = fpid.split(":")
    path = FPLIBS.get(lib) or os.path.join(STOCK_FP, lib + ".pretty")
    fp = pcbnew.FootprintLoad(path, name)
    if fp is None:
        sys.exit(f"footprint not found: {fpid}")
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp


# ------------------------------------------------------------ builder
class Builder:
    def __init__(self):
        self.b = pcbnew.BOARD()
        self.b.SetCopperLayerCount(4)
        self.nets = {}
        self.fps = {}

    def net(self, name):
        if name not in self.nets:
            n = pcbnew.NETINFO_ITEM(self.b, name)
            self.b.Add(n)
            self.nets[name] = n
        return self.nets[name]

    def place(self, ref, comp, x, y, rot=0, back=False):
        fp = load_fp(comp["footprint"])
        fp.SetReference(ref)
        fp.SetValue(comp["value"])
        if comp["tstamp"]:                      # board-only footprints (tooling holes) have no symbol
            fp.SetPath(pcbnew.KIID_PATH("/" + comp["tstamp"]))
            fp.SetSheetname("Root")
            fp.SetSheetfile("tag.kicad_sch")
        for k, v in comp["fields"].items():
            if k in ("LCSC", "MPN"):
                fp.SetField(k, v)
                fld = fp.GetField(k)
                if fld:
                    fld.SetVisible(False)
                    fld.SetLayer(pcbnew.F_Fab)
        self.b.Add(fp)
        fp.SetPosition(P(x, y))
        fp.SetOrientationDegrees(rot)
        if back:
            fp.Flip(P(x, y), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        fp.Reference().SetVisible(False)   # tiny board: no ref silk (assembly uses the CPL file)
        self.fps[ref] = fp
        return fp

    def pad(self, ref, num):
        for p in self.fps[ref].Pads():
            if p.GetNumber() == num:
                return p
        raise KeyError(f"{ref}.{num}")

    def pxy(self, ref, num):
        return local(self.pad(ref, num).GetPosition())

    def track(self, pts, net, w=SIG, layer=pcbnew.F_Cu):
        pts = [self.pxy(*p) if isinstance(p[0], str) else p for p in pts]
        for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(self.b)
            t.SetStart(P(xa, ya))
            t.SetEnd(P(xb, yb))
            t.SetWidth(mm(w))
            t.SetLayer(layer)
            t.SetNet(self.net(net))
            self.b.Add(t)

    def via(self, x, y, net):
        v = pcbnew.PCB_VIA(self.b)
        v.SetPosition(P(x, y))
        v.SetViaType(pcbnew.VIATYPE_THROUGH)
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        v.SetDrill(mm(VIA_H))
        v.SetWidth(mm(VIA_D))
        v.SetNet(self.net(net))
        self.b.Add(v)
        return (x, y)

    def edge_seg(self, a, b):
        s = pcbnew.PCB_SHAPE(self.b, pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(P(*a))
        s.SetEnd(P(*b))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(mm(0.1))
        self.b.Add(s)

    def edge_arc(self, c, r, a0):
        """Quarter arc centred at c, radius r, starting at angle a0 (deg, y-down), sweeping +90."""
        s = pcbnew.PCB_SHAPE(self.b, pcbnew.SHAPE_T_ARC)
        s.SetCenter(P(*c))
        s.SetStart(P(c[0] + r * math.cos(math.radians(a0)), c[1] + r * math.sin(math.radians(a0))))
        s.SetArcAngleAndEnd(pcbnew.EDA_ANGLE(90, pcbnew.DEGREES_T), True)
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(mm(0.1))
        self.b.Add(s)

    def outline(self):
        rt, rb = R_TOP, R_BOT
        self.edge_seg((X0 + rt, Y0), (X1 - rt, Y0))
        self.edge_arc((X1 - rt, Y0 + rt), rt, 270)
        self.edge_seg((X1, Y0 + rt), (X1, Y1 - rb))
        self.edge_arc((X1 - rb, Y1 - rb), rb, 0)
        self.edge_seg((X1 - rb, Y1), (X0 + rb, Y1))
        self.edge_arc((X0 + rb, Y1 - rb), rb, 90)
        self.edge_seg((X0, Y1 - rb), (X0, Y0 + rt))
        self.edge_arc((X0 + rt, Y0 + rt), rt, 180)

    def outline_poly(self, inset=0.0, steps=8):
        pts = []

        def arc(cx, cy, r, a0):
            for i in range(steps + 1):
                a = math.radians(a0 + 90 * i / steps)
                pts.append((cx + (r - inset) * math.cos(a), cy + (r - inset) * math.sin(a)))
        arc(X1 - R_TOP, Y0 + R_TOP, R_TOP, 270)
        arc(X1 - R_BOT, Y1 - R_BOT, R_BOT, 0)
        arc(X0 + R_BOT, Y1 - R_BOT, R_BOT, 90)
        arc(X0 + R_TOP, Y0 + R_TOP, R_TOP, 180)
        return pts

    def zone(self, layer, net, priority=0, name=""):
        z = pcbnew.ZONE(self.b)
        z.SetLayer(layer)
        z.SetNet(self.net(net))
        z.SetZoneName(name or f"{net} {self.b.GetLayerName(layer)}")
        ol = z.Outline()
        ol.NewOutline()
        for x, y in self.outline_poly():
            ol.Append(mm(OX + x), mm(OY + y))
        z.SetMinThickness(mm(0.2))
        z.SetLocalClearance(mm(0.2))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(mm(0.2))
        z.SetThermalReliefSpokeWidth(mm(0.25))
        z.SetAssignedPriority(priority)
        self.b.Add(z)

    def text(self, s, x, y, size=0.7, layer=pcbnew.F_SilkS, rot=0):
        t = pcbnew.PCB_TEXT(self.b)
        t.SetText(s)
        t.SetPosition(P(x, y))
        t.SetLayer(layer)
        t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
        t.SetTextThickness(mm(size * 0.15))
        t.SetTextAngleDegrees(rot)
        if layer == pcbnew.B_SilkS:
            t.SetMirrored(True)
        self.b.Add(t)


# ------------------------------------------------------------ stitching helpers
def fence_points(B, inset, pitch):
    """Evenly spaced points along the board outline, inset from the edge."""
    poly = B.outline_poly(inset=inset, steps=16)
    poly.append(poly[0])
    pts, carry = [], 0.0
    for (xa, ya), (xb, yb) in zip(poly, poly[1:]):
        seg = math.hypot(xb - xa, yb - ya)
        d = pitch - carry
        while d <= seg:
            t = d / seg
            pts.append((xa + (xb - xa) * t, ya + (yb - ya) * t))
            d += pitch
        carry = seg - (d - pitch)
    # the outline arcs are inset by `inset`; straight edges need it applied too
    out = []
    for x, y in pts:
        x = min(max(x, X0 + inset), X1 - inset)
        y = min(max(y, Y0 + inset), Y1 - inset)
        out.append((x, y))
    return out


def inside(poly, x, y):
    """Even-odd point-in-polygon test."""
    hit = False
    for (xa, ya), (xb, yb) in zip(poly, poly[1:] + poly[:1]):
        if (ya > y) != (yb > y) and x < xa + (y - ya) * (xb - xa) / (yb - ya):
            hit = not hit
    return hit


def _seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def clear_for_via(B, x, y, keepout, clearance=0.25):
    r = VIA_D / 2
    kx0, ky0, kx1, ky1 = keepout
    if kx0 - r - 0.3 < x < kx1 + r + 0.3 and y < ky1 + r + 0.3:
        return False
    for t in B.b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            vx, vy = local(t.GetPosition())
            if math.hypot(x - vx, y - vy) < r + t.GetWidth(pcbnew.F_Cu) / 1e6 / 2 + clearance:
                return False
        else:
            ax, ay = local(t.GetStart())
            bx, by = local(t.GetEnd())
            if _seg_dist(x, y, ax, ay, bx, by) < r + pcbnew.ToMM(t.GetWidth()) / 2 + clearance:
                return False
    for fp in B.b.GetFootprints():
        for p in fp.Pads():
            bb = p.GetBoundingBox()
            x0, y0 = local(bb.GetOrigin())
            x1, y1 = local(bb.GetEnd())
            dx = max(x0 - x, 0, x - x1)
            dy = max(y0 - y, 0, y - y1)
            # NPTH (tooling / Tag-Connect holes) carry a copper keep-out ring: stay further away
            extra = 0.45 if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH else 0.0
            if math.hypot(dx, dy) < r + clearance + extra:
                return False
    return True


# ------------------------------------------------------------ design
def build():
    comps, nets = read_netlist()
    B = Builder()
    for name, nodes in nets.items():
        if not name.startswith("unconnected"):
            B.net(name)

    CX, CY = (X0 + X1) / 2, Y0 + 7.5            # module centre: antenna edge flush with top edge
    B.place("U1", comps["U1"], CX, CY, rot=180)
    # holder on the back; coin centre = local (0, 0)
    B.place("BT1", comps["BT1"], -2.362, 0.106, rot=0, back=True)
    B.place("J1", comps["J1"], 8.6, -11.3, rot=90)
    B.place("J2", comps["J2"], -12.7, -13.5, rot=0)
    B.place("C3", comps["C3"], 5.2, -10.3, rot=0)
    B.place("R1", comps["R1"], 5.8, -1.8, rot=0)
    B.place("LED1", comps["LED1"], 6.28, 2.6, rot=90)
    B.place("D1", comps["D1"], -9.5, 3.0, rot=180)
    B.place("C1", comps["C1"], -2.0, 3.5, rot=0)
    B.place("C2", comps["C2"], -2.0, 5.5, rot=0)

    # JLCPCB PCBA tooling holes (1.152 mm NPTH, board-only footprints, not in BOM/CPL).
    # Two in diagonally opposite corners plus a third, asymmetric so the board can't be
    # loaded rotated. All in empty copper, clear of traces, pads, the antenna keep-out and,
    # on the back, the coin-holder body (r = 11.29 mm round local (0, 0)).
    TOOLING = (("TH1", -7.9, -13.7),     # top-left: right of the J2 labels, left of U1's courtyard
               ("TH2", 9.7, 7.8),        # bottom-right: diagonal from TH1, just outside the holder body
               ("TH3", -11.0, 8.0))      # bottom-left
    for ref, x, y in TOOLING:
        B.place(ref, {"footprint": "tag:ToolingHole_JLC_1.152mm", "value": "ToolingHole",
                      "tstamp": None, "fields": {}}, x, y)

    # assign pad nets from the schematic netlist
    for name, nodes in nets.items():
        for ref, pin in nodes:
            for p in B.fps[ref].Pads():
                if p.GetNumber() == pin:
                    p.SetNet(B.net(name))

    B.outline()

    def u(x, y):
        """U1 local (module footprint) coords -> board local (module rotated 180)."""
        return (CX - x, CY - y)

    # ---------------- U1 GND: channel vias for 12/14, EGP vias, EAGP vias, edge-row 53, 26/30 escapes
    for pin, lx in (("12", -1.0), ("14", 1.0)):
        v = B.via(*u(lx, 1.75), "GND")
        B.track([B.pxy("U1", pin), v], "GND")
    egp_vias = [u(1.725, -2.925), u(-1.725, -2.925), u(1.725, -0.625), u(-1.725, -0.625)]
    for v in egp_vias:
        B.via(*v, "GND")
    # tie each EGP via to its neighbouring EGP pads
    for vx, vy in ((1.725, -2.925), (-1.725, -2.925), (1.725, -0.625), (-1.725, -0.625)):
        sx = 1 if vx > 0 else -1
        neigh = [(0.575 * sx, vy), (vx, vy + 1.15)]
        if vy > -2:
            neigh.append((vx, vy - 1.15))
        for nx, ny in neigh:
            B.track([u(vx, vy), u(nx, ny)], "GND", w=0.25)
    # pins 26 / 30 escape inward between inner-row pads to the EGP corner vias
    for pin, gx, vx in (("26", 2.2, 1.725), ("30", -2.2, -1.725)):
        px, py = B.pxy("U1", pin)
        B.track([(px, py), u(gx, -5.0), u(gx, -3.6), u(vx, -2.925)], "GND", w=THIN)
    # pin 53 (outer row) escapes off the module edge
    x53, y53 = B.pxy("U1", "53")
    B.track([(x53, y53), (x53, 0.9)], "GND")
    B.via(x53, 0.9, "GND")
    # antenna ground pads (EAGP): one via between each pair, outside the keep-out
    for lx in (4.35, -4.35):
        vx, vy = u(lx, 5.575)
        B.via(vx, vy, "GND")
        B.track([u(lx, 4.3), (vx, vy), u(lx, 6.85)], "GND", w=0.3)
    # lateral GND pads 6, 2, 3 (XL1/XL2) -> vias just outside the module
    for pin in ("6", "2", "3"):
        px, py = B.pxy("U1", pin)
        B.track([(px, py), (px + 1.2, py)], "GND")
        B.via(px + 1.2, py, "GND")

    # ---------------- VCC: pins 9/10, C3, In2 via
    p9, p10 = B.pxy("U1", "9"), B.pxy("U1", "10")
    c3v = B.pxy("C3", "1")
    B.track([p10, (p10[0] + 0.9, p10[1]), (p10[0] + 0.9, c3v[1]), c3v], "VCC", w=PWR)
    B.track([p9, (p9[0] + 0.9, p9[1]), (p9[0] + 0.9, c3v[1])], "VCC", w=PWR)
    vv = B.via(c3v[0], c3v[1] + 1.0, "VCC")
    B.track([c3v, vv], "VCC", w=PWR)
    c3g = B.pxy("C3", "2")
    gv = B.via(c3g[0], c3g[1] + 1.0, "GND")
    B.track([c3g, gv], "GND", w=PWR)

    # ---------------- SWD: module channel vias -> B.Cu -> J1
    swclk_v = B.via(*u(-2.0, 1.75), "/SWDCLK")
    B.track([("U1", "11"), swclk_v], "/SWDCLK")
    swdio_v = B.via(*u(2.0, 1.75), "/SWDIO")
    B.track([("U1", "15"), swdio_v], "/SWDIO")
    p19 = B.pxy("U1", "19")
    rst_v = B.via(p19[0] - 1.3, p19[1], "/RESET_N")
    B.track([p19, rst_v], "/RESET_N")
    # J1 (rot 90): left column = 2 SWDIO, 4 SWCLK, 6 SWO (top -> bottom is 6,4,2 going north);
    # right column = 1 VCC, 3 RESET, 5 GND. Alignment holes: one below, two above.
    j = {n: B.pxy("J1", n) for n in "123456"}
    lx = j["2"][0] - 1.065                       # via column left of the pad array
    rx = j["1"][0] + 1.015                       # power via column right of it
    jv_dio = B.via(lx, j["2"][1], "/SWDIO")
    jv_clk = B.via(lx, j["4"][1], "/SWDCLK")
    B.track([j["2"], jv_dio], "/SWDIO")
    B.track([j["4"], jv_clk], "/SWDCLK")
    # SWDCLK: north lane straight across
    B.track([swclk_v, (swclk_v[0], jv_clk[1]), jv_clk], "/SWDCLK", layer=pcbnew.B_Cu)
    # SWDIO: loops south of the SWDCLK via so the two never cross
    B.track([swdio_v, (swdio_v[0], -8.5), (lx - 0.7, -8.5), (lx - 0.7, jv_dio[1]), jv_dio], "/SWDIO", layer=pcbnew.B_Cu)
    # RESET: lane below the lower alignment hole, up the right side to a via beside pad 3
    rst_x = 10.9
    rst_jv = B.via(rst_x, j["3"][1], "/RESET_N")
    B.track([j["3"], rst_jv], "/RESET_N")
    B.track([rst_v, (rst_x, rst_v[1]), rst_jv], "/RESET_N", layer=pcbnew.B_Cu)
    # SWO on top: pin 8 east, up the left of J1, into pad 6
    p8 = B.pxy("U1", "8")
    B.track([p8, (6.4, p8[1]), (6.4, j["6"][1]), j["6"]], "/SWO")
    # J1 power pads -> plane vias on the right
    for n, net in (("1", "VCC"), ("5", "GND")):
        px, py = j[n]
        B.track([(px, py), B.via(rx, py, net)], net, w=0.25)

    # ---------------- LED
    B.track([("U1", "1"), ("R1", "1")], "/LED")
    B.track([("R1", "2"), ("LED1", "2")], "Net-(LED1-A)")
    lk = B.pxy("LED1", "1")
    B.track([lk, B.via(lk[0], lk[1] + 1.0, "GND")], "GND", w=0.25)

    # ---------------- Power: BT1+ -> D1 -> VCC, bulk caps
    bt_p = B.pxy("BT1", "1")
    d_a, d_k = B.pxy("D1", "2"), B.pxy("D1", "1")
    B.track([bt_p, (bt_p[0], d_a[1]), d_a], "/VBAT", w=PWR)
    B.track([d_k, B.via(d_k[0] + 1.3, d_k[1], "VCC")], "VCC", w=PWR)
    for c in ("C1", "C2"):
        a, k = B.pxy(c, "1"), B.pxy(c, "2")
        B.track([a, B.via(a[0] - 1.0, a[1], "VCC")], "VCC", w=PWR)
        B.track([k, B.via(k[0] + 1.0, k[1], "GND")], "GND", w=PWR)

    # ---------------- J2 edge pads -> U1 (columns step left so nothing crosses)
    jp = {n: B.pxy("J2", n) for n in "123456"}
    B.track([jp["1"], B.via(jp["1"][0] + 1.6, jp["1"][1], "VCC")], "VCC", w=PWR)
    B.track([jp["2"], B.via(jp["2"][0] + 1.6, jp["2"][1], "GND")], "GND", w=PWR)
    # Columns at 1.0 mm pitch: wide enough for the GND pour to fill between runs and for a
    # 0.5 mm via to sit in each gap (0.175 mm to each trace). TX is rightmost so nothing crosses.
    FAN = (("3", "22", "/UART_TX", -7.4), ("4", "23", "/UART_RX", -8.4),
           ("5", "24", "/GPIO_24", -9.4), ("6", "25", "/GPIO_25", -10.4))
    for n, pin, net, col in FAN:
        px, py = jp[n]
        ux, uy = B.pxy("U1", pin)
        B.track([(px, py), (col, py), (col, uy), (ux, uy)], net)

    # ---------------- VCC distribution: 0.3 mm traces on In2 (In2 is otherwise a GND pour).
    # In2 carries no other traces, so the trunk only has to dodge through-vias.
    # Tree (no loops, so In2's GND pour isn't cut into a ring):
    #   J2.1 -> down x = XL -> east along y = YB -> up x = C3 via -> C3 (ties to U1 pins 9/10 on F.Cu)
    #   branch off that riser at y = YJ -> east -> up x = XR -> J1.1
    #   stubs from the YB bus to D1 (cathode) and C1/C2.
    vcc = {
        "J2": (jp["1"][0] + 1.6, jp["1"][1]),
        "D1": (d_k[0] + 1.3, d_k[1]),
        "C1": (B.pxy("C1", "1")[0] - 1.0, B.pxy("C1", "1")[1]),
        "C2": (B.pxy("C2", "1")[0] - 1.0, B.pxy("C2", "1")[1]),
        "C3": vv,
        "J1": (rx, j["1"][1]),
    }
    # XL runs down the far-left strip (under the J2 pads, which are top-only) so it stays
    # clear of the GPIO fan-out and its GND vias, then jogs in above BT1's pin 1 at y = YJOG.
    XL, YJOG, XJ = -11.9, -1.6, -9.0
    YB, XR, YJ = 2.0, 9.6, -7.6             # YJ clears the J1 alignment hole and pin-6 GND via
    In2 = pcbnew.In2_Cu
    xc3 = vcc["C3"][0]
    B.track([vcc["J2"], (XL, vcc["J2"][1]), (XL, YJOG), (XJ, YJOG), (XJ, YB), (xc3, YB)], "VCC", w=PWR, layer=In2)
    B.track([(xc3, YB), vcc["C3"]], "VCC", w=0.25, layer=In2)   # squeezes past the pin 2/3/6 GND vias
    B.track([(xc3, YJ), (XR, YJ), (XR, vcc["J1"][1]), vcc["J1"]], "VCC", w=PWR, layer=In2)
    B.track([(vcc["D1"][0], YB), vcc["D1"]], "VCC", w=PWR, layer=In2)
    B.track([(vcc["C1"][0], YB), vcc["C1"], vcc["C2"]], "VCC", w=PWR, layer=In2)

    # ---------------- zones: GND on all four layers
    B.zone(pcbnew.F_Cu, "GND")
    B.zone(pcbnew.In1_Cu, "GND")
    B.zone(pcbnew.In2_Cu, "GND")
    B.zone(pcbnew.B_Cu, "GND")

    # ---------------- GND stitching: perimeter fence (~3 mm pitch, < lambda/20 at 2.4 GHz)
    # plus a few vias in the voids between the UART/GPIO runs. Each candidate is
    # collision-checked against every pad, track, via and hole, and the antenna keep-out.
    keepout = (CX - 4.0, Y0, CX + 4.0, Y0 + 3.1)

    def place(cands, clearance, label):
        added = [(x, y) for x, y in cands if clear_for_via(B, x, y, keepout, clearance) and B.via(x, y, "GND")]
        print(f"{label}: {len(added)} of {len(cands)} placed; skipped {[c for c in cands if c not in added]}")

    # 1) GPIO fan-out: between J2 pad rows, in each column gap, and beside the module pads
    #    between the horizontal runs (the return-path vias closest to U1). Tighter clearance
    #    (0.16 mm, above the 0.15 mm Power netclass) because these sit between 1 mm-pitch runs.
    cols = [c for *_, c in FAN]
    fan = [(-11.2, -8.5), (-11.2, -6.5), (-11.2, -4.5)]                      # between J2 rows
    fan += [((cols[0] + cols[1]) / 2, -6.2), ((cols[1] + cols[2]) / 2, -4.6),
            ((cols[2] + cols[3]) / 2, -3.1)]                                  # column gaps
    fan += [(-6.6, -4.3), (-6.6, -3.3), (-6.6, -2.3)]                         # beside U1 pins 22-25
    place(fan, 0.16, "fan-out vias")

    # 2) perimeter fence (~3 mm pitch, < lambda/20 at 2.4 GHz)
    place(fence_points(B, inset=0.9, pitch=3.0), 0.25, "fence vias")

    # 3) light interior grid (~4 mm) to tie the four GND layers together across the board,
    #    skipping the module footprint (it has its own pad vias) and the antenna keep-out
    inner = B.outline_poly(inset=1.0, steps=16)
    grid = [(x, y) for x in [X0 + 2.0 + 4.0 * i for i in range(7)] for y in [Y0 + 2.0 + 4.0 * k for k in range(7)]
            if inside(inner, x, y) and not (CX - 5.6 < x < CX + 5.6 and y < 0.6)]
    place(grid, 0.25, "grid vias")

    # ---------------- silk
    for n, lab in zip("123456", ("VCC", "GND", "TX", "RX", "P0.30", "P0.04")):
        x, y = jp[n]
        B.text(lab, x + 2.9, y, size=0.8)
    B.text("RadarGun tag", -2.0, 8.6, size=0.8)
    B.text("CR2032", 0.0, 0.0, size=1.2, layer=pcbnew.B_SilkS)

    # Zone filling crashes in standalone pcbnew scripts; fill with
    # `kicad-cli pcb drc --refill-zones --save-board` instead.
    pcbnew.SaveBoard(PCB, B.b)
    print("wrote", PCB)


if __name__ == "__main__":
    build()
