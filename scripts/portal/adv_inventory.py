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
        file formats) -> data/portal/adv/hosts.csv, titles_all.tsv, title_years.tsv.gz (see data/MANIFEST.md);
        Nebraska titles the NebraskAccess list names keep its places (--nebraskaccess; adv_gapfill.fix_rows)
  nice -n 19 python3 -I scripts/portal/adv_inventory.py browse --out DIR [--states NE] [--hours H]
        browse metadata (facets) of every window title still known from its home page only, and the site's full
        title list (advanced-search form) of each live host of the states, as one of the capped Advantage clients
        (queue-state adv_fetch/pause.json and slots read before each host and every 5 minutes); resumable
  python3 -I scripts/portal/adv_inventory.py update --runs DIR [--out data/portal/adv]
        offline: merge `browse` runs into hosts.csv, titles_all.tsv, title_years.tsv.gz in place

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
STRICT = [False]        # `browse` (adv_fetch's rules): stop on a slow answer, 5xx, no answer, redirect or challenge
SLOW_S = 10.0           # adv_fetch BLOCK_SLOW
CHALLENGE = re.compile(rb"(?i)cf-chl|challenge-platform|turnstile|just a moment\.\.\.|captcha|are you a robot")


def strict_check(url, answer, seconds):
    """Raise Stop on what adv_fetch treats as the server's signal: an answer slower than SLOW_S, any 5xx, a redirect,
    a bot check / challenge page. We never try to get past one."""
    code, loc, body = answer
    if seconds > SLOW_S:
        raise Stop(f"slow answer ({seconds:.1f} s) from {url}")
    if code >= 500 or 300 <= code < 400:     # a 5xx other than 503 only after req's retries
        raise Stop(f"{code} {loc} on {url}")
    if CHALLENGE.search(body[:200000]):
        raise Stop(f"challenge page on {url}")


def req(url, data=None, tries=3, probe=False, pace=None):
    """(status, location, body) of one request, paced (a request starts >= pace s after the previous answer);
    redirects are not followed. Probe: a 403 is one host's answer, the run stops after 3 in a row; else 403/429 stop."""
    for k in range(tries):
        wait = _last[0] + (pace or PACE[0]) - time.time()
        if wait > 0:
            time.sleep(wait)
        r = urllib.request.Request(url, data=data, headers={"User-Agent": UA})
        try:
            t0 = time.time()
            with OPENER.open(r, timeout=60) as f:
                _403[0] = 0
                out = f.status, f.headers.get("Location", ""), f.read()
            if STRICT[0]:
                strict_check(url, out, time.time() - t0)
            return out
        except urllib.error.HTTPError as e:
            if STRICT[0] and not (e.code >= 500 and e.code != 503 and k < tries - 1):
                strict_check(url, (e.code, e.headers.get("Location", ""), b""), 0.0)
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
            if STRICT[0] and ("timed out" in str(e) or k == tries - 1):
                raise Stop(f"no answer from {url}: {str(e)[:80]}")   # a reset is retried, as adv_fetch does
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


# ---------------------------------------------------------------- browse: one state's hosts in full (2026-12-14)
# The all-states run read browse metadata for a few titles per state before its time ran out; the rest of a host's
# titles are known from its home page only (meta "home": no towns, no pages per year, so not sampled), and a home page
# can list fewer titles than the site holds (North Platte, Sidney). `browse` completes the hosts of some states:
#   1. robots.txt (honoured, with its Crawl-delay if larger than --pace);
#   2. the full title list of the site's advanced-search form, as the form's own scripts fetch it:
#      /Date/GetState?CountryId=..., /Date/GetCity?StateId=..., /Date/GetPublication?CityId=... (title names by town);
#      /AdvanceSearch/GetDateByPublicationId?PublicationName=... (publication id, years) for a name not on the home page;
#   3. browse_meta + browse_years (as `run`) for every window title without them.
# It counts as one of the ADV_FETCH_CAP Advantage clients (scripts/queue.py): before each host and every GUARD_S it
# reads queue-state's adv_fetch/pause.json and slots; a pause stops it, and it waits while ADV_FETCH_CAP other claims
# are open; it skips a host another client holds. Same pace (3 s), User-Agent and stop rules as adv_fetch (STRICT).
ADV_FETCH_CAP = 5
ADV_FETCH_STALE_MIN = 45
GUARD_S = 300
LIST_COLS = ["host", "state", "city", "name", "pub_id", "y0", "y1", "years", "on_home"]


