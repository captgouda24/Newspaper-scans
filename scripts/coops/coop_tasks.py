"""The coop_cards queue task type (work/types/coop_cards.md): 10-14 record cards of farmers' marketing and purchasing
co-operatives from NARA microfilm T947 (RG 103, series NAID 688989625) -> one record per co-op card: name, town,
county, state, line of business, year organized, incorporated, year out of business and the cause as printed,
members and sales by year.

Same interface as scripts/maps/bluebook_tasks.py and scripts/stat_tables/table_tasks.py, so scripts/markets/feeder.py
and single_reader.py hand these tasks to the reader lanes as fallback work (no LoC images: the card images are on
Hugging Face, coops/t947/images/reelNN/T947-00NN-FFFFF.jpg, staged by data/coops/tools/t947_images.py): prepare,
rules + task_block (the single-shot prompt), image_labels, parse_reply, validate, write, check_out, agent_prompt.

    python3 scripts/coops/coop_tasks.py validate PARAMS.json OUT_DIR     # exit 0 if OUT_DIR/cards.json is valid
    python3 scripts/coops/coop_tasks.py prompt PARAMS.json               # the single-shot prompt text
    python3 scripts/coops/coop_tasks.py fetch PARAMS.json WORKDIR        # the task's card images into WORKDIR/img
    python3 scripts/coops/coop_tasks.py score --gold GOLD_DIR --results RESULTS_DIR   # calibration (queue.py)
"""
import difflib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request

TYPES = ("coop_cards",)
OUT_NAME = "cards.json"
HF_REPO = "captgouda24/newspaper-ads-data"
HF_DIR = "coops/t947/images"
HF_URL = "https://huggingface.co/datasets/" + HF_REPO + "/resolve/main/{path}"
NARA_TIF = "https://catalog.archives.gov/medialz/dc-metro/rg-103/688989625/T947/T947-{reel:04d}/{fid}.tif"
UA = "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
FID = re.compile(r"^T947-(\d{4})-(\d{5})$")
STATES = {"AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA", "HI", "ID", "IL", "IN", "IA", "KS", "KY",
          "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH",
          "OK", "OR", "PA", "PR", "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY"}
BUSINESS = ("grain", "livestock", "dairy", "store", "purchasing", "fruit_veg", "poultry_eggs", "cotton", "wool",
            "tobacco", "other")
Y0, Y1 = 1840, 1960

