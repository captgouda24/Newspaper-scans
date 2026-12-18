"""The bluebook_routes queue task type (work/types/bluebook_routes.md): one shard of 5-8 page images of an Automobile
Blue Book (or a Goodrich Route Book) volume -> every route whose header is on those pages, with its total miles,
surface summary and the places along it with their running miles.

Same interface as scripts/rail_dates/rail_tasks.py, so scripts/markets/feeder.py and single_reader.py hand these
tasks to the reader lanes like rail tasks (claimed as a fallback when no market_local issue is ready: feeder.py
claim_fallback): prepare (page images from Hugging Face or archive.org, each cut into a top and a bottom half),
rules + task_block (the single-shot prompt), parse_reply, validate, write, check_out, agent_prompt.

    python3 scripts/maps/bluebook_tasks.py validate PARAMS.json OUT_DIR       # exit 0 if OUT_DIR/routes.json is valid
    python3 scripts/maps/bluebook_tasks.py prompt PARAMS.json                 # the single-shot prompt text
    python3 scripts/maps/bluebook_tasks.py score --gold GOLD_DIR --results RESULTS_DIR   # calibration (queue.py)
"""
import json
import os
import re
import sys
import time
import tempfile
import urllib.request

TYPES = ("bluebook_routes",)
OUT_NAME = "routes.json"
HF_REPO = "captgouda24/newspaper-ads-data"
UA = "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
PACE_S = float(os.environ.get("BLUEBOOK_PACE_S", "1.0"))      # archive.org: at most one page image a second per machine
STAMP = os.path.join(tempfile.gettempdir(), "bluebook_fetch.last")
SPLIT_OVERLAP = 0.06        # the two halves of a page overlap by 6% of its height
MAX_MI = 1500.0

