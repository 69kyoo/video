"""Pure-python timeline maths shared by the Blender builder, the renderer, the audio and the overlays.

* Blender timeline: shots are laid out sequentially with GAP frames between them (so motion blur never
  interpolates across a cut).
* Edit timeline: shots are concatenated with the overlaps defined by edit.transitions.
"""
import json
import math
import os

GAP = 10


def load(path):
    with open(path) as f:
        return json.load(f)


def blender_ranges(cfg):
    out, f = {}, 1
    for s in cfg["shots"]:
        out[s["name"]] = (f, f + s["frames"] - 1)
        f += s["frames"] + GAP
    return out


def shot_by_name(cfg, name):
    return next(s for s in cfg["shots"] if s["name"] == name)


def interp(keys, t):
    """keys: [[t, v], ...] with smoothstep easing between keys."""
    if len(keys) == 1:
        return keys[0][1]
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if t <= t1:
            u = (t - t0) / max(1e-9, t1 - t0)
            u = u * u * (3 - 2 * u)
            return v0 + (v1 - v0) * u
    return keys[-1][1]


def shot_t(shot, local_frame):
    return local_frame / max(1, shot["frames"] - 1)


def theta(shot, local_frame, fps, phase_table=None):
    """Crank angle (deg) for a frame inside a shot (local_frame may be outside [0, frames) for handles)."""
    e = shot.get("engine", {"speed": 180, "theta0": 0})
    sec = local_frame / fps
    if "align" in e:
        a = e["align"]
        # we want psi(cyl) == a.psi at t = a.t  -> theta = PHASE[cyl] + psi
        phases = phase_table or [0, 540, 180, 360]
        t_al = a["t"] * shot["frames"] / fps
        th_al = phases[a["cyl"]] + a["psi"]
        return th_al + e["speed"] * (sec - t_al)
    return e.get("theta0", 0) + e["speed"] * sec


def edit_layout(cfg):
    """Start frame (in the final edit) of every shot, plus total length."""
    trans = {t["after"]: t for t in cfg.get("edit", {}).get("transitions", [])}
    starts, pos = {}, 0
    for s in cfg["shots"]:
        starts[s["name"]] = pos
        pos += s["frames"]
        if s["name"] in trans:
            pos -= trans[s["name"]]["frames"]
    last = cfg["shots"][-1]
    total = starts[last["name"]] + last["frames"]
    return starts, total


def engine_events(cfg, phase_table, spark_psi=712, inject=(380, 470)):
    """Combustion / injection event times (seconds, edit timeline) for audio sync."""
    fps = cfg["render"]["fps"]
    starts, total = edit_layout(cfg)
    ev = []
    for s in cfg["shots"]:
        st = starts[s["name"]]
        prev = None
        for lf in range(s["frames"]):
            th = theta(s, lf, fps, phase_table)
            if prev is not None:
                for c, ph in enumerate(phase_table):
                    for kind, psi in (("fire", spark_psi), ("inject", inject[0])):
                        a = (prev - ph - psi) / 720.0
                        b = (th - ph - psi) / 720.0
                        if math.floor(b) > math.floor(a):
                            ev.append(dict(kind=kind, cyl=c, shot=s["name"], scene=s["scene"],
                                           time=(st + lf) / fps))
            prev = th
    return ev
