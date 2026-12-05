"""Gather the finished ads_transcribe pilot results, write flat CSVs and summary stats, draw the
hand-check sample, and build the self-contained review page.

    python3 scripts/ads/review/build_review.py            # fetches origin/queue-state first
    python3 scripts/ads/review/build_review.py --no-fetch
    python3 scripts/ads/review/build_review.py --resample # force a new sample draw

Reads (never writes) the queue-state branch: a task counts as finished when done/ADPnnn.json exists;
its records are results/ads_transcribe/ADPnnn/*.json. Ad metadata (paper, IIIF region) comes from
data/ads/pilot/params/ADPnnn.json on main.

Writes output/ads_pilot/: pilot_items.csv, pilot_ads.csv, pilot_rates.csv, validator_warnings.txt,
summary.md, review_sample.csv, review_sample.json, iiif_info_cache.json, review.html.

The sample is redrawn only when the set of finished tasks changes (or with --resample), so once the
pilot is complete the sample, and any answers saved in the browser, stay valid.
"""
import argparse, csv, glob, hashlib, json, math, os, random, re, subprocess, sys, tempfile, time
import urllib.error, urllib.request
from collections import Counter, defaultdict

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
OUT = os.path.join(ROOT, "output", "ads_pilot")
PARAMS = os.path.join(ROOT, "data", "ads", "pilot", "params")
REF = "origin/queue-state"
SEED = 20261207
N_SAMPLE = 100
PRICED_FACTOR = 2  # priced ads are sampled at 2x the rate of unpriced ads in the same cell
MAX_PX = 2000      # same cap as scripts/ads/fetch_crops.py
UA = {"User-Agent": "newspaper-scans-research (github.com/captgouda24/Newspaper-scans)"}

ITEM_COLS = ["task", "ad_id", "paper", "date", "ad_kind", "advertiser", "item_no", "text", "product", "brand",
             "priced", "price_text", "price_cents", "qty_for_price", "unit", "regular_price_cents", "discount_text",
             "price_high_cents", "is_range", "size_text", "branded", "item_advertiser", "item_legible"]
AD_COLS = ["task", "ad_id", "paper", "place", "region", "lccn", "date", "year", "page_seq", "ad_kind", "legible",
           "cut_off", "contains_market_table", "has_prices", "advertiser", "address_text", "town", "state",
           "branch_or_chain", "phone_text", "sale_dates_text", "n_items", "n_priced", "n_rates", "fetch_failed",
           "price_stratum", "transcriber", "zoom_used", "notes", "iiif_region_url"]
RATE_COLS = ["task", "ad_id", "paper", "date", "ad_kind", "advertiser", "rate_no", "text", "mode", "kind", "origin",
             "destination", "commodity", "rate_text", "rate_cents", "unit", "round_trip", "valid_text"]

# ad_kind groups used for stratification (14 kinds x 6 years is too many cells for 100 ads)
KIND_GROUP = {"retail_store": "retail", "services": "services", "bank_finance": "bank_finance",
              "patent_medicine": "brand_medicine_mail", "manufacturer_brand": "brand_medicine_mail",
              "mail_order": "brand_medicine_mail"}


def git(*args, binary=False):
    r = subprocess.run(["git", "-C", ROOT, *args], capture_output=True, check=True)
    return r.stdout if binary else r.stdout.decode()


def read_queue_state():
    """{task: {"done": done_json, "records": {ad_id: record}}} for finished pilot tasks."""
    names = git("ls-tree", "-r", "--name-only", REF).split("\n")
    done = sorted(m.group(1) for n in names if (m := re.fullmatch(r"done/(ADP\d{3})\.json", n)))
    want = [n for n in names if re.fullmatch(r"results/ads_transcribe/ADP\d{3}/[^/]+\.json", n)
            and n.split("/")[2] in done] + [f"done/{t}.json" for t in done]
    # one git cat-file --batch call for all blobs
    inp = "".join(f"{REF}:{n}\n" for n in want).encode()
    raw = subprocess.run(["git", "-C", ROOT, "cat-file", "--batch"], input=inp, capture_output=True, check=True).stdout
    blobs, pos = [], 0
    while pos < len(raw):
        nl = raw.index(b"\n", pos)
        size = int(raw[pos:nl].split()[2])
        blobs.append(raw[nl + 1:nl + 1 + size])
        pos = nl + 1 + size + 1
    tasks = {t: {"done": None, "records": {}} for t in done}
    for n, b in zip(want, blobs):
        d = json.loads(b)
        if n.startswith("done/"):
            tasks[n[5:11]]["done"] = d
        else:
            tasks[n.split("/")[2]]["records"][d["ad_id"]] = d
    return tasks