RULES = """AUTOMOBILE ROAD GUIDE ROUTES (bluebook_routes/v2). The images are pages of an Automobile Blue Book (or a \
Goodrich Route Book), a 1901-1929 motor touring guide. Each route starts with a header such as \
"Route 971-Des Moines, Ia., to Mason City, Ia.-128.5 m." (Goodrich: "Route 39 ONEONTA TO BINGHAMTON, N. Y.-66.0 \
Miles"), then a short paragraph on the road (surface, via towns), then numbered running directions, each with the \
mileage from the start of the route (the left "total" column) and, in the Blue Book, the distance from the previous \
entry (the second column). Each page is given as TWO images, its top half and its bottom half (they overlap a \
little: a line seen in both halves is one line).

TASK: for every route whose HEADER is printed on one of the CORE pages, transcribe:
- route: the route number as printed ("971", "973a" for a lettered note route, "" if none).
- origin, destination: as printed in the header, with the state abbreviation if printed ("Des Moines, Ia.").
- total_mi: the header's total miles as a number (128.5), null if not printed.
- reverse_route: the number in "Reverse Route, No. 930" if printed, else "".
- surface: the road paragraph under the header, verbatim (at most 60 words).
- places: in order, every populated place (city, town, village, "P.O.") named in the running directions with its \
mileage from the route's start: the bold/capitalised entries ("19.1 0.7 MITCHELLVILLE") AND every place named inside \
the text of an entry with its own figure: "thru Altoona 12.0", "Thru Highland Mills 12.2", "through Skokan (15.4 m)", \
"passing Cannon (on right-39.4 m)", "Pass W. Lebanon P. O. (on left-21.7.)", "past Leaman Place P. O. (63.4 m)", \
"Pass Mona Beach ... 3.9". Its mi is the figure printed WITH that name, not the left-column total of the line it is \
in. Older books (1901-1911) print long paragraphs between few marginal entries, and most of their places are inside \
that prose with a "(10.6 m)" figure: read every paragraph. A place named with no figure of its own (passed by ferry, \
"through Canaan and Canaan Center"): mi null. name as printed (keep "E. Berlin"); mi = the TOTAL (cumulative) figure \
as a number. The first place is the origin at 0.0. Leave out forks, corners, bridges, railroad crossings, streets, \
hotels and stores; names printed as a railroad station or siding ("Bryson Sta.", "ROBLA STATION", "McCONNELL \
Station on right", "Agnew Sta.") unless the same name is also a place of this route; and places the road does not \
pass, those given with a distance off the road ("left leads to Ft. Apache one mile", "Pass Letts 1 mile to right"). \
A place passed "over to the right" with no distance is included. A place named twice in one route (first "past Sand \
Lake (over to left)", then "SAND LAKE, P. O. on right") is listed once, at the entry where the road reaches it. If \
the total column is cut off or illegible, rebuild it from the previous total plus the intermediate distance and add \
"note": "rebuilt"; if you cannot, mi null. A figure that is clearly a misprint (it would make the running miles \
decrease): keep it as printed in "printed_mi", set mi null and add "note": "misprint".
- A route printed as general directions only ("general directions and approximate distance only"), with no mileage \
columns, is still a route: list its places with the figures named in the text.
- A lettered note route that starts at a mileage point of another route ("Note (a) Route 632-Mileage 48.8 to \
Flagstaff, Ariz.-18.2 m.", whose entries continue that route's figures 48.8 ... 67.0): origin as printed; the first \
place is the start point as printed ("Mileage 48.8") at 0.0 with "note": "start point"; later places get the printed \
figure minus the start figure (Flagstaff 18.2), with the printed figure in "printed_mi" and "note": "rebased".
- A route that begins "follow Route 973 to Newton (37.9)" and then starts its directions again at 0.0: list the \
followed route's places only if printed, give Newton mi 37.9, and add 37.9 to every later printed figure (mi is \
always from the route's origin; keep the figure as printed in "printed_mi" and add "note": "reset").
- page: for each place, the number of the page (1, 2, ... as listed below) it is printed on.
- complete: true if the route's last running entry (its destination) is on the pages given; false if it runs past \
the last page.
A route that CONTINUES onto the EXTRA pages: follow it to its end there. Ignore text before the first route header \
of the first page (it belongs to the previous task) and routes whose header is only on an EXTRA page (check the page \
of every header you list: an EXTRA page's new routes belong to the next task). Pages with no \
route text (maps, advertisements, city plans, indexes, hotel lists) are skipped.
Record numbers exactly as printed; never correct a printed figure or infer a place that is not printed. If none of \
the core pages has a route header: routes [] and "none_found": true."""

SCHEMA = """OUTPUT: JSON only, no code fences:
{"routes": [{"route": "971", "origin": "Des Moines, Ia.", "destination": "Mason City, Ia.", "total_mi": 128.5, \
"reverse_route": "930", "surface": "Good dirt road all the way ...", "complete": true, \
"places": [{"name": "Des Moines", "mi": 0.0, "page": 1}, {"name": "Ankeny", "mi": 10.7, "page": 1}]}], \
"none_found": false, "notes": null}
notes: a short remark (a misprint, a cut-off column), else null."""


def rules(ttype="bluebook_routes"):
    return RULES + "\n\n" + SCHEMA


def load_params(pf):
    return json.load(open(pf, encoding="utf-8"))


def pages_of(P):
    """[(n, leaf, role)] for the task's pages: n = 1.. in reading order, role "core" or "extra"."""
    core = [int(x) for x in P.get("leaves") or [P["leaf"]]]
    extra = [int(x) for x in P.get("extra_leaves") or []]
    return [(i + 1, lf, "core" if i < len(core) else "extra") for i, lf in enumerate(core + extra)]


def task_block(P, images, where="attached below"):
    pn = P.get("printed_pages") or {}
    head = [f"TASK {P['task_id']}",
            f"BOOK: {P.get('title') or P.get('archive_id')}" + (f", {P['year']}" if P.get("year") else "")
            + (f", volume {P['volume']}" if P.get("volume") else "") + (f" ({P['region']})" if P.get("region") else ""),
            f"PAGES ({where}, two images each: top half, bottom half):"]
    for n, lf, role in pages_of(P):
        printed = pn.get(str(lf))
        head.append(f"- page {n}: {role.upper()} (archive.org leaf {lf}" + (f", printed page {printed}" if printed else "")
                    + ")")
    return "\n".join(head)


