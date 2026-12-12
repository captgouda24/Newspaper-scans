"""Weekly layer for the UNT portal samples (tx, ok): one paper per TOWN per ISO week, only in town-decades where the
monthly sample has found a local market report; plus "usual pages" for page-targeted fetching. Used by unt_scrape.py
fetch (the plan is rebuilt from the results on Hugging Face at every job start), and on its own:

  python3 -I scripts/portal/weekly.py build --site tx        # -> data/portal/tx/weekly.tsv.gz + status summary
  python3 -I scripts/portal/weekly.py plan --site tx         # print the fetch order's tiers (nothing written)

Decade screen (per town-decade, from the monthly sample issues fetched so far, any paper of the town):
  open     an issue with a "strong" region (a non-distant candidate whose OCR hint names >= 2 commodities with
           figures), or >= OPEN_HITS issues with a non-distant candidate region (one stray "produce bought" ad does
           not open a decade);
  empty    not open, and >= SCREEN_MIN monthly issues fetched (or every monthly issue of the town-decade fetched);
  pending  otherwise.
Weekly rows (layer 4 = the fill week nearest the 16th of each month, so with the monthly issue (first of the month)
the town is twice-monthly first; layer 5 = every other week): every ISO week of an open town-decade that has no
monthly-sample issue of that town; the town's paper with the best hit rate in that decade that has an issue that week
(papers not on Chronicling America first, as in the monthly sample; ties: more issues fetched, then more issues on
the portal), its first issue of the week.
Fetch order (plan): A monthly rows of pending town-decades (screening, in the sample's claim order) -> B monthly rows
of open town-decades, then weekly layer 4, then layer 5 (date order) -> C monthly rows of empty town-decades.
So the monthly layers keep priority until a decade is decided; weekly work never displaces screening.

Usual pages (page targeting, same idea as scripts/markets/feeder.py usual_pages): for a paper, the two pages that
held its non-distant candidate regions most often among its fetched issues within +-USUAL_WIN years (needs
USUAL_MIN such issues). Fetch then reads the manifest and only those pages' OCR; if neither shows a non-distant
candidate region, it falls back to every other page. Pages skipped are recorded in the regions record
("page_filter"), so a reader can ask for them later. Measured on the fetched monthly samples (notes/portal_unt.md).
"""
import argparse, collections, csv, datetime as dt, gzip, json, os, re, sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = Path(HERE).parents[1]
REPO = "captgouda24/newspaper-ads-data"
OPEN_HITS = 2       # issues with a non-distant candidate region that open a town-decade (1 if strong)
SCREEN_MIN = 6      # monthly issues fetched without a hit that close a town-decade as empty
USUAL_MIN = 2       # hit issues of a paper (within +-USUAL_WIN years) needed to target pages
USUAL_WIN = 3
USUAL_K = 2
Y0, Y1 = 1850, 1922

COM = re.compile(r"\b(wheat|corn|oats|cotton|butter|eggs|hogs|cattle|potatoes|lard|flour|hay|chickens|hens|bacon|"
                 r"rye|barley|seed|hides|wool|steers|cows|apples|onions|beans|sugar|coffee|meal|bran|turkeys|ducks|"
                 r"geese|cream|milk|calves|sheep|mules|horses|pecans|peanuts|sorghum|kafir|maize|broom)\b", re.I)


def hit(r):
    """A non-distant candidate market region."""
    return not r.get("distant_hint")


def strong(r):
    """A non-distant region whose (160-character) OCR hint names >= 2 commodities with >= 4 digits."""
    if r.get("distant_hint"):
        return False
    h = r.get("ocr_hint", "")
    return len({m.group(1).lower() for m in COM.finditer(h)}) >= 2 and len(re.findall(r"\d", h)) >= 4


def hit_pages(rec):
    return sorted({r["page_seq"] for r in rec.get("regions", []) if hit(r)})


def isoweek(d):
    y, w, _ = dt.date(int(d[:4]), int(d[5:7]), int(d[8:10])).isocalendar()
    return y * 100 + w


def town_key(r):
    return f"{r.get('county', '')}|{r.get('town') or r.get('pub_place', '')}"


