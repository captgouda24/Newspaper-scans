#!/usr/bin/env python3
"""Prepare the quality check of an edition's packages: draw the sample, write the checkers' lists, fetch the images.
Usage: qa_prepare.py <coordinator data dir> <work dir> --editions 1913,1920 [--pages 15] [--seed N] [--no-fetch]

Three checks, each done by Claude Opus workers that look at the scans (briefs beside this file):
  rows      BRIEF_ROWS.md    <work>/page_<page>.txt     rows of a sample of pages, field by field against the crops.
                             Per edition --pages pages: a third inside a large city, a fifth next to a city's first or
                             last page, the rest ordinary. Per page the top and bottom row of every column, the rows
                             either side of the first change of town in each column, and 8 at random.
  empty     BRIEF_EMPTY.md   <work>/empty_<nn>.txt      both scan images of every task with no rows: is it really
                             something other than firm listings?
  no crops  BRIEF_NOCROP.md  <work>/nocrop_<n>.txt      every page side the cutter gave no crops: does it hold listings?
The crops (full resolution, from the strip boxes kept in each trace) go to <work>/crops, the spreads at one fifth of
their size to <work>/over. Two downloads at a time, each capped at 400 kB/s; an HTTP 429 from tile.loc.gov stops for
ten minutes (it sent one after about 1,400 requests at eight at a time, 2026-12-11). Run again to fetch what failed.

Then dispatch one worker per list (scan-worker, model opus): "Read the brief at <brief> and follow it for <list>.
Reply with the answer lines only." Save each reply as <work>/answers/<list name> and run qa_tally.py <work>.
The first run of this check (January 1913 and 1920, 2026-12-12) is described in nd/EDITIONS.md."""
import collections, csv, gzip, json, random, re, sqlite3, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

R = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(R / "scripts/smallmodel"))
import dun_heads  # noqa: E402

a = sys.argv[1:]; opt = lambda n, d=None: a[a.index(n) + 1] if n in a else d
data, work = Path(a[0]).expanduser(), Path(a[1]).expanduser(); eds = [e.strip() for e in opt("--editions", "").split(",") if e.strip()]
n_pages = int(opt("--pages", 15)); random.seed(int(opt("--seed", 20261212)))
for d in ("crops", "over", "answers"): (work / d).mkdir(parents=True, exist_ok=True)
con = sqlite3.connect(f"file:{data / 'nd.sqlite3'}?mode=ro", uri=True)
paths = dict(con.execute("""SELECT tr.task_id, sub.path FROM stretches s JOIN submissions sub ON sub.id = (SELECT MAX(id) FROM submissions WHERE stretch_id = s.id)
                            JOIN task_results tr ON tr.submission_id = sub.id WHERE s.kind = 'main' AND s.status = 'done'"""))
BASE = "https://tile.loc.gov/image-services/iiif/service:stb:stbdandb:{}:{:04d}"
urls, empties, nocrop = {}, [], collections.OrderedDict()
ROW = lambda j, r: dict(n=j, column=int(r["column"]), segment=int(r["segment"]), firm=r["firm_name"], trade=r["line_of_trade"],
                        capital=r["capital_rating_code"], credit=r["credit_rating_code"], town=r["town"], state=r["state"])
