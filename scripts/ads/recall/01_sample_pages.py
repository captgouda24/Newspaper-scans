"""Draw the 60-page NN-recall audit sample (seed 20261206).

python3 -I scripts/ads/recall/01_sample_pages.py NN_CANDIDATES_DIR OUT_DIR

NN_CANDIDATES_DIR holds {year}_candidates.jsonl.gz from HF captgouda24/newspaper-ads-data (ads/nn_candidates/).
Per year (1900,1905,1910,1915,1920,1922): 8 pages with >=1 NN ad box, one each from 8 different papers drawn
uniformly over papers; plus 2 pages with ZERO NN boxes, taken from the reel-sequence gaps inside an issue of
the next papers in the random order that have such a gap (a seq number between the issue's min and max NN-page seq that has no NN box).
Also draws 3+3 reserve pages per year (seed 20261207; reserve=1) to replace pages whose IIIF image 404s.
Writes sample_pages.csv (one row per page) and nn_boxes.csv (every NN box on the sampled pages, any score).
"""
import gzip, json, sys, os, random, csv, collections
src, out = sys.argv[1], sys.argv[2]
YEARS = [1900, 1905, 1910, 1915, 1920, 1922]
N_POS, N_ZERO = 8, 2
rng = random.Random(20261206)
rng2 = random.Random(20261207)   # reserve draws only (does not disturb the main sample)
N_RES = 3
os.makedirs(out, exist_ok=True)


def iiif_base(batch, lccn, reel, dateed, seq):
    aw = batch.split("_")[0]
    return f"https://tile.loc.gov/image-services/iiif/service:ndnp:{aw}:batch_{batch}:data:{lccn}:{reel}:{dateed}:{seq}"


pages_rows, box_rows = [], []
for y in YEARS:
    pages = collections.defaultdict(list)   # (batch,lccn,reel,dateed,seq) -> boxes
    meta = {}
    with gzip.open(os.path.join(src, f"{y}_candidates.jsonl.gz"), "rt") as f:
        for line in f:
            d = json.loads(line)
            p = d["filepath"].split("/")
            key = (p[0], p[2], p[3], p[4], p[5])
            pages[key].append((d["box"], d["score"], d["filepath"]))
            if key[1] not in meta:
                meta[key[1]] = (d["name"], d["place_of_publication"])
    by_paper = collections.defaultdict(list)
    issues = collections.defaultdict(set)    # (batch,lccn,reel,dateed) -> seqs with NN boxes
    for k in pages:
        by_paper[k[1]].append(k)
        issues[k[:4]].add(k[4])
    papers = sorted(by_paper)
    order = rng.sample(papers, len(papers))   # random order of papers; first N_POS give NN pages
    chosen = order[:N_POS]
    for lccn in order[N_POS:]:                # next papers that have an in-issue gap give the zero-NN pages
        if len(chosen) == N_POS + N_ZERO:
            break
        if any(len(issues[ik]) < int(max(issues[ik])) - int(min(issues[ik])) + 1 for ik in {k[:4] for k in by_paper[lccn]}):
            chosen.append(lccn)
    # reserves: replacements for sampled pages whose IIIF image is unavailable (404); same year and kind
    rest = [l for l in papers if l not in chosen]
    rng2.shuffle(rest)
    res_pos = rest[:N_RES]
    res_zero = [l for l in rest[N_RES:] if any(len(issues[ik]) < int(max(issues[ik])) - int(min(issues[ik])) + 1
                                               for ik in {k[:4] for k in by_paper[l]})][:N_RES]
    for i, lccn in enumerate(chosen + res_pos + res_zero):
        reserve = i >= len(chosen)
        r_ = rng2 if reserve else rng
        if (not reserve and i < N_POS) or (reserve and lccn in res_pos):
            key = r_.choice(sorted(by_paper[lccn]))
            kind = "nn_pos"
        else:  # zero-NN page: gap in an issue of this paper
            cands = []
            for ik in sorted({k[:4] for k in by_paper[lccn]}):
                s = sorted(int(x) for x in issues[ik])
                gaps = [g for g in range(s[0], s[-1] + 1) if f"{g:04d}" not in issues[ik]]
                cands += [ik + (f"{g:04d}",) for g in gaps]
            if not cands:
                raise SystemExit(f"no gap pages for {lccn}")
            key = r_.choice(cands)
            kind = "nn_zero"
        batch, lc, reel, dateed, seq = key
        page_id = f"{lc}_{dateed}_{seq}"
        pages_rows.append(dict(page_id=page_id, year=y, kind=kind, reserve=int(reserve), lccn=lc, paper=meta[lc][0], place=meta[lc][1],
                               batch=batch, reel=reel, dateed=dateed, seq=seq, n_nn_boxes=len(pages.get(key, [])),
                               iiif_base=iiif_base(*key)))
        for j, (b, sc, fp) in enumerate(pages.get(key, [])):
            box_rows.append(dict(page_id=page_id, nn_id=f"{page_id}_nn{j:02d}", x0=b[0], y0=b[1], x1=b[2], y1=b[3],
                                 score=sc, filepath=fp))
    print(y, len(pages), "pages", len(papers), "papers")

with open(os.path.join(out, "sample_pages.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(pages_rows[0])); w.writeheader(); w.writerows(pages_rows)
with open(os.path.join(out, "nn_boxes.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(box_rows[0])); w.writeheader(); w.writerows(box_rows)
print(len(pages_rows), "pages,", len(box_rows), "NN boxes")