def load_params():
    meta = {}
    for f in sorted(glob.glob(os.path.join(PARAMS, "ADP*.json"))):
        P = json.load(open(f))
        for a in P["ads"]:
            meta[a["ad_id"]] = dict(a, task=P["task_id"])
    return meta


def run_validator(tasks):
    """Run scripts/ads/validate.py on each finished task; return {task: (n_err, n_warn, lines)}."""
    res = {}
    with tempfile.TemporaryDirectory() as tmp:
        for t, T in tasks.items():
            d = os.path.join(tmp, t)
            os.makedirs(d)
            for aid, rec in T["records"].items():
                json.dump(rec, open(os.path.join(d, aid + ".json"), "w"))
            r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "scripts", "ads", "validate.py"),
                                os.path.join(PARAMS, t + ".json"), d], capture_output=True, text=True)
            lines = r.stdout.strip().split("\n")
            errs = [x for x in lines if x.startswith("ERROR")]
            warns = [x for x in lines if x.startswith("WARN")]
            res[t] = (len(errs), len(warns), [f"{t} {x}" for x in lines[1:]])
    return res


def fmt(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def write_csv(path, cols, rows):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in rows:
            w.writerow([fmt(r.get(c)) for c in cols])


def flatten(tasks, meta):
    ads, items, rates = [], [], []
    for t in sorted(tasks):
        for aid in sorted(tasks[t]["records"]):
            d, m = tasks[t]["records"][aid], meta.get(aid, {})
            adv = d.get("advertiser") or {}
            its, rts = d.get("items") or [], d.get("rates") or []
            base = dict(task=t, ad_id=aid, paper=m.get("paper"), date=d.get("pub_date"), ad_kind=d.get("ad_kind"),
                        advertiser=adv.get("name"))
            ads.append(dict(base, place=m.get("place"), region=m.get("region"), lccn=d.get("lccn"),
                            year=(d.get("pub_date") or "")[:4], page_seq=d.get("page_seq"), legible=d.get("legible"),
                            cut_off=d.get("cut_off"), contains_market_table=d.get("contains_market_table"),
                            has_prices=d.get("has_prices"), address_text=adv.get("address_text"), town=adv.get("town"),
                            state=adv.get("state"), branch_or_chain=adv.get("branch_or_chain"),
                            phone_text=adv.get("phone_text"), sale_dates_text=d.get("sale_dates_text"),
                            n_items=len(its), n_priced=sum(bool(i.get("priced")) for i in its), n_rates=len(rts),
                            fetch_failed=d.get("legible") == "no" and "fetch failed" in (d.get("notes") or "").lower(),
                            price_stratum=m.get("price_stratum"), transcriber=(d.get("transcriber") or {}).get("who"),
                            zoom_used=(d.get("transcriber") or {}).get("zoom_used"), notes=d.get("notes"),
                            iiif_region_url=m.get("iiif_region_url")))
            for j, it in enumerate(its):
                items.append(dict(base, item_no=j + 1, **{k: it.get(k) for k in
                             ("text", "product", "brand", "priced", "price_text", "price_cents", "qty_for_price", "unit",
                              "regular_price_cents", "discount_text", "price_high_cents", "is_range", "size_text",
                              "branded")}, item_advertiser=it.get("advertiser"), item_legible=it.get("legible")))
            for j, rt in enumerate(rts):
                rates.append(dict(base, rate_no=j + 1, **{k: rt.get(k) for k in RATE_COLS[7:]}))
    return ads, items, rates


def summary_md(tasks, ads, items, rates, val, n_params_tasks):
    L = []
    pct = lambda a, b: f"{100 * a / b:.0f}%" if b else "-"
    n_priced_items = sum(bool(i["priced"]) for i in items)
    n_priced_ads = sum(bool(a["has_prices"]) for a in ads)
    L.append("# ads_transcribe pilot: summary\n")
    L.append(f"Generated by `scripts/ads/review/build_review.py` from `{REF}` "
             f"({time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}).\n")
    missing = [f"ADP{i:03d}" for i in range(1, n_params_tasks + 1) if f"ADP{i:03d}" not in tasks]
    L.append(f"- Finished tasks: {len(tasks)} of {n_params_tasks}" + (f" (not yet: {', '.join(missing)})" if missing else ""))
    L.append(f"- Ads: {len(ads)} (fetch failed: {sum(a['fetch_failed'] for a in ads)}; "
             f"legible yes/partly/no: {sum(a['legible'] == 'yes' for a in ads)}/"
             f"{sum(a['legible'] == 'partly' for a in ads)}/{sum(a['legible'] == 'no' for a in ads)}; "
             f"cut off: {sum(bool(a['cut_off']) for a in ads)})")
    L.append(f"- Ads with at least one priced item: {n_priced_ads} ({pct(n_priced_ads, len(ads))})")
    L.append(f"- Items: {len(items)}; priced: {n_priced_items} ({pct(n_priced_items, len(items))}); "
             f"with a discount: {sum(bool(i['discount_text']) for i in items)}; branded: {sum(bool(i['branded']) for i in items)}")
    L.append(f"- Transport rates: {len(rates)} in {sum(a['n_rates'] > 0 for a in ads)} ads "
             f"(freight {sum(r['kind'] == 'freight' for r in rates)}, express {sum(r['kind'] == 'express' for r in rates)}, "
             f"passenger {sum(r['kind'] == 'passenger' for r in rates)})")
    L.append(f"- Ads with a market table: {sum(bool(a['contains_market_table']) for a in ads)}")
    L.append(f"- Validator (`scripts/ads/validate.py`): {sum(v[0] for v in val.values())} errors, "
             f"{sum(v[1] for v in val.values())} warnings (listed in `validator_warnings.txt`)\n")

    def table(key, title):
        g = defaultdict(list)
        for a in ads:
            g[a[key]].append(a)
        ic = Counter(i["ad_id"] for i in items)
        pc = Counter(i["ad_id"] for i in items if i["priced"])
        L.append(f"## By {title}\n")
        L.append(f"| {title} | Ads | Priced ads | Share priced | Items | Priced items | Items per ad |")
        L.append("|---|---:|---:|---:|---:|---:|---:|")
        order = sorted(g, key=lambda k: (-len(g[k]), str(k))) if key == "ad_kind" else sorted(g)
        for k in order:
            A = g[k]
            ni, npi = sum(ic[a["ad_id"]] for a in A), sum(pc[a["ad_id"]] for a in A)
            npa = sum(bool(a["has_prices"]) for a in A)
            L.append(f"| {k} | {len(A)} | {npa} | {pct(npa, len(A))} | {ni} | {npi} | {ni / len(A):.1f} |")
        L.append("")

    table("ad_kind", "ad_kind")
    table("year", "year")
    L.append("## By task\n")
    L.append("| Task | Transcriber | Ads | Items | Priced items | Rates | Validator errors | Validator warnings |")
    L.append("|---|---|---:|---:|---:|---:|---:|---:|")
    for t in sorted(tasks):
        A = [a for a in ads if a["task"] == t]
        I = [i for i in items if i["task"] == t]
        L.append(f"| {t} | {(tasks[t]['done'] or {}).get('who', '')} | {len(A)} | {len(I)} | "
                 f"{sum(bool(i['priced']) for i in I)} | {sum(r['task'] == t for r in rates)} | {val[t][0]} | {val[t][1]} |")
    L.append("")
    return "\n".join(L)


# ---------------------------------------------------------------- sample

def draw_sample(ads):
    """Stratified sample. Certainty stratum: every ad with transport rates. Other ads: priced ads in cells of
    year x kind group, unpriced ads in cells of year; simple random sampling within each cell; priced cells
    sampled at PRICED_FACTOR times the rate of unpriced cells; at least one ad from every cell, so every ad has a
    known positive inclusion probability (weight = N/n of its cell). Ads whose crop could not be fetched are out
    of the frame (there is no image to check them against)."""
    rng = random.Random(SEED)
    frame = [a for a in ads if not a["fetch_failed"]]
    cert = sorted([a for a in frame if a["n_rates"] > 0], key=lambda a: a["ad_id"])
    rest = [a for a in frame if a["n_rates"] == 0]
    cells = defaultdict(list)
    for a in rest:
        p = bool(a["has_prices"])
        cells[(a["year"], KIND_GROUP.get(a["ad_kind"], "other") if p else "all", p)].append(a)
    k = N_SAMPLE - len(cert)
    f = {c: PRICED_FACTOR if c[2] else 1 for c in cells}
    # base rate r so that sum over cells of clip(f*r*N, 1, N) = k
    lo, hi = 0.0, 1.0
    for _ in range(100):
        r = (lo + hi) / 2
        tot = sum(min(len(v), max(1, f[c] * r * len(v))) for c, v in cells.items())
        lo, hi = (r, hi) if tot < k else (lo, r)
    ideal = {c: min(len(v), max(1, f[c] * r * len(v))) for c, v in cells.items()}
    n = {c: math.floor(x) for c, x in ideal.items()}
    while sum(n.values()) < k:  # largest remainder, random tie-break
        c = max((c for c in cells if n[c] < len(cells[c])), key=lambda c: (ideal[c] - n[c], rng.random()))
        n[c] += 1
    out = [dict(a, stratum="rates_certainty", stratum_N=len(cert), stratum_n=len(cert), weight=1.0) for a in cert]
    for c in sorted(cells):
        v = sorted(cells[c], key=lambda a: a["ad_id"])
        pick = rng.sample(v, n[c]) if n[c] else []
        name = f"{c[0]}|{c[1]}|{'priced' if c[2] else 'unpriced'}"
        out += [dict(a, stratum=name, stratum_N=len(v), stratum_n=n[c], weight=len(v) / n[c]) for a in pick]
    rng.shuffle(out)  # review order: mixed, so fatigue doesn't fall on one stratum
    for i, a in enumerate(out):
        a["review_no"] = i + 1
    return out, cells, n


# ---------------------------------------------------------------- IIIF

def http_json(url, tries=3):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if 400 <= e.code < 500 and e.code not in (408, 429):
                return None
            time.sleep(5 * 2 ** k)
        except Exception:
            time.sleep(5 * 2 ** k)
    return None


def page_info(svc, cache):
    """(svc_used, width, height). Tries later _verNN batch ids if the original 404s (as fetch_crops.py does)."""
    if svc in cache:
        return cache[svc]
    cands = [svc]
    m = re.search(r"(batch_[a-z0-9_]+?_ver)(\d\d)", svc)
    if m:
        cands += [svc.replace(m.group(0), f"{m.group(1)}{v:02d}") for v in range(int(m.group(2)) + 1, int(m.group(2)) + 4)]
    res = None
    for s in cands:
        d = http_json(s + "/info.json")
        time.sleep(1.0)  # at most ~1 request per second to tile.loc.gov
        if d:
            res = [s, d["width"], d["height"]]
            break
    cache[svc] = res
    return res


def image_urls(region_url, cache):
    """Display URL (native size, or capped at MAX_PX on the long side; never upscaled), native-size URL, and
    the native pixel size of the crop."""
    m = re.match(r"(.*)/pct:([\d.]+),([\d.]+),([\d.]+),([\d.]+)/[^/]+/0/default\.jpg$", region_url)
    svc, x, y, w, h = m.group(1), *map(float, m.groups()[1:])
    reg = f"pct:{x:.4f},{y:.4f},{w:.4f},{h:.4f}"
    inf = page_info(svc, cache)
    if not inf:
        return dict(img=f"{svc}/{reg}/!{MAX_PX},{MAX_PX}/0/default.jpg", img_full=f"{svc}/{reg}/full/0/default.jpg",
                    native_w=None, native_h=None, info_ok=False)
    s, W, H = inf
    nw, nh = round(W * w / 100), round(H * h / 100)
    size = f"!{MAX_PX},{MAX_PX}" if max(nw, nh) > MAX_PX else "full"
    return dict(img=f"{s}/{reg}/{size}/0/default.jpg", img_full=f"{s}/{reg}/full/0/default.jpg",
                native_w=nw, native_h=nh, info_ok=True)


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-fetch", action="store_true")
    ap.add_argument("--resample", action="store_true")
    args = ap.parse_args()
    if not args.no_fetch:
        subprocess.run(["git", "-C", ROOT, "fetch", "-q", "origin", "+queue-state:refs/remotes/origin/queue-state"],
                       check=True)
    os.makedirs(OUT, exist_ok=True)
    meta = load_params()
    n_params_tasks = len(glob.glob(os.path.join(PARAMS, "ADP*.json")))
    tasks = read_queue_state()
    ads, items, rates = flatten(tasks, meta)
    val = run_validator(tasks)
    write_csv(os.path.join(OUT, "pilot_items.csv"), ITEM_COLS, items)
    write_csv(os.path.join(OUT, "pilot_ads.csv"), AD_COLS, ads)
    write_csv(os.path.join(OUT, "pilot_rates.csv"), RATE_COLS, rates)
    with open(os.path.join(OUT, "validator_warnings.txt"), "w") as f:
        for t in sorted(val):
            f.write("\n".join(val[t][2]) + ("\n" if val[t][2] else ""))
    open(os.path.join(OUT, "summary.md"), "w").write(summary_md(tasks, ads, items, rates, val, n_params_tasks))

    # sample: redraw only if the finished-task set changed
    sj = os.path.join(OUT, "review_sample.json")
    old = json.load(open(sj)) if os.path.exists(sj) else None
    task_set = sorted(tasks)
    if old and old["tasks"] == task_set and not args.resample:
        ids = [s["ad_id"] for s in old["sample"]]
        byid = {a["ad_id"]: a for a in ads}
        sample = [dict(byid[s["ad_id"]], **{k: s[k] for k in ("review_no", "stratum", "stratum_N", "stratum_n", "weight")})
                  for s in old["sample"]]
        sample_id = old["sample_id"]
        print(f"kept existing sample {sample_id} ({len(ids)} ads)")
    else:
        sample, cells, n = draw_sample(ads)
        sample_id = hashlib.sha1(",".join(sorted(a["ad_id"] for a in sample)).encode()).hexdigest()[:10]
        print(f"drew new sample {sample_id} from {len(task_set)} tasks")
    json.dump({"sample_id": sample_id, "seed": SEED, "tasks": task_set,
               "design": draw_sample.__doc__.split("\n")[0] + " See README.md.",
               "sample": [{k: a[k] for k in ("review_no", "ad_id", "task", "stratum", "stratum_N", "stratum_n", "weight")}
                          for a in sorted(sample, key=lambda a: a["review_no"])]},
              open(sj, "w"), indent=1)

    cache_path = os.path.join(OUT, "iiif_info_cache.json")
    cache = json.load(open(cache_path)) if os.path.exists(cache_path) else {}
    recs = {a["ad_id"]: tasks[a["task"]]["records"][a["ad_id"]] for a in sample}
    page_ads = []
    for a in sorted(sample, key=lambda a: a["review_no"]):
        u = image_urls(a["iiif_region_url"], cache)
        json.dump(cache, open(cache_path, "w"), indent=0, sort_keys=True)
        r = recs[a["ad_id"]]
        page_ads.append(dict(review_no=a["review_no"], ad_id=a["ad_id"], task=a["task"], paper=a["paper"],
                             place=a["place"], date=a["date"], stratum=a["stratum"], weight=round(a["weight"], 3),
                             loc_page=meta[a["ad_id"]].get("page_url"), **u, record=r))
    write_csv(os.path.join(OUT, "review_sample.csv"),
              ["review_no", "ad_id", "task", "paper", "date", "year", "ad_kind", "has_prices", "n_items", "n_priced",
               "n_rates", "stratum", "stratum_N", "stratum_n", "weight", "img", "img_full", "native_w", "native_h"],
              [dict(a, **{k: p[k] for k in ("img", "img_full", "native_w", "native_h")})
               for a, p in zip(sorted(sample, key=lambda a: a["review_no"]), page_ads)])

    tpl = open(os.path.join(os.path.dirname(__file__), "review_template.html")).read()
    data = json.dumps({"sample_id": sample_id, "generated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()),
                       "ads": page_ads}, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    open(os.path.join(OUT, "review.html"), "w").write(tpl.replace("/*__DATA__*/null", data))

    S = Counter(a["stratum"].split("|")[0] if "|" in a["stratum"] else a["stratum"] for a in sample)
    print(f"tasks {len(tasks)}/{n_params_tasks}; ads {len(ads)}; items {len(items)} "
          f"(priced {sum(bool(i['priced']) for i in items)}); rates {len(rates)} in {sum(a['n_rates'] > 0 for a in ads)} ads")
    print(f"validator: {sum(v[0] for v in val.values())} errors, {sum(v[1] for v in val.values())} warnings")
    print(f"sample: {len(sample)} ads; priced {sum(bool(a['has_prices']) for a in sample)}; by year/certainty {dict(S)}")
    print(f"sample by kind: {dict(Counter(a['ad_kind'] for a in sample))}")
    print(f"images without info.json (capped URL used): {sum(not p['info_ok'] for p in page_ads)}")


if __name__ == "__main__":
    main()
