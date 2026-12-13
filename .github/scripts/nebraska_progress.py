"""Nebraska progress for the dashboard (docs/index.html, "Nebraska" section): writes docs/nebraska_progress.json.

Read-only. Reads the queue branch (queue-state) straight from git objects (git ls-tree / cat-file, no checkout
needed), the Hugging Face dataset captgouda24/newspaper-ads-data (download markers and staged page images of the
Advantage and UNL archives) and the sample plans on main (copied from branch claude/nebraska-sources
2026-12-13). Imports nothing from scripts/.

  python3 .github/scripts/nebraska_progress.py --queue PATH_TO_QUEUE_CLONE [--ref queue-state] --out docs/nebraska_progress.json

What it counts (all Nebraska):
  ca       Chronicling America issues in the reading plan (tasks/sources/index_markets_local.tsv.gz, layers 0-7) and how
           many are read (done/<task id>.json; first readings only), by plan stage.
  rereads  second readings (<id>_R, also <id>_R_R) of Nebraska issues: queued (tasks/virtual, archived virtual tasks,
           done) and done.
  other    Advantage county-library archives and UNL's Nebraska Newspapers (titles not on Chronicling America):
           downloaded (HF done markers vs the sample plans), prepared for reading (shards staged on HF, issues in
           tasks/sources/index_markets_portal.tsv.gz), read (done).
  found    towns with a local price report, issues with one, price rows, and the share of town-weeks 1870-1922 with one.
           A local report is a market report that is not marked distant and has rows (as scripts/queue.py _facts_of).
           Per issue, the first reading counts; a second reading with local rows replaces a first reading with none.
"""
import argparse, collections, datetime as dt, gzip, io, json, re, subprocess, sys, urllib.request

HF_REPO = "captgouda24/newspaper-ads-data"
HF_API = f"https://huggingface.co/api/datasets/{HF_REPO}/tree/main/"
HF_RAW = f"https://huggingface.co/datasets/{HF_REPO}/resolve/main/"
SRC_RAW = "https://raw.githubusercontent.com/captgouda24/Newspaper-scans/main/"
STATE = "Nebraska"
TID = re.compile(r"^ML_(\w+?)_(\d{8})e(\d+)((?:_R)*)$")
STAGES = [  # (key, plan layers, plain label, plain explanation)
    ("monthly", {"0", "1", "2", "3"}, "One issue a month",
     "Every paper, one issue per month (starting with a few test issues, then one a year, then one a quarter)."),
    ("weekly", {"4", "5"}, "Every week",
     "Filling in the other weeks, so each paper is read once a week."),
    ("every_issue", {"6"}, "Every other issue",
     "All remaining issues of the weekly papers (and of those printed two or three times a week), plus one test week of each daily."),
    ("daily_rest", {"7"}, "Daily papers: the other days",
     "Only for daily papers whose test week shows prices changing from day to day."),
]


def log(*a):
    print(*a, file=sys.stderr, flush=True)


class Git:
    def __init__(self, repo, ref):
        self.repo, self.ref = repo, ref
        self.cat = subprocess.Popen(["git", "-C", repo, "cat-file", "--batch"], stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE)

    def names(self, path):
        """file names directly under path (no recursion)"""
        out = subprocess.run(["git", "-C", self.repo, "ls-tree", "--name-only", f"{self.ref}:{path}"],
                             capture_output=True, check=False).stdout.decode()
        return out.split("\n")[:-1] if out else []

    def read(self, path):
        """bytes of ref:path, or None"""
        self.cat.stdin.write(f"{self.ref}:{path}\n".encode())
        self.cat.stdin.flush()
        hdr = self.cat.stdout.readline().decode().split()
        if len(hdr) < 3 or hdr[1] == "missing":
            return None
        n = int(hdr[2])
        data = self.cat.stdout.read(n)
        self.cat.stdout.read(1)
        return data


def tsv(blob):
    lines = (gzip.decompress(blob) if blob[:2] == b"\x1f\x8b" else blob).decode("utf-8").splitlines()
    hdr = lines[0].split("\t")
    return [dict(zip(hdr, l.split("\t"))) for l in lines[1:] if l]


