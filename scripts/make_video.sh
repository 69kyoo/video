#!/usr/bin/env bash
# One-command production: build scene -> render shots -> overlays -> audio -> final MP4.
# usage: scripts/make_video.sh config/heart_of_performance.json [--draft]
set -euo pipefail
CFG="${1:-config/heart_of_performance.json}"; shift || true
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
PY="${BLENDER_PY:-$ROOT/../venv-blender/bin/python}"
[ -x "$PY" ] || PY="$(command -v python3)"
CHROME="${REMOTION_BROWSER:-/opt/pw-browsers/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell}"

echo "== 1/5 build scene";   "$PY" -u scripts/blender/build_scene.py "$CFG"
echo "== 2/5 render shots";  "$PY" -u scripts/blender/render_shots.py "$CFG" ${RENDER_ARGS:-}
echo "== 3/5 overlays";      python3 scripts/make_overlay_timeline.py "$CFG" >/dev/null
(cd motion && npx remotion render src/index.ts Overlays out/overlays.mov --codec=prores --prores-profile=4444 \
   --pixel-format=yuva444p10le --image-format=png --browser-executable="$CHROME" --log=error)
echo "== 4/5 sound design";  "$PY" scripts/audio/sound_design.py "$CFG"
echo "== 5/5 assemble";      "$PY" scripts/assemble.py "$CFG" "$@"
