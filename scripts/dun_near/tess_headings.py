#!/usr/bin/env python3
"""Add the town headings that tesseract reads (scripts/dun/town_index.py, LoC OCR + tesseract on column strips; no
model) to a book_index.py heading file, for chosen images only (e.g. the pages around cities from city_sides.py),
since the LoC OCR alone misses many city headings (Pittsburg, Topeka, Atchison... in the Kansas 1909/1910 pilot).

  python3 scripts/dun_near/tess_headings.py VOL HEADINGS.csv.gz --images 334 335 336 --state KANSAS \
      --cache DIR --out NEW_HEADINGS.csv.gz
A tesseract heading is added when no heading of the same town is already within 300 px on that image side; it gets
section=towns, the given state, alpha_ok from town_index.py, n_lines empty and src=tess_added.
"""
import argparse, csv, gzip, re, subprocess, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]


def nm(s):
    return re.sub(r"[^A-Z]", "", (s or "").upper())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("vol"); ap.add_argument("headings"); ap.add_argument("--images", type=int, nargs="+", required=True)
    ap.add_argument("--state", required=True); ap.add_argument("--cache", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rows = list(csv.DictReader(gzip.open(a.headings, "rt"))); F = list(rows[0])
    have = {}
    for r in rows:
        have.setdefault((int(r["image"]), r["side"], nm(r["town"])), []).append(float(r["y"]))
    imgs = sorted(set(a.images)); added = 0
    # town_index.py takes a first-last range: run it on runs of consecutive images
    runs, cur = [], [imgs[0]]
    for i in imgs[1:]:
        if i == cur[-1] + 1: cur.append(i)
        else: runs.append(cur); cur = [i]
    runs.append(cur)
    for run in runs:
        out = Path(a.cache) / f"ti_{a.vol}_{run[0]}_{run[-1]}.csv"
        if not out.exists():
            p = subprocess.run([sys.executable, str(R / "scripts/dun/town_index.py"), a.vol, str(run[0]), str(run[-1]),
                                "--cache", a.cache, "--out", str(out)], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
            if p.returncode != 0:       # e.g. a truncated cached image: report it, keep the other ranges
                print(f"WARNING {a.vol} {run[0]}-{run[-1]}: town_index.py failed: {p.stderr.strip().splitlines()[-1:]}")
                continue
        for t in csv.DictReader(open(out)):
            if t["kind"] not in ("town", "wide") or not t["town"]:
                continue
            k = (int(t["image"]), t["side"], nm(t["town"]))
            if any(abs(float(t["y"]) - y) < 300 for y in have.get(k, [])):
                continue
            new = {f: "" for f in F}
            new.update(vol=a.vol, image=t["image"], side=t["side"], band=t["band"], column=t["column"], x=t["x"], y=t["y"],
                       kind=t["kind"], section="towns", state=a.state, town=t["town"], county=t["county"], grid=t["grid"],
                       population=t["population"], alpha_ok=t["alpha_ok"], ocr=(t.get("ocr") or "") + " [tess_added]")
            rows.append(new); have.setdefault(k, []).append(float(t["y"])); added += 1
    rows.sort(key=lambda r: (int(r["image"]), r["side"], int(r.get("band") or 0), int(r["column"] or 0), float(r["y"])))
    with gzip.open(a.out, "wt", newline="") as fh:
        w = csv.DictWriter(fh, F); w.writeheader(); w.writerows(rows)
    print(f"{a.vol}: {added} headings added from tesseract on {len(imgs)} images -> {a.out}")


if __name__ == "__main__":
    main()