RULES = """FARMERS' CO-OPERATIVE RECORD CARDS (coop_cards/v1). The images are microfilmed 5x8-inch index cards of \
the US Department of Agriculture's co-operative division (NARA microfilm T947, about 1913-1943): ONE CARD PER \
FARMERS' CO-OPERATIVE (elevator, store, creamery, shipping association ...). Each image is ONE side of one card. A \
card's FRONT has, at the top, a commodity code ("6 BMQT"), the co-op's NAME, its STATE (at the right, "Ind.", \
"Iowa"), its TOWN and its COUNTY (the line under the town); then on the left ENTERPRISE, SELLING, BUYING, ORGANIZED \
(date), REORG., INC. (incorporated), COOP., CAP. STK., ...; in the middle a MEMBERSHIP table (year, members, \
patrons) and at the right a BUSINESS table (year, sales, total income). The BACK is headed "OUT OF BUSINESS": \
ORGANIZED, OUT (when it went out of business), YEARS ACTIVE, CAPITAL STOCK ISSUED, LOSS OF CAPITAL, ..., LEGAL \
ACTION, CAUSE; at the right SOURCE MATERIAL and remarks. A back can be empty (the co-op was still in business). \
Entries are typed, stamped or handwritten; the card printing differs a little between card stocks.

The task lists the images in CARD GROUPS: each group starts with what should be a card's front, followed by the \
frames filmed after it (normally its back). Read EVERY image. Then write ONE RECORD PER CO-OP CARD:
- images: the image numbers of this card (front first, then its back and any continuation card of the SAME co-op, \
e.g. a second front with more years of members and sales, often marked "Card 2" or "Card #2": it belongs to the \
record of its co-op even when the task lists it as a group of its own). Every image number must be in exactly one record or in \
"skipped". If a group holds the fronts of two different co-ops, write two records. A back with no front before it \
(its front is in another task): a record with "front": false, the back's fields, name "" (and the rest null).
- skipped: image numbers that are not a card side (a reel title, a target, a blank frame, a frame filmed twice: say \
which in notes).
- name: the co-op's name as typed ("Farmers Grain Company"); town, county: as typed, without the trailing comma; \
state: the two-letter postal code of the state typed on the card (Ind. -> IN, Iowa -> IA, Nebr. -> NE, Kans. -> KS, \
N. Dak. -> ND, S. Dak. -> SD, Minn. -> MN, Mich. -> MI, Wis. -> WI, Ill. -> IL, Mo. -> MO, Ohio -> OH). A town \
written as "R.F.D. 2, Carlos" is "Carlos"; a box or route number goes in notes.
- code: the commodity code at the top left as printed ("6 BMQT", "101 DE"), "" if none.
- enterprise, selling, buying: as printed ("Elevator", "Corn, wheat, oats"), "" if blank.
- business: the co-op's line(s) of business from enterprise/selling/buying and the code's first number, one or more \
of: grain (elevator, grain marketing, code 6), livestock (shipping association, code 7), dairy (creamery, cheese, \
milk, code 2), store (general / co-operative store, code 101), purchasing (farm supplies, oil, coal, feed, \
fertilizer: codes 190-199), fruit_veg, poultry_eggs, cotton, wool, tobacco, other.
- organized: the ORGANIZED entry exactly as written ("April 24, 1918", "4-24-18", "1922"), from the front, or from \
the back if the front's is blank; organized_year: its year as a 4-digit number (4-24-18 -> 1918), null if none. \
reorganized: the REORG. entry as written, else null.
- incorporated: the INC. entry as written ("1920", "Yes", "No"); incorporated_year: its year if it gives one, else null.
- out: the back's OUT entry exactly as written ("4-1-33", "Bet. 1934 & 1936", "May, 1924"), null if blank. \
out_mark: a year written by hand at the top of the back next to "OUT OF BUSINESS" (e.g. "1935"), else null.
- ceased_year: the year the co-op went out of business: the OUT entry's year; if OUT gives a range ("Bet. 1934 & \
1936"), null and ceased_between [1934, 1936]; if OUT is blank, the out_mark's year, else the year of a dated remark \
that says it is out of business or dissolved; null if the card does not say it went out of business. \
ceased_between: [first, last] for a range, else null.
- years_active, cause: the back's YEARS ACTIVE and CAUSE entries verbatim (null if blank). cause_text: also give any \
remark that explains why it failed or what became of it (sold to a private dealer, reorganized as ..., merged with \
...), verbatim, else null.
- membership: the MEMBERSHIP table, one entry per row: {"year": "1923", "members": "150", "patrons": "400"} (as \
written, null for a blank cell). sales: the BUSINESS table, one entry per row: {"year": "1919", "sales": null, \
"total_income": "200,000"} (as written, without "$").
- source_material: the SOURCE MATERIAL entries on the back (e.g. "Annual Reports 1926"), else null.
- notes: other typed or handwritten remarks verbatim (on either side), e.g. "5-21-36 Prof. A.F. Hinrichs said this \
was either out, private or in Receivership"; null if none.
- legibility: "good", "partly" (some fields unreadable: say which in notes) or "poor".
Write years as printed; never guess a year that is not on the card; null for anything blank or unreadable."""

SCHEMA = """OUTPUT: JSON only, no code fences:
{"cards": [{"images": [1, 2], "front": true, "code": "6 BMQT", "name": "Farmers Grain Company", "town": "Carlos", \
"county": "Randolph", "state": "IN", "enterprise": "Elevator", "selling": "Corn, wheat, oats", "buying": "Feed, flour, \
coal, twine", "business": ["grain"], "organized": "April 24, 1918", "organized_year": 1918, "reorganized": null, \
"incorporated": "1920", "incorporated_year": 1920, "out": "Bet. 1934 & 1936", "out_mark": "1935", "ceased_year": null, \
"ceased_between": [1934, 1936], "years_active": null, "cause": null, "cause_text": "either out, private or in \
Receivership", "membership": [{"year": "1923", "members": "150", "patrons": null}], "sales": [{"year": "1919", "sales": \
null, "total_income": "200,000"}], "source_material": "Annual Reports 1926", "notes": "5-21-36 Prof. A.F. Hinrichs \
said this was either out, private or in Receivership", "legibility": "good"}], "skipped": [], "notes": null}"""


def rules(ttype="coop_cards"):
    return RULES + "\n\n" + SCHEMA


