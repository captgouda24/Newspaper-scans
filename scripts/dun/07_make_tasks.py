#!/usr/bin/env python3
"""Build the dun_refbook_pages task list from the per-item state maps (data/dun/state_map/*.csv).
One task = 2 consecutive LoC images of one annual edition (1900-1924), US states only (Canadian pages skipped).
Writes data/dun/tasks_dun_refbook_pages.csv in queue format: task_id,type,status,priority,est_minutes,params
Priority: 1 = pilot (Jan 1910 Iowa); 2 = IL/IN/IA/OH in benchmark years (1900,1905,1910,1915,1920,1924);
3 = IL/IN/IA/OH other years; 4 = other states, benchmark years; 5 = other states, other years.
Replicates (agreement checks): every 10th priority-1 task and every 30th other task gets a duplicate with replicate_of set."""
import csv, json, re
from pathlib import Path
R = Path(__file__).resolve().parents[2]
CAN = {"ALBERTA","BRITISH COLUMBIA","MANITOBA","NEW BRUNSWICK","NEWFOUNDLAND","NOVA SCOTIA","ONTARIO","PRINCE EDWARD ISLAND","QUEBEC","SASKATCHEWAN","YUKON","CANADA"}
PILOT = {"ILLINOIS","INDIANA","IOWA","OHIO"}; BENCH = {1900, 1905, 1910, 1915, 1920, 1924}
inv = {r["id"].rstrip("/").split("/")[-1].replace("stbdandb.", ""): r for r in csv.DictReader(open(R / "data/dun/loc_refbook_items.csv"))}
items = [l.split(",") for l in open(R / "data/dun/annual_items.txt").read().split()]
MON = {"January": "01", "March": "03", "July": "07", "September": "09"}
ORDER = ["ALABAMA","ALASKA","ARIZONA","ARKANSAS","CALIFORNIA","COLORADO","CONNECTICUT","DELAWARE","DISTRICT OF COLUMBIA","FLORIDA","GEORGIA","HAWAII","IDAHO","ILLINOIS","INDIAN TERRITORY","INDIANA","IOWA","KANSAS","KENTUCKY","LOUISIANA","MAINE","MARYLAND","MASSACHUSETTS","MICHIGAN","MINNESOTA","MISSISSIPPI","MISSOURI","MONTANA","NEBRASKA","NEVADA","NEW HAMPSHIRE","NEW JERSEY","NEW MEXICO","NEW YORK","NORTH CAROLINA","NORTH DAKOTA","OHIO","OKLAHOMA","OREGON","PENNSYLVANIA","PORTO RICO","RHODE ISLAND","SOUTH CAROLINA","SOUTH DAKOTA","TENNESSEE","TEXAS","UTAH","VERMONT","VIRGINIA","WASHINGTON","WEST VIRGINIA","WISCONSIN","WYOMING","CANADA","ALBERTA","BRITISH COLUMBIA","MANITOBA","NEW BRUNSWICK","NEWFOUNDLAND","NOVA SCOTIA","ONTARIO","PRINCE EDWARD ISLAND","QUEBEC","SASKATCHEWAN","YUKON"]
IDX = {s: i for i, s in enumerate(ORDER)}
def wt(s, m):
    if m == "head": return 3.0
    return 0.3 if s in ("NEW YORK", "WASHINGTON") else 1.0
def lnds(samp):
    """samp: [(image, state, method)] -> heaviest subsequence whose state index never decreases (states run alphabetically)."""
    n = len(samp); best = [0.0] * n; prev = [-1] * n
    for j in range(n):
        best[j] = wt(samp[j][1], samp[j][2])
        for i in range(j):
            if IDX[samp[i][1]] <= IDX[samp[j][1]] and best[i] + wt(samp[j][1], samp[j][2]) > best[j]:
                best[j] = best[i] + wt(samp[j][1], samp[j][2]); prev[j] = i
    if not n: return [], 0
    j = max(range(n), key=lambda k: best[k]); out = []
    tot = best[j]
    while j >= 0: out.append(samp[j]); j = prev[j]
    return out[::-1], tot
