"""Locate each state's route sections in an Automobile Blue Book volume from the archive.org per-page OCR.

Usage: python3 -I scripts/maps/30_bluebook_state_ranges.py <dir with {id}_hocr_searchtext.txt.gz,
       {id}_hocr_pageindex.json.gz> <out.csv> <ia_id>...

The OCR scrambles the mileage columns but keeps route headers ("Route 301 - Stevens Point to Oshkosh, Wis. - 79.1 m.")
and section intros ("STEVENS POINT SECTION ROUTES 301 TO 310") mostly intact. Each section gets the state that most
of its route headers' destinations are in; a state's leaf ranges are the merged leaf spans of its sections.
Leaves are 0-based archive.org page indices (the n in https://archive.org/download/<id>/page/n<leaf>_w1300.jpg).
Output rows: ia_id, state, leaf_ranges, n_routes, n_sections, sections, first_route, last_route, plus a volume-level
row (state="ALL") with the territory text found in the front matter.
"""
import sys, gzip, json, re, collections, csv
ST = {"ia": "IA", "iowa": "IA", "neb": "NE", "nebr": "NE", "nebraska": "NE", "kan": "KS", "kans": "KS",
      "kansas": "KS", "o": "OH", "ohio": "OH", "mich": "MI", "michigan": "MI", "ill": "IL", "ind": "IN",
      "wis": "WI", "minn": "MN", "mo": "MO", "ky": "KY", "pa": "PA", "colo": "CO", "okla": "OK", "s. d": "SD",
      "s.d": "SD", "n. d": "ND", "n.d": "ND", "w. va": "WV", "tenn": "TN", "ont": "ON", "wyo": "WY", "tex": "TX",
      "ark": "AR", "n. y": "NY", "n.y": "NY", "mont": "MT", "n. m": "NM", "va": "VA", "md": "MD", "n. j": "NJ",
      "111": "IL", "lll": "IL", "0": "OH", "la": "IA", "ia": "IA", "o": "OH", "n. dak": "ND", "s. dak": "SD", "nev": "NV", "cal": "CA", "ariz": "AZ", "utah": "UT", "idaho": "ID", "ore": "OR", "wash": "WA", "ga": "GA", "fla": "FL", "ala": "AL", "miss": "MS", "n. c": "NC", "s. c": "SC", "del": "DE", "d. c": "DC", "conn": "CT", "mass": "MA", "vt": "VT", "n. h": "NH", "me": "ME", "r. i": "RI", "que": "QC", "man": "MB", "sask": "SK", "alta": "AB", "b. c": "BC", "minn": "MN", "kas": "KS", "ia": "IA", "wisc": "WI"}
# "Route 981 - Des Moines, la., to Kansas City, Mo. - 232.7 m."   (origin state printed only when it differs)
HDR = re.compile(r"Route\s+(\d{1,4})\s*[a-dA-D]?\s*[\u2014\u2013\-]+\s*([A-Z][^\u2014\u2013]{1,40}?)(?:,\s*([A-Z][a-z]{0,6}\.?(?:\s?[A-Z][a-z]{0,3}\.)?|111\.|la\.))?,?\s+to\s+"
                 r"([A-Z][^\u2014\u2013]{1,60}?),?\s+([A-Z][a-z]{0,8}\.?(?:\s?[A-Z][a-z]{0,3}\.)?|111\.|la\.)\s*[\u2014\u2013\-]+\s*(\d{1,4}\.\d)", re.S)
SEC = re.compile(r"([A-Z][A-Z\.\-' ]{2,40}?)\s+SECTION\s+(?:ROUTES?)\s+(\d{1,4})\s+(?:TO|to)\s+(\d{1,4})")
def st(s):
    if s.strip().rstrip(".") == "La": return "LA"   # Louisiana; Iowa's "Ia." is OCRed as lower-case "la."
    k = s.lower().rstrip(".").strip()
    return ST.get(k)
def ranges(leaves, gap=6):
    leaves = sorted(set(leaves)); out = []
    for l in leaves:
        if out and l - out[-1][1] <= gap: out[-1][1] = l
        else: out.append([l, l])
    return out
