"""Procedural sound design, synced to the storyboard timeline and to the engine's firing events.

usage: python scripts/audio/sound_design.py config/heart_of_performance.json  -> audio/<slug>_mix.wav

Layers: drone pad, heartbeat (car shots), engine start-up rev, combustion thumps (one per real firing
event of the animated engine), injector hiss, valve ticks, transition whooshes, x-ray riser + hit,
title impact + shimmer.  Everything is deterministic (seeded).
"""
import os
import sys
import wave

import numpy as np
from scipy import signal

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "scripts", "blender"))
from lib import timeline as TL  # noqa: E402

SR = 48000
PHASE = [0, 540, 180, 360]
rng = np.random.default_rng(11)


def env_ad(n, a, d, curve=4.0):
    t = np.arange(n) / SR
    e = np.where(t < a, t / max(a, 1e-4), np.exp(-(t - a) * curve / max(d, 1e-4)))
    return e


def bp(x, lo, hi, order=2):
    sos = signal.butter(order, [lo, hi], btype="band", fs=SR, output="sos")
    return signal.sosfilt(sos, x)


def lp(x, f, order=2):
    return signal.sosfilt(signal.butter(order, f, btype="low", fs=SR, output="sos"), x)


def hp(x, f, order=2):
    return signal.sosfilt(signal.butter(order, f, btype="high", fs=SR, output="sos"), x)


def place(buf, x, t, gain=1.0, pan=0.0):
    i = int(t * SR)
    if i >= buf.shape[0] or i + len(x) <= 0:
        return
    j0 = max(0, -i)
    x = x[j0:]
    i = max(0, i)
    n = min(len(x), buf.shape[0] - i)
    l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
    buf[i:i + n, 0] += x[:n] * gain * l * 1.414
    buf[i:i + n, 1] += x[:n] * gain * r * 1.414


def thump(dur=0.55, f0=95, f1=38, noise=0.35):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = f1 + (f0 - f1) * np.exp(-t * 18)
    ph = 2 * np.pi * np.cumsum(f) / SR
    body = np.sin(ph) * env_ad(n, 0.004, dur, 5)
    nz = bp(rng.normal(0, 1, n), 120, 900) * env_ad(n, 0.002, 0.12, 6) * noise
    click = hp(rng.normal(0, 1, n), 2500) * env_ad(n, 0.0005, 0.012, 8) * 0.12
    return body + nz + click


def hiss(dur=0.5):
    n = int(dur * SR)
    x = hp(rng.normal(0, 1, n), 4000, 4)
    e = env_ad(n, 0.01, dur, 3.5)
    return x * e * 0.5


def tick():
    n = int(0.05 * SR)
    t = np.arange(n) / SR
    x = np.sin(2 * np.pi * 3200 * t) * np.exp(-t * 160) + hp(rng.normal(0, 1, n), 5000) * np.exp(-t * 300) * 0.4
    return x * 0.5


def whoosh(dur=1.1, rise=True):
    """Noise sweep built from overlapping band layers with gaussian time envelopes (click-free)."""
    n = int(dur * SR)
    t = np.arange(n) / n
    x = rng.normal(0, 1, n)
    out = np.zeros(n)
    bands = 8
    for k in range(bands):
        u = k / (bands - 1)
        fc = 250 * (14 ** u)
        layer = bp(x, fc * 0.7, min(SR / 2 - 100, fc * 1.4), 2)
        centre = u if rise else 1 - u
        out += layer * np.exp(-((t - centre) / 0.22) ** 2)
    e = np.sin(np.pi * t) ** 2
    return lp(out, 9000) * e


