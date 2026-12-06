"""Which states does each Dun Reference Book volume cover, and with how many pages? Samples LoC OCR running heads.
python3 -I scripts/dun_geo/state_coverage.py OUT.csv STEP ID:N [ID:N ...]
ID is the LoC stbdandb resource id (e.g. 00273109493 or jan1910v167p1), N the image count. Writes image, state per sample."""
import csv, json, re, sys, time, urllib.request
STATES = ["ALABAMA","ALASKA","ARIZONA","ARKANSAS","CALIFORNIA","COLORADO","CONNECTICUT","DAKOTA","DELAWARE","DISTRICT OF COLUMBIA","FLORIDA","GEORGIA","IDAHO","ILLINOIS","INDIANA","INDIAN TERRITORY","IOWA","KANSAS","KENTUCKY","LOUISIANA","MAINE","MARYLAND","MASSACHUSETTS","MICHIGAN","MINNESOTA","MISSISSIPPI","MISSOURI","MONTANA","NEBRASKA","NEVADA","NEW HAMPSHIRE","NEW JERSEY","NEW MEXICO","NEW YORK","NORTH CAROLINA","NORTH DAKOTA","OHIO","OKLAHOMA","OREGON","PENNSYLVANIA","RHODE ISLAND","SOUTH CAROLINA","SOUTH DAKOTA","TENNESSEE","TEXAS","UTAH","VERMONT","VIRGINIA","WASHINGTON","WEST VIRGINIA","WISCONSIN","WYOMING","CANADA","ONTARIO","QUEBEC","NOVA SCOTIA","NEW BRUNSWICK","MANITOBA","BRITISH COLUMBIA","CANADA WEST","CANADA EAST"]
out, step, vols = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
w = csv.writer(open(out, "w", newline="")); w.writerow(["volume", "image", "state", "how"])
for v in vols:
    ident, n = v.split(":"); n = int(n)
    for i in range(3, n + 1, step):
        url = f"https://tile.loc.gov/text-services/word-coordinates-service?segment=/service/stb/stbdandb/{ident}/{i:04d}.alto.xml&format=alto_xml&full_text=1"
        st, how = "ERR", ""
        for k in range(3):
            try:
                t = list(json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "research-dun-survey/0.1"}), timeout=60)).values())[0]["full_text"]
                head = " ".join(t.split("\n")[:6]).upper()
                hit = sorted([s for s in STATES if re.search(r"\b" + s + r"\b", head)], key=len, reverse=True)
                if hit: st, how = hit[0], "head"
                else:
                    cnt = {s: len(re.findall(r"\b" + s + r"\b", t.upper())) for s in STATES}
                    b = max(cnt, key=cnt.get); st, how = (b, "body") if cnt[b] >= 2 else ("-", "")
                break
            except Exception:
                time.sleep(3 * (k + 1))
        w.writerow([ident, i, st, how]); time.sleep(0.4)
    print(ident, "done", flush=True)
