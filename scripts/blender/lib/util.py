"""Generic Blender helpers: collections, meshes, materials, modifiers.

Everything here is engine/car agnostic so it can be reused for future videos.
"""
import math
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix


# ----------------------------------------------------------------- scene utils
def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def collection(name, parent=None):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    col = bpy.data.collections.new(name)
    (parent or bpy.context.scene.collection).children.link(col)
    return col


def link(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)
    return obj


def empty(name, loc=(0, 0, 0), col=None, size=0.05):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = size
    e.location = loc
    (col or bpy.context.scene.collection).objects.link(e)
    return e


def mesh_object(name, verts, faces, col, mat=None, smooth=True, sharp_angle=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, v)) for v in verts], [], [tuple(map(int, f)) for f in faces])
    me.validate()
    me.update()
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    if mat is not None:
        me.materials.append(mat)
    set_smooth(obj, smooth, sharp_angle)
    return obj


def set_smooth(obj, smooth=True, sharp_angle=None):
    me = obj.data
    if not hasattr(me, "polygons"):
        return
    me.polygons.foreach_set("use_smooth", [smooth] * len(me.polygons))
    if smooth and sharp_angle is not None:
        try:
            me.set_sharp_from_angle(angle=math.radians(sharp_angle))
        except Exception:
            pass
    me.update()


def apply_modifiers(obj):
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True, depsgraph=dg)
    old = obj.data
    obj.modifiers.clear()
    obj.data = me
    if old.users == 0:
        bpy.data.meshes.remove(old)
    return obj


def bevel(obj, width=0.002, segments=2, angle=35, apply=False):
    m = obj.modifiers.new("Bevel", "BEVEL")
    m.width = width
    m.segments = segments
    m.limit_method = "ANGLE"
    m.angle_limit = math.radians(angle)
    m.harden_normals = False
    if apply:
        apply_modifiers(obj)
    return m


def subsurf(obj, levels=1, render=None, apply=False):
    m = obj.modifiers.new("Subsurf", "SUBSURF")
    m.levels = levels
    m.render_levels = render if render is not None else levels
    if apply:
        apply_modifiers(obj)
    return m


BOOL_SOLVER = "MANIFOLD"


def boolean(obj, cutter, op="DIFFERENCE", apply=True, transfer_material=False, solver=None):
    m = obj.modifiers.new("Bool_" + cutter.name, "BOOLEAN")
    m.operation = op
    m.object = cutter
    for sv in (solver or BOOL_SOLVER, "EXACT"):
        try:
            m.solver = sv
            break
        except Exception:
            continue
    if transfer_material:
        try:
            m.material_mode = "TRANSFER"
        except Exception:
            pass
    if apply:
        apply_modifiers(obj)
    return m


def join(objs, name):
    """Join mesh objects (modifiers must already be applied) into a new object; keeps materials."""
    bm = bmesh.new()
    mats = []
    for o in objs:
        if o.modifiers:
            apply_modifiers(o)
        tmp = bmesh.new()
        tmp.from_mesh(o.data)
        tmp.transform(o.matrix_basis)
        idx = []
        for m in o.data.materials:
            if m not in mats:
                mats.append(m)
            idx.append(mats.index(m))
        for f in tmp.faces:
            f.material_index = idx[f.material_index] if idx else 0
        tmp_me = bpy.data.meshes.new("tmp")
        tmp.to_mesh(tmp_me)
        tmp.free()
        bm.from_mesh(tmp_me)
        bpy.data.meshes.remove(tmp_me)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    col = objs[0].users_collection[0]
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    for o in objs:
        old = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        if old.users == 0:
            bpy.data.meshes.remove(old)
    return obj


