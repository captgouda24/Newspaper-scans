#!/usr/bin/env python3
"""Build the task list of the printed-table queue (stat_table, news_items) from the source catalogue.

  python3 scripts/stat_tables/build_tasks.py            # writes data/stat_tables/tasks.csv and prints counts

Inputs (all in git, no network):
  data/stat_tables/sources.csv     one row per volume (or volume part): source_id, type, tier, family, state, years,
                                   title, archive_id, leaves ("25-81", "74 75 80-90"), hf_pdf, note
  data/stat_tables/crop_pages.csv  county crop table pages (from claude/crop-stats data/crops/crop_table_tasks.csv,
                                   Kansas excluded): tier from the crop priority
  data/stat_tables/gdj_news_pages.csv  Grain Dealers' Journal pages with dateline news items (OCR counts)
Output: data/stat_tables/tasks.csv, one row per task in claim order (tier, then catalogue order). A page that two
sources name (same archive id and leaf) is kept once, in the earlier tier. scripts/stat_tables/seed_queue.py runs
build() itself (the full rows add image URLs and the reader's hint) and writes the queue-state source files.
"""
import csv, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "data" / "stat_tables"
TASK_COLUMNS = ["task_id", "type", "tier", "source_id", "family", "state", "years", "title", "archive_id", "leaf",
                "image_url", "image_alt", "ocr_url", "hint", "states", "est_minutes"]     # the queue index's columns
LIST_COLUMNS = ["task_id", "type", "tier", "source_id", "family", "state", "years", "archive_id", "leaf", "states",
                "est_minutes"]     # data/stat_tables/tasks.csv (a readable listing; the seed rebuilds the full rows)
IA_IMG = "https://archive.org/download/{a}/page/n{n}_w2400.jpg"
IA_OCR = "https://archive.org/details/{a}/page/n{n}"
HF = "https://huggingface.co/datasets/captgouda24/newspaper-ads-data/resolve/main/"

# The hint each task carries (work/types/stat_table.md, "Source notes", has the long form).
HINTS = {
    "surplus_mo_block": "County blocks 'Surplus products shipped': two-column list commodity/unit/quantity (left "
                        "column then right), then the county's total value. row_group=county, row_label=commodity as "
                        "printed, unit from the label, one column c1 'quantity'; total value = a row with unit dollars, "
                        "is_total 0. Ignore the county descriptions (text). In some volumes (e.g. 1897) the county heading and "
                        "description come BEFORE the table, so a block at the top of the leaf belongs to the county named "
                        "on the previous leaf (n-1): look there for the county name, never leave row_group blank. Close "
                        "the task if no block is on the leaf.",
    "surplus_mo_1915": "Surplus Products, Missouri Counties 1915/1916: three columns per page, about 3 counties, "
                       "grouped by class (Live Stock, Farm Crops ...). row_group=county, row_label=commodity, unit from "
                       "the label, column c1 'quantity'; the class name in the note of its first row.",
    "surplus_mo_1890": "Commodities marketed in car-load lots from each county, 1890 (first year of the series; layout "
                       "not yet checked: county or railroad rows, commodity columns). Transcribe the table as printed.",
    "surplus_ne_matrix": "Nebraska surplus commodities: county rows x commodity columns, with a totals row. "
                         "row_label=county, one column per printed commodity heading (with unit).",
    "surplus_ne_block": "Nebraska surplus products marketed, by county: county blocks (commodity, quantity, estimated "
                        "value) as in Missouri: row_group=county, row_label=commodity.",
    "stations_by_railroad": "Station shipments table (commodities shipped / freight forwarded from each station): "
                            "row_group=railroad or division from the table head, row_label=station, one column per "
                            "commodity or measure (direction eastward/westward in the heading). Skip other tables on "
                            "the page (business and revenue, employees). Close not_target_table if the leaf holds none.",
    "cbot_receipts": "Chicago Board of Trade annual report: receipts at Chicago by railroad (and lake, canal) by "
                     "commodity. Rows = railroads or routes (or months), columns = commodities with units; keep totals. "
                     "Located by OCR search: close not_target_table if the leaf holds no receipts-by-route table.",
    "crop_county": "County crop table: one row per county (or township under its county) x crop columns (acres, "
                   "bushels, yield, value; year in the heading). About 30% of these pages are not county crop "
                   "tables: close them not_a_table / not_target_table. Rotate sideways pages.",
    "dealer_directory": "Official Directory of Regular Grain Dealers (Iowa 1903): one row per dealer name. "
                        "row_group=railroad from the page head, row_label=station (carried down), column c1 'Names' "
                        "kind text, value = name exactly as printed. Flags: starred (*), line_house (in parentheses), "
                        "farmers_coop, junction (road in note). Line-house headquarters pages: row_label=firm.",
    "polk_directory": "Polk's Flour Mill and Grain Directory 1900, grain dealer list: one row per firm; "
                      "row_group=state, row_label=town; text columns firm and business as printed. Skip the ads.",
    "terminal_prices": "Terminal market price table (St. Louis, Minneapolis): rows = dates, weeks or months as "
                       "printed; columns = grade and low/high (heading as printed); prices as printed (87 1/2). "
                       "Close not_target_table if the leaf holds no grain price table.",
    "contract_awards": "Indian Office 'Abstract of proposals received and contracts awarded' (annual report of the "
                       "Commissioner of Indian Affairs): rows = numbered points of delivery (agency, school or town, "
                       "state), columns = quantity offered, quantity awarded, then one column per bidder (name as "
                       "printed) holding the bid price (cents per pound / per 100 lb / per barrel as the commodity "
                       "heading says). row_group = commodity heading (CORN, FLOUR, BEEF, GROSS ...), row_label = point of "
                       "delivery as printed incl. state. Bids printed in LARGE/bold type are the awarded rates: flag them "
                       "'awarded'. Footnote letters (a, b, *) go in note. No totals: is_total 0.",
    "qm_contracts": "Abstract of contracts made by the Quartermaster's Department (House Ex. Doc.), printed sideways: "
                    "rows = numbered contracts; columns No., Place and date, Parties, Nature of contract, Bond. Copy "
                    "each cell as printed (kind text for place/parties/nature). The price is inside 'Nature of "
                    "contract' (e.g. '50,000 pounds of oats, at 1 5/16 c per pound'): copy it verbatim.",
    "gdj_news": "Grain Dealers' Journal news page: one row per dateline item ('Town, St.-') of the task's states.",
}
EST = {"crop_county": 45, "cbot_receipts": 40, "stations_by_railroad": 35, "surplus_mo_block": 15,
       "surplus_mo_1915": 30, "surplus_mo_1890": 40, "surplus_ne_matrix": 35, "surplus_ne_block": 20,
       "dealer_directory": 15, "polk_directory": 30, "terminal_prices": 30, "gdj_news": 25,
       "contract_awards": 30, "qm_contracts": 25}


