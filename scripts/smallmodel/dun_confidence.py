#!/usr/bin/env python3
"""Does the model's own confidence find its mistakes? For a dun_pipeline.py output folder and the reference rows.csv of
the same task: join each candidate row to the lowest token probability of its line (raw/*.conf.json), mark rows whose
firm name, capital code or credit code differ from the reference, and print how many disagreements a review of the
least-confident lines would catch.
Usage: dun_confidence.py <reference rows.csv> <pipeline out dir> [--images 299,300] [--dump disagreements.csv]"""
import collections, csv, json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from dun_agree import align, load, norm   # noqa: E402

args = [x for x in sys.argv[1:] if not x.startswith("--")]
images = set(sys.argv[sys.argv.index("--images") + 1].split(",")) if "--images" in sys.argv else None
dump = sys.argv[sys.argv.index("--dump") + 1] if "--dump" in sys.argv else None
G, R = load(args[0], images), load(str(Path(args[1]) / "rows.csv"), images)
conf = collections.defaultdict(list); pat = re.compile(r"_(\d{4})_([LR])_c(\d)_s(\d)\.txt$")
for f in sorted((Path(args[1]) / "raw").glob("*_c?_s?.txt")):
    m = pat.search(f.name); cf = f.with_suffix(".conf.json")
    if not m or not cf.exists(): continue
    C = json.load(open(cf))
    for i, l in enumerate(f.read_text(encoding="utf-8").split("\n")):
        p = l.split("|")
        if p[0] == "F" and len(p) >= 3 and i < len(C) and C[i]:
            conf[(int(m.group(1)), m.group(2), int(m.group(3)), norm(p[2]))].append((C[i]["min_p"], f.name))
rows = []
for key in sorted(set(G) | set(R)):
    g, r = G.get(key, []), R.get(key, [])
    for i, j in align(g, r):
        x, y = g[i], r[j]; c = conf.get((key[0], key[1], key[2], norm(y["firm_name"])))
        bad = [k for k, a, b in (("name", norm(x["firm_name"]), norm(y["firm_name"])), ("cap", x["capital_rating_code"], y["capital_rating_code"]),
                                 ("cred", x["credit_rating_code"], y["credit_rating_code"])) if a != b]
        rows.append(dict(image=key[0], side=key[1], column=key[2], min_p=min(v for v, _ in c) if c else None, file=c[0][1] if c else "", bad="+".join(bad),
                         ref=f"{x['firm_name']} | {x['line_of_trade']} | {x['capital_rating_code']} {x['credit_rating_code']}",
                         got=f"{y['firm_name']} | {y['line_of_trade']} | {y['capital_rating_code']} {y['credit_rating_code']}"))
have = [r for r in rows if r["min_p"] is not None]; nbad = sum(1 for r in have if r["bad"])
print(f"aligned rows {len(rows)}, with a confidence {len(have)}, disagreeing on name/capital/credit {nbad} ({100 * nbad / max(1, len(have)):.2f}%)")
have.sort(key=lambda r: r["min_p"])
for share in (0.01, 0.02, 0.05, 0.10, 0.20):
    k = int(len(have) * share); caught = sum(1 for r in have[:k] if r["bad"])
    rest = nbad - caught
    print(f"review the least-confident {share:.0%} of lines ({k}; min_p <= {have[k - 1]['min_p'] if k else 0:.3f}): catches {caught}/{nbad} disagreements "
          f"({100 * caught / max(1, nbad):.0f}%); {100 * caught / max(1, k):.0f}% of reviewed lines disagree; left unreviewed: {100 * rest / max(1, len(have) - k):.2f}% disagree")
if dump:
    with open(dump, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["image", "side", "column", "file", "min_p", "bad", "ref", "got"]); w.writeheader(); w.writerows(r for r in rows if r["bad"])
