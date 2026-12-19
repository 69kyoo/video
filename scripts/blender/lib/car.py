"""Procedural performance-car: lofted body from section profiles, wheels, LED signature, X-ray paint.

Car local frame: +X forward, Z up, ground at z=0. Roughly 4.6 x 1.95 x 1.14 m.
A different car is described by changing CAR_PROFILE (plain lists of (x, value) control points).
"""
import math
import bpy
import bmesh
import numpy as np

from . import util as U

CAR_PROFILE = {
    "half_width": [(-2.31, 0.0), (-2.29, 0.5), (-2.2, 0.8), (-2.0, 0.93), (-1.4, 0.99), (-0.7, 0.965), (0.3, 0.945),
                   (1.3, 0.96), (1.85, 0.92), (2.1, 0.8), (2.22, 0.6), (2.29, 0.32), (2.31, 0.0)],
    "z_bottom": [(-2.31, 0.64), (-2.29, 0.36), (-2.1, 0.25), (-1.6, 0.16), (0.0, 0.13), (1.7, 0.14), (2.1, 0.17),
                 (2.27, 0.22), (2.31, 0.42)],
    "z_mid": [(-2.31, 0.64), (-2.0, 0.7), (-1.35, 0.71), (0.0, 0.64), (1.3, 0.62), (2.0, 0.55), (2.31, 0.45)],
    "z_top": [(-2.31, 0.64), (-2.28, 0.84), (-2.1, 0.92), (-1.8, 0.95), (-1.2, 1.03), (-0.5, 1.12), (0.05, 1.14),
              (0.4, 1.11), (0.95, 0.925), (1.4, 0.87), (1.9, 0.79), (2.15, 0.69), (2.31, 0.45)],
    "cabin_ratio": [(-2.31, 0.95), (-1.9, 0.93), (-1.3, 0.76), (-0.6, 0.6), (0.3, 0.6), (0.85, 0.72), (1.1, 0.95),
                    (2.31, 0.95)],
    # hood valley between raised front fenders / rear haunches (depth in metres)
    "valley": [(-2.31, 0.0), (-2.0, 0.025), (-1.5, 0.02), (-1.2, 0.0), (0.85, 0.0), (1.1, 0.04), (1.9, 0.045), (2.31, 0.0)],
    "wheelbase": 2.72, "track": 0.85, "wheel_r": 0.36,
    # per-pixel shader zones (object space)
    "belt": 0.915, "belt_rear_rise": 0.045, "glass_x": (-1.8, 0.95), "roof": (-0.5, 0.36, 0.42, 1.06),
    "skirt_z": 0.225,
}


def _spline(ctrl, x):
    cx, cy = np.array(ctrl, float).T
    y = np.interp(x, cx, cy)
    k = np.array([1, 4, 6, 4, 1], float)
    k /= k.sum()
    yp = np.pad(y, 2, mode="edge")
    return np.convolve(yp, k, mode="valid")


def _smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def body_mesh(P, NS=170, NR=112):
    xs = -np.cos(np.linspace(0, np.pi, NS)) * P["half_width"][-1][0]  # denser near the ends
    hw = _spline(P["half_width"], xs)
    zb = _spline(P["z_bottom"], xs)
    zm = _spline(P["z_mid"], xs)
    zt = _spline(P["z_top"], xs)
    cr = _spline(P["cabin_ratio"], xs)
    va = _spline(P["valley"], xs)
    hw[0] = hw[-1] = 0.0
    verts = []
    phis = np.linspace(0, 2 * np.pi, NR, endpoint=False)
    for i, x in enumerate(xs):
        for ph in phis:
            c, s = math.cos(ph), math.sin(ph)
            if s >= 0:
                nu = 3.4
                yy = math.copysign(abs(c) ** (2 / nu), c)
                ss = abs(s) ** (2 / nu)
                w = 1 - (1 - cr[i]) * float(_smoothstep(0.25, 0.97, ss))
                y = hw[i] * yy * w
                z = zm[i] + (zt[i] - zm[i]) * ss - va[i] * (1 - abs(yy)) ** 2 * ss
            else:
                nl = 4.5
                yy = math.copysign(abs(c) ** (2 / nl), c)
                ss = abs(s) ** (2 / nl)
                y = hw[i] * yy * (1 - 0.1 * ss ** 2)
                z = zm[i] - (zm[i] - zb[i]) * ss
            verts.append((x, y, z))
    faces = []
    for i in range(NS - 1):
        for j in range(NR):
            j2 = (j + 1) % NR
            a, b = i * NR + j, i * NR + j2
            c2, d = (i + 1) * NR + j2, (i + 1) * NR + j
            faces.append((a, d, c2, b))
    return np.array(verts), faces


