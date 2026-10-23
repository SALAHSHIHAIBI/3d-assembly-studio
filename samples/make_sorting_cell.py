"""Generate the example machine: a parts sorting cell, as a named, coloured STEP assembly.

    uv run python samples/make_sorting_cell.py samples/sorting_cell.step

An aluminium-extrusion table carries a belt conveyor that brings parts to an end stop. A
linear-rail pick-and-place axis with a pneumatic guided cylinder and vacuum cup lifts each part
into an accept or reject bin. Below the worktop sits the control enclosure (PSU, PLC, stepper
driver, safety relay on DIN rails); an operator console carries the E-stop, buttons and HMI.
A polycarbonate guard with an interlocked door and a tower light finish it off.

Off-the-shelf parts are modelled to their usual catalogue sizes (40 and 30 series T-slot
extrusion, MGN15 rail, NEMA 23, GT2 belt, 22 mm control devices, TS35 DIN rail), simplified
(no threads). Units: mm. X: along the conveyor (flow towards +X), Y: front (-) to back (+), Z: up.
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cad import (X, Y, Z, Assembly, at, box, cbox, cone, cut, cyl, fuse, hexagon, moved, ngon, prism,  # noqa: E402
                 shell_box, sphere, trsf, tube)
from OCP.TopLoc import TopLoc_Location  # noqa: E402

# ---------------------------------------------------------------- colours
ALU = (0.78, 0.79, 0.81)
ALU_PLATE = (0.70, 0.72, 0.74)
BLACK = (0.10, 0.10, 0.11)
ZINC = (0.72, 0.72, 0.68)
STEEL = (0.55, 0.56, 0.58)
GREY_RAL7035 = (0.84, 0.84, 0.81)
DARK = (0.22, 0.23, 0.25)
PLC_GREY = (0.32, 0.35, 0.38)
DEVICE = (0.88, 0.88, 0.86)
RED = (0.82, 0.08, 0.08)
GREEN = (0.10, 0.62, 0.25)
AMBER = (0.95, 0.62, 0.05)
YELLOW = (0.96, 0.80, 0.08)
BLUE = (0.10, 0.35, 0.85)
WHITE = (0.93, 0.93, 0.91)
PC = (0.72, 0.86, 0.95)        # polycarbonate, drawn see-through
BELT = (0.16, 0.30, 0.20)
MOTOR = (0.24, 0.30, 0.40)
HOSE = (0.15, 0.42, 0.85)
CABLE = (0.15, 0.15, 0.16)
CABLE_GREY = (0.45, 0.47, 0.50)

TOP = 870.0          # worktop surface
A = Assembly("Parts Sorting Cell")


def place(sub, name, make, rgb, loc, opacity=1.0, instance=None):
    A.proto(name, make, rgb, opacity)
    return A.add(sub, name, loc if isinstance(loc, TopLoc_Location) else TopLoc_Location(loc), instance)


def chain(*ts):
    """Compose placements: chain(J, L) applies L in J's frame."""
    t = trsf()
    for u in ts:
        t.Multiply(u)
    return t


# ---------------------------------------------------------------- off-the-shelf parts

def extrusion(s, L):
    """T-slot profile s x s (40 or 30 series, slot 8), length L along +Z, centred on the Z axis."""
    lip, inner, depth, hole = (4.0, 13.0, 12.0, 4.2) if s == 40 else (2.2, 10.0, 9.0, 3.4)
    body = cbox(0, 0, L / 2, s, s, L)
    slots = []
    for k in range(4):
        opening = cbox(s / 2 - lip / 2 + 0.05, 0, L / 2, lip + 0.1, 8.0, L + 2)
        chamber = cbox(s / 2 - lip - (depth - lip) / 2, 0, L / 2, depth - lip, inner, L + 2)
        slots.append(moved(fuse(opening, chamber), rz=90 * k))
    return cut(body, *slots, cyl((0, 0, -1), Z, hole, L + 2))


def extrusion_40x80(L):
    return fuse(moved(extrusion(40, L), y=-20), moved(extrusion(40, L), y=20))


def shcs(d, L):
    """Socket head cap screw: head above z=0, shank down to z=-L."""
    head = cut(cyl((0, 0, 0), Z, 0.8 * d, d), prism(hexagon(0.5 * d), 0.55 * d, z0=0.45 * d + 0.01))
    return fuse(head, cyl((0, 0, -L), Z, d / 2, L))


def bhcs(d, L):
    head = fuse(cyl((0, 0, 0), Z, 0.95 * d, 0.3 * d), cone((0, 0, 0.3 * d), Z, 0.95 * d, 0.55 * d, 0.25 * d))
    return fuse(cut(head, prism(hexagon(0.35 * d), 0.4 * d, z0=0.2 * d)), cyl((0, 0, -L), Z, d / 2, L))


def fhcs(d, L):
    """Countersunk: head flush below z=0."""
    head = cut(cone((0, 0, -0.6 * d), Z, d / 2, d, 0.6 * d), prism(hexagon(0.4 * d), 0.4 * d, z0=-0.39 * d))
    return fuse(head, cyl((0, 0, -L), Z, d / 2, L - 0.6 * d))


def hex_nut(d, af, h):
    return cut(prism(hexagon(af), h), cyl((0, 0, -1), Z, d / 2, h + 2))


def t_nut(d):
    """Drop-in T-slot nut for slot 8. z=0 is the profile surface; the nut sits below it."""
    return cut(fuse(cbox(0, 0, -2.5, 12, 7.4, 3), cbox(0, 0, -6.5, 16, 11, 5)), cyl((0, 0, -10), Z, d / 2, 12))


def corner_bracket(s=40):
    """Cast angle bracket. Corner at the origin: one leg under the plane z=0 running +X, the other
    on the plane x=0 running down (-Z)."""
    leg, w, t = (38.0, 34.0, 4.0) if s == 40 else (28.0, 26.0, 3.5)
    h = fuse(box(0, -w / 2, -t, leg, w, t), box(0, -w / 2, -leg, t, w, leg))
    # two ribs along the sides, leaving the screw heads in the middle clear (as on cast brackets)
    rib = prism([(t, 0), (leg - 6, 0), (t, leg - 6)], 3, z0=-1.5)
    gusset = fuse(moved(rib, y=-(w / 2 - 1.5), z=-t, rx=-90), moved(rib, y=w / 2 - 1.5, z=-t, rx=-90))
    hole = 4.25 if s == 40 else 3.3
    return cut(fuse(h, gusset), cyl((leg * 0.55, 0, -t - 1), Z, hole, t + 2), cyl((-1, 0, -leg * 0.55), X, hole, t + 2))


def nema23():
    """NEMA 23 stepper, 76 mm body: flange face at z=0, body up to z=76, shaft down along -Z."""
    body = prism(ngon(8, 57 / 2 / math.cos(math.pi / 8), math.pi / 8), 70, z0=6)
    flange = prism(ngon(8, 57 / 2 / math.cos(math.pi / 8), math.pi / 8), 6)
    for x in (-23.57, 23.57):
        for y in (-23.57, 23.57):
            flange = cut(flange, cyl((x, y, -1), Z, 2.6, 8))
    return fuse(body, flange, cyl((0, 0, -1.6), Z, 19.05, 1.6), cyl((0, 0, -22.6), Z, 4.0, 22), cyl((0, 0, 76), Z, 12, 3))