def load_params(pf):
    return json.load(open(pf, encoding="utf-8"))


def frames_of(P):
    """[(image n, card group g, frame id)] in reading order"""
    out, n = [], 0
    for g, grp in enumerate(P["cards"], 1):
        for fid in grp:
            n += 1
            out.append((n, g, fid))
    return out


def task_block(P, images, where="attached below"):
    head = [f"TASK {P['task_id']}",
            f"MICROFILM: NARA T947 reel {P.get('reel')}" + (f", \"{P['fileunit_title']}\"" if P.get("fileunit_title") else "")
            + (" (co-ops alive in 1943, filed by commodity and state)" if int(P.get("reel") or 0) <= 16 else
               " (co-ops out of business before 1943, filed by state and town)"),
            f"CARD GROUPS ({where}; {len(frames_of(P))} images):"]
    cur = None
    line = ""
    for n, g, fid in frames_of(P):
        if g != cur:
            if line:
                head.append(line)
            line, cur = f"- group {g}: image {n} ({fid})", g
        else:
            line += f", image {n} ({fid})"
    if line:
        head.append(line)
    return "\n".join(head)


def image_labels(images):
    return [f"group {z['page_seq']}, frame {z['page_id']}" for z in images]


def _hf_bytes(path, tries=3):
    err = None
    for i in range(tries):
        try:
            req = urllib.request.Request(HF_URL.format(path=path), headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                b = r.read()
            if b[:2] != b"\xff\xd8":
                raise ValueError(f"not a JPEG ({len(b)} bytes)")
            return b
        except Exception as e:
            err = e
            if getattr(e, "code", None) == 404:
                break
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"{path}: {err}")


