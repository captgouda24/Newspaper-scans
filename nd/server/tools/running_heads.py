#!/usr/bin/env python3
"""Read the running head of every page side that has rows in the packages, for results read before the workers read
it themselves (worker 0.6.0 reads it from its crops and stores it in the trace; this tool is for the older results).
Usage: running_heads.py <coordinator data dir> --editions 1913,1920 [--url http://127.0.0.1:8101/v1] [--model glm-ocr]
                        [--jobs 2] [--cache DIR] [--again] [--urls FILE] [--limit-rate 100k]
--urls FILE: write the bands still to read as "<file name> <url>" lines and stop. Bands fetched some other way and put
in --cache under those names are read from there, with no download.

For each page side this fetches one band from the Library of Congress image server (from 230 pixels above the top of
the text box to 390 below it, from the strip boxes kept in the task's trace, at 60% scale) and reads it the way the
worker does (scripts/smallmodel/dun_heads.py, read_band). Result: <data>/running_heads/<loc_id>.json,
{"<image 4 digits>_<L|R>": "<text as read>"}. A side already in the file is read again only when its text names neither
a state nor a city (or with --again). Only tile.loc.gov and the model endpoint are contacted.
Keep --jobs low: tile.loc.gov answered HTTP 429 for a while after about 1,400 requests at 8 at a time (2026-12-11).
After three failed downloads in a row the tool waits ten minutes."""
import csv, gzip, json, re, sqlite3, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts/smallmodel"))
import dun_heads  # noqa: E402

a = sys.argv[1:]
opt = lambda n, d=None: a[a.index(n) + 1] if n in a else d
data = Path(a[0]).expanduser(); eds = [e.strip() for e in opt("--editions", "").split(",") if e.strip()]
url = opt("--url", "http://127.0.0.1:8101/v1"); model = opt("--model", "glm-ocr"); jobs = int(opt("--jobs", 2))
cache = Path(opt("--cache", "/tmp/nd-running-heads")); cache.mkdir(parents=True, exist_ok=True); again = "--again" in a
fails = [0]; lock = threading.Lock(); rate = opt("--limit-rate", "0")   # per download, as curl takes it ("100k"); 0: no limit
out = data / "running_heads"; out.mkdir(exist_ok=True)
UA = "nd-running-heads/1.0"


def trace_path(con, task):
    r = con.execute("""SELECT sub.path FROM stretches s JOIN submissions sub ON sub.id = (SELECT MAX(id) FROM submissions WHERE stretch_id = s.id)
                       JOIN task_results tr ON tr.submission_id = sub.id WHERE tr.task_id = ? AND s.kind = 'main' AND s.status = 'done'""", (task,)).fetchone()
    return data / r[0] / task / "trace.json.gz" if r else None


def bands():
    """(loc_id, 'NNNN_S', iiif url) for every page side with rows, in the editions asked for."""
    con = sqlite3.connect(f"file:{data / 'nd.sqlite3'}?mode=ro", uri=True); todo = []
    for e in sorted((data / "submissions").glob("D*/entry.json")):
        x = json.load(open(e)); m = re.match(r"D((?:[a-z]+)(\d{4})\w+)_\d{4}$", x.get("id", ""))
        if not m or (eds and m.group(2) not in eds) or not x.get("items"): continue
        loc = m.group(1); rr = e.parent / "rows.read.csv"
        if not rr.is_file(): continue
        sides = {(int(r["image"]), r["side"]) for r in csv.DictReader(open(rr, newline="", encoding="utf-8"))}
        tp = trace_path(con, x["id"])
        if not tp or not tp.is_file(): continue
        strips = json.load(gzip.open(tp))["strips"]
        for img, side in sorted(sides):
            bx = [s["box"] for s in strips if f"_{img:04d}_{side}_c" in s["file"] and s.get("segment") == 1]
            if not bx: continue
            x0 = min(b[0] for b in bx); x1 = max(b[0] + b[2] for b in bx); top = min(b[1] for b in bx)
            reg = f"{max(0, x0 - 60)},{max(0, top - 230)},{x1 - x0 + 120},620"
            todo.append((loc, f"{img:04d}_{side}", f"https://tile.loc.gov/image-services/iiif/service:stb:stbdandb:{loc}:{img:04d}/{reg}/pct:60/0/default.jpg"))
    return todo


def read(job):
    from PIL import Image, ImageFile
    ImageFile.LOAD_TRUNCATED_IMAGES = True               # the head is at the top; a download cut short near the end still shows it
    loc, key, u = job; p = cache / f"{loc}_{key}.jpg"
    for k in range(4):
        if p.is_file() and p.stat().st_size > 500: break
        with lock:
            if fails[0] >= 3: print("three downloads failed in a row: waiting ten minutes", flush=True); time.sleep(600); fails[0] = 0
        ok = subprocess.run(["curl", "-sf", "-A", UA, "-m", "90", "--limit-rate", rate, "-o", str(p), u]).returncode == 0 and p.is_file() and p.stat().st_size > 500
        with lock: fails[0] = 0 if ok else fails[0] + 1
        if not ok: time.sleep(10 * (k + 1))
    else: return loc, key, None
    try: text = dun_heads.read_band(Image.open(p).convert("L"), model, url, None, key)
    except Exception as e: print("FAILED", key, repr(e)[:100], flush=True); return loc, key, None
    p.unlink(missing_ok=True); return loc, key, text


have = {f.stem: json.load(open(f)) for f in out.glob("*.json")}
todo = [j for j in bands() if again or j[1] not in have.get(j[0], {}) or not dun_heads.parse_head(have[j[0]][j[1]])]
if "--urls" in a:                                       # only list what is still to read: "<loc>_<key>.jpg <url>" per line
    open(opt("--urls"), "w").write("".join(f"{l}_{k}.jpg {u}\n" for l, k, u in todo)); print(f"{len(todo)} urls written"); sys.exit(0)
print(f"{len(todo)} page sides to read", flush=True); n = bad = 0; t0 = time.time()
with ThreadPoolExecutor(jobs) as ex:
    for loc, key, text in ex.map(read, todo):
        n += 1
        if text is None: bad += 1
        elif text or key not in have.get(loc, {}): have.setdefault(loc, {})[key] = text
        if n % 100 == 0 or n == len(todo):
            for l, d in have.items():
                tmp = out / f"{l}.json.part"; json.dump(d, open(tmp, "w"), indent=0, sort_keys=True, ensure_ascii=False); tmp.replace(out / f"{l}.json")
            print(f"{n} of {len(todo)} read, {bad} failed, {time.time() - t0:.0f} s", flush=True)
