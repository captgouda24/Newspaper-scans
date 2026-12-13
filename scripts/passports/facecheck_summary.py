"""Summarise the face-to-applicant hand check (data/passports/facecheck_notes.csv) by roll.
Verdicts: yes / yes_multi* / yes_after_rescue* / yes_uncertain* count as correct; wrong* = crop is not the
applicant; missed_face / no_face* / photo_black = no applicant face extracted; doubtful* = probably wrong."""
import collections, csv, os

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "passports")
rows = list(csv.DictReader(open(os.path.join(D, "facecheck_notes.csv"))))


def cat(v):
    if v.startswith("yes"):
        return "correct"
    if v.startswith("wrong"):
        return "wrong_person"
    if v.startswith("doubtful"):
        return "doubtful"
    return "no_face"


by = collections.defaultdict(collections.Counter)
for r in rows:
    roll = r["app_key"].split("-")[0]
    by[roll][cat(r["verdict"])] += 1
    by["all"][cat(r["verdict"])] += 1
    if "multi" in r["verdict"]:
        by[roll]["multi"] += 1; by["all"]["multi"] += 1
print("| roll | checked | correct | wrong person | doubtful | no face extracted | multi-person photos |")
print("|---|---|---|---|---|---|---|")
for k in sorted(by, key=lambda x: (x == "all", x)):
    c = by[k]; n = sum(c[x] for x in ("correct", "wrong_person", "doubtful", "no_face"))
    print(f"| {k} | {n} | {c['correct']} ({100*c['correct']/n:.0f}%) | {c['wrong_person']} | {c['doubtful']} | {c['no_face']} | {c['multi']} |")
