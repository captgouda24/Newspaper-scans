#!/usr/bin/env python3
"""Fine-tuning pairs for local market reports: clipping image -> the collaborator's reports and prices, as compact lines.
Usage: market_make_ft_data.py <queue-state results/market_local dir> <regions root> <out images dir> <out.jsonl>
                              [--max-h 2800] [--holdout-every 12] [--titles ca_titles.json]
--titles: {lccn: {"city", "state"}}. Each pair then carries a prompt naming the paper's town (prompt_for() below), which
is what lets the model tell the local market from a distant one; use the same prompt when reading.
<regions root>/<issue>/regions.json and r<k>.jpg come from market_fetch_regions.py (padded clippings).
Target text, one clipping:
  R|<market place or ?>|<heading>|<date text>|<"corrected by" text>|<L for local, D for a distant market>
  P|<section>|<commodity>|<grade>|<price as printed>|<unit>|<buying, selling or blank>      (local reports only)
or the single line NONE when the collaborator recorded no report in the clipping.
A report belongs to a clipping when it is on the same page and at least 60% of its box lies inside the clipping. A
clipping that cuts through a report (10% to 60% inside) is left out: its target would not match what is visible.
Images are scaled down so the longer side is at most --max-h pixels. Every --holdout-every'th issue goes to
<out>.holdout.jsonl and is not for training."""
import json, sys
from pathlib import Path
from PIL import Image
A = sys.argv[1:]
def opt(k, d):
    if k in A: i = A.index(k); v = A[i + 1]; del A[i:i + 2]; return int(v)
    return d
max_h, every = opt("--max-h", 2800), opt("--holdout-every", 12)
titles = {}
if "--titles" in A: i = A.index("--titles"); titles = json.load(open(A[i + 1])); del A[i:i + 2]
def prompt_for(issue):
    t = titles.get(issue.split("_")[1], {}); city = (t.get("city") or "").title(); st = t.get("state") or ""
    return f"Market reports. Paper published in {city or 'an unknown town'}{', ' + st if st else ''}:"
res, reg, img_out, out = Path(A[0]), Path(A[1]), Path(A[2]), Path(A[3]); img_out.mkdir(parents=True, exist_ok=True)
def clean(s): return " ".join(str(s or "").replace("|", "/").split())
def inside(b, box):
    ix = max(0, min(b[2], box[2]) - max(b[0], box[0])); iy = max(0, min(b[3], box[3]) - max(b[1], box[1]))
    a = max(1e-9, (b[2] - b[0]) * (b[3] - b[1])); return ix * iy / a
tr, ho, cut, none = [], [], 0, 0
for k, d in enumerate(sorted(x for x in reg.iterdir() if (x / "regions.json").exists() and (res / x.name / "issue.json").exists())):
    try: I = json.load(open(res / d.name / "issue.json"))
    except Exception: continue
    for r in json.load(open(d / "regions.json"))["regions"]:
        f = d / r["file"]
        if r.get("failed") or not f.exists(): continue
        reps, partial = [], False
        for rep in I.get("reports", []):
            b = rep.get("bbox")
            if rep.get("page_seq") != r["page_seq"] or not b or len(b) != 4: continue
            s = inside(b, r["box"])
            if s >= 0.6: reps.append(rep)
            elif s >= 0.1: partial = True
        if partial: cut += 1; continue
        reps.sort(key=lambda x: (round(x["bbox"][0], 1), x["bbox"][1])); L = []
        for rep in reps:
            dist = bool(rep.get("distant")); rows = [] if dist else (rep.get("rows") or [])
            if not dist and not rows: continue
            L.append("|".join(["R", clean(rep.get("market_place")) or "?", clean(rep.get("heading")), clean(rep.get("date_text")), clean(rep.get("source_text")), "D" if dist else "L"]))
            for x in rows:
                if not x.get("price_text") or not x.get("commodity_text"): continue
                side = x.get("side") if x.get("side") in ("buying", "selling") else ""
                L.append("|".join(["P", clean(x.get("section")), clean(x["commodity_text"]), clean(x.get("grade_text")), clean(x["price_text"]), clean(x.get("per_text")), side]))
        none += not L
        im = Image.open(f).convert("RGB"); s = max_h / max(im.size)
        if s < 1: im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
        name = f"{d.name}__{Path(r['file']).stem}.jpg"; im.save(img_out / name, quality=90)
        (ho if every and k % every == 0 else tr).append(dict(task=d.name, image=name, prompt=prompt_for(d.name), target="\n".join(L) or "NONE"))
out.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in tr))
Path(str(out).replace(".jsonl", ".holdout.jsonl")).write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in ho))
print(len(tr), "train", len(ho), "holdout;", none, "clippings with no report;", cut, "left out (cut through a report)")