def _zone_masks(nt, P):
    """Returns (glass_socket, skirt_socket) computed from object-space position, antialiased."""
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])

    def node(op, a, b=None):
        n = nt.nodes.new("ShaderNodeMath")
        n.operation = op
        for k, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[k].default_value = v
            else:
                nt.links.new(v, n.inputs[k])
        return n.outputs[0]

    def step(v, edge, soft=0.004):
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.interpolation_type = "SMOOTHSTEP"
        mr.inputs["From Min"].default_value = edge - soft
        mr.inputs["From Max"].default_value = edge + soft
        nt.links.new(v, mr.inputs["Value"])
        return mr.outputs["Result"]

    X, Y, Z = sep.outputs["X"], sep.outputs["Y"], sep.outputs["Z"]
    rr = nt.nodes.new("ShaderNodeMapRange")
    rr.interpolation_type = "SMOOTHSTEP"
    rr.inputs["From Min"].default_value = -1.0
    rr.inputs["From Max"].default_value = -1.75
    rr.inputs["To Max"].default_value = P["belt_rear_rise"]
    nt.links.new(X, rr.inputs["Value"])
    zrel = node("SUBTRACT", node("SUBTRACT", Z, rr.outputs["Result"]), P["belt"])
    above = step(zrel, 0.0)
    gx0, gx1 = P["glass_x"]
    inx = node("MULTIPLY", step(X, gx0), node("SUBTRACT", 1.0, step(X, gx1)))
    rx0, rx1, rw, rz = P["roof"]
    ay = node("ABSOLUTE", Y)
    roof = node("MULTIPLY", node("MULTIPLY", step(X, rx0, 0.01), node("SUBTRACT", 1.0, step(X, rx1, 0.01))),
                node("MULTIPLY", node("SUBTRACT", 1.0, step(ay, rw, 0.01)), step(Z, rz, 0.01)))
    glass = node("MULTIPLY", node("MULTIPLY", above, inx), node("SUBTRACT", 1.0, roof))
    skirt = node("SUBTRACT", 1.0, step(Z, P["skirt_z"], 0.003))
    # front air intake ("mouth") and rear diffuser zones also go dark
    mouth = node("MULTIPLY", node("MULTIPLY", step(X, 1.97, 0.01), node("SUBTRACT", 1.0, step(Z, 0.42, 0.004))),
                 node("SUBTRACT", 1.0, step(ay, 0.7, 0.01)))
    diff = node("MULTIPLY", node("SUBTRACT", 1.0, step(X, -2.0, 0.01)), node("SUBTRACT", 1.0, step(Z, 0.4, 0.004)))
    skirt = node("MAXIMUM", node("MAXIMUM", skirt, mouth), diff)
    return glass, skirt