for ed in eds:
    sides, heads = collections.defaultdict(list), {}
    for e in sorted((data / "submissions").glob(f"D*{ed}*/entry.json")):
        x = json.load(open(e)); task = x["id"]; loc = task[1:-5]; img0 = int(task[-4:])
        if loc not in heads:
            try: heads[loc] = {k: dun_heads.parse_head(v) for k, v in json.load(open(data / "running_heads" / f"{loc}.json")).items()}
            except OSError: heads[loc] = {}
        try: strips = json.load(gzip.open(data / paths[task] / task / "trace.json.gz"))["strips"]
        except (KeyError, OSError): strips = []
        have = {(int(m.group(1)), m.group(2)) for s in strips if (m := re.search(r"_(\d{4})_([LR])_c", s["file"]))}
        for im in (img0, img0 + 1):
            miss = [sd for sd in "LR" if (im, sd) not in have]
            if miss: nocrop[f"{loc}_{im:04d}.jpg"] = "+".join(miss); urls[f"over/{loc}_{im:04d}.jpg"] = BASE.format(loc, im) + "/full/pct:20/0/default.jpg"
        rows = list(csv.DictReader(open(e.parent / "out/rows.csv", newline="", encoding="utf-8"))) if (e.parent / "out/rows.csv").stat().st_size else []
        if not rows:
            for im in (img0, img0 + 1): empties.append(f"{loc}_{im:04d}.jpg"); urls[f"over/{loc}_{im:04d}.jpg"] = BASE.format(loc, im) + "/full/pct:20/0/default.jpg"
        for r in rows: sides[(task, loc, int(r["image"]), r["side"])].append(r)
    def kind(k):
        _, loc, img, side = k; h = heads[loc].get(f"{img:04d}_{side}")
        nb = [heads[loc].get(f"{img:04d}_R" if side == "L" else f"{img + 1:04d}_L"), heads[loc].get(f"{img:04d}_L" if side == "R" else f"{img - 1:04d}_R")]
        return "city" if h and h[0] == "city" else "edge" if any(x and x[0] == "city" for x in nb) else "ordinary"
    by = collections.defaultdict(list)
    for k, rs in sides.items():
        if len(rs) >= 200: by[kind(k)].append(k)
    want = dict(city=n_pages // 3, edge=n_pages // 5); want["ordinary"] = n_pages - sum(want.values())
    for kd, n in want.items():
        for task, loc, img, side in random.sample(sorted(by[kd]), min(n, len(by[kd]))):
            rs = sides[(task, loc, img, side)]; idx = set()
            for c in "12345":
                col = [i for i, r in enumerate(rs) if r["column"] == c]
                if not col: continue
                ch = [col[j] for j in range(1, len(col)) if rs[col[j]]["town"] != rs[col[j - 1]]["town"]]
                idx |= {col[0], col[-1]} | ({ch[0] - 1, ch[0]} if ch else set())
            idx = set(sorted(idx)[:16]); rest = [i for i in range(len(rs)) if i not in idx]; idx |= set(random.sample(rest, min(8, len(rest))))
            pid = f"{loc}_{img:04d}_{side}"
            for s in json.load(gzip.open(data / paths[task] / task / "trace.json.gz"))["strips"]:
                if f"_{img:04d}_{side}_c" in s["file"]: urls[f"crops/{s['file']}"] = s["iiif"]
            (work / f"page_{pid}.txt").write_text(f"crops folder: {work / 'crops'}\ncrop files: {pid}_c<column>_s<segment>.jpg\npage: image {img}, side {side}, {kd}\n\n"
                                                + "\n".join(json.dumps(ROW(j + 1, rs[i]), ensure_ascii=False) for j, i in enumerate(sorted(idx))) + "\n", encoding="utf-8")
def lists(name, items, per):
    for i in range(0, len(items), per): (work / f"{name}_{i // per + 1:02d}.txt").write_text("\n".join(items[i:i + per]) + "\n")
lists("empty", sorted(set(empties)), 20); lists("nocrop", [f"{f} {s}" for f, s in nocrop.items()], 20)
print(len(list(work.glob("page_*.txt"))), "pages,", len(set(empties)), "images of empty tasks,", len(nocrop), "images with a side that got no crops,", len(urls), "files to fetch")
if "--no-fetch" in a: sys.exit(0)
pause = [0.0]
def fetch(item):
    name, url = item; p = work / name
    for k in range(4):
        if p.is_file() and p.stat().st_size > 500: return True
        while time.time() < pause[0]: time.sleep(5)
        r = subprocess.run(["curl", "-s", "-A", "nd-qa/1.0", "-m", "120", "--limit-rate", "400k", "-o", str(p), "-w", "%{http_code}", url], capture_output=True, text=True)
        if r.stdout.strip() == "429": pause[0] = time.time() + 600
        elif r.stdout.strip() != "200": p.unlink(missing_ok=True); time.sleep(8 * (k + 1))
    return p.is_file() and p.stat().st_size > 500
with ThreadPoolExecutor(2) as ex: ok = list(ex.map(fetch, sorted(urls.items())))
print(sum(ok), "of", len(ok), "files here;", len(ok) - sum(ok), "failed (run again)")
