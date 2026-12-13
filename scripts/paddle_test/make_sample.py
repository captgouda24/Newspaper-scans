"""Pick the Paddle test sample from the queue-state readings (results/market_local) and second readings (<id>_R).

python3 scripts/paddle_test/make_sample.py RESULTS_DIR PAIRS.json OUT.json
- gold: 40 issues read twice, both readers found local prices and agree on >= 95% of price strings (quasi-gold);
  8 per decade 1870s-1910s, distinct papers, half from pages with the worst OCR quality score.
- miss: up to 12 issues where one reader called it empty and the other found local prices (known misses).
- empty: 8 issues both readers called empty.
- mixed: Beatrice 1914-03-16 (local block under national tables) plus 2 gold issues whose local report sits in the
  same column directly next to a distant report.
Crops: the feeder's region boxes (padded 0.01 across, 0.06 up/down, as readers saw them) that overlap a local report;
for misses, the finding reader's report box padded the same way (marked 'truth') plus the feeder's regions.
"""
import json, os, random, sys
R, PJ, OUT = sys.argv[1:4]
random.seed(7)
pairs = {p["issue"]: p for p in json.load(open(PJ))}


def load(i):
    try:
        return json.load(open(os.path.join(R, i, "issue.json"))), json.load(open(os.path.join(R, i, "regions.json")))
    except Exception:
        return None, None


def pad(b, px=0.01, py=0.06):
    return [round(max(0, b[0] - px), 4), round(max(0, b[1] - py), 4), round(min(1, b[2] + px), 4), round(min(1, b[3] + py), 4)]