def make_body_material(P, name="CarBody", color=(0.3, 0.004, 0.01)):
    mat = U.principled(name, color, 0.6, 0.3, coat=1.0, coat_rough=0.012)
    nt = mat.node_tree
    out = [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"][0]
    paint = nt.nodes.get("Principled BSDF")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 2500
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.1
    bump.inputs["Distance"].default_value = 0.0002
    nt.links.new(vor.outputs["Distance"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], paint.inputs["Normal"])
    glass = nt.nodes.new("ShaderNodeBsdfPrincipled")
    U._set(glass, "Base Color", (0.003, 0.0035, 0.004, 1))
    U._set(glass, "Roughness", 0.02)
    U._set(glass, "Coat Weight", 1.0)
    U._set(glass, "Coat Roughness", 0.0)
    carbon = nt.nodes.new("ShaderNodeBsdfPrincipled")
    U._set(carbon, "Base Color", (0.01, 0.01, 0.011, 1))
    U._set(carbon, "Roughness", 0.28)
    U._set(carbon, "Coat Weight", 0.8)
    gm, sk = _zone_masks(nt, P)
    m1 = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(gm, m1.inputs["Fac"])
    nt.links.new(paint.outputs[0], m1.inputs[1])
    nt.links.new(glass.outputs[0], m1.inputs[2])
    m2 = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(sk, m2.inputs["Fac"])
    nt.links.new(m1.outputs[0], m2.inputs[1])
    nt.links.new(carbon.outputs[0], m2.inputs[2])
    nt.links.new(m2.outputs[0], out.inputs["Surface"])
    return mat


def add_xray(mat, center_obj, ring_color=(1.0, 0.45, 0.1)):
    """Spherical reveal mask driven by an empty: inside the (scaled) unit sphere the shell becomes a faint
    holographic film; a glowing rim marks the reveal front."""
    nt = mat.node_tree
    out = [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"][0]
    src = out.inputs["Surface"].links[0].from_socket
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.object = center_obj
    ln = nt.nodes.new("ShaderNodeVectorMath")
    ln.operation = "LENGTH"
    nt.links.new(tc.outputs["Object"], ln.inputs[0])
    mask = nt.nodes.new("ShaderNodeMapRange")
    mask.inputs["From Min"].default_value = 0.93
    mask.inputs["From Max"].default_value = 1.0
    nt.links.new(ln.outputs["Value"], mask.inputs["Value"])
    ring = nt.nodes.new("ShaderNodeMath")
    ring.operation = "SUBTRACT"
    ring.inputs[1].default_value = 1.0
    nt.links.new(ln.outputs["Value"], ring.inputs[0])
    ab = nt.nodes.new("ShaderNodeMath")
    ab.operation = "ABSOLUTE"
    nt.links.new(ring.outputs[0], ab.inputs[0])
    rr = nt.nodes.new("ShaderNodeMapRange")
    rr.inputs["From Min"].default_value = 0.0
    rr.inputs["From Max"].default_value = 0.035
    rr.inputs["To Min"].default_value = 1.0
    rr.inputs["To Max"].default_value = 0.0
    nt.links.new(ab.outputs[0], rr.inputs["Value"])
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    film = nt.nodes.new("ShaderNodeEmission")
    film.inputs["Color"].default_value = (0.25, 0.55, 1.0, 1)
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.08
    fm = nt.nodes.new("ShaderNodeMath")
    fm.operation = "MULTIPLY"
    fm.inputs[1].default_value = 0.8
    nt.links.new(lw.outputs["Fresnel"], fm.inputs[0])
    nt.links.new(fm.outputs[0], film.inputs["Strength"])
    addf = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(tr.outputs[0], addf.inputs[0])
    nt.links.new(film.outputs[0], addf.inputs[1])
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(mask.outputs["Result"], mix.inputs["Fac"])
    nt.links.new(addf.outputs[0], mix.inputs[1])
    nt.links.new(src, mix.inputs[2])
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*ring_color, 1)
    rs = nt.nodes.new("ShaderNodeMath")
    rs.operation = "MULTIPLY"
    rs.inputs[1].default_value = 25.0
    nt.links.new(rr.outputs["Result"], rs.inputs[0])
    nt.links.new(rs.outputs[0], em.inputs["Strength"])
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(mix.outputs[0], add.inputs[0])
    nt.links.new(em.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])


