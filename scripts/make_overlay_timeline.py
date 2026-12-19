"""Convert the storyboard config's overlay list into absolute edit-timeline frames for Remotion."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "blender"))
from lib import timeline as TL  # noqa: E402

cfg = TL.load(sys.argv[1])
fps = cfg["render"]["fps"]
starts, total = TL.edit_layout(cfg)
w, h = cfg["render"].get("deliver_resolution", cfg["render"]["resolution"])
items, idx = [], 0
for o in cfg.get("overlays", []):
    s = TL.shot_by_name(cfg, o["shot"])
    st = starts[o["shot"]]
    a = st + round(o["in"] * fps)
    b = min(total, st + round(o["out"] * fps), total if o["out"] >= 99 else st + s["frames"])
    if o["type"] == "callout":
        idx += 1
    items.append(dict(type=o["type"], text=o["text"], sub=o.get("sub", ""), **{"from": a}, to=b, index=idx))
out = dict(fps=fps, width=w, height=h, durationInFrames=total, overlays=items)
json.dump(out, open(os.path.join(HERE, "..", "motion", "src", "timeline.json"), "w"), indent=1)
print(json.dumps(out, indent=1))
