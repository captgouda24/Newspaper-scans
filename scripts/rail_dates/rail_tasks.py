"""The rail_town and rail_segment queue task types (work/types/rail_town.md, work/types/rail_segment.md): image
preparation, reader prompts, reply parsing and validation. Used by scripts/markets/feeder.py (claims a few rail
tasks ahead of each round's market_local issues, prepares them, checks them at `finish`) and
scripts/markets/single_reader.py (reads one with a single model call, all its images in one message).

    python3 scripts/rail_dates/rail_tasks.py validate PARAMS.json OUT_DIR     # exit 0 if OUT_DIR/rail.json is valid
    python3 scripts/rail_dates/rail_tasks.py prompt PARAMS.json WORKDIR       # the single-shot prompt text
"""
import json
import os
import re
import sys

RAIL_TYPES = ("rail_town", "rail_segment")
OUT_NAME = "rail.json"
HF_REPO = "captgouda24/newspaper-ads-data"
EVENTS = ("opened", "completed", "track laid", "built", "extended")
DATE_ONE = r"\d{4}(-\d{2}(-\d{2})?)?"
DATE_RE = re.compile(rf"^{DATE_ONE}(/{DATE_ONE})?$")
YEAR_MIN, YEAR_MAX = 1825, 1925

TOWN_RULES = """RAILROAD OPENING DATES FOR ONE TOWN (rail_town/v1). The images are crops of pages of Poor's Manual of \
the Railroads (company histories) and the Railroad Gazette (construction records and news) found by an OCR search \
for the town's name. Each image's label gives its source; an OCR excerpt is shown to help you find the lines (the \
OCR is often wrong: read the image).

TASK: list every statement in the images that a railroad, or a segment of one, was opened, completed, built, \
extended, or had its track laid TO, FROM or THROUGH this town (this town in this state: ignore a same-named place \
elsewhere).
One row per road and event:
- image: the image number the statement is in.
- road: the railroad company as printed.
- from, to: the segment's termini as printed ("" if not printed).
- town_named: true if the town's own name is in the statement; false if the statement names only the segment's \
termini and the image shows the town lies on that segment (e.g. in a station list or "via <town>").
- reaches_town: true only if the date is when the line reached, or was opened at, THIS town: the segment that ends at or passes through the town ("opened to Woodsfield November 27, 1879"; "from Topeka to Emporia, 62 miles, August 1, 1870"; a whole line opened at once). false if the date belongs to another part of the road: "Line of Road: Fremont to Valentine, 269 miles ... road opened in Aug., 1871" dates the road's first section, not its arrival at Valentine; a road that has the town as a terminus "in progress" or "to be extended". When unsure: false.
- event: opened (opened for traffic / business / operation, trains running), completed, track laid, built, or \
extended: the word printed.
- date: as precise as printed: YYYY-MM-DD, YYYY-MM or YYYY. A range ("1877-78", "built 1877 and 1878") as \
1877/1878; a fiscal year as its span (1885-06/1886-05). Only dates printed in the image, never from memory, the \
label's edition year, or a guess.
- quote: the exact words of the image that give the event and the date (at most 40 words).
Leave out: projected, proposed, surveyed, located or graded-only lines; charters, organizations, consolidations and \
leases; street railways; directors' or officers' addresses; mileage or earnings without an opening date.
If no image says when a railroad reached or was built to this town: rows [] and "none_found": true."""

TOWN_SCHEMA = """OUTPUT: JSON only, no code fences:
{"rows": [{"image": 1, "road": "...", "from": "...", "to": "...", "town_named": true, "reaches_town": true, \
"event": "opened", "date": "1872-01-01", "quote": "..."}], "none_found": false, "notes": null}
notes: a short remark (a doubtful reading, a date that differs between editions), else null."""

SEGMENT_RULES = """NEW RAILROAD CONSTRUCTION RECORD, ONE PAGE (rail_segment/v1). The images are pieces of one page \
(column by column, top to bottom; pieces overlap a little: write a row seen in two pieces once) of the Railroad \
Gazette's annual "Record of New Railroad Construction" or of a construction table in Poor's Manual. The record \
lists, state by state and company by company, the new main track laid or opened in the year: "from A to B, N miles".

TASK: transcribe every segment on the page, one row each:
- image: the image number of the row.
- state: the state or territory heading the row is under, as printed ("" if the page starts mid-state and the \
heading is not on this page; then repeat the last state you saw).
- company: the railroad as printed.
- from, to: the termini as printed ("" if only one place is named: put it in to).
- miles: the miles as a number (12.5), null if none printed.
- date: as precise as printed (YYYY-MM-DD, YYYY-MM, YYYY, or a range YYYY/YYYY); "" if the row has no date of its \
own (the record's year is added afterwards).
- event: opened, completed, track laid, built or extended as printed; "" if none (the record is of track laid).
Leave out: totals, summaries by state, and lines only projected, located or graded.
If the page has no construction rows (another article): rows [] and "none_found": true."""

