"""Procedural inline-4 DOHC direct-injection engine with real slider-crank kinematics.

Coordinate system (engine local, metres): X = crank axis, Z = cylinder axis (up),
intake side +Y, exhaust side -Y. The housing is sectioned on the -Y side (cutaway).
"""
import math
import bpy
import numpy as np
from mathutils import Vector, Matrix, Euler

from . import util as U

# ------------------------------------------------------------------ geometry
BORE_R = 0.043
CRANK_R = 0.043          # stroke 86 mm
ROD_L = 0.145
PIN_TO_CROWN = 0.032
CYL_PITCH = 0.096
CYL_X = [(-1.5 + i) * CYL_PITCH for i in range(4)]
DECK_Z = 0.2215
HEAD_TOP = 0.335
COVER_TOP = 0.395
VALVE_TILT = math.radians(20)
VALVE_LEN = 0.105
CAM_BASE = 0.016
VALVE_LIFT = 0.0095
SEAT_Y = 0.017
SEAT_Z = 0.2315
VALVE_DX = 0.018
INJ_TIP = Vector((0, 0.036, 0.2275))
INJ_DIR = Vector((0, -0.55, -0.835)).normalized()

THROW = [0, 180, 180, 0]           # crank throw angle (deg) per cylinder
PHASE = [0, 540, 180, 360]         # 4-stroke cycle offset, firing order 1-3-4-2
INTAKE = (345, 585)                # cycle degrees (0 = firing TDC)
EXHAUST = (135, 375)
INJECT = (380, 470)
SPARK = 712


def axis_u(side):
    """Valve axis (unit vector, pointing from seat up towards the cam)."""
    s = 1 if side == "in" else -1
    return Vector((0, s * math.sin(VALVE_TILT), math.cos(VALVE_TILT)))


def seat(i, side, k):
    s = 1 if side == "in" else -1
    return Vector((CYL_X[i] + (k - 0.5) * 2 * VALVE_DX, s * SEAT_Y, SEAT_Z))


def cam_center(side):
    s = seat(0, side, 0)
    c = s + axis_u(side) * (VALVE_LEN + CAM_BASE + 0.004)
    return c.y, c.z


# ----------------------------------------------------------------- kinematics
def lift_profile(psi, window):
    a, b = window
    d = (psi - a) % 720
    span = b - a
    if d > span:
        return 0.0
    return math.sin(math.pi * d / span) ** 2


def piston_pin_z(alpha):
    return CRANK_R * math.cos(alpha) + math.sqrt(ROD_L ** 2 - (CRANK_R * math.sin(alpha)) ** 2)


def cylinder_state(theta_deg, i):
    """Returns dict describing cylinder i at crank angle theta (degrees)."""
    alpha = math.radians(theta_deg - THROW[i])
    psi = (theta_deg - PHASE[i]) % 720
    return dict(
        alpha=alpha,
        psi=psi,
        pin=(CRANK_R * math.sin(alpha), CRANK_R * math.cos(alpha)),
        pz=piston_pin_z(alpha),
        lift_in=VALVE_LIFT * lift_profile(psi, INTAKE),
        lift_ex=VALVE_LIFT * lift_profile(psi, EXHAUST),
    )


def combustion_intensity(psi):
    """0..1 flame brightness: ignition just before TDC, decays through the power stroke."""
    d = (psi - SPARK) % 720
    if d > 120:
        return 0.0, 0.0
    if d < 10:
        return d / 10.0, 1.0 - d / 10.0
    return math.exp(-(d - 10) / 32.0), 0.0


def spark_intensity(psi):
    d = (psi - (SPARK - 6)) % 720
    return max(0.0, 1.0 - abs(d - 4) / 4.0) if d < 8 else 0.0