def build_wheel(col, mats, name):
    parts = []
    tire_prof = [(0.266, -0.128), (0.3, -0.14), (0.335, -0.138), (0.353, -0.122), (0.36, -0.09), (0.362, 0.0),
                 (0.36, 0.09), (0.353, 0.122), (0.335, 0.138), (0.3, 0.14), (0.266, 0.128)]
    parts.append(U.lathe(name + "_tire", tire_prof, col, mats["tire"], 128, "Y", closed=True, sharp_angle=60))
    parts.append(U.lathe(name + "_barrel", [(0.246, -0.125), (0.266, -0.128), (0.266, 0.128), (0.255, 0.135), (0.246, 0.12)],
                         col, mats["rim"], 96, "Y", closed=True))
    parts.append(U.lathe(name + "_lip", [(0.238, 0.112), (0.265, 0.112), (0.268, 0.128), (0.26, 0.134), (0.238, 0.13)], col,
                         mats["rim_lip"], 96, "Y", closed=True))
    for k in range(10):
        a = 2 * math.pi * (k // 2) / 5 + (k % 2 - 0.5) * 0.2
        ca, sa = math.cos(a), math.sin(a)
        r0, r1, w0, w1 = 0.07, 0.245, 0.026, 0.017
        tx, tz = -sa, ca
        pts = [(ca * r0 - tx * w0, sa * r0 - tz * w0), (ca * r1 - tx * w1, sa * r1 - tz * w1),
               (ca * r1 + tx * w1, sa * r1 + tz * w1), (ca * r0 + tx * w0, sa * r0 + tz * w0)]
        sp = U.extrude_polygon(name + "_spoke", [(-p[0], p[1]) for p in pts], 0.028, col, mats["rim"], plane="XZ")
        sp.location = (0, 0.095, 0)
        U.bevel(sp, 0.004, 2, 30)
        U.apply_modifiers(sp)
        parts.append(sp)
    parts.append(U.lathe(name + "_hub", [(0.0, 0.122), (0.04, 0.12), (0.075, 0.108), (0.075, 0.08), (0.0, 0.08)], col,
                         mats["rim"], 64, "Y"))
    parts.append(U.lathe(name + "_cap", [(0.0, 0.126), (0.03, 0.124), (0.03, 0.118), (0.0, 0.118)], col, mats["badge"], 48, "Y"))
    for k in range(5):
        a = 2 * math.pi * (k + 0.5) / 5
        parts.append(U.cylinder(name + "_nut", 0.009, 0.02, col, mats["chrome"], 6, "Y",
                                (0.05 * math.cos(a), 0.12, 0.05 * math.sin(a))))
    disc = U.lathe(name + "_disc", [(0.09, -0.02), (0.2, -0.02), (0.2, 0.02), (0.09, 0.02)], col, mats["disc"], 96, "Y", closed=True)
    disc.location = (0, 0.02, 0)
    parts.append(disc)
    wheel = U.join(parts, name)
    cal = []
    for k in range(13):
        a = math.radians(95 + 70 * k / 12)
        cal.append((0.222 * math.cos(a), 0.222 * math.sin(a)))
    for k in range(13):
        a = math.radians(165 - 70 * k / 12)
        cal.append((0.155 * math.cos(a), 0.155 * math.sin(a)))
    caliper = U.extrude_polygon(name + "_caliper", [(-p[0], p[1]) for p in cal], 0.07, col, mats["caliper"], plane="XZ")
    caliper.location = (0, 0.03, 0)
    U.bevel(caliper, 0.008, 3, 30)
    U.apply_modifiers(caliper)
    U.set_smooth(caliper, True, 40)
    return wheel, caliper


def build(col, P=CAR_PROFILE, paint_color=(0.3, 0.004, 0.01)):
    mats = {
        "paint": make_body_material(P, "CarBody", paint_color),
        "tire": U.principled("Tire", (0.018, 0.018, 0.019), 0.0, 0.62, bump_scale=3000, bump_strength=0.15),
        "rim": U.principled("Rim", (0.06, 0.06, 0.065), 1.0, 0.22),
        "rim_lip": U.principled("RimLip", (0.9, 0.9, 0.92), 1.0, 0.06),
        "chrome": U.principled("Chrome", (0.95, 0.95, 0.95), 1.0, 0.04),
        "badge": U.principled("Badge", (0.75, 0.6, 0.25), 1.0, 0.2),
        "disc": U.principled("Disc", (0.45, 0.45, 0.46), 1.0, 0.4, bump_scale=200, bump_strength=0.2),
        "caliper": U.principled("Caliper", (0.85, 0.55, 0.02), 0.0, 0.25, coat=1.0, coat_rough=0.05),
        "liner": U.principled("ArchLiner", (0.01, 0.01, 0.01), 0.0, 0.8),
        "drl": U.emission_material("DRL", (0.85, 0.92, 1.0), 40.0),
        "tail": U.emission_material("TailLight", (1.0, 0.03, 0.02), 30.0),
    }
    verts, faces = body_mesh(P)
    body = U.mesh_object("CarBody", verts, faces, col, mats["paint"], smooth=False)
    bm = bmesh.new()
    bm.from_mesh(body.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-7)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(body.data)
    bm.free()
    U.subsurf(body, 2, apply=True)
    wb, tr, wr = P["wheelbase"], P["track"], P["wheel_r"]
    for wx in (wb / 2, -wb / 2):
        cut = U.cylinder("ArchCut", wr + 0.045, 3.0, col, None, 96, "Y", (wx + (0.02 if wx > 0 else -0.02), 0, wr + 0.015))
        U.boolean(body, cut, "DIFFERENCE")
        bpy.data.objects.remove(cut)
    body.data.materials.clear()
    body.data.materials.append(mats["paint"])
    U.set_smooth(body, True, 50)
    for wx in (wb / 2, -wb / 2):
        lin = U.lathe("ArchLiner", [(wr + 0.04, -0.95), (wr + 0.04, 0.95)], col, mats["liner"], 96, "Y", cap=False)
        lin.location = (wx, 0, wr + 0.015)
    wheels, calipers = [], []
    for wx in (wb / 2, -wb / 2):
        for side in (1, -1):
            w, c = build_wheel(col, mats, f"Wheel_{'F' if wx > 0 else 'R'}{'L' if side > 0 else 'R'}")
            for o in (w, c):
                o.location = (wx, side * tr, wr)
                if side < 0:
                    o.rotation_euler = (0, 0, math.pi)
            wheels.append(w)
            calipers.append(c)
    lights = []
    xs = np.linspace(2.3, 1.6, 300)
    hw = _spline(P["half_width"], xs)
    for side in (1, -1):
        pts = []
        for y in np.linspace(0.42, 0.8, 9):
            i = int(np.argmax(hw * 0.985 > y))
            pts.append((xs[i] - 0.004, side * y, 0.555 + 0.03 * (y - 0.42)))
        lights.append(U.tube("DRL", pts, 0.0065, col, mats["drl"]))
    xs = np.linspace(-2.3, -1.6, 300)
    hw = _spline(P["half_width"], xs)
    pts = []
    for y in np.linspace(-0.82, 0.82, 17):
        i = int(np.argmax(hw * 0.99 > abs(y)))
        pts.append((xs[i] + 0.004, y, 0.86 - 0.02 * abs(y)))
    lights.append(U.tube("TailLight", pts, 0.008, col, mats["tail"]))
    return dict(body=body, wheels=wheels, calipers=calipers, lights=lights, mats=mats)
