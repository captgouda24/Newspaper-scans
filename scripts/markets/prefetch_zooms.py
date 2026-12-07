"""Fetch every zoom a market_local reader needs before the reader starts (no model cost), and build the compact
reader prompt that lists those images, so a reader opens them all in one turn, writes issue.json and is done.

  python3 -I scripts/markets/prefetch_zooms.py PARAMS.json WORKDIR      (prints the reader prompt; used by tests)

Per region of WORKDIR/regions.json: one zoom of its box, padded a little (work/types/market_local.md, "Worker rules"
1); per page in pages_without_ocr: its overview (rule 4). Images go to WORKDIR/pages/<page_id>/ (as when the reader
fetched them) and the list to WORKDIR/zooms.json. Used by scripts/markets/feeder.py (in its per-issue pre-locate
threads) and scripts/models/market_local_test.py. If any fetch fails, prefetch() returns None and the issue is read
the old way (the reader fetches its own zooms).
"""
import json, os, re, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FETCH = ROOT / "scripts" / "ads" / "fetch_page_tiles.py"
PAD_X, PAD_Y = 0.01, 0.06       # OCR region boxes hug the text: reports run on above (heading) and below; in the
# 13-issue test a 0.015 margin left 7 of 13 issues needing one more zoom (two more turns each)


def _run(args):
    r = subprocess.run([sys.executable, "-I", str(FETCH), *args], capture_output=True, text=True, timeout=900)
    return r.stdout.strip().splitlines()[-1] if r.returncode == 0 and r.stdout.strip() else ""


def prefetch(P, W):
    """Fetch the zooms (and overviews of pages without OCR) for one issue. Returns the list
    [{"path", "page_seq", "page_id", "box", "kind"}] (also saved to W/zooms.json), or None if a fetch failed."""
    W = os.path.abspath(W)
    f = os.path.join(W, "zooms.json")
    if os.path.exists(f):
        try:
            z = json.load(open(f))
            if all(os.path.exists(x["path"]) for x in z):
                return z
        except Exception:
            pass
    prm = json.load(open(P))
    reg = json.load(open(os.path.join(W, "regions.json")))
    pages = os.path.join(W, "pages")
    os.makedirs(pages, exist_ok=True)
    if os.path.exists(os.path.join(W, "_issues.json")) and not os.path.exists(os.path.join(pages, "_issues.json")):
        shutil.copy(os.path.join(W, "_issues.json"), pages)     # the issue lookup prelocate made: no second loc.gov call
    out = []
    for r in reg.get("regions") or []:
        x0, y0, x1, y1 = r["box"]
        box = [round(max(0.0, x0 - PAD_X), 3), round(max(0.0, y0 - PAD_Y), 3),
               round(min(1.0, x1 + PAD_X), 3), round(min(1.0, y1 + PAD_Y), 3)]
        line = _run(["--zoom", r["page_id"], *map(str, box), str(P), pages])
        m = re.match(r"(\S+\.jpg)\s+\(scale", line)
        if not m or not os.path.exists(m.group(1)):
            return None
        out.append({"path": os.path.abspath(m.group(1)), "page_seq": r["page_seq"], "page_id": r["page_id"],
                    "box": box, "kind": "zoom"})
    by_seq = {p["page_seq"]: p["page_id"] for p in prm["pages"]}
    for seq in reg.get("pages_without_ocr") or []:
        pid = by_seq.get(seq)
        if not pid:
            return None
        _run(["--overview-only", "--only", pid, str(P), pages])
        ov = os.path.join(pages, pid, "overview.jpg")
        if not os.path.exists(ov):
            return None
        out.append({"path": ov, "page_seq": seq, "page_id": pid, "box": [0, 0, 1, 1], "kind": "overview"})
    json.dump(out, open(f, "w"), indent=1)
    return out


