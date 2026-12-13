"""UNL Nebraska Newspapers (nebnewspapers.unl.edu, Open ONI: IIIF + ALTO) -> Hugging Face: every title and month
1850-1922 that Chronicling America does not already give us, monthly sample + weekly fill, as the Advantage job.

  python3 -I scripts/nebraska/unl_scrape.py sample [--lists DIR]  # -> data/nebraska/unl/{inventory,sample}.tsv.gz
  python3 -I scripts/nebraska/unl_scrape.py plan                  # print the fetch order's tiers (nothing fetched)
  python3 -I scripts/nebraska/unl_scrape.py fetch [--hours H] [--shard-size 100] [--max-issues N]

Access basis (notes/nebraska_sources.md): open IIIF Presentation/Image API and per-page ALTO; robots.txt disallows only
/data/; public-domain pages. One client, project User-Agent, adaptive pacing (scripts/portal/unt_scrape.AdaptivePace):
>= 1 s between requests, idle after each answer at least as long as the server took (IIIF renders of a 75% JPEG take
~5 s), back-off on slow answers, 5xx and 429 (Retry-After honored); stop on 403 / persistent 429.

Scope (sample): UNL's 93 titles (newspapers.json). A title whose LCCN is on Chronicling America (data/raw/ca_titles.csv)
is CA content we read already: kept only for months in which CA has no issue of it (CA market index
work/bulk/index_markets_local.tsv.gz when present; UNL's CA titles match CA's issue counts, so this is ~2 months).
Titles not on CA: the Plattsmouth papers, Hemingford, the Czech Wahoo/Wilber/Clarkson papers (done in the pilot,
scripts/nebraska/unl_pilot.py, whose results count as done) and three UNL student papers (Lincoln; screened last).
Monthly sample = first issue (lowest edition) of every title-month 1850-1922. Weekly fill = scripts/portal/weekly.py
rules: in each open town-decade (1870-1922), one issue per town per ISO week without a monthly issue, from the town's
paper with the best hit rate, with page targeting (usual pages first).
Fetch order: A monthly issues of undecided town-decades, B open ones' monthly, W weekly fill, C empty ones' monthly;
student papers' monthly issues last; then R, every other inventory issue (open town-decades first; see rest_plan).

Per issue (as the pilot): issue manifest, every page's ALTO -> the project's region finder (+ Czech screen for the
Czech titles), page text; JPEG (IIIF pct:75) of pages with a candidate region, else of pages without OCR.
HF (captgouda24/newspaper-ads-data, public domain, credit UNL / History Nebraska):
  nebraska/unl/regions/<shard>.regions.jsonl.gz, nebraska/unl/text/<shard>.text.jsonl.gz,
  nebraska/unl/page_images/<shard>.tar (+ .manifest.jsonl.gz), nebraska/unl/done/<shard>.txt
(shard = s<YYYYmmdd-HHMMSS>_<n>; the pilot's files there are named by LCCN). Issue ids ML_<lccn>_<YYYYMMDD>e<ed>.
"""
import argparse, collections, csv, gzip, io, json, os, re, sys, tarfile, time
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "markets"))
sys.path.insert(0, os.path.join(HERE, "..", "portal"))
sys.path.insert(0, HERE)
import unt_scrape as U  # noqa: E402  (get(), AdaptivePace, Blocked)

ROOT = Path(HERE).parents[1]
REPO = U.REPO
BASE = "https://nebnewspapers.unl.edu"
D = ROOT / "data" / "nebraska" / "unl"
W = ROOT / "work" / "portal" / "unl"
HF = "nebraska/unl/"
MIN_PACE = 1.0     # owner's limit: at most 1 request/s
SLOW = 15.0        # answers slower than this raise the pace (JPEG renders take ~5 s, ALTO ~0.5 s, 2026-12-12)
Y0, Y1 = 1850, 1922
# town, county of the titles not on CA (and of CA titles with uncovered months)
TOWNS = {**{l: ("Plattsmouth", "Cass") for l in ("sn84022825", "2016270200", "2016270201", "2016270202",
                                                  "2016270204", "2016270205", "2016270206", "2016270207")},
         "sn94055309": ("Hemingford", "Box Butte"), "sn95069354": ("Wahoo", "Saunders"),
         "sn96080292": ("Wilber", "Saline"), "sn99067057": ("Clarkson", "Colfax"),
         "sn84020109": ("Brownville", "Nemaha"), "sn95069780": ("Valentine", "Cherry")}
STUDENT = {"sn96080312": "Daily Nebraskan", "sn96080313": "The Nebraskan", "sn96080314": "The Hesperian",
           "sn96080316": "Hesperian student"}
