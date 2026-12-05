"""Fetch Chronicling America digitized-coverage counts per title from the loc.gov search API facets.

Why not the calendar endpoint: the loc.gov collection search, restricted to one title
(fa=number_lccn:X) and a display level (dl=issue or dl=page), returns a `dates` facet that
breaks a <=10-year range into per-year counts (and a longer range into 5-year buckets).
That gives issues AND pages per title-year in ~1-2 s per request, far fewer requests than
one calendar call per title-year. Validated against the calendar endpoint in
scripts/03_validate_calendar.py.

Modes
  screen  : one request per title (dates=1895/1930, dl=issue) -> 5-year bucket issue counts
            -> data/raw/ca_title_5yr_issues.csv  (lccn, bucket_start, n_issues)
  yearly  : for lccns in a file, per-decade dl=issue requests (per-year counts) and one dl=page
            request per title (5-year buckets)
            -> data/raw/ca_title_year_issues.csv (lccn, year, n_issues, n_pages_est, pages_per_issue_5yr)
State-level queries (fa=location_state:X) were tried and time out (HTTP 503 after 45 s), so
state totals are aggregated from title-level counts instead.
Checkpoints are JSONL in data/raw/_ckpt/ so a restart resumes.
"""
import sys, json, time, threading, os, csv, random
from concurrent.futures import ThreadPoolExecutor
import requests

BASE = "https://www.loc.gov/collections/chronicling-america/"
CK = "data/raw/_ckpt"; os.makedirs(CK, exist_ok=True)
lock = threading.Lock()
RATE = float(os.environ.get("RATE", "2.0"))   # max requests/second overall
_last = [0.0]
S = requests.Session(); S.headers["User-Agent"] = "research-coverage-survey/0.1"

def throttle():
    with lock:
        now = time.time(); wait = _last[0] + 1.0 / RATE - now
        if wait > 0: time.sleep(wait)
        _last[0] = time.time()

def dates_facet(lccn, d1, d2, dl, field="number_lccn"):
    from urllib.parse import quote_plus
    url = f"{BASE}?dl={dl}&dates={d1}/{d2}&fa={field}:{quote_plus(lccn)}&fo=json&c=1&at=facets,pagination"
    for k in range(30):
        throttle()
        try:
            t1 = time.time(); r = S.get(url, timeout=(10, 30))
            if os.environ.get("TIMING"): print(f"{r.status_code} {time.time()-t1:.1f}s", file=sys.stderr, flush=True)
            if r.status_code == 429 or r.status_code >= 500:
                raise RuntimeError(f"HTTP {r.status_code}")
            if r.status_code == 404:
                return None
            d = r.json()
            out = {}
            for f in d.get("facets", []):
                if f["type"] == "dates":
                    for x in f["filters"]:
                        out[x["title"]] = x["count"]
            if not d.get("facets"):  # no results at all
                out["_total"] = 0
            else:
                out["_total"] = d["pagination"]["total"]
            return out
        except Exception as e:
            # loc.gov blocks an IP for a while after repeated 429s: back off hard on 429
            sl = (min(900, 120 * 2 ** min(k, 3)) if "429" in str(e) else min(120, 3 * 2 ** k)) + random.random() * 3
            print(f"retry {lccn} {d1}-{d2} {dl}: {e}; sleep {sl:.0f}", file=sys.stderr, flush=True)
            time.sleep(sl)
    raise RuntimeError(f"failed {url}")

def load_done(path):
    done = {}
    if os.path.exists(path):
        for line in open(path):
            try: j = json.loads(line); done[j["key"]] = j
            except Exception: pass
    return done

def run(tasks, fn, ckpath, workers=int(os.environ.get("WORKERS", "3"))):
    done = load_done(ckpath)
    todo = [t for t in tasks if t[0] not in done]
    print(f"{len(done)} done, {len(todo)} todo", file=sys.stderr, flush=True)
    f = open(ckpath, "a"); t0 = time.time(); n = [0]
    def work(t):
        key, args = t
        try:
            res = fn(*args)
        except Exception as e:
            print("GAVE UP", key, e, file=sys.stderr, flush=True); return
        with lock:
            f.write(json.dumps({"key": key, "res": res}) + "\n"); f.flush()
            n[0] += 1
            if n[0] % 100 == 0:
                el = time.time() - t0
                print(f"{n[0]}/{len(todo)} {el/60:.1f} min, eta {(len(todo)-n[0])*el/n[0]/60:.1f} min", file=sys.stderr, flush=True)
    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(work, todo))
    f.close()
    return load_done(ckpath)