def gt2_pulley(teeth_r=6.4, flange_r=8.5):
    """GT2 20T pulley, axis +Z, 16 mm long."""
    return cut(fuse(cyl((0, 0, 0), Z, 8, 7), cyl((0, 0, 7), Z, flange_r, 1), cyl((0, 0, 8), Z, teeth_r, 7),
                    cyl((0, 0, 15), Z, flange_r, 1)), cyl((0, 0, -1), Z, 2.5, 18))


def stadium_ring(length, r_in, thick, width):
    """Closed belt: loop in the XY plane around centres (+-length/2, 0), width along +Z."""
    def stadium(r):
        return fuse(box(-length / 2, -r, 0, length, 2 * r, width),
                    cyl((-length / 2, 0, 0), Z, r, width), cyl((length / 2, 0, 0), Z, r, width))
    return cut(stadium(r_in + thick), moved(stadium(r_in), z=-1))


def pushbutton(cap_r=12.0, cap_h=7.0):
    """22 mm control device, front at z=0 pointing +Z: bezel, cap, contact block behind."""
    return fuse(cyl((0, 0, 0), Z, 14.5, 3.5), cyl((0, 0, 3.5), Z, cap_r, cap_h), cyl((0, 0, -42), Z, 11, 42))


# ---------------------------------------------------------------- kits

def bracket_kit(sub, J, s=40, nut_in_first=True, flip=False):
    """Angle bracket at joint frame J (see corner_bracket), with its two screws and T-nuts.
    flip=True mirrors it onto the top of a surface (e.g. a post standing on a plate)."""
    d = 8 if s == 40 else 6
    leg, t = (38.0, 4.0) if s == 40 else (28.0, 3.5)
    F = trsf(rx=180) if flip else trsf()
    screw, nut = f"M{d}x16 Socket Head Screw", f"M{d} T-Slot Nut"
    place(sub, f"Corner Bracket {s}", lambda: corner_bracket(s), ALU, chain(J, F))
    # screw through the horizontal leg, then the one through the vertical leg
    place(sub, screw, lambda: shcs(d, 16), BLACK, chain(J, F, trsf(leg * 0.55, 0, -t, rx=180)))
    if nut_in_first:
        place(sub, nut, lambda: t_nut(d), ZINC, chain(J, F, trsf(leg * 0.55, 0, 0, rx=180)))
    place(sub, screw, lambda: shcs(d, 16), BLACK, chain(J, F, trsf(t, 0, -leg * 0.55, ry=90)))
    place(sub, nut, lambda: t_nut(d), ZINC, chain(J, F, trsf(0, 0, -leg * 0.55, ry=90)))


ROT = {"+z": {}, "-z": {"rx": 180}, "+x": {"ry": 90}, "-x": {"ry": -90}, "+y": {"rx": -90}, "-y": {"rx": 90}}
NUT_LONG = {"+z": "x", "-z": "x", "+x": "z", "-x": "z", "+y": "x", "-y": "x"}   # T-nut length after ROT


def screw_into_slot(sub, d, L, kind, pos, normal, slot_axis, thick=0.0, nut=True):
    """A screw into a profile's T-slot. pos: on the profile surface; normal: the way the surface faces
    ('+x', '-y', ...); thick: thickness of what's clamped (the head sits that far out); slot_axis:
    the direction the slot runs, so the T-nut lines up with it."""
    rot = ROT[normal]
    sgn = 1 if normal[0] == "+" else -1
    ax = "xyz".index(normal[1])
    head = list(pos)
    head[ax] += sgn * thick
    maker = {"shcs": shcs, "bhcs": bhcs, "fhcs": fhcs}[kind]
    label = {"shcs": "Socket Head Screw", "bhcs": "Button Head Screw", "fhcs": "Countersunk Screw"}[kind]
    place(sub, f"M{d}x{L} {label}", lambda: maker(d, L), BLACK, trsf(*head, **rot))
    if nut:
        spin = 0 if NUT_LONG[normal] == slot_axis else 90
        place(sub, f"M{d} T-Slot Nut", lambda: t_nut(d), ZINC, chain(trsf(*pos, **rot), trsf(rz=spin)))


# ---------------------------------------------------------------- the machine

def frame():
    S = "Frame"
    for x, y in [(sx * 580, sy * 330) for sx in (-1, 1) for sy in (-1, 1)]:
        place(S, "Aluminium Extrusion 40x40 L800", lambda: extrusion(40, 800), ALU, at(x, y, 60))
    for x, y in [(sx * 580, sy * 330) for sx in (-1, 1) for sy in (-1, 1)]:
        place(S, "Levelling Foot 60", lambda: fuse(cyl((0, 0, 0), Z, 30, 8), prism(hexagon(19), 12, z0=8),
                                                  cyl((0, 0, 20), Z, 4, 80)), DARK, at(x, y, 0))


def frame_ring(z):
    """Rails between the legs with their bottom faces at z, and their corner brackets."""
    S = "Frame"
    for sy in (-1, 1):
        place(S, "Aluminium Extrusion 40x40 L1120", lambda: extrusion(40, 1120), ALU, at(-560, sy * 330, z + 20, ry=90))
    for sx in (-1, 1):
        place(S, "Aluminium Extrusion 40x40 L620", lambda: extrusion(40, 620), ALU, at(sx * 580, -310, z + 20, rx=-90))


def frame_ring_brackets(z):
    S = "Frame"
    for sy in (-1, 1):
        bracket_kit(S, trsf(-560, sy * 330, z, rz=0))
        bracket_kit(S, trsf(560, sy * 330, z, rz=180))
    for sx in (-1, 1):
        bracket_kit(S, trsf(sx * 580, -310, z, rz=90))
        bracket_kit(S, trsf(sx * 580, 310, z, rz=-90))


GROMMETS = [(480.0, 300.0), (-300.0, 300.0), (500.0, -290.0)]
TOP_SCREWS = [(x, sy * 330, "x") for x in (-400, 0, 400) for sy in (-1, 1)] + [(sx * 580, 0, "y") for sx in (-1, 1)]
CY = -120.0                                   # conveyor centre line
STAND_SCREWS = [(sx * 300, CY + dy) for sx in (-1, 1) for dy in (-30, 30)]
GX = 380.0                                    # pick-and-place beam centre
UY = 260.0                                    # uprights at y = +-UY
FOOT_PLATE_SCREWS = [(GX + dx, sy * UY + dy) for sy in (-1, 1) for dx in (-35, 35) for dy in (-35, 35)]
BIN_TRAY_SCREWS = [(x, y) for x in (184, 324) for y in (12, 230)]
MANIFOLD_SCREWS = [(-336, 250), (-264, 250)]
GUARD_FOOT_SCREWS = [(sx * 554.6, sy * 335.0) for sx in (-1, 1) for sy in (-1, 1)]


def worktop_nuts():
    S = "Worktop"
    for x, y, axis in TOP_SCREWS:
        place(S, "M6 T-Slot Nut", lambda: t_nut(6), ZINC, at(x, y, TOP - 10, rz=0 if axis == "x" else 90))


def worktop():
    S = "Worktop"
    def plate():
        p = box(-600, -350, TOP - 10, 1200, 700, 10)
        for x, y, _ in TOP_SCREWS:
            p = cut(p, cone((x, y, TOP - 3.6), Z, 3, 6.2, 3.7), cyl((x, y, TOP - 11), Z, 3.2, 12))
        for x, y in GROMMETS:
            p = cut(p, cyl((x, y, TOP - 11), Z, 25, 12))
        for x, y in BIN_TRAY_SCREWS + FOOT_PLATE_SCREWS + STAND_SCREWS + MANIFOLD_SCREWS + GUARD_FOOT_SCREWS:
            p = cut(p, cyl((x, y, TOP - 11), Z, 2.6, 12))
        return p
    place(S, "Worktop Plate 1200x700", plate, ALU_PLATE, TopLoc_Location())
    for x, y, _ in TOP_SCREWS:
        place(S, "M6x16 Countersunk Screw", lambda: fhcs(6, 16), BLACK, at(x, y, TOP))


