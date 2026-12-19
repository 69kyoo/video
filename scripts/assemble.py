"""Final assembly with FFmpeg: shots -> transitions -> grade (bloom, vignette, grain) -> titles -> audio -> MP4.

usage: python scripts/assemble.py config/heart_of_performance.json [--draft]
  --draft : allow incomplete shots (missing frames are filled by holding the last rendered frame)
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, "blender"))
from lib import timeline as TL  # noqa: E402


def run(cmd):
    print("+", " ".join(cmd[:6]), "...", flush=True)
    subprocess.run(cmd, check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--draft", action="store_true")
    ap.add_argument("--no-overlay", action="store_true")
    args = ap.parse_args()
    cfg = TL.load(args.config)
    slug = cfg["slug"]
    fps = cfg["render"]["fps"]
    W, H = cfg["render"].get("deliver_resolution", cfg["render"]["resolution"])
    rdir = os.path.join(ROOT, "renders", slug)
    work = os.path.join(ROOT, "exports", "work")
    os.makedirs(work, exist_ok=True)

    # 1. normalise each shot into a full-length frame list (draft mode holds frames)
    inputs = []
    for s in cfg["shots"]:
        src = os.path.join(rdir, s["name"])
        frames = sorted(glob.glob(os.path.join(src, "[0-9][0-9][0-9][0-9].png")))
        if len(frames) < s["frames"]:
            if not args.draft:
                sys.exit(f"shot {s['name']} incomplete: {len(frames)}/{s['frames']} frames")
            if not frames:  # placeholder so the edit timing stays intact
                ph = os.path.join(work, "placeholder.png")
                if not os.path.exists(ph):
                    rw, rh = cfg["render"]["resolution"]
                    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                                    f"color=c=0x101010:s={rw}x{rh}", "-frames:v", "1", ph], check=True)
                frames = [ph]
        lst = os.path.join(work, s["name"] + ".txt")
        have = {int(os.path.basename(f)[:4]): f for f in frames if os.path.basename(f)[:4].isdigit()}
        last = None
        with open(lst, "w") as fh:
            for i in range(s["frames"]):
                last = have.get(i, last) or frames[0]
                fh.write(f"file '{last}'\nduration {1 / fps:.6f}\n")
            fh.write(f"file '{last}'\n")
        inputs.append(lst)

    # 2. filter graph: upscale + subtle sharpen per shot, xfade chain
    trans = {t["after"]: t for t in cfg["edit"]["transitions"]}
    starts, total = TL.edit_layout(cfg)
    fc = []
    for k, s in enumerate(cfg["shots"]):
        fc.append(f"[{k}:v]fps={fps},scale={W}:{H}:flags=lanczos,unsharp=5:5:0.45:5:5:0,format=gbrp,setsar=1,"
                  f"trim=end_frame={s['frames']},setpts=PTS-STARTPTS[s{k}]")
    cur = "s0"
    for k in range(1, len(cfg["shots"])):
        prev = cfg["shots"][k - 1]["name"]
        t = trans.get(prev)
        if t:
            off = (starts[cfg["shots"][k]["name"]]) / fps
            fc.append(f"[{cur}][s{k}]xfade=transition={t['type']}:duration={t['frames'] / fps:.4f}:offset={off:.4f}[x{k}]")
        else:
            fc.append(f"[{cur}][s{k}]concat=n=2:v=1:a=0[x{k}]")
        cur = f"x{k}"
    E = cfg["edit"]
    dur = total / fps
    # grade: bloom (screen-blended blurred highlights), gentle contrast, vignette, fine grain
    fc.append(f"[{cur}]format=gbrp,split[g0][g1];"
              f"[g1]curves=all='0/0 0.62/0 1/1',gblur=sigma=28[bl];"
              f"[g0][bl]blend=all_mode=screen:all_opacity=0.28,"
              f"curves=all='0/0 0.25/0.235 0.75/0.77 1/1',"
              f"vignette=angle=0.55:mode=forward,"
              f"noise=alls=3:allf=t+u,"
              f"fade=t=in:st=0:d={E['fade_in_frames'] / fps:.3f},"
              f"fade=t=out:st={dur - E['fade_out_frames'] / fps:.3f}:d={E['fade_out_frames'] / fps:.3f}[graded]")
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "warning", "-nostats"]
    for lst in inputs:
        cmd += ["-f", "concat", "-safe", "0", "-i", lst]
    n_in = len(inputs)
    ov = os.path.join(ROOT, "motion", "out", "overlays.mov")
    last = "graded"
    if not args.no_overlay and os.path.exists(ov):
        cmd += ["-i", ov]
        fc.append(f"[{n_in}:v]format=gbrap,setpts=PTS-STARTPTS[ov];[graded][ov]overlay=0:0:format=gbrp[final]")
        last = "final"
        n_in += 1
    audio = os.path.join(ROOT, "audio", slug + "_mix.wav")
    cmd += ["-i", audio]
    fc.append(f"[{n_in}:a]atrim=0:{dur:.3f},afade=t=out:st={dur - 1.2:.3f}:d=1.2,"
              f"loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000[aout]")
    out = os.path.join(ROOT, "exports", f"{slug}{'_draft' if args.draft else ''}.mp4")
    fc.append(f"[{last}]scale=out_color_matrix=bt709:out_range=tv,format=yuv420p[vout]")
    cmd += ["-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
            "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p", "-profile:v", "high",
            "-r", str(fps), "-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart", "-t", f"{dur:.3f}", out]
    run(cmd)
    print("[assemble] wrote", out)


if __name__ == "__main__":
    main()
