"""
Parametric ergonomic pistol-style grip with a tongue-mount socket.

Mates to a 40 (fore-aft) x 20 (tall) x 14.5 (thick) tongue, retained by
4x M3 socket head cap screws entering from the left and right through
counterbored clearance holes.

Exports STEP (AP214) for SolidWorks/Fusion/Onshape + STL for print checks.
All dimensions in millimetres.

    pip install cadquery && python3 ergonomic_grip.py
"""

import math
import cadquery as cq
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.ShapeFix import ShapeFix_Shape
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib

# ----------------------------------------------------------------------------
# GRIP PARAMETERS
# ----------------------------------------------------------------------------

GRIP_LENGTH   = 118.0   # along the grip axis; the socket eats the top ~20 mm
GRIP_ANGLE    = 18.0    # deg, rake of grip axis aft of vertical (17-23 typical)
WIDTH_SCALE   = 1.00    # global lateral scale (hand size adjust)
DEPTH_SCALE   = 1.00    # global fore-aft scale
SE_EXP        = 2.6     # superellipse exponent: 2.0 = ellipse, 4+ = rounded rect

FINGER_GROOVES  = False
GROOVE_DEPTH    = 1.8
GROOVE_RADIUS   = 13.0
GROOVE_STATIONS = [0.36, 0.57, 0.78]   # fraction of GRIP_LENGTH from the top

BOTTOM_EDGE_R = 2.0     # break on the base pad; 0 disables

# ----------------------------------------------------------------------------
# TONGUE / SOCKET PARAMETERS
# ----------------------------------------------------------------------------

TONGUE_X   = 40.0       # fore-aft, "40 mm wide"
TONGUE_Z   = 20.0       # tall -- also the insertion depth
TONGUE_Y   = 14.5       # thickness; the screws run through this axis
FIT_CLEAR  = 0.2        # slip fit, per side

# Screw pattern, per side, 4 total. Measured on the tongue:
#   top screw    -> 5 mm below the tongue's top face, 5 mm in from one end face
#   bottom screw -> mirrored: 5 mm above the bottom face, 5 mm in from the other
SCREW_INSET_END    = 5.0
SCREW_INSET_TOPBOT = 5.0
SCREW_DIAGONAL     = True   # False = both screws share the front end face

SCREW_CLEAR_D = 3.4     # M3 close clearance
CBORE_D       = 6.2     # M3 socket head cap = 5.5 dia, 3.0 high
CBORE_DEPTH   = 3.4

WALL_X = 5.5            # material fore and aft of the socket
WALL_Y = 9.0            # material each side -- must exceed CBORE_DEPTH
FLOOR  = 4.0            # material under the socket
BOSS_R = 5.0            # corner radius of the boss
TOP_Z  = 6.0            # z of the grip's top face
BLEND_DROP = 19.0       # how far below the boss the blend into the grip runs

# Cross-section stations: (fraction down the grip,
#                          front-strap half-depth, back-strap half-depth,
#                          half-width)
STATIONS = [
    (0.00, 27.0, 22.0, 16.0),   # tang / under the frame
    (0.08, 28.5, 22.0, 16.8),
    (0.22, 28.0, 21.0, 17.6),
    (0.40, 26.5, 20.0, 18.4),   # palm swell -- widest point
    (0.58, 25.0, 19.6, 18.2),
    (0.74, 23.8, 20.2, 17.4),
    (0.88, 23.0, 21.6, 16.4),
    (0.93, 22.8, 22.4, 15.8),   # heel / toe flare
    (0.97, 21.6, 21.2, 14.0),   # rounding is lofted in, not filleted --
    (0.99, 18.6, 18.2, 10.6),   # OCCT fillets are fragile on closed splines
    (1.00, 14.5, 14.0,  6.0),   # small flat pad -- also a good FDM base
]

N_PTS = 120

# ----------------------------------------------------------------------------
# FRAME
# ----------------------------------------------------------------------------