def git_show(ref="origin/queue-state", fetch=True):
    """A reader of queue-state files (path -> text or None), fetched once now."""
    import subprocess
    if fetch:
        subprocess.run(["git", "-C", str(ROOT), "fetch", "-q", "origin", ref.split("/", 1)[1]], capture_output=True,
                       timeout=300)

    def show(path):
        r = subprocess.run(["git", "-C", str(ROOT), "show", f"{ref}:{path}"], capture_output=True)
        return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None
    return show


def queue_guard(show, now=None, cap=ADV_FETCH_CAP):
    """(pause record or None, {task_id: host} of the other open adv_fetch claims) from queue-state (show: path ->
    text or None), with queue.py's rules: paused while pause.json's "until" is in the future; a slot's claim is open if
    it is not done and was claimed or heartbeated within ADV_FETCH_STALE_MIN minutes."""
    import datetime as dt
    now = now or dt.datetime.now(dt.timezone.utc)
    rd = lambda p: (lambda t: json.loads(t) if t else None)(show(p))
    pause = rd("adv_fetch/pause.json")
    try:
        if not (pause and dt.datetime.fromisoformat(pause["until"]) > now):
            pause = None
    except (KeyError, ValueError, TypeError):
        pause = None
    live = {}
    for k in range(cap):
        sl = rd(f"adv_fetch/slots/{k}.json") or {}
        tid = sl.get("task_id")
        if not tid or show(f"done/{tid}.json") is not None:
            continue
        c = rd(f"claims/{tid}.json")
        try:
            t = dt.datetime.fromisoformat(c.get("heartbeat") or c["claimed_at"])
        except (AttributeError, KeyError, ValueError, TypeError):
            continue
        if (now - t).total_seconds() < ADV_FETCH_STALE_MIN * 60:
            live[tid] = sl.get("host") or c.get("host", "")
    return pause, live


class Guard:
    """Checks queue-state before each host and every GUARD_S: Stop on a pause, wait while the cap is full."""
    def __init__(self, show_factory=git_show, every=GUARD_S, cap=ADV_FETCH_CAP, wait=60, max_wait=4 * 3600):
        self.f, self.every, self.cap, self.wait, self.max_wait = show_factory, every, cap, wait, max_wait
        self.t, self.busy = 0.0, set()

    def check(self, force=False):
        if not force and time.time() - self.t < self.every:
            return
        t0 = time.time()
        while True:
            pause, live = queue_guard(self.f(), cap=self.cap)
            self.t = time.time()
            if pause:
                raise Stop(f"Advantage clients are paused until {pause['until']} ({pause.get('reason', '')[:80]})")
            self.busy = {h for h in live.values() if h}
            if len(live) < self.cap:
                return
            if time.time() - t0 > self.max_wait:
                raise Stop(f"{len(live)} other adv_fetch clients for {self.max_wait / 3600:.0f} h")
            log(f"{len(live)} other adv_fetch clients open (cap {self.cap}, counting this one): waiting")
            time.sleep(self.wait)


def robots(host):
    """(allowed(url) -> bool, crawl delay or None) from the host's robots.txt (none or unreadable: allowed)."""
    import urllib.robotparser
    code, _, body = req(f"https://{host}/robots.txt")
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(body.decode("utf-8", "replace").splitlines() if code == 200 else [])
    return (lambda url: rp.can_fetch(UA, url)), rp.crawl_delay(UA)


def get_json(url):
    code, _, body = req(url)
    if code != 200:
        return None
    try:
        return json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        if CHALLENGE.search(body):
            raise Stop(f"challenge page on {url}")
        return None


