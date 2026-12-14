"""The stat_table and news_items queue task types (work/types/stat_table.md, work/types/news_items.md) as reader-lane
work: one archive.org page of a printed table or of the Grain Dealers' Journal's news columns, read single-shot.

Same interface as scripts/maps/bluebook_tasks.py and scripts/rail_dates/rail_tasks.py, so scripts/markets/feeder.py
claims these as fallback work while LoC fails (claim_fallback, FALLBACK_TYPES) and scripts/markets/single_reader.py
reads them like rail tasks: prepare (the page from Hugging Face or archive.org, never LoC, cut into crops), rules +
task_block (the single-shot prompt: the type's own work/types/<type>.md plus the reply format), parse_reply, validate
(scripts/stat_tables/validate.py, the same checks `queue.py done` runs), write (out/page.json + out/cells.csv or
out/items.csv), check_out, agent_prompt.

    python3 scripts/stat_tables/table_tasks.py validate PARAMS.json OUT_DIR    # exit 0 if OUT_DIR's files are valid
    python3 scripts/stat_tables/table_tasks.py prompt PARAMS.json              # the single-shot prompt text
    python3 scripts/stat_tables/table_tasks.py crops PARAMS.json WORKDIR       # fetch the page and write the crops
    python3 scripts/stat_tables/table_tasks.py score-news --gold GOLD_DIR --results RESULTS_DIR  # news calibration

Grain Dealers' Journal leaves (family gdj_news): the queue's leaf numbers come from the journal's hOCR, whose page
numbers are one more than archive.org's n<leaf> (checked by eye on 5 issues 1906-1920: archive.org n<L-1> shows the
datelines the OCR counted on page L). The reader is shown n<L-1> and leaf_read records it (the validator accepts a
leaf within one of the task's). A params "leaf_shift" overrides this.
"""
import csv
import io
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import fetch_page  # noqa: E402  archive.org page fetch: the project's User-Agent, one request every 2 s per machine
import validate as V  # noqa: E402  the checks `queue.py done` runs

TYPES = ("stat_table", "news_items")
OUT_NAME = "page.json"
CSV_NAME = {"stat_table": "cells.csv", "news_items": "items.csv"}
COLUMNS = {"stat_table": V.CELL_COLUMNS, "news_items": V.ITEM_COLUMNS}
CSV_MARK = "=====CSV====="
MAX_SIDE = 1568         # the model sees at most this many pixels on an image's long side
GDJ_LEAF_SHIFT = -1


def is_loc(url):
    """True for an image hosted by the Library of Congress (these types are fallback work for when LoC fails)"""
    return bool(re.match(r"^https?://([^/]*\.)?loc\.gov(/|:|$)", url or "", re.I))


def leaf_shift(P):
    if "leaf_shift" in P:
        return int(P["leaf_shift"] or 0)
    return GDJ_LEAF_SHIFT if P.get("type") == "news_items" and P.get("family") == "gdj_news" else 0


def read_leaf(P):
    return int(P["leaf"]) + leaf_shift(P)


def _type_md(ttype):
    try:
        return (ROOT / "work" / "types" / f"{ttype}.md").read_text(encoding="utf-8")
    except OSError:
        return ""


HEAD = {"stat_table": "PRINTED STATISTICAL TABLE, ONE PAGE (stat_table/v1).",
        "news_items": "GRAIN DEALERS' JOURNAL NEWS ITEMS, ONE PAGE (news_items/v1)."}

SINGLE = """HOW TO DO THIS TASK HERE (a single reply, no tools). The page is already fetched and attached: image 1 is \
the whole page (small, for the layout); the next images are crops of it at full resolution ({crops}), which overlap \
a little: a row or an item seen in two crops is written ONCE. Read the crops, not the OCR. Of the instructions below, \
skip the steps about claiming, fetching the page (fetch_page.py), running the validator and `queue.py done`: the \
reply is checked for you. You cannot open other leaves: if the page is not the one the task is for, close it \
({close}) and say in notes what it shows.

The task type's own instructions (work/types/{ttype}.md):
----
{md}
----"""

