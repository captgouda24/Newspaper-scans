"""Host list and title inventory of Advantage Archives' OLDER platform (*.advantage-preservation.com) in every state.
Metadata only: home pages, one browse page and the browse year facets per title; never a page image or PDF.

  python3 -I scripts/portal/adv_inventory.py candidates --out DIR [--known F ...] [--skip-probe RUN/probe.tsv ...]
        candidate host names, in probe order -> DIR/candidates.tsv
  python3 -I scripts/portal/adv_inventory.py run --out DIR [--hours H] [--probe-hours P] [--pace S]
        1. probe the "known" candidates (one GET of https://<name>.advantage-preservation.com/, redirects not
           followed), 2. titles of every live host, 3. probe the other candidates (until --probe-hours),
        4. titles of the hosts found in 3. Resumable: rows already in DIR/probe.tsv, DIR/titles.tsv are skipped.
  python3 -I scripts/portal/adv_inventory.py build --runs DIR [DIR ...] [--out data/portal/adv]
        offline: merge runs (this script's, and scripts/portal/iowa_inventory.py's on claude/iowa-sources, same
        file formats) -> data/portal/adv/hosts.csv, titles_all.tsv, title_years.tsv.gz (see data/MANIFEST.md)

Rules (owner, 2026-12-13: scrape what is not behind something that prevents us): robots.txt of the older platform
names only Twitterbot; no bot check there. The newer platform (*.historyarchives.online, Cloudflare Turnstile) is never
requested: a host that 301s there is recorded as "moved" and left. One request at a time, >= --pace s apart (default 3;
the probe GETs, a 302 of a few hundred bytes, --probe-pace, default 3 as well), User-Agent of the project; 429 or a
403 (3 in a row while probing: IIS answers 403 for one disabled site) stops the run.

Probe classes (tested 2026-12-13, as iowa_inventory.py):
  200                                  live (an older-platform archive; its home page lists its titles)
  302 -> /Error/WebsiteNotFound         gone / never existed
  301 -> <name>.historyarchives.online  moved to the newer platform (skipped: Turnstile)
  401 / 403                             closed (login / IIS forbidden)
Titles: every title on a live host's home page (name, publication id, years, pages); for titles overlapping the study's years
(scripts/markets/years.py: no lower bound, up to 1922: the railroad study's before-periods) the first browse page
(/search?t=<id>&i=t&bcn=1: state, town and language from the page file names) and the browse year facets
(POST /SearchResults/BrowseLeftSection, as the site's own page does: pages per year).
"""
import argparse, csv, gzip, html, json, os, re, ssl, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UA = "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"


