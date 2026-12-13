#!/usr/bin/env python3
"""Map image ranges to states for one LoC Reference Book edition by sampling LoC OCR running heads.
Usage: python3 04_state_ranges.py jan1910v167p1 642 [step]
Writes data/dun/state_ranges_<id>.csv (image, detected state)."""
import sys, json, re, time, urllib.request, csv
from pathlib import Path
STATES = ["ALABAMA","ALASKA","ARIZONA","ARKANSAS","CALIFORNIA","COLORADO","CONNECTICUT","DELAWARE","DISTRICT OF COLUMBIA","FLORIDA","GEORGIA","IDAHO","ILLINOIS","INDIANA","INDIAN TERRITORY","IOWA","KANSAS","KENTUCKY","LOUISIANA","MAINE","MARYLAND","MASSACHUSETTS","MICHIGAN","MINNESOTA","MISSISSIPPI","MISSOURI","MONTANA","NEBRASKA","NEVADA","NEW HAMPSHIRE","NEW JERSEY","NEW MEXICO","NEW YORK","NORTH CAROLINA","NORTH DAKOTA","OHIO","OKLAHOMA","OREGON","PENNSYLVANIA","RHODE ISLAND","SOUTH CAROLINA","SOUTH DAKOTA","TENNESSEE","TEXAS","UTAH","VERMONT","VIRGINIA","WASHINGTON","WEST VIRGINIA","WISCONSIN","WYOMING","HAWAII","PORTO RICO","CANADA","ONTARIO","QUEBEC","NOVA SCOTIA","NEW BRUNSWICK","MANITOBA","BRITISH COLUMBIA"]
ident, n = sys.argv[1], int(sys.argv[2]); step = int(sys.argv[3]) if len(sys.argv) > 3 else 10
out = Path(__file__).resolve().parents[2] / f"data/dun/state_ranges_{ident}.csv"
rows = []
for i in list(range(1, n + 1, step)) + [n]:
    url = f"https://tile.loc.gov/text-services/word-coordinates-service?segment=/service/stb/stbdandb/{ident}/{i:04d}.alto.xml&format=alto_xml&full_text=1"
    try:
        t = list(json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "research-dun-survey/0.1"}), timeout=60)).values())[0]["full_text"]
    except Exception as e:
        rows.append((i, "ERR", "")); continue
    head = " ".join(t.split("\n")[:6]).upper()
    # longest state name appearing in the first lines (running head) wins; fall back to whole-page counts
    hit = sorted([s for s in STATES if re.search(r"\b" + s + r"\b", head)], key=len, reverse=True)
    if not hit:
        cnt = {s: len(re.findall(r"\b" + s + r"\b", t.upper())) for s in STATES}
        best = max(cnt, key=cnt.get); hit = [best + "?"] if cnt[best] else ["-"]
    rows.append((i, hit[0], head[:60].replace(",", " ")))
    time.sleep(0.4)
with open(out, "w", newline="") as f:
    csv.writer(f).writerows([("image", "state", "head")] + rows)
for r in rows: print(r[0], r[1])
