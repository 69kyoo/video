"""Build the complete animated production scene from a storyboard config.

usage: python scripts/blender/build_scene.py config/heart_of_performance.json
Writes scenes/<slug>.blend
"""
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)

import bpy  # noqa: E402
import numpy as np  # noqa: E402
from lib import util as U, engine as E, car as C, studio as S, timeline as TL  # noqa: E402


def keyed(obj, path, frame, value):
    setattr(obj, path, value)
    obj.keyframe_insert(path, frame=frame)


def set_interp(obj, kind="LINEAR"):
    ad = obj.animation_data
    if ad and ad.action:
        for fc in E._fcurves(ad.action):
            for kp in fc.keyframe_points:
                kp.interpolation = kind


def build(cfg_path):
    t0 = time.time()
    cfg = TL.load(cfg_path)
    fps = cfg["render"]["fps"]
    ranges = TL.blender_ranges(cfg)
    U.reset_scene()
    scene = bpy.context.scene
    scene.name = cfg["slug"]

    # ---------------------------------------------------------------- engine
    eng_col = U.collection("Engine")
    work = U.collection("EngineWork")
    eng = E.build(eng_col, work)
    drv = E.add_section(eng["housing"], eng_col, eng["M"])
    # ---------------------------------------------------------------- engine studio
    est = U.collection("EngineStudio")
    S.area_light("EngKey", est, (0.45, -0.95, 1.05), (0, 0, 0.12), 55, (0.9, 0.5))
    S.area_light("EngRimWarm", est, (-0.95, 0.55, 0.45), (0, 0, 0.15), 70, (1.4, 0.08), color=(1.0, 0.62, 0.3))
    S.area_light("EngRimCool", est, (0.95, 0.7, 0.62), (0, 0, 0.15), 60, (1.4, 0.08), color=(0.45, 0.65, 1.0))
    S.area_light("EngTop", est, (0.0, 0.15, 1.1), (0, 0, 0.1), 30, (1.3, 0.12))
    S.area_light("EngFill", est, (-0.2, -1.1, 0.05), (0, 0, 0.12), 6, (1.2, 0.6), color=(0.7, 0.8, 1.0))
    S.floor("EngFloor", est, z=-0.172, size=12, color=(0.004, 0.004, 0.005), roughness=0.18, fade=(0.35, 1.4))
    dust_mat = U.principled("Dust", (0.6, 0.55, 0.5), 0.0, 0.6, emission=(1.0, 0.8, 0.6), emission_strength=0.06)
    dust = bpy.data.objects.new("Dust", bpy.data.meshes.new("Dust"))
    est.objects.link(dust)
    U.point_cloud_modifier(dust, dust_mat)
    try:
        dust.cycles.use_motion_blur = False
        eng["FuelSpray"].cycles.use_motion_blur = False
        eng["AirFlow"].cycles.use_motion_blur = False
    except Exception:
        pass

    # ---------------------------------------------------------------- car
    car_cfg = cfg["car"]
    car_col = U.collection("Car")
    root = U.empty("CarRoot", tuple(car_cfg["root"]), car_col, 0.5)
    car = C.build(car_col, paint_color=tuple(car_cfg["paint_color"]))
    for o in list(car_col.objects):
        if o is not root and o.parent is None:
            o.parent = root
    inst = bpy.data.objects.new("EngineInstance", None)
    inst.instance_type = "COLLECTION"
    inst.instance_collection = eng_col
    car_col.objects.link(inst)
    inst.parent = root
    inst.location = tuple(car_cfg["engine_offset"])
    xray = U.empty("XrayCenter", (1.02, 0.0, 0.88), car_col, 0.2)
    xray.parent = root
    xray.scale = (1e-4, 1e-4, 1e-4)
    C.add_xray(car["mats"]["paint"], xray)
    cst = U.collection("CarStudio")
    croot = U.empty("CarStudioRoot", tuple(car_cfg["root"]), cst, 0.5)
    car_lights = {
        "Top": S.area_light("CarTop", cst, (0.3, 0, 4.4), None, 650, (5.5, 1.4)),
        "RimL": S.area_light("CarRimL", cst, (-3.6, 3.2, 1.5), None, 1300, (4.5, 0.22)),
        "RimR": S.area_light("CarRimR", cst, (0.8, -4.8, 1.25), None, 380, (4.5, 0.2), color=(0.78, 0.88, 1.0)),
        "Kick": S.area_light("CarKick", cst, (5.5, 1.5, 0.45), None, 140, (1.2, 0.6), color=(1.0, 0.75, 0.5)),
        "Sweep": S.area_light("CarSweep", cst, (0.0, -2.6, 2.3), None, 900, (0.18, 3.0), color=(0.95, 0.97, 1.0)),
    }
    car_target = U.empty("CarLightTarget", (0.3, 0, 0.55), cst)
    for lt in car_lights.values():
        c = lt.constraints.new("TRACK_TO")
        c.target = car_target
        c.track_axis = "TRACK_NEGATIVE_Z"
        c.up_axis = "UP_Y"
    for o in list(cst.objects):
        if o is not croot and o.parent is None:
            o.parent = croot
    S.floor("CarFloor", cst, z=0.0, size=60, color=(0.003, 0.003, 0.0035), roughness=0.16, center=tuple(car_cfg["root"]), fade=(3.0, 9.0))

    # ---------------------------------------------------------------- animation per shot
    base_energy = {k: v.data.energy for k, v in car_lights.items()}
    cams = {}
    for s in cfg["shots"]:
        f0, f1 = ranges[s["name"]]
        n = s["frames"]
        # engine pose (with one handle frame each side for motion blur)
        for lf in range(-1, n + 1):
            E.pose(eng, TL.theta(s, lf, fps, E.PHASE), frame=f0 + lf)
        # section driver
        for lf in (-1, 0) + tuple(range(0, n, 2)) + (n - 1, n):
            keyed(drv, "location", f0 + lf, (TL.interp(s.get("section", [[0, 0.0]]), TL.shot_t(s, max(0, min(n - 1, lf)))), 0, 0))
        # x-ray
        for lf in (-1,) + tuple(range(0, n, 2)) + (n - 1, n):
            v = max(1e-4, TL.interp(s.get("xray", [[0, 0.0]]), TL.shot_t(s, max(0, min(n - 1, lf)))))
            keyed(xray, "scale", f0 + lf, (v, v, v))
        if s["scene"] == "car":
            L = s.get("lights", {})
            for lf in range(-1, n + 1, 2):
                t = TL.shot_t(s, max(0, min(n - 1, lf)))
                r = TL.interp(L.get("ramp", [[0, 1.0]]), t)
                for k, lt in car_lights.items():
                    lt.data.energy = base_energy[k] * (r if k != "Sweep" else min(1.0, r * 1.5))
                    lt.data.keyframe_insert("energy", frame=f0 + lf)
                sx = TL.interp(L.get("sweep", [[0, 0.0]]), t)
                keyed(car_lights["Sweep"], "location", f0 + lf, (sx, -2.6, 2.3))
        # camera
        cd = bpy.data.cameras.new("CAM_" + s["name"])
        cd.sensor_width = 36
        cam = bpy.data.objects.new("CAM_" + s["name"], cd)
        tgt = U.empty("TGT_" + s["name"], (0, 0, 0))
        if s["scene"] == "car":
            car_col.objects.link(cam)
            cam.parent = root
            tgt.users_collection[0].objects.unlink(tgt)
            car_col.objects.link(tgt)
            tgt.parent = root
        else:
            est.objects.link(cam)
            tgt.users_collection[0].objects.unlink(tgt)
            est.objects.link(tgt)
        tr = cam.constraints.new("TRACK_TO")
        tr.target = tgt
        tr.track_axis = "TRACK_NEGATIVE_Z"
        tr.up_axis = "UP_Y"
        cd.dof.use_dof = True
        cd.dof.focus_object = tgt
        cd.dof.aperture_fstop = s["camera"].get("fstop", 4.0)
        cd.dof.aperture_blades = 7
        cd.clip_start = 0.005
        cd.clip_end = 200
        for k in s["camera"]["keys"]:
            fr = f0 + round(k["t"] * (n - 1))
            keyed(cam, "location", fr, tuple(k["loc"]))
            keyed(tgt, "location", fr, tuple(k["target"]))
            cd.lens = k["lens"]
            cd.keyframe_insert("lens", frame=fr)
        set_interp(cam)
        set_interp(tgt)
        cams[s["name"]] = cam

    # discrete keys everywhere for the engine & lights would be bezier by default: make them linear
    E.make_linear([o for o in eng_col.objects] + [drv, xray] + list(car_lights.values()))
    for lt in car_lights.values():
        if lt.data.animation_data and lt.data.animation_data.action:
            for fc in E._fcurves(lt.data.animation_data.action):
                for kp in fc.keyframe_points:
                    kp.interpolation = "LINEAR"

    # ---------------------------------------------------------------- render settings
    R = cfg["render"]
    S.render_settings(scene, tuple(R["resolution"]), fps, R["samples"], R.get("motion_blur", True))
    scene.render.resolution_percentage = R.get("scale_percent", 100)
    scene.world = S.world()
    scene.frame_start = 1
    scene.frame_end = max(v[1] for v in ranges.values())
    vl = bpy.context.view_layer
    vl.layer_collection.children["EngineWork"].exclude = True
    scene["config"] = os.path.abspath(cfg_path)
    out = os.path.join(ROOT, "scenes", cfg["slug"] + ".blend")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
    print(f"[build] saved {out} in {time.time() - t0:.1f}s; frames 1..{scene.frame_end}")
    return out


if __name__ == "__main__":
    build(sys.argv[-1] if sys.argv[-1].endswith(".json") else os.path.join(ROOT, "config", "heart_of_performance.json"))
