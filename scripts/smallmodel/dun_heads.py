#!/usr/bin/env python3
"""Running heads of Dun Reference Book pages: read them and say what they name.

The running head is the line printed above the five columns of a page. On an ordinary page it names the state
("MISSISSIPPI--She Sum", "Cha Che--ILLINOIS"); on a page that opens inside a large city it names the city
("CHICAGO, ILL.--Joh Kah", "NEW YORK CITY--MANHATTAN AND BRONX--Fag"). The crop readers are trained to leave it out,
yet it is the only place a page inside a city says which city it is: the full-width heading that opens a city is
printed once. dun_towns.py therefore takes the head as the authority for where each page starts (2026-12-11; before
that a city flag was carried from page to page, and one lost flag gave every later page of Chicago to CHESTNUT).

read_heads() needs no download: the head lies in the top of the first-segment crops, so the top of the five crops of
a page side is put side by side and read by the released GLM-OCR model, about 0.2 s a request. The whole band is
read first. The model reads down the first column before it comes to the right-hand end of the head, so on a
right-hand page ("Kah Kea--CHICAGO, ILL.", set at the outer edge) that read stops before the city's name: when it names
neither a state nor a city, the right-hand two thirds are read, then the left-hand two thirds, and the first read that
names one is kept. (Two halves alone cut centred heads in two: "BALTI" and "MORE, MD.", card test 2026-12-11.)

Usage: dun_heads.py <crops dir> <out.json> --model glm-ocr [--url http://127.0.0.1:8101/v1] [--api-key K]
Writes {"<image 4 digits>_<L|R>": "<text as read>"}; parse_head() turns a text into ("state", STATE) or
("city", CITY, STATE)."""
import base64, difflib, io, json, re, sys, urllib.request
from pathlib import Path

STATES = [w.replace("_", " ") for w in """ALABAMA ALASKA ARIZONA ARKANSAS CALIFORNIA COLORADO CONNECTICUT DELAWARE FLORIDA GEORGIA HAWAII
    IDAHO ILLINOIS INDIANA IOWA KANSAS KENTUCKY LOUISIANA MAINE MARYLAND MASSACHUSETTS MICHIGAN MINNESOTA MISSISSIPPI MISSOURI MONTANA
    NEBRASKA NEVADA OHIO OKLAHOMA OREGON PENNSYLVANIA TENNESSEE TEXAS UTAH VERMONT VIRGINIA WASHINGTON WISCONSIN WYOMING NEW_HAMPSHIRE
    NEW_JERSEY NEW_MEXICO NEW_YORK NORTH_CAROLINA NORTH_DAKOTA RHODE_ISLAND SOUTH_CAROLINA SOUTH_DAKOTA WEST_VIRGINIA DISTRICT_OF_COLUMBIA
    INDIAN_TERRITORY""".split()]
# the state after a city's name in a running head ("CHICAGO, ILL."), letters only
ABBR = dict(ALA="ALABAMA", ARIZ="ARIZONA", ARK="ARKANSAS", CAL="CALIFORNIA", CALIF="CALIFORNIA", COLO="COLORADO", COL="COLORADO", CONN="CONNECTICUT",
            DEL="DELAWARE", DC="DISTRICT OF COLUMBIA", FLA="FLORIDA", GA="GEORGIA", ILL="ILLINOIS", ILLS="ILLINOIS", IND="INDIANA", IA="IOWA",
            KAN="KANSAS", KANS="KANSAS", KAS="KANSAS", KY="KENTUCKY", LA="LOUISIANA", ME="MAINE", MD="MARYLAND", MASS="MASSACHUSETTS",
            MICH="MICHIGAN", MINN="MINNESOTA", MISS="MISSISSIPPI", MO="MISSOURI", MONT="MONTANA", NEB="NEBRASKA", NEBR="NEBRASKA", NEV="NEVADA",
            NH="NEW HAMPSHIRE", NJ="NEW JERSEY", NM="NEW MEXICO", NMEX="NEW MEXICO", NY="NEW YORK", NC="NORTH CAROLINA", ND="NORTH DAKOTA",
            NDAK="NORTH DAKOTA", O="OHIO", OKLA="OKLAHOMA", ORE="OREGON", OREG="OREGON", PA="PENNSYLVANIA", PENN="PENNSYLVANIA", PENNA="PENNSYLVANIA",
            RI="RHODE ISLAND", SC="SOUTH CAROLINA", SD="SOUTH DAKOTA", SDAK="SOUTH DAKOTA", TENN="TENNESSEE", TEX="TEXAS", VT="VERMONT",
            VA="VIRGINIA", WASH="WASHINGTON", WVA="WEST VIRGINIA", WIS="WISCONSIN", WYO="WYOMING")
ABBR.update({x.replace(" ", ""): x for x in STATES})


