"""Hand-check helper: render one review image per application (page-1 field region, description block,
applicant face crops) and print the extracted values, so a person (or Claude) can mark each field right/wrong.
usage: python3 review_sheet.py OUTROOT SHEETDIR APP_KEY [APP_KEY ...]   (OUTROOT holds <roll>/pages, <roll>/faces)
"""
import csv, os, sys

from PIL import Image, ImageDraw

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
D = os.path.join(ROOT, "data", "passports")
outroot, sheets = sys.argv[1], sys.argv[2]
keys = sys.argv[3:]
os.makedirs(sheets, exist_ok=True)
apps = {r["app_key"]: r for r in csv.DictReader(open(os.path.join(D, "pilot_applications.csv")))}
faces = {}
for r in csv.DictReader(open(os.path.join(D, "pilot_faces.csv"))):
    if r["role"] == "applicant":
        faces.setdefault(r["app_key"], []).append(r)
for k in keys:
    a = apps[k]
    roll = a["roll"]
    pg = lambda u: Image.open(os.path.join(outroot, roll, "pages", u.rsplit("/", 1)[1])) if u else None
    p1 = pg(a["page1_image"])
    w, h = p1.size
    top = p1.crop((0, int(h * .08), w, int(h * .80)))
    top.thumbnail((900, 1400))
    parts = [top]
    if a["desc_image"]:
        d = pg(a["desc_image"])
        dw, dh = d.size
        dd = d.crop((0, 0, dw, int(dh * .32)))
        dd.thumbnail((900, 450))
        parts.append(dd)
    fr = []
    for f in faces.get(k, []):
        im = Image.open(os.path.join(outroot, roll, "faces", f["crop_url"].rsplit("/", 1)[1]))
        im.thumbnail((200, 200)); fr.append(im)
    W = 900 + 210
    H = sum(p.size[1] for p in parts)
    c = Image.new("L", (W, max(H, 220 * max(1, len(fr)))), 255)
    y = 0
    for p in parts:
        c.paste(p.convert("L"), (0, y)); y += p.size[1]
    for i, im in enumerate(fr):
        c.paste(im.convert("L"), (905, i * 210))
    ImageDraw.Draw(c).text((905, max(H, 220) - 30), k, fill=0)
    c.save(os.path.join(sheets, k + ".jpg"), quality=80)
    show = ["form_type", "surname", "given_names", "birth_date", "birth_place", "father_name", "father_birthplace",
            "residence_city", "residence_state", "occupation", "application_date", "age", "stature", "eyes", "hair",
            "complexion", "name_on_desc_page", "n_faces", "flags"]
    print(k, " | ".join(f"{s}={a[s]}" for s in show))
