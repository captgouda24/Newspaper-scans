"""Iowa inventory of Advantage Archives' county/town sites (the "portal" reading after Nebraska). Metadata only: no page
images or PDFs are fetched.

  python3 -I scripts/portal/iowa_inventory.py names  --out DIR    # candidate host names -> DIR/candidates.tsv
  python3 -I scripts/portal/iowa_inventory.py probe  --out DIR    # GET https://<name>.advantage-preservation.com/
                                                                  #   (no redirects) -> DIR/probe.tsv, DIR/home/<name>.html
  python3 -I scripts/portal/iowa_inventory.py titles --out DIR    # live hosts: titles from the home page; for titles
                                                                  #   overlapping 1870-1922 one browse page (town/state
                                                                  #   from the page file names) and the browse facets
                                                                  #   (pages per year) -> DIR/titles.tsv, DIR/title_years.tsv

Both network steps are resumable (rows already in the output are skipped) and share one pace: at most one request a
second (a request starts >= 1 s after the previous one started, and never before the previous answer is in), User-Agent
"newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)". A 403 or 429 stops the run.

Classification of a probe (older platform, tested 2026-12-13):
  200                                  live: an older-platform archive (its home page lists its titles)
  302 -> /Error/WebsiteNotFound         no such archive on the older platform
  301 -> <name>.historyarchives.online  moved to the newer platform (Community History Archive, Cloudflare-protected)
  401 / 403                             an archive exists on the older platform but is closed (login / IIS forbidden)
Candidate names: the earlier list; the owner's browser copy of the Iowa directory (hosts, map-marker
institution names -> <name>, <town>, <town>ia, <town>publiclibrary, <town>library, <town>historicalsociety); (branch claude/state-archives, data/sources/advantage_archives_iowa.csv), Iowa's
99 counties (<c>, <c>county, <c>countyia, <c>countyiowa, <c>co), Census 2020 incorporated places (<t>, <t>ia, <t>iowa,
<t>publiclibrary), every other GNIS populated place in Iowa (<t>). Names are lower-case letters and
digits only ("Le Mars" -> lemars; "St." also as "saint").
"""
import argparse, csv, gzip, html, json, os, re, ssl, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UA = "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
PACE = 1.0
_last = [0.0]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


OPENER = urllib.request.build_opener(NoRedirect, urllib.request.HTTPSHandler(context=ssl.create_default_context()))


class Stop(Exception):
    pass


_403 = [0]


def req(url, data=None, tries=3, probe=False):
    """(status, location, body) of one request, paced; redirects are not followed. In the probe a 403 is one host's
    answer (IIS "403 - Forbidden" for a disabled site, e.g. warren, 2026-12-13): recorded, and the run stops only after
    3 in a row; elsewhere a 403 or 429 stops the run."""
    for k in range(tries):
        wait = _last[0] + PACE - time.time()
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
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
            if e.code in (403, 429):
                raise Stop(f"{e.code} on {url}")
            if e.code >= 500 and k < tries - 1:
                time.sleep(10 * (k + 1)); continue
            return e.code, e.headers.get("Location", ""), e.read() if e.code < 400 else b""
        except Exception as e:      # timeouts, resets
            if k < tries - 1:
                time.sleep(10 * (k + 1)); continue
            return -1, str(e)[:120], b""


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, file=sys.stderr, flush=True)