def parse_head(text):
    """A running head as read -> ("state", STATE), ("city", CITY, STATE or "") or None when it is neither.
    "MISSISSIPPI--She Sum", "Cha Che--ILLINOIS", "Riv-KENTUCKY Sal", "CHICAGO, ILL.--Joh Kah", "Pro Cor--BALTIMORE MD",
    "NEW YORK CITY--MANHATTAN AND BRONX--Fag"; and the full-width heading of a city that starts at the top of a page,
    "KANSAS CITY WYANDOTTE CO. KAN". The short pieces in small letters are the first and last name on the page.
    The first line that gives a state or a city counts (a tall band also holds the first lines of the columns)."""
    for line in (text or "").split("\n")[:6]:
        line = line.replace("10WA", "IOWA").replace("0HIO", "OHIO")
        # the runs of words in capitals: "CHICAGO, ILL.", "NEW YORK CITY", "MANHATTAN AND BRONX"
        for run in re.findall(r"(?<![A-Za-z])[A-Z][A-Z.'&]*(?:[ ,]+[A-Z][A-Z.'&]*(?![a-z]))*(?![a-z])", line):
            up = re.sub(r"[^A-Z ]", "", run).strip()
            up = re.sub(r"^TERRITORY OF | TERRITORY$", "", up).strip()         # "HAWAII TERRITORY--Hon" (January 1920)
            if len(up.replace(" ", "")) < 3: continue
            if up.startswith(("NEW YORK CITY", "BOROUGH OF ")): return ("city", "NEW YORK CITY", "NEW YORK")
            st = up if up in STATES else None
            if not st and len(up) >= 5:
                st = next(iter(difflib.get_close_matches(up, STATES, 1, 0.84)), None)
                pre = [x for x in STATES if x.startswith(up)]
                if not st and len(up) >= 6 and len(pre) == 1: st = pre[0]            # cut off at the edge: "MASSACHU"
            if st: return ("state", st)
            head = run.split(",")[0] if re.search(r",.*\bCO\b", run) else None    # "SIOUX CITY, WOODBURY CO. IOWA"
            tok = [t for t in re.split(r"[\s.,]+", run) if t]
            for k in (1, 2, 3):                                                   # the state: the last one to three pieces
                st = ABBR.get("".join(tok[-k:])) if len(tok) > k else None
                if not st: continue
                city = tok[:-k]
                if city and city[-1] in ("CO", "COUNTY"): city = city[:-2]          # "KANSAS CITY WYANDOTTE CO": the county goes
                city = (head or " ".join(city)).strip(" .,")
                city = re.sub(r"^(ST|MT|FT) ", r"\1. ", city)
                if len(city) >= 3 and (city not in STATES or st == "DISTRICT OF COLUMBIA"): return ("city", city, st)
    return None


def is_opening(text):
    """True when the line that names the city is the city's own full-width heading ("KANSAS CITY WYANDOTTE CO. KAN"),
    which stands at the top of the page where the city starts, and not a running head: the page before such a page
    did not end inside the city."""
    for line in (text or "").split("\n")[:6]:
        if parse_head(line): return bool(re.search(r"\bCO(?:UNTY)?\b", line))
    return False


def read_band(band, model, url="http://127.0.0.1:8101/v1", api_key=None, key=""):
    """The running head in `band`, a picture of the top of a page side (PIL image): the text of the first read that
    names a state or a city, else of the whole band (see the module docstring for the three reads)."""
    hdr = {"Content-Type": "application/json", **({"Authorization": "Bearer " + api_key} if api_key else {})}; w = band.width; first = None
    for part in (band, band.crop((w // 3, 0, w, band.height)), band.crop((0, 0, 2 * w // 3, band.height))):
        b = io.BytesIO(); part.save(b, "JPEG", quality=85)
        body = dict(model=model, temperature=0, max_tokens=120, messages=[{"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()}}, {"type": "text", "text": "Text Recognition:"}]}])
        try:
            r = json.load(urllib.request.urlopen(urllib.request.Request(url.rstrip("/") + "/chat/completions", json.dumps(body).encode(), hdr), timeout=300))
            text = "\n".join([l for l in (r["choices"][0]["message"]["content"] or "").split("\n") if l.strip()][:4])
        except Exception as e: text = ""; print("running head FAILED", key, repr(e)[:120], file=sys.stderr, flush=True)
        first = text if first is None else first
        if parse_head(text): return text
    return first or ""


def read_heads(crops_dir, model, url="http://127.0.0.1:8101/v1", api_key=None, top=470, scale=0.6):
    """{"NNNN_S": text} for every page side that has first-segment crops in `crops_dir` (with its *_crops.json).
    A crop box may start above the head (the page margin) or just above it, so 470 pixels from the top are taken."""
    from PIL import Image
    crops_dir = Path(crops_dir); sides = {}
    for cj in sorted(crops_dir.glob("*_crops.json")):
        for c in json.load(open(cj)):
            m = re.search(r"_(\d{4})_([LR])_c(\d)_s1\.jpg$", c.get("file", "")); g = re.search(r"/(\d+),(\d+),(\d+),(\d+)/full/", c.get("iiif_full_res", ""))
            if m and g and (crops_dir / c["file"]).is_file():
                sides.setdefault(f"{m.group(1)}_{m.group(2)}", []).append((int(g.group(1)), int(g.group(2)), crops_dir / c["file"]))
    out = {}
    for key, cs in sorted(sides.items()):
        x0 = min(c[0] for c in cs); y0 = min(c[1] for c in cs); ims = [(x, y, Image.open(f).convert("L")) for x, y, f in cs]
        band = Image.new("L", (max(x + im.width for x, y, im in ims) - x0, top), 255)
        for x, y, im in ims: band.paste(im.crop((0, 0, im.width, max(1, top - (y - y0)))), (x - x0, y - y0))
        out[key] = read_band(band.resize((max(1, int(band.width * scale)), max(1, int(band.height * scale)))), model, url, api_key, key)
    return out


if __name__ == "__main__":
    a = sys.argv[1:]; opt = lambda n, d=None: a[a.index(n) + 1] if n in a else d
    h = read_heads(a[0], opt("--model", "glm-ocr"), opt("--url", "http://127.0.0.1:8101/v1"), opt("--api-key"))
    json.dump(h, open(a[1], "w"), indent=1, ensure_ascii=False)
    print(len(h), "running heads:", "; ".join(f"{k} {parse_head(v) or '?'}" for k, v in sorted(h.items())))