# ----------------------------------------------------------- mesh primitives
def lathe(name, profile, col, mat=None, segs=64, axis="Z", smooth=True, sharp_angle=40, cap=True, closed=False):
    """Revolve a (radius, height) profile around an axis. Profile goes from one end to the other."""
    prof = np.asarray(profile, float)
    n = len(prof)
    verts, faces = [], []
    ang = np.linspace(0, 2 * np.pi, segs, endpoint=False)
    for a in ang:
        c, s = math.cos(a), math.sin(a)
        for r, h in prof:
            verts.append((r * c, r * s, h))
    for i in range(segs):
        j = (i + 1) % segs
        for k in range(n - 1 + (1 if closed else 0)):
            k1 = (k + 1) % n
            a0, a1 = i * n + k, i * n + k1
            b0, b1 = j * n + k, j * n + k1
            faces.append((a0, b0, b1, a1))
    if cap and not closed:
        for end in (0, n - 1):
            if prof[end][0] > 1e-6:
                ring = [i * n + end for i in range(segs)]
                faces.append(tuple(ring if end == n - 1 else ring[::-1]))
    verts = np.array(verts)
    if axis == "X":
        verts = verts[:, [2, 0, 1]]
    elif axis == "Y":
        verts = verts[:, [1, 2, 0]]
    obj = mesh_object(name, verts, faces, col, mat, smooth=False)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-8)
    bm.to_mesh(obj.data)
    bm.free()
    set_smooth(obj, smooth, sharp_angle)
    return obj


def cylinder(name, r, depth, col, mat=None, segs=48, axis="Z", center=(0, 0, 0), smooth=True):
    obj = lathe(name, [(r, -depth / 2), (r, depth / 2)], col, mat, segs, axis, smooth, sharp_angle=40)
    obj.location = center
    return obj


def box(name, size, col, mat=None, center=(0, 0, 0)):
    sx, sy, sz = [s / 2 for s in size]
    v = [(-sx, -sy, -sz), (sx, -sy, -sz), (sx, sy, -sz), (-sx, sy, -sz),
         (-sx, -sy, sz), (sx, -sy, sz), (sx, sy, sz), (-sx, sy, sz)]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    obj = mesh_object(name, v, f, col, mat, smooth=False)
    obj.location = center
    return obj


def extrude_polygon(name, pts2d, thickness, col, mat=None, plane="YZ", offset=0.0):
    """Extrude a convex/concave 2D polygon along the axis normal to `plane`."""
    bm = bmesh.new()
    n = len(pts2d)
    h = thickness / 2
    lo = [bm.verts.new((-h, p[0], p[1])) for p in pts2d]
    hi = [bm.verts.new((h, p[0], p[1])) for p in pts2d]
    bm.faces.new(lo[::-1])
    bm.faces.new(hi)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if plane == "XZ":
        me.transform(Matrix.Rotation(math.radians(90), 4, "Z"))
    elif plane == "XY":
        me.transform(Matrix.Rotation(math.radians(-90), 4, "Y"))
    me.transform(Matrix.Translation((offset, 0, 0)))
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    if mat:
        me.materials.append(mat)
    return obj


def tube(name, points, radius, col, mat=None, res=24, bevel_res=6, cyclic=False):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = bevel_res
    cu.use_fill_caps = True
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(len(points) - 1)
    for bp, p in zip(sp.bezier_points, points):
        bp.co = p
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    sp.use_cyclic_u = cyclic
    cu.resolution_u = res
    obj = bpy.data.objects.new(name, cu)
    col.objects.link(obj)
    if mat:
        cu.materials.append(mat)
    return obj


def helix(name, radius, wire, height, turns, col, mat=None, center=(0, 0, 0)):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = wire
    cu.bevel_resolution = 3
    sp = cu.splines.new("POLY")
    n = int(turns * 24)
    sp.points.add(n)
    for i in range(n + 1):
        t = i / n
        a = 2 * math.pi * turns * t
        sp.points[i].co = (radius * math.cos(a), radius * math.sin(a), height * t, 1)
    obj = bpy.data.objects.new(name, cu)
    col.objects.link(obj)
    obj.location = center
    if mat:
        cu.materials.append(mat)
    return obj


# ------------------------------------------------------------------ materials
def _set(node, name, value):
    if name in node.inputs:
        node.inputs[name].default_value = value


def new_material(name):
    mat = bpy.data.materials.new(name)
    try:
        mat.use_nodes = True
    except Exception:
        pass
    return mat