def slug(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


# ---------------------------------------------------------------- names
def names(out, prior, places, gnis, extra=()):
    cands = {}

    def add(n, why):
        if n and n not in cands:
            cands[n] = why
    with open(prior) as f:
        for r in csv.DictReader(f):
            add(r["site"].strip().lower(), "prior_list")
    for fn in extra:       # the owner's browser copy of the directory: hosts, marker names, place-page town slugs
        for line in open(fn):
            line = line.strip()
            if not line:
                continue
            m = re.match(r"https?://([a-z0-9-]+)\.", line)
            if m:
                add(m.group(1), "directory_host"); continue
            add(slug(line), "directory_name")
            town = re.sub(r"(?i)\b(public|community|free|city|memorial|carnegie|township|library|historical|"
                          r"association|society|museum|genealogical|heritage|center|foundation|inc|the|of)\b", " ", line)
            t = slug(town)
            for suf in ("", "ia", "publiclibrary", "library", "historicalsociety"):
                add(t + suf, "directory_name")
    counties = set()
    with gzip.open(gnis, "rt") as f:
        g = [r for r in csv.DictReader(f) if r["state"] == "IA"]
    counties = sorted({r["county"] for r in g if r["county"]})
    for c in counties:
        s = slug(c)
        for suf in ("county", "countyia", "countyiowa", "", "co"):
            add(s + suf, "county")
    inc = []
    with open(places) as f:
        for r in csv.DictReader(f, delimiter="\t"):
            r = {k.strip(): v.strip() for k, v in r.items()}
            if r["NAME"].endswith(" city"):
                inc.append(r["NAME"][:-5])
    variants = lambda t: {slug(t), slug(re.sub(r"\bSt\.?\s", "Saint ", t))}
    for t in inc:
        for v in variants(t):
            add(v, "incorporated")
    for t in inc:
        for v in variants(t):
            for suf in ("ia", "iowa"):
                add(v + suf, "incorporated_suffix")
    for r in g:
        for v in variants(r["name"]):
            add(v, "gnis_place")
    for t in inc:
        for v in variants(t):
            for suf in ("publiclibrary",):
                add(v + suf, "incorporated_library")
    order = ["prior_list", "directory_host", "directory_name", "county", "incorporated", "incorporated_suffix", "gnis_place", "incorporated_library"]
    rows = sorted(cands.items(), key=lambda kv: order.index(kv[1]))
    with open(Path(out) / "candidates.tsv", "w") as f:
        f.write("name\tsource\n")
        for n, why in rows:
            f.write(f"{n}\t{why}\n")
    log(f"{len(rows)} candidate names ({len(counties)} counties, {len(inc)} incorporated places, {len(g)} GNIS)")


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


def probe(out):
    out = Path(out); (out / "home").mkdir(exist_ok=True)
    pf = out / "probe.tsv"
    done = set()
    if pf.exists():
        with open(pf) as f:
            done = {r["name"] for r in csv.DictReader(f, delimiter="\t")}
    with open(out / "candidates.tsv") as f:
        todo = [r for r in csv.DictReader(f, delimiter="\t") if r["name"] not in done]
    log(f"probe: {len(done)} done, {len(todo)} to go")
    new = not pf.exists()
    with open(pf, "a") as f:
        if new:
            f.write("name\tsource\tstatus\tlocation\tclass\tsite_title\tprobed\n")
        for i, r in enumerate(todo):
            n = r["name"]
            code, loc, body = req(f"https://{n}.advantage-preservation.com/", probe=True)
            cls = classify(code, loc)
            t = ""
            if code == 200:
                (out / "home" / f"{n}.html").write_bytes(body)
                m = re.search(rb"<title>([^<]*)", body)
                t = html.unescape(m.group(1).decode("utf-8", "replace")).strip().rstrip(":").strip() if m else ""
            f.write(f"{n}\t{r['source']}\t{code}\t{loc}\t{cls}\t{t}\t{time.strftime('%Y-%m-%d')}\n"); f.flush()
            if cls != "not_found":
                log(f"{n}: {code} {cls} {loc} {t}")
            if i % 200 == 0:
                log(f"probe: {i}/{len(todo)}")
    log("probe: finished")


# ---------------------------------------------------------------- titles
RX1 = (r"BindUrl\('((?:[^'\\]|\\.)*)','([\d,]+)',null,null,null,null\)\">[^<]*<br />\s*"
       r"<label[^>]*>([\d,]+)&nbsp;Pages<br />(\d{4})-(\d{4})")
RX2 = (r"BindUrl\('((?:[^'\\]|\\.)*)','([\d,]+)',null,null,null,null\)\">[^<]*<br />\s*"
       r"<span>\s*&#40;(\d{4})-(\d{4})&#41;\s*&nbsp;\s*([\d,]+)\s*Pages")


def home_titles(s):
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


def browse_meta(host, pid):
    """(state, towns, language, result count) from the first browse page of a title."""
    code, _, body = req(f"https://{host}/search?t={pid}&i=t&bcn=1")
    s = html.unescape(html.unescape(body.decode("utf-8", "replace")))
    fns = re.findall(r"fn=([^\"&]*?)_usa_([a-z]+)_(.*?)_(\d{8})_([a-z]+)_(\d+)[&\"]", s)
    m = re.search(r'name="BrowseResultCount" type="hidden" value="(\d+)"', s)
    states = sorted({x[1] for x in fns}); towns = sorted({x[2] for x in fns}); langs = sorted({x[4] for x in fns})
    dates = sorted(x[3] for x in fns)
    return code, ";".join(states), ";".join(towns), ";".join(langs), (dates[0] if dates else ""), \
        (int(m.group(1)) if m else "")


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


def titles(out, y_lo=1870, y_hi=1922):
    out = Path(out)
    with open(out / "probe.tsv") as f:
        live = [r for r in csv.DictReader(f, delimiter="\t") if r["class"] == "live"]
    tf, yf = out / "titles.tsv", out / "title_years.tsv"
    done = set()
    if tf.exists():
        with open(tf) as f:
            done = {(r["host"], r["pub_id"]) for r in csv.DictReader(f, delimiter="\t")}
    cols = ["host", "site_title", "pub_id", "title", "y0", "y1", "pages", "in_period", "state", "towns", "language",
            "first_hit", "browse_count", "pages_1870_1922", "years_1870_1922"]
    newt, newy = not tf.exists(), not yf.exists()
    with open(tf, "a") as ft, open(yf, "a") as fy:
        wt = csv.DictWriter(ft, cols, delimiter="\t")
        if newt:
            wt.writeheader()
        if newy:
            fy.write("host\tpub_id\tyear\tpages\n")
        for k, r in enumerate(live):
            host = f"{r['name']}.advantage-preservation.com"
            s = (out / "home" / f"{r['name']}.html").read_bytes().decode("utf-8", "replace")
            ts = home_titles(s)
            log(f"[{k + 1}/{len(live)}] {host}: {len(ts)} titles")
            for t in ts:
                if (host, t["pub_id"]) in done:
                    continue
                inp = t["y0"] <= y_hi and t["y1"] >= y_lo
                row = dict(host=host, site_title=r["site_title"], **t, in_period=int(inp))
                if inp and "," not in t["pub_id"]:
                    _, st, towns, lang, first, cnt = browse_meta(host, t["pub_id"])
                    _, yrs = browse_years(host, t["pub_id"])
                    py = {y: p for y, p in yrs.items() if y_lo <= y <= y_hi}
                    row.update(state=st, towns=towns, language=lang, first_hit=first, browse_count=cnt,
                               pages_1870_1922=sum(py.values()), years_1870_1922=len(py))
                    for y, p in sorted(yrs.items()):
                        fy.write(f"{host}\t{t['pub_id']}\t{y}\t{p}\n")
                    fy.flush()
                wt.writerow(row); ft.flush()
    log("titles: finished")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["names", "probe", "titles", "all"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--prior", default="")
    ap.add_argument("--places", default="")
    ap.add_argument("--extra", nargs="*", default=[])
    ap.add_argument("--gnis", default=str(ROOT / "data" / "national" / "gazetteer_gnis_us.csv.gz"))
    a = ap.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True)
    try:
        if a.step == "names":
            names(a.out, a.prior, a.places, a.gnis, a.extra)
        if a.step in ("probe", "all"):
            probe(a.out)
        if a.step in ("titles", "all"):
            titles(a.out)
    except Stop as e:
        log(f"STOPPED: {e}"); sys.exit(75)


if __name__ == "__main__":
    main()