def get(url, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return r.read()
        except Exception as e:  # network hiccup: retry, then give up
            if i == tries - 1:
                raise
            log(f"retry {url}: {e}")


def hf_list(path):
    """[(path, size)] of every file under path on the HF dataset (paged API)"""
    out, url = [], HF_API + path + "?recursive=true&expand=false"
    while url:
        with urllib.request.urlopen(url, timeout=60) as r:
            out += [(x["path"], x.get("size")) for x in json.load(r) if x.get("type") == "file"]
            m = re.search(r'<([^>]+)>;\s*rel="next"', r.headers.get("Link") or "")
            url = m.group(1) if m else None
    return out


def tid_of(r):
    return f"ML_{r['lccn']}_{r['dateed'][:8]}e{int(r['edition'])}"


def local_facts(txt):
    """(has a local report with rows, local price rows) of an issue.json text"""
    try:
        d = json.loads(txt)
    except (TypeError, ValueError):
        return (False, 0)
    reps = [r for r in ((d if isinstance(d, dict) else {}).get("reports") or []) if not r.get("distant")]
    n = sum(len(r.get("rows") or []) for r in reps)
    return (any(r.get("rows") for r in reps), n)


def shard_time(name):
    m = re.search(r"(\d{8}-\d{6})_\d+\.txt$", name)
    return dt.datetime.strptime(m.group(1), "%Y%m%d-%H%M%S").replace(tzinfo=dt.timezone.utc) if m else None


def week(d):
    return (dt.date(int(d[:4]), int(d[4:6]), int(d[6:8])) - dt.date(1870, 1, 3)).days // 7


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--queue", required=True, help="a clone of the repository holding the queue-state branch")
    ap.add_argument("--ref", default="queue-state")
    ap.add_argument("--out", required=True)
    ap.add_argument("--no-hf", action="store_true", help="skip Hugging Face and the sample plans (testing)")
    a = ap.parse_args()
    G = Git(a.queue, a.ref)
    now = dt.datetime.now(dt.timezone.utc)

    # ---- the plan and what is read ----
    src = json.loads(G.read("tasks/sources/markets_local.json"))
    ca_titles = json.loads(G.read(src["titles"]))
    ne = {l for l, t in ca_titles.items() if t.get("state") == STATE}
    portal_titles = json.loads(G.read("tasks/sources/titles/portal_titles.json") or b"{}")
    town = {l: (t.get("city") or "").strip().lower() for l, t in ca_titles.items() if l in ne}
    town.update({l: (t.get("city") or "").strip().lower() for l, t in portal_titles.items()
                 if t.get("state") == STATE})
    done = set()
    for n in G.names("done"):
        if n.startswith("ML_") and n.endswith(".json"):
            done.add(n[:-5])
    log(f"done markers (market_local): {len(done):,}")

    rows = [r for r in tsv(G.read(src["index"])) if r["lccn"] in ne]
    plan, issue_date = {}, {}
    town_weeks_all = collections.defaultdict(set)   # town -> weeks with a surviving issue (any layer)
    for r in rows:
        t = tid_of(r)
        issue_date[t] = r["dateed"][:8]
        if 1870 <= int(r["dateed"][:4]) <= 1922:
            town_weeks_all[town.get(r["lccn"], "")].add(week(r["dateed"][:8]))
        for k, lay, *_ in STAGES:
            if r["layer"] in lay:
                plan[t] = k
    by = {k: {"planned": 0, "read": 0} for k, *_ in STAGES}
    for t, k in plan.items():
        by[k]["planned"] += 1
        by[k]["read"] += t in done
    ca = {"planned": len(plan), "read": sum(v["read"] for v in by.values()), "papers": len({t.split("_")[1] for t in plan}),
          "stages": [{"key": k, "label": lab, "explain": ex, **by[k]} for k, _, lab, ex in STAGES]}
    log(f"CA Nebraska: {ca['read']:,} of {ca['planned']:,}")

    # ---- other archives: plan rows (portal index) ----
    prow = tsv(G.read("tasks/sources/index_markets_portal.tsv.gz"))
    portal = {}
    for r in prow:
        t = tid_of(r)
        portal[t] = r
        issue_date[t] = r["dateed"][:8]
    p_by = collections.Counter(r["site"] for r in prow)
    p_read = collections.Counter(portal[t]["site"] for t in portal if t in done)

    # ---- second readings ----
    def is_ne(root):
        m = TID.match(root)
        return bool(m) and (m.group(1) in ne or root in portal)

    queued = {n[:-5] for n in G.names("tasks/virtual") if n.startswith("ML_") and n.endswith("_R.json")}
    for n in G.names("archive/index"):
        blob = G.read(f"archive/index/{n}")
        for line in gzip.decompress(blob).decode().splitlines():
            p = line.split("\t")
            if len(p) > 1 and p[0] == "virtual" and p[1].startswith("ML_") and p[1].endswith("_R"):
                queued.add(p[1])
    rdone = {t for t in done if t.endswith("_R")}
    queued |= rdone
    root = lambda t: re.sub(r"(_R)+$", "", t)
    rq = {t for t in queued if is_ne(root(t))}
    rd = {t for t in rdone if is_ne(root(t))}
    rereads = {"queued": len(rq), "done": len(rd),
               "ca_done": sum(1 for t in rd if root(t) not in portal), "other_done": sum(1 for t in rd if root(t) in portal)}
    log(f"second readings: {rereads}")

    # ---- what we found: results of every finished Nebraska reading ----
    want = {t for t in done if is_ne(root(t))}
    facts = {}
    live = set(G.names("results/market_local"))
    for t in sorted(want & live):
        txt = G.read(f"results/market_local/{t}/issue.json")
        if txt is not None:
            facts[t] = local_facts(txt)
    for n in G.names("archive/results/market_local"):
        blob = G.read(f"archive/results/market_local/{n}")
        for line in gzip.decompress(blob).decode("utf-8").splitlines():
            path, _, val = line.partition("\t")
            if not path.endswith("/issue.json"):
                continue
            t = path.split("/")[-2]
            if t in want and t not in facts:
                try:
                    facts[t] = local_facts(json.loads(val))
                except ValueError:
                    pass
    log(f"results read: {len(facts):,} of {len(want):,} finished readings")
    per_issue = {}
    for t in sorted(facts, key=len):            # first readings, then second, then third
        r0 = root(t)
        cur = per_issue.get(r0)
        if cur is None or (facts[t][0] and not cur[0]):
            per_issue[r0] = facts[t]
    hit = {t for t, f in per_issue.items() if f[0]}
    lccn = lambda t: TID.match(t).group(1)
    towns_hit = {town.get(lccn(t), "") for t in hit} - {""}
    rows_n = sum(per_issue[t][1] for t in hit)

    # town-weeks 1870-1922: denominator = weeks in which a paper of the town has a surviving issue
    for r in prow:
        if 1870 <= int(r["dateed"][:4]) <= 1922:
            town_weeks_all[town.get(r["lccn"], "")].add(week(r["dateed"][:8]))
    found = {"issues_read": len(per_issue), "issues_with_local": len(hit), "towns_with_local": len(towns_hit),
             "price_rows": rows_n, "by_source": {
                 "ca": sum(1 for t in hit if lccn(t) in ne), "other": sum(1 for t in hit if t in portal)}}

    # ---- downloads (Hugging Face) ----
    other = {"sites": {"adv": {"prepared": p_by["adv"], "read": p_read["adv"]},
                       "unl": {"prepared": p_by["unl"], "read": p_read["unl"]}},
             "prepared": len(portal), "read": sum(p_read.values())}
    if not a.no_hf:
        try:
            # main's plan covers every state since 2026-12-13 (column st); count Nebraska's units only
            adv_plan = {r["unit"] for r in tsv(get(SRC_RAW + "data/portal/adv/sample.tsv.gz")) if r.get("st", "NE") == "NE"}
            # UNL: every issue of its titles that are not on Chronicling America (inventory), plus the pilot sample
            unl_rows = tsv(get(SRC_RAW + "data/nebraska/unl/sample.tsv.gz"))
            unl_inv = tsv(get(SRC_RAW + "data/nebraska/unl/inventory.tsv.gz"))
            unl_plan = {r["issue"] for r in unl_rows} | {r["issue"] for r in unl_inv}
            for r in unl_inv:
                d = r["date"].replace("-", "")
                if r.get("state") == STATE and 1870 <= int(d[:4]) <= 1922:
                    town_weeks_all[(r.get("town") or "").strip().lower()].add(week(d))
            # the pilot titles were downloaded title by title, before the done markers: their manifests list them
            pilot = set()
            for l in sorted({r["lccn"] for r in unl_rows} | {r["lccn"] for r in unl_inv}):
                try:
                    blob = get(SRC_RAW + f"data/nebraska/unl/{l}.manifest.jsonl.gz", tries=1)
                except Exception:
                    continue
                pilot |= {json.loads(x)["issue"] for x in gzip.decompress(blob).decode().splitlines() if x.strip()}
            staged = {p.rsplit("/", 1)[-1][:-4] for p, _ in hf_list("market_local/page_images/portal") if p.endswith(".tar")}
            for site, path, plan_ids in (("adv", "portal/adv/done", adv_plan), ("unl", "nebraska/unl/done", unl_plan)):
                shards = [p for p, _ in hf_list(path) if p.endswith(".txt")]
                got, recent = (pilot if site == "unl" else set()), 0
                for p in shards:
                    ids = {l.split("\t")[0] for l in get(HF_RAW + p).decode().splitlines() if l.strip()}
                    got |= ids
                    ts = shard_time(p)
                    if ts and now - ts <= dt.timedelta(hours=24):
                        recent += len(ids & plan_ids)
                n_got = len(got & plan_ids)
                stem = lambda p: p.rsplit("/", 1)[-1][:-4]
                n_staged = sum(1 for p in shards if f"{site}-{stem(p)}" in staged)
                left = len(plan_ids) - n_got
                other["sites"][site].update(
                    planned=len(plan_ids), downloaded=n_got, batches=len(shards), batches_staged=n_staged,
                    per_day=recent, days_left=(round(left / recent, 1) if recent else None) if left else 0)
                log(f"{site}: downloaded {n_got:,} of {len(plan_ids):,}; last 24 h {recent:,}; "
                    f"staged {n_staged} of {len(shards)} batches")
            S = other["sites"]
            other.update(planned=S["adv"]["planned"] + S["unl"]["planned"],
                         downloaded=S["adv"]["downloaded"] + S["unl"]["downloaded"],
                         batches=S["adv"]["batches"] + S["unl"]["batches"],
                         batches_staged=S["adv"]["batches_staged"] + S["unl"]["batches_staged"])
        except Exception as e:
            log(f"Hugging Face / sample plans unavailable: {e!r}")
            other["download_error"] = str(e)[:200]

    tw_all = {t: w for t, w in town_weeks_all.items() if t}
    tw_hit = collections.defaultdict(set)
    for t in hit:
        d, tn = issue_date.get(t), town.get(lccn(t), "")
        if d and tn and 1870 <= int(d[:4]) <= 1922:
            tw_hit[tn].add(week(d))
    n_all = sum(len(w) for w in tw_all.values())
    n_hit = sum(len(tw_hit[t] & tw_all.get(t, set())) for t in tw_hit)
    found.update(town_weeks=n_all, town_weeks_with_local=n_hit, towns_with_paper=len(tw_all))

    out = {"generated": now.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
           "queue_commit": subprocess.run(["git", "-C", a.queue, "rev-parse", a.ref], capture_output=True,
                                          text=True).stdout.strip()[:12],
           "ca": ca, "rereads": rereads, "other": other, "found": found,
           "unavailable": [   # notes/nebraska_sources.md
               {"name": "Community History Archive (about 38 county papers)",
                "status": "Waiting for permission: the site blocks automated downloads behind a bot check."},
               {"name": "Ord Township Library (Ord Quiz)",
                "status": "Waiting for permission from the library."},
               {"name": "City of Wayne archive",
                "status": "Unreachable: our machines cannot connect to the city's archive server."}]}
    with open(a.out, "w") as f:
        json.dump(out, f, indent=1)
        f.write("\n")
    log(json.dumps({k: out[k] for k in ("ca", "rereads", "found")})[:2000])


if __name__ == "__main__":
    main()
