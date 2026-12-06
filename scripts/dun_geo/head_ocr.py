"""Read Dun Reference Book state running heads by OCR of the top strip only (the full-page LoC OCR misses many).
python3 -I scripts/dun_geo/head_ocr.py OUT.csv STEP ID:N ...   needs tesseract. Appends image,state,raw per sample."""
import csv, os, re, subprocess, sys, time, urllib.request, tempfile
STATES = """ALABAMA ARIZONA ARKANSAS CALIFORNIA COLORADO CONNECTICUT DAKOTA DELAWARE FLORIDA GEORGIA IDAHO ILLINOIS INDIANA
IOWA KANSAS KENTUCKY LOUISIANA MAINE MARYLAND MASSACHUSETTS MICHIGAN MINNESOTA MISSISSIPPI MISSOURI MONTANA NEBRASKA
NEVADA OHIO OREGON PENNSYLVANIA TENNESSEE TEXAS UTAH VERMONT VIRGINIA WASHINGTON WISCONSIN WYOMING ONTARIO QUEBEC
MANITOBA CANADA""".split() + ["NEW YORK", "NEW JERSEY", "NEW HAMPSHIRE", "NEW MEXICO", "NORTH CAROLINA", "SOUTH CAROLINA",
 "RHODE ISLAND", "WEST VIRGINIA", "DISTRICT OF COLUMBIA", "INDIAN TERRITORY", "NOVA SCOTIA", "NEW BRUNSWICK",
 "BRITISH COLUMBIA", "PRINCE EDWARD ISLAND", "NEWFOUNDLAND", "NORTH DAKOTA", "SOUTH DAKOTA", "OKLAHOMA"]
STATES.sort(key=len, reverse=True)
out, step = sys.argv[1], int(sys.argv[2])
done = set()
if os.path.exists(out):
    done = {(r[0], r[1]) for r in csv.reader(open(out))}
fh = open(out, "a", newline="", buffering=1); w = csv.writer(fh)
for spec in sys.argv[3:]:
    vid, n = spec.split(":")
    for i in range(3, int(n) + 1, step):
        if (vid, str(i)) in done:
            continue
        url = f"https://tile.loc.gov/image-services/iiif/service:stb:stbdandb:{vid}:{i:04d}/pct:20,0,60,5/2000,/0/default.jpg"
        raw = ""
        for a in range(3):
            try:
                with tempfile.NamedTemporaryFile(suffix=".jpg") as f:
                    subprocess.run(["curl", "-sfS", "--max-time", "60", "-o", f.name, url], check=True)
                    raw = subprocess.run(["tesseract", f.name, "-", "--psm", "6"], capture_output=True, text=True).stdout
                break
            except Exception:
                time.sleep(5 * (a + 1))
        st = "-"
        for line in [l for l in raw.splitlines() if l.strip()][:2]:  # the running head is the first line of the strip
            t = re.sub(r"\s+", " ", re.sub(r"[^A-Z ]", " ", line.upper()))
            hits = [s for s in STATES if re.search(r"\b" + s + r"\b", t)]
            hits = [h for h in hits if not any(h != o and h in o for o in hits)]
            if not hits:  # OCR slips like "ILLIN OTS", "NOVA SCOTTA": fuzzy match runs of 1-3 words against the names
                import difflib
                words = t.split(); squash = {x.replace(" ", ""): x for x in STATES}
                for k in (3, 2, 1):
                    for j in range(len(words) - k + 1):
                        c = "".join(words[j:j + k])
                        if len(c) >= 5:
                            m = difflib.get_close_matches(c, squash, n=1, cutoff=0.82)
                            if m: hits.append(squash[m[0]])
                    if hits: break
            if hits:
                st = ";".join(sorted(set(hits))); break
        w.writerow([vid, i, st, re.sub(r"\s+", " ", raw).strip()[:80]]); sys.stdout.flush()
        time.sleep(0.8)
    print(vid, "done", flush=True)
