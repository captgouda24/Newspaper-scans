#!/usr/bin/env python3
"""Everything a Dun task's rows were made from, in one file, so the rows can be traced and rebuilt without a GPU.
  dun_trace.py unpack <trace.json.gz> <dir>     write the files back out as dun_pipeline.py left them
write(out, crops_dir, info) is called by dun_pipeline.py at the end of a task and writes <out>/trace.json.gz:
  format, task, edition, loc_id, state, carry_in (town and city carried in from the task before), pipeline (reader
  names, pieces, merge rules, cut method), counts, and one entry per strip:
    file, side, column, segment, cut ("fitted" to the gutters or "equal" parts), box [x, y, width, height] in pixels of
    the full-resolution scan, iiif (the URL of exactly that strip),
    a, b      what each reader wrote: [[line, lowest token probability], ...]
    merged    the line kept for each, after dun_merge.py
    final     the lines build_rows.py read (after the format check and the town step)
A row of rows.csv belongs to the strip named by its image, side, column and segment."""
import gzip, json, re, sys
from pathlib import Path

FORMAT = 1
_BOX = re.compile(r"/(\d+),(\d+),(\d+),(\d+)/full/")


def _read(d, name):
    """[[line, min_p], ...] of one reading, or None if that reader has no file for the strip."""
    f = next(iter(Path(d).rglob(name)), None) if Path(d).is_dir() else None
    if f is None: return None
    cf = f.with_suffix(".conf.json")
    try: conf = json.load(open(cf)) if cf.exists() else []
    except ValueError: conf = []
    out = []
    for i, l in enumerate(f.read_text(encoding="utf-8").split("\n")):
        if l.strip(): out.append([l.rstrip(), (conf[i] or {}).get("min_p") if i < len(conf) and conf[i] else None])
    return out


def write(out, crops_dir, info):
    out = Path(out); strips = []
    for cj in sorted(Path(crops_dir).glob("*_crops.json")):
        for c in json.load(open(cj)):
            txt = c["file"].replace(".jpg", ".txt"); m = _BOX.search(c.get("iiif_full_res", ""))
            two = (out / "raw_a").is_dir()
            fin = out / txt
            strips.append(dict(file=c["file"], side=c["side"], column=c["column"], segment=c["segment"], cut=c.get("cut"),
                               box=c.get("box") or ([int(x) for x in m.groups()] if m else None), iiif=c.get("iiif_full_res"),
                               a=_read(out / ("raw_a" if two else "raw"), txt), b=_read(out / "raw_b", txt) if two else None,
                               merged=_read(out / "raw", txt),
                               final=[l for l in fin.read_text(encoding="utf-8").split("\n") if l.strip()] if fin.exists() else None))
    t = dict(format=FORMAT, task=out.name, **info, strips=strips)
    with gzip.open(out / "trace.json.gz", "wt", encoding="utf-8") as fh: json.dump(t, fh, ensure_ascii=False, separators=(",", ":"))
    return len(strips)


def load(p):
    with gzip.open(p, "rt", encoding="utf-8") as fh: return json.load(fh)


def unpack(p, dest):
    """Write raw_a/, raw_b/, raw/ (text and .conf.json), the final pipe files and crops/<image>_crops.json under dest."""
    t = load(p); dest = Path(dest); by_img = {}
    for s in t["strips"]:
        stem = s["file"][:-4]
        for key, sub in (("a", "raw_a"), ("b", "raw_b"), ("merged", "raw")):
            if s.get(key) is None: continue
            d = dest / sub; d.mkdir(parents=True, exist_ok=True)
            (d / f"{stem}.txt").write_text("\n".join(l for l, _ in s[key]) + "\n", encoding="utf-8")
            (d / f"{stem}.conf.json").write_text(json.dumps([None if p_ is None else dict(min_p=p_) for _, p_ in s[key]]))
        if s.get("final") is not None: (dest / f"{stem}.txt").write_text("\n".join(s["final"]) + "\n", encoding="utf-8")
        by_img.setdefault(re.sub(r"_[LR]_c\d_s\d$", "", stem), []).append(
            dict(file=s["file"], side=s["side"], column=s["column"], segment=s["segment"], cut=s.get("cut"), box=s.get("box"),
                 iiif_full_res=s.get("iiif")))
    (dest / "crops").mkdir(parents=True, exist_ok=True)
    for img, meta in by_img.items(): json.dump(meta, open(dest / "crops" / f"{img}_crops.json", "w"), indent=1)
    return t


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "unpack":
        t = unpack(sys.argv[2], sys.argv[3]); print(f"{t['task']}: {len(t['strips'])} strips -> {sys.argv[3]}")
    else: sys.exit(__doc__)