theta = math.radians(GRIP_ANGLE)
u  = cq.Vector(-math.sin(theta), 0, -math.cos(theta))   # down the grip axis
e1 = cq.Vector( math.cos(theta), 0, -math.sin(theta))   # section fore-aft
e2 = cq.Vector(0, 1, 0)                                 # section lateral


def se_point(phi, front_a, back_a, b, n):
    c, s = math.cos(phi), math.sin(phi)
    a = front_a if c >= 0 else back_a
    x = a * math.copysign(abs(c) ** (2.0 / n), c)
    y = b * math.copysign(abs(s) ** (2.0 / n), s)
    return x, y


def section_wire(s, front_a, back_a, b):
    """Two non-periodic spline halves meeting at the lateral extremes.

    Splitting the section at +/-90 deg puts the surface seams down the sides
    and avoids a closed periodic loft face, which OCCT flags as unorientable
    on STEP re-import.
    """
    origin = u.multiply(s * GRIP_LENGTH)
    fa, ba, hb = front_a * DEPTH_SCALE, back_a * DEPTH_SCALE, b * WIDTH_SCALE
    half = N_PTS // 2

    def arc(phi0, phi1):
        pts = []
        for i in range(half + 1):
            phi = phi0 + (phi1 - phi0) * i / half
            x, y = se_point(phi, fa, ba, hb, SE_EXP)
            pts.append(origin.add(e1.multiply(x)).add(e2.multiply(y)))
        return cq.Edge.makeSpline(pts, periodic=False)

    return cq.Wire.assembleEdges([arc(math.pi / 2, 3 * math.pi / 2),
                                  arc(3 * math.pi / 2, 5 * math.pi / 2)])


def station_at(frac):
    """Interpolate (front half-depth, back half-depth, half-width)."""
    frac = min(max(frac, 0.0), 1.0)
    for a, b in zip(STATIONS, STATIONS[1:]):
        if a[0] <= frac <= b[0]:
            t = 0.0 if b[0] == a[0] else (frac - a[0]) / (b[0] - a[0])
            return tuple(a[i] + (b[i] - a[i]) * t for i in (1, 2, 3))
    return STATIONS[-1][1:]


def footprint_at_z(z):
    """(x_back, x_front, half_width) of the lofted body at height z."""
    s = max(-z, 0.0) / math.cos(theta)
    fa, ba, hw = station_at(s / GRIP_LENGTH)
    ox = -s * math.sin(theta)
    return (ox - ba * DEPTH_SCALE * math.cos(theta),
            ox + fa * DEPTH_SCALE * math.cos(theta),
            hw * WIDTH_SCALE)


def front_depth_at(frac):
    return station_at(frac)[0] * DEPTH_SCALE


def rrect_sketch(w, h, r):
    return cq.Sketch().rect(w, h).vertices().fillet(r)


def rrect_wire(cx, z, w, h, r):
    """Rounded-rectangle wire centred on (cx, 0, z).

    Workplane.fillet needs a solid and placeSketch(...).wires() does not hand
    back the profile, so raise a wafer and take its underside wire.
    """
    wafer = (cq.Workplane("XY", origin=(cx, 0, z))
             .placeSketch(rrect_sketch(w, h, r)).extrude(0.05))
    return wafer.faces("<Z").wires().val()


# ----------------------------------------------------------------------------
# BODY
# ----------------------------------------------------------------------------

wires = [section_wire(s, fa, ba, b) for (s, fa, ba, b) in STATIONS]
grip = cq.Workplane("XY").newObject([cq.Solid.makeLoft(wires, ruled=False)])

if FINGER_GROOVES:
    for frac in GROOVE_STATIONS:
        fd = front_depth_at(frac)
        centre = u.multiply(frac * GRIP_LENGTH).add(
            e1.multiply(fd + GROOVE_RADIUS - GROOVE_DEPTH))
        cutter = (cq.Workplane("XZ")
                  .cylinder(GRIP_LENGTH, GROOVE_RADIUS)
                  .translate((centre.x, 0, centre.z)))
        grip = grip.cut(cutter)

