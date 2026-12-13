#!/usr/bin/env python3
"""Find and fetch the pages of chosen states in many Dun volumes, one edition per year.

1. Choose the edition per year: January where LoC has one, else the earliest edition of that year (both parts for the
   1900-24 two-part editions). Input: data/dun/loc_refbook_items.csv (from claude/dun).
2. Sample every --step-th image's LoC OCR (fetch_alto_lines.py; cached, so later passes reuse it) and read the state
   from the running head (book_index.head_state / page_state).
3. Fetch every image from the first to the last sampled image of each target state, plus --step images either side.

  LOC_RATE_FILE=... python3 scripts/dun_near/locate_states.py ITEMS.csv LINES_DIR --states IOWA KANSAS NEBRASKA \
      --years 1864-1924 --out data/dun_near/editions_ks_ne_ia.csv [--step 6]
Writes one row per chosen volume and state: year, edition date, volume, images, first/last image, samples seen.
"""
import argparse, csv, gzip, json, subprocess, sys
from collections import defaultdict
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE)); sys.path.insert(0, str(HERE.parent / "dun_geo"))
import book_index as BI  # noqa: E402
import town_index as T  # noqa: E402


def vol_id(url):
    v = url.rstrip("/").split("/")[-1].replace("stbdandb.", "")
    return v.split("-")[-1] if "-" in v else v      # jan1880-00221930344 -> 00221930344


def fetch(lines, specs, gap):
    subprocess.run([sys.executable, str(HERE / "fetch_alto_lines.py"), lines] + specs + ["--gap", str(gap), "--threads", "10"],
                   check=False, stdout=subprocess.DEVNULL)


def state_of(lines, vol, img):
    f = Path(lines) / vol / f"{img:04d}.json.gz"
    if not f.exists():
        return {}
    d = json.load(gzip.open(f, "rt")); g = T.compact_geometry(d)
    return BI.page_state(d, g) if g else {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("items"); ap.add_argument("lines"); ap.add_argument("--states", nargs="+", required=True)
    ap.add_argument("--years", default="1864-1924"); ap.add_argument("--out", required=True)
    ap.add_argument("--step", type=int, default=6); ap.add_argument("--gap", type=float, default=1.0)
    ap.add_argument("--no-fetch-ranges", action="store_true")
    a = ap.parse_args()
    y0, y1 = map(int, a.years.split("-"))
    by = defaultdict(list)
    for r in csv.DictReader(open(a.items)):
        d = r["date"]
        if len(d) >= 7 and y0 <= int(d[:4]) <= y1 and r["pages"]:
            by[int(d[:4])].append((d[:7], vol_id(r["id"]), int(r["pages"]), r["title"]))
    chosen = []
    for y in sorted(by):
        first = min(e[0] for e in by[y])
        chosen += [e for e in by[y] if e[0] == first]
    out_rows = []
    for ed, vol, n, title in chosen:
        fetch(a.lines, [f"{vol}:1:{n}:{a.step}"], a.gap)
        seen = defaultdict(list)
        for i in range(1, n + 1, a.step):
            for side, st in state_of(a.lines, vol, i).items():
                if st in a.states:
                    seen[st].append(i)
        for st in a.states:
            if not seen[st]:
                out_rows.append(dict(year=ed[:4], edition=ed, vol=vol, images=n, state=st, first="", last="", samples=0, title=title))
                continue
            # the state's stretch: the densest run of samples (stray running heads elsewhere are ignored)
            ss = sorted(seen[st]); runs, cur = [], [ss[0]]
            for i in ss[1:]:
                if i - cur[-1] <= 3 * a.step: cur.append(i)
                else: runs.append(cur); cur = [i]
            runs.append(cur); best = max(runs, key=len)
            f, l = max(1, best[0] - a.step), min(n, best[-1] + a.step)
            out_rows.append(dict(year=ed[:4], edition=ed, vol=vol, images=n, state=st, first=f, last=l, samples=len(best), title=title))
            if not a.no_fetch_ranges:
                fetch(a.lines, [f"{vol}:{f}:{l}"], a.gap)
        print(ed, vol, {r["state"]: (r["first"], r["last"]) for r in out_rows if r["vol"] == vol}, flush=True)
        with open(a.out, "w", newline="") as fh:
            w = csv.DictWriter(fh, list(out_rows[0])); w.writeheader(); w.writerows(out_rows)


if __name__ == "__main__":
    main()
