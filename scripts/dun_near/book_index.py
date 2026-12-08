#!/usr/bin/env python3
"""Town-heading index of a whole Dun Reference Book volume from the LoC OCR alone (no image requests, no model).

Reads the compact OCR copies written by fetch_alto_lines.py, finds column edges from the word boxes
(town_index.compact_geometry), town and city headings (town_index.headings), the state of every printed page from its
running head ("IOWA.", "Cum—IOWA", "NEW ORLEANS, La."), and checks alphabetical order of the headings within each
state (town_index.check_order, run separately for each state's stretch of pages, since every state starts again at A).
Every heading also gets `n_lines`: the OCR text lines (column pieces) from it to the next heading in reading order,
a rough count of the firm lines listed under the town, and `last_image`, the image where its listing ends.

  python3 scripts/dun_near/book_index.py VOL LINES_DIR OUT_DIR [--first N --last M]
Writes OUT_DIR/<vol>_headings.csv.gz and OUT_DIR/<vol>_pages.csv (one row per printed page: state, headings, lines).
"""
import argparse, csv, difflib, gzip, json, os, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dun_geo"))
import town_index as T  # noqa: E402

STATES = """ALABAMA ARIZONA ARKANSAS CALIFORNIA COLORADO CONNECTICUT DAKOTA DELAWARE FLORIDA GEORGIA IDAHO ILLINOIS INDIANA
IOWA KANSAS KENTUCKY LOUISIANA MAINE MARYLAND MASSACHUSETTS MICHIGAN MINNESOTA MISSISSIPPI MISSOURI MONTANA NEBRASKA
NEVADA OHIO OREGON PENNSYLVANIA TENNESSEE TEXAS UTAH VERMONT VIRGINIA WASHINGTON WISCONSIN WYOMING ONTARIO QUEBEC
MANITOBA OKLAHOMA ALASKA HAWAII""".split() + ["NEW YORK", "NEW JERSEY", "NEW HAMPSHIRE", "NEW MEXICO",
 "NORTH CAROLINA", "SOUTH CAROLINA", "RHODE ISLAND", "WEST VIRGINIA", "DISTRICT OF COLUMBIA", "INDIAN TERRITORY",
 "NOVA SCOTIA", "NEW BRUNSWICK", "BRITISH COLUMBIA", "PRINCE EDWARD ISLAND", "NEWFOUNDLAND", "NORTH DAKOTA",
 "SOUTH DAKOTA", "CANADA WEST", "CANADA EAST", "ALBERTA", "SASKATCHEWAN"]
STATES.sort(key=len, reverse=True)
# big-city running heads name the city and abbreviate the state: "NEW ORLEANS, La.", "CHICAGO, ILL."
ABBR = {"ALA": "ALABAMA", "ARK": "ARKANSAS", "CAL": "CALIFORNIA", "COLO": "COLORADO", "CONN": "CONNECTICUT",
        "DEL": "DELAWARE", "FLA": "FLORIDA", "GA": "GEORGIA", "ILL": "ILLINOIS", "IND": "INDIANA", "KAN": "KANSAS",
        "KANS": "KANSAS", "KY": "KENTUCKY", "LA": "LOUISIANA", "ME": "MAINE", "MD": "MARYLAND", "MASS": "MASSACHUSETTS",
        "MICH": "MICHIGAN", "MINN": "MINNESOTA", "MISS": "MISSISSIPPI", "MO": "MISSOURI", "NEB": "NEBRASKA",
        "NEBR": "NEBRASKA", "NY": "NEW YORK", "NJ": "NEW JERSEY", "NH": "NEW HAMPSHIRE", "NC": "NORTH CAROLINA",
        "SC": "SOUTH CAROLINA", "PA": "PENNSYLVANIA", "PENN": "PENNSYLVANIA", "RI": "RHODE ISLAND", "TENN": "TENNESSEE",
        "TEX": "TEXAS", "VT": "VERMONT", "VA": "VIRGINIA", "WIS": "WISCONSIN", "WASH": "WASHINGTON", "OREG": "OREGON",
        "OR": "OREGON", "DC": "DISTRICT OF COLUMBIA", "WVA": "WEST VIRGINIA", "ONT": "ONTARIO", "QUE": "QUEBEC",
        "OHIO": "OHIO", "IOWA": "IOWA", "UTAH": "UTAH"}
