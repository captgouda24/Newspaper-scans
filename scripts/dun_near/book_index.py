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

1900-24 volumes follow each state's towns with a list of its banks ("IOWA BANKS AND BANKERS.", its own A-Z of town
headings); those headings get section=banks and are checked for order apart from the town list (section=towns).
Page states come from the running heads, smoothed by a cheapest path that lets the state change freely only where the
town headings start again near A (see main); pages.csv state_src says "path:<old>>..." where a head was overruled.
"""
import argparse, collections, csv, difflib, gzip, json, os, re, sys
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
    up = text.upper()
    if re.search(r"\bD\.\s?C\b", up) and "WAS" in up:
        return "DISTRICT OF COLUMBIA"
    # a city running head names the city first: "KANSAS CITY, MO.", "NEW ORLEANS, La.", "CHICAGO, COOK CO., ILL."
    if re.search(r"[A-Z]{3,}", up):
        ab = [m.group(1) for m in re.finditer(r",\s*([A-Z]{2,5})\b", re.sub(r"\.", "", up)) if m.group(1) in ABBR]
        if ab:
            return ABBR[ab[-1]]
    t = re.sub(r"\s+", " ", re.sub(r"[^A-Z, ]", " ", up)).strip()
    hits = [s for s in STATES if re.search(r"\b" + s + r"\b", t)]
    hits = [h for h in hits if not any(h != o and h in o for o in hits)]
    if hits:
        return hits[0]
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


# "IOWA BANKS AND BANKERS.", "INDIANA BANKS" (not the town "BANKS STATION, Pike Co.")
BANKS = re.compile(r"\bBA[NMW][KX]S\s+AND\b|\bBA[NMW][KX]ERS\b|^\W*[A-Z{]\w+\s+BA[NMW][KX]S\W*$")


def bank_start(d, geo):
    """{side: y} where a state's list of banks and bankers starts ("IOWA BANKS AND BANKERS." as running head or as
    a section title in the page); every heading below it on that side belongs to the bank list, not the town list."""
    out = {}
    for x, y, w, h, ws in d["lines"]:
        t = " ".join(c[4] for c in ws).strip()
        if BANKS.search(t) and len(t.split()) <= 7 and sum(c.isupper() for c in t) >= 0.6 * sum(c.isalpha() for c in t):
            side, _ = T.locate(x + w / 2, geo)
            out[side] = min(out.get(side, 1e9), y)
    return out


def first_letter(n):
    return ord(n[0]) - 65 if n else 0


def restarts(seq, names, k=8, drop=5):
    """Indices i into seq (page sides in reading order) where the headings start again near A: the median first
    letter of the next k headings is at least `drop` letters below that of the previous k, and at most E."""
    flat, start = [], []
    for p in seq:
        start.append(len(flat)); flat += names.get((p["image"], p["side"]), [])
    out, last = [], -99
    for i, p in enumerate(seq):
        j = start[i]
        if not names.get((p["image"], p["side"])) or j < 3:
            continue
        # enough headings on both sides of the cut, close by (not two garbage readings pages apart in a city list)
        if len(names[(p["image"], p["side"])]) < 3 or sum(len(names.get((q["image"], q["side"]), []))
                                                         for q in seq[i:i + 3]) < k:
            continue
        before = sorted(first_letter(n) for n in flat[max(0, j - k):j])
        after = sorted(first_letter(n) for n in flat[j:j + k])
        mb, ma = before[len(before) // 2], after[len(after) // 2]
        if mb - ma >= drop and ma <= 4:
            if out and i - last <= 2 and start[i] - start[out[-1]] < k:
                continue   # the same restart seen again from the next side
            out.append(i); last = i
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
            pages.append(dict(image=img, side="", state="", state_src="", n_headings=0, n_lines=0, ncol=0, banks=""))
            continue
        lines, whole, rules, W, H = T.compact_lines(d, geo)
        lines = [l for l in lines if l["y"] > 0.06 * H]        # drop running heads from the listing
        whole = [l for l in whole if l["y"] > 0.06 * H]
        hs = T.headings(lines, whole, rules, geo)
        st = page_state(d, geo)
        bk = bank_start(d, geo)
        for h in hs:
            h["section"] = "banks" if h["side"] in bk and h["y"] >= bk[h["side"]] - 20 else "towns"
        for side in geo:
            cuts = sorted(h["y"] for h in hs if h["side"] == side and h["kind"] in ("wide", "rule"))
            for l in lines:
                if l["side"] == side:
                    l["band"] = sum(1 for c in cuts if c <= l["y"])
                    parts_all.append((img, side, l["band"], l["col"], l["y"]))
            n_l = sum(1 for l in lines if l["side"] == side)
            pages.append(dict(image=img, side=side, state=st.get(side, ""), state_src="head" if side in st else "",
                              head_state=st.get(side, ""),
                              banks=("all" if bk.get(side, 1e9) < 0.12 * H else "part" if side in bk else ""),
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
    # a side with no bank title between two bank-list sides is a bank-list side too
    for i, p in enumerate(seq):
        if not p["banks"]:
            pb = next((q["banks"] for q in reversed(seq[:i]) if q["banks"] or q["n_headings"]), "")
            nb = next((q["banks"] for q in seq[i + 1:] if q["banks"] or q["n_headings"]), "")
            if pb and nb:
                p["banks"] = "all"
    bank_side = {(p["image"], p["side"]) for p in seq if p["banks"] == "all"}
    heads.sort(key=T.order_key)
    for h in heads:
        if (h["image"], h["side"]) in bank_side:
            h["section"] = "banks"
    # States by a cheapest path over the page sides (Viterbi): each running head (and each city heading naming a
    # state, "CHICAGO, COOK CO., ILL.", worth two) votes for its state, a side costs 1 per vote it overrules, and a
    # change of state costs CHANGE except where the town headings start again near A (`restarts`), where it is free.
    # So a lone misread head ("GEORGIA" inside Alabama, "KANSAS" for ARKANSAS) is overruled, while a state that
    # opens with its big city's pages (Illinois with Chicago) before its A towns still changes on its running heads.
    names = {}
    for h in heads:
        if h["kind"] == "town" and h["section"] == "towns" and h["town"] != "?":
            names.setdefault((h["image"], h["side"]), []).append(T.norm(h["town"]))
    cuts = restarts(seq, names)
    # the last page of a bank list often has no bank title: up to two sides after two bank-list sides stay in the
    # bank list when their headings carry on its alphabet (first heading not before the previous side's last)
    side_names = {}
    for h in heads:
        if h["kind"] == "town" and h["town"] != "?":
            side_names.setdefault((h["image"], h["side"]), []).append(T.okey(h["town"]))
    for i in range(2, len(seq)):
        p, q = seq[i], seq[i - 1]
        mine, prev_n = side_names.get((p["image"], p["side"]), []), side_names.get((q["image"], q["side"]), [])
        run = sum(1 for r in seq[max(0, i - 4):i] if r["banks"] == "all")
        if (p["banks"] != "all" and q["banks"] == "all" and seq[i - 2]["banks"] == "all" and mine and prev_n
                and sorted(mine)[len(mine) // 4] >= sorted(prev_n)[-max(1, len(prev_n) // 4)] and run < 4 + 2
                and (not p["head_state"] or p["head_state"] == q["head_state"] or not q["head_state"])):
            p["banks"] = "all"; bank_side.add((p["image"], p["side"]))
    for h in heads:
        if (h["image"], h["side"]) in bank_side:
            h["section"] = "banks"
    votes = [collections.Counter() for _ in seq]
    for i, p in enumerate(seq):
        if p.get("head_state"):
            votes[i][p["head_state"]] += 1
    pos = {(p["image"], p["side"]): i for i, p in enumerate(seq)}
    for h in heads:
        if h["kind"] == "wide" and h["section"] == "towns" and (h["image"], h["side"]) in pos:
            st2 = head_state(h["ocr"])
            if st2:
                votes[pos[(h["image"], h["side"])]][st2] += 2
    cand = sorted({s_ for v in votes for s_ in v})
    if cand and seq:
        CHANGE, cutset = 2.5, set(cuts)
        INF = float("inf")
        cost = [[sum(v.values()) - v.get(s_, 0) for s_ in cand] for v in votes]
        best, back = [cost[0][:]], []
        for i in range(1, len(seq)):
            pen = 0.0 if i in cutset else CHANGE
            prev = best[-1]
            m = min(range(len(cand)), key=lambda k: prev[k])
            row, bk = [], []
            for k in range(len(cand)):
                stay, move = prev[k], prev[m] + pen
                if stay <= move:
                    row.append(stay + cost[i][k]); bk.append(k)
                else:
                    row.append(move + cost[i][k]); bk.append(m)
            best.append(row); back.append(bk)
        k = min(range(len(cand)), key=lambda k: best[-1][k])
        path = [k]
        for bk in reversed(back):
            k = bk[k]; path.append(k)
        path.reverse()
        for p, k in zip(seq, path):
            if p["state"] != cand[k]:
                p["state_src"] = "path:" + (p["state"] or "-") + ">" + p["state_src"]
                p["state"] = cand[k]
    for r in cuts:
        seq[r]["restart"] = 1
    pst = {(p["image"], p["side"]): p["state"] for p in seq}
    for h in heads:
        h["state"] = pst.get((h["image"], h["side"]), "")
    # alphabetical check per state stretch, the town list and the bank list separately
    out, cur = [], []
    for h in heads + [None]:
        if cur and (h is None or (h["state"], h["section"]) != (cur[-1]["state"], cur[-1]["section"])):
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
    F = ["vol", "image", "side", "band", "column", "x", "y", "kind", "section", "state", "town", "county", "grid", "population",
         "alpha_ok", "repaired", "n_lines", "last_image", "ocr"]
    with gzip.open(Path(a.out) / f"{a.vol}_headings.csv.gz", "wt", newline="") as f:
        w = csv.DictWriter(f, F, extrasaction="ignore"); w.writeheader()
        for h in heads:
            w.writerow(dict(h, vol=a.vol, x=int(h["x"]), y=int(h["y"])))
    with open(Path(a.out) / f"{a.vol}_pages.csv", "w", newline="") as f:
        w = csv.DictWriter(f, ["vol", "image", "side", "state", "state_src", "restart", "banks", "ncol",
                               "n_headings", "n_lines"],
                           extrasaction="ignore"); w.writeheader()
        for p in pages:
            w.writerow(dict(p, vol=a.vol))
    nm = [h for h in heads if h["kind"] in ("town", "wide") and h["section"] == "towns"]
    print(f"{a.vol}: {len(imgs)} images, {len(nm)} headings, {sum(h['alpha_ok'] == 0 for h in nm)} out of order, "
          f"{sum(1 for h in nm if h.get('repaired'))} repaired, {sum(h['kind'] == 'missing_name' for h in heads)} "
          f"unnamed; pages with state from head {sum(p['state_src'] == 'head' for p in seq)}/{len(seq)}; "
          f"{sum(1 for h in heads if h['section'] == 'banks')} bank-list headings; restarts at "
          + " ".join(f"{seq[i]['image']}{seq[i]['side']}:{seq[i]['state'][:4]}" for i in cuts))


if __name__ == "__main__":
    main()