REPLY = {"stat_table": """REPLY FORMAT: first the page.json object (JSON, no code fences), then a line {mark}, then \
cells.csv with its header line exactly:
{cols}
One cells.csv row per printed row x value column. Write numbers exactly as printed (no commas, no $); blank cells \
with an empty value and the flag blank. Check each column against its printed total before you reply; if a column \
still does not add up after you re-read it, keep the printed values, flag the total cell total_mismatch and put the \
difference in its note. A closed page (is_table false): the header line only.""",
         "news_items": """REPLY FORMAT: first the page.json object (JSON, no code fences: "task_id", "leaf_read", \
"is_news_page", "close_reason", "issue_date", "notes"), then a line {mark}, then items.csv with its header line \
exactly:
{cols}
One row per dateline item ("Town, St.—...") of the task's states only, in printed order; skip every other state's \
items and the paragraphs of a city "LETTER" that have no dateline of their own. A news page with no item of the \
task's states: the header line only."""}


def rules(ttype="stat_table"):
    close = "is_table false, close_reason not_target_table" if ttype == "stat_table" else \
        "is_news_page false, close_reason not_a_news_page"
    crops = "horizontal strips, top to bottom" if ttype == "stat_table" else "column by column, top to bottom"
    return (HEAD[ttype] + " " + SINGLE.format(crops=crops, close=close, ttype=ttype, md=_type_md(ttype).strip())
            + "\n\n" + REPLY[ttype].format(mark=CSV_MARK, cols=",".join(COLUMNS[ttype])))


def load_params(pf):
    return json.load(open(pf, encoding="utf-8"))


def task_block(P, images, where="attached below"):
    t = P.get("type", "stat_table")
    lines = [f"TASK {P['task_id']}", f"SOURCE: {P.get('title') or P.get('archive_id')}"
             + (f" ({P['family']})" if P.get("family") else ""),
             f"PAGE: archive.org {P.get('archive_id')} leaf {read_leaf(P)} (write leaf_read {read_leaf(P)})"]
    if P.get("hint"):
        lines.append(f"HINT: {P['hint']}")
    if t == "news_items":
        st = P.get("states") or []
        lines.append(f"STATES: {', '.join(st) if st else 'all'} (items of other states are skipped)")
    if images:
        lines.append(f"IMAGES ({where}, in this order):")
        lines += [f"- image {z['image']}: {lab}" for z, lab in zip(images, image_labels(images))]
    return "\n".join(lines)


def image_labels(images):
    return [z.get("label") or ("whole page" if z.get("box") == "page" else f"crop {z.get('box')}") for z in images]


# ---------------------------------------------------------------- the page and its crops
def _fetch(P, download=None):
    """the page image bytes: the Hugging Face copy (image_alt) when it is the leaf to read, else archive.org"""
    lf = read_leaf(P)
    urls = []
    if P.get("image_alt") and lf == int(P["leaf"]):
        urls.append(P["image_alt"])
    if P.get("image_url"):
        urls.append(fetch_page.leaf_url(P["image_url"], lf))
    urls = [u for u in urls if not is_loc(u)]
    if not urls:
        raise RuntimeError("no page image outside the Library of Congress in the params")
    errs = []
    for u in urls:
        try:
            b = download(u) if download else fetch_page.get(u)
            if b[:2] != b"\xff\xd8":
                raise RuntimeError(f"not a JPEG ({len(b)} bytes)")
            return b, u
        except Exception as e:      # noqa: BLE001 (the next source, else the error)
            errs.append(f"{u}: {e}")
    raise RuntimeError("; ".join(errs))


