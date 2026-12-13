"""Iowa portal plan: host/title tables, gap against Chronicling America, size and cost estimates, and the staging
inputs for the Advantage scrape (same formats as Nebraska's data/portal/adv/). Reads the inventory run of
scripts/portal/iowa_inventory.py and, read only, the reading queue's CA index and done records. No network.

  python3 -I scripts/portal/iowa_plan.py --run DIR [--queue ~/.newspaper-queue] [--markers F --dir-hosts F]

Writes (repo-relative):
  data/sources/iowa_advantage_hosts.csv            every probed name that is not "not found" (+ class, archive name)
  data/sources/iowa_advantage_titles.csv           every title on the live older-platform hosts (+ newspaper flag,
                                                   town, county, pages 1870-1922, CA overlap and gap years)
  data/sources/iowa_advantage_title_years.csv.gz   pages per title-year (browse facets), 1870-1922
  data/sources/iowa_directory_matches.csv          the owner's directory map markers -> host found (or not)
  data/sources/iowa_newer_platform_archives.csv    archives only on *.historyarchives.online (Cloudflare): moved
                                                   hosts, directory links and markers with no older-platform host
  data/portal/adv_ia/titles.tsv                    adv_scrape.py inventory format (host, pub_id, title, y0, y1, pages)
  data/portal/adv_ia/iowa_digitized_newspapers.csv (host, title, town, county) as adv_scrape.py's sample() reads
  data/portal/adv_ia/gap_town_years.csv            town-years 1870-1922 with an Advantage paper and no CA issue
  data/portal/adv_ia/sample.tsv.gz                 adv_scrape.py sample format (monthly layers, gap first)
  data/portal/adv_ia/reading_titles.csv            rows for data/portal/reading_titles.csv (lccn adv<pub_id>)
  notes/iowa_sources_numbers.json                  the numbers quoted in notes/iowa_sources.md
"""
import argparse, collections, csv, gzip, json, math, os, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
Y0, Y1 = 1870, 1922
PAGES_PER_ISSUE = 8.0          # fallback when a title-year's issue count can't be inferred
OPEN_SHARE = 0.9               # share of gap town-decades the weekly fill opens (NE adv 0.99, CA Iowa 0.90)
REQ_MONTHLY, REQ_WEEKLY = 9.44, 8.09        # requests per issue, Nebraska adv (notes/weekly_portals_size.tsv)
SEC_PER_REQ = 1.25             # >= 1 s pace + answer time (adaptive pace, 2026-12-12)
STAGED_SHARE = 0.46            # NE adv: 3,494 staged of ~7,600 fetched issues (2026-12-12)
COST_PER_STAGED = 0.0125       # NE adv done records: mean $ per staged issue (reader + Haiku screen)
PAGES_STAGED_PER_ISSUE = 4669 / 3494
MB_PER_STAGED_PAGE = 4950 / 4669   # 1-bit PNG, NE adv staging
NON_NEWS = re.compile(r"(?i)\b(year ?books?|annuals?|census|director(y|ies)|plat ?books?|atlas|sectional map|maps?|"
                      r"cemetery|obituar(y|ies)|minutes|scrap ?books?|catalogs?|proceedings|church records|"
                      r"marriages?|births?|deaths?|photographs?|photos?|postcards?|history of|historical book|"
                      r"biographical|newsletters?|programs?|calendar|alumni|souvenir|artifacts|diar(y|ies)|"
                      r"past and present|assessor|docket|board of education|jubilee|exposition|statistics and "
                      r"biography|phone books?)\b")
COLLEGE = re.compile(r"(?i)\b(college|university|seminary|academy|high school|student|campus|collegian|cornellian|"
                     r"simpsonian|cosmos|royal purple|red and white|central ray|the ray)\b")
COLLEGE_HOSTS = {"coecollege", "cornellcollege", "centralcollege", "bvu", "morningside", "uiucollegian",
                 "northwestern", "drakelib", "simpson", "grinnell", "luther", "wartburg", "dordt", "graceland"}


def slug(s):
    s = re.sub(r"^\s*st\.?\s+", "saint ", (s or "").lower())
    return re.sub(r"[^a-z0-9]", "", s)


def rd(p, **k):
    op = gzip.open if str(p).endswith(".gz") else open
    with op(p, "rt", encoding="utf-8") as f:
        return list(csv.DictReader(f, **k))