def options(d):
    """The values of a dropdown answer {"slItem": [{"Text", "Value"}...]} (the "Select ..." entry dropped)."""
    return [o["Value"] for o in (d or {}).get("slItem") or [] if o.get("Value")]


def site_titles(host, allowed):
    """[{state, city, name}] of a host's advanced-search title list (state -> city -> title)."""
    q = urllib.parse.quote
    base = f"https://{host}"
    out = []
    u = f"{base}/Date/GetState?CountryId={q('United States of America')}"
    if not allowed(u):
        return None
    for st in options(get_json(u)):
        for city in options(get_json(f"{base}/Date/GetCity?StateId={q(st)}")):
            for nm in options(get_json(f"{base}/Date/GetPublication?CityId={q(city)}")):
                out.append({"state": st, "city": city, "name": nm})
    return out


def pub_years(host, name):
    """(publication id, sorted years) of a title name (the form's GetDateByPublicationId), or ("", [])."""
    d = get_json(f"https://{host}/AdvanceSearch/GetDateByPublicationId?PublicationName={urllib.parse.quote(name)}")
    if not d or not d.get("Id"):
        return "", []
    ys = sorted({int(y) for y in str((d.get("YearList") or {}).get("AllYears") or "").split(",") if y.strip().isdigit()})
    return str(d["Id"]), ys


def tkey(t):
    return re.sub(r"[^a-z0-9]", "", re.sub(r"^the ", "", (t or "").lower().replace("&amp;", "&")))


def browse_hosts(states, titles_path):
    """[(host, site_title, [home titles as titles_all rows])] of the live hosts of `states` (hosts.csv state, or a
    title of titles_all in the state)."""
    d = Path(titles_path).parent
    with open(d / "hosts.csv", encoding="utf-8") as f:
        hosts = {r["host"]: r for r in csv.DictReader(f) if r["class"] == "live"}
    rows = read_tsv(titles_path)
    want = {h for h, r in hosts.items() if r["state"] in states} | \
           {r["host"] for r in rows if r.get("st") in states and r["host"] in hosts}
    by = {}
    for r in rows:
        by.setdefault(r["host"], []).append(r)
    return [(h, hosts[h]["site_title"], by.get(h, [])) for h in sorted(want)]


