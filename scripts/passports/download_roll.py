"""Politely download all frames of one NARA M1490 roll to a local scratch dir, resumable.

One request at a time, >= 1.5 s between request starts, generic User-Agent, retries with backoff.
A missing frame is served as an HTML page with status 200, so we check Content-Type.
Stops (exit 3) after repeated 403/429.  Writes <outdir>/manifest.jsonl (frame, status, bytes, seconds).
usage: python3 download_roll.py ROLL NFRAMES OUTDIR [FIRST]
"""
import json, os, sys, time, urllib.request, urllib.error

URL = "https://catalog.archives.gov/medialz/dc-metro/rg-064/301671960/M1490/M1490-{r:04d}/M1490-{r:04d}-{f:04d}.jpg"
UA = {"User-Agent": "research-pilot (historical records study)"}
GAP = 1.6

roll, n, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
first = int(sys.argv[4]) if len(sys.argv) > 4 else 1
os.makedirs(out, exist_ok=True)
man = os.path.join(out, "manifest.jsonl")
done = set()
if os.path.exists(man):
    for line in open(man):
        d = json.loads(line)
        if d["status"] in ("ok", "missing"):
            done.add(d["frame"])
last = 0.0
blocked = 0
with open(man, "a") as mf:
    for f in range(first, n + 1):
        if f in done:
            continue
        for attempt in range(6):
            wait = GAP - (time.time() - last)
            if wait > 0:
                time.sleep(wait)
            last = time.time()
            t0 = time.time()
            rec = {"frame": f, "url": URL.format(r=roll, f=f)}
            try:
                with urllib.request.urlopen(urllib.request.Request(rec["url"], headers=UA), timeout=120) as r:
                    ctype = r.headers.get("Content-Type", "")
                    data = r.read()
                if not ctype.startswith("image"):
                    rec.update(status="missing", bytes=len(data))
                else:
                    path = os.path.join(out, f"M1490-{roll:04d}-{f:04d}.jpg")
                    with open(path + ".part", "wb") as fh:
                        fh.write(data)
                    os.replace(path + ".part", path)
                    rec.update(status="ok", bytes=len(data))
                blocked = 0
                rec["seconds"] = round(time.time() - t0, 3)
                break
            except urllib.error.HTTPError as e:
                rec.update(status=f"http{e.code}", seconds=round(time.time() - t0, 3))
                if e.code in (403, 429):
                    blocked += 1
                    if blocked >= 5:
                        mf.write(json.dumps(rec) + "\n"); mf.flush()
                        print("BLOCKED: repeated 403/429, stopping", flush=True)
                        sys.exit(3)
                if e.code == 404:
                    rec["status"] = "missing"; break
            except Exception as e:
                rec.update(status="error", err=repr(e)[:150], seconds=round(time.time() - t0, 3))
            time.sleep(min(60, 2 ** attempt * 3))
        mf.write(json.dumps(rec) + "\n"); mf.flush()
print("DONE", roll, flush=True)
