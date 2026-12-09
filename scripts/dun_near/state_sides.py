#!/usr/bin/env python3
"""Page sides that hold one state's firm list in a 1900-24 Dun volume, from the cached LoC OCR running heads.

  python3 scripts/dun_near/state_sides.py LINES_DIR VOL STATE FIRST LAST [--pad 3] [--out sides.csv]

A side is kept when its running head names STATE, or it has no readable head and lies between two kept sides. Sides
after the state's "BANKS AND BANKERS" list begins are dropped (the side where it begins is kept: the reader stops at
the rule). Fetches missing OCR pages first (fetch_alto_lines.py, LoC rate-limited). Prints the kept range and count.
"""
import argparse, csv, gzip, json, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE)); sys.path.insert(0, str(HERE.parent / "dun_geo"))
import book_index as BI  # noqa: E402
import town_index as T  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("lines"); ap.add_argument("vol"); ap.add_argument("state")
    ap.add_argument("first", type=int); ap.add_argument("last", type=int)
    ap.add_argument("--pad", type=int, default=3); ap.add_argument("--out")
    a = ap.parse_args()
    lo, hi = max(1, a.first - a.pad), a.last + a.pad
    subprocess.run([sys.executable, str(HERE / "fetch_alto_lines.py"), a.lines, f"{a.vol}:{lo}:{hi}", "--threads", "10"],
                   check=False, stdout=subprocess.DEVNULL)
    seq = []   # (img, side, state or '', bank-start-near-top)
    for img in range(lo, hi + 1):
        f = Path(a.lines) / a.vol / f"{img:04d}.json.gz"
        if not f.exists():
            continue
        d = json.load(gzip.open(f, "rt")); g = T.compact_geometry(d)
        if not g:
            continue
        st = BI.page_state(d, g); bk = BI.bank_start(d, g)
        for side in ("L", "R"):
            seq.append((img, side, st.get(side, ""), side in bk, bk.get(side, 1e9) < 0.15 * d["H"]))
    hit = [i for i, s in enumerate(seq) if s[2] == a.state]
    if not hit:
        print(f"{a.vol} {a.state}: no side with this running head in {lo}-{hi}"); sys.exit(1)
    keep = []
    for i in range(hit[0], hit[-1] + 1):
        img, side, st, bank, bank_top = seq[i]
        if st and st != a.state:
            continue
        if bank_top and i > hit[0]:
            break                      # the bank list fills this side: the firm list has ended
        keep.append((img, side))
        if bank:
            break                      # the bank list starts on this side: keep it, stop after
    out = a.out or "/dev/stdout"
    with open(out, "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["image", "side"]); w.writerows(keep)
    print(f"{a.vol} {a.state}: {len(keep)} sides, {keep[0][0]}{keep[0][1]}-{keep[-1][0]}{keep[-1][1]}", file=sys.stderr)


if __name__ == "__main__":
    main()