# ------------------------------------------------------------------ materials
def make_materials():
    M = {}
    M["alu_cast"] = U.principled("Alu_Cast", (0.62, 0.63, 0.64), 1.0, 0.42, bump_scale=900, bump_strength=0.25, rough_noise=0.08)
    M["alu_machined"] = U.principled("Alu_Machined", (0.86, 0.87, 0.88), 1.0, 0.16, aniso=0.6)
    M["steel"] = U.principled("Steel_Forged", (0.56, 0.57, 0.6), 1.0, 0.2, aniso=0.4, rough_noise=0.05, bump_scale=300)
    M["steel_polish"] = U.principled("Steel_Polished", (0.9, 0.9, 0.92), 1.0, 0.07)
    M["steel_dark"] = U.principled("Steel_Dark", (0.12, 0.12, 0.13), 1.0, 0.3)
    M["liner"] = U.principled("Liner_Honed", (0.55, 0.55, 0.57), 0.55, 0.38, aniso=0.3, bump_scale=2000, bump_strength=0.1)
    M["bearing"] = U.principled("Bearing_Bronze", (0.85, 0.55, 0.3), 1.0, 0.18)
    M["section"] = U.principled("Section_Cut", (0.42, 0.03, 0.01), 0.0, 0.5, coat=0.25, coat_rough=0.3)
    M["cover"] = U.principled("Cover_Crinkle", (0.42, 0.012, 0.012), 0.2, 0.42, coat=0.6, coat_rough=0.2,
                              bump_scale=700, bump_strength=0.6)
    M["black"] = U.principled("Black_Plastic", (0.015, 0.015, 0.017), 0.0, 0.38, coat=0.3, coat_rough=0.3)
    M["ceramic"] = U.principled("Ceramic", (0.88, 0.88, 0.85), 0.0, 0.18)
    M["valve_spring"] = U.principled("Spring", (0.05, 0.12, 0.42), 0.8, 0.22)
    M["piston"] = U.principled("Piston", (0.74, 0.75, 0.77), 1.0, 0.24, bump_scale=1500, bump_strength=0.08)
    M["crown"] = U.principled("Piston_Crown", (0.32, 0.31, 0.3), 1.0, 0.33)
    M["carbon"] = U.principled("Carbon", (0.02, 0.02, 0.022), 0.0, 0.25, coat=1.0, coat_rough=0.02,
                               bump_scale=2500, bump_strength=0.15)
    M["fuel"] = U.principled("Fuel", (1.0, 0.55, 0.12), 0.0, 0.25, emission=(1.0, 0.45, 0.06),
                             emission_strength=6.0, transmission=0.3)
    M["air"] = U.principled("Air", (0.3, 0.6, 1.0), 0.0, 0.3, emission=(0.25, 0.6, 1.0), emission_strength=4.0)
    M["flame"] = U.glow_material("Flame", (1.0, 0.42, 0.08), 0.0, falloff=1.2)
    M["spark"] = U.emission_material("Spark", (0.6, 0.75, 1.0), 0.0)
    return M


# ------------------------------------------------------------------- builders
def _crank_web(col, mat, x, throw_up):
    s = 1 if throw_up else -1
    pts = []
    for k in range(13):
        a = math.pi * k / 12
        pts.append((0.031 * math.cos(a), s * (CRANK_R + 0.031 * math.sin(a))))
    for k in range(15):
        a = math.radians(200 + 140 * k / 14)
        pts.append((0.068 * math.cos(math.pi - a), s * 0.068 * math.sin(a)))
    if not throw_up:
        pts = pts[::-1]
    w = U.extrude_polygon("CrankWeb", pts if throw_up else pts, 0.013, col, mat, offset=x)
    U.bevel(w, 0.0018, 2, 30)
    U.apply_modifiers(w)
    U.set_smooth(w, True, 35)
    return w


def build_crankshaft(col, M):
    parts = []
    for xm in [-0.192, -0.096, 0.0, 0.096, 0.192]:
        parts.append(U.cylinder("Main", 0.026, 0.026, col, M["steel_polish"], 48, "X", (xm, 0, 0)))
    for i, x in enumerate(CYL_X):
        up = THROW[i] == 0
        parts.append(U.cylinder("Pin", 0.024, 0.024, col, M["steel_polish"], 48, "X",
                                (x, 0, CRANK_R if up else -CRANK_R)))
        for dx in (-0.0185, 0.0185):
            parts.append(_crank_web(col, M["steel"], x + dx, up))
    # snout + pulley/damper at front, flange + flywheel at rear
    parts.append(U.cylinder("Snout", 0.02, 0.06, col, M["steel"], 32, "X", (0.235, 0, 0)))
    pul = U.lathe("Damper", [(0.0, -0.016), (0.065, -0.016), (0.07, -0.012), (0.07, 0.012), (0.065, 0.016),
                             (0.03, 0.016), (0.03, 0.02), (0.0, 0.02)], col, M["steel_dark"], 96, "X")
    pul.location = (0.262, 0, 0)
    parts.append(pul)
    # flywheel with ring gear teeth
    teeth = 110
    pts = []
    for k in range(teeth * 2):
        a = 2 * math.pi * k / (teeth * 2)
        r = 0.148 if k % 2 == 0 else 0.143
        pts.append((r * math.cos(a), r * math.sin(a)))
    fw = U.extrude_polygon("Flywheel", pts, 0.018, col, M["steel"], offset=-0.245)
    U.bevel(fw, 0.0008, 1, 30)
    U.apply_modifiers(fw)
    U.set_smooth(fw, True, 30)
    parts.append(fw)
    face = U.lathe("FlyFace", [(0.0, 0.0), (0.12, 0.0), (0.122, 0.003), (0.05, 0.003), (0.05, 0.006), (0.0, 0.006)],
                   col, M["alu_machined"], 96, "X")
    face.location = (-0.236, 0, 0)
    parts.append(face)
    crank = U.join(parts, "Crankshaft")
    return crank