# ----------------------------------------------------------------------------
# TONGUE SOCKET BOSS
# ----------------------------------------------------------------------------
# The socket is 40 mm fore-aft but the grip body only offers ~43 mm of usable
# X window over the socket's depth (it rakes aft as it descends, so the front
# wall thins with depth). Walls would come out ~1.4 mm. So the socket lives in
# a boss instead, held as a straight prism over the full socket depth -- a
# tapered boss would thin those same walls again -- then blended into the grip
# below the socket floor by lofting to a section that sits inside the body.

SOCK_X = TONGUE_X + 2 * FIT_CLEAR
SOCK_Y = TONGUE_Y + 2 * FIT_CLEAR
SOCK_Z = TONGUE_Z + FIT_CLEAR            # slight extra so it can't bottom out

BOSS_W = SOCK_X + 2 * WALL_X
BOSS_H = SOCK_Y + 2 * WALL_Y
SOCK_FLOOR_Z = TOP_Z - SOCK_Z
PRISM_BOT = SOCK_FLOOR_Z - FLOOR

# centre the boss on the grip's own footprint at the top face
fp_back, fp_front, _ = footprint_at_z(0.0)
BOSS_CX = (fp_back + fp_front) / 2.0

prism = (cq.Workplane("XY", origin=(BOSS_CX, 0, PRISM_BOT))
         .placeSketch(rrect_sketch(BOSS_W, BOSS_H, BOSS_R))
         .extrude(TOP_Z - PRISM_BOT))

# blend section: inset inside the grip body so the boss fades into the surface
blend_z = PRISM_BOT - BLEND_DROP
b_back, b_front, b_hw = footprint_at_z(blend_z)
INSET = 2.4
blend_w = (b_front - b_back) - 2 * INSET
blend_h = 2 * (b_hw - INSET)
blend_cx = (b_back + b_front) / 2.0

blend = cq.Solid.makeLoft(
    [rrect_wire(blend_cx, blend_z, blend_w, blend_h, BOSS_R),
     rrect_wire(BOSS_CX, PRISM_BOT, BOSS_W, BOSS_H, BOSS_R)], ruled=True)

grip = grip.union(prism).union(cq.Workplane("XY").newObject([blend]))

# the raked top section overshoots TOP_Z at the rear -- trim the assembly flat
grip = grip.cut(cq.Workplane("XY", origin=(0, 0, TOP_Z))
                .box(400, 400, 200, centered=(True, True, False)))
try:
    grip = grip.faces(">Z").edges().fillet(1.5)
except Exception as exc:
    print(f"  ! top edge break skipped: {str(exc)[:60]}")

# --- socket pocket -----------------------------------------------------------
# 1.5 mm corner radii: a milled pocket has them anyway, and they only ADD
# clearance at the corners, so a sharp-cornered tongue still seats fully.
pocket = (cq.Workplane("XY")
          .box(SOCK_X, SOCK_Y, SOCK_Z + 1.0, centered=(True, True, False))
          .edges("|Z").fillet(1.5)
          .translate((BOSS_CX, 0, SOCK_FLOOR_Z)))
grip = grip.cut(pocket)

# --- M3 clearance holes + counterbores ---------------------------------------
# Referenced to the tongue seated with its top face flush with TOP_Z.
x_fwd = BOSS_CX + (TONGUE_X / 2.0 - SCREW_INSET_END)
x_aft = BOSS_CX - (TONGUE_X / 2.0 - SCREW_INSET_END)
z_top = TOP_Z - SCREW_INSET_TOPBOT
z_bot = TOP_Z - TONGUE_Z + SCREW_INSET_TOPBOT

SCREWS = ([(x_fwd, z_top), (x_aft, z_bot)] if SCREW_DIAGONAL
          else [(x_fwd, z_top), (x_fwd, z_bot)])