SEGMENT_SCHEMA = """OUTPUT: JSON only, no code fences:
{"rows": [{"image": 1, "state": "Iowa", "company": "...", "from": "...", "to": "...", "miles": 12.5, "date": "", \
"event": ""}], "none_found": false, "notes": null}"""


def rules(ttype):
    return (TOWN_RULES + "\n\n" + TOWN_SCHEMA) if ttype == "rail_town" else (SEGMENT_RULES + "\n\n" + SEGMENT_SCHEMA)


def load_params(pf):
    return json.load(open(pf, encoding="utf-8"))


def task_block(P, images, where="attached below"):
    """the task's own part of the prompt: what to find and the image list (with OCR excerpts for rail_town)"""
    if P["type"] == "rail_town":
        lines = [f"TASK {P['task_id']}", f"TOWN: {P['town']}, {P['state']}"
                 + (f" (also searched as: {', '.join(P['names_searched'][1:])})" if len(P.get("names_searched", [])) > 1 else ""),
                 f"IMAGES ({where}, in this order):"]
        for c in P["crops"]:
            ocr = re.sub(r"\s+", " ", c.get("ocr_text") or "")[:500]
            lines.append(f"- image {c['image']}: {c['label']}, page leaf {c['leaf']}. OCR: {ocr}")
    else:
        lines = [f"TASK {P['task_id']}", f"PAGE: {P['label']}, page leaf {P['leaf']} (record of {P['record_year']})",
                 f"IMAGES ({where}, in this order): " + "; ".join(f"image {c['image']}: column {c['column']}"
                                                                for c in P["crops"])]
    return "\n".join(lines)


def prepare(params_file, workdir, download=None):
    """download the task's images from HF into workdir/img/; returns [{"path", "image", ...}] in image order.
    download(repo_path) -> local path (default: huggingface_hub.hf_hub_download from the public dataset)."""
    P = load_params(params_file)
    if download is None:
        from huggingface_hub import hf_hub_download

        def download(path):
            return hf_hub_download(HF_REPO, path, repo_type="dataset")
    d = os.path.join(workdir, "img")
    os.makedirs(d, exist_ok=True)
    os.makedirs(os.path.join(workdir, "out"), exist_ok=True)
    out = []
    for c in P["crops"]:
        dst = os.path.join(d, c["file"])
        if not os.path.exists(dst):
            src = download(f"{P['hf_dir']}/{c['file']}")
            with open(src, "rb") as f, open(dst + ".tmp", "wb") as g:
                g.write(f.read())
            os.replace(dst + ".tmp", dst)
        out.append({"path": dst, "image": c["image"], "page_seq": c["image"], "page_id": P["task_id"],
                    "box": c.get("box"), "kind": P["type"]})
    return out


def agent_prompt(P, images, workdir):
    """the prompt for an agent reader (a lanes.py lane with tools): read the images, write out/rail.json"""
    out = os.path.join(workdir, "out", OUT_NAME)
    paths = "\n".join(f"  image {z['image']}: {z['path']}" for z in images)
    return (f"THIS TASK IS NOT A NEWSPAPER ISSUE: ignore the market-price rules for it. {rules(P['type'])}\n\n"
            f"{task_block(P, images, 'files below')}\nREAD these images (all of them, in one turn):\n{paths}\n"
            f"Then WRITE {out} with one Write call: the JSON object described above (no TSV file for this task).")


def parse_reply(text):
    """the JSON object in a reply (code fences and commentary around it are dropped); raises ValueError"""
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    a, b = t.find("{"), t.rfind("}")
    if a < 0 or b < a:
        raise ValueError("no JSON object in the reply")
    return json.loads(t[a:b + 1])


def _years(date):
    return [int(x) for x in re.findall(r"\d{4}", date)]


def _tokens(s):
    return [w for w in re.findall(r"[a-z0-9]+", (s or "").lower()) if len(w) >= 3]


def quote_match(quote, ocr):
    """share of the quote's words (3+ letters) found in the crop's OCR text"""
    q = _tokens(quote)
    if not q:
        return 0.0
    o = set(_tokens(ocr))
    return round(sum(1 for w in q if w in o) / len(q), 2)


