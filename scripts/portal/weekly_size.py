"""Size the weekly local-price panel per fully scrapeable source (notes/portal_unt.md, "Weekly panel: size").
Panel = one issue per TOWN per ISO week, 1870-1922 (earlier years counted apart), only in town-decades where the
monthly sample has found a local report. Read-only; writes one TSV.

  python3 -I scripts/portal/weekly_size.py --hf-cache <dir with portal/<site>/regions/> \
      --queue-git <a clone with origin/queue-state fetched> --out notes/weekly_portals_size.tsv

Sources and what "found a local report" means for each:
  tx, ok   UNT portals: data/portal/<site>/inventory.tsv.gz (every issue) and the fetched monthly sample's regions
           (HF portal/<site>/regions/). Not yet read by the market reader, so a town-decade is open when the fetch's
           region finder found a strong region or >= 2 issues with a non-distant candidate (weekly.screen), and,
           as a lower bound, when it found a strong region ("strict").
  adv      Advantage older-platform Nebraska: title-month units (data/portal/adv/sample.tsv.gz), done lists and
           regions on HF. Issues per week are not listed by the site; town-weeks = months with an issue x 4.33.
  unl      UNL Nebraska Newspapers, titles not on Chronicling America (pilot: data/nebraska/unl/*.regions.jsonl.gz,
           monthly). Town-weeks = months with an issue x 4.33.
  CA       Chronicling America by state: the queue's all-CA index (one row per issue) and ca_titles.json (town), and
           the market reader's results (archive/results/market_local + results/market_local on queue-state): open =
           an issue with a non-distant local report with rows.
Unscreened (pending) town-decades count with the share of decided ones that are open, per source (and per state).
"""
import argparse, collections, csv, datetime as dt, glob, gzip, json, os, re, subprocess, sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import weekly as W  # noqa: E402

ROOT = Path(HERE).parents[1]
WPM = 52.18 / 12    # weeks per month


def week(y, m, d):
    a = dt.date(y, m, d).isocalendar()
    return a[0] * 100 + a[1]


def period(y):
    return "1870-1922" if 1870 <= y <= 1922 else "pre-1870" if y < 1870 else None


def summarize(name, tw, status, extra=None, covered=None):
    """tw: {(town, decade): town-weeks}; status: {(town, decade): open/empty/pending}; covered: {(town, decade): weeks
    that already have a monthly-sample issue}. Returns a row per period; panel_issues = open town-weeks + the decided
    open share of pending town-weeks; extra_issues = the same minus the weeks the monthly sample covers."""
    out = []
    for per in ("1870-1922", "pre-1870"):
        keys = [k for k in tw if (k[1] < 1870) == (per == "pre-1870") and k[1] <= 1920]
        c = collections.Counter(status.get(k, "pending") for k in keys)
        w = collections.Counter()
        for k in keys:
            w[status.get(k, "pending")] += tw[k]
        dec_o, dec_e = w["open"], w["empty"]
        share = dec_o / (dec_o + dec_e) if dec_o + dec_e else 0.0
        cov = collections.Counter()
        for k in keys:
            cov[status.get(k, "pending")] += min((covered or {}).get(k, 0), tw[k])
        ext = (dec_o - cov["open"]) + share * (w["pending"] - cov["pending"]) if covered is not None else None
        out.append(dict(source=name, period=per, towns=len({k[0] for k in keys}), town_decades=len(keys),
                        td_open=c["open"], td_empty=c["empty"], td_pending=c["pending"],
                        town_weeks_all=sum(tw[k] for k in keys), town_weeks_open=dec_o,
                        town_weeks_pending=w["pending"], open_share_decided=round(share, 3),
                        panel_issues=round(dec_o + share * w["pending"]),
                        extra_issues=round(ext) if ext is not None else "", **(extra or {})))
    return out