def _pace():
    try:
        wait = PACE_S - (time.time() - os.stat(STAMP).st_mtime)
        if wait > 0:
            time.sleep(wait)
    except OSError:
        pass
    try:
        open(STAMP, "a").close()
        os.utime(STAMP, None)
    except OSError:
        pass


def _get(url, tries=3, timeout=120):
    err = None
    for i in range(tries):
        _pace()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                b = r.read()
            if b[:2] != b"\xff\xd8":
                raise ValueError(f"not a JPEG ({len(b)} bytes)")
            return b
        except Exception as e:      # archive.org 5xx / timeouts: back off and retry
            err = e
            time.sleep(5 * (i + 1))
    raise RuntimeError(f"{url}: {err}")


HF_URL = "https://huggingface.co/datasets/" + HF_REPO + "/resolve/main/{path}"


def _hf_bytes(path, tries=2):
    """a staged page from the public dataset over plain HTTPS (huggingface.co and its CDN; no local cache to fill the
    disk: the page goes into the task's work dir, which disk_guard prunes)"""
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


def _page_bytes(P, leaf, download=None):
    """the page image: the Hugging Face copy (P["hf_dir"]/n<leaf>.jpg, scripts/maps/bluebook_stage_hf.py) if staged,
    else archive.org. download(repo path) -> local file (tests)."""
    if P.get("hf_dir"):
        try:
            path = f"{P['hf_dir']}/n{leaf}.jpg"
            if download is None:
                return _hf_bytes(path)
            with open(download(path), "rb") as f:
                return f.read()
        except Exception:
            pass
    url = (P.get("image_url") or "https://archive.org/download/{archive_id}/page/n{leaf}_w1600.jpg").format(
        archive_id=P["archive_id"], leaf=leaf)
    return _get(url)


def split_page(src, top_path, bottom_path, overlap=SPLIT_OVERLAP):
    """cut a page image into a top and a bottom half that overlap a little (Pillow)"""
    from PIL import Image
    im = Image.open(src)
    im = im.convert("RGB") if im.mode not in ("RGB", "L") else im
    w, h = im.size
    cut, ov = h // 2, int(h * overlap / 2)
    im.crop((0, 0, w, min(h, cut + ov))).save(top_path, quality=88)
    im.crop((0, max(0, cut - ov), w, h)).save(bottom_path, quality=88)


def prepare(params_file, workdir, download=None):
    """the task's page images into workdir/img/ (each page as p<n>a.jpg top half, p<n>b.jpg bottom half); returns
    [{"path", "image", "page_seq", "page_id", "box", "kind"}] in reading order (image = 1, 2, ...)."""
    P = load_params(params_file)
    d = os.path.join(workdir, "img")
    os.makedirs(d, exist_ok=True)
    os.makedirs(os.path.join(workdir, "out"), exist_ok=True)
    out, k = [], 0
    for n, leaf, role in pages_of(P):
        full = os.path.join(d, f"n{leaf}.jpg")
        if not os.path.exists(full):
            b = _page_bytes(P, leaf, download)
            with open(full + ".tmp", "wb") as g:
                g.write(b)
            os.replace(full + ".tmp", full)
        halves = [os.path.join(d, f"p{n}a.jpg"), os.path.join(d, f"p{n}b.jpg")]
        if not all(os.path.exists(x) for x in halves):
            try:
                split_page(full, *halves)
            except ImportError:
                halves = [full]         # no Pillow: the whole page as one image
        for j, h in enumerate(halves):
            k += 1
            out.append({"path": h, "image": k, "page_seq": n, "page_id": P["task_id"],
                        "box": ["top", "bottom"][j] if len(halves) == 2 else "page", "kind": P.get("type", TYPES[0]),
                        "leaf": leaf, "role": role})
    return out