def validate(P, d):
    """errors (list of str) of a reply object for task params P; [] if valid"""
    errs = []
    if not isinstance(d, dict):
        return ["the reply is not a JSON object"]
    rows = d.get("rows")
    if not isinstance(rows, list):
        return ['"rows" must be a list']
    n = len(P.get("crops") or [])
    nf = d.get("none_found")
    if not isinstance(nf, bool):
        errs.append('"none_found" must be true or false')
    elif nf and rows:
        errs.append('"none_found" is true but there are rows')
    elif not nf and not rows:
        errs.append('no rows: set "none_found": true')
    for i, r in enumerate(rows, 1):
        if not isinstance(r, dict):
            errs.append(f"row {i}: not an object")
            continue
        im = r.get("image")
        if not isinstance(im, int) or not 1 <= im <= n:
            errs.append(f"row {i}: image must be a number 1-{n}")
        date = r.get("date")
        if P["type"] == "rail_town":
            for k in ("road", "quote"):
                if not isinstance(r.get(k), str) or not r[k].strip():
                    errs.append(f"row {i}: {k} missing")
            for k in ("from", "to"):
                if not isinstance(r.get(k, ""), str):
                    errs.append(f"row {i}: {k} must be text")
            for k in ("town_named", "reaches_town"):
                if not isinstance(r.get(k), bool):
                    errs.append(f"row {i}: {k} must be true or false")
            if r.get("event") not in EVENTS:
                errs.append(f"row {i}: event must be one of {', '.join(EVENTS)}")
            if not isinstance(date, str) or not DATE_RE.match(date):
                errs.append(f"row {i}: date {date!r} is not YYYY, YYYY-MM, YYYY-MM-DD or a range A/B")
            if isinstance(r.get("quote"), str) and len(r["quote"].split()) > 60:
                errs.append(f"row {i}: quote longer than 60 words")
        else:
            for k in ("company", "to"):
                if not isinstance(r.get(k), str) or not r[k].strip():
                    errs.append(f"row {i}: {k} missing")
            for k in ("state", "from"):
                if not isinstance(r.get(k, ""), str):
                    errs.append(f"row {i}: {k} must be text")
            m = r.get("miles")
            if m is not None and (isinstance(m, bool) or not isinstance(m, (int, float)) or not 0 <= m < 2000):
                errs.append(f"row {i}: miles must be a number or null")
            if r.get("event", "") not in EVENTS + ("",):
                errs.append(f"row {i}: event must be one of {', '.join(EVENTS)} or \"\"")
            if not isinstance(date, str) or (date and not DATE_RE.match(date)):
                errs.append(f"row {i}: date {date!r} is not \"\", YYYY, YYYY-MM, YYYY-MM-DD or a range A/B")
        if isinstance(date, str) and DATE_RE.match(date or "x"):
            ys = _years(date)
            if any(not YEAR_MIN <= y <= YEAR_MAX for y in ys):
                errs.append(f"row {i}: year outside {YEAR_MIN}-{YEAR_MAX}")
            mo = re.findall(r"\d{4}-(\d{2})", date)
            dy = re.findall(r"\d{4}-\d{2}-(\d{2})", date)
            if any(not 1 <= int(x) <= 12 for x in mo) or any(not 1 <= int(x) <= 31 for x in dy):
                errs.append(f"row {i}: month or day out of range")
            if len(ys) == 2 and ys[1] < ys[0]:
                errs.append(f"row {i}: range ends before it starts")
    return errs


def finalize(P, d):
    """the stored result: the reply plus each row's source (edition label, IA identifier, page leaf, URL) and, for
    rail_town, how much of the quote the crop's OCR has (quote_ocr: a hallucination check, OCR is noisy)"""
    crops = {c["image"]: c for c in P.get("crops") or []}
    out = {"schema": P.get("schema"), "task_id": P["task_id"], "type": P["type"],
           **({"town_key": P["town_key"], "gnis_id": P["gnis_id"], "town": P["town"], "state": P["state"]}
              if P["type"] == "rail_town" else {"page_key": P["page_key"], "record_year": P["record_year"]}),
           "none_found": bool(d.get("none_found")), "notes": d.get("notes"), "rows": []}
    for r in d.get("rows") or []:
        c = crops.get(r.get("image"), {})
        src = {"edition": c.get("label") or P.get("label"), "ia_identifier": c.get("ia_identifier") or P.get("ia_identifier"),
               "page_leaf": c.get("leaf", P.get("leaf")), "page_url": c.get("page_url") or P.get("page_url")}
        row = {**r, **src}
        if P["type"] == "rail_town":
            row["quote_ocr"] = quote_match(r.get("quote"), c.get("ocr_text"))
        out["rows"].append(row)
    return out


def write(workdir, P, d):
    os.makedirs(os.path.join(workdir, "out"), exist_ok=True)
    f = os.path.join(workdir, "out", OUT_NAME)
    tmp = f + ".tmp"
    json.dump(finalize(P, d), open(tmp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    os.replace(tmp, f)
    return f


def check_out(params_file, out_dir):
    """(errors, n rows) of out_dir/rail.json for `finish`"""
    P = load_params(params_file)
    f = os.path.join(out_dir, OUT_NAME)
    if not os.path.exists(f):
        return [f"{f} was not written"], 0
    try:
        d = json.load(open(f, encoding="utf-8"))
    except ValueError as e:
        return [f"{f} is not valid JSON: {e}"], 0
    errs = validate(P, d)
    return errs, len(d.get("rows") or [])


def main():
    cmd = sys.argv[1]
    if cmd == "validate":
        errs, n = check_out(sys.argv[2], sys.argv[3])
        print("\n".join(errs) if errs else f"OK: {n} rows")
        sys.exit(1 if errs else 0)
    elif cmd == "prompt":
        P = load_params(sys.argv[2])
        print(rules(P["type"]) + "\n\n" + task_block(P, None))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