def build_conrod(col, M, name):
    parts = []
    big = U.lathe(name + "_big", [(0.0245, -0.011), (0.033, -0.011), (0.033, 0.011), (0.0245, 0.011)],
                  col, M["steel"], 48, "X", cap=False, closed=True)
    parts.append(big)
    shell = U.lathe(name + "_brg", [(0.0241, -0.0105), (0.0246, -0.0105), (0.0246, 0.0105), (0.0241, 0.0105)],
                    col, M["bearing"], 48, "X", cap=False, closed=True)
    parts.append(shell)
    small = U.lathe(name + "_small", [(0.0105, -0.0095), (0.0155, -0.0095), (0.0155, 0.0095), (0.0105, 0.0095)],
                    col, M["steel"], 32, "X", cap=False, closed=True)
    small.location = (0, 0, ROD_L)
    parts.append(small)
    # tapered I-beam (side profile in YZ, extruded along X)
    beam_pts = [(-0.017, 0.028), (0.017, 0.028), (0.0095, ROD_L - 0.013), (-0.0095, ROD_L - 0.013)]
    beam = U.extrude_polygon(name + "_beam", beam_pts, 0.018, col, M["steel"])
    U.bevel(beam, 0.002, 2, 30)
    U.apply_modifiers(beam)
    parts.append(beam)
    # bolts on the cap
    for sy in (-0.026, 0.026):
        parts.append(U.cylinder("bolt", 0.0042, 0.034, col, M["steel_dark"], 16, "Z", (0, sy, -0.012)))
    rod = U.join(parts, name)
    U.set_smooth(rod, True, 35)
    return rod


def build_piston(col, M, name):
    prof = [(0.0, 0.0035), (0.018, 0.0028), (0.034, 0.0012), (0.0415, 0.0), (0.0428, -0.0012),
            (0.0428, -0.024), (0.0426, -0.03), (0.0423, -0.062), (0.039, -0.066), (0.0, -0.066)]
    body = U.lathe(name, prof, col, M["piston"], 96, "Z", sharp_angle=50)
    parts = [body]
    crown = U.lathe(name + "_crown", [(0.0, 0.0038), (0.018, 0.0031), (0.034, 0.0015), (0.0405, 0.0004), (0.0, 0.0004)],
                    col, M["crown"], 96, "Z")
    parts.append(crown)
    for z in (-0.0055, -0.0105, -0.0165):
        ring = U.lathe(name + "_ring", [(0.0425, z - 0.0009), (0.0431, z - 0.0009), (0.0431, z + 0.0009), (0.0425, z + 0.0009)],
                       col, M["steel_dark"], 96, "Z", cap=False)
        parts.append(ring)
    pin = U.cylinder(name + "_pin", 0.0105, 0.07, col, M["steel_polish"], 32, "X", (0, 0, -PIN_TO_CROWN))
    parts.append(pin)
    p = U.join(parts, name)
    return p


def build_valve(col, M, name, head_r):
    prof = [(0.0, 0.0), (head_r, 0.0), (head_r, 0.0016), (head_r * 0.82, 0.0035), (0.0034, 0.012),
            (0.0029, 0.02), (0.0029, VALVE_LEN - 0.01), (0.0026, VALVE_LEN - 0.006),
            (0.0029, VALVE_LEN), (0.0, VALVE_LEN)]
    v = U.lathe(name, prof, col, M["steel_polish"], 48, "Z", sharp_angle=50)
    # retainer + spring + bucket tappet (move with valve, except spring which compresses)
    ret = U.lathe(name + "_ret", [(0.003, VALVE_LEN - 0.019), (0.0105, VALVE_LEN - 0.017), (0.0105, VALVE_LEN - 0.015),
                                  (0.003, VALVE_LEN - 0.013)], col, M["steel"], 32, "Z")
    tap = U.lathe(name + "_tap", [(0.0, VALVE_LEN + 0.004), (0.0135, VALVE_LEN + 0.004), (0.0135, VALVE_LEN - 0.018),
                                  (0.0115, VALVE_LEN - 0.018)], col, M["alu_machined"], 48, "Z")
    v = U.join([v, ret, tap], name)
    return v


def build_cam(col, M, name, side):
    """Camshaft with 8 lobes; lobe noses phased to drive each valve with the same timing used for lift."""
    cy, cz = cam_center(side)
    window = INTAKE if side == "in" else EXHAUST
    center = (window[0] + (window[1] - window[0]) / 2)
    parts = [U.cylinder(name + "_shaft", 0.012, 0.47, col, M["steel"], 32, "X")]
    u = axis_u(side)
    # direction from cam centre towards the tappet, in the YZ plane
    down = math.atan2(-u.z, -u.y)  # angle in (y,z) plane
    span = (window[1] - window[0]) / 2  # half duration in cam degrees *2 -> crank degrees
    for i, x in enumerate(CYL_X):
        # cam rotation = -theta/2 (we rotate the shaft about X by -theta/2)
        theta_peak = PHASE[i] + center
        nose = down + math.radians(theta_peak / 2.0)
        pts = []
        for k in range(120):
            g = 2 * math.pi * k / 120
            d = math.degrees((g - nose + math.pi) % (2 * math.pi) - math.pi)  # cam deg from nose
            crank_off = d * 2
            if abs(crank_off) < span:
                lift = VALVE_LIFT * math.cos(math.pi * crank_off / (2 * span)) ** 2
            else:
                lift = 0.0
            r = CAM_BASE + lift
            pts.append((r * math.cos(g), r * math.sin(g)))
        for dx in (-VALVE_DX, VALVE_DX):
            lobe = U.extrude_polygon(name + "_lobe", pts, 0.014, col, M["steel_polish"], offset=x + dx)
            U.set_smooth(lobe, True, 30)
            parts.append(lobe)
        parts.append(U.cylinder(name + "_jr", 0.0135, 0.016, col, M["steel_polish"], 32, "X", (x + 0.048, 0, 0)))
    # sprocket at the front
    teeth = 34
    sp = []
    for k in range(teeth * 2):
        a = 2 * math.pi * k / (teeth * 2)
        r = 0.052 if k % 2 == 0 else 0.048
        sp.append((r * math.cos(a), r * math.sin(a)))
    spr = U.extrude_polygon(name + "_sprocket", sp, 0.012, col, M["steel_dark"], offset=0.232)
    parts.append(spr)
    cam = U.join(parts, name)
    cam.location = (0, cy, cz)
    return cam


