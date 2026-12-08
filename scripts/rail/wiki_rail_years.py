"""Fetch the Wikipedia article of each town and extract sentences that date the railroad's arrival.

Input CSV needs gnis_id, name, state (2-letter). Output JSONL, one line per town: the article title, URL, revision
id, and candidate sentences (rail word + a year 1826-1925) with the years in them, plus a regex guess `auto_year`:
the earliest year in a sentence that has an arrival verb ("reached", "arrived", "came", "built through", ...).
Article text is CC BY-SA 4.0 (Wikipedia); only short quotes are kept, with the article URL and revision.

Usage: python scripts/rail/wiki_rail_years.py <towns.csv> <out.jsonl>
Plain-text extracts via the MediaWiki API (prop=extracts), one request per town, polite rate, generic User-Agent.
"""
import sys, re, json, time, csv, os, urllib.parse, urllib.request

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
                    r"complet(ed|ion)|opened|complete|platted|founded|established|located|routed|"
                    r"brought|ran through|passed through|through the (?:town|village|city))\b", re.I)


def get(params):
    params.update(format="json", formatversion=2)
    req = urllib.request.Request(API + "?" + urllib.parse.urlencode(params), headers={"User-Agent": UA})
    for k in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r: return json.load(r)
        except Exception as e:
            print("retry", e, file=sys.stderr); time.sleep(5 * (k + 1))
    return {}


def article(name, state):
    full = ST.get(state, state)
    for t in (f"{name}, {full}", name):
        j = get(dict(action="query", prop="extracts|revisions|pageprops", explaintext=1, redirects=1, titles=t,
                     rvprop="ids"))
        pg = (j.get("query") or {}).get("pages") or [{}]
        p = pg[0]
        if p.get("missing") or "extract" not in p: continue
        if "disambiguation" in (p.get("pageprops") or {}): continue
        txt = p["extract"]
        if t == name and full not in txt[:3000]: continue     # bare title must be about a place in this state
        return p["title"], p.get("revisions", [{}])[0].get("revid"), txt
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
            time.sleep(0.5)


if __name__ == "__main__":
    main(*sys.argv[1:3])