for _l in STUDENT:
    TOWNS[_l] = ("Lincoln (UNL campus)", "Lancaster")


def log(msg):
    U.log("unl", msg)


# ---------------------------------------------------------------- sample
def sample(lists_dir=None):
    ca = {r["lccn"] for r in csv.DictReader(open(ROOT / "data" / "raw" / "ca_titles.csv"))}
    idx = ROOT / "work" / "bulk" / "index_markets_local.tsv.gz"
    alt = Path(os.environ.get("MARKET_LOCAL_INDEX", str(Path.home() / ".newspaper-queue" / "tasks" / "sources" / "index_markets_local.tsv.gz")))
    idx = idx if idx.exists() else alt if alt.exists() else None
    ca_month, idx_l = set(), set()
    if idx:
        with gzip.open(idx, "rt") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                ca_month.add((r["lccn"], r["date"][:7])); idx_l.add(r["lccn"])
    coll = json.loads(U.get(f"{BASE}/newspapers.json")) if not lists_dir else \
        json.load(open(ROOT / "output" / "nebraska_sources" / "unl_newspapers_iiif_collection.json"))
    inv, why = [], collections.Counter()
    for c in coll["collections"]:
        l = c["@id"].rsplit("/", 1)[1][:-5]
        p = Path(lists_dir) / f"{l}.json" if lists_dir else None
        t = json.load(open(p)) if p and p.exists() else json.loads(U.get(c["@id"]))
        for m in t.get("manifests", []):
            mm = re.search(r"/(\d{4})-(\d\d)-(\d\d)/ed-(\d+)\.json$", m["@id"])
            if not mm or not (Y0 <= int(mm.group(1)) <= Y1):
                continue
            ym = f"{mm.group(1)}-{mm.group(2)}"
            if l in ca and (l not in idx_l or (l, ym) in ca_month or ym < "1870"):   # the index starts in 1870
                why["on CA"] += 1
                continue
            if l not in TOWNS:
                why[f"not on CA, town unknown ({l})"] += 1
                continue
            town, county = TOWNS[l]
            date = f"{ym}-{mm.group(3)}"
            inv.append(dict(issue=f"ML_{l}_{date.replace('-', '')}e{int(mm.group(4))}", lccn=l, paper=l,
                            serial=t.get("label", ""), date=date, edition=int(mm.group(4)), town=town, county=county,
                            state="Nebraska", in_ca=int(l in ca), student=int(l in STUDENT), access="public",
                            manifest=m["@id"]))
    inv.sort(key=lambda r: (r["lccn"], r["date"], r["edition"]))
    first = {}
    for r in inv:
        first.setdefault((r["lccn"], r["date"][:7]), r)
    smp = []
    for (l, ym), r in first.items():
        m = int(ym[5:])
        smp.append(dict(r, layer=1 if m == 10 else 2 if m in (1, 4, 7) else 3))
    smp.sort(key=lambda r: (r["student"], r["layer"], r["date"], r["lccn"]))
    D.mkdir(parents=True, exist_ok=True)
    for name, rows in (("inventory", inv), ("sample", smp)):
        with gzip.open(D / f"{name}.tsv.gz", "wt") as f:
            w = csv.DictWriter(f, list(rows[0]), delimiter="\t")
            w.writeheader(); w.writerows(rows)
    log(f"sample: {len(inv)} issues 1850-1922 not on CA in {len({r['lccn'] for r in inv})} titles; "
        f"{len(smp)} title-months; excluded {dict(why)}")


# ---------------------------------------------------------------- results on HF
def hf_state():
    """(results {issue: regions record}, done set, n shards): every regions file on HF (pilot + shards) and the done
    lists (issues without a usable manifest are listed there too)."""
    from huggingface_hub import HfApi, hf_hub_download
    api = HfApi()
    res, done, n = {}, set(), 0
    for sub in ("regions", "done"):
        try:
            names = [f.path for f in api.list_repo_tree(REPO, path_in_repo=HF + sub, repo_type="dataset")]
        except Exception:
            names = []
        for nm in names:
            p = hf_hub_download(REPO, nm, repo_type="dataset")
            if sub == "regions":
                with gzip.open(p, "rt") as f:
                    for line in f:
                        j = json.loads(line); res[j["issue"]] = j
            else:
                n += 1
                done |= set(Path(p).read_text().split())
    return res, done | set(res), n