def build_housing(col, M, work):
    """Block + head + cam cover + oil pan, with bores, water jacket, ports, and a section cut on -Y."""
    # --- block
    blk = U.box("Block", (0.46, 0.17, 0.3), col, M["alu_cast"], center=(0, 0, 0.072))
    U.bevel(blk, 0.006, 3, 40, apply=True)
    crankcase = U.box("Crankcase", (0.46, 0.24, 0.13), col, M["alu_cast"], center=(0, 0, -0.005))
    U.bevel(crankcase, 0.012, 3, 40, apply=True)
    U.boolean(blk, crankcase, "UNION")
    bpy.data.objects.remove(crankcase)
    # ribs on the crankcase side
    for x in [-0.192, -0.096, 0.0, 0.096, 0.192]:
        rib = U.box("Rib", (0.012, 0.27, 0.11), col, M["alu_cast"], center=(x, 0, -0.01))
        U.bevel(rib, 0.004, 2, 40, apply=True)
        U.boolean(blk, rib, "UNION")
        bpy.data.objects.remove(rib)
    cutters = []
    cav = U.cylinder("CrankCavity", 0.083, 0.43, work, None, 64, "X")
    cutters.append(cav)
    cav2 = U.box("CrankCavity2", (0.43, 0.2, 0.1), work, None, center=(0, 0, -0.06))
    cutters.append(cav2)
    for x in CYL_X:
        cutters.append(U.cylinder("Bore", BORE_R + 0.0005, 0.3, work, None, 96, "Z", (x, 0, 0.13)))
        jk = U.lathe("Jacket", [(0.0505, 0.07), (0.057, 0.07), (0.057, 0.205), (0.0505, 0.205)], work, None, 64, cap=False, closed=True)
        jk.location = (x, 0, 0)
        cutters.append(jk)
    for c in cutters:
        U.boolean(blk, c, "DIFFERENCE")
        bpy.data.objects.remove(c)
    # --- cylinder liners (separate darker steel sleeves visible in section)
    # --- head
    head = U.box("Head", (0.46, 0.2, HEAD_TOP - DECK_Z), col, M["alu_cast"], center=(0, 0, (HEAD_TOP + DECK_Z) / 2))
    U.bevel(head, 0.006, 3, 40, apply=True)
    cutters = []
    for side in ("in", "ex"):
        cy, cz = cam_center(side)
        cutters.append(U.cylinder("CamTunnel", 0.03, 0.43, work, None, 48, "X", (0, cy, cz)))
        trough = U.box("CamTrough", (0.43, 0.075, 0.07), work, None, center=(0, cy, cz + 0.03))
        cutters.append(trough)
    for i, x in enumerate(CYL_X):
        ch = U.lathe("Chamber", [(0.0, 0.0), (0.0425, 0.0), (0.036, 0.008), (0.02, 0.0135), (0.0, 0.015)], work, None, 64)
        ch.location = (x, 0, DECK_Z - 0.0005)
        cutters.append(ch)
        for side in ("in", "ex"):
            u = axis_u(side)
            s = 1 if side == "in" else -1
            for k in (0, 1):
                p = seat(i, side, k)
                guide = U.cylinder("Guide", 0.0045, 0.16, work, None, 16, "Z")
                guide.matrix_world = Matrix.Translation(p + u * 0.08) @ Euler((-s * VALVE_TILT, 0, 0)).to_matrix().to_4x4()
                cutters.append(guide)
                well = U.cylinder("SpringWell", 0.0145, 0.06, work, None, 32, "Z")
                well.matrix_world = Matrix.Translation(p + u * (VALVE_LEN - 0.012)) @ Euler((-s * VALVE_TILT, 0, 0)).to_matrix().to_4x4()
                cutters.append(well)
            # port: from between the two seats outwards to the side face
            pa = Vector((x, s * 0.022, SEAT_Z + 0.008))
            pb = Vector((x, s * 0.13, SEAT_Z + (0.06 if side == "in" else 0.035)))
            d = pb - pa
            port = U.cylinder("Port", 0.017 if side == "in" else 0.015, d.length + 0.02, work, None, 32, "Z")
            port.matrix_world = Matrix.Translation((pa + pb) / 2) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4()
            cutters.append(port)
        plug = U.cylinder("PlugWell", 0.011, 0.24, work, None, 32, "Z", (x, 0, 0.33))
        cutters.append(plug)
        inj = U.cylinder("InjBore", 0.0065, 0.2, work, None, 24, "Z")
        inj.matrix_world = Matrix.Translation(INJ_TIP - INJ_DIR * 0.1) @ (-INJ_DIR).to_track_quat("Z", "Y").to_matrix().to_4x4()
        cutters.append(inj)
    for c in cutters:
        U.boolean(head, c, "DIFFERENCE")
        bpy.data.objects.remove(c)
    # --- cam cover
    cover = U.box("CamCover", (0.47, 0.2, COVER_TOP - HEAD_TOP), col, M["cover"], center=(0, 0, (COVER_TOP + HEAD_TOP) / 2 + 0.001))
    U.bevel(cover, 0.022, 5, 40, apply=True)
    inner = U.box("CoverInner", (0.45, 0.18, COVER_TOP - HEAD_TOP), work, None, center=(0, 0, (COVER_TOP + HEAD_TOP) / 2 - 0.006))
    U.boolean(cover, inner, "DIFFERENCE")
    bpy.data.objects.remove(inner)
    for x in CYL_X:
        tubec = U.cylinder("PlugTube", 0.017, 0.2, work, None, 32, "Z", (x, 0, 0.38))
        U.boolean(cover, tubec, "DIFFERENCE")
        bpy.data.objects.remove(tubec)
    # --- oil pan
    pan = U.box("OilPan", (0.44, 0.22, 0.1), col, M["alu_cast"], center=(0, 0, -0.118))
    U.bevel(pan, 0.018, 4, 40, apply=True)
    panin = U.box("PanIn", (0.42, 0.2, 0.1), work, None, center=(0, 0, -0.105))
    U.boolean(pan, panin, "DIFFERENCE")
    bpy.data.objects.remove(panin)
    # --- timing cover (front)
    tc = U.box("TimingCover", (0.02, 0.2, 0.5), col, M["black"], center=(0.245, 0, 0.13))
    U.bevel(tc, 0.008, 3, 40, apply=True)

    liners = []
    for x in CYL_X:
        ln = U.lathe("Liner", [(BORE_R + 0.0005, 0.0), (BORE_R + 0.0035, 0.0), (BORE_R + 0.0035, DECK_Z - 0.0003),
                               (BORE_R + 0.0005, DECK_Z - 0.0003)], col, M["liner"], 96, cap=False, closed=True)
        ln.location = (x, 0, 0.0)
        liners.append(ln)
    # main bearing bulkheads
    for xm in [-0.192, -0.096, 0.0, 0.096, 0.192]:
        bh = U.box("Bulkhead", (0.014, 0.19, 0.115), col, M["alu_cast"], center=(xm, 0, -0.035))
        hole = U.cylinder("MainHole", 0.0265, 0.05, work, None, 48, "X", (xm, 0, 0))
        U.boolean(bh, hole, "DIFFERENCE")
        bpy.data.objects.remove(hole)
        U.boolean(blk, bh, "UNION")
        bpy.data.objects.remove(bh)
    housing = [blk, head, cover, pan, tc] + liners
    for h in housing:
        U.set_smooth(h, True, 30)
    return housing


