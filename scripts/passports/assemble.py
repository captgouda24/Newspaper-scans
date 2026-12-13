"""Pair half-pages into applications and build the pilot CSVs.

Input: data/passports/rolls/RRRR_halves.jsonl.gz and RRRR_faces.jsonl.gz (written by process_roll.py).
Layout rule (bound volumes filmed as two-page spreads): an application's page 1 is a right-hand page; its back,
the "Description of Applicant" page with the glued photo, is the left page of the next frame; attachments
(affidavits, letters, birth certificates) follow. Short attachments leave the photo below them visible, so the
same photo can appear on several consecutive frames: only the first description page carries the applicant's
faces; later views are flagged duplicate_view.
usage: python3 assemble.py  (writes data/passports/pilot_applications.csv, pilot_faces.csv)
"""
import csv, glob, gzip, json, os, re, sys, unicodedata

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
D = os.path.join(ROOT, "data", "passports")
HF_BASE = "https://huggingface.co/datasets/captgouda24/newspaper-ads-data/resolve/main/passports/pilot"

APP_FIELDS = ["surname", "given_names", "birth_date", "birth_place", "father_name", "father_birthplace",
              "residence_city", "residence_state", "occupation", "application_date", "countries", "purpose", "ship",
              "departure_date"]
DESC_FIELDS = ["age", "stature", "forehead", "eyes", "nose", "mouth", "chin", "hair", "complexion", "face",
               "distinguishing_marks"]


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]", "", s)


def sval(v):
    if v is None or (isinstance(v, str) and v.strip().lower() in ("null", "none", "n/a", "null feet, null inches")):
        return ""
    if isinstance(v, list):
        return "; ".join(str(x) for x in v)
    return str(v)


def surname_in(sur, text):
    a, b = norm(sur), norm(text)
    if not a or not b:
        return None
    if a in b:
        return True
    # fuzzy: share a 4-letter chunk of the surname
    return any(a[i:i + 4] in b for i in range(max(1, len(a) - 3))) if len(a) >= 4 else False


def load(roll):
    src = os.environ.get("PILOT_SRC")  # optional: read live scratch output <src>/<roll>/halves.jsonl
    if src:
        hs = [json.loads(l) for l in open(os.path.join(src, roll, "halves.jsonl"))]
        fs = [json.loads(l) for l in open(os.path.join(src, roll, "faces.jsonl"))]
        return [h for h in hs if "side" in h], fs
    hs = [json.loads(l) for l in gzip.open(os.path.join(D, "rolls", f"{roll}_halves.jsonl.gz"), "rt")]
    fs = [json.loads(l) for l in gzip.open(os.path.join(D, "rolls", f"{roll}_faces.jsonl.gz"), "rt")]
    return [h for h in hs if "side" in h], fs


def load_hash(roll):
    p = os.path.join(D, "rolls", f"{roll}_facehash.json.gz")
    if not os.path.exists(p):
        return {}
    import numpy as np
    out = {}
    for k, v in json.load(gzip.open(p, "rt")).items():
        a = np.array(v, float)
        out[k] = a / (np.linalg.norm(a) + 1e-9)
    return out


DUP_SIM = 0.93  # same glued photo re-filmed on a later frame: ~0.96; distinct people: 99.9th pct 0.89


