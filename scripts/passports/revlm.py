"""Re-run the VLM (current prompt) on saved half-page images of frames <= MAXFRAME (and any half whose VLM call failed) and replace their vlm/usage
entries in halves.jsonl (used once after the prompt gained the covered-by-attachment rule).
usage: python3 revlm.py OUTDIR MAXFRAME"""
import json, os, sys
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vlm  # noqa: E402

out, mx = sys.argv[1], int(sys.argv[2])
p = os.path.join(out, "halves.jsonl")
hs = [json.loads(l) for l in open(p)]
todo = [h for h in hs if "side" in h and h.get("vlm", {}).get("page_type") != "blank"
        and (h["frame"] <= mx or "error" in h.get("vlm", {}))]
with ThreadPoolExecutor(4) as ex:
    res = list(ex.map(lambda h: vlm.call(Image.open(os.path.join(out, "pages", h["page"]))), todo))
for h, (v, u) in zip(todo, res):
    h["vlm_v1"], h["usage_v1"] = h.get("vlm"), h.get("usage")
    h["vlm"], h["usage"] = v, u
with open(p + ".tmp", "w") as fh:
    for h in hs:
        fh.write(json.dumps(h) + "\n")
os.replace(p + ".tmp", p)
print("revlm", len(todo))