def _study_years():
    """(MARKET_YEAR_MIN, MARKET_YEAR_MAX) of scripts/markets/years.py (no lower bound in practice since 2026-12-13:
    the railroad study's before-periods), loaded by path (scripts run with -I)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("market_years", ROOT / "scripts" / "markets" / "years.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.MARKET_YEAR_MIN, m.MARKET_YEAR_MAX


Y_LO, Y_HI = _study_years()
DOMAIN = "advantage-preservation.com"
STATES = {"AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
          "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia",
          "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
          "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan",
          "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
          "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
          "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
          "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas",
          "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin",
          "WY": "Wyoming"}
STATE_SLUG = {re.sub(r"[^a-z]", "_", v.lower()): k for k, v in STATES.items()}      # "new_york" -> NY
# probe order of the place names: Advantage's home region and the project's focus first (markets in the Plains and
# Midwest), then the rest; Iowa is done by iowa_inventory.py (claude/iowa-sources)
PLACE_STATES = ["NE", "KS", "IL", "MN", "SD", "ND", "MO", "WI", "OH", "IN", "MI", "CO", "OK", "MT", "WY", "KY", "TX",
                "PA", "NY", "MA", "CT", "NJ", "ME", "NH", "VT", "RI", "MD", "VA", "WV", "TN", "AR", "LA", "MS", "AL",
                "GA", "SC", "NC", "FL", "DE", "ID", "UT", "NV", "WA", "OR", "CA", "AZ", "NM", "AK", "HI", "DC"]

_last = [0.0]
PACE = [3.0]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


OPENER = urllib.request.build_opener(NoRedirect, urllib.request.HTTPSHandler(context=ssl.create_default_context()))


class Stop(Exception):
    pass


_403 = [0]


def req(url, data=None, tries=3, probe=False, pace=None):
    """(status, location, body) of one request, paced (a request starts >= pace s after the previous answer);
    redirects are not followed. Probe: a 403 is one host's answer, the run stops after 3 in a row; else 403/429 stop."""
    for k in range(tries):
        wait = _last[0] + (pace or PACE[0]) - time.time()
        if wait > 0:
            time.sleep(wait)
        r = urllib.request.Request(url, data=data, headers={"User-Agent": UA})
        try:
            with OPENER.open(r, timeout=60) as f:
                _403[0] = 0
                return f.status, f.headers.get("Location", ""), f.read()
        except urllib.error.HTTPError as e:
            if e.code == 403 and probe:
                _403[0] += 1
                if _403[0] >= 3:
                    raise Stop(f"3 x 403 in a row, last {url}")
                return 403, "", b""
            if e.code == 429 or e.code == 403:
                raise Stop(f"{e.code} on {url}")
            if e.code >= 500 and k < tries - 1:
                time.sleep(15 * (k + 1)); continue
            return e.code, e.headers.get("Location", ""), (e.read() if e.code < 400 else b"")
        except Exception as e:      # timeouts, resets
            if k < tries - 1:
                time.sleep(15 * (k + 1)); continue
            return -1, str(e)[:120], b""
        finally:
            _last[0] = time.time()


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, file=sys.stderr, flush=True)


def slug(s):
    s = re.sub(r"^\s*st\.?\s+", "saint ", (s or "").lower())
    return re.sub(r"[^a-z0-9]", "", s)


# ---------------------------------------------------------------- candidates
def candidates(out, known, skip, places, counties):
    """Probe order: known names (lists of hosts / names from earlier work), state hubs, county names, then the bare
    names of incorporated places (Census 2020 gazetteer) by PLACE_STATES. Names probed elsewhere today (--skip-probe,
    e.g. the Iowa run) are left out; their results are merged by `build`."""
    done = set()
    for f in skip:
        with open(f) as fh:
            done |= {r["name"] for r in csv.DictReader(fh, delimiter="\t")}
    cands = {}

    def add(n, why, st=""):
        n = n.strip().lower()
        if n and re.fullmatch(r"[a-z0-9-]+", n) and n not in cands and n not in done:
            cands[n] = (why, st)
    for f in known:
        for line in open(f):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            st = parts[0] if len(parts) > 1 and parts[0].upper() in STATES else ""
            for p in parts[1:] if st else parts:
                m = re.match(r"(?:https?://)?([a-z0-9-]+)\.(?:advantage-preservation\.com|historyarchives\.online)", p)
                add(m.group(1) if m else p, "known", st)
    for ab, name in STATES.items():
        for n in (ab.lower() + "archives", slug(name) + "archives", slug(name)):
            add(n, "hub", ab)
    cty = {}
    with open(counties, encoding="latin-1") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            r = {k.strip(): v.strip() for k, v in r.items()}
            nm = re.sub(r"\s+(County|Parish|Borough|Census Area|City and Borough|Municipality)$", "", r["NAME"])
            cty.setdefault(r["USPS"], []).append(nm)
    for ab in PLACE_STATES:
        for nm in cty.get(ab, []):
            add(slug(nm) + "county", "county", ab)
    pl = {}
    with open(places, encoding="latin-1") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            r = {k.strip(): v.strip() for k, v in r.items()}
            if r["FUNCSTAT"] != "A":
                continue
            nm = re.sub(r"\s+(city|town|village|borough|township|municipality|city and borough|plantation|"
                        r"\(balance\)|unified government|metropolitan government|consolidated government)+.*$", "",
                        r["NAME"])
            pl.setdefault(r["USPS"], []).append(nm)
    for ab in PLACE_STATES:
        for nm in pl.get(ab, []):
            add(slug(nm), "place", ab)
    with open(Path(out) / "candidates.tsv", "w") as fh:
        fh.write("name\tsource\tstate\n")
        for n, (why, st) in cands.items():
            fh.write(f"{n}\t{why}\t{st}\n")
    c = {}
    for why, _ in cands.values():
        c[why] = c.get(why, 0) + 1
    log(f"{len(cands)} candidate names {c} ({len(done)} probed elsewhere left out)")