def image_labels(images):
    return [f"page {z['page_seq']} ({z.get('role', 'core')}), {z.get('box', 'page')} half"
            if z.get("box") in ("top", "bottom") else f"page {z['page_seq']} ({z.get('role', 'core')})" for z in images]


def agent_prompt(P, images, workdir):
    """the prompt for an agent reader (a lanes.py lane with tools): read the images, write out/routes.json"""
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


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def validate(P, d):
    """errors (list of str) of a reply object for task params P; [] if valid. Besides the format: running miles
    must not decrease, the first place is at 0.0 (or the route is a continuation), and a complete route's last
    place must equal the printed total (within 0.15 mi): a reading that fails that is almost always misread."""
    errs = []
    if not isinstance(d, dict):
        return ["the reply is not a JSON object"]
    routes = d.get("routes")
    if not isinstance(routes, list):
        return ['"routes" must be a list']
    npages = len(pages_of(P))
    nf = d.get("none_found")
    if not isinstance(nf, bool):
        errs.append('"none_found" must be true or false')
    elif nf and routes:
        errs.append('"none_found" is true but there are routes')
    elif not nf and not routes:
        errs.append('no routes: set "none_found": true')
    seen = set()
    for i, r in enumerate(routes, 1):
        if not isinstance(r, dict):
            errs.append(f"route {i}: not an object")
            continue
        tag = f"route {i} ({r.get('route', '?')})"
        for k in ("route", "origin", "destination", "reverse_route", "surface"):
            if not isinstance(r.get(k, ""), str):
                errs.append(f"{tag}: {k} must be text")
        if not (r.get("origin") or "").strip() or not (r.get("destination") or "").strip():
            errs.append(f"{tag}: origin and destination are required (as printed in the header)")
        key = (str(r.get("route", "")), (r.get("origin") or "").lower(), (r.get("destination") or "").lower())
        if key in seen:
            errs.append(f"{tag}: the same route twice (a line seen in both halves of a page is written once)")
        seen.add(key)
        tot = r.get("total_mi")
        if tot is not None and (not _num(tot) or not 0 < tot < MAX_MI):
            errs.append(f"{tag}: total_mi must be a number or null")
        if not isinstance(r.get("complete"), bool):
            errs.append(f"{tag}: complete must be true or false")
        pl = r.get("places")
        if not isinstance(pl, list) or not pl:
            errs.append(f"{tag}: places must be a non-empty list (at least the origin at 0.0)")
            continue
        last = None
        for j, p in enumerate(pl, 1):
            if not isinstance(p, dict) or not isinstance(p.get("name"), str) or not p["name"].strip():
                errs.append(f"{tag} place {j}: name missing")
                continue
            mi = p.get("mi")
            if mi is not None and (not _num(mi) or not 0 <= mi < MAX_MI):
                errs.append(f"{tag} place {j} ({p['name']}): mi must be a number or null")
                mi = None
            pg = p.get("page")
            if not isinstance(pg, int) or isinstance(pg, bool) or not 1 <= pg <= npages:
                errs.append(f"{tag} place {j} ({p['name']}): page must be a number 1-{npages}")
            if mi is not None and last is not None and mi < last - 0.05 and not p.get("note"):
                errs.append(f"{tag} place {j} ({p['name']}): {mi} is less than the previous place's {last} "
                            "(running miles never decrease: check the column, or add a note if printed so)")
            if mi is not None:
                last = mi
        first = pl[0].get("mi") if isinstance(pl[0], dict) else None
        if _num(first) and first > 0.05:
            errs.append(f"{tag}: the first place must be the origin at 0.0")
        if r.get("complete") is True and _num(tot) and last is not None and abs(last - tot) > 0.15 \
                and not (pl[-1].get("note") if isinstance(pl[-1], dict) else None):
            errs.append(f"{tag}: complete, but the last place is at {last} and the header total is {tot}: re-read "
                        "the last entries; if the directions restart at 0.0 after following another route, add the "
                        "miles to that point (note \"reset\"); else set complete false, or add a note if the book "
                        "prints it so")
    return errs


