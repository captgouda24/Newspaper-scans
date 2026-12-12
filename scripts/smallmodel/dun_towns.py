#!/usr/bin/env python3
"""Name the town at the top of every column and at every full-width band, from the page layout, so that
scripts/dun/build_rows.py can carry towns forward. A crop reader sees one crop and writes T|?|||||cont where it cannot
know the town; a Claude worker fills that in from the rest of the spread. This does the same by rule.

Layout of a Dun page (seen on the 1905 and 1910 scans): a page is a stack of full-width blocks. A block is either a run
of small towns, read down column 1, then column 2, ... within the block, or one large city, likewise. A city block opens
with a full-width heading ("BURLINGTON, DES MOINES CO., IOWA.") and closes with a rule; it may start at the top of a
page, in the middle, or run on from the page before. The small-town run continues from one small-town block to the next.

Inputs: the sanitised pipe files of a task (one per crop), the crops.json files (crop positions), and the city headings
found on each page side (dun_city_headings.py: name and height on the page). In each column the model marks a band with an
unnamed town line in mid-crop; a town heading that follows city rows also ends the city block.

Usage: dun_towns.py <task dir with pipe files> --crops <dir with *_crops.json> --city-headings FILE.json
                    [--carry-town NAME] [--carry-city NAME]
--carry-town / --carry-city: the small town and (if the page before ended inside a city) the city in effect at the top of
the task's first page. Prints a one-line summary and the state to carry into the next task."""
import argparse, difflib, json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dun_heads

NO_TOWN = "(continued from previous task)"     # scripts/dun/build_rows.py's own words for rows above the first heading of a task
NO_CITY = "(city, heading not read)"           # a city's rows whose city could not be named

PAT = re.compile(r"_(\d{4})_([LR])_c(\d)_s(\d)\.txt$")


BAND_PAGE = [False]   # set per page side: True when a full-width city heading was found on it
CITY_NAMES = [set()]  # names of the city headings found on this page side and the city carried in


def fragment(l):
    """A piece of a full-width city heading read as if it were a town: on a page that has such a heading, a town line with
    no county and no map grid ("T|CEDAR|||||Location on Map, 4 K"); anywhere, the agency's office note that sits in the
    heading band. (A large town set in a wide in-column heading can also lose its county at the crop edge, so the
    county test is used only where a full-width heading is known.)"""
    if not l.startswith("T|") or l.rstrip().endswith("|cont"): return False
    p = l.split("|") + [""] * 4
    if re.sub(r"[^A-Z]", "", p[1].upper()) in CITY_NAMES[0]: return True      # the city heading itself, read in one column
    return (BAND_PAGE[0] and not p[2].strip() and not p[3].strip()) or "DUN & CO" in p[1].upper() or "AGENCY IN CHARGE" in p[1].upper()


def is_marker(l): return (l.startswith("T|?|") and l.rstrip().endswith("|cont")) or fragment(l)


def heading(l):
    """Town name of a real heading line, or None."""
    if not l.startswith("T|") or l.rstrip().endswith("|cont") or fragment(l): return None
    n = l.split("|")[1].strip()
    letters = re.sub(r"[^A-Za-z]", "", n)
    p = l.split("|") + [""] * 4
    if n in ("?", "") or len(letters) < 2 or not n[0].isupper(): return None
    if sum(c.isupper() for c in letters) < 0.8 * len(letters) and not (p[2].strip() or p[3].strip()): return None   # "McPherson" is fine with a county
    return n


def _key(t): return re.sub(r"[^A-Z]", "", t.upper().replace("MC", "MAC"))


def read_geo(crops_dir):
    """{pipe file name: (top, bottom) of its crop on the page, full-resolution pixels} from the *_crops.json files."""
    geo = {}
    if crops_dir and Path(crops_dir).is_dir():
        for cj in Path(crops_dir).glob("*_crops.json"):
            for c in json.load(open(cj)):
                m = re.search(r"/(\d+),(\d+),(\d+),(\d+)/full/", c.get("iiif_full_res", ""))
                if m: geo[c["file"].replace(".jpg", ".txt")] = (int(m.group(2)), int(m.group(2)) + int(m.group(4)))
    return geo


