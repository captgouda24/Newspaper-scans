#!/usr/bin/env python3
"""Polite, resumable crawl of the Newspaper Finder (newspaperfinder.com) catalog, US, 1690-1922.

Newspaper Finder is a place-based index of digitized newspaper titles across 37 providers; it hosts
no newspapers. We collect only its catalog metadata (title, town, provider, years, link).

  python3 crawl_nf.py [OUTDIR]      # OUTDIR defaults to this file's directory

Pacing: one request per >= 21 s (robots.txt Crawl-Delay: 20), single-threaded, honest UA, backs off
on errors / 429, stops (never works around) on anything that is not the expected JSON.
Progress: OUTDIR/crawl_state.json (pages done per state); records: OUTDIR/raw/<state>.jsonl
(one JSON object per page). Re-running resumes. build_nf.py turns raw/ into the CSV.gz.

Filters are hex bitmasks over each list sorted case-insensitively (first item = highest bit):
countries (from getLocations), US states, providers (from getDataProviders). locations.json and
providers.json are snapshots of those two endpoints; refresh them if the site adds entries.
"""
import json, os, sys, time, urllib.request, urllib.error

UA = "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
API = "https://newspaperfinder.com/finder-api/catalogSearch?"
DELAY = 21.0
Y0, Y1 = 1690, 1922          # 1690 is accepted by the API (1600 is rejected with 400)
FOCUS = ["Nebraska", "Kansas", "Iowa", "Ohio", "Michigan"]

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else HERE
os.makedirs(os.path.join(OUT, "raw"), exist_ok=True)
STATE = os.path.join(OUT, "crawl_state.json")

locs = json.load(open(os.path.join(HERE, "locations.json")))["results"]
countries = sorted(locs, key=str.lower)
states = sorted([s for s in locs["United States"] if s], key=str.lower)
provs = sorted([p["data_provider"] for p in json.load(open(os.path.join(HERE, "providers.json")))["results"]], key=str.lower)

def mask(lst, sel):
    return format(int("".join("1" if x in sel else "0" for x in lst), 2), "x")

PROV = mask(provs, set(provs)); US = mask(countries, {"United States"})
order = FOCUS + [s for s in states if s not in FOCUS]

st = json.load(open(STATE)) if os.path.exists(STATE) else {}
_last = [0.0]

def get(state, page):
    q = (f"start_year={Y0}&end_year={Y1}&data_provider={PROV}&country={US}&state={mask(states, {state})}"
         f"&sort_column=title&sort_direction=asc&page={page}")
    wait = 60
    for attempt in range(8):
        d = _last[0] + DELAY - time.time()
        if d > 0: time.sleep(d)
        _last[0] = time.time()
        try:
            with urllib.request.urlopen(urllib.request.Request(API + q, headers={"User-Agent": UA, "Accept": "application/json"}), timeout=120) as r:
                body = r.read()
            try:
                j = json.loads(body)
            except ValueError:
                sys.exit(f"STOP: non-JSON reply for {state} p{page} (challenge page?): {body[:200]!r}")
            if "results" not in j:
                sys.exit(f"STOP: unexpected reply {str(j)[:200]}")
            return j
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                sys.exit(f"STOP: HTTP {e.code} for {state} p{page}; not working around it")
            ra = e.headers.get("Retry-After")
            w = int(ra) if (ra and ra.isdigit()) else wait
            print(f"HTTP {e.code} {state} p{page}; sleeping {w}s", flush=True)
        except Exception as e:  # network
            w = wait
            print(f"ERR {e!r} {state} p{page}; sleeping {w}s", flush=True)
        time.sleep(w); wait = min(wait * 2, 1800)
    sys.exit(f"STOP: giving up on {state} p{page}")

def save():
    tmp = STATE + ".tmp"; json.dump(st, open(tmp, "w"), indent=0, sort_keys=True); os.replace(tmp, STATE)

for s in order:
    e = st.setdefault(s, {"next_page": 0, "total_pages": None, "total_results": None, "done": False})
    if e["done"]: continue
    fn = os.path.join(OUT, "raw", s.replace(" ", "_") + ".jsonl")
    have = sum(1 for _ in open(fn)) if os.path.exists(fn) else 0
    if have != e["next_page"]:  # raw pages missing (e.g. a fresh checkout): redo this state from page 0
        e["next_page"] = 0
    if e["next_page"] == 0 and os.path.exists(fn): os.remove(fn)
    while True:
        j = get(s, e["next_page"])
        with open(fn, "a") as f:
            f.write(json.dumps({"state": s, "page": e["next_page"], "fetched": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "results": j["results"]}) + "\n")
        e["total_pages"], e["total_results"] = j.get("total_pages"), j.get("total_results")
        e["next_page"] += 1
        if e["next_page"] >= (e["total_pages"] or 0) or not j["results"]:
            e["done"] = True
        save()
        print(f"{s} p{e['next_page']}/{e['total_pages']} ({e['total_results']})", flush=True)
        if e["done"]: break
print("ALL DONE", flush=True)