TOTAL_MISMATCH = ": complete, but the last place is at "


def salvage(P, d, errs):
    """The reply with its total-mismatch routes kept but marked incomplete, or None. Only when every remaining error
    (after the retry) is a complete route whose last place differs from its printed total: such a route is set
    complete false and carries "total_check" (last place vs header total), so its places and miles are kept and the
    route-total check can find it. Why (2026-12-18): 3 of 3 re-read failures were only this (43.3 vs 43.5 mi, a route
    ending where it joins another), the readings were otherwise valid, and each such task had been read and thrown
    away up to 29 times fleet-wide."""
    if not errs or not isinstance(d, dict) or not all(TOTAL_MISMATCH in e for e in errs):
        return None
    out = dict(d)
    out["routes"] = []
    for r in d.get("routes") or []:
        r = dict(r) if isinstance(r, dict) else r
        if isinstance(r, dict) and r.get("complete") is True and _num(r.get("total_mi")):
            pl = [p for p in r.get("places") or [] if isinstance(p, dict) and _num(p.get("mi"))]
            last = pl[-1]["mi"] if pl else None
            if last is not None and abs(last - r["total_mi"]) > 0.15 and not (
                    (r.get("places") or [{}])[-1].get("note") if isinstance((r.get("places") or [{}])[-1], dict) else None):
                r["complete"] = False
                r["total_check"] = f"last place at {last} mi, header total {r['total_mi']} mi (salvaged: set incomplete)"
        out["routes"].append(r)
    return out if not validate(P, out) else None


def finalize(P, d):
    pages = {n: (lf, role) for n, lf, role in pages_of(P)}
    pn = P.get("printed_pages") or {}
    out = {"schema": "bluebook_routes/v1", "task_id": P["task_id"], "type": P.get("type", TYPES[0]),
           "archive_id": P.get("archive_id"), "title": P.get("title"), "year": P.get("year"), "volume": P.get("volume"),
           "region": P.get("region"), "leaves": P.get("leaves"), "extra_leaves": P.get("extra_leaves"),
           "none_found": bool(d.get("none_found")), "notes": d.get("notes"), "routes": []}
    for r in d.get("routes") or []:
        r = dict(r)
        r["places"] = [{**p, "leaf": pages.get(p.get("page"), (None,))[0],
                        "printed_page": pn.get(str(pages.get(p.get("page"), (None,))[0]))}
                       for p in r.get("places") or []]
        out["routes"].append(r)
    return out