HEAD_CUT_Y = 0.058


def add_section(housing, col, M):
    """Animated stepped cutaway. Block-level parts are sectioned at y=0, the head and cam cover at
    y=HEAD_CUT_Y so the intake valvetrain is exposed. Both cutters ride on 'SectionDriver' (anim X)."""
    drv = U.empty("SectionDriver", (0, 0, 0), col)
    ca = U.box("SectionCutterBlock", (1.2, 0.6, 1.2), col, M["section"], center=(0, -0.3005, -0.05))
    cb = U.box("SectionCutterHead", (1.2, 0.6, 0.6), col, M["section"], center=(0, -0.3 + HEAD_CUT_Y, 0.3 + DECK_Z - 0.002))
    for c in (ca, cb):
        c.hide_render = True
        c.display_type = "WIRE"
        c.parent = drv
    for h in housing:
        hi = h.name.startswith(("Head", "CamCover"))
        U.boolean(h, cb if hi else ca, "DIFFERENCE", apply=False, transfer_material=True)
    return drv


def build_static_parts(col, M):
    parts = []
    # spark plugs + ignition coils
    for x in CYL_X:
        plug = U.lathe("SparkPlug", [(0.0, -0.002), (0.0012, -0.002), (0.0012, 0.004), (0.006, 0.004), (0.007, 0.018),
                                     (0.0075, 0.03), (0.0085, 0.03), (0.0085, 0.045), (0.007, 0.047)], col, M["steel"], 6, "Z",
                        sharp_angle=20)
        plug.location = (x, 0, DECK_Z + 0.009)
        cer = U.lathe("Insulator", [(0.0, 0.047), (0.0065, 0.047), (0.0062, 0.09), (0.0045, 0.1), (0.0, 0.1)], col, M["ceramic"], 32)
        cer.location = (x, 0, DECK_Z + 0.009)
        coil = U.lathe("Coil", [(0.0, 0.17), (0.0095, 0.17), (0.0095, 0.19), (0.016, 0.19), (0.016, 0.235),
                                (0.022, 0.24), (0.022, 0.255), (0.0, 0.258)], col, M["black"], 48)
        coil.location = (x, 0, DECK_Z)
        parts += [plug, cer, coil]
    # injectors + fuel rail
    for x in CYL_X:
        inj = U.lathe("Injector", [(0.0, 0.0), (0.0024, 0.0), (0.003, 0.004), (0.0042, 0.006), (0.0042, 0.04), (0.0065, 0.045),
                                   (0.0065, 0.07), (0.0075, 0.075), (0.0075, 0.098), (0.0, 0.1)], col, M["steel_polish"], 32)
        inj.matrix_world = Matrix.Translation(INJ_TIP + Vector((x, 0, 0))) @ (-INJ_DIR).to_track_quat("Z", "Y").to_matrix().to_4x4()
        parts.append(inj)
    rail_p = INJ_TIP - INJ_DIR * 0.1
    parts.append(U.cylinder("FuelRail", 0.011, 0.44, col, M["steel_polish"], 32, "X", (0, rail_p.y + 0.004, rail_p.z + 0.006)))
    # intake manifold: plenum + 4 curved runners + throttle body
    pl_y, pl_z = 0.24, 0.39
    parts.append(U.cylinder("Plenum", 0.055, 0.47, col, M["alu_machined"], 64, "X", (0, pl_y, pl_z)))
    for e in (-0.235, 0.235):
        cap = U.lathe("PlenumCap", [(0.0, 0.0), (0.055, 0.0), (0.058, 0.006), (0.0, 0.012)], col, M["alu_machined"], 64, "X")
        cap.location = (e, pl_y, pl_z)
        if e < 0:
            cap.rotation_euler = (0, 0, math.pi)
        parts.append(cap)
    tb = U.lathe("Throttle", [(0.035, 0.0), (0.042, 0.0), (0.042, 0.05), (0.046, 0.05), (0.046, 0.06), (0.035, 0.06)],
                 col, M["carbon"], 64, "X", cap=False, closed=True)
    tb.location = (0.24, pl_y, pl_z)
    parts.append(tb)
    for x in CYL_X:
        r = U.tube("Runner", [(x, 0.105, SEAT_Z + 0.07), (x, 0.15, 0.31), (x, 0.19, 0.39), (x, pl_y, pl_z)], 0.019, col,
                   M["alu_machined"])
        parts.append(r)
        fl = U.box("RunnerFlange", (0.05, 0.012, 0.05), col, M["alu_machined"], center=(x, 0.103, SEAT_Z + 0.068))
        fl.rotation_euler = (math.radians(-35), 0, 0)
        parts.append(fl)
    return parts


