#!/usr/bin/env python3
"""Stage 8: assemble data/yearbooks/pilot/pages.csv and faces.csv from the stage outputs.

Name decision per face (unit read = transcription of the unit image; page read = independent reading of the whole
page with numbered faces):
  unit says match ok, both readings agree (similarity >= 0.85)      -> unit name, final_conf high
  unit says match ok, no page reading for the face                  -> unit name, medium
  unit says match ok, readings disagree                             -> unit name, low (flag)
  unit missing / wrong_unit / unsure / no_text, page reading exists -> page name (other fields empty), medium if the
                                                                       page read says high confidence, else low
  neither                                                           -> no name
"""
import csv, difflib, json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import CACHE, DATA

HF_BASE = "yearbooks/pilot/crops"


def clean_name(s):
    """drop a printed form label ("NAME—", "Name:") in front of the name"""
    return re.sub(r"^\s*name\s*[\u2014\u2013:\-.]+\s*", "", s or "", flags=re.I).strip() or None


def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z ]", "", (s or "").upper().replace(".", " "))).strip()


def similar(a, b):
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    r = difflib.SequenceMatcher(None, a, b).ratio()
    # page reads sometimes drop middle names: compare first + last token too
    ta, tb = a.split(), b.split()
    if len(ta) >= 2 and len(tb) >= 2 and ta[-1] == tb[-1] and ta[0][0] == tb[0][0]:
        r = max(r, 0.9)
    return r


def later_class(heading, book_year):
    """a section heading naming a graduating class later than the book's (e.g. "JUNE 1938" in a 1937 book) marks an
    underclass grid; a January class of the next year may still be this book's mid-year seniors"""
    try:
        y0 = int(book_year)
    except (TypeError, ValueError):
        return False
    for m in re.finditer(r"\b(19[1-5]\d)\b", heading or ""):
        y = int(m.group(1))
        if y > y0 + 1 or (y == y0 + 1 and "JAN" not in heading.upper()):
            return True
    return False


def main():
    books = list(csv.DictReader(open(DATA / "pilot_books.csv")))
    prow, frow = [], []
    for b in books:
        i = b["id"]
        sp = CACHE / "struct" / i / "pages.json"
        if not sp.exists():
            continue
        pages = json.loads(sp.read_text())
        pn = json.loads((CACHE / "pagenum" / f"{i}.json").read_text()) if (CACHE / "pagenum" / f"{i}.json").exists() else {}
        uj = CACHE / "units" / i / "units.json"
        U = json.loads(uj.read_text()) if uj.exists() else {"units": [], "pages": []}
        tu = CACHE / "trans" / i / "units.json"; tp = CACHE / "trans" / i / "pages.json"
        TU = json.loads(tu.read_text()) if tu.exists() else {}
        TP = json.loads(tp.read_text()) if tp.exists() else {}
        nunits = {}
        for u in U["units"]:
            nunits[u["leaf"]] = nunits.get(u["leaf"], 0) + 1
        q = next((r for r in csv.DictReader(open(DATA / "ocr_quality.csv")) if r["book_id"] == i), {})
        for p in pages:
            v = p.get("vlm") or {}
            n = pn.get(str(p["leaf"]), {})
            prow.append({"book_id": i, "leaf": p["leaf"], "printed_page": n.get("printed_page"),
                         "page_source": n.get("page_source"), "ia_page_number": n.get("ia"),
                         "vlm_printed_page": v.get("printed_page_number"), "rule_type": p["rule_type"],
                         "page_type": v.get("page_type"), "senior_layout": v.get("senior_layout"),
                         "vlm_n_portraits": v.get("n_individual_portraits"), "section_heading": v.get("section_heading"),
                         "n_faces_detected": p.get("n_faces"), "n_words": p.get("n_words"), "n_units": nunits.get(p["leaf"], 0),
                         "ocr_engine": q.get("engine"), "width": p.get("w"), "height": p.get("h")})
        heads = {p["leaf"]: (p.get("vlm") or {}).get("section_heading") for p in pages}
        for u in U["units"]:
            t = TU.get(u["unit_id"]) or {}
            pr = next((f for f in (TP.get(u["page_image"]) or {}).get("faces", []) if f.get("n") == u["face_number"]), {})
            pname = clean_name(pr.get("name"))
            uname = clean_name(t.get("name_as_printed")) if "error" not in t else None
            umatch = t.get("match") if t else None
            sim = similar(uname, pname)
            if uname and umatch == "ok":
                name, src = uname, "unit"
                conf = "high" if pname and sim >= 0.85 else ("medium" if not pname else "low")
                fields = t
            elif pname:
                name, src = pname, "page_read"
                conf = "medium" if pr.get("confidence") == "high" else "low"
                fields = {}
            else:
                name, src, conf, fields = None, None, None, {}
            n = pn.get(str(u["leaf"]), {})
            j = lambda x: "; ".join(x) if isinstance(x, list) else (x or "")
            frow.append({
                "yearbook_id": i, "school": b["school"], "town": b["town"], "state": b["state"], "year": b["year"],
                "page_leaf": u["leaf"], "printed_page": n.get("printed_page"), "face_number": u["face_number"],
                "bbox_x0": u["face_bbox"][0], "bbox_y0": u["face_bbox"][1], "bbox_x1": u["face_bbox"][2],
                "bbox_y1": u["face_bbox"][3], "face_score": u["face_score"],
                "student_name": name, "surname": fields.get("surname"), "given_names": fields.get("given_names"),
                "nicknames": j(fields.get("nicknames")), "activities": j(fields.get("activities")),
                "quote": fields.get("quote"), "plans": fields.get("plans"), "course": fields.get("course"),
                "other_text": j(fields.get("other_text")), "person_kind": fields.get("person_kind"),
                "page_heading": heads.get(u["leaf"]), "later_class_heading": later_class(heads.get(u["leaf"]), b["year"]),
                "sex_guess": fields.get("sex") if fields else None, "sex_basis": fields.get("sex_basis"),
                "layout_type": u["layout"], "unit_id": u["unit_id"], "unit_kind": u["unit_kind"],
                "pipeline_link": u["match_conf"], "link_residual": u["residual"],
                "unit_read_match": umatch, "unit_read_name": uname, "page_read_name": pname,
                "name_similarity": round(sim, 2), "name_source": src, "match_confidence": conf,
                "crop_path_hf": f"{HF_BASE}/{i}.tar::{i}/face/{u['unit_id']}.jpg",
                "unit_image_hf": f"{HF_BASE}/{i}.tar::{i}/unit/{u['unit_id']}.jpg"})
    for name, rows in (("pages.csv", prow), ("faces.csv", frow)):
        with open(DATA / name, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
        print(name, len(rows))


if __name__ == "__main__":
    main()
