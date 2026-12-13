#!/usr/bin/env python3
"""Stage 6 test: transcribe units with a vision model, plus an independent page-level reading for cross-checking.

  unit  each unit image (portrait outlined in red + the caption region the pipeline linked to it) + the OCR hint,
        with the rules of prompts/yearbooks/yearbook_senior_v1.md, one record per unit (google/gemini-3.8-flash)
  page  the page image with faces numbered in reading order; the model lists the name printed for each number
        (google/gemini-3.8-flash)
Writes $YB_PILOT_CACHE/trans/<id>/{units.json,pages.json}. Usage: transcribe.py <book_id> [--workers 6]
"""
import json, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PIL import Image
sys.path.insert(0, str(Path(__file__).parent))
from common import CACHE
import vlm
EFFORT = "low"   # OpenRouter reasoning effort for the transcription model (cost: thinking tokens)

UNIT_PROMPT = """Image: part of a page of a US high-school yearbook ({year}, {school}, {town} {state}). One portrait is
outlined in RED; the text the pipeline linked to it is in the same image (beside or below it, or pasted to the right
of the portrait). The Internet Archive OCR of that text (noisy; only use it to find words) is:
<<<{ocr}>>>
Transcribe the text that belongs to the RED-outlined person, exactly as printed (never infer or modernise). If the
text in the image clearly belongs to someone else, or there is no name for this person, say so in "match".
Return ONLY a JSON object with keys:
"person_kind": "senior" | "underclass" | "faculty" | "other_person" | "not_a_portrait",
"name_as_printed": full name line verbatim or null, "surname", "given_names",
"nicknames": [..], "activities": [each club/team/office/honour as printed, with its years],
"quote": motto/verse verbatim or null, "plans": future plans/college or null, "course": course of study or null,
"address": null or as printed, "birth_date": null or as printed, "other_text": anything else printed for this person,
"sex": "F" | "M" | "unknown" (only if the printed text makes it clear: Miss/Mr., a name you are sure of, a
 girls'/boys' club, his/her; never from the photo alone), "sex_basis": "name" | "pronoun" | "club" | "title" | null,
"match": "ok" (the text is this person's) | "unsure" | "wrong_unit" (text belongs to another person) | "no_text",
"legible": "yes" | "partly" | "no", "name_confidence": "high" | "low", "notes": short string or null."""

PAGE_PROMPT = """This is a page of a US high-school yearbook ({year}). Individual portraits are outlined in red and numbered
(the number is printed in red at the top-left of each box). For EACH number, give the name printed for that person,
using the yearbook's own layout to decide which name belongs to which portrait (beside, below, or in a list keyed
by position/order). Copy names exactly as printed. Return ONLY a JSON object:
{{"layout": one of "row_bio","grid_below","grid_side","name_block","ovals_below","page_single","other",
 "faces": [{{"n": number, "name": name as printed or null, "is_individual_portrait": true/false,
            "confidence": "high"|"low"}}],
 "names_without_face": [names printed on the page that belong to no numbered box]}}"""


def run(book, workers=6, limit=None, redo=False):
    U = json.loads((CACHE / "units" / book / "units.json").read_text())
    meta = json.loads((CACHE / "ia_meta" / f"{book}.json").read_text())["metadata"] if (CACHE / "ia_meta" / f"{book}.json").exists() else {}
    import csv
    from common import DATA
    info = next((r for r in csv.DictReader(open(DATA / "pilot_books.csv")) if r["id"] == book), {})
    od = CACHE / "trans" / book; od.mkdir(parents=True, exist_ok=True)
    uf, pf = od / "units.json", od / "pages.json"
    ures = json.loads(uf.read_text()) if uf.exists() else {}
    pres = json.loads(pf.read_text()) if pf.exists() else {}
    units = U["units"][:limit] if limit else U["units"]
    pool = ThreadPoolExecutor(workers)
    fu = {}
    for u in units:
        old = ures.get(u["unit_id"])
        if old and "error" not in old and not (redo and old.get("_hint") != u["ocr_hint"]):
            continue
        p = UNIT_PROMPT.format(year=info.get("year", ""), school=info.get("school", ""), town=info.get("town", ""),
                               state=info.get("state", ""), ocr=(u["ocr_hint"] or "(none)")[:1500])
        fu[("u", u["unit_id"])] = pool.submit(vlm.call, p, [Image.open(CACHE / u["unit_image"])], vlm.UNIT_MODEL,
                                              f"unit:{u['unit_id']}", 4000, 4, 1800, EFFORT)
    pages = sorted({u["page_image"] for u in units})
    for pi in pages:
        if pi in pres and "error" not in pres[pi]:
            continue
        fu[("p", pi)] = pool.submit(vlm.call, PAGE_PROMPT.format(year=info.get("year", "")), [Image.open(CACHE / pi)],
                                    vlm.UNIT_MODEL, f"page_read:{pi}", 6000, 4, 2000, EFFORT)
    if redo and uf.exists():  # keep the earlier readings
        (od / "units.prev.json").write_text(uf.read_text())
    hints = {u["unit_id"]: u["ocr_hint"] for u in units}
    for (k, key), f in fu.items():
        res, rec = f.result()
        res["_cost"] = rec.get("cost"); res["_seconds"] = rec.get("seconds")
        if k == "u":
            res["_hint"] = hints[key]
        (ures if k == "u" else pres)[key] = res
    uf.write_text(json.dumps(ures, indent=0)); pf.write_text(json.dumps(pres, indent=0))
    cost = sum((r.get("_cost") or 0) for r in list(ures.values()) + list(pres.values()))
    print(book, len(ures), "units,", len(pres), "pages, cost so far $%.3f" % cost, flush=True)


if __name__ == "__main__":
    a = sys.argv
    run(a[1], int(a[a.index("--workers") + 1]) if "--workers" in a else 6,
        int(a[a.index("--limit") + 1]) if "--limit" in a else None, "--redo" in a)