def _gutters(im, n_max=3):
    """x positions (fractions of the width) of the blank vertical gutters between 2 or 3 text columns, or []: ink
    (pixels well darker than the paper) per pixel column, a gutter near each 1/k of the width with under a fifth of
    the page's typical ink"""
    import statistics
    g = im.convert("L")
    w = 800
    h = max(1, int(g.height * w / g.width))
    g = g.resize((w, h))
    px = g.tobytes()
    thr = statistics.median(px[::97]) - 60
    y0, y1 = int(h * 0.12), int(h * 0.95)
    ink = []
    for x in range(w):
        col = px[x + y0 * w: x + y1 * w: w]
        ink.append(sum(1 for p in col if p < thr) / max(1, len(col)))
    sm = [sum(ink[max(0, i - 3): i + 4]) / len(ink[max(0, i - 3): i + 4]) for i in range(w)]
    body = statistics.median(sm[int(w * 0.1):int(w * 0.9)])
    out = []
    for k in range(2, n_max + 1):
        cand = []
        for j in range(1, k):
            c = int(w * j / k)
            x = min(range(c - w // 10, c + w // 10), key=lambda i: sm[i])
            if sm[x] < 0.2 * body:
                cand.append(x / w)
        if len(cand) == k - 1:
            out = cand
    return out


def crops(page_path, workdir, ttype):
    """write the whole page (small) and its full-resolution crops into workdir/img/; returns the image list"""
    from PIL import Image
    d = os.path.join(workdir, "img")
    im = Image.open(page_path)
    im = im.convert("RGB") if im.mode not in ("RGB", "L") else im
    W, H = im.size
    out = []
    s = min(1.0, MAX_SIDE / max(W, H))
    p = os.path.join(d, "page_small.jpg")
    im.resize((max(1, int(W * s)), max(1, int(H * s)))).save(p, quality=85)
    out.append({"path": p, "box": "page", "label": "the whole page, small (layout only)"})
    boxes = []
    if ttype == "news_items":
        gut = _gutters(im)
        xs = [0.0] + gut + [1.0] if gut else [0.0, 1 / 3, 2 / 3, 1.0]
        ncol = len(xs) - 1
        for c in range(ncol):
            x0, x1 = xs[c], xs[c + 1]
            pad = 0.01 if gut else 0.04
            colw = (x1 - x0 + 2 * pad) * W
            rows = max(2, round(H / max(colw * 1.45, 1)))       # tiles about 1.45 times as tall as wide
            for r in range(rows):
                y0, y1 = max(0.0, r / rows - 0.03), min(1.0, (r + 1) / rows + 0.03)
                boxes.append(((max(0.0, x0 - pad), y0, min(1.0, x1 + pad), y1),
                              f"column {c + 1} of {ncol}, part {r + 1} of {rows} (top to bottom)"))
    else:
        rows = max(3, round(H / max(W * 0.42, 1)))           # strips about 2.4 times as wide as tall
        for r in range(rows):
            y0, y1 = max(0.0, r / rows - 0.04), min(1.0, (r + 1) / rows + 0.04)
            boxes.append(((0.0, y0, 1.0, y1), f"strip {r + 1} of {rows} (top to bottom, full width)"))
    for k, (b, lab) in enumerate(boxes, 1):
        p = os.path.join(d, f"crop_{k}.jpg")
        im.crop((int(b[0] * W), int(b[1] * H), int(b[2] * W), int(b[3] * H))).save(p, quality=90)
        out.append({"path": p, "box": f"{k}", "label": lab})
    return out


def prepare(params_file, workdir, download=None):
    """the page into workdir/img/ and its crops; returns [{"path", "image", "page_seq", "page_id", "box", "kind",
    "label"}] in reading order (image = 1, 2, ...)"""
    P = load_params(params_file)
    t = P.get("type", "stat_table")
    d = os.path.join(workdir, "img")
    os.makedirs(d, exist_ok=True)
    os.makedirs(os.path.join(workdir, "out"), exist_ok=True)
    page = os.path.join(d, "page.jpg")
    if not os.path.exists(page):
        b, _ = _fetch(P, download)
        with open(page + ".tmp", "wb") as g:
            g.write(b)
        os.replace(page + ".tmp", page)
    try:
        imgs = crops(page, workdir, t)
    except ImportError:         # no Pillow: the whole page as one image
        imgs = [{"path": page, "box": "page", "label": "the whole page"}]
    return [{**z, "image": k, "page_seq": 1, "page_id": P["task_id"], "kind": t} for k, z in enumerate(imgs, 1)]


def agent_prompt(P, images, workdir):
    """the prompt for an agent reader (a lanes.py lane with tools): read the images, write out/page.json and the CSV"""
    t = P.get("type", "stat_table")
    out = os.path.join(workdir, "out")
    paths = "\n".join(f"  image {z['image']} = {lab}: {z['path']}" for z, lab in zip(images, image_labels(images)))
    return (f"THIS TASK IS NOT A NEWSPAPER ISSUE: ignore the market-price rules for it. {rules(t)}\n\n"
            f"{task_block(P, images, 'files below')}\nREAD these images (all of them, in one turn):\n{paths}\n"
            f"Then WRITE {out}/page.json and {out}/{CSV_NAME[t]} (one Write call each; no TSV file for this task).")


# ---------------------------------------------------------------- the reply
def parse_reply(text):
    """{"page": dict, "csv": text} from a reply (page.json object, the CSV mark, the CSV); raises ValueError"""
    t = (text or "").strip()
    head, mark, tail = t.partition(CSV_MARK)
    head = re.sub(r"```(?:json)?", "", head)
    a, b = head.find("{"), head.rfind("}")
    if a < 0 or b < a:
        raise ValueError("no page.json object in the reply")
    page = json.loads(head[a:b + 1])
    if not isinstance(page, dict):
        raise ValueError("page.json is not a JSON object")
    if not mark:
        raise ValueError(f"no line {CSV_MARK} followed by the CSV in the reply")
    tail = re.sub(r"^\s*```(?:csv)?\s*\n|\n\s*```\s*$", "", tail.strip("\n"))
    return {"page": page, "csv": tail.strip() + "\n"}


def normalize(P, d):
    """deterministic fixes before the checks: the task id in page.json and in every CSV row, leaf_read when missing,
    and the CSV header written exactly"""
    t = P.get("type", "stat_table")
    page = dict(d.get("page") or {})
    page["task_id"] = P["task_id"]
    if not isinstance(page.get("leaf_read"), int):
        try:
            page["leaf_read"] = int(page.get("leaf_read"))
        except (TypeError, ValueError):
            page["leaf_read"] = read_leaf(P)
    rows = list(csv.reader(io.StringIO(d.get("csv") or "")))
    cols = COLUMNS[t]
    body = rows[1:] if rows and [c.strip() for c in rows[0]] == cols else rows
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cols)
    for r in body:
        if not any(x.strip() for x in r):
            continue
        r = (r + [""] * len(cols))[:len(cols)] if len(r) <= len(cols) else r
        if len(r) == len(cols):
            r[0] = P["task_id"]
        w.writerow(r)
    return {"page": page, "csv": buf.getvalue()}


def _write_files(folder, P, d):
    t = P.get("type", "stat_table")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, OUT_NAME), "w", encoding="utf-8") as f:
        json.dump(d["page"], f, indent=1, ensure_ascii=False)
    with open(os.path.join(folder, CSV_NAME[t]), "w", encoding="utf-8", newline="") as f:
        f.write(d["csv"])