def browse(a):
    """`browse`: see the comment above. Resumable: hosts in OUT/lists.tsv and titles in OUT/titles.tsv are skipped."""
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    STRICT[0] = True
    guard = Guard() if not a.no_guard else None
    t_end = time.time() + a.hours * 3600 if a.hours else None
    lf, tf, yf = out / "lists.tsv", out / "titles.tsv", out / "title_years.tsv"
    listed = {r["host"] for r in read_tsv(lf)} if lf.exists() else set()
    done = {(r["host"], r["pub_id"]) for r in read_tsv(tf)} if tf.exists() else set()
    hosts = browse_hosts(set(a.states.split(",")), a.titles)
    if a.hosts:
        hosts = [h for h in hosts if h[0].split(".")[0] in a.hosts.split(",")]
    log(f"browse: {len(hosts)} hosts of {a.states}; {len(listed)} listed, {len(done)} titles done before")
    newl, newt, newy = not lf.exists(), not tf.exists(), not yf.exists()
    try:
        if guard:
            guard.check(force=True)
        with open(lf, "a", encoding="utf-8") as fl, open(tf, "a", encoding="utf-8") as ft, open(yf, "a") as fy:
            wl = csv.DictWriter(fl, LIST_COLS, delimiter="\t", lineterminator="\n")
            wt = csv.DictWriter(ft, TITLE_COLS + ["site_city", "source"], delimiter="\t", lineterminator="\n")
            if newl:
                wl.writeheader()
            if newt:
                wt.writeheader()
            if newy:
                fy.write("host\tpub_id\tyear\tpages\n")
            for k, (host, site_title, home) in enumerate(hosts):
                if t_end and time.time() > t_end:
                    log("browse: time is up"); return False
                if guard:
                    guard.check(force=True)
                    if host in guard.busy:
                        log(f"{host}: another client is fetching it; later"); continue
                PACE[0] = max(3.0, a.pace)
                allowed, delay = robots(host)
                PACE[0] = max(PACE[0], float(delay or 0))
                known = {r["pub_id"]: r for r in home}
                names = {tkey(r["title"]): r["pub_id"] for r in home}
                lst = []
                if host not in listed:
                    for x in site_titles(host, allowed) or []:
                        pid = names.get(tkey(x["name"]), "")
                        ys = []
                        if not pid:
                            pid, ys = pub_years(host, x["name"])
                        row = dict(host=host, state=x["state"], city=x["city"], name=x["name"], pub_id=pid,
                                   y0=ys[0] if ys else "", y1=ys[-1] if ys else "", years=",".join(map(str, ys)),
                                   on_home=int(pid in known))
                        lst.append(row)
                        if guard:
                            guard.check()
                    # written once the host's list is complete (a stopped run lists the host again)
                    wl.writerows(lst or [dict(host=host, state="", city="", name="", pub_id="", y0="", y1="",
                                              years="", on_home="")])
                    fl.flush()
                else:
                    lst = [r for r in read_tsv(lf) if r["host"] == host and r["pub_id"]]
                city = {}
                for r in lst:
                    if r["pub_id"]:
                        city.setdefault(r["pub_id"], r["city"])
                todo = []
                for pid, r in known.items():        # home-page titles without browse metadata
                    if r.get("meta") == "home" and in_window(r) and "," not in pid:
                        todo.append(dict(pub_id=pid, title=r["title"], y0=r["y0"], y1=r["y1"], pages=r["pages"],
                                         source="home"))
                for r in lst:                        # titles the home page does not list
                    if r["pub_id"] and r["pub_id"] not in known and r["y0"] and "," not in r["pub_id"]:
                        known[r["pub_id"]] = r
                        todo.append(dict(pub_id=r["pub_id"], title=r["name"], y0=r["y0"], y1=r["y1"], pages="",
                                         source="list"))
                todo = [t for t in todo if (host, t["pub_id"]) not in done]
                log(f"[{k + 1}/{len(hosts)}] {host}: {len(home)} home titles, {len(lst)} listed, {len(todo)} to read")
                for t in todo:
                    if t_end and time.time() > t_end:
                        log("browse: time is up"); return False
                    if guard:
                        guard.check()
                    if not allowed(f"https://{host}/search?t={t['pub_id']}&i=t&bcn=1"):
                        continue
                    row = dict(host=host, site_title=site_title, **t, site_city=city.get(t["pub_id"], ""))
                    if int(t["y0"]) <= Y_HI and int(t["y1"]) >= Y_LO:
                        _, st, towns, lang, first, cnt, kind = browse_meta(host, t["pub_id"])
                        _, yrs = browse_years(host, t["pub_id"])
                        py = {y: p for y, p in yrs.items() if Y_LO <= y <= Y_HI}
                        row.update(in_period=1, state=st, towns=towns, language=lang, first_hit=first,
                                   browse_count=cnt, pages_in_period=sum(py.values()), years_in_period=len(py),
                                   page_names=kind)
                        if not row["pages"]:
                            row["pages"] = sum(yrs.values())
                        for y, p in sorted(yrs.items()):
                            fy.write(f"{host}\t{t['pub_id']}\t{y}\t{p}\n")
                        fy.flush()
                    else:
                        row.update(in_period=0)
                    wt.writerow(row); ft.flush()
                    done.add((host, t["pub_id"]))
    except Stop as e:
        log(f"STOPPED: {e}"); return None
    log("browse: finished")
    return True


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


NEBRASKACCESS = ROOT / "output/analysis_panel/nebraska/nebraska_digitized_newspapers.csv"