# ---------------------------------------------------------------- probe
def classify(code, loc):
    if code == 200:
        return "live"
    if code == 301 and "historyarchives.online" in loc:
        return "moved_newer"
    if code == 302 and "WebsiteNotFound" in loc:
        return "not_found"
    if code in (401, 403):
        return "restricted"
    return "other"


PROBE_COLS = ["name", "source", "status", "location", "class", "site_title", "probed"]


def probe(out, which, t_end, probe_pace):
    out = Path(out); (out / "home").mkdir(exist_ok=True)
    pf = out / "probe.tsv"
    done = set()
    if pf.exists():
        with open(pf) as f:
            done = {r["name"] for r in csv.DictReader(f, delimiter="\t")}
    with open(out / "candidates.tsv") as f:
        todo = [r for r in csv.DictReader(f, delimiter="\t") if r["name"] not in done and which(r)]
    log(f"probe: {len(done)} done, {len(todo)} to go")
    new = not pf.exists()
    n = 0
    with open(pf, "a") as f:
        if new:
            f.write("\t".join(PROBE_COLS) + "\n")
        for i, r in enumerate(todo):
            if t_end and time.time() > t_end:
                log(f"probe: time is up after {n} ({len(todo) - n} left)"); return False
            nm = r["name"]
            code, loc, body = req(f"https://{nm}.{DOMAIN}/", probe=True, pace=probe_pace)
            cls = classify(code, loc)
            t = ""
            if code == 200:
                (out / "home" / f"{nm}.html").write_bytes(body)
                m = re.search(rb"<title>([^<]*)", body)
                t = html.unescape(m.group(1).decode("utf-8", "replace")).strip().rstrip(":").strip() if m else ""
                t = re.sub(r"\s+", " ", t)
            f.write(f"{nm}\t{r['source']}\t{code}\t{loc}\t{cls}\t{t}\t{time.strftime('%Y-%m-%d')}\n"); f.flush()
            n += 1
            if cls != "not_found":
                log(f"{nm}: {code} {cls} {loc} {t}")
            if i % 200 == 0:
                log(f"probe: {i}/{len(todo)}")
    return True


# ---------------------------------------------------------------- titles
RX1 = (r"BindUrl\('((?:[^'\\]|\\.)*)','([\d,]+)',null,null,null,null\)\">[^<]*<br />\s*"
       r"<label[^>]*>([\d,]+)&nbsp;Pages<br />(\d{4})-(\d{4})")
RX2 = (r"BindUrl\('((?:[^'\\]|\\.)*)','([\d,]+)',null,null,null,null\)\">[^<]*<br />\s*"
       r"<span>\s*&#40;(\d{4})-(\d{4})&#41;\s*&nbsp;\s*([\d,]+)\s*Pages")


def home_titles(s):
    """[{pub_id, title, y0, y1, pages}] of a home page (the two layouts of the older platform)."""
    found, seen = [], set()
    for m in re.finditer(RX1, s):
        found.append((m.group(1), m.group(2), m.group(4), m.group(5), m.group(3)))
    for m in re.finditer(RX2, s):
        found.append(m.groups())
    out = []
    for name, pid, y0, y1, pages in found:
        if pid in seen:
            continue
        seen.add(pid)
        out.append(dict(pub_id=pid, title=html.unescape(name).replace("\\'", "'"), y0=int(y0), y1=int(y1),
                        pages=int(pages.replace(",", ""))))
    return out