def principled(name, color=(0.8, 0.8, 0.8), metallic=0.0, roughness=0.4, coat=0.0, coat_rough=0.03,
               emission=None, emission_strength=0.0, aniso=0.0, transmission=0.0, ior=1.45,
               bump_scale=0.0, bump_strength=0.0, rough_noise=0.0, specular=0.5, alpha=1.0):
    mat = new_material(name)
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    _set(bsdf, "Base Color", (*color, 1))
    _set(bsdf, "Metallic", metallic)
    _set(bsdf, "Roughness", roughness)
    _set(bsdf, "Coat Weight", coat)
    _set(bsdf, "Coat Roughness", coat_rough)
    _set(bsdf, "Anisotropic", aniso)
    _set(bsdf, "Transmission Weight", transmission)
    _set(bsdf, "IOR", ior)
    _set(bsdf, "Specular IOR Level", specular)
    _set(bsdf, "Alpha", alpha)
    if emission is not None:
        _set(bsdf, "Emission Color", (*emission, 1))
        _set(bsdf, "Emission Strength", emission_strength)
    if bump_strength > 0 or rough_noise > 0:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = bump_scale or 400.0
        noise.inputs["Detail"].default_value = 8.0
        nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
        if bump_strength > 0:
            bump = nt.nodes.new("ShaderNodeBump")
            bump.inputs["Strength"].default_value = bump_strength
            bump.inputs["Distance"].default_value = 0.0005
            nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
            nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
        if rough_noise > 0:
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.inputs["To Min"].default_value = max(0.0, roughness - rough_noise)
            mr.inputs["To Max"].default_value = roughness + rough_noise
            nt.links.new(noise.outputs["Fac"], mr.inputs["Value"])
            nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    return mat


def emission_material(name, color, strength):
    mat = new_material(name)
    nt = mat.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    out = [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"][0]
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*color, 1)
    em.inputs["Strength"].default_value = strength
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    return mat


def glow_material(name, color, strength, falloff=1.5):
    """Soft volumetric-looking glow: emissive core fading to transparent at silhouette edges."""
    mat = new_material(name)
    nt = mat.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    out = [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"][0]
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    pw = nt.nodes.new("ShaderNodeMath")
    pw.operation = "POWER"
    pw.inputs[1].default_value = falloff
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*color, 1)
    em.inputs["Strength"].default_value = strength
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lw.outputs["Facing"], inv.inputs[1])
    nt.links.new(inv.outputs[0], pw.inputs[0])
    tr2 = nt.nodes.new("ShaderNodeBsdfTransparent")
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(tr2.outputs[0], add.inputs[0])
    nt.links.new(em.outputs[0], add.inputs[1])
    nt.links.new(pw.outputs[0], mix.inputs["Fac"])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(add.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    mat["strength_node"] = em.name
    return mat


def point_cloud_modifier(obj, mat, radius_attr="pscale"):
    """Geometry-nodes: render mesh vertices as Cycles point spheres with per-point radius."""
    ng = bpy.data.node_groups.new(obj.name + "_points", "GeometryNodeTree")
    try:
        ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    except AttributeError:
        ng.inputs.new("NodeSocketGeometry", "Geometry")
        ng.outputs.new("NodeSocketGeometry", "Geometry")
    gi = ng.nodes.new("NodeGroupInput")
    go = ng.nodes.new("NodeGroupOutput")
    m2p = ng.nodes.new("GeometryNodeMeshToPoints")
    na = ng.nodes.new("GeometryNodeInputNamedAttribute")
    na.data_type = "FLOAT"
    na.inputs["Name"].default_value = radius_attr
    sm = ng.nodes.new("GeometryNodeSetMaterial")
    sm.inputs["Material"].default_value = mat
    ng.links.new(gi.outputs[0], m2p.inputs["Mesh"])
    ng.links.new(na.outputs[0], m2p.inputs["Radius"])
    ng.links.new(m2p.outputs[0], sm.inputs["Geometry"])
    ng.links.new(sm.outputs[0], go.inputs[0])
    mod = obj.modifiers.new("Points", "NODES")
    mod.node_group = ng
    return mod


def set_points(obj, pts, radii):
    """Replace a vertex-only mesh's points and their radius attribute."""
    me = obj.data
    me.clear_geometry()
    n = len(pts)
    if n:
        me.vertices.add(n)
        me.vertices.foreach_set("co", np.asarray(pts, np.float32).ravel())
        attr = me.attributes.get("pscale") or me.attributes.new("pscale", "FLOAT", "POINT")
        attr.data.foreach_set("value", np.asarray(radii, np.float32))
    me.update()