cbore_plane = BOSS_H / 2.0 - CBORE_DEPTH
for sx, sz in SCREWS:
    grip = grip.cut(cq.Workplane("XY").newObject([cq.Solid.makeCylinder(
        SCREW_CLEAR_D / 2.0, BOSS_H + 20.0,
        cq.Vector(sx, -(BOSS_H / 2.0 + 10.0), sz), cq.Vector(0, 1, 0))]))
    for y0, d in ((-(BOSS_H / 2.0 + 5.0), 5.0 + CBORE_DEPTH),
                  (cbore_plane, CBORE_DEPTH + 5.0)):
        grip = grip.cut(cq.Workplane("XY").newObject([cq.Solid.makeCylinder(
            CBORE_D / 2.0, d, cq.Vector(sx, y0, sz), cq.Vector(0, 1, 0))]))

# --- base edge break ---------------------------------------------------------
# NOTE: section wires are two spline edges, so ".edges('<Z')" picks up only
# HALF the bottom loop, and filleting a partial loop silently yields a corrupt
# solid (negative volume). Select through the face instead.
if BOTTOM_EDGE_R > 0:
    try:
        before = grip.val().Volume()
        cand = grip.faces("<Z").edges().fillet(BOTTOM_EDGE_R)
        v = cand.val().Volume()
        # a corrupt fillet returns a wildly wrong (often negative) volume;
        # a good one shaves a few mm^3 off a 29 x 12 pad
        if 0 < v <= before * 1.001 and BRepCheck_Analyzer(cand.val().wrapped).IsValid():
            grip = cand
        else:
            print(f"  ! base fillet rejected (vol {v:.0f} vs {before:.0f})")
    except Exception as exc:
        print(f"  ! base fillet skipped: {str(exc)[:70]}")

# ----------------------------------------------------------------------------
# EXPORT + SELF-CHECK
# ----------------------------------------------------------------------------

if not BRepCheck_Analyzer(grip.val().wrapped).IsValid():
    print("  ! healing shape with ShapeFix")
    sf = ShapeFix_Shape(grip.val().wrapped)
    sf.SetPrecision(1e-4)
    sf.Perform()
    grip = cq.Workplane("XY").newObject([cq.Shape.cast(sf.Shape())])

cq.exporters.export(grip, "ergonomic_grip.step",
                    exportType="STEP", opt={"write_pcurves": False})
cq.exporters.export(grip, "ergonomic_grip.stl",
                    exportType="STL", tolerance=0.01, angularTolerance=0.1)

solid = grip.val()
box = Bnd_Box()
BRepBndLib.AddOptimal_s(solid.wrapped, box)
xm, ym, zm, xx, yx, zx = box.Get()
print(f"solids/shells : {len(grip.solids().vals())} / {len(solid.Shells())}")
print(f"valid         : {BRepCheck_Analyzer(solid.wrapped).IsValid()}")
print(f"volume        : {solid.Volume()/1000.0:.1f} cm^3")
print(f"bbox          : {xx-xm:.1f} x {yx-ym:.1f} x {zx-zm:.1f} mm")
print(f"socket        : {SOCK_X:.1f} x {SOCK_Y:.1f} x {SOCK_Z:.1f} deep "
      f"@ x={BOSS_CX:.1f}")
print(f"boss          : {BOSS_W:.1f} x {BOSS_H:.1f}, walls "
      f"X={WALL_X:.1f} Y={WALL_Y:.1f} floor={FLOOR:.1f}")
print(f"screws        : " + ", ".join(f"(x={a:.1f}, z={b:.1f})" for a, b in SCREWS))
mid = [st for st in STATIONS if st[0] == 0.40][0]
print(f"circumference : {section_wire(*mid).Length():.1f} mm at palm swell")
print(f"grasp length  : {PRISM_BOT - zm:.0f} mm of grip below the boss")