RULES = """Transcribe the local market prices in one newspaper issue from images that are already fetched.
RULES
- LOCAL (transcribe): prices in the paper's own town or nearby towns for farm produce, live stock, grain, hay, wood, \
hides, wool, poultry, dairy: "Local Markets", "Home Markets", "<Town> Markets", "Corrected weekly by...", "Prices paid \
for produce", a dealer's buying list set as a table, a local stock-yard report in a stock-yard town, a short item like \
"Butter sold Saturday at 20 cents". If unsure whether a market is local, record it as local and say why in `note`.
- DISTANT (note only): a market in a big city (Chicago, New York, St. Louis, Kansas City, Omaha, Minneapolis, \
Cincinnati, Toledo, Detroit, Milwaukee, Buffalo...): one report with "distant": true, its heading, market_place and \
bbox, and "rows": []. A region's distant hint only means the OCR saw a city name: check it yourself.
- NOT market reports (skip; mention in `notes` only if close): most images. Store retail ads, articles, tax \
valuation lists, prize lists, crop yields, crop statistics, feed-value tables.
- Transcribe exactly what is printed; NEVER infer. An unclear character is ? in price_text (legible: false if the \
row is mostly unreadable). A wrong number is worse than a missing one.
- One row per printed price. "Wheat ... 60@65" is one row with a range; buying and selling columns are two rows \
(side buying / selling; unspecified if not said). Repeat the commodity on every grade line ("Hogs", grade "heavy"; \
"Hogs", grade "light").
- bbox: page fractions (0-1, origin top left) read from the image's edge ticks to about 0.01; it encloses the \
heading and every line. Images are labelled with their page box; an overview shows the whole page.
OUTPUT: issue.json, exactly this shape (null where not printed):
{"schema": "market_local/v1", "issue": "<id>", "pages_checked": [<page_seq of every image>],
 "reports": [{"page_seq": 3, "bbox": [x0,y0,x1,y1], "distant": false, "heading": "OSKALOOSA MARKETS.",
   "market_place": "Oskaloosa", "date_text": "Corrected Wednesday", "source_text": "Corrected by ...", "note": null,
   "rows": [{"section": null, "commodity_text": "Wheat", "grade_text": "No. 2", "price_text": "60@65",
     "per_text": "per bu", "side": "buying", "legible": true}]},
  {"page_seq": 6, "bbox": [...], "distant": true, "heading": "CHICAGO GRAIN", "market_place": "Chicago", "rows": []}],
 "screen": <copy the SCREEN value given below>, "notes": "anything odd" or null}
An issue with no market report gets "reports": []."""

STEPS = """STEPS (nothing else: don't read other files, don't run other commands)
1. Open ALL the images above in ONE turn (parallel Read calls).
2. Only if a market report is cut off at an image's edge (or a page overview shows a market report), fetch one more \
zoom, page fractions x0 y0 x1 y1, and Read the path it prints:
   python3 -I scripts/ads/fetch_page_tiles.py --zoom <page_id> <x0> <y0> <x1> <y1> {P} {W}/pages
3. Write {W}/out/issue.json with ONE Write call."""


def issue_block(tid, P, W, zooms):
    """The per-issue part of the reader prompt: id, images, screen and steps (the rules are RULES)."""
    try:
        screen = json.load(open(os.path.join(W, "out", "issue.json"))).get("screen")
    except Exception:
        screen = None
    try:
        hints = {(r["page_seq"], tuple(r["box"])): r.get("distant_hint") for r in
                 json.load(open(os.path.join(W, "regions.json"))).get("regions") or []}
    except Exception:
        hints = {}
    lines = [f"ISSUE {tid}", "IMAGES (page_seq, page_id, page box shown):"]
    for z in zooms:
        h = " (distant hint)" if z["kind"] == "zoom" and any(v and k[0] == z["page_seq"] for k, v in hints.items()
                                                               if _inside(k[1], z["box"])) else ""
        what = "overview of a page without OCR" if z["kind"] == "overview" else f"box {z['box']}"
        lines.append(f"- {z['path']}  page {z['page_seq']}, {z['page_id']}, {what}{h}")
    lines.append("SCREEN: " + json.dumps(screen))
    lines.append(STEPS.format(P=P, W=W))
    return "\n".join(lines)


def _inside(b, z):
    return z[0] <= b[0] + 1e-6 and z[1] <= b[1] + 1e-6 and b[2] <= z[2] + 1e-6 and b[3] <= z[3] + 1e-6


def reader_prompt(tid, P, W, zooms, reply=True):
    """The whole compact prompt for one reader (subagent): rules, output shape, images, steps."""
    return (RULES + "\n\n" + issue_block(tid, P, W, zooms) +
            ("\nReply with one line: local reports, local price rows, distant reports." if reply else ""))


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    P, W = sys.argv[1], sys.argv[2]
    z = prefetch(P, W)
    if z is None:
        sys.exit("FAILED: a zoom could not be fetched")
    tid = json.load(open(P))["task_id"]
    print(reader_prompt(tid, os.path.abspath(P), os.path.abspath(W), z))


if __name__ == "__main__":
    main()