def fn_place(fn_tail):
    """(state abbr, town) from the part of a page file name after "_usa_" and before the date: "<state>_<town>";
    multi-word states ("new_york_albany", "north_dakota_minot") matched against the state list."""
    for s, ab in sorted(STATE_SLUG.items(), key=lambda kv: -len(kv[0])):
        if fn_tail == s or fn_tail.startswith(s + "_"):
            return ab, fn_tail[len(s) + 1:]
    p = fn_tail.split("_", 1)
    return "", (p[1] if len(p) > 1 else "")


def browse_meta(host, pid):
    """(status, states, towns, languages, first page date, result count, page-name kind) from the first browse page
    of a title. Kind "scan": page files named scan_<from>_<to>_<n> (no state, town or issue date: adv_scrape.py's month
    browse cannot tell their issues apart, so they are not sampled)."""
    code, _, body = req(f"https://{host}/search?t={pid}&i=t&bcn=1")
    s = html.unescape(html.unescape(body.decode("utf-8", "replace")))
    fns = re.findall(r"fn=[^\"&]*?_usa_(.*?)_(\d{8})_([a-z]+)_(\d+)[&\"]", s)
    m = re.search(r'name="BrowseResultCount" type="hidden" value="(\d+)"', s)
    places = [fn_place(x[0]) for x in fns]
    states = sorted({p[0] for p in places if p[0]}); towns = sorted({p[1] for p in places if p[1]})
    langs = sorted({x[2] for x in fns}); dates = sorted(x[1] for x in fns)
    kind = "town/date" if fns else ("scan" if re.search(r"fn=scan_\d", s) else "")
    return code, ";".join(states), ";".join(towns), ";".join(langs), (dates[0] if dates else ""), \
        (int(m.group(1)) if m else ""), kind


def browse_years(host, pid):
    """{year: pages} from the browse facets (POST /SearchResults/BrowseLeftSection, as the site's own page does)."""
    q = f"t={pid}&i=t&bcn=1"
    data = urllib.parse.urlencode({"IsBrowse": "1", "Qstr": urllib.parse.quote(q, safe=""),
                                   "Rurl": urllib.parse.quote("/search?" + q, safe="")}).encode()
    code, _, body = req(f"https://{host}/SearchResults/BrowseLeftSection", data=data)
    s = re.sub(r"<[^>]*>", " ", body.decode("utf-8", "replace"))
    s = re.sub(r"\s+", " ", s)
    i = s.find("Browse By Year")
    yrs = {}
    if i >= 0:
        for y, p in re.findall(r"\b(1[6-9]\d\d|20\d\d) ([\d,]+)&nbsp;Pages", s[i:]):
            yrs[int(y)] = int(p.replace(",", ""))
    return code, yrs


TITLE_COLS = ["host", "site_title", "pub_id", "title", "y0", "y1", "pages", "in_period", "state", "towns", "language",
              "first_hit", "browse_count", "pages_in_period", "years_in_period", "page_names"]


def titles(out, t_end):
    out = Path(out)
    with open(out / "probe.tsv") as f:
        live = [r for r in csv.DictReader(f, delimiter="\t") if r["class"] == "live"]
    tf, yf = out / "titles.tsv", out / "title_years.tsv"
    done, hosts_done = set(), set()
    if tf.exists():
        with open(tf) as f:
            for r in csv.DictReader(f, delimiter="\t"):
                done.add((r["host"], r["pub_id"])); hosts_done.add(r["host"])
    newt, newy = not tf.exists(), not yf.exists()
    with open(tf, "a") as ft, open(yf, "a") as fy:
        wt = csv.DictWriter(ft, TITLE_COLS, delimiter="\t")
        if newt:
            wt.writeheader()
        if newy:
            fy.write("host\tpub_id\tyear\tpages\n")
        for k, r in enumerate(live):
            host = f"{r['name']}.{DOMAIN}"
            s = (out / "home" / f"{r['name']}.html").read_bytes().decode("utf-8", "replace")
            ts = home_titles(s)
            if host in hosts_done and all((host, t["pub_id"]) in done for t in ts):
                continue
            log(f"[{k + 1}/{len(live)}] {host}: {len(ts)} titles")
            for t in ts:
                if (host, t["pub_id"]) in done:
                    continue
                if t_end and time.time() > t_end:
                    log("titles: time is up"); return False
                inp = t["y0"] <= Y_HI and t["y1"] >= Y_LO
                row = dict(host=host, site_title=r["site_title"], **t, in_period=int(inp))
                if inp and "," not in t["pub_id"]:
                    _, st, towns, lang, first, cnt, kind = browse_meta(host, t["pub_id"])
                    _, yrs = browse_years(host, t["pub_id"])
                    py = {y: p for y, p in yrs.items() if Y_LO <= y <= Y_HI}
                    row.update(state=st, towns=towns, language=lang, first_hit=first, browse_count=cnt,
                               pages_in_period=sum(py.values()), years_in_period=len(py), page_names=kind)
                    for y, p in sorted(yrs.items()):
                        fy.write(f"{host}\t{t['pub_id']}\t{y}\t{p}\n")
                    fy.flush()
                wt.writerow(row); ft.flush()
                done.add((host, t["pub_id"]))
    log("titles: finished")
    return True