def paper_key(r):
    return r["lccn"] or f"{r['serial']}|{r['town']}"


# ---------------------------------------------------------------- results
def load_results(site, cache=None):
    """{issue: regions record} for every issue fetched so far: HF portal/<site>/regions/*.jsonl.gz (+ local pending)."""
    out = {}
    files = []
    if cache:
        files = sorted(Path(cache).glob("*.jsonl.gz"))
    else:
        try:
            from huggingface_hub import HfApi, hf_hub_download
            names = [f.path for f in HfApi().list_repo_tree(REPO, path_in_repo=f"portal/{site}/regions",
                                                             repo_type="dataset") if f.path.endswith(".jsonl.gz")]
            files = [Path(hf_hub_download(REPO, n, repo_type="dataset")) for n in names]
        except Exception as e:
            print(f"weekly: could not list HF results ({e}); planning without them", file=sys.stderr)
    for f in files:
        with gzip.open(f, "rt") as fh:
            for line in fh:
                j = json.loads(line)
                out[j["issue"]] = j
    pend = ROOT / "work" / "portal" / site / "fetch" / "issues.jsonl"
    if pend.exists():
        for line in open(pend):
            j = json.loads(line)
            out[j["issue"]] = j["regions"]
    return out


def read_tsv(p):
    with gzip.open(p, "rt") as f:
        return list(csv.DictReader(f, delimiter="\t"))


# ---------------------------------------------------------------- screen
def screen(sample, results):
    """{(town, decade): {"status", "fetched", "hits", "strong", "monthly", "papers": {paper: [fetched, hits]}}}."""
    st = collections.defaultdict(lambda: {"fetched": 0, "hits": 0, "strong": 0, "monthly": 0,
                                          "papers": collections.defaultdict(lambda: [0, 0])})
    for r in sample:
        k = (town_key(r), int(r["date"][:4]) // 10 * 10)
        s = st[k]
        s["monthly"] += 1
        rec = results.get(r["issue"])
        if rec is None:
            continue
        s["fetched"] += 1
        h = bool(hit_pages(rec))
        s["hits"] += h
        s["strong"] += any(strong(x) for x in rec.get("regions", []))
        p = s["papers"][r["paper"]]
        p[0] += 1; p[1] += h
    for s in st.values():
        if s["strong"] >= 1 or s["hits"] >= OPEN_HITS:
            s["status"] = "open"
        elif s["fetched"] >= min(SCREEN_MIN, s["monthly"]):
            s["status"] = "empty"
        else:
            s["status"] = "pending"
    return st


def usual_table(sample, results):
    """{paper: [(year, n_pages, [hit pages])...]} from fetched issues with a hit."""
    t = collections.defaultdict(list)
    for r in sample:
        rec = results.get(r["issue"])
        if rec and hit_pages(rec):
            t[r["paper"]].append((int(r["date"][:4]), len(rec.get("pages", [])), hit_pages(rec)))
    return t


def usual_pages(table, paper, year):
    """The paper's USUAL_K most frequent hit pages among its hit issues within +-USUAL_WIN years, or [] if fewer than
    USUAL_MIN such issues."""
    near = [p for y, _, p in table.get(paper, []) if abs(y - year) <= USUAL_WIN]
    if len(near) < USUAL_MIN:
        return []
    c = collections.Counter(s for p in near for s in p)
    return sorted(s for s, _ in sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))[:USUAL_K])