def validate(P, d):
    """errors (list of str) of a reply for task params P; [] if valid: the reply's files written to a temporary folder
    and checked with scripts/stat_tables/validate.py (the checks `queue.py done` runs)"""
    if not isinstance(d, dict) or "page" not in d:
        return ["the reply has no page.json object"]
    t = P.get("type", "stat_table")
    n = normalize(P, d)
    bad = [i for i, r in enumerate(csv.reader(io.StringIO(n["csv"])), 1) if len(r) != len(COLUMNS[t])]
    if bad:
        return [f"{CSV_NAME[t]} line {i}: not {len(COLUMNS[t])} fields (quote a field that holds a comma)" for i in bad[:10]]
    with tempfile.TemporaryDirectory(prefix="table_task_") as tmp:
        _write_files(tmp, P, n)
        errs, _, _ = V.validate(t, tmp, P)
    return errs


def write(workdir, P, d):
    """out/page.json and out/<cells|items>.csv. `feeder.py finish` calls it again with the page.json it checked: the
    files are already in place then."""
    out = os.path.join(workdir, "out")
    if isinstance(d, dict) and "page" in d and "csv" in d:
        _write_files(out, P, normalize(P, d))
    return os.path.join(out, OUT_NAME)


def check_out(params_file, out_dir):
    """(errors, n rows) of out_dir's page.json and CSV for `finish` / `done`"""
    P = load_params(params_file)
    t = P.get("type", "stat_table")
    if not os.path.exists(os.path.join(out_dir, OUT_NAME)):
        return [f"{os.path.join(out_dir, OUT_NAME)} was not written"], 0
    errs, _, n = V.validate(t, out_dir, P)
    return errs, n


