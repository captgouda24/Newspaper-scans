#!/usr/bin/env python3
"""Second look for audit books where no individual portrait was seen: 6 more thumbnails at 8-42% of the scan
(where senior sections sit), one sheet per book in $YB_PILOT_CACHE/audit/second/."""
import csv, io, json, sys
from pathlib import Path
from PIL import Image, ImageDraw
sys.path.insert(0, str(Path(__file__).parent))
from common import CACHE, DATA, get, thumb_url
rows = [r for r in csv.DictReader(open(DATA / "audit_results.csv")) if r["class"] == "yearbook_no_individual_portraits_seen"]
od = CACHE / "audit" / "second"; od.mkdir(parents=True, exist_ok=True)
for x in rows:
    n = int(x["page_count"] or 0) or int(json.loads(get(f"https://archive.org/metadata/{x['id']}", CACHE / "ia_meta" / f"{x['id']}.json")).get("metadata", {}).get("imagecount") or 104)
    ims = []
    for fr in (0.08, 0.12, 0.20, 0.25, 0.35, 0.42):
        leaf = max(1, int(n * fr))
        try:
            ims.append((leaf, Image.open(io.BytesIO(get(thumb_url(x["source"], x["id"], leaf), CACHE / "audit" / x["id"] / f"{leaf:04d}.jpg"))).convert("RGB")))
        except Exception as e:
            print("FAIL", x["id"], leaf, e, flush=True)
    sheet = Image.new("RGB", (6 * 210, 320), "white"); d = ImageDraw.Draw(sheet)
    d.text((2, 2), x["id"], fill="black")
    for c, (leaf, im) in enumerate(ims):
        im.thumbnail((200, 290)); sheet.paste(im, (c * 210, 28)); d.text((c * 210 + 2, 14), f"leaf {leaf}/{n}", fill="black")
    sheet.save(od / f"{x['id']}.jpg", quality=80); print(x["id"], len(ims), flush=True)