def page_headings(found, cols, geo):
    """The full-width city headings found on a page side (dun_city_headings.py), sorted by height: (all, the one that
    stands at the top of the page or None, the others)."""
    H = found or []
    if isinstance(H, dict): H = [H]
    if isinstance(H, str): H = [dict(city=H, y_px=None)]
    H = sorted(H, key=lambda h: (h.get("y_px") is None, h.get("y_px") or 0))
    tops = [geo[fs[0].name][0] for fs in cols.values() if fs[0].name in geo]; segh = [geo[fs[0].name][1] - geo[fs[0].name][0] for fs in cols.values() if fs[0].name in geo]
    top_y = min(tops) if tops else None; sh = max(segh) if segh else None
    top_head = next((h for h in H if top_y is not None and h.get("y_px") is not None and h["y_px"] < top_y + 0.06 * sh), None)
    return H, top_head, [h for h in H if h is not top_head]


def one_spelling(hd, city, nxt):
    """A running head that differs by a letter or two from the city carried in, or from the next page's head, is the
    same city read badly ("CH CAGO"): the head with the other spelling."""
    for other in (city, nxt[1] if nxt and nxt[0] == "city" else None):
        if other and _key(other) != _key(hd[1]) and difflib.SequenceMatcher(None, _key(other), _key(hd[1])).ratio() >= 0.8:
            return ("city", other if (other == city or len(_key(other)) > len(_key(hd[1]))) else hd[1], hd[2])
    return hd