def wr(p, rows, cols=None, delim=","):
    p = ROOT / p
    p.parent.mkdir(parents=True, exist_ok=True)
    cols = cols or list(rows[0])
    op = gzip.open if str(p).endswith(".gz") else open
    with op(p, "wt", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, cols, delimiter=delim, extrasaction="ignore", lineterminator="\n")
        w.writeheader(); w.writerows(rows)


TITLE_NOT_TOWN = {"western", "eastern", "northern", "southern", "central", "republican", "democrat", "union", "star",
                  "eagle", "news", "journal", "times", "call", "record", "banner", "observer", "herald", "enterprise",
                  "leader", "echo", "press", "weekly", "daily", "iowa", "the", "independent", "advocate", "gazette",
                  "tribune", "sun", "chief", "register", "reporter", "review", "county", "and", "argus", "free"}
HOST_NOISE = re.compile(r"(county|public|library|memorial|ia|iowa|pl)$")


def guess_town(title, host, gz):
    words = re.findall(r"[A-Za-z.]+", title)
    for n in range(min(3, len(words)), 0, -1):
        for i in range(len(words) - n + 1):
            ws = words[i:i + n]
            if all(w.lower().strip(".") in TITLE_NOT_TOWN for w in ws):
                continue
            if gz.get(slug(" ".join(ws))):
                return gz[slug(" ".join(ws))][0]["name"]
    h = host.split(".")[0]
    while True:
        h2 = HOST_NOISE.sub("", h)
        if h2 == h:
            break
        h = h2
    return gz[h][0]["name"] if gz.get(h) else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--queue", default=os.path.expanduser("~/.newspaper-queue"))
    ap.add_argument("--markers", default="")
    ap.add_argument("--dir-hosts", default="")
    a = ap.parse_args()
    run = Path(a.run)
    N = {}

    # ------------------------------------------------ gazetteer (IA)
    gz = collections.defaultdict(list)
    with gzip.open(ROOT / "data/national/gazetteer_gnis_us.csv.gz", "rt") as f:
        for r in csv.DictReader(f):
            if r["state"] == "IA":
                gz[slug(r["name"])].append(r)

    # ------------------------------------------------ hosts
    prior_names = set()
    if (ROOT / "data/sources/advantage_archives_iowa.csv").exists():
        prior_names = {r["site"].strip().lower() for r in rd(ROOT / "data/sources/advantage_archives_iowa.csv")}
    probe = rd(run / "probe.tsv", delimiter="\t")
    for r in probe:
        if r["status"] in ("401", "403"):
            r["class"] = "restricted"
    N["probed_names"] = len(probe)
    N["probe_classes"] = dict(collections.Counter(r["class"] for r in probe))
    titles = rd(run / "titles.tsv", delimiter="\t")
    tyears = rd(run / "title_years.tsv", delimiter="\t")
    by_host_state = collections.defaultdict(collections.Counter)
    for t in titles:
        for s in (t.get("state") or "").split(";"):
            if s:
                by_host_state[t["host"]][s] += 1

    def host_state(h):
        c = by_host_state.get(h)
        return c.most_common(1)[0][0] if c else ""
    hrows = []
    for r in probe:
        if r["class"] == "not_found":
            continue
        h = f"{r['name']}.advantage-preservation.com"
        st = host_state(h) if r["class"] == "live" else ""
        hrows.append(dict(name=r["name"], host=h, found_by=r["source"], http_status=r["status"], platform={
            "live": "older (advantage-preservation.com, no Cloudflare)", "moved_newer":
            "newer only (historyarchives.online, Cloudflare)", "restricted":
            "older, closed (401 login / 403 forbidden)"}.get(r["class"], r["class"]),
            klass=r["class"], redirect=r["location"], archive_name=r["site_title"], state_from_pages=st,
            n_titles=sum(1 for t in titles if t["host"] == h),
            n_titles_1870_1922=sum(1 for t in titles if t["host"] == h and t["in_period"] == "1"),
            probed=r["probed"]))

    # ------------------------------------------------ titles
    ty = collections.defaultdict(dict)
    for r in tyears:
        y = int(r["year"])
        ty[(r["host"], r["pub_id"])][y] = int(r["pages"])
    # CA: Iowa titles, town-years with issues (queue index, read only)
    cat = json.load(open(Path(a.queue) / "tasks/sources/titles/ca_titles.json"))
    ia_ca = {k: v for k, v in cat.items() if v.get("state") == "Iowa"}
    ca_ty = collections.Counter()
    ca_town_titles = collections.defaultdict(set)
    with gzip.open(Path(a.queue) / "tasks/sources/index_all_ca_1850_1922.tsv.gz", "rt") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            v = ia_ca.get(r["lccn"])
            if v:
                y = int(r["date"][:4])
                for c in v["city"].split(";"):         # "denison;dow city": the paper serves both towns
                    ca_ty[(slug(c), y)] += 1
                    ca_town_titles[slug(c)].add(r["lccn"])
    N["ca_iowa_titles"] = len(ia_ca)
    N["ca_iowa_towns_1870_1922"] = len({t for t, y in ca_ty if Y0 <= y <= Y1})
    N["ca_iowa_town_years_1870_1922"] = sum(1 for t, y in ca_ty if Y0 <= y <= Y1)

    trows, ty_rows = [], []
    for t in titles:
        key = (t["host"], t["pub_id"])
        yrs = {y: p for y, p in ty.get(key, {}).items() if Y0 <= y <= Y1}
        towns = [x for x in (t.get("towns") or "").split(";") if x]
        town_raw = towns[0] if towns else ""
        town = town_raw.replace("_", " ").replace("-", " ").strip()
        state = (t.get("state") or "").split(";")[0]
        named = bool(towns)
        if not named and t["in_period"] == "1" and t.get("browse_count"):
            # page files named like "scan_19180103_19191225_0047a" (no state/town): the host's state, and the town
            # from the title (longest run of words that is an Iowa place) or from the host name
            state = host_state(t["host"]) or ("iowa" if t["host"].split(".")[0] in prior_names
                                              or re.search(r"\bIowa\b", t["site_title"]) else "")
            town = guess_town(t["title"], t["host"], gz) if state == "iowa" else ""
        g = gz.get(slug(town), [])
        kind = ("not newspaper" if NON_NEWS.search(t["title"]) else
                "student/college paper" if (COLLEGE.search(t["title"]) or t["host"].split(".")[0] in COLLEGE_HOSTS)
                else "newspaper")
        span = int(t["y1"]) - int(t["y0"]) + 1
        thin = int(t["pages"]) < 100 or int(t["pages"]) / span < 50
        ca_years = sorted(y for y in yrs if ca_ty.get((slug(town), y)))
        gap_years = sorted(y for y in yrs if not ca_ty.get((slug(town), y)))
        trows.append(dict(host=t["host"], archive_name=t["site_title"], pub_id=t["pub_id"], title=t["title"],
                          y0=t["y0"], y1=t["y1"], pages=t["pages"], in_1870_1922=t["in_period"], state=state,
                          town=town.title(), county=(g[0]["county"] if g else ""), lat=(g[0]["lat"] if g else ""),
                          lon=(g[0]["lon"] if g else ""), language=t.get("language", ""), kind=kind,
                          thin=int(thin), pages_1870_1922=sum(yrs.values()), years_1870_1922=len(yrs),
                          first_year=min(yrs) if yrs else "", last_year=max(yrs) if yrs else "",
                          ca_town=int(slug(town) in ca_town_titles), page_names=("town/date" if named else
                                                                                  "scan names" if t.get("browse_count")
                                                                                  else ""), ca_years=len(ca_years), gap_years=len(gap_years)))
        for y, p in sorted(yrs.items()):
            ty_rows.append(dict(host=t["host"], pub_id=t["pub_id"], year=y, pages=p,
                                ca_issues_in_town=ca_ty.get((slug(town), y), 0)))

    for h in hrows:          # hosts whose page files carry no state: the state given to their titles above
        if h["klass"] == "live" and not h["state_from_pages"]:
            c = collections.Counter(r["state"] for r in trows if r["host"] == h["host"] and r["state"])
            if c:
                h["state_from_pages"] = c.most_common(1)[0][0]
    N["live_hosts_by_state"] = dict(collections.Counter(h["state_from_pages"] or "unknown" for h in hrows
                                                        if h["klass"] == "live"))

    # ------------------------------------------------ scope: Iowa newspapers with 1870-1922 pages
    mc = {slug(r["city"]) for r in rd(ROOT / "data/market_cities.csv") if r["state"] == "Iowa" and r["exclude"] == "1"}
    for r in trows:
        r["market_city"] = int(r["state"] == "iowa" and slug(r["town"]) in mc)
    N["market_city_titles_left_out"] = sum(1 for r in trows if r["market_city"] and r["pages_1870_1922"] > 0)
    # Iowa newspapers with pages 1870-1922, outside the market cities the CA reading also leaves out
    # (data/market_cities.csv exclude=1: Sioux City)
    use = [r for r in trows if r["state"] == "iowa" and r["kind"] != "not newspaper" and r["pages_1870_1922"] > 0
           and not r["market_city"]]
    news = [r for r in use if r["kind"] == "newspaper"]
    elig = [r for r in news if not r["thin"]]
    other_state = [r for r in trows if r["state"] and r["state"] != "iowa" and r["pages_1870_1922"]]
    N["titles_all"] = len(trows)
    N["titles_in_period_listed"] = sum(1 for r in trows if r["in_1870_1922"] == "1")
    N["titles_other_state_with_pages"] = len(other_state)
    N["other_states"] = dict(collections.Counter(r["state"] for r in other_state))
    N["newspapers_iowa_1870_1922"] = len(news)
    N["student_papers_iowa_1870_1922"] = len(use) - len(news)
    N["newspapers_eligible"] = len(elig)
    N["newspaper_hosts"] = len({r["host"] for r in news})
    N["newspaper_towns"] = len({r["town"] for r in news})
    N["newspaper_towns_no_ca_ever"] = len({r["town"] for r in news if not r["ca_town"]})
    N["newspaper_pages_1870_1922"] = sum(r["pages_1870_1922"] for r in news)
    N["newspaper_title_years"] = sum(r["years_1870_1922"] for r in news)
    tyk = {(x["host"], x["pub_id"]): x for x in news}
    town_years = collections.defaultdict(lambda: collections.defaultdict(int))
    for r in ty_rows:
        t = tyk.get((r["host"], r["pub_id"]))
        if t:
            town_years[t["town"]][int(r["year"])] += 1
    N["town_years"] = sum(len(v) for v in town_years.values())
    gap_ty = sorted((tw, y) for tw, v in town_years.items() for y in v if not ca_ty.get((slug(tw), y)))
    N["gap_town_years"] = len(gap_ty)
    N["gap_towns"] = len({tw for tw, _ in gap_ty})
    N["gap_paper_years"] = sum(town_years[tw][y] for tw, y in gap_ty)
    N["overlap_town_years_with_ca"] = N["town_years"] - N["gap_town_years"]
    dec = collections.Counter((y // 10 * 10) for _, y in gap_ty)
    N["gap_town_years_by_decade"] = dict(sorted(dec.items()))

    # ------------------------------------------------ size estimates (monthly sample + weekly fill)
    gapset = set(gap_ty)
    eligk = {(x["host"], x["pub_id"]) for x in elig}
    m_all = m_gap = pg_all = pg_gap = 0
    layers = collections.Counter()      # issues by claim layer: 1 one per paper-year, 2 quarterly, 3 other months
    best = collections.defaultdict(float)          # (town, year) -> issues of the town's fullest paper (gap years)
    for r in ty_rows:
        k = (r["host"], r["pub_id"])
        if k not in eligk:
            continue
        t = tyk[k]
        y, p = int(r["year"]), int(r["pages"])
        iss = p / PAGES_PER_ISSUE
        months = min(12.0, iss)
        ppi = p / iss if iss else PAGES_PER_ISSUE
        m_all += months; pg_all += months * ppi
        for L, v in ((1, min(1.0, months)), (2, min(3.0, max(0.0, months - 1))), (3, max(0.0, months - 4))):
            layers[L] += v
        if (t["town"], y) in gapset:
            m_gap += months; pg_gap += months * ppi
            best[(t["town"], y)] = max(best[(t["town"], y)], min(52.0, iss))
    w_extra = sum(max(0.0, b - min(12.0, b)) for b in best.values()) * OPEN_SHARE
    N["monthly_issues_by_layer"] = {L: round(v) for L, v in sorted(layers.items())}
    N["monthly_issues_by_layer_fetch_days"] = {L: round(v * REQ_MONTHLY * SEC_PER_REQ / 86400, 1)
                                               for L, v in sorted(layers.items())}
    N["monthly_issues_all"] = round(m_all)
    N["monthly_issues_gap"] = round(m_gap)
    N["monthly_pages_all"] = round(pg_all)
    N["weekly_fill_issues_gap"] = round(w_extra)
    for scope, mi, wi in (("gap", m_gap, w_extra), ("all", m_all, w_extra)):
        iss = mi + wi
        reqs = mi * REQ_MONTHLY + wi * REQ_WEEKLY
        N[f"plan_{scope}"] = dict(
            issues=round(iss), monthly=round(mi), weekly_fill=round(wi), requests=round(reqs),
            fetch_days_at_1_rps=round(reqs * SEC_PER_REQ / 86400, 1),
            staged_issues=round(iss * STAGED_SHARE),
            staged_pages=round(iss * STAGED_SHARE * PAGES_STAGED_PER_ISSUE),
            staged_gb=round(iss * STAGED_SHARE * PAGES_STAGED_PER_ISSUE * MB_PER_STAGED_PAGE / 1000, 1),
            reading_usd=round(iss * STAGED_SHARE * COST_PER_STAGED))
    N["assumptions"] = dict(pages_per_issue=PAGES_PER_ISSUE, open_share=OPEN_SHARE, req_monthly=REQ_MONTHLY,
                            req_weekly=REQ_WEEKLY, sec_per_req=SEC_PER_REQ, staged_share=STAGED_SHARE,
                            cost_per_staged_issue=COST_PER_STAGED)

    # ------------------------------------------------ directory markers (owner's browser copy)
    drows = []
    if a.markers:
        live_names = {r["name"]: r for r in hrows if r["state_from_pages"] in ("iowa", "")}   # not other states
        archive_of = collections.defaultdict(list)
        for r in live_names.values():
            archive_of[slug(re.sub(r"(?i)digital archives of (the )?|::.*", "", r["archive_name"]))].append(r["name"])
        dir_hosts = [re.match(r"https?://([a-z0-9-]+)\.", l).group(1) for l in open(a.dir_hosts) if l.strip()] \
            if a.dir_hosts else []
        for m in [l.strip() for l in open(a.markers) if l.strip()]:
            s = slug(m)
            town = slug(re.sub(r"(?i)\b(public|community|free|city|memorial|carnegie|township|library|historical|"
                               r"association|society|museum|genealogical|heritage|center|foundation|inc|the|of)\b",
                               " ", m))
            hit, how = [], ""
            if s in archive_of:
                hit, how = archive_of[s], "archive name"
            if not hit:
                for suf in ("", "ia", "iowa", "publiclibrary", "library", "historicalsociety", "county"):
                    if town + suf in live_names:
                        hit, how = [town + suf], "host name"; break
            if not hit:      # every word of the town part (>= 4 letters) in one host name: fondaandnewell -> newellfonda
                ws = [slug(w) for w in re.findall(r"[A-Za-z]+", re.sub(r"(?i)\b(public|community|free|city|memorial|"
                      r"carnegie|township|library|libraries|historical|association|society|museum|genealogical|"
                      r"heritage|center|foundation|inc|the|of|and|soc|county)\b", " ", m)) if len(w) >= 4]
                c = [n for n in live_names if ws and all(w in n for w in ws)]
                if c:
                    hit, how = c, "town words in host name"
            if not hit:
                c = [n for k, v in archive_of.items() if town and len(town) > 3 and town in k for n in v]
                if c:
                    hit, how = c, "town in archive name"
            if not hit:      # one word of the name is an (Iowa) host: "Cord Memorial Library in Danbury" -> danbury
                c = [slug(w) for w in re.findall(r"[A-Za-z]+", m) if len(w) >= 5 and slug(w) in live_names]
                if c:
                    hit, how = c[:1], "a word of the name is a host name"
            cls = ";".join(sorted({live_names[h]["klass"] for h in hit})) if hit else ""
            drows.append(dict(marker=m, matched_hosts=";".join(f"{h}.advantage-preservation.com" for h in hit),
                              how=how, platform=cls or "unmatched",
                              in_directory_first_page=";".join(h for h in dir_hosts if h in hit or h == town)))
        N["markers"] = len(drows)
        N["markers_matched"] = dict(collections.Counter(r["platform"] for r in drows))

    # ------------------------------------------------ newer platform (needs Advantage's permission past Cloudflare)
    nrows = []
    for r in hrows:
        if r["klass"] == "moved_newer":
            nrows.append(dict(archive=r["name"], newer_host=f"{r['name']}.historyarchives.online", evidence=
                              "older host answers 301 to the newer platform", older_platform="moved (301)"))
    have = {x["archive"] for x in nrows}
    live = {r["name"] for r in hrows if r["klass"] in ("live", "restricted")}
    if a.dir_hosts:
        for l in open(a.dir_hosts):
            m = re.match(r"https?://([a-z0-9-]+)\.", l.strip())
            if m and m.group(1) not in have and m.group(1) not in live:
                nrows.append(dict(archive=m.group(1), newer_host=f"{m.group(1)}.historyarchives.online", evidence=
                                  "linked by the directory; not found on the older platform", older_platform="none"))
                have.add(m.group(1))
    for d in drows:
        if d["platform"] == "unmatched":
            nrows.append(dict(archive=d["marker"], newer_host="", evidence="directory map marker; no host found on "
                              "the older platform under its name or town (newer-only, or a name we did not guess)",
                              older_platform="none found"))
    N["newer_platform_archives"] = dict(collections.Counter(x["older_platform"] for x in nrows))

    # ------------------------------------------------ write
    wr("data/sources/iowa_newer_platform_archives.csv", nrows)
    wr("data/sources/iowa_advantage_hosts.csv", hrows)
    wr("data/sources/iowa_advantage_titles.csv", trows)
    wr("data/sources/iowa_advantage_title_years.csv.gz", ty_rows)
    if drows:
        wr("data/sources/iowa_directory_matches.csv", drows)
    wr("data/portal/adv_ia/titles.tsv", [dict(host=t["host"], pub_id=t["pub_id"], title=t["title"], y0=t["y0"],
                                              y1=t["y1"], pages=t["pages"]) for t in use],
       ["host", "pub_id", "title", "y0", "y1", "pages"], "\t")
    wr("data/portal/adv_ia/iowa_digitized_newspapers.csv",
       [dict(host=t["host"], title=t["title"], town=t["town"], county=t["county"], kind=t["kind"]) for t in use])
    wr("data/portal/adv_ia/gap_town_years.csv", [dict(town=tw, year=y, papers=town_years[tw][y]) for tw, y in gap_ty])
    units = []
    for t in elig:
        for y in range(max(Y0, int(t["y0"])), min(Y1, int(t["y1"])) + 1):
            if not ty.get((t["host"], t["pub_id"]), {}).get(y):
                continue          # the facets show no page that year: no unit (Nebraska made empty units here)
            g = int((t["town"], y) in gapset)
            for m in range(1, 13):
                layer = 1 if m == 10 else 2 if m in (1, 4, 7) else 3
                units.append(dict(unit=f"Padv_{t['host'].split('.')[0]}_{t['pub_id']}_{y}{m:02d}", host=t["host"],
                                  pub_id=t["pub_id"], title=t["title"], town=t["town"], year=y, month=m, layer=layer,
                                  gap=g, title_pages=t["pages"]))
    units.sort(key=lambda u: (u["layer"], -u["gap"], u["year"], u["host"], u["pub_id"], u["month"]))
    N["sample_units"] = len(units)
    N["sample_units_gap"] = sum(u["gap"] for u in units)
    wr("data/portal/adv_ia/sample.tsv.gz", units, None, "\t")
    rt = []
    for t in sorted(use, key=lambda t: int(t["pub_id"])):
        rt.append(dict(lccn=f"adv{t['pub_id']}", title=t["title"], state="Iowa", city=t["town"].lower(),
                       county=t["county"].lower(), lat=t["lat"], lon=t["lon"],
                       language=(t["language"] or "english").split(";")[0].title(), first_issue="", last_issue="",
                       issue_count="", site="adv", host=t["host"], source_title_id=t["pub_id"],
                       source_title=t["title"]))
    wr("data/portal/adv_ia/reading_titles.csv", rt)
    (ROOT / "notes").mkdir(exist_ok=True)
    json.dump(N, open(ROOT / "notes/iowa_sources_numbers.json", "w"), indent=1)
    print(json.dumps(N, indent=1))


if __name__ == "__main__":
    main()
