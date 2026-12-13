"""Count M1490 rolls (= NARA file units of series NAID 301671960) per year and sample image counts.

Metadata only: one search request per year (limit=1, reads `total`) plus one sampled roll per year
(reads len(digitalObjects)); 1.5 s between requests. No images are downloaded.
"""
import json, time, urllib.request

BASE = "https://catalog.archives.gov/proxy/records/search?ancestorNaId=301671960&limit=1"


def get(q):
    time.sleep(1.5)
    with urllib.request.urlopen(urllib.request.Request(BASE + q, headers={"User-Agent": "research-feasibility-probe"}), timeout=90) as r:
        return json.loads(r.read())


for year in range(1906, 1926):
    js = get("&q=%22" + str(year) + "%22")
    hits = js["body"]["hits"]
    n = hits["total"]["value"]
    rec = hits["hits"][0]["_source"]["record"] if hits["hits"] else {}
    objs = rec.get("digitalObjects") or []
    roll = objs[0]["objectFilename"].split("-")[1] if objs else None
    print(json.dumps({"year": year, "rolls_matching": n, "sample_title": rec.get("title"), "sample_roll": roll,
                      "sample_images": len(objs)}), flush=True)
