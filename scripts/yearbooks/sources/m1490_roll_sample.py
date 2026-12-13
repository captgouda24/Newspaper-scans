"""Systematic sample of M1490 rolls in the NARA catalog (series NAID 301671960): every STEP-th roll.

For each sampled roll: file-unit NAID, title (date range + certificate numbers), number of digital
objects (page images). Metadata only, 1.5 s between requests, no images downloaded.
usage: python3 m1490_roll_sample.py START STOP STEP > out.jsonl
"""
import json, sys, time, urllib.request

BASE = "https://catalog.archives.gov/proxy/records/search?ancestorNaId=301671960&limit=1&q=%22M1490-{:04d}%22"
start, stop, step = (int(x) for x in sys.argv[1:4])
for roll in range(start, stop + 1, step):
    time.sleep(1.5)
    try:
        with urllib.request.urlopen(urllib.request.Request(BASE.format(roll), headers={"User-Agent": "research-feasibility-probe"}), timeout=120) as r:
            js = json.loads(r.read())
        rec = js["body"]["hits"]["hits"][0]["_source"]["record"]
        print(json.dumps({"roll": roll, "naId": rec["naId"], "title": rec["title"],
                          "images": len(rec.get("digitalObjects") or [])}), flush=True)
    except Exception as e:  # record and move on
        print(json.dumps({"roll": roll, "error": repr(e)[:200]}), flush=True)
