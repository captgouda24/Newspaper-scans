"""Find issues with two independent local readings (<id> and <id>_R) and score their price agreement."""
import json, os, re, sys, collections
R = sys.argv[1]   # results/market_local dir
def norm_price(p):
    p = (p or "").replace("[", "").replace("]", "").replace(" ", "").lower()
    return p
def rows(d):
    out = []
    for rep in d.get("reports") or []:
        if rep.get("distant"): continue
        for r in rep.get("rows") or []:
            out.append((rep.get("page_seq"), (r.get("commodity_text") or "").strip().lower(), norm_price(r.get("price_text"))))
    return out
res = []
for n in os.listdir(R):
    if not n.endswith("_R"): continue
    a, b = os.path.join(R, n[:-2], "issue.json"), os.path.join(R, n, "issue.json")
    if not os.path.exists(a): continue
    try: A, B = json.load(open(a)), json.load(open(b))
    except Exception: continue
    ra, rb = rows(A), rows(B)
    pa = collections.Counter(p for _, _, p in ra); pb = collections.Counter(p for _, _, p in rb)
    inter = sum((pa & pb).values())
    res.append(dict(issue=n[:-2], na=len(ra), nb=len(rb), common=inter,
                    agree=(2 * inter / (len(ra) + len(rb))) if (ra or rb) else 1.0))
json.dump(res, sys.stdout)