def target(ident):
    """(edition_date, which half of a combined item belongs to it: None/'first'/'second')"""
    t = inv[ident]["title"].split(": ", 1)[1]
    m = re.match(r"([A-Za-z]+)\s*/\s*([A-Za-z]+),\s*(\d{4})(?:\s*/\s*(\d{4}))?", t)
    if m:  # combined, e.g. September/January, 1921/1922 -> annual edition is the January one
        m1, m2, y1, y2 = m.groups(); y2 = y2 or y1
        if m2 == "January": return f"{y2}-01", "second"
        if m1 == "January": return f"{y1}-01", "first"
        return None, None
    m = re.match(r"([A-Za-z]+)\s*,\s*(\d{4})", t)
    return f"{m.group(2)}-{MON[m.group(1)]}", None
SETUP = "git fetch -q origin claude/dun && git checkout origin/claude/dun -- scripts/dun data/dun/keys_ratings.csv data/dun/key_ratings_1910.csv work/types/dun_refbook_pages.md"
rows = []; tid = 0; reps = []
order = sorted(items, key=lambda x: (target(x[0])[0], x[0]))
for ident, n in order:
    n = int(n); ed, half = target(ident)
    f = R / "data/dun/state_map" / f"{ident}.csv"
    if not f.exists() or not ed: continue
    raw = [(int(r["image"]), r["state"], r["method"]) for r in csv.DictReader(open(f)) if r["state"] in IDX]
    if not raw: continue
    if half:   # combined item: choose the cut that makes both halves most alphabetical
        best = None
        for c in range(3, len(raw) - 3):
            sc = lnds(raw[:c])[1] + lnds(raw[c:])[1]
            if best is None or sc > best[0]: best = (sc, c)
        c = best[1]; raw = raw[:c] if half == "first" else raw[c:]
    samp = [(i, s) for i, s, m in lnds(raw)[0]]
    if not samp: continue
    lo_m = 0 if half == "second" else 3; hi_m = 0 if half == "first" else 3
    span_lo, span_hi = max(1, raw[0][0] - (3 if half != "second" else 0)), min(n, raw[-1][0] + (3 if half != "first" else 0))
    lo, hi = span_lo - (1 - span_lo % 2), span_hi   # pairs always start on odd image numbers -> stable task ids
    lo = max(1, lo)
    def state_at(i):
        return min(samp, key=lambda x: abs(x[0] - i))[1]
    i = lo
    while i <= hi:
        imgs = [i] + ([i + 1] if i + 1 <= hi else [])
        sts = sorted({state_at(j) for j in imgs})
        i += 2
        if all(s in CAN for s in sts): continue
        sts = [s for s in sts if s not in CAN]
        year = int(ed[:4]); pil = any(s in PILOT for s in sts)
        if ed == "1910-01" and "IOWA" in sts: pr = 1
        elif pil and year in BENCH: pr = 2
        elif pil: pr = 3
        elif year in BENCH: pr = 4
        else: pr = 5
        tid = f"D{ident}_{imgs[0]:04d}"
        p = {"loc_id": ident, "images": imgs, "edition_date": ed, "state_hint": "/".join(sts), "replicate_of": None, "setup": SETUP}
        rows.append(dict(task_id=tid, type="dun_refbook_pages", status="ready", priority=pr, est_minutes=120, params=json.dumps(p, ensure_ascii=False)))
import zlib
for r in list(rows):
    every = 10 if r["priority"] == 1 else 30
    if zlib.crc32(r["task_id"].encode()) % every == 0:
        p = json.loads(r["params"]); p["replicate_of"] = r["task_id"]
        reps.append(dict(task_id=r["task_id"] + "R", type=r["type"], status="ready", priority=r["priority"], est_minutes=120, params=json.dumps(p, ensure_ascii=False)))
allr = rows + reps
with open(R / "data/dun/tasks_dun_refbook_pages.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["task_id", "type", "status", "priority", "est_minutes", "params"]); w.writeheader(); w.writerows(allr)
from collections import Counter
print("tasks", len(rows), "replicates", len(reps), "by priority", sorted(Counter(r["priority"] for r in allr).items()))