def leaves_of(spec):
    out = []
    for tok in (spec or "").split():
        a, _, b = tok.partition("-")
        out += list(range(int(a), int(b) + 1)) if b else [int(a)]
    return list(dict.fromkeys(out))


def task_id(prefix, archive_id, leaf):
    return f"{prefix}_{archive_id}_n{int(leaf):04d}"


def _rows(p):
    with open(p, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def build():
    tasks, seen = [], set()

    def add(t):
        key = (t["archive_id"], int(t["leaf"]), t["type"])
        if key in seen:
            return
        seen.add(key)
        tasks.append(t)

    for s in _rows(D / "sources.csv"):
        for n in leaves_of(s["leaves"]):
            pre = "NI" if s["type"] == "news_items" else "ST"
            add({"task_id": task_id(pre, s["archive_id"], n), "type": s["type"], "tier": int(s["tier"]),
                 "source_id": s["source_id"], "family": s["family"], "state": s["state"], "years": s["years"],
                 "title": s["title"], "archive_id": s["archive_id"], "leaf": n,
                 "image_url": IA_IMG.format(a=s["archive_id"], n=n), "image_alt": "",
                 "ocr_url": IA_OCR.format(a=s["archive_id"], n=n), "hint": HINTS[s["family"]], "states": "",
                 "est_minutes": EST.get(s["family"], 30)})
    for r in _rows(D / "crop_pages.csv"):
        add({"task_id": task_id("ST", r["ia_identifier"], r["leaf"]), "type": "stat_table", "tier": int(r["tier"]),
             "source_id": f"crop_{r['series']}", "family": "crop_county", "state": r["state"],
             "years": r["years_hint"], "title": f"county crop table ({r['series']}; crop-stats task {r['crop_task']})",
             "archive_id": r["ia_identifier"], "leaf": int(r["leaf"]),
             "image_url": IA_IMG.format(a=r["ia_identifier"], n=r["leaf"]), "image_alt": r["image_hf"],
             "ocr_url": r["ocr_hf"], "hint": HINTS["crop_county"] + (" Page located near a heading, may be sideways."
                                                                      if r["page_kind"] == "rotated_near_heading" else ""),
             "states": "", "est_minutes": EST["crop_county"]})
    for r in _rows(D / "gdj_news_pages.csv"):
        if r["queue_states"]:
            add({"task_id": task_id("NI", r["ia_id"], r["leaf"]), "type": "news_items", "tier": int(r["tier"]),
                 "source_id": "gdj_news", "family": "gdj_news", "state": r["queue_states"].replace(";", " "),
                 "years": r["date"], "title": f"Grain Dealers' Journal {r['date']}", "archive_id": r["ia_id"],
                 "leaf": int(r["leaf"]), "image_url": IA_IMG.format(a=r["ia_id"], n=r["leaf"]), "image_alt": "",
                 "ocr_url": IA_OCR.format(a=r["ia_id"], n=r["leaf"]), "hint": HINTS["gdj_news"],
                 "states": r["queue_states"], "est_minutes": EST["gdj_news"]})
    tasks.sort(key=lambda t: (t["type"] != "stat_table", t["tier"]))   # stable: catalogue order within a tier
    return tasks


def params_of(row, source_name):
    """The task's params.json (queue.py materialize, for an index row of a "pages" source)."""
    P = {"task_id": row["task_id"], "type": row["type"], "instructions_version": "v1", "source": source_name,
         "replicate_of": row["task_id"][:-2] if row["task_id"].endswith("_R") else None}
    for k in ("source_id", "family", "state", "years", "title", "archive_id", "image_url", "image_alt", "ocr_url",
              "hint"):
        P[k] = row.get(k, "")
    P["leaf"] = int(row["leaf"])
    P["tier"] = int(row["tier"])
    if row.get("states"):
        P["states"] = [s for s in row["states"].split(";") if s]
    return P


def write(tasks, path=D / "tasks.csv"):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=LIST_COLUMNS, extrasaction="ignore")
        w.writeheader()
        w.writerows(tasks)


def counts(tasks):
    by = {}
    for t in tasks:
        k = (t["type"], t["tier"], t["source_id"])
        by[k] = by.get(k, 0) + 1
    return by


if __name__ == "__main__":
    T = build()
    write(T)
    for (ty, tier, sid), n in sorted(counts(T).items(), key=lambda x: (x[0][0] != "stat_table", x[0][1])):
        print(f"{ty:11s} tier {tier}  {sid:32s} {n:5d}")
    print("total", len(T), json.dumps({ty: sum(1 for t in T if t["type"] == ty) for ty in ("stat_table", "news_items")}))
