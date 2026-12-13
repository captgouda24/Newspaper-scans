"""Polite metadata probe of the NARA catalog (no images downloaded).

Uses the catalog web front-end's public JSON proxy (https://catalog.archives.gov/proxy/...),
which answers without an API key; the documented API v2 (/api/v2, needs x-api-key) did not answer
from here. Sleeps >= 1.5 s between requests.

usage: python3 nara_probe.py 'records/search?q=...&limit=5'   -> prints compact hit summary
"""
import json, sys, time, urllib.request

BASE = "https://catalog.archives.gov/proxy/"


def get(path):
    time.sleep(1.5)
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "research-feasibility-probe"})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
    try:
        return json.loads(raw)
    except ValueError:
        sys.exit("non-JSON answer (%d bytes): %r" % (len(raw), raw[:200]))


def summarize(js):
    hits = js["body"]["hits"]
    print("total:", hits["total"]["value"])
    for h in hits["hits"]:
        rec = h["_source"]["record"]
        inc = rec.get("inclusiveDates") or rec.get("coverageDates") or {}
        print(json.dumps({
            "naId": rec.get("naId"), "level": rec.get("levelOfDescription"), "title": rec.get("title"),
            "parent": (rec.get("ancestors") or [{}])[-1].get("naId") if rec.get("ancestors") else None,
            "dates": inc, "nDigObj": len(rec.get("digitalObjects") or []),
            "mf": [m.get("id") for m in rec.get("microformPublications") or []],
        }))


if __name__ == "__main__":
    js = get(sys.argv[1])
    if len(sys.argv) > 2 and sys.argv[2] == "raw":
        print(json.dumps(js)[:20000])
    else:
        summarize(js)
