"""Hand-check helpers (images are viewed by a person or by Claude).

fields KEYS...  : one image per application: page-1 field region + description block; prints extracted values.
faces  KEYS...  : grids of 12 applications: description page with the applicant face boxes drawn, the crops,
                  and the page-1 name / sex cue / age, to judge whether each crop is the applicant.
usage: python3 review_sheet.py OUTROOT SHEETDIR fields|faces KEY [KEY ...]
"""
import csv, os, sys

from PIL import Image, ImageDraw

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
D = os.path.join(ROOT, "data", "passports")
outroot, sheets, mode = sys.argv[1], sys.argv[2], sys.argv[3]
keys = sys.argv[4:]
os.makedirs(sheets, exist_ok=True)
apps = {r["app_key"]: r for r in csv.DictReader(open(os.path.join(D, "pilot_applications.csv")))}
faces = {}
for r in csv.DictReader(open(os.path.join(D, "pilot_faces.csv"))):
    if r["role"] == "applicant":
        faces.setdefault(r["app_key"], []).append(r)


def page(a, col):
    u = a[col]
    return Image.open(os.path.join(outroot, a["roll"], "pages", u.rsplit("/", 1)[1])).convert("L") if u else None


SHOW = ["form_type", "surname", "given_names", "birth_date", "birth_place", "father_name", "father_birthplace",
        "residence_city", "residence_state", "occupation", "application_date", "age", "stature", "eyes", "hair",
        "complexion", "n_faces", "flags"]
if mode == "fields":
    for k in keys:
        a = apps[k]
        p1 = page(a, "page1_image")
        w, h = p1.size
        top = p1.crop((0, int(h * .10), w, int(h * .72)))
        top.thumbnail((760, 1200))
        parts = [top]
        d = page(a, "desc_image")
        if d is not None:
            dd = d.crop((0, int(d.size[1] * .05), d.size[0], int(d.size[1] * .40)))
            dd.thumbnail((760, 420))
            parts.append(dd)
        c = Image.new("L", (760, sum(p.size[1] for p in parts)), 255)
        y = 0
        for p in parts:
            c.paste(p, (0, y)); y += p.size[1]
        c.save(os.path.join(sheets, "F_" + k + ".jpg"), quality=80)
        print(k, " | ".join(f"{s}={a[s]}" for s in SHOW))
else:
    for g in range(0, len(keys), 12):
        grp = keys[g:g + 12]
        CW, CH = 420, 330
        c = Image.new("L", (CW * 4, CH * 3), 255)
        dr = ImageDraw.Draw(c)
        for i, k in enumerate(grp):
            a = apps[k]
            x0, y0 = (i % 4) * CW, (i // 4) * CH
            fs = faces.get(k, [])
            if fs:
                ph = Image.open(os.path.join(outroot, a["roll"], "pages",
                                             f"M1490-{int(a['roll']):04d}-{int(a['photo_frame']):04d}_{a['photo_side']}.jpg")).convert("L")
                ph.thumbnail((200, 310))
                c.paste(ph, (x0, y0))
                for j, f in enumerate(fs[:3]):
                    im = Image.open(os.path.join(outroot, a["roll"], "faces", f["crop_url"].rsplit("/", 1)[1]))
                    im.thumbnail((105, 105))
                    c.paste(im.convert("L"), (x0 + 205 + (j % 2) * 107, y0 + (j // 2) * 107))
            dr.rectangle((x0, y0, x0 + CW - 1, y0 + CH - 1), outline=0)
            dr.text((x0 + 205, y0 + 220), f"#{i+1} {k}", fill=0)
            dr.text((x0 + 205, y0 + 235), f"{a['given_names'][:16]} {a['surname'][:14]}", fill=0)
            dr.text((x0 + 205, y0 + 250), f"age {a['age'][:8]} form {a['form_type']}", fill=0)
            dr.text((x0 + 205, y0 + 265), f"faces {a['n_faces']} vlm {a['vlm_photo_people']}", fill=0)
        c.save(os.path.join(sheets, f"G_{grp[0]}.jpg"), quality=80)
        print("grid", grp[0], grp)
