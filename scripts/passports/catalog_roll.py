"""Look up M1490 rolls in the NARA catalog (series NAID 301671960): title, NAID, number of frames, first/last
object filename. Metadata only; 1.5 s between requests. usage: python3 catalog_roll.py ROLL [ROLL ...]"""
import json, sys, time, urllib.request

BASE = "https://catalog.archives.gov/proxy/records/search?ancestorNaId=301671960&limit=1&q=%22M1490-{:04d}%22"
UA = {"User-Agent": "research-pilot (historical records study)"}


def lookup(roll):
    with urllib.request.urlopen(urllib.request.Request(BASE.format(roll), headers=UA), timeout=120) as r:
        js = json.loads(r.read())
    rec = js["body"]["hits"]["hits"][0]["_source"]["record"]
    objs = rec.get("digitalObjects") or []
    names = sorted(o.get("objectFilename", "") for o in objs)
    return {"roll": roll, "naId": rec["naId"], "title": rec["title"], "images": len(objs),
            "first": names[0] if names else None, "last": names[-1] if names else None,
            "sample_url": objs[0].get("objectUrl") if objs else None}


if __name__ == "__main__":
    for a in sys.argv[1:]:
        time.sleep(1.5)
        try:
            print(json.dumps(lookup(int(a))), flush=True)
        except Exception as e:
            print(json.dumps({"roll": int(a), "error": repr(e)[:200]}), flush=True)
