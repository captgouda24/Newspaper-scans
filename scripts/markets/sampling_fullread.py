"""Sampling check (notes/sampling_check.md): read EVERY page of issues the market_local pipeline left empty, with no
OCR or Haiku screen in front, and ask whether a local market report is there.

Per page: one image request to the Library of Congress (IIIF, 2300 px wide, paced by scripts/loc_rate.py through
scripts/ads/fetch_page_tiles.py, as haiku_screen.page_views), cut locally into an overview and four overlapping
quarters, and one headless Sonnet call (no tools, one turn) that must quote the report if it says there is one.

  LOC_RATE_FILE=<live checkout>/work/loc-rate.json MARKET_STAGED_IMAGES=0 \
  python3 scripts/markets/sampling_fullread.py SAMPLE.json OUTDIR [--jobs 3]

SAMPLE.json: list of {"id": "ML_<lccn>_<date>e<ed>", ...}; params are read from the queue worktree
(tasks/params/<id>.json). Writes OUTDIR/<id>.json (one verdict per page) and skips issues already done.
"""
import base64, concurrent.futures, json, os, re, subprocess, sys
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import haiku_screen  # noqa: E402  page_views(): one LoC request per page, cut into five views

QUEUE = Path(os.environ.get("QUEUE_WORKTREE", str(Path.home() / ".newspaper-queue")))
MODEL = os.environ.get("SAMPLING_MODEL", "sonnet")
SYSTEM = "You read scanned historical newspaper pages closely. Answer with one JSON object only."
QUESTION = """Above: one full newspaper page ({paper}, {date}, page {seq} of {n}): the whole page, then its four
quarters (slightly overlapping). The paper is printed in {place}, {state}.

Read the WHOLE page carefully, every column, including small type, and look for price information.

A MARKET REPORT is a list of current prices of farm and staple goods (wheat, corn, oats, flour, hogs, cattle, butter,
eggs, poultry, potatoes, hay, wood, hides, wool...), usually a narrow block of short lines each ending in a price,
headed e.g. "Markets", "Local Markets", "Home Markets", "{place_t} Markets", "Prices Paid", "Produce",
"Corrected weekly by ...", or a news paragraph quoting what grain and stock are bringing in town. It can be very small.
It is LOCAL if the prices are for {place_t} or nearby towns / the county, or the heading names no city and it is not
obviously a telegraphed big-city report. DISTANT if it is a big-city market (Chicago, New York, St. Louis, Kansas City,
Omaha, Toledo, Cincinnati, Detroit, Milwaukee, Buffalo, Liverpool...).
A store ADVERTISEMENT with prices (sale prices, or "highest market price paid for produce") is NOT a market report;
note it separately.

Reply with ONE JSON object and nothing else:
{{"local_report": true|false, "local_quarter": "r1c1|r1c2|r2c1|r2c2|null", "local_heading": "...", "local_quote":
"verbatim first two price lines of the local report, or null", "local_confidence": "high|medium|low",
"distant_report": true|false, "distant_places": ["Chicago", ...],
"ad_prices": true|false, "ad_quote": "short verbatim quote of an ad quoting produce/grain prices or 'highest price paid', or null",
"legibility": "good|fair|poor", "page_kind": "news|ads|ready-print/boilerplate|legal|mixed|other"}}"""
LABELS = ["whole page", "top-left quarter (r1c1)", "top-right quarter (r1c2)", "bottom-left quarter (r2c1)",
          "bottom-right quarter (r2c2)"]


def ask(paths, pg, timeout=400):
    content = []
    for lab, p in zip(LABELS, paths):
        content.append({"type": "text", "text": lab})
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                    "data": base64.b64encode(open(p, "rb").read()).decode()}})
    place = pg.get("place", "")
    content.append({"type": "text", "text": QUESTION.format(
        paper=pg.get("paper", ""), date=pg.get("pub_date", ""), seq=pg["page_seq"], n=pg.get("issue_n_pages", "?"),
        place=place, state=pg.get("state", ""), place_t=place.title())})
    msg = json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n"
    cmd = ["claude", "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
           "--system-prompt", SYSTEM, "--tools", "", "--setting-sources", "", "--strict-mcp-config",
           "--disable-slash-commands", "--no-session-persistence", "--model", MODEL]
    env = dict(os.environ, DISABLE_PROMPT_CACHING="1")
    for _ in range(2):
        try:
            r = subprocess.run(cmd, input=msg, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=timeout, env=env)
        except (subprocess.TimeoutExpired, OSError):
            continue
        res = None
        for line in r.stdout.splitlines():
            try:
                x = json.loads(line)
            except ValueError:
                continue
            if x.get("type") == "result":
                res = x
        if not res or res.get("is_error"):
            continue
        m = re.search(r"\{.*\}", res.get("result") or "", re.S)
        try:
            v = json.loads(m.group(0)) if m else None
        except ValueError:
            v = None
        if isinstance(v, dict) and "local_report" in v:
            v["cost_usd"] = round(res.get("total_cost_usd") or 0.0, 5)
            return v
    return None


def do_issue(tid, out, jobs):
    f = out / f"{tid}.json"
    if f.exists():
        return json.loads(f.read_text())
    prm = json.loads((QUEUE / "tasks" / "params" / f"{tid}.json").read_text())
    W = out / "work" / tid
    pages_dir = W / "pages"
    pages_dir.mkdir(parents=True, exist_ok=True)

    def one(pg):
        try:
            paths = haiku_screen.page_views(pg, str(pages_dir))
        except Exception as e:
            return pg["page_seq"], {"error": f"fetch: {e}"[:200]}
        if not paths:
            return pg["page_seq"], {"error": "page image not fetched"}
        return pg["page_seq"], (ask(paths, pg) or {"error": "model call failed"})

    with concurrent.futures.ThreadPoolExecutor(jobs) as ex:
        got = dict(ex.map(one, prm["pages"]))
    res = {"id": tid, "n_pages": len(prm["pages"]), "pages": {str(k): v for k, v in sorted(got.items())},
           "cost_usd": round(sum((v or {}).get("cost_usd", 0) for v in got.values()), 4)}
    f.write_text(json.dumps(res, indent=1))
    return res


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("sample"); ap.add_argument("out"); ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    sample = json.load(open(a.sample))[: a.limit]
    for i, s in enumerate(sample):
        r = do_issue(s["id"], out, a.jobs)
        loc = [k for k, v in r["pages"].items() if v.get("local_report")]
        err = [k for k, v in r["pages"].items() if v.get("error")]
        print(f"{i+1}/{len(sample)} {s['id']} pages={r['n_pages']} local={loc} errors={err} ${r['cost_usd']}", flush=True)


if __name__ == "__main__":
    main()