SQUASH = {s.replace(" ", ""): s for s in STATES}


def head_state(text):
    t = re.sub(r"\s+", " ", re.sub(r"[^A-Z, ]", " ", text.upper())).strip()
    hits = [s for s in STATES if re.search(r"\b" + s + r"\b", t)]
    hits = [h for h in hits if not any(h != o and h in o for o in hits)]
    if hits:
        return hits[0]
    m = re.search(r"[A-Z]{3,}[A-Z ]*,\s*([A-Z]{2,5})\b", re.sub(r"\.", "", text.upper()))
    if m and m.group(1) in ABBR:
        return ABBR[m.group(1)]
    words = t.replace(",", " ").split()
    for k in (3, 2, 1):
        for j in range(len(words) - k + 1):
            c = "".join(words[j:j + k])
            if len(c) >= 5:
                mm = difflib.get_close_matches(c, SQUASH, n=1, cutoff=0.84)
                if mm:
                    return SQUASH[mm[0]]
    return ""


def page_state(d, geo):
    """State named in each printed page's running head (top 6% of the image)."""
    # The running head is the top text row of each printed page. On the 1900-24 microfilm it sits lower than on the
    # book scans (film border above it: e.g. y=489 of 7232), so look in the top 12% and keep, per side, only lines
    # within ~3 text-line heights of that side's first text line.
    out, cand = {}, {}
    for x, y, w, h, ws in d["lines"]:
        t = " ".join(c[4] for c in ws).strip()
        if y > 0.12 * d["H"] or not t:
            continue
        side, _ = T.locate(x + w / 2, geo)
        cand.setdefault(side, []).append((y, h, t))
    for side, ls in cand.items():
        y0 = min(l[0] for l in ls); lh = sorted(l[1] for l in ls)[len(ls) // 2] or 30
        for y, h, t in sorted(ls):
            if y > y0 + 3.5 * lh:
                break
            st = head_state(t)
            if st:
                out[side] = st; break
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("vol"); ap.add_argument("lines"); ap.add_argument("out")
    ap.add_argument("--first", type=int, default=1); ap.add_argument("--last", type=int, default=99999)
    a = ap.parse_args()
    src = Path(a.lines) / a.vol
    imgs = sorted(int(f.name[:4]) for f in src.glob("*.json.gz"))
    imgs = [i for i in imgs if a.first <= i <= a.last]
    heads, pages, parts_all = [], [], []
    for img in imgs:
        d = json.load(gzip.open(src / f"{img:04d}.json.gz"))
        geo = T.compact_geometry(d)
        if not geo:
            pages.append(dict(image=img, side="", state="", state_src="", n_headings=0, n_lines=0, ncol=0)); continue
        lines, whole, rules, W, H = T.compact_lines(d, geo)
        lines = [l for l in lines if l["y"] > 0.06 * H]        # drop running heads from the listing
        whole = [l for l in whole if l["y"] > 0.06 * H]
        hs = T.headings(lines, whole, rules, geo)
        st = page_state(d, geo)
        for side in geo:
            cuts = sorted(h["y"] for h in hs if h["side"] == side and h["kind"] in ("wide", "rule"))
            for l in lines:
                if l["side"] == side:
                    l["band"] = sum(1 for c in cuts if c <= l["y"])
                    parts_all.append((img, side, l["band"], l["col"], l["y"]))
            n_l = sum(1 for l in lines if l["side"] == side)
            pages.append(dict(image=img, side=side, state=st.get(side, ""), state_src="head" if side in st else "",
                              n_headings=sum(1 for h in hs if h["side"] == side and h["kind"] in ("town", "wide")),
                              n_lines=n_l, ncol=len(geo[side]) - 1))
        for h in hs:
            h["image"] = img
            heads.append(h)
    # fill page states: a page with no readable head takes the state of its neighbours when they agree,
    # otherwise the state before it (a state's first page always has its name in large type)
    seq = [p for p in pages if p["side"]]
    for i, p in enumerate(seq):
        if p["state"]:
            continue
        prev = next((q["state"] for q in reversed(seq[:i]) if q["state"]), "")
        nxt = next((q["state"] for q in seq[i + 1:] if q["state"]), "")
        p["state"], p["state_src"] = (prev, "fill") if prev == nxt or not nxt else (prev, "fill_prev")
    # smooth one-page outliers (a city head misread as another state) between two pages of the same state
    for i in range(1, len(seq) - 1):
        if seq[i - 1]["state"] == seq[i + 1]["state"] != seq[i]["state"] and seq[i]["state_src"] == "head":
            seq[i]["state_src"] = "head_overruled:" + seq[i]["state"]; seq[i]["state"] = seq[i - 1]["state"]
    pst = {(p["image"], p["side"]): p["state"] for p in seq}
    heads.sort(key=T.order_key)
    for h in heads:
        h["state"] = pst.get((h["image"], h["side"]), "")
    # alphabetical check per state stretch
    out, cur = [], []
    for h in heads + [None]:
        if cur and (h is None or h["state"] != cur[-1]["state"]):
            out += T.check_order(cur); cur = []
        if h is not None:
            cur.append(h)
    heads = out
    # lines under each heading and where its listing ends
    import bisect
    parts_all.sort()
    keys = [T.order_key(h) for h in heads]
    pk = [(i, s, b, c, y) for i, s, b, c, y in parts_all]
    named = [k for k, h in zip(keys, heads) if h["kind"] in ("town", "wide", "missing_name")]
    named_h = [h for h in heads if h["kind"] in ("town", "wide", "missing_name")]
    for j, h in enumerate(named_h):
        lo = bisect.bisect_right(pk, named[j])
        hi = bisect.bisect_left(pk, named[j + 1]) if j + 1 < len(named) else len(pk)
        h["n_lines"] = max(hi - lo, 0)
        h["last_image"] = pk[hi - 1][0] if hi > lo else h["image"]
    Path(a.out).mkdir(parents=True, exist_ok=True)
    F = ["vol", "image", "side", "band", "column", "x", "y", "kind", "state", "town", "county", "grid", "population",
         "alpha_ok", "repaired", "n_lines", "last_image", "ocr"]
    with gzip.open(Path(a.out) / f"{a.vol}_headings.csv.gz", "wt", newline="") as f:
        w = csv.DictWriter(f, F, extrasaction="ignore"); w.writeheader()
        for h in heads:
            w.writerow(dict(h, vol=a.vol, x=int(h["x"]), y=int(h["y"])))
    with open(Path(a.out) / f"{a.vol}_pages.csv", "w", newline="") as f:
        w = csv.DictWriter(f, ["vol", "image", "side", "state", "state_src", "ncol", "n_headings", "n_lines"],
                           extrasaction="ignore"); w.writeheader()
        for p in pages:
            w.writerow(dict(p, vol=a.vol))
    nm = [h for h in heads if h["kind"] in ("town", "wide")]
    print(f"{a.vol}: {len(imgs)} images, {len(nm)} headings, {sum(h['alpha_ok'] == 0 for h in nm)} out of order, "
          f"{sum(1 for h in nm if h.get('repaired'))} repaired, {sum(h['kind'] == 'missing_name' for h in heads)} "
          f"unnamed; pages with state from head {sum(p['state_src'] == 'head' for p in seq)}/{len(seq)}")


if __name__ == "__main__":
    main()
