#!/usr/bin/env python3
"""For the annual-edition LoC items (1900-1924), sample every STEP-th image's LoC OCR running head and record the state.
Writes data/dun/state_map/<loc_id>.csv (image,state,method). Resumable: skips items already done.
Running heads look like 'Cum—IOWA' / 'IOWA—Del'; we accept a state name adjacent to a dash in the first lines,
else fall back to the most frequent state name on the page (marked 'count')."""
import csv, json, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path(__file__).resolve().parents[2]; OUT = R / "data/dun/state_map"; OUT.mkdir(parents=True, exist_ok=True)
STEP = int(sys.argv[1]) if len(sys.argv) > 1 else 3
STATES = ["ALABAMA","ALASKA","ARIZONA","ARKANSAS","CALIFORNIA","COLORADO","CONNECTICUT","DELAWARE","DISTRICT OF COLUMBIA","FLORIDA","GEORGIA","HAWAII","IDAHO","ILLINOIS","INDIAN TERRITORY","INDIANA","IOWA","KANSAS","KENTUCKY","LOUISIANA","MAINE","MARYLAND","MASSACHUSETTS","MICHIGAN","MINNESOTA","MISSISSIPPI","MISSOURI","MONTANA","NEBRASKA","NEVADA","NEW HAMPSHIRE","NEW JERSEY","NEW MEXICO","NEW YORK","NORTH CAROLINA","NORTH DAKOTA","OHIO","OKLAHOMA","OREGON","PENNSYLVANIA","PORTO RICO","RHODE ISLAND","SOUTH CAROLINA","SOUTH DAKOTA","TENNESSEE","TEXAS","UTAH","VERMONT","VIRGINIA","WASHINGTON","WEST VIRGINIA","WISCONSIN","WYOMING",
          "ALBERTA","BRITISH COLUMBIA","MANITOBA","NEW BRUNSWICK","NEWFOUNDLAND","NOVA SCOTIA","ONTARIO","PRINCE EDWARD ISLAND","QUEBEC","SASKATCHEWAN","YUKON","CANADA"]
ST = sorted(STATES, key=len, reverse=True)
def get(ident, i):
    u = f"https://tile.loc.gov/text-services/word-coordinates-service?segment=/service/stb/stbdandb/{ident}/{i:04d}.alto.xml&format=alto_xml&full_text=1"
    for a in range(3):
        try:
            return list(json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "newspaper-scans-dun/0.1"}), timeout=60)).values())[0]["full_text"]
        except Exception:
            time.sleep(3 * (a + 1))
    return None
def classify(t):
    if t is None: return "ERR", ""
    head = " ".join(t.split("\n")[:8]).upper().replace("–", "—")
    for s in ST:
        if re.search(r"[—-]\s*" + s + r"\b|\b" + s + r"\s*[—-]", head): return s, "head"
    U = t.upper(); c = {s: len(re.findall(r"\b" + s + r"\b", U)) for s in ST}
    b = max(c, key=c.get)
    return (b, "count") if c[b] >= 3 else ("-", "")
def run(ident, n):
    f = OUT / f"{ident}.csv"
    if f.exists(): return
    idx = list(range(1, n + 1, STEP)) + ([n] if (n - 1) % STEP else [])
    with ThreadPoolExecutor(10) as ex:
        res = list(ex.map(lambda i: (i,) + classify(get(ident, i)), idx))
    with open(f, "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["image", "state", "method"]); w.writerows(res)
    print(ident, n, "done", flush=True)
if __name__ == "__main__":
    items = [l.split(",") for l in open(R / "data/dun/annual_items.txt").read().split() if l]
    for ident, n in items: run(ident, int(n))