def titles_in_window():
    import pandas as pd
    d = pd.read_csv("data/raw/ca_titles.csv", dtype={"lccn": str})
    fy = pd.to_datetime(d.first_issue, errors="coerce").dt.year
    ly = pd.to_datetime(d.last_issue, errors="coerce").dt.year
    d = d[(fy <= 1930) & (ly >= 1895)].copy()
    if os.environ.get("ALL_TITLES"):
        return d.lccn.tolist()
    # Titles with < 26 digitized issues in total can never reach 26 issues in a year: skip them
    # (rate limit on the search API is ~20-30 requests/min). Fetch 1900-1925 overlappers first.
    d = d[d.issue_count >= 26]
    d["pri"] = ~((pd.to_datetime(d.first_issue, errors="coerce").dt.year <= 1925) &
                 (pd.to_datetime(d.last_issue, errors="coerce").dt.year >= 1900))
    return d.sort_values("pri", kind="stable").lccn.tolist()

def titles_in_window_all():
    os.environ["ALL_TITLES"] = "1"; x = titles_in_window(); del os.environ["ALL_TITLES"]; return x

def screen():
    lccns = titles_in_window()
    if os.environ.get("NOFETCH"):  # just write the CSV from whatever the checkpoint holds
        done = load_done(f"{CK}/screen.jsonl"); lccns = titles_in_window_all()
    else:
        done = run([(l, (l, 1895, 1930, "issue")) for l in lccns], dates_facet, f"{CK}/screen.jsonl")
    rows = []
    for l in lccns:
        if l not in done: continue
        res = done[l]["res"] or {}
        for k, v in res.items():
            if " to " in k:
                rows.append((l, int(k[:4]), v))
            elif k == "_total":
                rows.append((l, "total_1895_1930", v))
    with open("data/raw/ca_title_5yr_issues.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["lccn", "bucket_start", "n_issues"]); w.writerows(sorted(rows, key=lambda r: (r[0], str(r[1]))))
    print("wrote", len(rows), file=sys.stderr)

DECADES = [(1895, 1899), (1900, 1909), (1910, 1919), (1920, 1929), (1930, 1930)]

def yearly(lccn_file):
    """Per-year issue counts (one dl=issue request per decade with issues) plus one dl=page request
    per title over 1895/1930 (5-year buckets). Pages per title-year are estimated as
    n_issues(year) * pages/issue of the 5-year bucket containing the year."""
    lccns = [x.strip() for x in open(lccn_file) if x.strip()]
    scr = load_done(f"{CK}/screen.jsonl")
    import pandas as pd
    md = pd.read_csv("data/raw/ca_titles.csv", dtype={"lccn": str}).drop_duplicates("lccn").set_index("lccn")
    fy = pd.to_datetime(md.first_issue, errors="coerce").dt.year.fillna(1895)
    ly = pd.to_datetime(md.last_issue, errors="coerce").dt.year.fillna(1930)
    tasks = []
    for l in lccns:
        res = (scr.get(l) or {}).get("res") or {}
        buckets = {int(k[:4]): v for k, v in res.items() if " to " in k}
        for a, b in DECADES:
            if scr.get(l) and not any(v > 0 and a <= s + 4 and s <= b for s, v in buckets.items()):
                continue
            if l in md.index and (fy[l] > b or ly[l] < a):
                continue
            tasks.append((f"{l}|{a}|issue", (l, a, b, "issue")))
    if os.environ.get("PAGES_FOR"):  # page requests only for titles listed in this file
        plist = [x.strip() for x in open(os.environ["PAGES_FOR"]) if x.strip()]
    else:
        plist = lccns
    for l in plist:
        tasks.append((f"{l}|1895|page5", (l, 1895, 1930, "page")))
    done = load_done(f"{CK}/yearly.jsonl") if os.environ.get("NOFETCH") else run(tasks, dates_facet, f"{CK}/yearly.jsonl")
    iss, ppi, pages5 = {}, {}, {}
    for key, j in done.items():
        l, a, dl = key.split("|"); a = int(a)
        res = j["res"] or {}
        if dl == "page5":
            pages5[l] = res
            continue
        for k, v in res.items():
            if len(k) == 4 and k.isdigit():
                iss[(l, int(k))] = v
            elif k == f"{a}/{a}":  # single-year query -> total
                iss[(l, a)] = v
    # pages per issue by 5-year bucket = bucket pages / bucket issues (issues summed from the per-year counts)
    ib = {}
    for (l, y), v in iss.items():
        ib[(l, y - (y - 1895) % 5)] = ib.get((l, y - (y - 1895) % 5), 0) + v
    for l, res in pages5.items():
        for k, v in res.items():
            if " to " in k and ib.get((l, int(k[:4]))):
                ppi[(l, int(k[:4]))] = (v, v / ib[(l, int(k[:4]))])
    with open("data/raw/ca_title_year_issues.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["lccn", "year", "n_issues", "n_pages_est", "pages_per_issue_5yr"])
        for (l, y), v in sorted(iss.items()):
            if v == 0: continue
            r = ppi.get((l, y - (y - 1895) % 5), (0, 0))[1]
            w.writerow([l, y, v, round(v * r), round(r, 2)])
    print("wrote", len(iss), file=sys.stderr)

if __name__ == "__main__":
    {"screen": screen, "yearly": yearly}[sys.argv[1]](*sys.argv[2:])