def assemble(roll):
    hs, fs = load(roll)
    fh = load_hash(roll)
    recent = []  # signatures of the applicant faces of the previous two applications
    order = {"L": 0, "F": 0, "R": 1}
    hs.sort(key=lambda h: (h["frame"], order[h["side"]]))
    faces_by = {}
    for f in fs:
        faces_by.setdefault((f["frame"], f["side"]), []).append(f)
    apps, cur, pre = [], None, 0
    for h in hs:
        v = h.get("vlm") or {}
        pt = v.get("page_type", "error" if "error" in v else None)
        if pt == "application" and v.get("covered") is True:
            pt = "attachment"  # a form page mostly hidden under a smaller bound-in sheet
        if pt == "application" and h["side"] == "L":
            # page 1 is a recto (right-hand page) in these bound volumes; left-page "applications" seen in the
            # hand-check were bleed-through / re-filmed pages or backs of attachments (2-7% of application pages)
            pt = "attachment"
            h["demoted_left_application"] = True
        h["pt"] = pt
        if pt == "application":
            if cur is not None:
                p1 = cur["p1"]["vlm"]
                same = (v.get("certificate_no") and v.get("certificate_no") == p1.get("certificate_no")) or \
                       (norm(v.get("surname")) and norm(v.get("surname")) == norm(p1.get("surname")) and
                        norm(v.get("given_names"))[:3] == norm(p1.get("given_names"))[:3])
                near = h["frame"] - cur["p1"]["frame"] <= 3
                if same and near and not any(x["pt"] == "description" for x in cur["halves"]):
                    cur["halves"].append(h); cur["dup_p1"] += 1
                    continue
                if same and near:
                    # the earlier view was the same page 1 seen under an attachment: re-attach that span to the
                    # previous application and start this one afresh
                    apps.pop()
                    if apps:
                        apps[-1]["halves"] += [cur["p1"]] + cur["halves"]
                        apps[-1]["merged_repeat"] = apps[-1].get("merged_repeat", 0) + 1
                    cur = {"p1": h, "halves": [], "dup_p1": 1}
                    apps.append(cur)
                    continue
            cur = {"p1": h, "halves": [], "dup_p1": 0}
            apps.append(cur)
        elif cur is None:
            pre += 1
        else:
            cur["halves"].append(h)
    rows, facerows = [], []
    for a in apps:
        p1 = a["p1"]
        key = f"{roll}-{p1['frame']:04d}{p1['side']}"
        desc = next((h for h in a["halves"] if h["pt"] == "description"), None)
        prim = None
        flags = []
        if desc is not None and faces_by.get((desc["frame"], desc["side"])):
            prim = desc
        else:
            # photo elsewhere in the span (e.g. glued on page 1, or description page misclassified)
            for h in [p1] + a["halves"]:
                if faces_by.get((h["frame"], h["side"])):
                    prim = h; flags.append("photo_not_on_description_page"); break
        if desc is None:
            flags.append("no_description_page")
        pf = faces_by.get((prim["frame"], prim["side"]), []) if prim else []
        dup = set()
        for f in pf:
            sig = fh.get(f["crop"])
            if sig is not None and any(float(sig @ r) > DUP_SIM for r in recent):
                dup.add(f["crop"])
        if dup:
            flags.append("dropped_photo_of_previous_application")
            pf = [f for f in pf if f["crop"] not in dup]
        recent = (recent + [fh[f["crop"]] for f in pf if f["crop"] in fh])[-6:]
        dv = (desc or {}).get("vlm") or {}
        pv = p1.get("vlm") or {}
        if len(pf) > 1:
            flags.append("multi_face")
        if a["dup_p1"]:
            flags.append("page1_seen_twice")
        name_match = surname_in(pv.get("surname"), dv.get("name_on_page")) if dv else None
        confs = [c for c in (pv.get("confidence"), dv.get("confidence")) if isinstance(c, (int, float))]
        span = [p1] + a["halves"]
        row = {"app_key": key, "roll": roll, "first_frame": p1["frame"], "first_side": p1["side"],
               "last_frame": span[-1]["frame"], "n_halves": len(span),
               "desc_frame": desc["frame"] if desc else "", "desc_side": desc["side"] if desc else "",
               "photo_frame": prim["frame"] if prim else "", "photo_side": prim["side"] if prim else "",
               "certificate_no": sval(pv.get("certificate_no")), "form_type": sval(pv.get("form_type"))}
        for k in APP_FIELDS:
            row[k] = sval(pv.get(k))
        rel = sval(pv.get("relative_type")).lower()
        if not rel:
            rel = "husband?" if row["form_type"] == "derivative" else ""
        row["relative_type"] = rel  # father_name/father_birthplace hold the husband when this is "husband"
        for k in DESC_FIELDS:
            row[k] = sval(dv.get(k))
        row.update({"name_on_desc_page": sval(dv.get("name_on_page")),
                    "desc_name_matches": "" if name_match is None else int(name_match),
                    "vlm_photo_people": sval(dv.get("photo_people")), "n_faces": len(pf),
                    "n_attachment_pages": sum(1 for h in a["halves"] if h["pt"] == "attachment"),
                    "method": "vlm:" + str((p1.get("usage") or {}).get("model", "")),
                    "confidence": min(confs) if confs else "", "flags": ";".join(flags),
                    "page1_image": f"{HF_BASE}/roll_{roll}/pages/{p1['page']}",
                    "desc_image": f"{HF_BASE}/roll_{roll}/pages/{desc['page']}" if desc else ""})
        rows.append(row)
        for h in span:
            for f in faces_by.get((h["frame"], h["side"]), []):
                role = "applicant" if (h is prim and f["crop"] not in dup) else (
                    "previous_applicant_photo" if f["crop"] in dup else "duplicate_view_or_other")
                fl = ["rescued_lowres"] if f.get("rescued_lowres") else []
                if role == "applicant" and len(pf) > 1:
                    fl.append("multi_face")
                if role == "applicant" and "photo_not_on_description_page" in flags:
                    fl.append("photo_not_on_description_page")
                facerows.append({"app_key": key, "roll": roll, "frame": f["frame"], "side": f["side"],
                                 "face_idx": f["face_idx"], "role": role, "x1": f["bbox"][0], "y1": f["bbox"][1],
                                 "x2": f["bbox"][2], "y2": f["bbox"][3], "face_px": f["face_px"],
                                 "det_score": f["det_score"], "crop_url": f"{HF_BASE}/roll_{roll}/faces/{f['crop']}",
                                 "flags": ";".join(fl)})
    stats = {"roll": roll, "halves": len(hs), "pre_first_app_halves": pre, "applications": len(rows),
             "demoted_left_page_applications": sum(1 for h in hs if h.get("demoted_left_application")),
             "page_types": {}}
    for h in hs:
        stats["page_types"][h["pt"]] = stats["page_types"].get(h["pt"], 0) + 1
    return rows, facerows, stats


if __name__ == "__main__":
    rolls = sys.argv[1:] or sorted({os.path.basename(p).split("_")[0]
                                    for p in glob.glob(os.path.join(D, "rolls", "*_halves.jsonl.gz"))})
    allr, allf, st = [], [], []
    for r in rolls:
        a, f, s = assemble(r)
        allr += a; allf += f; st.append(s)
        print(json.dumps(s))
    for name, data in (("pilot_applications.csv", allr), ("pilot_faces.csv", allf)):
        with open(os.path.join(D, name), "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(data[0].keys()))
            w.writeheader(); w.writerows(data)
    json.dump(st, open(os.path.join(D, "pilot_roll_stats.json"), "w"), indent=1)
