"""Render shots from the built .blend. Resumable: existing frames are skipped.

usage: python scripts/blender/render_shots.py config.json [--shots s01,s04] [--frames 0,47,95] [--scale 50]
                                              [--samples N] [--out renders/<slug>]
"""
import argparse
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)

import bpy  # noqa: E402
import numpy as np  # noqa: E402
from lib import util as U, engine as E, timeline as TL  # noqa: E402


class Dust:
    def __init__(self, obj, n=220, seed=3):
        r = np.random.default_rng(seed)
        self.obj = obj
        self.p0 = np.stack([r.uniform(-0.9, 0.9, n), r.uniform(-1.0, 0.7, n), r.uniform(-0.12, 0.85, n)], 1)
        self.v = r.normal(0, 0.004, (n, 3)) + np.array([0.002, 0.0, 0.003])
        self.ph = r.uniform(0, 6.28, n)
        self.size = 0.0004 + 0.0008 * r.random(n) ** 3

    def apply(self, t):
        p = self.p0 + self.v * t + 0.004 * np.stack([np.sin(t * 0.7 + self.ph), np.cos(t * 0.5 + self.ph), np.sin(t * 0.3 + self.ph * 2)], 1)
        U.set_points(self.obj, p, self.size)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--shots", default="")
    ap.add_argument("--frames", default="", help="local frame indices (comma list) for test renders")
    ap.add_argument("--scale", type=int, default=0)
    ap.add_argument("--samples", type=int, default=0)
    ap.add_argument("--out", default="")
    ap.add_argument("--every", type=int, default=1)
    ap.add_argument("--gpu", default="", help="OPTIX | CUDA | HIP | METAL | ONEAPI (renders on the GPU)")
    args = ap.parse_args([a for a in sys.argv[1:] if a != "--"])
    cfg = TL.load(args.config)
    blend = os.path.join(ROOT, "scenes", cfg["slug"] + ".blend")
    bpy.ops.wm.open_mainfile(filepath=blend)
    scene = bpy.context.scene
    fps = cfg["render"]["fps"]
    if args.gpu:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = args.gpu.upper()
        prefs.get_devices()
        for d in prefs.devices:
            d.use = d.type != "CPU"
            print("[gpu] device", d.name, d.type, "on" if d.use else "off")
        scene.cycles.device = "GPU"
    if args.scale:
        scene.render.resolution_percentage = args.scale
    if args.samples:
        scene.cycles.samples = args.samples
    out_root = args.out or os.path.join(ROOT, "renders", cfg["slug"])
    ranges = TL.blender_ranges(cfg)

    # rebuild the python-side particle systems against the loaded objects
    eng = {"FuelSpray": bpy.data.objects["FuelSpray"], "AirFlow": bpy.data.objects["AirFlow"]}
    spray = E.Spray(eng)
    dust = Dust(bpy.data.objects["Dust"])
    vl = bpy.context.view_layer
    lc = vl.layer_collection.children
    wanted = [s for s in args.shots.split(",") if s]
    for s in cfg["shots"]:
        if wanted and not any(s["name"].startswith(w) for w in wanted):
            continue
        is_car = s["scene"] == "car"
        lc["Engine"].exclude = is_car
        lc["EngineStudio"].exclude = is_car
        lc["Car"].exclude = not is_car
        lc["CarStudio"].exclude = not is_car
        scene.camera = bpy.data.objects["CAM_" + s["name"]]
        f0, f1 = ranges[s["name"]]
        d = os.path.join(out_root, s["name"])
        os.makedirs(d, exist_ok=True)
        if args.frames:
            local = [int(x) for x in args.frames.split(",")]
        else:
            local = list(range(0, s["frames"], args.every))
        for lf in local:
            path = os.path.join(d, f"{lf:04d}.png")
            if os.path.exists(path):
                continue
            t = time.time()
            scene.frame_set(f0 + lf)
            spray.apply(TL.theta(s, lf, fps, E.PHASE))
            dust.apply((f0 + lf) / fps)
            scene.render.filepath = path + ".tmp.png"
            bpy.ops.render.render(write_still=True)
            os.replace(path + ".tmp.png", path)
            print(f"[render] {s['name']} {lf + 1}/{s['frames']} {time.time() - t:.1f}s", flush=True)


if __name__ == "__main__":
    main()
