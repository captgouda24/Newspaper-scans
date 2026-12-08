"""Fetch the Wikipedia article of each town and extract sentences that date the railroad's arrival.

Input CSV needs gnis_id, name, state (2-letter). Output JSONL, one line per town: the article title, URL, revision
id, and candidate sentences (rail word + a year 1826-1925) with the years in them, plus a regex guess `auto_year`:
the earliest year in a sentence that has an arrival verb ("reached", "arrived", "came", "built through", ...).
Article text is CC BY-SA 4.0 (Wikipedia); only short quotes are kept, with the article URL and revision.

Usage: python scripts/rail/wiki_rail_years.py <towns.csv> <out.jsonl>
Page summary + HTML via the Wikipedia REST API (rest_v1), one request per town, polite rate, generic User-Agent.
"""
import sys, re, json, time, csv, os, urllib.parse, urllib.request, urllib.error

UA = "rail-arrival-research/0.1 (python urllib; academic research)"
API = "https://en.wikipedia.org/w/api.php"
ST = dict(AL="Alabama", AK="Alaska", AZ="Arizona", AR="Arkansas", CA="California", CO="Colorado", CT="Connecticut",
          DE="Delaware", FL="Florida", GA="Georgia", HI="Hawaii", ID="Idaho", IL="Illinois", IN="Indiana", IA="Iowa",
          KS="Kansas", KY="Kentucky", LA="Louisiana", ME="Maine", MD="Maryland", MA="Massachusetts", MI="Michigan",
          MN="Minnesota", MS="Mississippi", MO="Missouri", MT="Montana", NE="Nebraska", NV="Nevada",
          NH="New Hampshire", NJ="New Jersey", NM="New Mexico", NY="New York", NC="North Carolina",
          ND="North Dakota", OH="Ohio", OK="Oklahoma", OR="Oregon", PA="Pennsylvania", RI="Rhode Island",
          SC="South Carolina", SD="South Dakota", TN="Tennessee", TX="Texas", UT="Utah", VT="Vermont", VA="Virginia",
          WA="Washington", WV="West Virginia", WI="Wisconsin", WY="Wyoming", DC="District of Columbia")
RAIL = re.compile(r"\b(rail(road|way)s?|rail line|railroad line|the line|depot|train|tracks?)\b", re.I)
YEAR = re.compile(r"\b(18[2-9]\d|19[01]\d|192[0-5])\b")
ARRIVE = re.compile(r"\b(reach(ed|es)?|arriv(al|ed|es)|came|come|coming|built (?:through|to|into|in)|"
                    r"was built|were built|construct(ed|ion)|complet(ed|ion)|extended|extension|laid|"
                    r"open(ed|ing)|complete|platted|founded|established|located|routed|"
                    r"brought|ran through|passed through|through the (?:town|village|city))\b", re.I)


REST = "https://en.wikipedia.org/api/rest_v1/page/"


def fetch(url, as_json):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for k in range(8):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                b = r.read()
                return json.loads(b) if as_json else b.decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code == 404: return None
            wait = max(int(e.headers.get("Retry-After") or 0), min(300, 15 * 2 ** k))
            print("retry", url, e, "wait", wait, file=sys.stderr); time.sleep(wait)
        except Exception as e:
            print("retry", url, e, file=sys.stderr); time.sleep(15 * (k + 1))
    raise SystemExit("giving up after repeated errors")


def html_text(h):
    h = re.sub(r"(?is)<(style|script)[^>]*>.*?</\1>", " ", h)
    h = re.sub(r"(?is)<sup[^>]*class=\"mw-ref[^>]*>.*?</sup>", "", h)          # footnote markers
    h = re.sub(r"(?i)</(p|li|h\d|tr|div|section)>", "\n", h)
    t = re.sub(r"<[^>]+>", "", h)
    import html as H
    return H.unescape(t)


def article(name, state):
    """REST API (the action API throttles generic User-Agents). Returns title, revision, plain text."""
    full = ST.get(state, state)
    for t in (f"{name}, {full}", name):
        q = urllib.parse.quote(t.replace(" ", "_"), safe="")
        sm = fetch(REST + "summary/" + q, True)
        if not sm or sm.get("type") != "standard": continue
        if t == name and full not in (sm.get("extract") or "") + (sm.get("description") or ""): continue
        title = sm["titles"]["canonical"]
        h = fetch(REST + "html/" + urllib.parse.quote(title, safe=""), False)
        if not h: continue
        return title.replace("_", " "), sm.get("revision"), html_text(h)
    return None, None, ""


def candidates(txt):
    txt = re.sub(r"\n+", " ", txt)
    sents = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"])", txt)
    out = []
    for s in sents:
        if not RAIL.search(s): continue
        ys = [int(y) for y in YEAR.findall(s)]
        if not ys: continue
        out.append(dict(quote=s.strip()[:600], years=ys, arrive=bool(ARRIVE.search(s))))
    return out


def main(inp, outp):
    done = set()
    if os.path.exists(outp):
        done = {json.loads(l)["gnis_id"] for l in open(outp)}
    with open(outp, "a") as f:
        for r in csv.DictReader(open(inp)):
            if int(r["gnis_id"]) in done: continue
            title, rev, txt = article(r["name"], r["state"])
            c = candidates(txt) if txt else []
            ay = [min(x["years"]) for x in c if x["arrive"]]
            rec = dict(gnis_id=int(r["gnis_id"]), name=r["name"], state=r["state"], title=title, revid=rev,
                       url=("https://en.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_")))
                       if title else None, n_chars=len(txt), candidates=c, auto_year=min(ay) if ay else None)
            f.write(json.dumps(rec) + "\n"); f.flush()
            time.sleep(2)


if __name__ == "__main__":
    main(*sys.argv[1:3])