def iowa_run(out, branch_files):
    """A run directory in this script's format from the Iowa inventory committed on claude/iowa-sources
    (data/sources/iowa_advantage_{probe.tsv.gz, titles.csv, title_years.csv.gz}, read from BRANCH_FILES): probe.tsv,
    titles.tsv (state slug + town as iowa_inventory.py read them; pages/years 1870-1922), title_years.tsv."""
    src, out = Path(branch_files), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with gzip.open(src / "iowa_advantage_probe.tsv.gz", "rt") as f, open(out / "probe.tsv", "w") as g:
        g.write(f.read())
    rows = list(csv.DictReader(open(src / "iowa_advantage_titles.csv", encoding="utf-8")))
    with open(out / "titles.tsv", "w", encoding="utf-8") as f:
        w = csv.DictWriter(f, TITLE_COLS, delimiter="\t", lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow(dict(host=r["host"], site_title=r["archive_name"], pub_id=r["pub_id"], title=r["title"],
                            y0=r["y0"], y1=r["y1"], pages=r["pages"], in_period=r["in_1870_1922"],
                            state=r["state"], towns=(r["town"] or "").lower().replace(" ", "_"),
                            language=r["language"], first_hit="", browse_count="1" if r["state"] else "",
                            pages_in_period=r["pages_1870_1922"], years_in_period=r["years_1870_1922"],
                            page_names="scan" if "scan" in (r.get("page_names") or "") else (r.get("page_names") or "")))
    with gzip.open(src / "iowa_advantage_title_years.csv.gz", "rt") as f, open(out / "title_years.tsv", "w") as g:
        g.write("host\tpub_id\tyear\tpages\n")
        for r in csv.DictReader(f):
            g.write(f"{r['host']}\t{r['pub_id']}\t{r['year']}\t{r['pages']}\n")
    log(f"iowa run: {len(rows)} titles -> {out}")


def extra_titles(out, iowa_runs, t_end):
    """Titles of the Iowa run (its window: 1870-1922) that start before 1870 (their earlier years: browse facets
    again), lie wholly before 1870 (browse page + facets), or whose state iowa_inventory.py split ("new" + "york_...":
    browse page again). Written to this run's titles.tsv / title_years.tsv; `build` takes this run's rows first."""
    out = Path(out)
    tf, yf = out / "titles.tsv", out / "title_years.tsv"
    done = set()
    if tf.exists():
        with open(tf) as f:
            done = {(r["host"], r["pub_id"]) for r in csv.DictReader(f, delimiter="\t")}
    todo = []
    for run in iowa_runs:
        with open(Path(run) / "titles.tsv") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                if "," in r["pub_id"] or (r["host"], r["pub_id"]) in done or int(r["y1"]) < Y_LO:
                    continue
                if int(r["y0"]) < 1870 or (r["state"] and r["state"] not in STATE_SLUG):
                    todo.append(r)
    log(f"Iowa-run titles to complete: {len(todo)}")
    with open(tf, "a") as ft, open(yf, "a") as fy:
        wt = csv.DictWriter(ft, TITLE_COLS, delimiter="\t")
        if ft.tell() == 0:
            wt.writeheader()
        if fy.tell() == 0:
            fy.write("host\tpub_id\tyear\tpages\n")
        for r in todo:
            if t_end and time.time() > t_end:
                return False
            _, st, towns, lang, first, cnt, kind = browse_meta(r["host"], r["pub_id"])
            _, yrs = browse_years(r["host"], r["pub_id"])
            py = {y: p for y, p in yrs.items() if Y_LO <= y <= Y_HI}
            row = {k: r[k] for k in ("host", "site_title", "pub_id", "title", "y0", "y1", "pages")}
            row.update(in_period=1, state=st, towns=towns, language=lang, first_hit=first, browse_count=cnt,
                       pages_in_period=sum(py.values()), years_in_period=len(py), page_names=kind)
            wt.writerow(row); ft.flush()
            for y, p in sorted(yrs.items()):
                fy.write(f"{r['host']}\t{r['pub_id']}\t{y}\t{p}\n")
            fy.flush()
    return True


def run(a):
    PACE[0] = max(3.0, a.pace)
    t0 = time.time()
    t_end = t0 + a.hours * 3600 if a.hours else None
    p_end = t0 + a.probe_hours * 3600 if a.probe_hours else t_end
    log(f"run: pace {PACE[0]} s (probes {a.probe_pace} s), until {time.strftime('%H:%M', time.localtime(t_end)) if t_end else '-'}")
    try:
        probe(a.out, lambda r: r["source"] in ("known", "hub"), t_end, a.probe_pace)
        titles(a.out, t_end)
        extra_titles(a.out, a.iowa_runs, t_end)
        probe(a.out, lambda r: True, min(x for x in (p_end, t_end) if x) if (p_end or t_end) else None, a.probe_pace)
        titles(a.out, t_end)
    except Stop as e:
        log(f"STOPPED: {e}"); sys.exit(75)
    log("run: finished")


# ---------------------------------------------------------------- build (offline)
def read_tsv(p):
    with open(p, encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def fix_iowa_state(r):
    """iowa_inventory.py parsed "<state>_<town>" with one-word states ("new" + "york_albany"): repair."""
    if not r.get("state"):
        return "", r.get("towns", "")
    sts, tws = r["state"].split(";"), (r.get("towns") or "").split(";")
    out_s, out_t = set(), set()
    for s in sts:
        if s in STATE_SLUG:
            out_s.add(STATE_SLUG[s])
            out_t |= {t for t in tws if t}
        else:
            for t in tws:
                ab, town = fn_place(f"{s}_{t}")
                if ab:
                    out_s.add(ab); out_t.add(town)
    return ";".join(sorted(out_s)), ";".join(sorted(out_t))


def in_window(r):
    """1 if the title's years meet this code's window (scripts/markets/years.py), not the run's (Iowa: 1870-1922)."""
    try:
        return int(int(r["y0"]) <= Y_HI and int(r["y1"]) >= Y_LO)
    except (KeyError, ValueError, TypeError):
        return int(r.get("in_period") or 0)


def build(a):
    """Merge the runs into data/portal/adv/hosts.csv, titles_all.tsv, title_years.tsv.gz (offline)."""
    import collections
    import adv_places as AP     # noqa: E402 (town / county / coordinates, CA match)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    probes, trows, yrows, cand_st = {}, {}, {}, {}
    for run in a.runs:
        run = Path(run)
        if (run / "candidates.tsv").exists():       # the state a candidate name was made for (known lists, hubs,
            for r in read_tsv(run / "candidates.tsv"):  # counties, places): for hosts whose titles were not read
                if r.get("state"):
                    cand_st.setdefault(r["name"], r["state"])
        iowa = (run / "IOWA_RUN").exists() or ((run / "candidates.tsv").exists() and
                                                  "state" not in open(run / "candidates.tsv").readline())
        for r in read_tsv(run / "probe.tsv"):
            if r["class"] == "not_found":
                continue
            r["found_by"] = ("iowa_inventory:" if iowa else "") + r["source"]
            probes[r["name"]] = r
        if (run / "titles.tsv").exists():
            for r in read_tsv(run / "titles.tsv"):
                if iowa:
                    r["state"], r["towns"] = fix_iowa_state(r)
                    if "pages_1870_1922" in r:
                        r["pages_in_period"], r["years_in_period"] = r.pop("pages_1870_1922"), r.pop("years_1870_1922")
                k = (r["host"], r["pub_id"])
                if k not in trows or trows[k].get("meta") == "home" or (r.get("browse_count") and
                                                                         not trows[k].get("browse_count")):
                    trows[k] = r
        # titles of live hosts whose metadata was not fetched (the run stopped before them): the home page's list
        # (title, first and last year, pages), meta "home"; no state, towns or year facets, so not sampled
        for nm, p in probes.items():
            hp = run / "home" / f"{nm}.html"
            if p["class"] != "live" or not hp.exists():
                continue
            host = f"{nm}.{DOMAIN}"
            for t in home_titles(hp.read_bytes().decode("utf-8", "replace")):
                if (host, t["pub_id"]) not in trows:
                    trows[(host, t["pub_id"])] = dict(host=host, site_title=p["site_title"], **t, meta="home",
                                                      in_period=int(t["y0"] <= Y_HI and t["y1"] >= Y_LO))
        if (run / "title_years.tsv").exists():
            for r in read_tsv(run / "title_years.tsv"):
                yrows[(r["host"], r["pub_id"], int(r["year"]))] = int(r["pages"])
    # host state: the most frequent state of its titles' page file names
    hstate = collections.defaultdict(collections.Counter)
    htown = collections.defaultdict(collections.Counter)
    for (h, _), r in trows.items():
        for s in (r.get("state") or "").split(";"):
            if s:
                hstate[h][s] += 1
        for t in (r.get("towns") or "").split(";"):
            if t:
                htown[h][t] += int(r.get("pages_in_period") or 0) + 1
    hosts = []
    for nm, r in sorted(probes.items()):
        h = f"{nm}.{DOMAIN}"
        st = (hstate[h].most_common(1)[0][0] if hstate[h] else cand_st.get(nm)
              or AP.state_guess(nm, r.get("site_title", "")))
        if not st and r["found_by"].split(":")[-1] in ("prior_list", "directory_host", "directory_name"):
            st = "IA"           # Iowa run: from the earlier Iowa list or the owner's copy of the Iowa directory
        town = htown[h].most_common(1)[0][0].replace("_", " ") if htown[h] else ""
        g = AP.place(town, st) if town and st else {}
        if not g and st:
            g = AP.place_fallback(r.get("site_title", ""), town, h, st)
        hosts.append({"name": nm, "host": h, "class": r["class"], "http_status": r["status"],
                      "redirect": r["location"] if r["class"] != "live" else "", "site_title": r["site_title"],
                      "state": st, "town": (g.get("name") or town.title()) if town else "",
                      "county": g.get("county", ""), "lat": g.get("lat", ""), "lon": g.get("lon", ""),
                      "n_titles": sum(1 for (hh, _) in trows if hh == h),
                      "n_titles_in_period": sum(1 for (hh, _), t in trows.items() if hh == h and in_window(t)),
                      "found_by": r["found_by"], "probed": r["probed"]})
    with open(out / "hosts.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(hosts[0]))
        w.writeheader(); w.writerows(hosts)
    hs = {x["host"]: x for x in hosts}
    rows = []
    for (h, pid), r in sorted(trows.items()):
        inp = in_window(r)
        if inp and r.get("meta") != "home" and r.get("browse_count") in (None, "") and not r.get("towns"):
            r["meta"] = "home"      # in the window now, but its metadata was not read (outside the run's window)
        st = (r.get("state") or "").split(";")[0] or hs.get(h, {}).get("state", "")
        towns = [t for t in (r.get("towns") or "").split(";") if t]
        town = towns[0].replace("_", " ") if towns else ""
        g = AP.place(town, st) if town and st else {}
        if not g and st:            # no page file names (title outside the window) or an unknown town: the host's
            hh = hs.get(h, {})
            g = {"name": hh.get("town", ""), "county": hh.get("county", ""), "lat": hh.get("lat", ""),
                 "lon": hh.get("lon", ""), "approx": "host"} if hh.get("lat") and not town else {}
            if not g:               # title words, host name, county mean (adv_places.place_fallback)
                g = AP.place_fallback(r["title"], town or hh.get("town", ""), h, st)
            town = town or hh.get("town", "")
        py = {y: p for (hh, pp, y), p in yrows.items() if hh == h and pp == pid and Y_LO <= y <= Y_HI}
        ca = AP.ca_match(r["title"], g.get("name") or town, st) if st else None
        rows.append({"host": h, "pub_id": pid, "title": r["title"], "y0": r["y0"], "y1": r["y1"], "pages": r["pages"],
                     "in_period": inp, "state": STATES.get(st, ""), "st": st,
                     "town": g.get("name") or town.title(), "county": g.get("county", ""), "lat": g.get("lat", ""),
                     "lon": g.get("lon", ""), "place_src": g.get("approx", "gnis") if g else "",
                     "language": r.get("language", ""), "newspaper": int(AP.is_newspaper(r["title"])),
                     "pages_in_period": sum(py.values()) if py else (r.get("pages_in_period") or 0),
                     "years_in_period": len(py) if py else (r.get("years_in_period") or 0),
                     "pages_pre1870": sum(p for y, p in py.items() if y < 1870),
                     "page_names": r.get("page_names", ""),
                     "meta": r.get("meta") or "browse",     # browse: fetched title metadata; home: home page list only
                     "ca_lccn": ca[0] if ca else "", "ca_title": ca[1] if ca else "",
                     "ca_years": ca[2] if ca else ""})
    cols = list(rows[0])
    with open(out / "titles_all.tsv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, cols, delimiter="\t", lineterminator="\n")
        w.writeheader(); w.writerows(rows)
    with gzip.open(out / "title_years.tsv.gz", "wt", encoding="utf-8") as f:
        f.write("host\tpub_id\tyear\tpages\n")
        for (h, pid, y), p in sorted(yrows.items()):
            f.write(f"{h}\t{pid}\t{y}\t{p}\n")
    c = collections.Counter((x["state"], x["class"]) for x in hosts)
    log(f"build: {len(hosts)} hosts {dict(collections.Counter(x['class'] for x in hosts))}, {len(rows)} titles, "
        f"{len(yrows)} title-years")
    print(json.dumps({f"{s}|{k}": v for (s, k), v in sorted(c.items())}))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("candidates")
    c.add_argument("--out", required=True)
    c.add_argument("--known", nargs="*", default=[])
    c.add_argument("--skip-probe", nargs="*", default=[])
    c.add_argument("--places", required=True, help="Census 2020 gazetteer places (2020_Gaz_place_national.txt)")
    c.add_argument("--counties", default=str(ROOT / "data/raw/census/2020_Gaz_counties_national.txt"))
    r = sub.add_parser("run")
    r.add_argument("--out", required=True)
    r.add_argument("--hours", type=float, default=0)
    r.add_argument("--probe-hours", type=float, default=0)
    r.add_argument("--pace", type=float, default=3.0)
    r.add_argument("--probe-pace", type=float, default=3.0)
    r.add_argument("--iowa-runs", nargs="*", default=[])
    i = sub.add_parser("iowa-run")
    i.add_argument("--out", required=True)
    i.add_argument("--files", required=True, help="folder with claude/iowa-sources' data/sources/iowa_advantage_*")
    b = sub.add_parser("build")
    b.add_argument("--runs", nargs="+", required=True)
    b.add_argument("--out", default=str(ROOT / "data/portal/adv"))
    a = ap.parse_args()
    if a.cmd == "candidates":
        Path(a.out).mkdir(parents=True, exist_ok=True)
        candidates(a.out, a.known, a.skip_probe, a.places, a.counties)
    elif a.cmd == "iowa-run":
        iowa_run(a.out, a.files)
        (Path(a.out) / "IOWA_RUN").touch()
    elif a.cmd == "run":
        Path(a.out).mkdir(parents=True, exist_ok=True)
        run(a)
    else:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        build(a)


if __name__ == "__main__":
    main()
