"""Frame index of NARA microfilm T947 (Records of Farmers' Marketing and Purchasing Cooperatives, RG 103, series NAID
688989625): one row per digital object (one microfilm frame = one side of one record card), classified from NARA's
own extracted OCR text as a card front, a card back ("OUT OF BUSINESS" side) or other (reel targets, blanks), with
the front's commodity code, state, name and town as the OCR gives them, and the card each frame belongs to (a front
and the frames up to the next front: its back, or a continuation card).

Input: <ocr dir> of <fileunit naId>.jsonl.gz (t947_harvest.py) and the file-unit search result fileunits.json.
Output: data/coops/t947_frames.csv.gz.

  python3 -I data/coops/tools/t947_frames.py <ocr dir> <fileunits.json> <out.csv.gz>

The commodity code printed top left of a front (e.g. "6 BMQT") gives the co-op's line: 6 grain, 7 livestock,
2 dairy, 101 general store, 198/199/190 farm-supply purchasing, 5 fruit and vegetables, 9 poultry and eggs,
98 miscellaneous marketing (tabulated against the ENTERPRISE line, reels 21-22). The OCR is rough: the state and
town here only plan the harvest and the task order; the readings (coop_cards) give the real values.
"""
import csv, glob, gzip, io, json, os, re, sys

STATES = {"Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA", "Colorado": "CO",
          "Connecticut": "CT", "Delaware": "DE", "Florida": "FL", "Georgia": "GA", "Hawaii": "HI", "Idaho": "ID",
          "Illinois": "IL", "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA",
          "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN",
          "Mississippi": "MS", "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "Nevada": "NV",
          "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY", "North Carolina": "NC",
          "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR", "Pennsylvania": "PA",
          "Puerto Rico": "PR", "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN",
          "Texas": "TX", "Utah": "UT", "Vermont": "VT", "Virginia": "VA", "Washington": "WA", "West Virginia": "WV",
          "Wisconsin": "WI", "Wyoming": "WY"}
ABBR = {"ala": "AL", "ariz": "AZ", "ark": "AR", "calif": "CA", "cal": "CA", "colo": "CO", "conn": "CT", "del": "DE",
        "fla": "FL", "ga": "GA", "ida": "ID", "ill": "IL", "ind": "IN", "ia": "IA", "iowa": "IA", "kans": "KS",
        "kan": "KS", "ky": "KY", "la": "LA", "me": "ME", "md": "MD", "mass": "MA", "mich": "MI", "minn": "MN",
        "miss": "MS", "mo": "MO", "mont": "MT", "nebr": "NE", "neb": "NE", "nev": "NV", "nh": "NH", "nj": "NJ",
        "nmex": "NM", "nm": "NM", "ny": "NY", "nc": "NC", "ndak": "ND", "nd": "ND", "ohio": "OH", "okla": "OK",
        "ore": "OR", "oreg": "OR", "pa": "PA", "penn": "PA", "ri": "RI", "sc": "SC", "sdak": "SD", "sd": "SD",
        "tenn": "TN", "tex": "TX", "utah": "UT", "vt": "VT", "va": "VA", "wash": "WA", "wva": "WV", "wis": "WI",
        "wisc": "WI", "wyo": "WY"}
FIELD = re.compile(r"^(MEMBERSHIP|BUSINESS|ENTERPRISE|YEAR|MEMBERS|SELLING|BUYING|ORGANIZED)\b")
CODE = re.compile(r"^\s*(\d{1,3})\s+([A-Z]{1,9})\s*$")
LINE = {"6": "grain", "7": "livestock", "2": "dairy", "101": "store", "198": "purchasing", "199": "purchasing",
        "190": "purchasing", "5": "fruit_veg", "9": "poultry_eggs", "98": "misc_marketing", "4": "cotton",
        "3": "fruit_veg", "1": "cotton", "8": "nuts", "11": "special_crops"}


def state_of(line):
    s = line.strip().rstrip(",.").strip()
    if s in STATES:
        return STATES[s]
    k = re.sub(r"[^a-z]", "", s.lower())
    return ABBR.get(k) if len(s) <= 10 else None


def kind_of(t):
    if re.search(r"OUT OF BUSINESS", t[:200]) or ("YEARS ACTIVE" in t and "CAUSE" in t):
        return "back"
    if re.search(r"ENTERPRISE|MEMBERSHIP|SELLING|BUYING", t):
        return "front"
    return "other"


