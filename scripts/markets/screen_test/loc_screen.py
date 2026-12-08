"""The queue's current screen on test pages: LoC's ALTO OCR -> prelocate.page_regions (market-like regions, with the
distant-city hint) plus the OCR quality score (scripts/markets/ocr_quality.py, branch claude/ocr-quality).

  python3 -I scripts/markets/screen_test/loc_screen.py ISSUE_DIR [ISSUE_DIR ...] [--code DIR_WITH_SCRIPTS_MARKETS]
     -> ISSUE_DIR/pages/<page_id>/loc.json {"regions", "flag", "flag_local", "ocr_q", "ocr_band", ...}

Page images must have been fetched (pages/_issues.json gives each page's IIIF service, hence its ALTO address).
"""
import argparse, json, os, sys

ap = argparse.ArgumentParser()
ap.add_argument("issues", nargs="+")
ap.add_argument("--code", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
a = ap.parse_args()
sys.path.insert(0, os.path.abspath(a.code))
sys.path.append(os.path.abspath(os.path.join(a.code, "..")))
import prelocate  # noqa: E402

for idir in a.issues:
    P = json.load(open(os.path.join(idir, "params.json")))
    cache = json.load(open(os.path.join(idir, "pages", "_issues.json")))
    pages = next(iter(cache.values()))["pages"]
    for pg in P["pages"]:
        d = os.path.join(idir, "pages", pg["page_id"])
        outp = os.path.join(d, "loc.json")
        if os.path.exists(outp) or not os.path.isdir(d):
            continue
        base = pages[pg["page_seq"] - 1] if pg["page_seq"] <= len(pages) else None
        rec = {"page_id": pg["page_id"], "ocr": False, "regions": [], "flag": False, "flag_local": False}
        if base:
            x = prelocate.fetch("https://tile.loc.gov/storage-services/service/" +
                                base.split("service:")[1].replace(":", "/") + ".xml")
            if x:
                fp = os.path.join(d, "alto.xml")
                open(fp, "wb").write(x)
                summ, regs = prelocate.page_regions(fp, {**pg, "lccn": pg["lccn"]})
                rec.update(summ); rec["regions"] = regs
                rec["flag"] = bool(regs); rec["flag_local"] = any(not r.get("distant_hint") for r in regs)
        json.dump(rec, open(outp, "w"), indent=1)
        print(outp, rec["flag"], rec["flag_local"], rec.get("ocr_band"), flush=True)