# ---------------------------------------------------------------- news_items calibration (work/gold/news_items/)
EVENT_PASS = dict(item_recall=0.90, item_precision=0.90, events_agree=0.75, capacity_ok=0.85)


def _town(s):
    return re.sub(r"[^a-z]", "", (s or "").lower().replace("saint", "st"))


def _items(folder):
    f = Path(folder) / "items.csv"
    if not f.exists():
        return []
    return list(csv.DictReader(f.read_text(encoding="utf-8-sig").splitlines()))


def score_news(gold_dir, results_dir):
    """every gold task's answers/<task_id>/items.csv against <results>/<task_id>/: items matched by state and town in
    printed order (recall, precision), then on matched items the events (agree when the two sets share an event) and
    the capacity (gold capacities that are clear only; "?" in the gold = not scored). Every result must pass the
    validator. Prints per task and a final JSON line {"pass": ...}; True on a pass."""
    gold_dir, results_dir = Path(gold_dir), Path(results_dir)
    params = json.loads((gold_dir / "params.json").read_text(encoding="utf-8"))
    tot = dict(gold=0, read=0, matched=0, ev_n=0, ev_ok=0, cap_n=0, cap_ok=0)
    valid = True
    for P in params["tasks"]:
        tid = P["task_id"]
        f = results_dir / tid
        errs = ["no results folder"] if not f.is_dir() else V.validate_news_items(f, P)[0]
        if errs:
            valid = False
        G, R = _items(gold_dir / "answers" / tid), ([] if errs else _items(f))
        used, s = set(), dict(gold=len(G), read=len(R), matched=0, ev_n=0, ev_ok=0, cap_n=0, cap_ok=0)
        miss = []
        for g in G:
            j = next((j for j, r in enumerate(R) if j not in used and r["state"] == g["state"]
                      and _town(r["town"]) == _town(g["town"])), None)
            if j is None:
                miss.append(f"{g['town']}, {g['state']}")
                continue
            used.add(j)
            r = R[j]
            s["matched"] += 1
            ge, re_ = set(V._flags(g["events"])), set(V._flags(r["events"]))
            s["ev_n"] += 1
            s["ev_ok"] += bool(ge & re_) or (not ge and not re_)
            cap = (g["capacity_bu"] or "").strip()
            if cap and cap != "?":
                s["cap_n"] += 1
                s["cap_ok"] += (r["capacity_bu"] or "").strip() == cap
        extra = [f"{r['town']}, {r['state']}" for j, r in enumerate(R) if j not in used]
        print(tid, json.dumps({**s, "invalid": errs[:3], "missing": miss[:8], "extra": extra[:8]}))
        for k, v in s.items():
            tot[k] += v
    m = {"item_recall": tot["matched"] / max(tot["gold"], 1), "item_precision": tot["matched"] / max(tot["read"], 1),
         "events_agree": tot["ev_ok"] / max(tot["ev_n"], 1), "capacity_ok": tot["cap_ok"] / max(tot["cap_n"], 1)}
    ok = valid and all(m[k] >= v for k, v in EVENT_PASS.items())
    print(json.dumps({"pass": ok, "valid": valid, **{k: round(v, 3) for k, v in m.items()}, "thresholds": EVENT_PASS,
                      "counts": tot}))
    return ok


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        raise SystemExit(__doc__)
    cmd = argv[0]
    if cmd == "validate":
        errs, n = check_out(argv[1], argv[2])
        print("\n".join(errs) if errs else f"OK: {n} rows")
        sys.exit(1 if errs else 0)
    elif cmd == "prompt":
        P = load_params(argv[1])
        print(rules(P.get("type", "stat_table")) + "\n\n" + task_block(P, None))
    elif cmd == "crops":
        for z in prepare(argv[1], argv[2]):
            print(z["image"], z["label"], z["path"])
    elif cmd == "score-news":
        import argparse
        ap = argparse.ArgumentParser()
        ap.add_argument("--gold", required=True)
        ap.add_argument("--results", required=True)
        a = ap.parse_args(argv[1:])
        sys.exit(0 if score_news(a.gold, a.results) else 1)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