def build(col, work_col):
    M = make_materials()
    eng = {}
    eng["M"] = M
    eng["crank"] = build_crankshaft(col, M)
    eng["rods"] = [build_conrod(col, M, f"Conrod{i+1}") for i in range(4)]
    eng["pistons"] = [build_piston(col, M, f"Piston{i+1}") for i in range(4)]
    eng["valves"] = {}
    for i in range(4):
        for side in ("in", "ex"):
            for k in (0, 1):
                v = build_valve(col, M, f"Valve_{side}{i+1}{k}", 0.0165 if side == "in" else 0.0145)
                eng["valves"][(i, side, k)] = v
    eng["springs"] = {}
    for key in eng["valves"]:
        sp = U.helix("Spring", 0.0098, 0.0012, 1.0, 6.5, col, M["valve_spring"])
        eng["springs"][key] = sp
    eng["cams"] = {side: build_cam(col, M, f"Cam_{side}", side) for side in ("in", "ex")}
    eng["housing"] = build_housing(col, M, work_col)
    eng["static"] = build_static_parts(col, M)
    # flames + spark points + in-cylinder lights
    eng["flames"], eng["sparks"], eng["lights"] = [], [], []
    for i, x in enumerate(CYL_X):
        fl = U.cylinder(f"Flame{i+1}", BORE_R - 0.002, 1.0, col, M["flame"], 48, "Z", (x, 0, 0))
        fl.data.materials.clear()
        fmat = M["flame"].copy()
        fmat.name = f"Flame{i+1}"
        fl.data.materials.append(fmat)
        eng["flames"].append(fl)
        sp = U.lathe(f"SparkGlow{i+1}", [(0.0, -0.002), (0.0022, 0.0), (0.0, 0.002)], col, None, 16)
        smat = M["spark"].copy()
        sp.data.materials.append(smat)
        sp.location = (x, 0, DECK_Z + 0.0075)
        eng["sparks"].append(sp)
        ld = bpy.data.lights.new(f"CombLight{i+1}", "POINT")
        ld.color = (1.0, 0.5, 0.15)
        ld.shadow_soft_size = 0.02
        lo = bpy.data.objects.new(f"CombLight{i+1}", ld)
        col.objects.link(lo)
        lo.location = (x, 0, 0.2)
        eng["lights"].append(lo)
    # particles containers
    for nm, mat in (("FuelSpray", M["fuel"]), ("AirFlow", M["air"])):
        me = bpy.data.meshes.new(nm)
        ob = bpy.data.objects.new(nm, me)
        col.objects.link(ob)
        U.point_cloud_modifier(ob, mat)
        eng[nm] = ob
    return eng


