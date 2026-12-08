"""Prompt for a LOW-RESOLUTION screening reader: per page, the overview and four quarter-page views only (views.py),
no native-resolution tiles and no zooms. It decides, page by page, whether there is a market report and whether it is
local. The same prompt is given to every model tested (Haiku, Sonnet, Opus).

  python3 scripts/markets/screen_test/lowres_prompt.py ISSUE_DIR TAG     (writes nothing; prints the prompt)
     -> the reader writes ISSUE_DIR/out/lowres_<TAG>.json
"""
import json, os, sys

PROMPT = """Screen one newspaper issue for MARKET REPORTS, page by page, from low-resolution images. Do not use any OCR
text, do not fetch or zoom anything, do not open any other image than the ones listed below. Look at the images only.

Paper: {paper}, {date}. {n} pages. Work ONE PAGE AT A TIME, in order. For a page, open exactly these 5 images in one turn:
overview.jpg (whole page) and q_r1c1.jpg, q_r1c2.jpg, q_r2c1.jpg, q_r2c2.jpg (top-left, top-right, bottom-left,
bottom-right quarters, slightly overlapping).
{pages}

A MARKET REPORT is a list of prices of farm and staple goods: grain, flour, live stock, butter, eggs, poultry, potatoes,
hides, wool, hay, wood, etc. It usually looks like a narrow block of short lines each ending in a figure, often under a
heading such as "Markets", "Local Markets", "Home Markets", "<Town> Markets", "Prices Paid", "Produce", "Corrected
weekly by ...", or a paragraph of telegraphed quotations. It can be small. It is LOCAL if the prices are for the
paper's own town or nearby towns (or the heading names no city and it is not obviously telegraphed); DISTANT if it is
a big-city market (Chicago, New York, St. Louis, Kansas City, Omaha, Toledo, Cincinnati, Detroit, Liverpool...).
Retail store advertisements with prices are NOT market reports.

Right after looking at a page's 5 images, and BEFORE opening the next page, append that page's verdict as one JSON
line to {jsonl} (e.g. with a shell `echo '...' >> file`):
{{"page_seq": 1, "market_report": "none|local|distant|both", "confidence": "high|medium|low", "where": "..." or null}}
Images are removed from your context after a while, so a page not recorded at once is lost; never re-open a page you
have recorded, and never guess a page you did not see (if an image fails to load, open it again once, alone).
When every page has its line, write {out} with ONE write:
{{"schema": "screen_lowres/v1", "issue": "{issue}", "model": "{tag}",
 "pages": [ ...the page lines, one entry per page... ],
 "images_opened": <number>, "notes": null}}
Reply with ONE line: pages with a local report, pages with a distant report, images opened."""


def main():
    idir, tag = sys.argv[1], sys.argv[2]
    P = json.load(open(os.path.join(idir, "params.json")))
    pg = P["pages"]
    lines = "\n".join(f"  page {p['page_seq']}: {os.path.join(idir, 'pages', p['page_id'])}/" for p in pg)
    print(PROMPT.format(paper=pg[0]["paper"], date=pg[0]["pub_date"], n=len(pg), pages=lines, issue=P["task_id"],
                        tag=tag, out=os.path.join(idir, "out", f"lowres_{tag}.json"),
                        jsonl=os.path.join(idir, "out", f"lowres_{tag}.pages.jsonl")))


if __name__ == "__main__":
    main()