def front_head(t):
    """(code, state, name, town, county) from the OCR of a front (any may be "")"""
    lines = [l.strip() for l in t.split("\n") if l.strip()]
    code = ""
    if lines and CODE.match(lines[0]):
        code = CODE.match(lines[0]).group(1)
        lines = lines[1:]
    head = []
    for l in lines[:12]:
        if FIELD.match(l):
            break
        head.append(l)
    si = next((k for k, l in enumerate(head) if state_of(l)), None)
    if si is None:
        return code, "", " ".join(head[:1]), "", ""
    name = " ".join(head[:si]).rstrip(",")
    rest = [l for l in head[si + 1:] if not re.fullmatch(r"[\d /]+", l)]
    town = rest[0].rstrip(",") if rest else ""
    county = re.sub(r"\s*\d+\s*/?$", "", rest[1]).rstrip(",") if len(rest) > 1 else ""
    return code, state_of(head[si]), name, town, county


KW = [("grain", r"elevat|eltr|grain|wheat|equity exch|farmers.{0,12}exchange"), ("store", r"\bstore\b|mercantile|merc\.|general mdse"),
      ("purchasing", r"purchas|supply|\boil\b|petroleum|coal|fertili|\bfeed\b"), ("livestock", r"live ?stock|shipping ass"),
      ("dairy", r"cream|dairy|cheese|milk"), ("fruit_veg", r"fruit|vegetab|potato|apple|tomato|melon|berr"),
      ("poultry_eggs", r"poultry|\beggs?\b"), ("cotton", r"cotton|\bgin\b")]


def kw_line(t):
    """the line of business from the OCR words of a front's name / ENTERPRISE / SELLING lines (no code readable)"""
    m = re.search(r"ENTERPRISE([^\n]*\n?[^\n]*)", t)
    blob = (t[:300] + " " + (m.group(1) if m else "")).lower()
    for k, rx in KW:
        if re.search(rx, blob):
            return k
    return ""


def reel_of(rec):
    for p in rec.get("physicalOccurrences", []):
        for m in p.get("mediaOccurrences", []):
            return int(m.get("containerId", "Reel 99").split()[-1])
    return 99


def main(ocr_dir, fu_path, out):
    fu = {x["_source"]["record"]["naId"]: x["_source"]["record"] for x in json.load(open(fu_path))["body"]["hits"]["hits"]}
    rows = []
    for na, rec in sorted(fu.items(), key=lambda kv: reel_of(kv[1])):
        reel = reel_of(rec)
        f = os.path.join(ocr_dir, f"{na}.jsonl.gz")
        text = {}
        if os.path.exists(f):
            for l in gzip.open(f, "rt"):
                o = json.loads(l)
                text[str(o["objectId"])] = o.get("extractedText") or ""
        card, cstate, ccode, cline = None, "", "", ""
        for i, do in enumerate(rec.get("digitalObjects", [])):
            oid = str(do["objectId"])
            fn = do["objectFilename"]
            if not fn.endswith(".tif"):
                continue        # the reel's whole-film PDF (T947-00NN.pdf; t947_images.py renders the frames from it)
            frame = int(re.search(r"-(\d{5})\.tif", fn).group(1))
            t = text.get(oid)
            k = kind_of(t) if t is not None else "noocr"
            code = st = name = town = county = ""
            if k == "front":
                code, st, name, town, county = front_head(t)
                card = f"{reel:02d}-{frame:05d}"
                cstate = st or cstate          # a front without a readable state: the reel's running state
                ccode = code
                cline = LINE.get(code) or kw_line(t)
            rows.append({"reel": reel, "frame": frame, "object_id": oid, "fileunit_naid": na,
                         "fileunit_title": rec["title"], "filename": fn, "bytes": do.get("objectFileSize", ""),
                         "kind": k, "card": card or "", "code": code if k == "front" else (ccode if card else ""),
                         "line": cline if card else "",
                         "state_ocr": st if k == "front" else "", "state_run": cstate,
                         "name_ocr": name[:80], "town_ocr": town[:40], "county_ocr": county[:30]})
    cols = list(rows[0])
    buf = io.StringIO()
    w = csv.DictWriter(buf, cols)
    w.writeheader()
    w.writerows(rows)
    with gzip.open(out, "wt", encoding="utf-8", newline="") as g:
        g.write(buf.getvalue())
    import collections
    print(len(rows), "frames;", collections.Counter(r["kind"] for r in rows))


if __name__ == "__main__":
    main(*sys.argv[1:4])