def _add_heat_tint(mat):
    """Exhaust header heat discolouration: gold near ports, blue/purple further down."""
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 30
    add = nt.nodes.new("ShaderNodeMath")
    add.operation = "MULTIPLY_ADD"
    add.inputs[1].default_value = 3.0
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.0
    cr.elements[0].color = (0.25, 0.2, 0.35, 1)
    cr.elements[1].position = 1.0
    cr.elements[1].color = (0.85, 0.66, 0.4, 1)
    e = cr.elements.new(0.45)
    e.color = (0.35, 0.3, 0.6, 1)
    e2 = cr.elements.new(0.7)
    e2.color = (0.8, 0.5, 0.25, 1)
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], add.inputs[0])
    nt.links.new(noise.outputs["Fac"], add.inputs[2])
    m2 = nt.nodes.new("ShaderNodeMath")
    m2.operation = "SUBTRACT"
    m2.inputs[1].default_value = 0.2
    nt.links.new(add.outputs[0], m2.inputs[0])
    nt.links.new(m2.outputs[0], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])


# ------------------------------------------------------------------ animation
def pose(eng, theta_deg, frame=None):
    """Pose every moving part for crank angle theta. If frame is given, keyframe it."""
    def key(obj, *paths):
        if frame is not None:
            for p in paths:
                obj.keyframe_insert(p, frame=frame)

    eng["crank"].rotation_euler = (math.radians(-theta_deg), 0, 0)
    key(eng["crank"], "rotation_euler")
    for i, x in enumerate(CYL_X):
        st = cylinder_state(theta_deg, i)
        py, pz = st["pin"]
        rod = eng["rods"][i]
        rod.location = (x, py, pz)
        dy, dz = 0 - py, st["pz"] - pz
        rod.rotation_euler = (math.atan2(-dy, dz), 0, 0)
        key(rod, "location", "rotation_euler")
        pis = eng["pistons"][i]
        pis.location = (x, 0, st["pz"] + PIN_TO_CROWN)
        key(pis, "location")
        crown_z = st["pz"] + PIN_TO_CROWN
        for side in ("in", "ex"):
            u = axis_u(side)
            s = 1 if side == "in" else -1
            lift = st["lift_in"] if side == "in" else st["lift_ex"]
            for k in (0, 1):
                v = eng["valves"][(i, side, k)]
                p = seat(i, side, k) - u * lift
                v.matrix_world = Matrix.Translation(p) @ Euler((-s * VALVE_TILT, 0, 0)).to_matrix().to_4x4()
                key(v, "location", "rotation_euler")
                sp = eng["springs"][(i, side, k)]
                base = seat(i, side, k) + u * (VALVE_LEN - 0.052)
                top_len = 0.035 - lift
                sp.matrix_world = Matrix.Translation(base) @ Euler((-s * VALVE_TILT, 0, 0)).to_matrix().to_4x4() @ \
                    Matrix.Diagonal((1, 1, top_len, 1))
                key(sp, "location", "rotation_euler", "scale")
        # flame volume between piston crown and chamber roof
        fl = eng["flames"][i]
        inten, spk = combustion_intensity(st["psi"])
        h = max(0.001, DECK_Z + 0.012 - crown_z)
        fl.location = (x, 0, crown_z + h / 2 + 0.002)
        fl.scale = (1, 1, h)
        key(fl, "location", "scale")
        em = fl.data.materials[0].node_tree.nodes[fl.data.materials[0]["strength_node"]]
        k = min(1.0, inten)
        col = (1.0, 0.1 + 0.55 * k ** 1.5, 0.015 + 0.25 * k ** 3)   # white-yellow core -> deep orange -> ember
        if spk > 0:
            col = (0.5 + 0.5 * (1 - spk), 0.6, 1.0)  # blue flame kernel right after ignition
        em.inputs["Strength"].default_value = 3.5 * inten
        em.inputs["Color"].default_value = (*col, 1)
        if frame is not None:
            em.inputs["Strength"].keyframe_insert("default_value", frame=frame)
            em.inputs["Color"].keyframe_insert("default_value", frame=frame)
        lt = eng["lights"][i]
        lt.location = (x, -0.01, crown_z + 0.006)
        lt.data.energy = 6.0 * inten
        key(lt, "location")
        if frame is not None:
            lt.data.keyframe_insert("energy", frame=frame)
        sk = eng["sparks"][i]
        snode = [n for n in sk.data.materials[0].node_tree.nodes if n.type == "EMISSION"][0]
        snode.inputs["Strength"].default_value = 400.0 * spark_intensity(st["psi"])
        if frame is not None:
            snode.inputs["Strength"].keyframe_insert("default_value", frame=frame)
    for side, cam in eng["cams"].items():
        cam.rotation_euler = (math.radians(-theta_deg / 2.0), 0, 0)
        key(cam, "rotation_euler")