def shelf():
    S = "Worktop"
    def panel():
        p = box(-560, -340, 240, 1120, 680, 8)
        for x in (-400, 400):
            for y in (-330, 330):
                p = cut(p, cyl((x, y, 239), Z, 2.7, 10))
        return p
    place(S, "Shelf Panel HDPE 1120x680", panel, WHITE, TopLoc_Location())
    for x in (-400, 400):
        for y in (-330, 330):
            screw_into_slot(S, 5, 12, "bhcs", (x, y, 240), "+z", "x", thick=8)


# Enclosure under the worktop, on the shelf, door to the front
EX, EY, EZ = 60.0, -300.0, 262.0       # body corner (x min, front y, bottom z)
EW, ED, EH = 500.0, 210.0, 500.0
FRONT = EY + ED - 1.5 - 2 - 3          # front face of the mounting plate (it stands 2 mm off the back wall on studs)
RAILS = {"upper": EZ + 380, "lower": EZ + 180}
DUCTS = (EZ + 440, EZ + 270, EZ + 50)  # bottom z of the three horizontal ducts


def gland_xy(i):
    return EX + 90 + i * 100, EY + 105


def enclosure_body():
    S = "Control Enclosure"
    for x in (EX + 30, EX + EW - 30):
        for y in (EY + 30, EY + ED - 30):
            place(S, "Enclosure Mounting Foot", lambda: cut(cbox(0, 0, 7, 40, 40, 14), cyl((0, 0, -1), Z, 3, 16)),
                  DARK, at(x, y, 248))
    def body():
        b = shell_box(EW, ED, EH, 1.5, open_face="-y")
        for i in range(4):
            b = cut(b, cyl((90 + i * 100, 105, EH - 3), Z, 8.5, 6))
        b = cut(b, cyl((EW - 3, 105, 60), X, 10.5, 6))
        return moved(b, EX, EY, EZ)
    place(S, "Control Enclosure 500x500x210", body, GREY_RAL7035, TopLoc_Location())
    for x in (EX + 30, EX + EW - 30):
        for y in (EY + 30, EY + ED - 30):
            place(S, "M5x20 Socket Head Screw", lambda: shcs(5, 20), BLACK, at(x, y, EZ + 1.5))


