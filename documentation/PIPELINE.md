# Automotive Video Studio: Pipeline

A scripted, deterministic pipeline that turns a JSON storyboard into a finished automotive technical film.
Everything (models, materials, animation, typography, sound) is generated from code. There are no external
assets and no paid APIs.

```
config/<video>.json ──► Blender build (bpy) ──► scenes/<slug>.blend
                              │
                              ▼
                       Cycles shot renderer ──► renders/<slug>/<shot>/####.png
config overlays ──► Remotion (React) ──► motion/out/overlays.mov   (ProRes 4444, alpha)
engine timeline ──► numpy/scipy sound design ──► audio/<slug>_mix.wav
                              │
                              ▼
                 FFmpeg assembly: upscale, transitions, bloom/vignette/grain,
                 titles, loudness-normalised audio ──► exports/<slug>.mp4
```

## Directory layout

| Path | Purpose |
|---|---|
| `config/` | Storyboards: shots, cameras, engine speeds, transitions, on-screen text |
| `scripts/blender/lib/util.py` | Generic mesh/material/modifier helpers (lathe, extrude, tubes, booleans, point clouds) |
| `scripts/blender/lib/engine.py` | Procedural inline-4 DOHC direct-injection engine, kinematics, cutaway, fuel spray |
| `scripts/blender/lib/car.py` | Procedural lofted car body (profile driven), wheels, LED signature, X-ray material |
| `scripts/blender/lib/studio.py` | Studio world (reflection-only bands), area lights, fading floors, Cycles settings |
| `scripts/blender/lib/timeline.py` | Shared timeline maths: shot ranges, crank angle, edit layout, engine events |
| `scripts/blender/build_scene.py` | Builds the whole animated scene from a config |
| `scripts/blender/render_shots.py` | Renders shots (resumable, per-shot / per-frame test options) |
| `scripts/make_overlay_timeline.py` | Converts config overlays into absolute frames for Remotion |
| `motion/` | Remotion project: chapter card, technical callouts, four-stroke ticker, hero title |
| `scripts/audio/sound_design.py` | Procedural soundtrack synced to the engine's real firing events |
| `scripts/assemble.py` | FFmpeg finishing and encode |
| `scripts/make_video.sh` | Runs all five stages |
| `scenes/` | Generated `.blend` (open it in Blender 5.x to inspect or scrub the animation) |
| `renders/`, `exports/` | Frame sequences (git-ignored) and final MP4s |

## Requirements

* Blender as a Python module: `python -m venv venv-blender && venv-blender/bin/pip install bpy scipy`
  (bpy 5.3 runs on Python 3.13). A full Blender install also works if you run the scripts with
  `blender -b -P script.py -- args`.
* FFmpeg with libx264.
* Node 18+ and `npm install` inside `motion/`. Remotion needs a Chromium binary: set `REMOTION_BROWSER`.

## Running

```bash
scripts/make_video.sh config/heart_of_performance.json          # full production
RENDER_ARGS="--scale 50" scripts/make_video.sh config/x.json --draft   # fast preview
```

Individual stages:

```bash
PY=../venv-blender/bin/python
$PY scripts/blender/build_scene.py config/x.json
$PY scripts/blender/render_shots.py config/x.json --shots s04 --frames 0,48,95 --scale 50 --out /tmp/test   # look-dev stills
$PY scripts/blender/render_shots.py config/x.json                     # everything (skips frames already on disk)
python3 scripts/make_overlay_timeline.py config/x.json && (cd motion && npm run render -- --browser-executable=$REMOTION_BROWSER)
$PY scripts/audio/sound_design.py config/x.json
$PY scripts/assemble.py config/x.json            # add --draft to fill missing frames
```

Rendering is resumable: kill it at any time and re-run it. Frames are written atomically.

## Making the next video

1. Copy `config/heart_of_performance.json` to `config/<new>.json` and change `slug`, `title`.
2. **Shots**: each shot has `scene` (`car` or `engine`), `frames`, a `camera` with keyed `loc`/`target`/`lens`
   at normalised time `t`, and `fstop`. Car-scene coordinates are car-local (+X forward, ground z=0). Engine
   coordinates are engine-local (X = crank axis, cutaway side is -Y, deck at z≈0.22 m).
3. **Engine**: `speed` in crank degrees per second, and either `theta0` or
   `align: {cyl, psi, t}`, which makes cylinder `cyl` reach cycle angle `psi` at shot time `t`. Cycle angles:
   0 = firing TDC, 380–470 = injection, 345–585 = intake valve open.
4. **Section** (cutaway) keys move the cutter along X: `0.95` = intact housing, `0` = fully sectioned.
   **X-ray** keys set the radius (m) of the transparent reveal sphere on the car body.
5. **Lights** (car shots): `ramp` scales all studio lights; `sweep` moves the strip light along X.
6. **Edit**: `transitions` accept any FFmpeg `xfade` type (`fade`, `fadewhite`, `smoothleft`, `circleopen`, …).
7. **Overlays**: `chapter`, `callout`, `strokes` or `title`, with `in`/`out` in seconds relative to the shot.
8. **Look**: change the car with `CAR_PROFILE` in `car.py` (width/height/roofline control points) and the
   paint with `car.paint_color` in the config. Engine materials are in `engine.make_materials()`.
9. Run look-dev stills first (`--frames ... --scale 50`), then the full render.

## Render budget (reference machine: 4 CPU cores, no GPU)

* Cycles CPU, 1280×720, 10 samples + OpenImageDenoise, motion blur: about 10–18 s per frame.
* The 696-frame film renders in about 2.5–3 hours. Final delivery is upscaled to 1920×1080 with Lanczos and
  a light unsharp mask in the FFmpeg stage.
* With a GPU (CUDA/OptiX/Metal), set `render.resolution` to `[1920,1080]` and `samples` to 32–64. Nothing
  else needs to change.

## Technical notes

* Kinematics are exact slider-crank (`r = 43 mm`, `l = 145 mm`), firing order 1-3-4-2. Cam lobes are generated
  from the same lift law that moves the valves, so the tappets always ride on their lobes.
* The cutaway is stepped: block-level parts are sectioned at y = 0, and the head and cam cover at y = 58 mm so
  the intake valvetrain is exposed. Boolean modifiers (Manifold solver) carry a "section" material onto the
  cut faces.
* Fuel spray (6 plumes) and intake air are deterministic point clouds. They are recomputed from the crank
  angle for every frame and rendered as Cycles point primitives.
* The audio places combustion thumps exactly at the animated engine's firing events
  (`timeline.engine_events`), so sound and picture stay in sync.