def make_linear(obj_list):
    for o in obj_list:
        ad = o.animation_data
        if ad and ad.action:
            for fc in _fcurves(ad.action):
                for kp in fc.keyframe_points:
                    kp.interpolation = "LINEAR"


def _fcurves(action):
    try:
        return list(action.fcurves)
    except AttributeError:
        out = []
        for layer in action.layers:
            for strip in layer.strips:
                for cb in strip.channelbags:
                    out += list(cb.fcurves)
        return out


# ---------------------------------------------------------------- particles
class Spray:
    """Deterministic fuel spray (6-plume DI injector) + intake air streak particles."""

    def __init__(self, eng, seed=7):
        rng = np.random.default_rng(seed)
        self.eng = eng
        self.N = 900
        self.plume = rng.integers(0, 6, self.N)
        self.birth = rng.random(self.N)
        self.speed = 0.75 + 0.5 * rng.random(self.N)
        self.jit = rng.normal(0, 1, (self.N, 3))
        self.size = 0.00035 + 0.0006 * rng.random(self.N) ** 2
        ax = INJ_DIR
        a = Vector((1, 0, 0)).cross(ax).normalized()
        b = ax.cross(a).normalized()
        self.dirs = []
        for k in range(6):
            ang = 2 * math.pi * k / 6
            spread = math.radians(17)
            d = (ax * math.cos(spread) + (a * math.cos(ang) + b * math.sin(ang)) * math.sin(spread)).normalized()
            self.dirs.append(np.array(d))
        self.dirs = np.array(self.dirs)
        self.A = 700
        self.a_birth = rng.random(self.A)
        self.a_off = rng.normal(0, 1, (self.A, 3))
        self.a_size = 0.0004 + 0.0004 * rng.random(self.A)
        self.a_sub = rng.integers(0, 2, self.A)

    def apply(self, theta_deg):
        fuel_p, fuel_r, air_p, air_r = [], [], [], []
        a0, a1 = INJECT
        span = a1 - a0
        for i, x in enumerate(CYL_X):
            st = cylinder_state(theta_deg, i)
            psi = st["psi"]
            crown = st["pz"] + PIN_TO_CROWN
            birth = a0 + self.birth * span
            age = psi - birth
            life = 70.0
            alive = (age > 0) & (age < life)
            if alive.any():
                idx = np.where(alive)[0]
                t = age[idx] / life
                dist = 0.075 * self.speed[idx] * (1 - np.exp(-3.0 * t)) / (1 - math.exp(-3.0))
                d = self.dirs[self.plume[idx]]
                spread = (0.0012 + 0.009 * t)[:, None] * self.jit[idx]
                p = np.array([x, INJ_TIP.y, INJ_TIP.z]) + d * dist[:, None] + spread
                ok = (p[:, 2] > crown + 0.001) & (np.hypot(p[:, 0] - x, p[:, 1]) < BORE_R - 0.001)
                fuel_p.append(p[ok])
                fuel_r.append(self.size[idx][ok] * (1.0 + 1.6 * t[ok]) * np.clip(1.4 - 1.4 * t[ok], 0, 1) ** 0.5)
            lift = st["lift_in"] / VALVE_LIFT
            if lift > 0.05:
                s = (self.a_birth + (psi - INTAKE[0]) / 55.0) % 1.0
                vis = self.a_birth < (lift * 0.9 + 0.1)
                sx = x + (self.a_sub - 0.5) * 2 * VALVE_DX
                q = np.clip(s / 0.55, 0, 1)
                r2 = np.clip((s - 0.55) / 0.45, 0, 1)
                py = np.where(s < 0.55, 0.125 - 0.105 * q, 0.02 - 0.06 * np.sin(r2 * 2.4))
                pz = np.where(s < 0.55, 0.30 - 0.072 * q ** 1.3, 0.228 - 0.07 * np.sin(r2 * 1.5))
                p = np.stack([sx, py, pz], 1) + self.a_off * (0.003 + 0.004 * r2[:, None])
                ok = vis & ((s < 0.55) | (p[:, 2] > crown + 0.002))
                air_p.append(p[ok])
                air_r.append(self.a_size[ok] * min(1.0, lift * 1.5))
        cat = lambda L, d: np.concatenate(L) if L else np.zeros(d)
        U.set_points(self.eng["FuelSpray"], cat(fuel_p, (0, 3)), cat(fuel_r, (0,)))
        U.set_points(self.eng["AirFlow"], cat(air_p, (0, 3)), cat(air_r, (0,)))