def card_crop(im, maxw=1500):
    """the card inside the film border (Pillow only), as data/coops/tools/t947_images.py stages it"""
    from PIL import Image
    im = im.convert("L")
    sw, sh = max(1, im.width // 8), max(1, im.height // 8)
    b = im.resize((sw, sh), Image.BOX).point(lambda v: 255 if v > 150 else 0)
    cols = list(b.resize((sw, 1), Image.BOX).getdata())
    rows = list(b.resize((1, sh), Image.BOX).getdata())
    cx = [i for i, v in enumerate(cols) if v > 127]
    ry = [i for i, v in enumerate(rows) if v > 127]
    if len(cx) >= sw // 4 and len(ry) >= sh // 4:
        p = 3
        im = im.crop((max(0, (cx[0] - p) * 8), max(0, (ry[0] - p) * 8), min(im.width, (cx[-1] + p + 1) * 8),
                      min(im.height, (ry[-1] + p + 1) * 8)))
    if im.width > maxw:
        im = im.resize((maxw, round(im.height * maxw / im.width)), Image.LANCZOS)
    return im


def _nara_jpeg(fid, dest):
    """fallback when HF does not have the frame: NARA's 24 MB TIFF, cut to the card (needs Pillow)"""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    reel = int(FID.match(fid).group(1))
    tif = dest + ".tif"
    r = subprocess.run(["curl", "-sS", "-f", "--max-time", "300", "-A", UA, "-o", tif,
                        NARA_TIF.format(reel=reel, fid=fid)], capture_output=True, text=True, timeout=330)
    if r.returncode:
        raise RuntimeError(f"{fid}: NARA {r.stderr.strip()[-200:]}")
    try:
        with Image.open(tif) as im:
            card_crop(im).save(dest, quality=82)
    finally:
        os.remove(tif)


def img_path(P, fid):
    reel = int(FID.match(fid).group(1))
    return f"{P.get('hf_dir') or HF_DIR}/reel{reel:02d}/{fid}.jpg"


def prepare(params_file, workdir, download=None):
    """the task's card images into workdir/img/<frame id>.jpg (Hugging Face; NARA's TIFF if HF lacks one); returns
    [{"path", "image", "page_seq" (card group), "page_id" (frame id), "box", "kind"}] in reading order"""
    P = load_params(params_file)
    d = os.path.join(workdir, "img")
    os.makedirs(d, exist_ok=True)
    os.makedirs(os.path.join(workdir, "out"), exist_ok=True)
    out = []
    for n, g, fid in frames_of(P):
        f = os.path.join(d, f"{fid}.jpg")
        if not os.path.exists(f):
            try:
                if download is None:
                    b = _hf_bytes(img_path(P, fid))
                else:
                    with open(download(img_path(P, fid)), "rb") as h:
                        b = h.read()
                with open(f + ".tmp", "wb") as h:
                    h.write(b)
                os.replace(f + ".tmp", f)
            except Exception:
                if download is not None:
                    raise
                _nara_jpeg(fid, f)
        out.append({"path": f, "image": n, "page_seq": g, "page_id": fid, "box": "card", "kind": P.get("type", TYPES[0])})
    return out


def agent_prompt(P, images, workdir):
    out = os.path.join(workdir, "out", OUT_NAME)
    paths = "\n".join(f"  image {z['image']} = {lab}: {z['path']}" for z, lab in zip(images, image_labels(images)))
    return (f"THIS TASK IS NOT A NEWSPAPER ISSUE: ignore the market-price rules for it. {rules()}\n\n"
            f"{task_block(P, images, 'files below')}\nREAD these images (all of them, in one turn):\n{paths}\n"
            f"Then WRITE {out} with one Write call: the JSON object described above (no TSV file for this task).")


def parse_reply(text):
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    a, b = t.find("{"), t.rfind("}")
    if a < 0 or b < a:
        raise ValueError("no JSON object in the reply")
    return json.loads(t[a:b + 1])


def _int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _year_ok(y):
    return y is None or (_int(y) and Y0 <= y <= Y1)


def _yy_in(y, *texts):
    """True if year y is written in one of the texts (as 1918 or as a 2-digit '18' in a date like 4-24-18)"""
    s = " ".join(t for t in texts if isinstance(t, str))
    if not s.strip():
        return False
    return str(y) in s or bool(re.search(r"(?<!\d)'?" + str(y)[2:] + r"(?!\d)", s))


def validate(P, d):
    """errors (list of str) of a reply object for task params P; [] if valid"""
    if not isinstance(d, dict):
        return ["the reply is not a JSON object"]
    cards, skipped = d.get("cards"), d.get("skipped", [])
    if not isinstance(cards, list):
        return ['"cards" must be a list']
    if not isinstance(skipped, list) or not all(_int(x) for x in skipped):
        return ['"skipped" must be a list of image numbers']
    n_img = len(frames_of(P))
    seen = {}
    errs = []
    for x in skipped:
        seen.setdefault(x, []).append("skipped")
    for i, c in enumerate(cards, 1):
        if not isinstance(c, dict):
            errs.append(f"card {i}: not an object")
            continue
        tag = f"card {i} ({c.get('name') or '?'})"
        im = c.get("images")
        if not isinstance(im, list) or not im or not all(_int(x) for x in im):
            errs.append(f"{tag}: images must be a non-empty list of image numbers")
            im = []
        for x in im:
            seen.setdefault(x, []).append(f"card {i}")
        front = c.get("front", True)
        if not isinstance(front, bool):
            errs.append(f"{tag}: front must be true or false")
        for k in ("name", "town", "county", "state", "code", "enterprise", "selling", "buying"):
            if c.get(k) is not None and not isinstance(c.get(k), str):
                errs.append(f"{tag}: {k} must be text")
        if front is not False:
            if not (c.get("name") or "").strip():
                errs.append(f"{tag}: name is required (as typed on the front)")
            if (c.get("state") or "") not in STATES:
                errs.append(f"{tag}: state must be a two-letter postal code (Iowa -> IA), got {c.get('state')!r}")
        elif (c.get("state") or "") and c.get("state") not in STATES:
            errs.append(f"{tag}: state must be a two-letter postal code or empty")
        bus = c.get("business")
        if front is not False and (not isinstance(bus, list) or not bus or any(b not in BUSINESS for b in bus)):
            errs.append(f"{tag}: business must be a non-empty list of: {', '.join(BUSINESS)}")
        for k in ("organized_year", "incorporated_year", "ceased_year"):
            if not _year_ok(c.get(k)):
                errs.append(f"{tag}: {k} must be a 4-digit year {Y0}-{Y1} or null")
        oy, cy = c.get("organized_year"), c.get("ceased_year")
        if _int(oy) and not _yy_in(oy, c.get("organized"), c.get("reorganized"), c.get("notes")):
            errs.append(f"{tag}: organized_year {oy} is not in the organized entry {c.get('organized')!r} "
                        "(give the year written there; null if none)")
        if _int(cy) and not _yy_in(cy, c.get("out"), c.get("out_mark"), c.get("notes"), c.get("cause"),
                                   c.get("cause_text"), c.get("years_active")):
            errs.append(f"{tag}: ceased_year {cy} is not written in out / out_mark / cause / notes (copy the entry "
                        "it comes from verbatim, or set null)")
        if _int(oy) and _int(cy) and cy < oy:
            errs.append(f"{tag}: ceased_year {cy} is before organized_year {oy}: re-read both")
        cb = c.get("ceased_between")
        if cb is not None and not (isinstance(cb, list) and len(cb) == 2 and all(_int(x) and Y0 <= x <= Y1 for x in cb)
                                   and cb[0] <= cb[1]):
            errs.append(f"{tag}: ceased_between must be [first year, last year] or null")
        if cb is not None and _int(cy):
            errs.append(f"{tag}: give ceased_year (one year) or ceased_between (a range), not both")
        for k, cols in (("membership", ("year", "members", "patrons")), ("sales", ("year", "sales", "total_income"))):
            v = c.get(k, [])
            if v is None:
                continue
            if not isinstance(v, list) or not all(isinstance(r, dict) for r in v):
                errs.append(f"{tag}: {k} must be a list of objects")
                continue
            for r in v:
                if any(r.get(x) is not None and not isinstance(r.get(x), (str, int, float)) for x in cols):
                    errs.append(f"{tag}: {k} entries are {{{', '.join(cols)}}} as written")
                    break
        if c.get("legibility", "good") not in ("good", "partly", "poor"):
            errs.append(f"{tag}: legibility must be good, partly or poor")
    for x, who in sorted(seen.items()):
        if not 1 <= x <= n_img:
            errs.append(f"image {x} does not exist (the task has images 1-{n_img})")
        elif len(who) > 1:
            errs.append(f"image {x} is in more than one place ({', '.join(who)}): each image belongs to one card or to "
                        "skipped")
    miss = [n for n in range(1, n_img + 1) if n not in seen]
    if miss:
        errs.append(f"images {miss} are in no card and not in skipped: every image must be accounted for")
    return errs


def finalize(P, d):
    fr = {n: fid for n, g, fid in frames_of(P)}
    out = {"schema": "coop_cards/v1", "task_id": P["task_id"], "type": P.get("type", TYPES[0]), "reel": P.get("reel"),
           "fileunit_title": P.get("fileunit_title"), "notes": d.get("notes"),
           "skipped": list(d.get("skipped") or []), "skipped_frames": [fr.get(x) for x in d.get("skipped") or []],
           "cards": []}
    for c in d.get("cards") or []:
        c = dict(c)
        c["frames"] = [fr.get(x) for x in c.get("images") or []]
        out["cards"].append(c)
    return out


def write(workdir, P, d):
    os.makedirs(os.path.join(workdir, "out"), exist_ok=True)
    f = os.path.join(workdir, "out", OUT_NAME)
    json.dump(finalize(P, d), open(f + ".tmp", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    os.replace(f + ".tmp", f)
    return f


def check_out(params_file, out_dir):
    """(errors, n cards) of out_dir/cards.json for `finish` / `done`"""
    P = load_params(params_file)
    f = os.path.join(out_dir, OUT_NAME)
    if not os.path.exists(f):
        return [f"{f} was not written"], 0
    try:
        d = json.load(open(f, encoding="utf-8"))
    except ValueError as e:
        return [f"{f} is not valid JSON: {e}"], 0
    return validate(P, d), len([c for c in d.get("cards") or [] if isinstance(c, dict)])


# ---------------------------------------------------------------- calibration: score a reading against the gold set
def _norm(s):
    s = (s or "").lower().replace("&", " and ")
    s = re.sub(r"\b(the|co|company|assn|association|inc|incorporated|ltd)\b\.?", " ", s)
    s = re.sub(r"\b(coop|co-op|cooperative|co-operative)\b", "cooperative", s)
    return re.sub(r"[^a-z0-9]", "", s)


def _sim(a, b):
    a, b = _norm(a), _norm(b)
    if not a and not b:
        return 1.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def _cards_by_front(d):
    out = {}
    for c in d.get("cards") or []:
        if isinstance(c, dict) and c.get("frames"):
            out.setdefault(c["frames"][0], c)
    return out


FIELDS = ("name", "town", "county", "state", "organized_year", "incorporated_year", "ceased_year", "business")


def score(gold, got):
    """per-field agreement of one reading with the gold cards (matched by their first frame). Text fields count as
    agreeing at a similarity of 0.85 or more (case, punctuation and Co./Company-type words ignored); years must be
    equal (null = null counts: a year read where the card has none is an error); business agrees when the read and
    gold lines of business share one. A continuation card of a gold card read as a record of its own is counted
    (cards_split) but not as an extra card: the entry table folds it back (data/coops/tools/coop_entry.py). A gold card
    may list fields in "unsure" (not scored: the card itself is
    doubtful there) and acceptable alternatives in "alt" ({field: [values]})."""
    G, R = _cards_by_front(gold), _cards_by_front(got)
    inner = {f for g in G.values() for f in (g.get("frames") or [])[1:]}
    split = [f for f in R if f not in G and f in inner]       # a gold card's continuation read as its own record
    s = {"cards_gold": len(G), "cards_read": len(R) - len(split), "cards_matched": 0, "cards_split": len(split)}
    for k in FIELDS:
        s[k + "_ok"] = s[k + "_n"] = 0
    for f, g in G.items():
        r = R.get(f)
        if r is None:
            continue
        s["cards_matched"] += 1
        unsure, alt = set(g.get("unsure") or ()), g.get("alt") or {}
        for k in FIELDS:
            if k in unsure:
                continue
            gv, rv = g.get(k), r.get(k)
            if k in ("name", "town", "county"):
                if not (gv or "").strip():
                    continue
                ok = any(_sim(v, rv) >= 0.85 for v in [gv] + list(alt.get(k) or ()))
            elif k == "state":
                if not gv:
                    continue
                ok = gv == rv
            elif k == "business":
                if not gv:
                    continue
                ok = isinstance(rv, list) and bool(set(gv) & set(rv))
            else:
                ok = gv == rv or rv in (alt.get(k) or ())
            s[k + "_n"] += 1
            s[k + "_ok"] += int(bool(ok))
    return s


PASS = dict(card_recall=0.95, card_precision=0.95, name=0.9, town=0.9, county=0.85, state=0.97,
            organized_year=0.9, incorporated_year=0.85, ceased_year=0.85, business=0.85)


def score_dirs(gold_dir, results_dir):
    params = json.load(open(os.path.join(gold_dir, "params.json"), encoding="utf-8"))
    tot, per, valid = {}, {}, True
    for t in params["tasks"]:
        tid = t["task_id"]
        gold = json.load(open(os.path.join(gold_dir, "answers", f"{tid}.json"), encoding="utf-8"))
        try:
            got = json.load(open(os.path.join(results_dir, tid, OUT_NAME), encoding="utf-8"))
        except (OSError, ValueError):
            got, valid = {"cards": []}, False
        if validate(t, got):
            valid = False
        s = score(gold, got)
        per[tid] = s
        for k, v in s.items():
            tot[k] = tot.get(k, 0) + v
    m = {"card_recall": tot["cards_matched"] / max(tot["cards_gold"], 1),
         "card_precision": tot["cards_matched"] / max(tot["cards_read"], 1)}
    for k in FIELDS:
        m[k] = tot[k + "_ok"] / tot[k + "_n"] if tot[k + "_n"] else 1.0
    ok = valid and all(m[k] >= v for k, v in PASS.items())
    for tid, s in per.items():
        print(tid, json.dumps(s))
    print(json.dumps({"pass": ok, "valid": valid, **{k: round(v, 3) for k, v in m.items()}, "thresholds": PASS,
                      "counts": tot}))
    return ok


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        raise SystemExit(__doc__)
    cmd = argv[0]
    if cmd == "validate":
        errs, n = check_out(argv[1], argv[2])
        print("\n".join(errs) if errs else f"OK: {n} cards")
        sys.exit(1 if errs else 0)
    elif cmd == "prompt":
        P = load_params(argv[1])
        print(rules() + "\n\n" + task_block(P, None))
    elif cmd == "fetch":
        for z in prepare(argv[1], argv[2]):
            print(z["image"], z["page_id"], z["path"])
    elif cmd == "score":
        import argparse
        ap = argparse.ArgumentParser()
        ap.add_argument("--gold", required=True)
        ap.add_argument("--results", required=True)
        a = ap.parse_args(argv[1:])
        sys.exit(0 if score_dirs(a.gold, a.results) else 1)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