def ov(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


def oq(reg, seq):
    for p in reg.get("pages", []):
        if p.get("page_seq") == seq:
            return p.get("ocr_q")
    return None


def local_reps(d):
    return [r for r in d.get("reports") or [] if not r.get("distant") and r.get("rows")]


def crops_for(d, reg, extra_truth=None):
    out, pid = [], {}
    for r in reg.get("regions", []):
        pid[r["page_seq"]] = r["page_id"]
    reps = local_reps(d) if d else []
    for k, r in enumerate(reg.get("regions", [])):
        box = pad(r["box"])
        if not reps or any(rep["page_seq"] == r["page_seq"] and rep.get("bbox") and ov(box, rep["bbox"]) > 0 for rep in reps):
            out.append(dict(page_seq=r["page_seq"], page_id=r["page_id"], box=box, tag=f"reg{k}_s{r['page_seq']:02d}",
                            src="region"))
    for k, rep in enumerate(extra_truth or []):
        out.append(dict(page_seq=rep["page_seq"], page_id=pid.get(rep["page_seq"]), box=pad(rep["bbox"], 0.01, 0.02),
                        tag=f"truth{k}_s{rep['page_seq']:02d}", src="truth"))
    return out[:4]


def dec(i):
    return int(i.split("_")[2][:3]) * 10


S = []
gold = [p for p in pairs.values() if p["na"] >= 4 and p["nb"] >= 4 and p["agree"] >= 0.95]
by = {}
for p in gold:
    d, reg = load(p["issue"])
    if not d or not reg or not reg.get("regions"):
        continue
    reps = local_reps(d)
    if not reps:
        continue
    q = oq(reg, reps[0]["page_seq"])
    by.setdefault(dec(p["issue"]), []).append((p, d, reg, q))
for de in range(1870, 1920, 10):
    c = by.get(de, []); random.shuffle(c)
    qs = sorted(x[3] for x in c if x[3] is not None)
    med = qs[len(qs) // 2] if qs else 0.9
    seen, lo, hi = set(), [], []
    for x in c:
        lccn = x[0]["issue"].split("_")[1]
        if lccn in seen:
            continue
        cr = crops_for(x[1], x[2])
        if not cr:
            continue
        (lo if (x[3] or 1) < med else hi).append((x, cr)); seen.add(lccn)
    pick = lo[:4] + hi[:4]
    pick += [y for y in lo[4:] + hi[4:]][: 8 - len(pick)]
    for (p, d, reg, q), cr in pick:
        S.append(dict(issue=p["issue"], kind="gold", decade=de, ocr_q=q, crops=cr, regions=reg,
                      alto=sorted({c["page_seq"] for c in cr})))

miss = [p for p in pairs.values() if (p["na"] > 0) != (p["nb"] > 0)]
random.shuffle(miss)
nm = 0
for p in miss:
    i = p["issue"]
    da, ra = load(i); db, rb = load(i + "_R")
    if not da or not db or not ra:
        continue
    found = da if p["na"] > 0 else db
    reps = [r for r in local_reps(found) if r.get("bbox")]
    if not reps:
        continue
    seqs = sorted({r["page_seq"] for r in reps})
    pid = {}
    for pg in (ra.get("pages") or []):
        pass
    P_ids = {r["page_seq"]: r["page_id"] for r in ra.get("regions", [])}
    cr = crops_for(found, ra, extra_truth=reps[:2])
    in_regions = any(c["src"] == "region" for c in cr)
    S.append(dict(issue=i, kind="miss", decade=dec(i), found_by="first" if p["na"] > 0 else "second",
                  truth_rows=sum(len(r["rows"]) for r in reps), truth_in_regions=in_regions, crops=cr, regions=ra,
                  alto=seqs, pages=seqs))
    nm += 1
    if nm >= 12:
        break

emp = [p for p in pairs.values() if p["na"] == 0 and p["nb"] == 0]
random.shuffle(emp)
ne = 0
for p in emp:
    d, reg = load(p["issue"])
    if not reg or not reg.get("regions"):
        continue
    cr = crops_for(None, reg)[:2]
    S.append(dict(issue=p["issue"], kind="empty", decade=dec(p["issue"]), crops=cr, regions=reg,
                  alto=sorted({c["page_seq"] for c in cr})))
    ne += 1
    if ne >= 8:
        break

# mixed column: Beatrice 1914-03-16 p3, local block under Kansas City / Chicago tables (dropped by the distant filter)
d, reg = load("ML_sn84020107_19140316e1")
S.append(dict(issue="ML_sn84020107_19140316e1", kind="mixed", decade=1910, regions=reg, alto=[3], pages=[3],
              crops=[dict(page_seq=3, page_id="sn84020107_19140316_e1_s03", box=[0.016, 0.44, 0.207, 0.98], tag="col_s03",
                          src="mixed_column")]))
nmx = 0
for p in gold:
    if nmx >= 2 or any(s["issue"] == p["issue"] for s in S):
        continue
    d, reg = load(p["issue"])
    if not d or not reg:
        continue
    loc = [r for r in local_reps(d) if r.get("bbox")]
    dist = [r for r in d["reports"] if r.get("distant") and r.get("bbox")]
    for a in loc:
        for b in dist:
            if a["page_seq"] == b["page_seq"] and min(a["bbox"][2], b["bbox"][2]) - max(a["bbox"][0], b["bbox"][0]) > 0.05 \
                    and abs(a["bbox"][1] - b["bbox"][3]) < 0.03 or (a["page_seq"] == b["page_seq"] and abs(b["bbox"][1] - a["bbox"][3]) < 0.03
                    and min(a["bbox"][2], b["bbox"][2]) - max(a["bbox"][0], b["bbox"][0]) > 0.05):
                box = [min(a["bbox"][0], b["bbox"][0]), min(a["bbox"][1], b["bbox"][1]), max(a["bbox"][2], b["bbox"][2]),
                       max(a["bbox"][3], b["bbox"][3])]
                pid = next((r["page_id"] for r in reg.get("regions", []) if r["page_seq"] == a["page_seq"]), None)
                if not pid:
                    continue
                S.append(dict(issue=p["issue"], kind="mixed", decade=dec(p["issue"]), regions=reg, alto=[a["page_seq"]],
                              crops=[dict(page_seq=a["page_seq"], page_id=pid, box=pad(box, 0.01, 0.02), tag=f"col_s{a['page_seq']:02d}",
                                          src="mixed_column")]))
                nmx += 1
                break
        else:
            continue
        break
json.dump(S, open(OUT, "w"), indent=1)
import collections
print(collections.Counter(s["kind"] for s in S), collections.Counter((s["kind"], s["decade"]) for s in S if s["kind"] == "gold"))
print("crops", sum(len(s["crops"]) for s in S), "full pages", sum(len(s.get("pages", [])) for s in S))
print("misses with truth inside feeder regions:", sum(s.get("truth_in_regions", False) for s in S if s["kind"] == "miss"))