def city_start_from_slices(cols, geo, name):
    """The next page is inside the city `name` and this page is not in it yet, so the city starts on this page. The
    readers see slices of its full-width heading and write town lines for them ("SILICON VALLEY|San Francisco|4 H|238910"
    for the slice "ISCO, SAN FRANC", card test 2026-12-11): a town line that names the city, or gives a population no
    small town has (in whichever field it landed), is such a slice. (Not the county: every small town of Baltimore
    County has it.)
    A heading across the page shows in several columns, as such a line or as a plain band mark: three columns between
    them. One such line alone is a small town with a big neighbour's name in it (ARLINGTON, "Baltimore P. O.", the page
    before Baltimore starts at the top of a page). San Diego, 1920 image 89 L: one column had the pieces, three had
    plain marks.
    When the page has them, the slices are turned into band marks in the pipe files; returns the heading as
    dun_city_headings.py would have given it ({"city", "y_px"}: the middle height of the slices), else None."""
    hits = []                                           # (column, file, line number, height on the page or None)
    marked = set()                                      # columns where a reader left a plain band mark in mid-crop
    for c, fs in cols.items():
        for f in fs:
            txt = f.read_text(encoding="utf-8").split("\n")
            for i, l in enumerate(txt):
                if i > 0 and l.startswith("T|?|") and l.rstrip().endswith("|cont"): marked.add(c)
                if not l.startswith("T|") or l.rstrip().endswith("|cont"): continue
                p = l.split("|") + [""] * 6; pops = [re.sub(r"[^0-9]", "", x) for x in p[4:7]]
                if _key(p[1]) == _key(name) or any(x and int(x) >= 25000 for x in pops):
                    hits.append((c, f, i, geo[f.name][0] + (geo[f.name][1] - geo[f.name][0]) * i / max(1, len(txt)) if f.name in geo else None))
    if not hits or len({h[0] for h in hits} | marked) < 3: return None
    for c, f, i, y in hits:
        txt = f.read_text(encoding="utf-8").split("\n"); txt[i] = "T|?|||||cont"; f.write_text("\n".join(txt), encoding="utf-8")
    ys = sorted(h[3] for h in hits if h[3] is not None)
    return dict(city=name, y_px=ys[len(ys) // 2] if ys else None)


def first_breaks(cols):
    """How each column of a page breaks first, for a page whose opening is in doubt: {column: ("rule" | "town" | None,
    first letter of the column's first firm)}. "rule": at least three firms, then a band mark; "town": a town heading
    comes first. The letter is "" when fewer than three firms stand above the break."""
    out = {}
    for c, fs in cols.items():
        first = None; firms = 0; top = ""
        for f in fs:
            for i, l in enumerate(f.read_text(encoding="utf-8").split("\n")):
                if first: break
                if l.startswith("F|"):
                    firms += 1; top = top or re.sub(r"[^A-Z]", "", (l.split("|") + [""] * 3)[2].upper())[:1]
                elif i > 0 and is_marker(l) and firms >= 3: first = "rule"
                elif heading(l): first = "town"
        out[c] = (first, top if firms >= 3 else "")
    return out


def scan_column(fs, starts_city, mid, geo, whole_city):
    """The lines of one column, crop after crop, as [file, line number in the file, text], and the line indices where
    its blocks start. Blocks alternate between small towns and a city, starting with a city when `starts_city`: a band
    mark in mid-crop changes sides, and so does a town heading that follows city rows."""
    L = []
    for f in fs:
        for i, l in enumerate(f.read_text(encoding="utf-8").split("\n")): L.append([f, i, l])
    starts = [0]; in_city = starts_city; last_mark = None
    forced = set()
    for h in mid:                                       # a band that coincides with the top of a crop leaves no mark
        if h.get("y_px") is None: continue
        for f in fs[1:]:
            g = geo.get(f.name)
            if g and abs(g[0] - h["y_px"]) <= 0.08 * (g[1] - g[0]): forced.add(f.name)
    for k, (f, i, l) in enumerate(L):
        if k == 0: continue
        mark = (i > 0 and is_marker(l)) or (i == 0 and f.name in forced and is_marker(l))
        if mark:
            if last_mark is not None:
                firms_between = sum(1 for q in range(last_mark + 1, k) if L[q][2].startswith("F|"))
                # the same band again: in the overlap of two crops, or written twice (a fragment and a mark)
                if (k - last_mark <= 14 and L[last_mark][0] != f) or firms_between < 3:
                    if fragment(l) or is_marker(l): L[k][2] = "T|?|||||cont" if (i > 0 or f != fs[0]) else L[k][2]
                    continue
            starts.append(k); in_city = not in_city; last_mark = k
        elif heading(l) and in_city:
            starts.append(k); in_city = False
    if len(starts) > 5: starts = [0]                    # a looping read of a non-listing page: no usable bands
    if whole_city: starts = [0]                         # the next page is still this city: no band can end it here
    return L, starts


def place_by_height(cols, col_lines, col_starts, mid, geo, starts_city, where, notes):
    """A column where the readers left no mark at a city heading whose height on the page is known: a band line is put
    in at that height (at the next firm line)."""
    for hi, h in enumerate(mid):
        b_idx = (1 if not starts_city else 2) + 2 * hi
        if h.get("y_px") is None or not any(len(s) > b_idx for s in col_starts.values()): continue
        for c, fs in cols.items():
            if len(col_starts[c]) > b_idx: continue
            L = col_lines[c]; k_at = None
            for f in fs:
                g = geo.get(f.name)
                if not g or not (g[0] <= h["y_px"] <= g[1]): continue
                idx = [k for k, (ff, i, l) in enumerate(L) if ff == f]
                if not idx: continue
                frac = (h["y_px"] - g[0]) / (g[1] - g[0]); k_at = idx[min(len(idx) - 1, int(frac * len(idx)))]
            if k_at is not None and len(col_starts[c]) == b_idx:
                while k_at < len(L) - 1 and not L[k_at][2].startswith("F|"): k_at += 1
                L.insert(k_at, [L[k_at][0], -1, "T|?|||||cont"]); col_starts[c] = col_starts[c] + [k_at]
                notes.append(f"{where} column {c}: band placed by height (no mark from the model)")


def name_blocks(cols, col_lines, col_starts, starts_city, city_names, small, next_city, with_heads, where, notes):
    """Write the town of every block into its first line, block by block and column by column: the city's name on a
    city block, the small town in effect on a small-town block, which then follows the headings down the column.
    `next_city`: the city of the next page when this page ends inside it (it names a last city block that has no
    heading). Returns (lines named, the small town at the end, the city at the end or None)."""
    nb = max(len(s) for s in col_starts.values()); named = 0
    if len({len(s) for s in col_starts.values()}) > 1:
        notes.append(f"{where}: columns disagree on the number of blocks {sorted((c, len(s)) for c, s in col_starts.items())}")
    ci = 0; last_type_city = False; city_last = None
    for b in range(nb):
        is_city = starts_city if b % 2 == 0 else not starts_city
        cname = None
        if is_city:
            cname = city_names[ci] if ci < len(city_names) else None; ci += 1
            if cname is None and b == nb - 1 and next_city:
                cname = next_city; notes.append(f"{where}: city block named {cname} from the next page's running head")
            if cname is None:
                notes.append(f"{where}: a city block with no heading found")
                # in most columns: a real city whose heading was not read. In one or two: a stray band mark, and
                # the rows stay with the town above them as before.
                if sum(1 for c in cols if b < len(col_starts[c])) >= 3: cname = NO_CITY
        for c in sorted(cols):
            L, starts = col_lines[c], col_starts[c]
            if b >= len(starts): continue
            k0 = starts[b]; k1 = starts[b + 1] if b + 1 < len(starts) else len(L)
            name = cname if is_city else (small or (NO_TOWN if with_heads else None))
            if is_marker(L[k0][2]) or (is_city and cname and L[k0][2].startswith("T|")):   # in a city also a firm read as a town line
                L[k0][2] = f"T|{name or '?'}|||||cont"; named += bool(name and name not in (NO_TOWN, NO_CITY))
            if is_city and cname:
                # every town line inside a city block is the city: the lines the crops start with, and whatever
                # the readers took for a heading there (build_rows.py would start a town at it)
                for k in range(k0 + 1, k1):
                    if L[k][2].startswith("T|"): L[k][2] = f"T|{cname}|||||cont"
            if not is_city:
                for k in range(k0, k1):
                    h = heading(L[k][2])
                    if h:
                        if small and _key(h) < _key(small) and _key(h)[:3] != _key(small)[:3]:
                            notes.append(f"{where} column {c}: town order check: {h} after {small}")
                        small = h
        last_type_city = is_city
        if is_city: city_last = cname
    return named, small, (city_last if (nb and last_type_city and city_last != NO_CITY) else None)


def apply(task_dir, crops_dir=None, city_json=None, carry_town=None, carry_city=None, heads=None):
    """Name the towns of a task's pipe files in place. Returns {"named", "carry_town", "carry_city", "notes"}.

    `heads`: {"<image 4 digits>_<L|R>": running head as read} (dun_heads.py), for this task's pages and, where known,
    the pages before and after it. The head is the authority for how a page opens: a head that names a city puts the
    top of the page in that city whatever was carried in, and a head that names the state puts it among the small
    towns unless the page shows the end of a city. So a city flag lost on one page (a stray band mark, a heading not
    found) is set right on the next, and a task read with nothing carried in still names its cities. The head's state
    is written as an S| line at the top of the page. A block that cannot be named is written as such (NO_TOWN,
    NO_CITY), not given the last town seen. Without `heads` the rules are those of worker 0.5: the city is carried.

    For each page side, in order:
      1. what is known about it: the city headings found on it, its running head and those of its neighbours;
      2. how it opens (in a city or among small towns), and whether a city starts on it (city_start_from_slices);
      3. where each column's blocks start (scan_column), with breaks that cannot be real taken out;
      4. the name of each block (name_blocks), and the page's state."""
    task_dir = Path(task_dir); heads = heads or {}; geo = read_geo(crops_dir)
    CITY = json.load(open(city_json)) if city_json else {}
    pages = {}
    for f in sorted(task_dir.glob("*_c?_s?.txt")):
        m = PAT.search(f.name); pages.setdefault((m.group(1), m.group(2)), {}).setdefault(int(m.group(3)), []).append(f)
    small, city = carry_town, carry_city; named = 0; notes = []; order = sorted(pages)
    head_of = lambda k: heads.get(f"{k[0]}_{k[1]}", "")
    for pi, (img, side) in enumerate(order):
        where = f"{img} {side}"
        # 1. the page: its columns, the city headings found on it, its running head and its neighbours'
        cols = {c: sorted(fs, key=lambda x: x.name) for c, fs in pages[(img, side)].items()}
        H, top_head, mid = page_headings(CITY.get(f"{img}_{side}"), cols, geo)
        BAND_PAGE[0] = bool(H); CITY_NAMES[0] = {re.sub(r"[^A-Z]", "", h["city"].upper()) for h in H}
        nk = order[pi + 1] if pi + 1 < len(order) else ((img, "R") if side == "L" else (f"{int(img) + 1:04d}", "L"))
        pk = order[pi - 1] if pi else ((img, "L") if side == "R" else (f"{int(img) - 1:04d}", "R"))
        hd, nxt, pv = dun_heads.parse_head(head_of((img, side))), dun_heads.parse_head(head_of(nk)), dun_heads.parse_head(head_of(pk))
        next_runs_on = bool(nxt and nxt[0] == "city" and not dun_heads.is_opening(head_of(nk)))    # the next page is inside a city

        # 2. how the page opens
        doubt = None
        if hd and hd[0] == "city":
            hd = one_spelling(hd, city, nxt)
            if city and _key(city) != _key(hd[1]) and not top_head: notes.append(f"{where}: running head names {hd[1]}, {city} was carried in")
            city = top_head["city"] if top_head else hd[1]; CITY_NAMES[0].add(re.sub(r"[^A-Z]", "", hd[1].upper()))
        elif hd and hd[0] == "state" and not top_head:
            # A page headed by the state can still open with the last rows of a city (Erie, 1913 image 173 R), so a
            # city carried in stays for now. With nothing carried in, the page before says it, when its head was read.
            if not city and pv and pv[0] == "city": city = pv[1]; notes.append(f"{where}: opens in {city}, the city of the page before")
            if city: doubt = "state"
        elif not hd and not city and not top_head and next_runs_on:
            doubt = "unread"                            # head not read, nothing carried in, the next page is inside a city
        if next_runs_on and _key(city or "") != _key(nxt[1]) and not (hd and hd[0] == "city") and _key(nxt[1]) not in {_key(h["city"]) for h in H}:
            start = city_start_from_slices(cols, geo, nxt[1])
            if start:
                H = H + [start]; mid = [h for h in H if h is not top_head]; BAND_PAGE[0] = True; CITY_NAMES[0].add(_key(nxt[1]))
                notes.append(f"{where}: {nxt[1]} starts on this page (pieces of its heading read as towns)")
        starts_city = bool(city or top_head)
        city_names = ([top_head["city"] if top_head else city] if starts_city else []) + [h["city"] for h in mid]
        if doubt:
            # The end of a city on a page: its last firms across the top of the columns, then a rule or the next town
            # heading. So either most columns break at a band mark with firms above it (Erie), or the first firms of
            # the columns are the end of one alphabetical list: late in the alphabet and in order from left to right
            # (Baltimore's W to Z, 1913 image 118 L). Otherwise the page opens among the small towns.
            br = first_breaks(cols); tops = [v[1] for _, v in sorted(br.items())]
            tail = len(tops) >= 4 and all(tops) and tops == sorted(tops) and min(tops) >= "M"
            if doubt == "state" and sum(1 for v in br.values() if v[0] == "rule") < 3 and not tail:
                notes.append(f"{where}: headed by the state and no band across the page: the city {city} carried in ended before it")
                city = None; starts_city = bool(top_head); city_names = ([top_head["city"]] if top_head else []) + [h["city"] for h in mid]
            elif doubt == "unread" and not any(v[0] for v in br.values()):
                city = nxt[1]; starts_city = True; city_names = [city] + [h["city"] for h in mid]
                notes.append(f"{where}: head not read and no band on the page: all of it is {city}, the city of the next page")

        # 3. the blocks of each column
        # this page and the next both headed by the same city: the whole page is the city, whatever marks the readers left
        whole_city = bool(hd and nxt and hd[0] == nxt[0] == "city" and _key(hd[1]) == _key(nxt[1]) and not mid)
        col_lines, col_starts = {}, {}
        for c, fs in cols.items(): col_lines[c], col_starts[c] = scan_column(fs, starts_city, mid, geo, whole_city)
        # The next page's running head names a city: this page ends inside that city, so a column whose last block is
        # small towns has a false break there (a reader wrote SILICON VALLEY as a heading inside San Francisco, and the
        # rest of the page went to it). That holds only when the city has started on this page or before it: most
        # columns then end inside a city block. (Baltimore starts at the top of 1913 image 109 R; one stray mark on
        # 109 L gave a column of small towns to it.)
        last_is_city = lambda s: (len(s) - 1) % 2 == (0 if starts_city else 1)
        into_next = next_runs_on and sum(1 for s in col_starts.values() if last_is_city(s)) >= 3
        if into_next:
            for c, s in col_starts.items():
                if len(s) > 1 and not last_is_city(s):
                    notes.append(f"{where} column {c}: a break after the last city block ignored, the next page is headed {nxt[1]}"); s.pop()
        # A band runs across the page, so every column has its break. On a page the running head puts inside a city, a
        # break seen in one or two columns only is a stray mark: without this the rest of that column, and every page
        # after it, went back to the last small town.
        if hd and hd[0] == "city" and len(cols) >= 4 and 0 < sum(1 for s in col_starts.values() if len(s) > 1) <= 2:
            notes.append(f"{where}: a band mark in {sorted(c for c, s in col_starts.items() if len(s) > 1)} only, ignored")
            col_starts = {c: [0] for c in col_starts}
        place_by_height(cols, col_lines, col_starts, mid, geo, starts_city, where, notes)

        # 4. names, and the page's state
        n, small, city = name_blocks(cols, col_lines, col_starts, starts_city, city_names, small, nxt[1] if into_next else None, bool(heads), where, notes)
        named += n
        st = hd and (hd[1] if hd[0] == "state" else hd[2])
        if st and cols and col_lines[min(cols)]:        # the page's state, before its first line
            L = col_lines[min(cols)]; L.insert(0, [L[0][0], -1, f"S|{st}"])
        for c, L in col_lines.items():
            for row in L:
                if fragment(row[2]): row[2] = "T|?|||||cont"
            byf = {}
            for f, i, l in L: byf.setdefault(f, []).append(l)
            for f, ls in byf.items(): f.write_text("\n".join(ls), encoding="utf-8")
    return dict(named=named, carry_town=small, carry_city=city, notes=notes)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("task_dir"); ap.add_argument("--crops"); ap.add_argument("--city-headings")
    ap.add_argument("--carry-town"); ap.add_argument("--carry-city"); ap.add_argument("--running-heads")
    a = ap.parse_args()
    print(json.dumps(apply(a.task_dir, a.crops, a.city_headings, a.carry_town, a.carry_city, json.load(open(a.running_heads)) if a.running_heads else None)))
