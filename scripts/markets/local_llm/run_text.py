"""Run one text model on the transcription eval set from LoC OCR text only (no images): the OCR-text alternative.

  python3 -I scripts/markets/local_llm/run_text.py MODEL [--url URL] [--set pos,neg] [--limit N] [--par 8]
      [--budget DOLLARS] [--extra JSON] [--tag TAG] [--ids ID,ID]

Same as run_transcribe.py (same rules, same compact TSV reply, same runs/<tag>/<id>.json record) except that each
zoom is given as the OCR text of its box (data/markets/local_llm_eval/ocr_text/<id>.json, built by ocr_text.py)
instead of the image. Default tag: text_<model slug>. Issues without an ocr_text file are skipped.
"""
import argparse, concurrent.futures as cf, csv, json, threading
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import EVAL, ISSUES, RUNS, OPENROUTER, RULES, chat, slug, pz  # noqa: E402

OCR = EVAL / "ocr_text"

TEXT_RULES = RULES.replace(
    "Transcribe the local market prices in one newspaper issue from images that are already fetched.",
    "Transcribe the local market prices in one newspaper issue. You do not see the page: you get the Library of "
    "Congress OCR text of regions of the issue's pages that were already located (each region = one \"image\" below, "
    "given as its text).").replace(
    "- bbox: page fractions (0-1, origin top left) read from the image's edge ticks to about 0.01; it encloses the "
    "heading and every line. Images are labelled with their page box; an overview shows the whole page.",
    "- bbox: page fractions (0-1, origin top left) enclosing the heading and every line. You cannot measure it: "
    "ESTIMATE it from the region's page box given with each text (the text's lines are in reading order, top to "
    "bottom, column by column, so a report in the middle third of a one-column region lies in the middle third of "
    "its box); when unsure use the region box itself.\n"
    "- The text is NOISY OCR of old print: letters and digits are often misread ('S' or '8' for '$', 'c' for 'e', "
    "'a', '®' or '©' for '@', 'l' or 'I' for '1', 'O' for '0', fractions split or lost), words of a table row may be "
    "split over lines, and the edges of a region can hold fragments of neighbouring columns. Correct obvious misspellings "
    "of commodity names, but for prices copy only the digits you can trust: a doubtful digit is ?, and a price you "
    "cannot read is not guessed (legible 0).")


def text_messages(tid):
    zooms = json.load(open(ISSUES / tid / "zooms.json"))
    reg = json.load(open(ISSUES / tid / "regions.json"))
    ocr = json.load(open(OCR / f"{tid}.json"))["zooms"]
    hints = [(r["page_seq"], r["box"]) for r in reg.get("regions") or [] if r.get("distant_hint")]
    parts = [TEXT_RULES + f"\n\nISSUE {tid}\nIMAGES as OCR text (page_seq, page_id, page box of the region):"]
    for k, z in enumerate(zooms, 1):
        h = " (distant hint)" if any(s == z["page_seq"] and pz._inside(b, z["box"]) for s, b in hints) else ""
        t = (ocr.get(str(k)) or {}).get("text") or "(no OCR text for this region)"
        parts.append(f"Text of image {k}: page {z['page_seq']}, {z['page_id']}, box {z['box']}{h}\n<<<\n{t}\n>>>")
    parts.append("Now reply with the lines (P, R, price rows, N) for this issue.")
    return [{"role": "user", "content": "\n\n".join(parts)}]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model"); ap.add_argument("--url", default=OPENROUTER)
    ap.add_argument("--set", default="pos,neg"); ap.add_argument("--limit", type=int)
    ap.add_argument("--par", type=int, default=8); ap.add_argument("--budget", type=float, default=2.0)
    ap.add_argument("--extra", default="{}"); ap.add_argument("--tag"); ap.add_argument("--max-tokens", type=int, default=16000)
    ap.add_argument("--ids"); ap.add_argument("--dry", action="store_true", help="print the first message and stop")
    a = ap.parse_args()
    sets = set(a.set.split(","))
    ids = [r["task_id"] for r in csv.DictReader(open(EVAL / "sample.csv")) if r["set"] in sets]
    if a.ids:
        want = set(a.ids.split(",")); ids = [i for i in ids if i in want]
    ids = [i for i in ids if (ISSUES / i / "zooms.json").exists() and (OCR / f"{i}.json").exists()]
    ids = ids[:a.limit] if a.limit else ids
    if a.dry:
        print(text_messages(ids[0])[0]["content"]); return
    out = RUNS / slug(a.tag or "text_" + slug(a.model))
    out.mkdir(parents=True, exist_ok=True)
    extra = json.loads(a.extra)
    spent = [0.0]; lock = threading.Lock(); stop = [False]
    for f in out.glob("*.json"):
        spent[0] += json.load(open(f)).get("cost") or 0

    def one(tid):
        f = out / f"{tid}.json"
        if f.exists() and json.load(open(f)).get("ok"):
            return tid, "cached"
        with lock:
            if spent[0] > a.budget or stop[0]:
                return tid, "budget" if not stop[0] else "stopped (402)"
        r = chat(a.url, a.model, text_messages(tid), max_tokens=a.max_tokens, extra=extra)
        r.update(model=a.model, id=tid, extra=extra, input="ocr_text")
        with lock:
            spent[0] += r.get("cost") or 0
            if "HTTP 402" in (r.get("error") or ""):
                stop[0] = True
        if "HTTP 402" in (r.get("error") or ""):
            return tid, "OUT OF CREDIT (402): " + r["error"][:200]
        json.dump(r, open(f, "w"), indent=1, ensure_ascii=False)
        return tid, ("ok" if r["ok"] else "FAIL " + (r.get("error") or "")[:150]) + f" {r.get('seconds')}s ${r.get('cost')}"

    with cf.ThreadPoolExecutor(a.par) as ex:
        for tid, msg in ex.map(one, ids):
            print(tid, msg, flush=True)
    print(f"spent ${spent[0]:.3f}")


if __name__ == "__main__":
    main()