def title_row(h, pid, r, hs, years):
    """One titles_all.tsv row from a run's title record r (titles.tsv columns, or a home-page row with meta "home"),
    the hosts table hs ({host: hosts.csv row}) and the title's browse facets years ({year: pages})."""
    import adv_places as AP
    inp = in_window(r)
    if inp and r.get("meta") != "home" and r.get("browse_count") in (None, "") and not r.get("towns"):
        r["meta"] = "home"      # in the window now, but its metadata was not read (outside the run's window)
    st = (r.get("state") or "").split(";")[0] or hs.get(h, {}).get("state", "")
    towns = [t for t in (r.get("towns") or "").split(";") if t]
    if not towns and r.get("site_city"):        # `browse`: the town the site's own title list files it under
        towns = [r["site_city"].lower().replace(" ", "_")]
    town = towns[0].replace("_", " ") if towns else ""
    g = AP.place(town, st) if town and st else {}
    if not g and st:            # no page file names (title outside the window) or an unknown town: the host's
        hh = hs.get(h, {})
        g = {"name": hh.get("town", ""), "county": hh.get("county", ""), "lat": hh.get("lat", ""),
             "lon": hh.get("lon", ""), "approx": "host"} if hh.get("lat") and not town else {}
        if not g:               # title words, host name, county mean (adv_places.place_fallback)
            g = AP.place_fallback(r["title"], town or hh.get("town", ""), h, st)
        town = town or hh.get("town", "")
    py = {y: p for y, p in years.items() if Y_LO <= y <= Y_HI}
    ca = AP.ca_match(r["title"], g.get("name") or town, st) if st else None
    return {"host": h, "pub_id": pid, "title": r["title"], "y0": r["y0"], "y1": r["y1"], "pages": r["pages"],
            "in_period": inp, "state": STATES.get(st, ""), "st": st,
            "town": g.get("name") or town.title(), "county": g.get("county", ""), "lat": g.get("lat", ""),
            "lon": g.get("lon", ""), "place_src": g.get("approx", "gnis") if g else "",
            "language": r.get("language", ""), "newspaper": int(AP.is_newspaper(r["title"])),
            "pages_in_period": sum(py.values()) if py else (r.get("pages_in_period") or 0),
            "years_in_period": len(py) if py else (r.get("years_in_period") or 0),
            "pages_pre1870": sum(p for y, p in py.items() if y < 1870),
            "page_names": r.get("page_names", ""),
            "meta": r.get("meta") or "browse",     # browse: fetched title metadata; home: home page list only;
                                                   # list: the site's title list only (outside the window)
            "ca_lccn": ca[0] if ca else "", "ca_title": ca[1] if ca else "",
            "ca_years": ca[2] if ca else ""}


def nebraskaccess_fix(rows, path):
    """Nebraska titles' places from the NebraskAccess list (adv_gapfill.fix_rows: a title the list names on its
    library's site takes the list's town, county and coordinates unless its own page files placed it; the newspaper
    flag set for listed titles), so a rebuild keeps them. Returns the number of rows changed (0 without the file)."""
    if not path or not Path(path).exists():
        return 0
    import adv_gapfill as AG
    with open(path, encoding="utf-8") as f:
        places, _ = AG.nebraskaccess_places(csv.DictReader(f))
    n = AG.fix_rows(rows, places)
    log(f"NebraskAccess places: {n} rows changed")
    return n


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
    ty = collections.defaultdict(dict)
    for (hh, pp, y), p in yrows.items():
        ty[(hh, pp)][y] = p
    rows = [title_row(h, pid, r, hs, ty.get((h, pid), {})) for (h, pid), r in sorted(trows.items())]
    nebraskaccess_fix(rows, getattr(a, "nebraskaccess", None) or NEBRASKACCESS)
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


