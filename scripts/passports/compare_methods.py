"""Score VLM vs tesseract+regex against the hand-check labels.

data/passports/handcheck.csv: one row per (app_key, field) with
  vlm_ok   1 = VLM value correct, 0 = wrong, na = field blank/absent on the form (excluded)
  truth    the correct value when vlm_ok = 0 (else empty: the VLM value is the truth)
(Generated from handcheck_notes.txt, which lists only the wrong and n/a fields per checked application.)
Field correctness is judged leniently on substance (spelling variants of a handwritten name that a census search
would still match count as correct; a wrong/missing day in a date counts as wrong).
Tesseract values (from the halves that were OCR'd) are compared to the truth by normalized string similarity >= 0.8.
usage: python3 compare_methods.py  -> prints tables, writes data/passports/method_comparison.csv
"""
import csv, gzip, json, os, re, sys
from difflib import SequenceMatcher

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tess_parse  # noqa: E402
from assemble import norm  # noqa: E402

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "passports")
apps = {r["app_key"]: r for r in csv.DictReader(open(os.path.join(D, "pilot_applications.csv")))}
CHECK_FIELDS = ["form_type", "surname", "given_names", "birth_date", "birth_place", "father_name", "father_birthplace",
                "residence_city", "residence_state", "occupation", "age", "stature", "eyes", "hair", "complexion"]
labels = []  # from handcheck_notes.txt: "app_key | field=truth;... (wrong) | na fields"
for line in open(os.path.join(D, "handcheck_notes.txt")):
    if line.startswith("#") or "|" not in line:
        continue
    key, wrong, na = (x.strip() for x in line.split("|"))
    wrong = dict(w.split("=", 1) for w in wrong.split(";") if w.strip())
    na = {x.strip() for x in na.split(";") if x.strip()}
    for f in CHECK_FIELDS:
        if f in na:
            labels.append({"app_key": key, "field": f, "vlm_ok": "na", "truth": ""})
        elif f in wrong:
            labels.append({"app_key": key, "field": f, "vlm_ok": "0", "truth": wrong[f]})
        else:
            labels.append({"app_key": key, "field": f, "vlm_ok": "1", "truth": ""})
with open(os.path.join(D, "handcheck.csv"), "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["app_key", "field", "vlm_ok", "truth"])
    w.writeheader(); w.writerows(labels)

tess = {}
for roll in {r["roll"] for r in apps.values()}:
    for l in gzip.open(os.path.join(D, "rolls", f"{roll}_halves.jsonl.gz"), "rt"):
        h = json.loads(l)
        if "tess_text" in h:
            tess[(roll, h["frame"], h["side"])] = h["tess_text"]


def tess_fields(a):
    out = {}
    t1 = tess.get((a["roll"], int(a["first_frame"]), a["first_side"]))
    if t1 is None:
        return None
    out.update(tess_parse.parse_application(t1))
    if a["desc_frame"]:
        t2 = tess.get((a["roll"], int(a["desc_frame"]), a["desc_side"]))
        if t2:
            out.update({k: v for k, v in tess_parse.parse_description(t2).items() if k != "page_type"})
    return out


def sim(a, b):
    a, b = norm(a), norm(b)
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


rows = []
for lab in labels:
    a = apps.get(lab["app_key"])
    if a is None or lab["vlm_ok"] == "na":
        continue
    f = lab["field"]
    truth = lab["truth"] if lab["vlm_ok"] == "0" else a.get(f, "")
    tf = tess_fields(a)
    r = {"app_key": lab["app_key"], "roll": a["roll"], "form_type": a["form_type"], "field": f,
         "vlm_ok": int(lab["vlm_ok"])}
    if tf is not None:
        if f == "form_type":
            r["tess_ok"] = int((tf.get(f) or "") == (truth or ""))
        else:
            r["tess_ok"] = int(sim(tf.get(f), truth) >= 0.8)
    rows.append(r)
with open(os.path.join(D, "method_comparison.csv"), "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["app_key", "roll", "form_type", "field", "vlm_ok", "tess_ok"])
    w.writeheader(); w.writerows(rows)


def table(keyf):
    agg = {}
    for r in rows:
        k = keyf(r)
        s = agg.setdefault(k, [0, 0, 0, 0])
        s[0] += r["vlm_ok"]; s[1] += 1
        if "tess_ok" in r:
            s[2] += r["tess_ok"]; s[3] += 1
    for k in sorted(agg):
        s = agg[k]
        print(f"| {k} | {s[1]} | {100*s[0]/s[1]:.0f}% | " + (f"{s[3]} | {100*s[2]/s[3]:.0f}% |" if s[3] else "0 | - |"))


print("| field | n (VLM) | VLM correct | n (tess) | tesseract correct |")
table(lambda r: r["field"])
print("\n| roll | n | VLM | n tess | tess |")
table(lambda r: r["roll"])
print("\n| form | n | VLM | n tess | tess |")
table(lambda r: r["form_type"] or "?")