def read_tsv(p):
    with gzip.open(p, "rt") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def fetch_plan(results, done):
    import weekly as WK
    smp, inv = read_tsv(D / "sample.tsv.gz"), read_tsv(D / "inventory.tsv.gz")
    status = WK.screen(smp, results)
    for r in inv:
        r["ark"] = r["issue"]
    rows = [r for r in WK.weekly_rows("unl", inv, smp, results, status) if int(r["date"][:4]) >= 1870]
    for r in rows:
        r["issue"] = r["ark"]
    p = [(t, r) for t, r in WK.plan(smp, rows, status, done)]
    p = [x for x in p if x[1].get("student") != "1"] + [("S", r) for t, r in p if r.get("student") == "1"]
    p += rest_plan(inv, smp, results, status, done | {r["issue"] for _, r in p})
    c = collections.Counter(s["status"] for s in status.values())
    log(f"plan: town-decades {dict(c)}; to fetch by tier {dict(collections.Counter(t for t, _ in p))} (A screening, "
        f"B open monthly, W weekly fill, C empty monthly, S student papers' monthly, R rest of the inventory); "
        f"weekly rows with usual pages "
        f"{sum(1 for r in rows if r['usual_pages'])} of {len(rows)}")
    return p


def rest_plan(inv, smp, results, status, done):
    """Tier R: every inventory issue (1850-1922, not on CA) that the monthly sample and the weekly fill leave out, so
    Nebraska issues keep flowing to the reading queue once tiers A-S are done (owner 2026-12-13: they must never stop;
    the job wrote ALL_DONE on 2026-12-12 with 5,500 inventory issues unfetched). Order: town-decades open (ads found)
    first, then pending, then empty; student papers last; within each, date order. Open town-decades' issues get the
    paper's usual hit pages (page targeting, as the weekly fill); layer 6 (after the weekly fill's 4-5 in the queue)."""
    import weekly as WK
    table = WK.usual_table(smp, results)
    rank = {"open": 0, "pending": 1, "empty": 2}
    out = []
    for r in inv:
        if r["issue"] in done or not (str(Y0) <= r["date"][:4] <= str(Y1)):
            continue
        k = (WK.town_key(r), int(r["date"][:4]) // 10 * 10)
        st = status.get(k, {}).get("status", "pending")
        up = WK.usual_pages(table, r["paper"], int(r["date"][:4])) if st == "open" else []
        out.append((r.get("student") == "1", rank.get(st, 1), r["date"], r["issue"],
                    dict(r, layer="6", usual_pages=",".join(map(str, up)))))
    out.sort(key=lambda x: x[:4])
    return [("R", x[4]) for x in out]


# ---------------------------------------------------------------- fetch
def fetch_issue(r, prelocate):
    """One issue (pilot logic + page targeting). None if the manifest is missing."""
    import unl_pilot as P
    lccn, ymd, ed, tid = r["lccn"], r["date"].replace("-", ""), int(r["edition"]), r["issue"]
    body = U.get(r["manifest"])
    try:
        man = json.loads(body) if body else None
    except ValueError:
        man = None
    if not man or not man.get("sequences"):
        return None
    canv = man["sequences"][0]["canvases"]
    n = len(canv)
    usual = [int(x) for x in (r.get("usual_pages") or "").split(",") if x.strip().isdigit() and 1 <= int(x) <= n]
    order = usual + [s for s in range(1, n + 1) if s not in usual]
    pages, regs, no_ocr, texts, iiif, skipped = {}, [], [], [], {}, []
    tmp = W / "page.xml"
    for i, s in enumerate(order):
        if usual and i == len(usual) and any(not x.get("distant_hint") for x in regs):
            skipped = order[i:]
            break
        c = canv[s - 1]
        if not c.get("images"):
            pages[s] = {"page_seq": s, "ocr": False, "note": "no image on UNL"}; continue
        svc = c["images"][0]["resource"]["service"]["@id"]
        iiif[s] = (svc, c.get("width"), c.get("height"))
        ocr_url = next((x["@id"] for x in c.get("seeAlso", []) + c["images"][0].get("seeAlso", [])
                        if x["@id"].endswith("ocr.xml")), None)
        raw = U.get(ocr_url) if ocr_url else None
        if not raw:
            pages[s] = {"page_seq": s, "ocr": False, "note": "no OCR on UNL", "iiif_base": svc}; no_ocr.append(s)
            continue
        tmp.write_bytes(raw)
        p = {"page_id": f"{lccn}_{ymd}_e{ed}_s{s:02d}", "page_seq": s, "lccn": lccn}
        try:
            pg, rs = prelocate.page_regions(str(tmp), p, langs="cs" if lccn in P.CZECH else None)
            texts.append({"issue": tid, "page_seq": s, "text": P.alto_text(raw)})
            if lccn in P.CZECH:
                ok, nc, hd = P.czech_market_page(texts[-1]["text"])
                pg["cz_commodities"], pg["cz_heading"] = nc, hd
                if ok and not rs:
                    rs = [dict(page_id=p["page_id"], page_seq=s, box=[0, 0, 1, 1], distant_hint=False,
                               ocr_hint=f"czech screen: {nc} commodity words, heading={hd}", czech_screen=True)]
        except Exception as e:
            pg, rs = {"page_seq": s, "ocr": False, "note": f"OCR unreadable: {e}"}, []
            no_ocr.append(s)
        pg["iiif_base"] = svc
        pages[s] = pg; regs += rs
    want = sorted({x["page_seq"] for x in regs}) or sorted(no_ocr)
    imgs = []
    (W / "images").mkdir(parents=True, exist_ok=True)
    for s in want:
        if s not in iiif:
            continue
        svc, w, h = iiif[s]
        src = f"{svc}/full/pct:75/0/default.jpg"
        b = U.get(src)
        if not b:
            continue
        fn = f"{lccn}_{ymd}_e{ed}_s{s:02d}.jpg"
        (W / "images" / fn).write_bytes(b)
        imgs.append({"page_seq": s, "file": fn, "width": round(w * 0.75) if w else None,
                     "height": round(h * 0.75) if h else None, "bytes": len(b), "src_url": src, "src_bytes": None,
                     "regions": [x["box"] for x in regs if x["page_seq"] == s]})
    reg = {"issue": tid, "pages": [pages[s] for s in sorted(pages)], "regions": regs,
           "pages_without_ocr": sorted(no_ocr), "n_pages": n}
    if usual:
        reg["page_filter"] = {"usual_pages": usual, "skipped": sorted(skipped),
                              "rule": "usual pages first; the rest skipped only when a usual page has a non-distant "
                                      "candidate region (scripts/portal/weekly.py)"}
    return {"issue": tid, "text": texts, "regions": reg,
            "manifest": {"issue": tid, "rank": int(r.get("layer") or 0), "lccn": lccn, "date": r["date"],
                         "edition": ed, "n_pages": n, "town": r["town"], "county": r["county"], "state": "Nebraska",
                         "in_ca": int(r.get("in_ca") or 0), "source": "nebnewspapers.unl.edu",
                         "note": "" if regs else ("no candidate region; pages without OCR" if no_ocr else
                                                  "no candidate region"),
                         "pages_skipped": sorted(skipped), "pages": imgs}}


_upload = [None]


def ship(n_shards, final=False):
    """Pack pending issues into one shard and upload it in a background thread (fetching goes on meanwhile)."""
    import threading
    if _upload[0] is not None:
        _upload[0].join(); _upload[0] = None
    pend = W / "issues.jsonl"
    if not pend.exists() or pend.stat().st_size == 0:
        return n_shards
    recs = [json.loads(l) for l in open(pend)]
    full = [r for r in recs if not r.get("missing")]
    from huggingface_hub import HfApi, CommitOperationAdd
    shard = f"s{time.strftime('%Y%m%d-%H%M%S')}_{n_shards:05d}"
    tp = W / f"{shard}.tar"
    man = "".join(json.dumps(r["manifest"]) + "\n" for r in full).encode()
    with tarfile.open(tp, "w") as t:
        ti = tarfile.TarInfo("manifest.jsonl"); ti.size = len(man); t.addfile(ti, io.BytesIO(man))
        for r in full:
            for p in r["manifest"]["pages"]:
                t.add(W / "images" / p["file"], arcname=p["file"])
    text = gzip.compress("".join(json.dumps(x, ensure_ascii=False) + "\n" for r in full for x in r["text"]).encode())
    reg = gzip.compress("".join(json.dumps(r["regions"]) + "\n" for r in full).encode())
    ids = "".join(r["issue"] + "\n" for r in recs).encode()
    for r in full:
        for p in r["manifest"]["pages"]:
            (W / "images" / p["file"]).unlink(missing_ok=True)
    held = W / f"{shard}.issues.jsonl"
    pend.rename(held)
    ops = [CommitOperationAdd(HF + f"page_images/{shard}.tar", str(tp)),
           CommitOperationAdd(HF + f"page_images/{shard}.manifest.jsonl.gz", gzip.compress(man)),
           CommitOperationAdd(HF + f"text/{shard}.text.jsonl.gz", text),
           CommitOperationAdd(HF + f"regions/{shard}.regions.jsonl.gz", reg),
           CommitOperationAdd(HF + f"done/{shard}.txt", ids)]

    def up():
        for k in range(5):
            try:
                HfApi().create_commit(REPO, repo_type="dataset", operations=ops,
                                      commit_message=f"nebraska/unl: shard {shard} ({len(full)} issues; UNL Nebraska "
                                                     f"Newspapers, public domain)")
                break
            except Exception as e:
                log(f"upload of {shard} failed ({e}); retry"); time.sleep(60 * 2 ** k)
        else:
            log(f"upload of {shard} failed 5 times; keeping {tp.name} and {held.name}"); return
        nb = tp.stat().st_size
        tp.unlink(); held.unlink()
        log(f"shipped {shard}: {len(recs)} issues ({len(full)} fetched), {nb / 1e6:.0f} MB")
    th = threading.Thread(target=up)
    th.start()
    _upload[0] = th
    if final:
        th.join(); _upload[0] = None
    return n_shards + 1


def fetch(hours, shard_size, max_issues, min_pace=MIN_PACE):
    import prelocate  # noqa  (read-only use of the project's region finder)
    W.mkdir(parents=True, exist_ok=True)
    U.ADAPT = U.AdaptivePace(min_pace=max(1.0, min_pace), slow=SLOW, rest_cap=2.5)    # 2.5 s: the pilot's pace
    t_end = time.time() + hours * 3600 if hours else None
    results, done, n_shards = hf_state()
    pend = W / "issues.jsonl"
    if pend.exists():
        for l in open(pend):
            j = json.loads(l); done.add(j["issue"])
            if not j.get("missing"):
                results[j["issue"]] = j["regions"]
    todo = fetch_plan(results, done)
    log(f"fetch: {len(done)} issues done, {len(todo)} to go, {n_shards} shards on HF; pacing adaptive >= "
        f"{U.ADAPT.min:.1f} s")
    if not todo:
        (W / "ALL_DONE").touch()
    n, dead, stats = 0, 0, collections.Counter()
    for tier, r in todo:
        if (t_end and time.time() > t_end) or (max_issues and n >= max_issues):
            break
        n0 = U._nreq[0]
        try:
            rec = fetch_issue(r, prelocate)
        except U.Blocked as e:
            log(f"STOPPED: {e}"); ship(n_shards, final=True); sys.exit(75)
        if rec is None:
            dead = dead + 1 if U._code[0] != "404" else 0
            log(f"{r['issue']}: manifest missing (HTTP {U._code[0]}), skipped ({dead} in a row)")
            if dead >= U.DEAD_AFTER:
                log(f"STOPPED: {dead} issues in a row without a manifest"); ship(n_shards, final=True); sys.exit(75)
            if U._code[0] == "404":
                rec = {"issue": r["issue"], "missing": True}
            else:
                continue
        else:
            dead = 0
            rec["manifest"]["requests"] = U._nreq[0] - n0
            rec["manifest"]["tier"] = tier
        stats[tier + "_n"] += 1; stats[tier + "_req"] += U._nreq[0] - n0
        with open(pend, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        n += 1
        if n % 50 == 0:
            log("server: " + U.ADAPT.report())
            log("requests per issue so far: " + ", ".join(
                f"{t} {stats[t + '_req'] / stats[t + '_n']:.2f} ({stats[t + '_n']})" for t in "ABWCSR" if stats[t + "_n"]))
        if sum(1 for _ in open(pend)) >= shard_size:
            n_shards = ship(n_shards)
    ship(n_shards, final=True)
    (W / "page.xml").unlink(missing_ok=True)
    log("server: " + U.ADAPT.report())
    log(f"fetch: stopped after {n} issues this run; requests per issue: " + ", ".join(
        f"{t} {stats[t + '_req'] / stats[t + '_n']:.2f} ({stats[t + '_n']})" for t in "ABWCSR" if stats[t + "_n"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["sample", "plan", "fetch"])
    ap.add_argument("--lists", help="folder of saved /lccn/<lccn>.json issue lists (sample)")
    ap.add_argument("--hours", type=float, default=0)
    ap.add_argument("--shard-size", type=int, default=100)
    ap.add_argument("--max-issues", type=int, default=0)
    ap.add_argument("--min-pace", type=float, default=MIN_PACE)
    a = ap.parse_args()
    if a.cmd == "sample":
        U.ADAPT = U.AdaptivePace(min_pace=max(1.0, a.min_pace), slow=SLOW)
        sample(a.lists)
    elif a.cmd == "plan":
        res, done, _ = hf_state()
        fetch_plan(res, done)
    else:
        fetch(a.hours, a.shard_size, a.max_issues, a.min_pace)


if __name__ == "__main__":
    main()
