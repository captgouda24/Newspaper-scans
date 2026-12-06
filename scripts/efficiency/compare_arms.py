"""Compare test arms of ad transcription against a reference set of ads_transcribe/v2 records.

python3 -I scripts/efficiency/compare_arms.py REF_DIR ARM=PATH [ARM=PATH ...]
PATH is a folder of <ad_id>.json files or a .jsonl file. REF_DIR holds the reference <ad_id>.json files.
Per ad and arm: items, priced items, and price_cents multiset agreement with the reference (+extra/-missing).
"""
import collections, glob, json, os, sys


def load(path):
    if path.endswith(".jsonl"):
        recs = [json.loads(l) for l in open(path) if l.strip()]
    else:
        recs = [json.load(open(f)) for f in glob.glob(os.path.join(path, "*.json"))]
    return {r["ad_id"]: r for r in recs}


def prices(r):
    return collections.Counter(round(float(i["price_cents"]), 2) for i in r.get("items") or []
                               if i.get("priced") and i.get("price_cents") is not None)


def main():
    ref = load(sys.argv[1])
    arms = dict(a.split("=", 1) for a in sys.argv[2:])
    data = {k: load(v) for k, v in arms.items()}
    tot = collections.defaultdict(lambda: collections.Counter())
    print("ad | ref items/priced/prices | " + " | ".join(f"{k} items/priced, +extra/-missing" for k in arms))
    for ad in sorted(set().union(*[set(d) for d in data.values()])):
        rr = ref.get(ad, {"items": []})
        rp = prices(rr)
        row = [ad[-24:], f"{len(rr['items'])}/{sum(1 for i in rr['items'] if i.get('priced'))}/{sum(rp.values())}"]
        tot["ref"].update(items=len(rr["items"]), prices=sum(rp.values()))
        for k, d in data.items():
            r = d.get(ad)
            if not r:
                row.append("MISSING"); continue
            p = prices(r)
            ex, mi = sum((p - rp).values()), sum((rp - p).values())
            n = len(r.get("items") or [])
            row.append(f"{n}/{sum(1 for i in r['items'] if i.get('priced'))}, +{ex}/-{mi}")
            tot[k].update(items=n, prices=sum(p.values()), extra=ex, missing=mi)
        print(" | ".join(row))
    print("TOTAL ref items %d prices %d" % (tot["ref"]["items"], tot["ref"]["prices"]))
    for k in arms:
        t = tot[k]
        print(f"TOTAL {k}: items {t['items']} prices {t['prices']} extra {t['extra']} missing {t['missing']}")


if __name__ == "__main__":
    main()
