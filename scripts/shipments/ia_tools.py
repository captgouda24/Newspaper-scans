"""Small Internet Archive helpers for the shipments/terminal source survey.
  python3 ia_tools.py search 'QUERY'            metadata search (advancedsearch)
  python3 ia_tools.py fts '"PHRASE"'             full-text search across IA (beta FTS endpoint)
  python3 ia_tools.py survey REGEX ID [ID...]    leaves (0-based n index, as in /page/nN) whose OCR matches REGEX
  python3 ia_tools.py page ID N                  print OCR text of leaf N
OCR comes from the item's hocr searchtext + page index, or from _djvu.xml (Google scans). Cache: $SHP_CACHE."""
import sys, os, tempfile, re, json, gzip, time, urllib.request, urllib.parse
from collections import Counter
UA = "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
CACHE = os.environ.get("SHP_CACHE", os.path.join(tempfile.gettempdir(), "shp_cache"))

def fetch(url, path=None, tries=3):
    if path and os.path.exists(path) and os.path.getsize(path) > 0:
        return path
    err = None
    for i in range(tries):
        try:
            data = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=180).read()
            if path is None:
                return data
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, "wb").write(data)
            return path
        except Exception as e:
            err = e
            if getattr(e, "code", None) == 404: break
            time.sleep(3 * (i + 1))
    raise err

def search(q, rows=500, fields="identifier,title,date,year,volume,imagecount"):
    params = [("q", q), ("rows", str(rows)), ("output", "json")] + [("fl[]", f) for f in fields.split(",")]
    return json.loads(fetch("https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(params)))["response"]["docs"]

def fts(q, n=100, page=1):
    u = "https://archive.org/services/search/beta/page_production/?" + urllib.parse.urlencode(
        {"user_query": q, "hits_per_page": n, "page": page, "service_backend": "fts"})
    h = json.loads(fetch(u)).get("response", {}).get("body", {}).get("hits", {})
    return h.get("total"), h.get("hits", [])

def _pages_hocr(ident):
    d = f"{CACHE}/{ident}"
    st = fetch(f"https://archive.org/download/{ident}/{ident}_hocr_searchtext.txt.gz", f"{d}/searchtext.txt.gz")
    pi = fetch(f"https://archive.org/download/{ident}/{ident}_hocr_pageindex.json.gz", f"{d}/pageindex.json.gz")
    try:
        pn = json.load(open(fetch(f"https://archive.org/download/{ident}/{ident}_page_numbers.json", f"{d}/page_numbers.json")))
        printed = {p.get("leafNum"): p.get("pageNumber") for p in pn.get("pages", [])}
    except Exception:
        printed = {}
    text = gzip.open(st, "rt", encoding="utf-8", errors="replace").read()
    idx = json.load(gzip.open(pi, "rt"))
    return [(n, printed.get(n + 1, ""), text[e[0]:e[1]]) for n, e in enumerate(idx)]

def _pages_djvu(ident):
    import xml.etree.ElementTree as ET
    x = fetch(f"https://archive.org/download/{ident}/{ident}_djvu.xml", f"{CACHE}/{ident}/djvu.xml")
    out = []
    for ev, el in ET.iterparse(x):
        if el.tag == "OBJECT":
            out.append((len(out), "", " ".join(w.text or "" for w in el.iter("WORD")))); el.clear()
    return out

def pages(ident):
    try:
        return _pages_hocr(ident)
    except Exception:
        return _pages_djvu(ident)

def survey(pat, ident):
    P = pages(ident)
    yrs = Counter(re.findall(r"\b(18[4-9]\d|19[0-2]\d)\b", " ".join(p[2] for p in P[:12]))).most_common(4)
    title = " ".join(" ".join(p[2] for p in P[2:9]).split())[:170]
    hits = [p for p in P if pat.search(p[2])]
    return P, yrs, title, hits

if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "search":
        for d in search(sys.argv[2]):
            print(d.get("identifier"), "|", str(d.get("year") or d.get("date", ""))[:10], "|", d.get("imagecount"), "|", str(d.get("title"))[:110], "|", d.get("volume", ""))
    elif cmd == "fts":
        tot, hits = fts(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 100)
        print("total", tot)
        for h in hits:
            f = h.get("fields", {}); hl = h.get("highlight", {}) or {}
            snip = " ".join(sum([v if isinstance(v, list) else [v] for v in hl.values()], []))[:220].replace("\n", " ")
            print(f.get("identifier"), "|", f.get("year"), "|", str(f.get("title"))[:90], "||", snip)
    elif cmd == "survey":
        pat = re.compile(sys.argv[2], re.I)
        for ident in sys.argv[3:]:
            try:
                P, yrs, title, hits = survey(pat, ident)
            except Exception as e:
                print("==", ident, "ERR", e); continue
            print(f"== {ident} leaves={len(P)} years_front={yrs}\n   {title}")
            if hits:
                ls = [h[0] for h in hits]
                print(f"   hits {len(ls)}: leaves {ls[:80]}{'...' if len(ls) > 80 else ''}; printed {hits[0][1]}-{hits[-1][1]}")
            sys.stdout.flush()
    elif cmd == "page":
        P = pages(sys.argv[2]); n = int(sys.argv[3]); print(P[n][1], P[n][2])