def enclosure_plate_rails_ducts():
    S = "Control Enclosure"
    place(S, "Mounting Plate 470x470", lambda: box(EX + 15, FRONT, EZ + 15, 470, 3, 470), ZINC, TopLoc_Location())
    def din(L):
        return fuse(box(0, -1, -12.5, L, 1, 25), box(0, -7.5, -12.5, L, 6.5, 1), box(0, -7.5, 11.5, L, 6.5, 1),
                    box(0, -7.5, -17.5, L, 1, 5), box(0, -7.5, 12.5, L, 1, 5))
    for z in RAILS.values():
        place(S, "DIN Rail TS35 L440", lambda: din(440), STEEL, at(EX + 30, FRONT, z))
        for x in (EX + 45, EX + 455):
            place(S, "M4x6 Button Head Screw", lambda: bhcs(4, 6), BLACK, at(x, FRONT - 1, z, rx=90))
    def duct(L):
        d = shell_box(L, 60, 40, 2, open_face="-y")
        for i in range(int(L // 15)):
            d = cut(d, box(8 + i * 15, -1, -1, 5, 46, 42))
        return d
    for z in DUCTS:
        place(S, "Slotted Cable Duct 40x60 L440", lambda: duct(440), (0.55, 0.57, 0.60), at(EX + 30, FRONT - 60, z))


def enclosure_devices():
    S = "Control Enclosure"
    rail_front = FRONT - 7.5
    def device(w, h, d, rgb, name, x, rail, detail=None):
        def make():
            b = cbox(w / 2, -d / 2, 0, w, d, h)
            return fuse(b, detail(w, h, d)) if detail else b
        place(S, name, make, rgb, at(x, rail_front, RAILS[rail]))
    for i in range(2):
        device(18, 85, 70, WHITE, "Miniature Circuit Breaker 1P", EX + 45 + i * 18, "upper",
               lambda w, h, d: cbox(w / 2, -d - 4, 5, 10, 8, 18))
    device(40, 90, 115, (0.72, 0.74, 0.76), "Power Supply 24V 120W", EX + 95, "upper")
    device(45, 80, 85, DEVICE, "Contactor 24VDC", EX + 150, "upper", lambda w, h, d: cbox(w / 2, -d - 3, 10, 30, 6, 30))
    device(22.5, 100, 115, YELLOW, "Safety Relay", EX + 210, "upper")
    device(70, 100, 75, PLC_GREY, "PLC CPU", EX + 45, "lower")
    for i in range(2):
        device(35, 100, 75, PLC_GREY, "PLC Digital I/O Module", EX + 118 + i * 36, "lower")
    device(40, 100, 90, BLACK, "Stepper Driver", EX + 200, "lower")
    for i in range(12):
        device(5.2, 45, 45, BLUE if i % 4 == 0 else (0.55, 0.57, 0.60),
               "Terminal Block 2.5mm2 Blue" if i % 4 == 0 else "Terminal Block 2.5mm2", EX + 260 + i * 5.3, "lower")
    for x in (EX + 252, EX + 325):
        device(8, 40, 30, DARK, "DIN Rail End Stop", x, "lower")


def enclosure_glands():
    S = "Control Enclosure"
    for i in range(4):
        x, y = gland_xy(i)
        place(S, "Cable Gland 16", lambda: fuse(prism(hexagon(22), 6), cyl((0, 0, 6), Z, 9.5, 8), cone((0, 0, 14), Z, 9.5, 5, 6),
                                               cyl((0, 0, -12), Z, 7.8, 12)), DARK, at(x, y, EZ + EH))
    place(S, "Cable Gland 20", lambda: fuse(prism(hexagon(27), 7), cyl((0, 0, 7), Z, 12, 9), cone((0, 0, 16), Z, 12, 7, 6),
                                           cyl((0, 0, -12), Z, 9.8, 12)), DARK, at(EX + EW, EY + 105, EZ + 60, ry=90))


def enclosure_door():
    S = "Control Enclosure"
    for z in DUCTS:
        place(S, "Cable Duct Cover L440", lambda: box(0, -2, 0, 440, 2, 44), (0.55, 0.57, 0.60), at(EX + 30, FRONT - 60, z - 2))
    place(S, "Enclosure Door 500x500", lambda: moved(shell_box(EW, 20, EH, 1.5, open_face="+y"), EX, EY - 20, EZ),
          GREY_RAL7035, TopLoc_Location())
    for z in (EZ + 80, EZ + EH - 80):
        place(S, "Enclosure Door Hinge", lambda: fuse(cyl((0, 0, -25), Z, 5, 50), box(0, 0, -25, 18, 3, 50)), DARK,
              at(EX - 5, EY - 20, z))
    place(S, "Quarter-Turn Lock", lambda: fuse(cyl((0, 0, 0), Z, 11, 4), prism([(-4, -6), (4, -6), (0, 7)], 4, z0=4)),
          DARK, at(EX + EW - 35, EY - 20, EZ + EH / 2, rx=90))


ROLL_Z = 950.0


def conveyor_frame():
    S = "Conveyor"
    for sx in (-1, 1):
        place(S, "Conveyor Stand 20x116x50", lambda: cut(cbox(0, 0, TOP + 25, 20, 116, 50),
                                                        cyl((0, -30, TOP - 1), Z, 3.3, 52), cyl((0, 30, TOP - 1), Z, 3.3, 52)),
              ALU, at(sx * 300, CY))
    for sx in (-1, 1):
        for dy in (-30, 30):
            place(S, "M6x60 Socket Head Screw", lambda: shcs(6, 60), BLACK, at(sx * 300, CY + dy, TOP + 50))
    def side_plate():
        p = box(-470, -3, 900, 940, 6, 70)
        for x in (-430, 430):
            p = cut(p, cyl((x, -4, ROLL_Z), Y, 6.5, 8))
        for x in (-300, 300):
            p = cut(p, cyl((x, -4, 910), Y, 2.7, 8))
        for x in (-430, 430):            # flange bearing screws (diagonal corners of each bearing)
            for d in (-17, 17):
                p = cut(p, cyl((x + d, -4, ROLL_Z + d), Y, 3.2, 8), cyl((x + d, -4, ROLL_Z - d), Y, 3.2, 8))
        for x in (-380, 150):            # sensor bracket screws
            for dx in (-12, 12):
                p = cut(p, cyl((x + dx, -4, 955), Y, 2.2, 8))
        return p
    for y in (CY - 61, CY + 61):
        place(S, "Conveyor Side Plate 940", side_plate, ALU_PLATE, at(0, y))
    for y, rx in ((CY - 64, 90), (CY + 64, -90)):
        for x in (-300, 300):
            place(S, "M5x12 Button Head Screw", lambda: bhcs(5, 12), BLACK, at(x, y, 910, rx=rx))


def conveyor_rollers():
    S = "Conveyor"
    def roller():
        return fuse(cyl((0, -55, 0), Y, 20, 110), cyl((0, -80, 0), Y, 6, 160))
    place(S, "Conveyor Drive Roller", roller, ZINC, at(-430, CY, ROLL_Z))
    place(S, "Conveyor Idler Roller", roller, ZINC, at(430, CY, ROLL_Z))
    place(S, "Conveyor Belt 100mm", lambda: stadium_ring(860, 20.2, 1.5, 100), BELT, at(0, CY + 50, ROLL_Z, rx=90))


def conveyor_bearings():
    S = "Conveyor"
    def bearing():
        b = fuse(cbox(0, 0, 2, 48, 48, 4), cyl((0, 0, 4), Z, 15, 10))
        b = cut(b, cyl((0, 0, -1), Z, 6.2, 16))
        for x, y in ((-17, -17), (17, 17)):
            b = cut(b, cyl((x, y, -1), Z, 3.3, 6))
        return b
    for x in (-430, 430):
        for y, rx in ((CY - 64, 90), (CY + 64, -90)):
            place(S, "Flange Bearing 12mm", bearing, DARK, at(x, y, ROLL_Z, rx=rx))
    for x in (-430, 430):
        for y, rx, sgn in ((CY - 68, 90, 1), (CY + 68, -90, -1)):
            for d in (-17, 17):
                place(S, "M6x10 Socket Head Screw", lambda: shcs(6, 10), BLACK, at(x + d, y, ROLL_Z + sgn * d, rx=rx))


def conveyor_drive():
    S = "Conveyor"
    gy = CY - 107
    def gearmotor():
        gb = cut(cbox(0, 0, 0, 70, 50, 70), cyl((0, -30, 0), Y, 6.2, 60))
        return fuse(gb, cyl((-35, 0, 0), (-1, 0, 0), 30, 110), cbox(-90, 0, 40, 50, 40, 20), cyl((-145, 0, 0), (-1, 0, 0), 22, 12))
    # drive at the infeed (left) end, motor turned in alongside the conveyor
    place(S, "Right-Angle Gear Motor 40W", gearmotor, MOTOR, at(-430, gy, ROLL_Z, rz=180))
    place(S, "Gear Motor Torque Arm", lambda: cut(box(0, -3, -70, 25, 6, 85), cyl((12.5, -4, -60), Y, 3.2, 8)),
          DARK, at(-483, CY - 67 - 3, ROLL_Z))
    place(S, "M6x12 Socket Head Screw", lambda: shcs(6, 12), BLACK, at(-470.5, CY - 73, ROLL_Z - 60, rx=90))


def conveyor_guides():
    S = "Conveyor"
    for y_block, y_bar in ((CY - 61, CY - 52.5), (CY + 61, CY + 52.5)):
        for x in (-300, 300):
            place(S, "Guide Rail Bracket", lambda: cbox(0, 0, 15, 20, 14, 30), ALU, at(x, y_block, 970))
        place(S, "Side Guide Bar 800", lambda: cbox(0, 0, 0, 800, 3, 25), ALU_PLATE, at(0, y_bar, 987.5))
    for y_block in (CY - 61, CY + 61):
        for x in (-300, 300):
            place(S, "M4x10 Socket Head Screw", lambda: shcs(4, 10), BLACK, at(x, y_block, 1000))


def conveyor_end_stop():
    S = "Conveyor"
    place(S, "End Stop Plate", lambda: cut(cbox(323, CY, 990, 6, 104, 32), cyl((319, CY, 990), X, 9.2, 10)),
          ALU_PLATE, TopLoc_Location())
    for y, rx in ((CY - 54, 90), (CY + 54, -90)):
        place(S, "M4x10 Socket Head Screw", lambda: shcs(4, 10), BLACK, at(323, y, 990, rx=rx))
    place(S, "Inductive Proximity Sensor 18", lambda: fuse(cyl((0, 0, 0), X, 9, 62), cyl((62, 0, 0), X, 7, 14),
                                                          cyl((-1, 0, 0), X, 8, 1)), (0.60, 0.62, 0.62), at(311, CY, 990))
    for x in (315, 326):
        place(S, "M18 Jam Nut", lambda: hex_nut(18, 24, 5), ZINC, at(x, CY, 990, ry=90))


def conveyor_sensors():
    S = "Conveyor"
    def sensor_bracket():
        return fuse(box(-20, 0, -50, 40, 3, 75), box(-20, 0, 22, 40, 26, 3))
    for x in (-380, 150):
        place(S, "Sensor Mounting Bracket", sensor_bracket, ALU, at(x, CY + 64, 985))
        for dx in (-12, 12):
            place(S, "M4x10 Button Head Screw", lambda: bhcs(4, 10), BLACK, at(x + dx, CY + 67, 955, rx=-90))
    def sensor():
        return fuse(cbox(0, 0, 0, 20, 34, 48), cyl((0, -17, 6), (0, -1, 0), 7, 3))
    place(S, "Diffuse Photoelectric Sensor", sensor, (0.22, 0.24, 0.26), at(-380, CY + 82, 1035))
    place(S, "Colour Sensor", sensor, (0.18, 0.30, 0.55), at(150, CY + 82, 1035))
    for x in (-380, 150):
        for dx in (-6, 6):
            place(S, "M3x30 Socket Head Screw", lambda: shcs(3, 30), BLACK, at(x + dx, CY + 82, 1059))


BEAM_Z = 1200.0             # beam bottom
RAIL_Z = BEAM_Z + 80        # beam top
CAR_Y = -120.0              # carriage at the pick position
PLATE_Z = RAIL_Z + 28.5     # carriage plate bottom
TOOL_X = 270.0


def gantry_uprights():
    S = "Pick-and-Place Axis"
    def foot():
        p = cbox(0, 0, 5, 100, 100, 10)
        for dx in (-35, 35):
            for dy in (-35, 35):
                p = cut(p, cyl((dx, dy, -1), Z, 3.3, 12))
        return p
    for sy in (-1, 1):
        place(S, "Upright Foot Plate 100x100", foot, ALU_PLATE, at(GX, sy * UY, TOP))
    for x, y in FOOT_PLATE_SCREWS:
        place(S, "M6x16 Socket Head Screw", lambda: shcs(6, 16), BLACK, at(x, y, TOP + 10))
    for sy in (-1, 1):
        place(S, "Aluminium Extrusion 40x40 L320", lambda: extrusion(40, 320), ALU, at(GX, sy * UY, TOP + 10))
    for sy in (-1, 1):
        for side in (-1, 1):
            bracket_kit(S, trsf(GX + side * 20, sy * UY, TOP + 10, rz=0 if side > 0 else 180), nut_in_first=False, flip=True)


def gantry_beam():
    S = "Pick-and-Place Axis"
    place(S, "Aluminium Extrusion 40x80 L620", lambda: extrusion_40x80(620), ALU, at(GX, -310, BEAM_Z + 40, rx=-90))
    for sy in (-1, 1):
        bracket_kit(S, trsf(GX, sy * (UY - 20), BEAM_Z, rz=90 if sy < 0 else -90))


def gantry_rail():
    S = "Pick-and-Place Axis"
    def rail():
        r = moved(prism([(-7.5, 0), (7.5, 0), (7.5, 12.5), (-7.5, 12.5)], 600), rx=90)   # length along -Y
        r = moved(r, y=300)
        for i in range(8):
            y = -280 + i * 80
            r = cut(r, cyl((0, y, 9), Z, 3.0, 4), cyl((0, y, -1), Z, 1.75, 14))
        return r
    for i in range(8):
        place(S, "M3 T-Slot Nut", lambda: t_nut(3), ZINC, at(GX, -280 + i * 80, RAIL_Z, rz=90))
    place(S, "MGN15 Linear Rail L600", rail, STEEL, at(GX, 0, RAIL_Z))
    for i in range(8):
        place(S, "M3x10 Socket Head Screw", lambda: shcs(3, 10), BLACK, at(GX, -280 + i * 80, RAIL_Z + 9))


def gantry_carriage():
    S = "Pick-and-Place Axis"
    def carriage():
        c = cut(cbox(0, 0, 4.5 + 12, 32, 58, 24), cbox(0, 0, 4.5 + 4, 16, 60, 13), *(cyl((x, y, 20), Z, 2.0, 10)
                for x in (-12.5, 12.5) for y in (-12.5, 12.5)))
        return fuse(c, cbox(0, 30, 12, 30, 2, 18), cbox(0, -30, 12, 30, 2, 18))
    place(S, "MGN15H Carriage", carriage, STEEL, at(GX, CAR_Y, RAIL_Z))
    def car_plate():
        p = box(300, -45, 0, 140, 90, 10)
        for x in (GX - 12.5, GX + 12.5):
            for y in (-12.5, 12.5):
                p = cut(p, cyl((x, y, -1), Z, 2.2, 12))
        for y in (-8, 8):                # belt clamp screws
            p = cut(p, cyl((420, y, -1), Z, 2.2, 12))
        return p
    place(S, "Carriage Plate 140x90", car_plate, ALU_PLATE, at(0, CAR_Y, PLATE_Z))
    for x in (GX - 12.5, GX + 12.5):
        for y in (-12.5, 12.5):
            place(S, "M4x12 Socket Head Screw", lambda: shcs(4, 12), BLACK, at(x, CAR_Y + y, PLATE_Z + 10))


def u_bracket():
    """U channel around the belt on the beam's +X face: wall on the beam (x 400..406), floor, outer
    wall (x 432..438) that carries the motor or the idler. y -30..30 about its centre."""
    return fuse(box(400, -30, BEAM_Z, 6, 60, 80), box(400, -30, BEAM_Z, 38, 60, 6), box(432, -30, BEAM_Z, 6, 60, 80))


def gantry_drive():
    S = "Pick-and-Place Axis"
    place(S, "Motor Mount U-Bracket", lambda: cut(u_bracket(), cyl((430, 0, 1240), X, 20, 10)), ALU_PLATE, at(0, UY + 20))
    place(S, "Idler U-Bracket", lambda: cut(u_bracket(), cyl((430, 0, 1240), X, 2.6, 10)), ALU_PLATE, at(0, -UY - 20))
    for yc in (UY + 20, -UY - 20):
        for z in (1220, 1260):
            screw_into_slot(S, 5, 12, "shcs", (400, yc, z), "+x", "y", thick=6)
    place(S, "NEMA 23 Stepper Motor", nema23, BLACK, at(438, UY + 20, 1240, ry=90))
    for dy in (-23.57, 23.57):
        for dz in (-23.57, 23.57):
            place(S, "M5x10 Socket Head Screw", lambda: shcs(5, 10), BLACK, at(432, UY + 20 + dy, 1240 + dz, ry=-90))
    place(S, "GT2 Pulley 20T 8mm Bore", gt2_pulley, ALU, at(413, UY + 20, 1240, ry=90))
    place(S, "GT2 Idler Pulley 20T", lambda: cut(fuse(cyl((0, 0, 0), Z, 9, 1), cyl((0, 0, 1), Z, 6.4, 14), cyl((0, 0, 15), Z, 9, 1)),
                                               cyl((0, 0, -1), Z, 2.6, 18)), ALU, at(413, -UY - 20, 1240, ry=90))
    place(S, "M5x35 Shoulder Bolt", lambda: shcs(5, 35), BLACK, at(438, -UY - 20, 1240, ry=90))


def gantry_belt():
    S = "Pick-and-Place Axis"
    place(S, "GT2 Timing Belt 6mm", lambda: stadium_ring(2 * (UY + 20), 6.4, 1.4, 6), BLACK, at(421.5, 0, 1240, rx=90, rz=90))
    place(S, "Belt Clamp", lambda: cbox(0, 0, 0, 20, 30, 60), DARK, at(420, CAR_Y, PLATE_Z - 30))
    for dy in (-8, 8):
        place(S, "M4x12 Socket Head Screw", lambda: shcs(4, 12), BLACK, at(420, CAR_Y + dy, PLATE_Z + 10))


def gantry_tool():
    S = "Pick-and-Place Axis"
    place(S, "Z-Axis Bracket", lambda: box(290, -45, 1170, 10, 90, PLATE_Z + 10 - 1170), ALU_PLATE, at(0, CAR_Y))
    for dy in (-25, 25):
        place(S, "M5x16 Socket Head Screw", lambda: shcs(5, 16), BLACK, at(290, CAR_Y + dy, PLATE_Z + 5, ry=-90))
    def cylinder():
        body = box(250, -40, 1180, 40, 80, 80)
        rods = fuse(*(cyl((x, y, 1160), Z, 4, 20) for x in (262, 278) for y in (-28, 28)))
        return fuse(body, rods, box(250, -40, 1150, 40, 80, 10), cyl((270, 0, 1260), Z, 6, 6))
    place(S, "Compact Guided Cylinder 20x100", cylinder, (0.62, 0.64, 0.68), at(0, CAR_Y))
    for dy in (-25, 25):
        place(S, "M5x40 Socket Head Screw", lambda: shcs(5, 40), BLACK, at(250, CAR_Y + dy, 1220, ry=-90))


def gantry_vacuum():
    S = "Pick-and-Place Axis"
    place(S, "Vacuum Cup Holder", lambda: fuse(cyl((0, 0, 0), Z, 6, 30), prism(hexagon(14), 6, z0=22)), ZINC, at(TOOL_X, CAR_Y, 1120))
    place(S, "Vacuum Cup 30mm", lambda: fuse(cone((0, 0, 0), Z, 15, 9, 8), cyl((0, 0, 8), Z, 8, 4), cone((0, 0, 12), Z, 9, 6, 8)),
          (0.15, 0.15, 0.15), at(TOOL_X, CAR_Y, 1100))
    place(S, "Vacuum Ejector", lambda: fuse(cbox(0, 0, 10, 26, 60, 20), cyl((0, 30, 10), Y, 4, 12), cyl((0, -42, 10), Y, 7, 12)),
          (0.20, 0.35, 0.65), at(325, CAR_Y + 75, PLATE_Z + 10, rz=90))


def gantry_chain():
    S = "Pick-and-Place Axis"
    place(S, "Cable Chain Tray", lambda: cut(fuse(box(333, -220, 1213, 24, 440, 3), box(357, -220, 1213, 3, 440, 30)),
                                            *(cyl((356, y, 1220), X, 2.7, 5) for y in (-150, 0, 150))), ALU_PLATE,
          TopLoc_Location())
    for y in (-150, 0, 150):
        screw_into_slot(S, 5, 8, "bhcs", (360, y, 1220), "-x", "y", thick=3)
    def cable_chain():
        lower = box(335, -200, 1216, 20, 400, 16)
        upper = box(335, -200, 1268, 20, 80, 16)
        bend = cut(cyl((335, -200, 1250), X, 34, 20), cyl((334, -200, 1250), X, 18, 22), box(334, -200, 1200, 22, 60, 120))
        links = fuse(lower, upper, bend)
        for i in range(30):
            links = cut(links, box(334, -195 + i * 13.3, 1229, 22, 1.2, 4))
        return links
    place(S, "Cable Chain 15x20", cable_chain, (0.12, 0.12, 0.13), TopLoc_Location())
    place(S, "Cable Chain Mounting Bracket", lambda: box(335, CAR_Y - 5, 1284, 20, 10, PLATE_Z - 1284), DARK, TopLoc_Location())


def gantry_switches():
    S = "Pick-and-Place Axis"
    for sy in (-1, 1):
        y = sy * 280
        place(S, "Limit Switch Bracket", lambda: fuse(box(357, -15, 1250, 3, 30, 30), box(330, -15, 1250, 27, 30, 3)),
              ALU, at(0, y))
        screw_into_slot(S, 5, 8, "bhcs", (360, y, 1260), "-x", "y", thick=3)
        place(S, "Roller Lever Limit Switch", lambda: fuse(cbox(343, 0, 1269, 26, 16, 32), cbox(343, 0, 1290, 6, 6, 10),
                                                         cyl((343, -6, 1297), Y, 5, 12)), (0.18, 0.18, 0.20), at(0, y))
        for dy in (-5, 5):
            place(S, "M4x25 Socket Head Screw", lambda: shcs(4, 25), BLACK, at(343, y + dy, 1250, rx=180))


def bins():
    S = "Bins"
    place(S, "Bin Locator Plate", lambda: cut(box(178, 5, TOP, 152, 233, 5), *(cone((x, y, TOP + 1.4), Z, 2.5, 5, 3.7)
                                                                             for x, y in BIN_TRAY_SCREWS)),
          ALU_PLATE, TopLoc_Location())
    for x, y in BIN_TRAY_SCREWS:
        place(S, "M5x12 Countersunk Screw", lambda: fhcs(5, 12), BLACK, at(x, y, TOP + 5))
    place(S, "Accept Bin", lambda: moved(shell_box(130, 100, 110, 3), 190, 20, TOP + 5), GREEN, TopLoc_Location())
    place(S, "Reject Bin", lambda: moved(shell_box(130, 100, 110, 3), 190, 128, TOP + 5), RED, TopLoc_Location())


def service_unit():
    S = "Pneumatics"
    place(S, "Service Unit Bracket", lambda: cut(fuse(box(-603, 120, 760, 3, 60, 100), box(-650, 120, 760, 47, 60, 3)),
                                                cyl((-630, 150, 755), Z, 17, 10)), ALU, TopLoc_Location())
    for dy in (-15, 15):
        screw_into_slot(S, 5, 10, "bhcs", (-600, 150 + dy, 840), "-x", "y", thick=3)
    place(S, "Filter Regulator with Gauge", lambda: fuse(cbox(-630, 150, 803, 40, 40, 80), cyl((-630, 150, 703), Z, 16, 60),
                                                        cyl((-650, 150, 820), (-1, 0, 0), 20, 14), cyl((-630, 150, 690), Z, 6, 13)),
          (0.30, 0.31, 0.34), TopLoc_Location())
    fitting = lambda: fuse(prism(hexagon(12), 6), cyl((0, 0, 6), Z, 6, 10))  # noqa: E731
    place(S, "Push-in Fitting 8mm", fitting, (0.70, 0.70, 0.72), at(-630, 170, 810, rx=-90))
    place(S, "Push-in Fitting 8mm", fitting, (0.70, 0.70, 0.72), at(-630, 130, 810, rx=90))


def valve_manifold():
    S = "Pneumatics"
    place(S, "Valve Manifold 2-Station", lambda: cut(box(-340, 230, TOP, 80, 40, 25),
                                                   *(cyl((x, y, TOP - 1), Z, 2.7, 27) for x, y in MANIFOLD_SCREWS)),
          (0.55, 0.57, 0.60), TopLoc_Location())
    for x, y in MANIFOLD_SCREWS:
        place(S, "M5x30 Socket Head Screw", lambda: shcs(5, 30), BLACK, at(x, y, TOP + 25))
    for x in (-318, -282):
        place(S, "Solenoid Valve 5/2 24VDC", lambda: fuse(cbox(0, 0, 30, 18, 40, 60), cbox(0, -6, 66, 16, 26, 14)),
              (0.20, 0.22, 0.25), at(x, 250, TOP + 25))
    for x in (-318, -282):
        for dy in (8, 16):
            place(S, "Push-in Fitting 6mm", lambda: fuse(prism(hexagon(10), 5), cyl((0, 0, 5), Z, 5, 9)), (0.70, 0.70, 0.72),
                  at(x, 250 + dy, TOP + 85))
    for y in (238, 262):
        place(S, "Exhaust Silencer 1/8", lambda: fuse(prism(hexagon(10), 5), cyl((0, 0, 5), Z, 5.5, 14)), (0.55, 0.45, 0.25),
              at(-340, y, TOP + 12, ry=-90))
    place(S, "Push-in Fitting 8mm", lambda: fuse(prism(hexagon(12), 6), cyl((0, 0, 6), Z, 6, 10)), (0.70, 0.70, 0.72),
          at(-260, 250, TOP + 12, ry=90))


def grommets():
    S = "Cabling"
    for x, y in GROMMETS:
        place(S, "Cable Pass-Through Grommet 50", lambda: cut(fuse(cyl((0, 0, 0), Z, 32, 3), cyl((0, 0, -10), Z, 25, 10)),
                                                             cyl((0, 0, -11), Z, 20, 15)), BLACK, at(x, y, TOP))


def cable(name, pts, r, rgb):
    place("Cabling", name, lambda: tube(pts, r), rgb, TopLoc_Location())


def cables():
    g0x, g0y = GROMMETS[0]
    g2x, g2y = GROMMETS[2]
    top = EZ + EH + 14            # just above the glands
    gx = [gland_xy(i)[0] for i in range(4)]
    gy = gland_xy(0)[1]
    cable("Stepper Motor Cable", [(518, UY + 20, 1240), (530, UY + 20, 1240), (530, UY + 20, TOP + 4), (530, g0y + 4, TOP + 4),
                                  (g0x + 6, g0y + 4, TOP + 4), (g0x + 6, g0y + 4, 800), (g0x + 6, gy, 800), (gx[3], gy, 800),
                                  (gx[3], gy, top)], 3.5, CABLE)
    cable("Sensor Cable Inductive", [(388, CY, 990), (398, CY, 990), (398, -30, 990), (398, -30, TOP + 3), (442, -30, TOP + 3),
                                     (442, g0y - 8, TOP + 3), (g0x - 8, g0y - 8, TOP + 3), (g0x - 8, g0y - 8, 792),
                                     (g0x - 8, gy - 8, 792), (gx[2], gy - 8, 792), (gx[2], gy - 8, top)], 2.5, CABLE_GREY)
    cable("Sensor Cable Colour", [(150, CY + 99, 1035), (150, -10, 1035), (150, -10, TOP + 3), (434, -10, TOP + 3),
                                  (434, g0y + 12, TOP + 3), (g0x - 14, g0y + 12, TOP + 3), (g0x - 14, g0y + 12, 786),
                                  (g0x - 14, gy + 8, 786), (gx[2], gy + 8, 786), (gx[2], gy + 8, top)], 2.5, CABLE_GREY)
    cable("Sensor Cable Photoelectric", [(-380, CY + 99, 1035), (-380, 0, 1035), (-380, 0, TOP + 3), (426, 0, TOP + 3),
                                         (426, g0y - 16, TOP + 3), (g0x + 14, g0y - 16, TOP + 3), (g0x + 14, g0y - 16, 780),
                                         (g0x + 14, gy, 780), (gx[1], gy, 780), (gx[1], gy, top)], 2.5, CABLE_GREY)
    cable("Gear Motor Cable", [(-340, CY - 107, 1000), (-340, CY - 107, 1010), (-340, -330, 1010), (-340, -330, TOP + 4),
                               (g2x, -330, TOP + 4), (g2x, g2y, TOP + 4), (g2x, g2y, 800), (g2x, gy, 800), (gx[3] + 10, gy, 800),
                               (gx[3] + 10, gy, top)], 3.5, CABLE)
    cable("Main Power Cable", [(EX + EW + 16, EY + 105, EZ + 60), (EX + EW + 80, EY + 105, EZ + 60), (EX + EW + 80, EY + 105, 30),
                               (EX + EW + 80, -420, 30)], 5, CABLE)


def hoses():
    cable("Air Hose 8mm Supply", [(-630, 186, 810), (-630, 200, 810), (-630, 200, 790), (-300, 200, 790), (-300, 300, 790),
                                  (-300, 300, TOP + 12), (-244, 300, TOP + 12), (-244, 250, TOP + 12)], 4, HOSE)
    for i, x in enumerate((-318, -282)):
        cable(f"Air Hose 6mm Valve {i + 1}", [(x, 262, TOP + 94), (x, 262, 1235 + i * 7), (345, 262, 1235 + i * 7),
                                              (345, 200, 1235 + i * 7)], 3, HOSE)


# Guarding: 30-series posts on the worktop corners
PX, PY, GUARD_TOP = 585.0, 335.0, 1500.0


def guard_posts():
    S = "Guarding"
    for sx in (-1, 1):
        for sy in (-1, 1):
            place(S, "Aluminium Extrusion 30x30 L630", lambda: extrusion(30, 630), ALU, at(sx * PX, sy * PY, TOP))
    for sx in (-1, 1):
        for sy in (-1, 1):
            bracket_kit(S, trsf(sx * (PX - 15), sy * PY, TOP, rz=0 if sx < 0 else 180), s=30, nut_in_first=False, flip=True)


def guard_top():
    S = "Guarding"
    for sy in (-1, 1):
        place(S, "Aluminium Extrusion 30x30 L1140", lambda: extrusion(30, 1140), ALU, at(-570, sy * PY, GUARD_TOP - 15, ry=90))
    for sx in (-1, 1):
        place(S, "Aluminium Extrusion 30x30 L640", lambda: extrusion(30, 640), ALU, at(sx * PX, -320, GUARD_TOP - 15, rx=-90))
    for sy in (-1, 1):
        bracket_kit(S, trsf(-570, sy * PY, GUARD_TOP - 30, rz=0), s=30)
        bracket_kit(S, trsf(570, sy * PY, GUARD_TOP - 30, rz=180), s=30)
    for sx in (-1, 1):
        bracket_kit(S, trsf(sx * PX, -320, GUARD_TOP - 30, rz=90), s=30)
        bracket_kit(S, trsf(sx * PX, 320, GUARD_TOP - 30, rz=-90), s=30)


# Panels are screwed to the outside faces of the posts (z 875..1495); the right one stops short of
# the front right post, which carries the operator console.
ZC, PH = (TOP + 5 + GUARD_TOP - 5) / 2, GUARD_TOP - 5 - TOP - 5


def guard_panel_back():
    S = "Guarding"
    place(S, "Polycarbonate Guard Panel Back", lambda: cbox(0, 352, ZC, 1200, 4, PH), PC, TopLoc_Location(), opacity=0.25)
    for sx in (-1, 1):
        for z in (TOP + 120, GUARD_TOP - 150):
            screw_into_slot(S, 5, 10, "bhcs", (sx * PX, 350, z), "+y", "z", thick=4)


def guard_panels_sides():
    S = "Guarding"
    place(S, "Polycarbonate Guard Panel Left", lambda: cut(cbox(-602, 0, ZC, 4, 708, PH), cbox(-602, CY, 990, 10, 150, 90)),
          PC, TopLoc_Location(), opacity=0.25)
    place(S, "Polycarbonate Guard Panel Right", lambda: cbox(602, 21, ZC, 4, 666, PH), PC, TopLoc_Location(), opacity=0.25)
    for sy in (-1, 1):
        for z in (TOP + 120, GUARD_TOP - 150):
            screw_into_slot(S, 5, 10, "bhcs", (-600, sy * PY, z), "-x", "z", thick=4)
    for z in (TOP + 120, GUARD_TOP - 150):
        screw_into_slot(S, 5, 10, "bhcs", (600, PY, z), "+x", "z", thick=4)
    for y in (-250, 100):
        screw_into_slot(S, 5, 10, "bhcs", (600, y, GUARD_TOP - 15), "+x", "y", thick=4)


def guard_door():
    S = "Guarding"
    def door_frame():
        outer = box(-575, -370, TOP + 15, 1150, 20, GUARD_TOP - TOP - 30)
        return cut(outer, box(-555, -371, TOP + 35, 1110, 22, GUARD_TOP - TOP - 70),
                   box(-560, -362.5, TOP + 30, 1120, 5, GUARD_TOP - TOP - 60))
    place(S, "Guard Door Frame", door_frame, ALU, TopLoc_Location())
    place(S, "Polycarbonate Door Panel", lambda: box(-558, -362, TOP + 32, 1116, 4, GUARD_TOP - TOP - 64), PC,
          TopLoc_Location(), opacity=0.25)


def guard_door_hardware():
    S = "Guarding"
    for z in (TOP + 90, GUARD_TOP - 90):
        place(S, "Door Hinge 30", lambda: fuse(box(-600, -353, -20, 30, 3, 40), box(-600, -373, -20, 3, 20, 40),
                                              cyl((-598, -373, -20), Z, 4, 40), box(-597, -373, -20, 25, 3, 40)),
              (0.20, 0.20, 0.22), at(0, 0, z))
    for z in (TOP + 90, GUARD_TOP - 90):
        screw_into_slot(S, 5, 10, "bhcs", (-PX, -350, z), "-y", "z", thick=3)
    place(S, "Door Handle 120", lambda: fuse(cbox(-60, 0, 0, 12, 30, 12), cbox(60, 0, 0, 12, 30, 12), cbox(0, -15, 0, 132, 10, 12)),
          DARK, at(565, -385, (TOP + GUARD_TOP) / 2, ry=90))      # on the door frame's right stile
    for dz in (-60, 60):
        place(S, "M5x16 Socket Head Screw", lambda: shcs(5, 16), BLACK, at(565, -350, (TOP + GUARD_TOP) / 2 + dz, rx=-90))


def interlock():
    S = "Guarding"
    place(S, "Safety Interlock Switch", lambda: fuse(cbox(0, 0, 0, 30, 30, 75), cbox(-10, -5, 25, 12, 20, 20)), YELLOW,
          at(PX + 15, -365, 1400))
    for dz in (-25, 25):
        place(S, "M5x30 Socket Head Screw", lambda: shcs(5, 30), BLACK, at(PX + 15, -380, 1400 + dz, rx=90))
    place(S, "Interlock Actuator", lambda: fuse(cbox(0, 0, 0, 30, 10, 36), cbox(15, 0, 0, 20, 4, 14)), (0.30, 0.30, 0.32),
          at(552, -375, 1425))
    for dz in (-10, 10):
        place(S, "M4x12 Button Head Screw", lambda: bhcs(4, 12), BLACK, at(552, -380, 1425 + dz, rx=90))


CX0, CY0, CZ0 = 615.0, -350.0, 1000.0      # console: x 615..835, y -350..-200, z 1000..1300


def console_box():
    S = "Operator Console"
    for z in (1060, 1240):
        place(S, "Console Mounting Bracket", lambda: fuse(box(600, -348, -30, 3, 26, 60), box(603, -345, -12, 12, 20, 24)),
              DARK, at(0, 0, z))
    for z in (1060, 1240):
        for dz in (-22, 22):
            screw_into_slot(S, 5, 10, "bhcs", (600, -335, z + dz), "+x", "z", thick=3)
    def shell():
        b = moved(shell_box(220, 150, 300, 2, open_face="+y"), CX0, CY0, CZ0)
        holes = [cyl((x, CY0 - 1, z), Y, 11.2, 4) for x, z in ((660, 1060), (720, 1100), (765, 1100), (810, 1100), (765, 1045))]
        holes += [cyl((x, -275, CZ0 - 1), Z, 8, 4) for x in (690, 775)]
        return cut(b, box(CX0 + 15, CY0 - 1, CZ0 + 145, 190, 4, 130), *holes)
    place(S, "Operator Console Enclosure", shell, GREY_RAL7035, TopLoc_Location())
    for z in (1060, 1240):
        place(S, "M5x10 Button Head Screw", lambda: bhcs(5, 10), BLACK, at(617, -335, z, ry=90))


def console_devices():
    S = "Operator Console"
    place(S, "HMI Touch Panel 7in", lambda: fuse(cbox(0, -3, 0, 200, 6, 146), cbox(0, 20, 0, 186, 40, 132), cbox(0, -6.5, 0, 154, 1, 90)),
          (0.12, 0.12, 0.14), at(725, CY0, 1210))
    place(S, "Emergency Stop Legend Plate 60", lambda: cut(cyl((0, 0, 0), Z, 30, 1.2), cyl((0, 0, -1), Z, 11.2, 4)), YELLOW,
          at(660, CY0, 1060, rx=90))
    place(S, "Emergency Stop Button 40mm", lambda: fuse(cyl((0, 0, 1.2), Z, 15, 6), cyl((0, 0, 7.2), Z, 20, 9),
                                                       cone((0, 0, 16.2), Z, 20, 15, 5), cyl((0, 0, -40), Z, 11, 41.2)),
          RED, at(660, CY0, 1060, rx=90))
    for x, rgb, name in ((720, GREEN, "Pushbutton 22mm Green"), (765, RED, "Pushbutton 22mm Red"), (810, BLUE, "Pushbutton 22mm Blue")):
        place(S, name, pushbutton, rgb, at(x, CY0, 1100, rx=90))
    place(S, "Selector Switch 22mm 2-Position", lambda: fuse(cyl((0, 0, 0), Z, 14.5, 3.5), cbox(0, 0, 9, 8, 24, 11),
                                                            cyl((0, 0, -42), Z, 11, 42)), BLACK, at(765, CY0, 1045, rx=90))


def console_cabling():
    S = "Operator Console"
    for x in (690, 775):
        place(S, "Console Cable Gland", lambda: fuse(prism(hexagon(19), 5), cyl((0, 0, 5), Z, 7.5, 10)), DARK, at(x, -275, CZ0, rx=180))
    gx0, gy0 = gland_xy(0)
    place(S, "Console Cable", lambda: tube([(690, -275, CZ0 - 15), (690, -275, 790), (gx0, -275, 790), (gx0, gy0 - 8, 790),
                                             (gx0, gy0 - 8, EZ + EH + 14)], 3.5), CABLE, TopLoc_Location())


def tower_light():
    S = "Tower Light"
    x, y, z = PX, PY, GUARD_TOP
    place(S, "Tower Light Mounting Base", lambda: fuse(cyl((0, 0, 0), Z, 22, 8), cyl((0, 0, 8), Z, 12, 12)), DARK, at(x, y, z))
    place(S, "Tower Light Pole 160", lambda: cyl((0, 0, 0), Z, 10, 160), STEEL, at(x, y, z + 20))
    place(S, "Tower Light Base Unit", lambda: cyl((0, 0, 0), Z, 25, 30), DARK, at(x, y, z + 180))
    for i, (rgb, name) in enumerate(((GREEN, "Green"), (AMBER, "Amber"), (RED, "Red"))):
        place(S, f"Tower Light Module {name}", lambda: fuse(cyl((0, 0, 0), Z, 25, 38), cyl((0, 0, 38), Z, 23, 2)), rgb,
              at(x, y, z + 210 + i * 40))
    place(S, "Tower Light Cap", lambda: fuse(cyl((0, 0, 0), Z, 25, 10), cone((0, 0, 10), Z, 25, 18, 6)), WHITE, at(x, y, z + 330))


BUILD = [frame, lambda: frame_ring(200), lambda: frame_ring_brackets(200), lambda: frame_ring(820),
         lambda: frame_ring_brackets(820), shelf, worktop_nuts, worktop,
         enclosure_body, enclosure_plate_rails_ducts, enclosure_devices, enclosure_glands,
         conveyor_frame, conveyor_rollers, conveyor_bearings, conveyor_drive, conveyor_guides, conveyor_end_stop, conveyor_sensors,
         gantry_uprights, gantry_beam, gantry_rail, gantry_carriage, gantry_drive, gantry_belt, gantry_tool, gantry_vacuum,
         gantry_chain, gantry_switches, bins, service_unit, valve_manifold, grommets, cables, hoses,
         enclosure_door, guard_posts, guard_top, guard_panel_back, guard_panels_sides, guard_door, guard_door_hardware, interlock,
         console_box, console_devices, console_cabling, tower_light]


def main(out):
    for step in BUILD:
        step()
    n = A.write(out)
    print(f"Wrote {out}: {n} part instances, {len(A.protos)} distinct parts, {len(A.subs)} sub-assemblies")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "samples/sorting_cell.step")