# ---------------------------------------------------------------- UNT
def unt(site, cache, strict=False):
    d = ROOT / "data" / "portal" / site
    sample, inv = W.read_tsv(d / "sample.tsv.gz"), W.read_tsv(d / "inventory.tsv.gz")
    res = W.load_results(site, Path(cache) / "portal" / site / "regions")
    if strict:
        res_s = {i: dict(r, regions=[x for x in r["regions"] if W.strong(x)]) for i, r in res.items()}
        st = W.screen(sample, res_s)
    else:
        st = W.screen(sample, res)
    weeks = collections.defaultdict(set)
    for r in inv:
        dd = r["date"]
        if not re.match(r"\d{4}-\d\d-\d\d$", dd) or not ("1800" <= dd[:4] <= "1922") or r["access"] not in ("", "public"):
            continue
        weeks[(W.town_key(r), int(dd[:4]) // 10 * 10)].add(W.isoweek(dd))
    tw = {k: len(v) for k, v in weeks.items()}
    cov = collections.defaultdict(set)
    for r in sample:
        cov[(W.town_key(r), int(r["date"][:4]) // 10 * 10)].add(W.isoweek(r["date"]))
    return summarize(f"{site}{' (strict)' if strict else ''}", tw, {k: v["status"] for k, v in st.items()},
                     covered={k: len(v) for k, v in cov.items()}), (sample, res, st)


def sim(items, fixed, image_requests=True):
    """Requests per issue now (fixed + every page + images) and with page targeting (fixed + the usual pages + their
    images when one shows a non-distant candidate region, else as now), on fetched issues of open town-decades.
    items: [(paper, year, regions record)]. Usual pages for an issue are learned from the paper's OTHER hit issues
    within +-3 years (weekly.usual_pages), as fetch would know them."""
    table = collections.defaultdict(list)
    for paper, y, rec in items:
        if W.hit_pages(rec):
            table[paper].append((y, id(rec), W.hit_pages(rec)))
    now = tgt = n = caught = hits = 0
    for paper, y, rec in items:
        t = {paper: [x for x in table[paper] if x[1] != id(rec)]}
        np_ = len(rec["pages"])
        U = [s for s in W.usual_pages(t, paper, y) if s <= np_]
        img = (len({x["page_seq"] for x in rec["regions"]}) or len(rec.get("pages_without_ocr", []))) if image_requests else 0
        n += 1
        now += fixed + np_ + img
        hp = W.hit_pages(rec)
        hits += bool(hp)
        if U and any(s in U for s in hp):
            caught += 1
            tgt += fixed + len(U) + (len({x["page_seq"] for x in rec["regions"] if x["page_seq"] in U}) if image_requests else 0)
        else:
            tgt += fixed + np_ + img
    return dict(req_now=round(now / max(n, 1), 2), req_after=round(tgt / max(n, 1), 2), sim_issues=n,
                usual_catch=round(caught / max(hits, 1), 3))


def unt_requests(site, sample, res, st):
    items = [(r["paper"], int(r["date"][:4]), res[r["issue"]]) for r in sample if r["issue"] in res and
             st[(W.town_key(r), int(r["date"][:4]) // 10 * 10)]["status"] == "open"]
    return sim(items, fixed=1)


# ---------------------------------------------------------------- adv
def adv(cache):
    units = W.read_tsv(ROOT / "data" / "portal" / "adv" / "sample.tsv.gz")
    town = {u["unit"]: (u["town"] or u["host"]) for u in units}
    done = {}
    for f in glob.glob(str(Path(cache) / "portal" / "adv" / "done" / "*.txt")):
        for line in open(f):
            u, _, what = line.rstrip("\n").partition("\t")
            done[u] = what
    res = {}
    for f in glob.glob(str(Path(cache) / "portal" / "adv" / "regions" / "*.jsonl.gz")):
        for line in gzip.open(f, "rt"):
            j = json.loads(line); res[j["issue"]] = j
    nonempty = sum(1 for v in done.values() if v != "empty") / max(len(done), 1)
    months = collections.defaultdict(float)     # (town, decade) -> town-months with an issue (expected)
    seen = set()
    st = collections.defaultdict(lambda: {"fetched": 0, "hits": 0, "strong": 0, "monthly": 0})
    for u in units:
        tk, y, m = town[u["unit"]], int(u["year"]), int(u["month"])
        k = (tk, y // 10 * 10)
        if (tk, y, m) not in seen:              # several titles in one town: one town-month
            seen.add((tk, y, m))
            months[k] += (0.0 if done.get(u["unit"]) == "empty" else 1.0) if u["unit"] in done else nonempty
        s = st[k]; s["monthly"] += 1
        what = done.get(u["unit"])
        if what and what != "empty" and what in res:
            s["fetched"] += 1
            rec = res[what]
            s["hits"] += bool(W.hit_pages(rec)); s["strong"] += any(W.strong(x) for x in rec["regions"])
        elif what == "empty":
            s["monthly"] -= 1
    status = {}
    for k, s in st.items():
        status[k] = ("open" if s["strong"] >= 1 or s["hits"] >= W.OPEN_HITS else
                     "empty" if s["fetched"] >= min(W.SCREEN_MIN, max(s["monthly"], 1)) else "pending")
    tw = {k: v * WPM for k, v in months.items()}
    # requests per weekly issue: month browse shared by the month's issues (10 page hits a request), first-page
    # viewer request (PubdateIds are consecutive), every page's PDF (now) or the usual pages' PDFs (after)
    pages = [len(r["pages"]) for r in res.values() if r["pages"]]
    npg = sum(pages) / max(len(pages), 1)
    img = sum(len({x["page_seq"] for x in r["regions"]}) for r in res.values()) / max(len(res), 1)
    browse = npg * WPM / 10 / WPM
    items = []
    for u in units:
        what = done.get(u["unit"])
        if what and what != "empty" and what in res and status.get((town[u["unit"]], int(u["year"]) // 10 * 10)) == "open":
            items.append((u["host"] + u["pub_id"], int(u["year"]), res[what]))
    rq = sim(items, fixed=round(browse + 2, 2), image_requests=False)
    return summarize("adv", tw, status, extra=rq, covered=dict(months)), \
        dict(pages=round(npg, 2), browse=round(browse, 2), img=round(img, 2))


# ---------------------------------------------------------------- UNL (non-CA titles, pilot)
def unl():
    months = collections.defaultdict(set)
    st = collections.defaultdict(lambda: {"fetched": 0, "hits": 0, "strong": 0})
    town = {"sn84022825": "Plattsmouth", "sn94055309": "Hemingford", "sn95069354": "Wahoo", "sn96080292": "Wilber",
            "sn99067057": "Clarkson"}
    npg, items = [], []
    for f in glob.glob(str(ROOT / "data" / "nebraska" / "unl" / "*.regions.jsonl.gz")):
        lccn = Path(f).name.split(".")[0]
        tk = town.get(lccn, "Plattsmouth")           # the 2016270xxx lccns are all Plattsmouth papers
        for line in gzip.open(f, "rt"):
            j = json.loads(line)
            d = j["issue"].split("_")[2][:8]
            y, m = int(d[:4]), int(d[4:6])
            k = (tk, y // 10 * 10)
            months[k].add((y, m))
            s = st[k]; s["fetched"] += 1
            s["hits"] += bool(W.hit_pages(j)); s["strong"] += any(W.strong(x) for x in j["regions"])
            npg.append(len(j["pages"]))
            items.append((lccn, y, j))
    status = {k: "open" if s["strong"] or s["hits"] >= W.OPEN_HITS else "empty" for k, s in st.items()}
    return summarize("unl (not on CA)", {k: len(v) * WPM for k, v in months.items()}, status, extra=sim(items, 1),
                     covered={k: len(v) for k, v in months.items()}), \
        round(sum(npg) / max(len(npg), 1), 2)


# ---------------------------------------------------------------- Chronicling America
def git_show(repo, path):
    return subprocess.run(["git", "-C", repo, "show", f"origin/queue-state:{path}"], capture_output=True).stdout


def ca(repo, states):
    titles = json.loads(git_show(repo, "tasks/sources/titles/ca_titles.json"))
    town = {l: (t.get("state", ""), t.get("city", "")) for l, t in titles.items()}
    # results: archived (one line per file: "path<TAB>json string") and live issue.json files
    local = {}

    def add(issue, j):
        rep = j.get("reports") or []
        local[issue] = any(not r.get("distant") and r.get("rows") for r in rep)
    names = subprocess.run(["git", "-C", repo, "ls-tree", "-r", "--name-only", "origin/queue-state", "--",
                            "archive/results/market_local", "results/market_local"], capture_output=True,
                           text=True).stdout.split()
    for n in names:
        if n.startswith("archive/") and n.endswith(".jsonl.gz"):
            for line in gzip.decompress(git_show(repo, n)).decode().splitlines():
                p, _, js = line.partition("\t")
                if p.endswith("/issue.json"):
                    try:
                        add(p.split("/")[2].removesuffix("_R"), json.loads(json.loads(js)))
                    except Exception:
                        pass
    live = [n for n in names if n.startswith("results/") and n.endswith("/issue.json")]
    if live:
        inp = "".join(f"origin/queue-state:{n}\n" for n in live).encode()
        out = subprocess.run(["git", "-C", repo, "cat-file", "--batch"], input=inp, capture_output=True).stdout
        i = 0
        for n in live:
            hdr_end = out.index(b"\n", i); size = int(out[i:hdr_end].split()[2])
            body = out[hdr_end + 1:hdr_end + 1 + size]; i = hdr_end + 1 + size + 1
            try:
                add(n.split("/")[2].removesuffix("_R"), json.loads(body))
            except Exception:
                pass
    st = collections.defaultdict(lambda: {"fetched": 0, "hits": 0})
    for iss, h in local.items():
        _, lccn, de = iss.split("_")[:3]
        s_, c_ = town.get(lccn, ("", ""))
        k = (s_, c_, int(de[:4]) // 10 * 10)
        st[k]["fetched"] += 1; st[k]["hits"] += h
    weeks = collections.defaultdict(set)
    raw = gzip.decompress(git_show(repo, "tasks/sources/index_all_ca_1850_1922.tsv.gz")).decode().splitlines()
    hdr = raw[0].split("\t"); il, idd = hdr.index("lccn"), hdr.index("dateed")
    for line in raw[1:]:
        f = line.split("\t")
        s_, c_ = town.get(f[il], ("", ""))
        de = f[idd]
        y = int(de[:4])
        weeks[(s_, c_, y // 10 * 10)].add(week(y, int(de[4:6]), int(de[6:8])))
    rows = []
    for state in states + ["(all other states)"]:
        keep = (lambda s_: s_ == state) if state != "(all other states)" else (lambda s_: s_ not in states)
        tw = {(f"{k[0]}|{k[1]}", k[2]): len(v) for k, v in weeks.items() if keep(k[0])}
        status = {}
        for k, s in st.items():
            if keep(k[0]):
                status[(f"{k[0]}|{k[1]}", k[2])] = "open" if s["hits"] else ("empty" if s["fetched"] >= 3 else "pending")
        rows += summarize(f"CA {state}", tw, status)
    return rows, len(local), sum(local.values())


PACE = {"tx": 3.2, "ok": 3.2, "adv": 3.0, "unl": 2.5}          # seconds between requests (robots / our setting)
# current pace in weekly-equivalent issues a day: tx 2,800 and ok 2,500 monthly issues a day (all pages read, job
# losses included); adv 9.46 requests an issue at 3 s; unl 7.7 at 2.5 s
NOW_PER_DAY = {"tx": 2800, "ok": 2500, "adv": 86400 / (9.46 * 3.0 * 1.05), "unl": 86400 / (7.65 * 2.5 * 1.05)}
REQ = {}
CA_PER_DAY = 48000      # market_local issues read a day by all volunteers (notes/weekly_thickening.md)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hf-cache", required=True)
    ap.add_argument("--queue-git", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--states", default="Nebraska,Ohio,Michigan,Iowa,Kansas,Texas,Oklahoma")
    a = ap.parse_args()
    rows, meta = [], {}
    for site in ("tx", "ok"):
        r, (sample, res, st) = unt(site, a.hf_cache)
        rq = unt_requests(site, sample, res, st)
        for x in r:
            x.update(rq)
        rows += r
        rs = unt(site, a.hf_cache, strict=True)[0]
        for x in rs:
            x.update(rq)
        rows += rs
    r, m = adv(a.hf_cache); meta["adv"] = m
    rows += r
    r, npg = unl(); meta["unl_pages"] = npg
    rows += r
    r, n_ca, n_loc = ca(a.queue_git, a.states.split(","))
    meta["ca_results"] = (n_ca, n_loc)
    rows += r
    # days: now = extra issues at the measured current pace (issues a day, every page read, job losses included);
    # after = extra issues x requests per issue with page targeting x the site's pace (+1% job overhead), one client
    for x in rows:
        src = x["source"].split(" ")[0]
        if src in PACE and x.get("extra_issues") not in ("", None):
            req_after = x.get("req_after") or REQ.get(src, (0, 0))[1]
            req_now = x.get("req_now") or REQ.get(src, (0, 0))[0]
            x["days_now"] = round(x["extra_issues"] / NOW_PER_DAY[src], 1)
            x["days_after"] = round(x["extra_issues"] * req_after * PACE[src] * 1.01 / 86400, 1)
            x["days_after_untargeted"] = round(x["extra_issues"] * req_now * PACE[src] * 1.01 / 86400, 1)
        elif x["source"].startswith("CA"):
            x["days_now"] = round(x["panel_issues"] / CA_PER_DAY, 2)
    cols = list(dict.fromkeys(k for x in rows for k in x))
    with open(a.out, "w") as f:
        w = csv.DictWriter(f, cols, delimiter="\t")
        w.writeheader(); w.writerows(rows)
    print(json.dumps(meta))
    for x in rows:
        print("\t".join(str(x.get(k, "")) for k in cols))


if __name__ == "__main__":
    main()