CITY = collections.defaultdict(collections.Counter)  # destination name -> states, over all volumes read
# route centres whose state the destination tally cannot give (hubs are rarely a destination in their own volume)
HUB = {"chicago": "IL", "rockford": "IL", "quincy": "IL", "champaign": "IL", "peoria": "IL", "minneapolis": "MN",
       "stpaul": "MN", "duluth": "MN", "kansascity": "MO", "stlouis": "MO", "omaha": "NE", "lincoln": "NE",
       "desmoines": "IA", "siouxcity": "IA", "topeka": "KS", "wichita": "KS", "wheeling": "WV", "toledo": "OH",
       "cleveland": "OH", "columbus": "OH", "cincinnati": "OH", "detroit": "MI", "grandrapids": "MI",
       "milwaukee": "WI", "indianapolis": "IN", "louisville": "KY", "denver": "CO", "dubuque": "IA",
       "davenport": "IA", "cedarrapids": "IA", "councilbluffs": "IA", "saginaw": "MI", "lansing": "MI"}
def key(name): return re.sub(r"[^a-z]", "", name.lower().split("-")[0].split(" and ")[0])
def parse(d, i):
    t = gzip.open(f"{d}/{i}_hocr_searchtext.txt.gz", "rt", errors="replace").read()
    idx = json.load(gzip.open(f"{d}/{i}_hocr_pageindex.json.gz"))
    pages = [t[a:b] for a, b, *_ in idx]
    front = " ".join(re.sub(r"\s+", " ", p) for p in pages[:40])
    terr = re.findall(r"(Vol(?:ume|\.)\s*(?:\d+|One|Two|Three|Four|Five|Six|Seven|Eight|Nine|Ten|Eleven|Twelve)[^.]{0,120})", front)
    hdrs = []; secs = []
    for n, p in enumerate(pages):
        q = re.sub(r"\s+", " ", p)
        for m in HDR.finditer(q):
            hdrs.append(dict(leaf=n, route=int(m.group(1)), origin=m.group(2).strip(), dest=m.group(4).strip(),
                             ost=st(m.group(3)) if m.group(3) else None, st=st(m.group(5)), mi=float(m.group(6))))
        for m in SEC.finditer(q):
            secs.append(dict(leaf=n, name=m.group(1).strip().title(), a=int(m.group(2)), b=int(m.group(3))))
    # dedupe sections by (a,b)
    seen = {}; 
    for s in secs: seen.setdefault((s["a"], s["b"]), s)
    secs = sorted(seen.values(), key=lambda s: s["leaf"])
    for h in hdrs:
        if h["st"]: CITY[key(h["dest"])][h["st"]] += 1
    return pages, terr, hdrs, secs
def run(i, pages, terr, hdrs, secs):
    """A route's state is its origin's state: printed in the header when it differs from the destination's,
    otherwise the destination's. A state's leaves are the leaves of its route headers, merged across gaps of
    <= 6 leaves (running directions of one route rarely exceed 6 pages)."""
    per_state = collections.defaultdict(lambda: dict(leaves=[], routes=set(), origins=collections.Counter()))
    for h in hdrs:
        s_ = h["ost"] or h["st"]
        if not s_: continue
        P = per_state[s_]; P["leaves"].append(h["leaf"]); P["routes"].add(h["route"]); P["origins"][h["origin"]] += 1
    rows = [dict(ia_id=i, state="ALL", leaf_ranges=f"0-{len(pages)-1}", n_routes=len({h['route'] for h in hdrs}),
                 n_leaves="", top_origins="", first_route="", last_route="",
                 territory=" | ".join(dict.fromkeys(x.strip() for x in terr))[:600])]
    for state, P in sorted(per_state.items()):
        rr = [r for r in ranges(P["leaves"])]
        rows.append(dict(ia_id=i, state=state, leaf_ranges=";".join(f"{a}-{b}" for a, b in rr),
                         n_routes=len(P["routes"]), n_leaves=sum(b - a + 2 for a, b in rr),
                         top_origins="; ".join(f"{o} ({c})" for o, c in P["origins"].most_common(8)),
                         first_route=min(P["routes"]), last_route=max(P["routes"]), territory=""))
    return rows
if __name__ == "__main__":
    d, out, ids = sys.argv[1], sys.argv[2], sys.argv[3:]
    allr = []
    parsed = {}
    for i in ids:
        try: parsed[i] = parse(d, i)
        except FileNotFoundError as e: print("missing", i, e, file=sys.stderr)
    for i, P in parsed.items(): allr += run(i, *P)
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(allr[0])); w.writeheader(); w.writerows(allr)