def update(a):
    """Merge `browse` runs into the inventory in place (offline; the all-states runs `build` merged are not kept):
    each run title replaces its titles_all.tsv row (or is added), its facets replace its title_years.tsv.gz rows,
    hosts.csv's title counts are recounted; then the NebraskAccess places (nebraskaccess_fix). Returns counts."""
    import collections
    out = Path(a.out)
    with open(out / "hosts.csv", encoding="utf-8") as f:
        hosts = list(csv.DictReader(f))
    hs = {x["host"]: x for x in hosts}
    with open(out / "titles_all.tsv", encoding="utf-8") as f:
        rd = csv.DictReader(f, delimiter="\t")
        cols, rows = rd.fieldnames, list(rd)
    with gzip.open(out / "title_years.tsv.gz", "rt", encoding="utf-8") as f:
        yrows = {(r["host"], r["pub_id"], int(r["year"])): int(r["pages"]) for r in csv.DictReader(f, delimiter="\t")}
    new, nyrs = {}, collections.defaultdict(dict)
    for run in a.runs:
        run = Path(run)
        if (run / "title_years.tsv").exists():
            for r in read_tsv(run / "title_years.tsv"):
                nyrs[(r["host"], r["pub_id"])][int(r["year"])] = int(r["pages"])
        if (run / "titles.tsv").exists():
            for r in read_tsv(run / "titles.tsv"):
                if r.get("source") == "list" and not r.get("browse_count") and not in_window(r):
                    r["meta"] = "list"
                new[(r["host"], r["pub_id"])] = r
    for k, ys in nyrs.items():
        for kk in [x for x in yrows if x[:2] == k]:
            del yrows[kk]
        for y, p in ys.items():
            yrows[(k[0], k[1], y)] = p
    idx = {(r["host"], r["pub_id"]): i for i, r in enumerate(rows)}
    c = collections.Counter()
    for k, r in sorted(new.items()):
        row = {kk: str(v) for kk, v in title_row(k[0], k[1], r, hs, nyrs.get(k, {})).items()}
        if k in idx:
            rows[idx[k]] = row; c["replaced"] += 1
        else:
            idx[k] = len(rows); rows.append(row); c["added"] += 1
    c["nebraskaccess"] = nebraskaccess_fix(rows, getattr(a, "nebraskaccess", None) or NEBRASKACCESS)
    rows.sort(key=lambda r: (r["host"], r["pub_id"]))
    for x in hosts:
        x["n_titles"] = sum(1 for r in rows if r["host"] == x["host"])
        x["n_titles_in_period"] = sum(1 for r in rows if r["host"] == x["host"] and in_window(r))
    with open(out / "hosts.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(hosts[0]))
        w.writeheader(); w.writerows(hosts)
    with open(out / "titles_all.tsv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, cols, delimiter="\t", lineterminator="\n")
        w.writeheader(); w.writerows(rows)
    with gzip.open(out / "title_years.tsv.gz", "wt", encoding="utf-8") as f:
        f.write("host\tpub_id\tyear\tpages\n")
        for (h, pid, y), p in sorted(yrows.items()):
            f.write(f"{h}\t{pid}\t{y}\t{p}\n")
    log(f"update: {dict(c)}; {len(rows)} titles, {len(yrows)} title-years")
    return c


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
    w = sub.add_parser("browse", help="browse metadata and full title lists of one state's hosts (as one client)")
    w.add_argument("--out", required=True)
    w.add_argument("--states", default="NE")
    w.add_argument("--hosts", default="", help="only these host names (comma separated)")
    w.add_argument("--titles", default=str(ROOT / "data/portal/adv/titles_all.tsv"))
    w.add_argument("--hours", type=float, default=0)
    w.add_argument("--pace", type=float, default=3.0)
    w.add_argument("--no-guard", action="store_true", help="do not read queue-state (tests only)")
    b = sub.add_parser("build")
    b.add_argument("--runs", nargs="+", required=True)
    b.add_argument("--out", default=str(ROOT / "data/portal/adv"))
    b.add_argument("--nebraskaccess", default=str(NEBRASKACCESS),
                   help="NebraskAccess list: places of the Nebraska titles it names (kept by every rebuild)")
    u = sub.add_parser("update", help="merge `browse` runs into the inventory in place")
    u.add_argument("--runs", nargs="+", required=True)
    u.add_argument("--out", default=str(ROOT / "data/portal/adv"))
    u.add_argument("--nebraskaccess", default=str(NEBRASKACCESS))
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
    elif a.cmd == "browse":
        r = browse(a)
        sys.exit(0 if r else 75 if r is None else 3)
    else:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        (update if a.cmd == "update" else build)(a)


if __name__ == "__main__":
    main()
