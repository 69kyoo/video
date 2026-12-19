"""Studio lighting, world, floors and render settings."""
import math
import bpy
from mathutils import Vector

from . import util as U


def world(name="StudioWorld", bg=(0.0015, 0.0017, 0.002), band_strength=1.2, top_strength=2.0):
    """Camera sees a near-black backdrop; reflections see soft studio bands (gives metals form)."""
    w = bpy.data.worlds.new(name)
    try:
        w.use_nodes = True
    except Exception:
        pass
    nt = w.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputWorld")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    # top softbox: z > 0.75
    top = nt.nodes.new("ShaderNodeMapRange")
    top.inputs["From Min"].default_value = 0.7
    top.inputs["From Max"].default_value = 0.9
    top.inputs["To Max"].default_value = top_strength
    nt.links.new(sep.outputs["Z"], top.inputs["Value"])
    # horizon band around z ~ 0.12 (thin, gives long highlights on cylinders)
    dz = nt.nodes.new("ShaderNodeMath")
    dz.operation = "SUBTRACT"
    dz.inputs[1].default_value = 0.15
    nt.links.new(sep.outputs["Z"], dz.inputs[0])
    ab = nt.nodes.new("ShaderNodeMath")
    ab.operation = "ABSOLUTE"
    nt.links.new(dz.outputs[0], ab.inputs[0])
    band = nt.nodes.new("ShaderNodeMapRange")
    band.inputs["From Min"].default_value = 0.0
    band.inputs["From Max"].default_value = 0.1
    band.inputs["To Min"].default_value = band_strength
    band.inputs["To Max"].default_value = 0.0
    nt.links.new(ab.outputs[0], band.inputs["Value"])
    add = nt.nodes.new("ShaderNodeMath")
    add.operation = "ADD"
    nt.links.new(top.outputs[0], add.inputs[0])
    nt.links.new(band.outputs[0], add.inputs[1])
    bgr = nt.nodes.new("ShaderNodeBackground")
    bgr.inputs["Color"].default_value = (0.85, 0.9, 1.0, 1)
    nt.links.new(add.outputs[0], bgr.inputs["Strength"])
    dark = nt.nodes.new("ShaderNodeBackground")
    dark.inputs["Color"].default_value = (*bg, 1)
    dark.inputs["Strength"].default_value = 1.0
    lp = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"])
    nt.links.new(bgr.outputs[0], mix.inputs[1])
    nt.links.new(dark.outputs[0], mix.inputs[2])
    # diffuse rays get much less of the bands (keeps the scene dark and contrasty)
    mix2 = nt.nodes.new("ShaderNodeMixShader")
    dim = nt.nodes.new("ShaderNodeBackground")
    dim.inputs["Color"].default_value = (0.01, 0.011, 0.013, 1)
    nt.links.new(lp.outputs["Is Diffuse Ray"], mix2.inputs["Fac"])
    nt.links.new(mix.outputs[0], mix2.inputs[1])
    nt.links.new(dim.outputs[0], mix2.inputs[2])
    nt.links.new(mix2.outputs[0], out.inputs["Surface"])
    return w


def area_light(name, col, loc, target, energy, size=(1, 1), color=(1, 1, 1), spread=180, shape="RECTANGLE",
               camera_visible=False):
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape = shape
    ld.size = size[0]
    ld.size_y = size[1]
    ld.energy = energy
    ld.color = color
    try:
        ld.spread = math.radians(spread)
    except Exception:
        pass
    ob = bpy.data.objects.new(name, ld)
    col.objects.link(ob)
    ob.location = loc
    if target is not None:
        tg = target if isinstance(target, bpy.types.Object) else U.empty(name + "_tgt", target, col)
        c = ob.constraints.new("TRACK_TO")
        c.target = tg
        c.track_axis = "TRACK_NEGATIVE_Z"
        c.up_axis = "UP_Y"
    try:
        ob.visible_camera = camera_visible
    except Exception:
        pass
    return ob


def floor(name, col, z=0.0, size=60, color=(0.012, 0.012, 0.014), roughness=0.22, center=(0, 0, 0), fade=(0.6, 3.0)):
    """Glossy studio floor that fades to pure black with distance from its centre (no visible horizon)."""
    mat = U.principled(name + "_mat", color, 0.0, roughness, specular=0.5)
    nt = mat.node_tree
    out = [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"][0]
    bsdf = nt.nodes.get("Principled BSDF")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    ln = nt.nodes.new("ShaderNodeVectorMath")
    ln.operation = "LENGTH"
    nt.links.new(tc.outputs["Object"], ln.inputs[0])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.interpolation_type = "SMOOTHSTEP"
    mr.inputs["From Min"].default_value = fade[0]
    mr.inputs["From Max"].default_value = fade[1]
    nt.links.new(ln.outputs["Value"], mr.inputs["Value"])
    black = nt.nodes.new("ShaderNodeBsdfDiffuse")
    black.inputs["Color"].default_value = (0, 0, 0, 1)
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(mr.outputs["Result"], mix.inputs["Fac"])
    nt.links.new(bsdf.outputs[0], mix.inputs[1])
    nt.links.new(black.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    s = size / 2
    ob = U.mesh_object(name, [(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [(0, 1, 2, 3)], col, mat, smooth=False)
    ob.location = (center[0], center[1], z)
    return ob


def render_settings(scene, res=(1920, 1080), fps=24, samples=24, motion_blur=True):
    scene.render.engine = "CYCLES"
    c = scene.cycles
    c.device = "CPU"
    c.samples = samples
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.03
    c.use_denoising = True
    try:
        c.denoiser = "OPENIMAGEDENOISE"
        c.denoising_input_passes = "RGB_ALBEDO_NORMAL"
        c.denoising_prefilter = "ACCURATE"
    except Exception:
        pass
    c.max_bounces = 6
    c.diffuse_bounces = 2
    c.glossy_bounces = 3
    c.transmission_bounces = 4
    c.transparent_max_bounces = 10
    c.volume_bounces = 0
    c.caustics_reflective = False
    c.caustics_refractive = False
    c.blur_glossy = 1.0
    c.sample_clamp_indirect = 8.0
    try:
        c.use_light_tree = True
    except Exception:
        pass
    scene.render.resolution_x, scene.render.resolution_y = res
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    scene.render.use_motion_blur = motion_blur
    scene.render.motion_blur_shutter = 0.4
    scene.render.use_persistent_data = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_depth = "16"
    scene.render.film_transparent = False
    vs = scene.view_settings
    vs.view_transform = "AgX"
    for look in ("AgX - Medium High Contrast", "Medium High Contrast", "AgX - Base Contrast", "None"):
        try:
            vs.look = look
            break
        except Exception:
            continue
    vs.exposure = 0.0
    try:
        scene.render.threads_mode = "AUTO"
    except Exception:
        pass