# ---------------------------------------------------------------- weekly rows
def weekly_rows(site, inventory, sample, results, status=None):
    status = status or screen(sample, results)
    table = usual_table(sample, results)
    covered = {(town_key(r), isoweek(r["date"])) for r in sample}     # weeks with a monthly-sample issue
    in_sample = {r["issue"] for r in sample}
    in_ca = {r["paper"]: r.get("in_ca", "0") for r in sample}     # papers on Chronicling America: the CA reader covers them
    inv_n = collections.Counter()
    weeks = collections.defaultdict(lambda: collections.defaultdict(list))   # (town, decade) -> week -> issues
    for r in inventory:
        d = r["date"]
        if not re.match(r"\d{4}-\d\d-\d\d$", d) or not (str(Y0) <= d[:4] <= str(Y1)) or r["access"] not in ("", "public"):
            continue
        r = dict(r, paper=paper_key(r))
        inv_n[r["paper"]] += 1
        tk = town_key(r)
        k = (tk, int(d[:4]) // 10 * 10)
        if status.get(k, {}).get("status") != "open":
            continue
        w = isoweek(d)
        if (tk, w) in covered:
            continue
        weeks[k][w].append(r)
    rows = []
    for k, W in weeks.items():
        pap = status[k]["papers"]

        def rank(p):
            f, h = pap.get(p, (0, 0))
            return (in_ca.get(p, "0") == "1", -(h / f if f else 0), -f, -inv_n[p], p)
        for w, L in W.items():
            best = min(L, key=lambda r: (rank(r["paper"]), r["date"], r["ark"]))
            issue = f"P{site}_{best['ark']}_{best['date'].replace('-', '')}"
            if issue in in_sample:
                continue
            f, h = pap.get(best["paper"], (0, 0))
            rows.append(dict(best, issue=issue, in_ca=in_ca.get(best["paper"], "0"), paper_hit_rate=f"{h / f:.3f}" if f else "",
                             usual_pages=",".join(map(str, usual_pages(table, best["paper"], int(best["date"][:4]))))))
    # layer 4: per (town, month) the fill issue nearest the 16th; layer 5: the rest
    by_tm = collections.defaultdict(list)
    for r in rows:
        by_tm[(town_key(r), r["date"][:7])].append(r)
    for L in by_tm.values():
        L.sort(key=lambda r: (abs(int(r["date"][8:10]) - 16), r["date"]))
        for i, r in enumerate(L):
            r["layer"] = "4" if i == 0 else "5"
    rows.sort(key=lambda r: (r["layer"], r["date"], r["paper"]))
    return rows


COLS = ["issue", "layer", "in_ca", "paper", "ark", "date", "serial", "lccn", "state", "county", "town", "pub_place",
        "pages", "language", "rights", "access", "partner", "paper_hit_rate", "usual_pages"]


def plan(sample, weekly, status, done):
    """The fetch order: [(tier, row)] for rows not done (see the module docstring)."""
    A, B, Bw, C = [], [], [], []
    for r in sample:
        if r["issue"] in done:
            continue
        s = status.get((town_key(r), int(r["date"][:4]) // 10 * 10), {}).get("status", "pending")
        (A if s == "pending" else B if s == "open" else C).append(r)
    Bw = [r for r in weekly if r["issue"] not in done]          # already in layer, date order
    return [("A", r) for r in A] + [("B", r) for r in B] + [("W", r) for r in Bw] + [("C", r) for r in C]


def build(site, cache=None, write=True):
    d = ROOT / "data" / "portal" / site
    sample, inventory = read_tsv(d / "sample.tsv.gz"), read_tsv(d / "inventory.tsv.gz")
    results = load_results(site, cache)
    status = screen(sample, results)
    rows = weekly_rows(site, inventory, sample, results, status)
    if write:
        with gzip.open(d / "weekly.tsv.gz", "wt") as f:
            w = csv.DictWriter(f, COLS, delimiter="\t", extrasaction="ignore")
            w.writeheader(); w.writerows(rows)
    c = collections.Counter(s["status"] for s in status.values())
    lay = collections.Counter(r["layer"] for r in rows)
    tgt = sum(1 for r in rows if r["usual_pages"])
    print(f"{site}: {len(results)} issues fetched; town-decades {dict(c)}; weekly rows {len(rows)} "
          f"(layer 4: {lay['4']}, 5: {lay['5']}); with usual pages {tgt}")
    return sample, rows, status, results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "plan"])
    ap.add_argument("--site", required=True, choices=["tx", "ok"])
    ap.add_argument("--cache", help="folder of regions/*.jsonl.gz (instead of HF)")
    a = ap.parse_args()
    sample, rows, status, results = build(a.site, a.cache, write=a.cmd == "build")
    if a.cmd == "plan":
        p = plan(sample, rows, status, set(results))
        print(collections.Counter(t for t, _ in p))


if __name__ == "__main__":
    main()