def riser(dur=2.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = 80 * (8 ** (t / dur))
    tone = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.3 + np.sin(2 * np.pi * np.cumsum(f * 1.5) / SR) * 0.15
    nz = hp(rng.normal(0, 1, n), 1500) * 0.25
    e = (t / dur) ** 2.5
    return (tone + nz) * e


def impact(dur=3.5):
    n = int(dur * SR)
    t = np.arange(n) / SR
    sub = np.sin(2 * np.pi * np.cumsum(55 * np.exp(-t * 1.5) + 30) / SR) * np.exp(-t * 1.4)
    crack = bp(rng.normal(0, 1, n), 200, 6000) * np.exp(-t * 9) * 0.6
    metal = sum(np.sin(2 * np.pi * f * t + rng.random() * 6) * np.exp(-t * d) for f, d in
                ((523, 2.2), (787, 2.8), (1046, 3.1), (1571, 4.0), (2350, 5.0))) * 0.06
    return sub + crack + metal


def engine_rev(dur=3.2, rpm0=900, rpm_peak=5200):
    n = int(dur * SR)
    t = np.arange(n) / SR
    shape = np.interp(t, [0, 0.25, 0.9, 1.4, dur], [rpm0, rpm0, rpm_peak, 2200, 1100])
    shape = lp(shape, 6)
    f0 = shape / 30.0  # 4-cyl firing frequency
    ph = 2 * np.pi * np.cumsum(f0) / SR
    x = np.zeros(n)
    for h, a in ((1, 1.0), (2, 0.55), (3, 0.3), (4, 0.22), (6, 0.12), (8, 0.06)):
        x += a * np.sin(h * ph + rng.random() * 6)
    pulse = (0.5 + 0.5 * np.sin(ph)) ** 3
    grit = bp(rng.normal(0, 1, n), 150, 2500) * pulse * 0.6
    y = lp(x * (0.6 + 0.4 * pulse) + grit, 1800)
    e = np.interp(t, [0, 0.08, 1.2, dur - 0.6, dur], [0, 1, 1, 0.5, 0])
    return y * e


def pad(total, chord=(36.71, 55.0, 73.42, 110.0, 146.8, 174.6), swell=None):
    n = int(total * SR)
    t = np.arange(n) / SR
    x = np.zeros(n)
    for k, f in enumerate(chord):
        for det in (-0.35, 0.0, 0.4):
            ff = f * (1 + det / 100)
            saw = signal.sawtooth(2 * np.pi * ff * t + rng.random() * 6)
            x += saw * (0.5 if k < 2 else 0.25)
    x = lp(x, 700, 2)
    air = bp(rng.normal(0, 1, n), 400, 3000) * 0.05
    lfo = 0.75 + 0.25 * np.sin(2 * np.pi * 0.11 * t)
    y = (x * 0.08 + air) * lfo
    if swell is not None:
        y *= swell(t)
    return y


def reverb(buf, seconds=2.2, wet=0.28):
    n = int(seconds * SR)
    t = np.arange(n) / SR
    out = np.zeros_like(buf)
    for c in range(2):
        ir = rng.normal(0, 1, n) * np.exp(-t * 6.9 / seconds)
        ir = lp(ir, 6000)
        ir[: int(0.012 * SR)] = 0
        ir /= np.sqrt((ir ** 2).sum())
        out[:, c] = signal.fftconvolve(buf[:, c], ir)[: len(buf)]
    return buf * (1 - wet) + out * wet * 2.5


def main(cfg_path):
    cfg = TL.load(cfg_path)
    fps = cfg["render"]["fps"]
    starts, total_f = TL.edit_layout(cfg)
    total = total_f / fps + 1.0
    N = int(total * SR)
    sfx = np.zeros((N, 2))
    music = np.zeros((N, 2))
    sec = {k: v / fps for k, v in starts.items()}
    shots = {s["name"]: s for s in cfg["shots"]}
    end_of = {k: sec[k] + shots[k]["frames"] / fps for k in sec}
    names = [s["name"] for s in cfg["shots"]]
    title_t = sec[names[-1]] + next((o["in"] for o in cfg["overlays"] if o["type"] == "title"), 1.5)

    # --- music pad: swell up through the film, lift at the title
    def swell(t):
        a = np.interp(t, [0, 3, sec[names[2]], title_t - 0.3, title_t, total - 1.5, total], [0.0, 0.6, 0.85, 1.0, 0.55, 0.45, 0])
        return a
    p = pad(total, swell=swell)
    music[:, 0] += p
    music[:, 1] += np.roll(p, 240)
    # bright shimmer at the title (octave-up fifths)
    n = int(6 * SR)
    t = np.arange(n) / SR
    sh = sum(np.sin(2 * np.pi * f * t + rng.random() * 6) for f in (587.3, 880.0, 1174.7)) * 0.03
    sh *= np.minimum(1, t / 1.2) * np.exp(-t * 0.35)
    place(music, sh, title_t, 1.0, -0.2)
    place(music, np.roll(sh, 300), title_t, 1.0, 0.2)

    # --- heartbeat in the car shots (the 'heart' before we see the engine)
    hb_end = sec[names[2]]
    tt = 0.6
    while tt < hb_end - 0.3:
        g = min(1.0, tt / 2.0) * 0.55
        place(sfx, thump(0.45, 70, 34, 0.1), tt, g)
        place(sfx, thump(0.4, 64, 32, 0.08), tt + 0.26, g * 0.7)
        tt += 60 / 64
    # --- start-up rev as the lights come up
    place(sfx, engine_rev(), 1.15, 0.33, 0.1)

    # --- engine events (combustion, injection) from the real animated crank timeline
    ev = TL.engine_events(cfg, PHASE)
    for e in ev:
        if e["scene"] != "engine":
            continue
        pan = [-0.45, -0.15, 0.15, 0.45][e["cyl"]]
        if e["kind"] == "fire":
            place(sfx, thump(), e["time"], 0.55, pan)
        else:
            gain = 0.35 if e["shot"].startswith("s04") else 0.12
            place(sfx, hiss(0.7 if e["shot"].startswith("s04") else 0.35), e["time"], gain, pan)
    # valve ticks: every 90 crank degrees in engine shots, subtle
    for s in cfg["shots"]:
        if s["scene"] != "engine":
            continue
        prev = None
        for lf in range(s["frames"]):
            th = TL.theta(s, lf, fps, PHASE)
            if prev is not None and np.floor(th / 90) > np.floor(prev / 90):
                place(sfx, tick(), sec[s["name"]] + lf / fps, 0.05 + 0.04 * rng.random(), rng.uniform(-0.5, 0.5))
            prev = th

    # --- transitions
    for tr in cfg["edit"]["transitions"]:
        t_cut = end_of[tr["after"]] - tr["frames"] / fps / 2
        if tr["type"] == "fadewhite":
            place(sfx, riser(2.2), t_cut - 2.1, 0.5)
            place(sfx, impact(3.0), t_cut, 0.55)
        else:
            place(sfx, whoosh(1.0), t_cut - 0.55, 0.22, rng.uniform(-0.4, 0.4))
    # x-ray reveal shimmer
    xs = sec[names[1]] + 0.18 * shots[names[1]]["frames"] / fps
    place(sfx, riser(1.6) * 0.5, xs, 0.25, 0.3)
    # title hit
    place(sfx, riser(1.8), title_t - 1.75, 0.35)
    place(sfx, impact(4.0), title_t, 0.8)

    mix = reverb(sfx, 2.0, 0.22) + reverb(music, 3.0, 0.35)
    mix = hp(mix.T, 25).T
    # gentle master: soft clip and normalise
    mix /= np.abs(mix).max() + 1e-9
    mix = np.tanh(mix * 1.6) / np.tanh(1.6)
    fade = np.ones(N)
    fo = int(1.2 * SR)
    end_n = int((total - 1.0) * SR)
    fade[end_n - fo:end_n] = np.linspace(1, 0, fo)
    fade[end_n:] = 0
    mix *= fade[:, None] * 0.89
    out = os.path.join(ROOT, "audio", cfg["slug"] + "_mix.wav")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    pcm = (np.clip(mix, -1, 1) * 32767).astype(np.int16)
    with wave.open(out, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    n_fire = sum(1 for e in ev if e["kind"] == "fire" and e["scene"] == "engine")
    print(f"[audio] wrote {out}  ({total:.2f}s, {n_fire} combustion events)")


if __name__ == "__main__":
    main(sys.argv[1])