def write(workdir, P, d):
    os.makedirs(os.path.join(workdir, "out"), exist_ok=True)
    f = os.path.join(workdir, "out", OUT_NAME)
    tmp = f + ".tmp"
    json.dump(finalize(P, d), open(tmp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    os.replace(tmp, f)
    return f


def check_out(params_file, out_dir):
    """(errors, n places) of out_dir/routes.json for `finish` / `done`"""
    P = load_params(params_file)
    f = os.path.join(out_dir, OUT_NAME)
    if not os.path.exists(f):
        return [f"{f} was not written"], 0
    try:
        d = json.load(open(f, encoding="utf-8"))
    except ValueError as e:
        return [f"{f} is not valid JSON: {e}"], 0
    errs = validate(P, d)
    return errs, sum(len(r.get("places") or []) for r in d.get("routes") or [] if isinstance(r, dict))


# ---------------------------------------------------------------- calibration: score a reading against the gold set
def _norm(s):
    s = re.sub(r"\(.*?\)", "", (s or "").lower())
    s = re.sub(r",.*$", "", s)
    return re.sub(r"[^a-z0-9]", "", s)


def _rkey(r):
    return re.sub(r"[^0-9a-z]", "", str(r.get("route", "")).lower()) or _norm(r.get("origin")) + ">" + _norm(r.get("destination"))


def _keyed(routes):
    """{(route key, n): route}: n counts earlier routes with the same key (a book can print two routes "12")"""
    seen, out = {}, {}
    for r in routes or []:
        if isinstance(r, dict):
            k = _rkey(r)
            out[(k, seen.get(k, 0))] = r
            seen[k] = seen.get(k, 0) + 1
    return out


def score(gold, got):
    """compare one reading with the gold routes: routes found (with the right total), places found (name match within
    the route; of several same-name places the one with the closest miles), and their miles within 0.15 (of mi or any
    figure in the gold's mi_alt). Places of the gold with mi null count for recall only (miles_gold counts the rest).
    Returns a dict of counts."""
    G = _keyed(gold.get("routes"))
    R = _keyed(got.get("routes"))
    s = dict(routes_gold=len(G), routes_read=len(R), routes_matched=0, totals_ok=0,
             places_gold=0, places_read=0, places_matched=0, miles_gold=0, miles_ok=0)
    for k, g in G.items():
        gp = [p for p in g.get("places") or []]
        s["places_gold"] += len(gp)
        r = R.get(k)
        if not r:
            continue
        s["routes_matched"] += 1
        if _num(g.get("total_mi")) and _num(r.get("total_mi")) and abs(g["total_mi"] - r["total_mi"]) <= 0.05:
            s["totals_ok"] += 1
        rp = list(r.get("places") or [])
        used = set()
        for p in gp:
            gm = ([p["mi"]] + [x for x in p.get("mi_alt") or [] if _num(x)]) if _num(p.get("mi")) else []
            cand = [j for j, q in enumerate(rp) if j not in used and isinstance(q, dict)
                    and _norm(q.get("name")) == _norm(p.get("name"))]
            if not cand:
                continue
            j = min(cand, key=lambda j: min([abs(rp[j]["mi"] - m) if _num(rp[j].get("mi")) else 9e9 for m in gm] or [0]))
            used.add(j)
            s["places_matched"] += 1
            if gm:
                s["miles_gold"] += 1
                if _num(rp[j].get("mi")) and min(abs(rp[j]["mi"] - m) for m in gm) <= 0.15:
                    s["miles_ok"] += 1
    for k, r in R.items():
        if k in G:
            s["places_read"] += len(r.get("places") or [])
    return s


PASS = dict(route_recall=0.95, total_ok=0.95, place_recall=0.85, place_precision=0.85, miles_ok=0.9)


def score_dirs(gold_dir, results_dir):
    """the calibration score (queue.py calibrate-score runs this through work/gold/bluebook_routes/score_cmd.txt):
    every gold task's answers/<task_id>.json against <results>/<task_id>/routes.json; prints the summary and a
    final JSON line {"pass": ...}"""
    params = json.load(open(os.path.join(gold_dir, "params.json"), encoding="utf-8"))
    tot, per, valid = {}, {}, True
    for t in params["tasks"]:
        tid = t["task_id"]
        gold = json.load(open(os.path.join(gold_dir, "answers", f"{tid}.json"), encoding="utf-8"))
        f = os.path.join(results_dir, tid, OUT_NAME)
        try:
            got = json.load(open(f, encoding="utf-8"))
        except (OSError, ValueError):
            got, valid = {"routes": []}, False
        if validate(t, got):
            valid = False
        s = score(gold, got)
        per[tid] = s
        for k, v in s.items():
            tot[k] = tot.get(k, 0) + v
    m = {"route_recall": tot["routes_matched"] / max(tot["routes_gold"], 1),
         "total_ok": tot["totals_ok"] / max(tot["routes_gold"], 1),
         "place_recall": tot["places_matched"] / max(tot["places_gold"], 1),
         "place_precision": tot["places_matched"] / max(tot["places_read"], 1),
         "miles_ok": tot["miles_ok"] / max(tot["miles_gold"], 1)}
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
        print("\n".join(errs) if errs else f"OK: {n} places")
        sys.exit(1 if errs else 0)
    elif cmd == "prompt":
        P = load_params(argv[1])
        print(rules() + "\n\n" + task_block(P, None))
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
