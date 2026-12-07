"""Gather LoC ALTO OCR for every finished market_local issue (cost tests #2, #3, #6).

python3 -I scripts/experiments/fetch_ocr.py [--only-missing-count]

For each issue in ~/.newspaper-queue/results/market_local (replicates "_R" share the base issue):
  1. reuses any ALTO file already cached on this machine (any */alto/<page_id>.xml);
  2. else finds the page image services in any cached _issues.json, else asks loc.gov once (JSON API, via
     scripts/loc_rate.py, 15 a minute), caching in work/cost_tests/ocr_ideas/_issues.json;
  3. fetches the missing pages' ALTO from tile.loc.gov/storage-services (loc_rate.py, 120 a minute).
Output: work/cost_tests/ocr_ideas/alto/<issue>/<page_id>.xml (not committed). Honest User-Agent (fetch_page_tiles.UA).
"""
import json, os, shutil, subprocess, sys, glob
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts", "ads"))
import fetch_page_tiles as fpt  # noqa: E402  (get() is rate-limited via loc_rate and sends the project's UA)

RES = os.path.expanduser("~/.newspaper-queue/results/market_local")
PAR = os.path.expanduser("~/.newspaper-queue/tasks/params")
OUT = os.path.join(ROOT, "work", "cost_tests", "ocr_ideas")


def main():
    os.makedirs(os.path.join(OUT, "alto"), exist_ok=True)
    found = subprocess.run("find / -path /proc -prune -o \\( -name '*.xml' -path '*/alto/*' \\) -print",
                           shell=True, capture_output=True, text=True).stdout.split()
    local = {}
    for f in found:
        if "/work/cost_tests/ocr_ideas/" not in f:
            local[os.path.basename(f)[:-4]] = f
    cache_p = os.path.join(OUT, "_issues.json")
    cache = json.load(open(cache_p)) if os.path.exists(cache_p) else {}
    for f in subprocess.run("find / -path /proc -prune -o -name _issues.json -print", shell=True,
                            capture_output=True, text=True).stdout.split():
        try:
            d = json.load(open(f))
        except Exception:
            continue
        if isinstance(d, dict):
            for k, v in d.items():
                if isinstance(v, dict) and v.get("pages") and k not in cache:
                    cache[k] = v
    json.dump(cache, open(cache_p, "w"))
    issues = sorted({d.removesuffix("_R") for d in os.listdir(RES)})
    # only the pages the tests use: pages with a prelocated region, and pages with a report in the reading
    need = {}
    for iid in issues:
        s = set()
        for d in (iid, iid + "_R"):
            try:
                s |= {r["page_seq"] for r in json.load(open(os.path.join(RES, d, "regions.json")))["regions"]}
                s |= {r["page_seq"] for r in json.load(open(os.path.join(RES, d, "issue.json")))["reports"]}
            except Exception:
                pass
        need[iid] = s
    issues = [i for i in issues if need[i]]
    stats = dict(local=0, fetched=0, missing=0, lookups=0)
    import threading, re
    from concurrent.futures import ThreadPoolExecutor
    lock = threading.Lock()

    def lookup(p):
        """loc.gov item record -> page image services (as fetch_page_tiles.resolve_issue, but thread-safe cache)."""
        key = f"{p['lccn']}/{p['pub_date']}/ed-{p.get('edition') or 1}"
        with lock:
            if key in cache:
                return cache[key].get("pages") or []
            stats["lookups"] += 1
        d = fpt.get(f"https://www.loc.gov/item/{key}/?fo=json", as_json=True)
        pages = []
        for res in (d or {}).get("resources") or []:
            for pg in res.get("files") or []:
                svc = None
                for f in pg:
                    m = re.match(r"(https://tile\.loc\.gov/image-services/iiif/[^/]+)/info\.json$", f.get("info") or "")
                    if m:
                        svc = m.group(1); break
                pages.append(svc)
        with lock:
            if pages:
                cache[key] = {"pages": pages, "n_pages": len(pages)}
                json.dump(cache, open(cache_p, "w"))
        return pages

    def one(iid):
        P = json.load(open(os.path.join(PAR, iid + ".json")))
        od = os.path.join(OUT, "alto", iid)
        os.makedirs(od, exist_ok=True)
        for p in P["pages"]:
            if int(p["page_seq"]) not in need[iid]:
                continue
            dst = os.path.join(od, p["page_id"] + ".xml")
            if os.path.exists(dst):
                continue
            if p["page_id"] in local:
                shutil.copy(local[p["page_id"]], dst); stats["local"] += 1; continue
            pages = lookup(p)
            seq = int(p["page_seq"])
            base = pages[seq - 1] if seq <= len(pages) else None
            if not base:
                stats["missing"] += 1; continue
            x = fpt.get("https://tile.loc.gov/storage-services/service/" + base.split("service:")[1].replace(":", "/") + ".xml")
            if x:
                open(dst, "wb").write(x); stats["fetched"] += 1
            else:
                stats["missing"] += 1

    # 4 threads: every request still waits for its slot in the machine-wide limiter (scripts/loc_rate.py), so the
    # published limits hold; threads only keep this script from being starved by a long shared queue.
    with ThreadPoolExecutor(4) as ex:
        for n, _ in enumerate(ex.map(one, issues)):
            if n % 10 == 0:
                print(n, len(issues), stats, flush=True)
    print("DONE", stats, flush=True)


if __name__ == "__main__":
    main()
