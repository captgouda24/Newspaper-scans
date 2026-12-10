"""Title manifests of the state newspaper archives outside Chronicling America for Illinois and Indiana (notes/ilin_prep.md):
Illinois Digital Newspaper Collections (IDNC, idnc.library.illinois.edu) and Hoosier State Chronicles (HSC,
newspapers.library.in.gov), compared with what the project already has from Chronicling America.

Input: data/portal/<site>/titles_listed.tsv (town, title, first_year, last_year): the sites' title lists as published
on theancestorhunt.com's state summaries (read 2026-12-10). Both library sites answer every automated request,
robots.txt included, with a Cloudflare challenge, so their own browse lists could not be read; these lists are
third-party, unverified, and give date ranges, not issue counts.

Output: data/portal/<site>/titles.tsv, one row per listed title, with
  years_1870_1922   years of the run inside 1870-1922 (0 = outside; empty = no dates listed)
  lat, lon, miles_chicago   town (GNIS populated place, data/national/gazetteer_gnis_us.csv.gz) and great-circle miles
                            to Chicago
  ca_town           the town has a Chronicling America title in the market_local index (local-market papers)
  ca_town_any       the town has any Chronicling America title (queue-state titles list)
  market_city       the town is a market city whose prices come from published series (data/market_cities.csv)
  new_town          in 1870-1922, not a market city, and no CA title in the town: a place CA does not give us
and prints a summary (titles and towns gained, rings around Chicago).

  python3 -I scripts/markets/state_archive_titles.py [--titles-json FILE] [--index FILE]
(default: the queue-state branch's titles list and market_local index, read with git show)
"""
import argparse, csv, gzip, io, json, math, re, subprocess, sys, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SITES = {"idnc": ("Illinois", "IL"), "hsc": ("Indiana", "IN")}
CHICAGO = (41.8781, -87.6298)
ALIAS = {"mt. carmel": "mount carmel", "chicago lawn": "chicago", "kane": "dundee", "great lakes": "north chicago",
         "old shawneetown": "shawneetown", "de kalb": "dekalb", "de pue": "depue", "st. anne": "saint anne",
         "la porte": "la porte"}


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower().strip()
    s = ALIAS.get(s, s)
    return re.sub(r"[^a-z]", "", s.replace("mt.", "mount").replace("st.", "saint"))


def miles(a, b):
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    d = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(d))


def gazetteer(states):
    """{(state, normalised name): (lat, lon)} for GNIS places of these states (first entry wins)."""
    out = {}
    with gzip.open(ROOT / "data/national/gazetteer_gnis_us.csv.gz", "rt") as f:
        for r in csv.DictReader(f):
            if r["state"] in states:
                out.setdefault((r["state"], norm(r["name"])), (float(r["lat"]), float(r["lon"])))
    return out


def overlap(a, b, lo=1870, hi=1922):
    if not a:
        return ""
    a, b = int(a), int(b or a)
    return max(0, min(b, hi) - max(a, lo) + 1)


def annotate(rows, state, abbr, ca_towns, ca_towns_any, market_cities, gaz):
    out = []
    for r in rows:
        t = norm(r["town"])
        ll = gaz.get((abbr, t))
        y = overlap(r["first_year"], r["last_year"])
        mc = t in market_cities
        out.append(dict(r, years_1870_1922=y, lat=f"{ll[0]:.4f}" if ll else "", lon=f"{ll[1]:.4f}" if ll else "",
                        miles_chicago=round(miles(ll, CHICAGO)) if ll else "",
                        ca_town=int(t in ca_towns), ca_town_any=int(t in ca_towns_any), market_city=int(mc),
                        new_town=int(bool(y) and not mc and t not in ca_towns_any)))
    return out


def summary(rows):
    inr = [r for r in rows if r["years_1870_1922"]]
    new = [r for r in inr if r["new_town"]]
    towns = lambda rs: len({norm(r["town"]) for r in rs})
    ring = lambda rs, m: towns([r for r in rs if r["miles_chicago"] != "" and r["miles_chicago"] <= m])
    return {"titles": len(rows), "titles_1870_1922": len(inr), "towns_1870_1922": towns(inr),
            "new_titles": len(new), "new_towns": towns(new),
            "new_towns_within_75mi_chicago": ring(new, 75), "new_towns_within_150mi_chicago": ring(new, 150),
            "titles_in_ca_towns_1870_1922": sum(1 for r in inr if r["ca_town_any"]),
            "titles_in_market_cities_1870_1922": sum(1 for r in inr if r["market_city"])}


def git_show(path):
    return subprocess.run(["git", "-C", str(ROOT), "show", f"origin/queue-state:{path}"], capture_output=True,
                          check=True).stdout


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--titles-json")
    ap.add_argument("--index")
    a = ap.parse_args()
    titles = json.loads(Path(a.titles_json).read_bytes() if a.titles_json
                        else git_show("tasks/sources/titles/ca_titles.json"))
    raw = Path(a.index).read_bytes() if a.index else git_show("tasks/sources/index_markets_local.tsv.gz")
    lccns = set()
    with gzip.open(io.BytesIO(raw), "rt") as f:
        f.readline()
        for line in f:
            lccns.add(line.split("\t", 5)[4])
    mc = {}
    for r in csv.DictReader(open(ROOT / "data/market_cities.csv")):
        if r.get("exclude") == "1":
            mc.setdefault(r["state"], set()).add(norm(r["city"]))
    gaz = gazetteer({abbr for _, abbr in SITES.values()})
    out = {}
    for site, (state, abbr) in SITES.items():
        rows = list(csv.DictReader(open(ROOT / f"data/portal/{site}/titles_listed.tsv"), delimiter="\t"))
        st = {k: v for k, v in titles.items() if (v or {}).get("state") == state}
        any_t = {norm(v.get("city", "")) for v in st.values()}
        ml_t = {norm(v.get("city", "")) for k, v in st.items() if k in lccns}
        res = annotate(rows, state, abbr, ml_t, any_t, mc.get(state, set()), gaz)
        cols = list(res[0])
        with open(ROOT / f"data/portal/{site}/titles.tsv", "w", newline="") as f:
            w = csv.DictWriter(f, cols, delimiter="\t", lineterminator="\n")
            w.writeheader()
            w.writerows(res)
        s = summary(res)
        s.update(ca_titles=len(st), ca_towns=len(any_t), ca_market_index_titles=len([k for k in st if k in lccns]),
                 ca_market_index_towns=len(ml_t), no_coordinates=sum(1 for r in res if not r["lat"]))
        out[site] = s
    print(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
