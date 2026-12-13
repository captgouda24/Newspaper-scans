#!/usr/bin/env python3
"""Dun Reference Book task with a small fine-tuned vision model instead of a Claude worker.
Usage (from the repository root, after the Dun setup command of work/types/dun_refbook_pages.md):
  python3 scripts/smallmodel/dun_pipeline.py --crops <dir with crops.py output> --out <task dir> --model <served name>
          --edition 1910-01 --loc-id jan1910v167p1 [--state IOWA] [--url http://127.0.0.1:8104/v1] [--api-key K]
          [--workers 32] [--glob '*.jpg'] [--review-below 0.5] [--town-index FIRST LAST] [--city-headings FILE.json]
          [--second-raw DIR | --second-model NAME [--second-url URL]] [--pieces 2] [--second-pieces 1] [--carry-town NAME] [--carry-city NAME]

Steps: (1) each crop goes to the model, which writes the project's pipe format directly (it was fine-tuned on finished
tasks); (2) the output is checked line by line: only T|, F|, S| and X| lines are kept, anything else becomes an X| note,
and a crop that does not start with a town line gets T|?|||||cont; (3) scripts/dun/build_rows.py builds rows.csv with the
project's own checks; (4) with --town-index, scripts/dun/town_index.py and assign_towns.py set the towns, as for
collaborators; (5) <out>/review.csv lists the lines the model was least sure of (lowest token probability under
--review-below) and every line build_rows flagged: these are the lines to send to a frontier model or a person.
--second-model (with --second-url): a second, differently trained reader served alongside the first. Both read every crop
at the same time and dun_merge.py merges them line by line: where they differ the more confident reading is kept and an
X| note records the other, which puts the line on the review list. --second-raw DIR does the same with a second reader's
output that already exists (ocr_api.py --logprobs).
--pieces K: cut each crop into K shorter pieces for the first reader and rejoin the text (dun_split.py). K=2 is about 1.5
times faster for GLM-OCR on a machine with slow memory, with the same accuracy on the held-out tasks.
--second-pieces K: the same for the second reader. Leave it at 1 for OvisOCR3: on a half crop that has a full-width rule
near its top it sometimes stops after two lines.
--city-headings (output of dun_city_headings.py), --carry-town, --carry-city: towns at column tops and at full-width
bands are named from the page layout by dun_towns.py (see there), as a worker would, before build_rows.py runs."""
import argparse, csv, html, json, re, subprocess, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser()
ap.add_argument("--crops", required=True); ap.add_argument("--out", required=True); ap.add_argument("--model", required=True)
ap.add_argument("--edition", required=True); ap.add_argument("--loc-id", required=True); ap.add_argument("--state", default="")
ap.add_argument("--url", default="http://127.0.0.1:8104/v1"); ap.add_argument("--api-key"); ap.add_argument("--workers", type=int, default=32)
ap.add_argument("--glob", default="*.jpg"); ap.add_argument("--review-below", type=float, default=0.5); ap.add_argument("--town-index", nargs=2, metavar=("FIRST", "LAST"))
ap.add_argument("--max-tokens", type=int, default=1800); ap.add_argument("--skip-ocr", action="store_true"); ap.add_argument("--read-only", action="store_true"); ap.add_argument("--city-headings"); ap.add_argument("--second-raw"); ap.add_argument("--carry-town"); ap.add_argument("--carry-city")
ap.add_argument("--pieces", type=int, default=1); ap.add_argument("--second-pieces", type=int, default=1); ap.add_argument("--second-model"); ap.add_argument("--second-url"); ap.add_argument("--second-api-key")
ap.add_argument("--remerge", action="store_true", help="with --skip-ocr: merge raw_a and raw_b again (after a change of rules)")
ap.add_argument("--running-heads", help="JSON from dun_heads.py: the running head of each page side (and of pages after this task)")
a = ap.parse_args()
out = Path(a.out); raw = out / "raw"; out.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(Path(__file__).resolve().parent))
def read_crops(model, url, key, dst, k):
    """One reader over all crops -> dst/<crop>.txt and .conf.json. With k > 1 the crops are cut into k pieces first
    (dun_split.py) and the pieces' text is rejoined."""
    src, piece_raw, mt, glob = a.crops, None, a.max_tokens, a.glob
    if k > 1:
        src = out / f"pieces{k}"; piece_raw = Path(str(dst) + "_pieces"); mt = a.max_tokens // k + 100; glob = "*.jpg"
    cmd = [sys.executable, str(R / "scripts/smallmodel/ocr_api.py"), str(src), str(piece_raw or dst), "--model", model, "--url", url, "--workers", str(a.workers),
           "--glob", glob, "--max-tokens", str(mt), "--logprobs"] + (["--api-key", key] if key else [])
    r = subprocess.run(cmd, capture_output=True, text=True); msg = (r.stdout.strip().splitlines() or [r.stderr[-300:]])[-1]
    if piece_raw:
        dun_split.join_dir(piece_raw, dst)
        # a piece now and then sends the reader into a loop where the whole crop does not: read those crops again whole
        import dun_merge, shutil
        bad = [f for f in sorted(Path(dst).glob("*_c?_s?.txt")) if dun_merge.looping(dun_merge.load(f))]
        if bad:
            again = Path(str(dst) + "_reread_in"); shutil.rmtree(again, ignore_errors=True); again.mkdir(parents=True)
            for f in bad:
                img = next(Path(a.crops).rglob(f.stem + ".jpg"), None)
                if img: shutil.copy(img, again / img.name)
            subprocess.run([sys.executable, str(R / "scripts/smallmodel/ocr_api.py"), str(again), str(dst), "--model", model, "--url", url, "--workers", str(a.workers),
                            "--max-tokens", str(a.max_tokens), "--logprobs"] + (["--api-key", key] if key else []), capture_output=True, text=True)
            msg += f" | {len(bad)} looping crops read again whole"
    return msg
if not a.skip_ocr:
    import dun_split
    two = bool(a.second_model or a.second_raw); ra = out / "raw_a" if two else raw
    for k in {a.pieces, a.second_pieces if a.second_model else 1} - {1}:   # cut once per piece count, before the readers start
        if not any((out / f"pieces{k}").glob("*.jpg")): dun_split.split_dir(a.crops, out / f"pieces{k}", k, a.glob)
    if a.second_model:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(2) as ex:
            fa = ex.submit(read_crops, a.model, a.url, a.api_key, ra, a.pieces)
            fb = ex.submit(read_crops, a.second_model, a.second_url or a.url, a.second_api_key or a.api_key, out / "raw_b", a.second_pieces)
            print("ocr:", fa.result()); print("ocr second reader:", fb.result())
    else: print("ocr:", read_crops(a.model, a.url, a.api_key, ra, a.pieces))
    if two:
        r = subprocess.run([sys.executable, str(R / "scripts/smallmodel/dun_merge.py"), str(ra), a.second_raw or str(out / "raw_b"), str(raw)], capture_output=True, text=True)
        print("merge:", (r.stdout.strip().splitlines() or [r.stderr[-300:]])[-1])
elif a.remerge:
    r = subprocess.run([sys.executable, str(R / "scripts/smallmodel/dun_merge.py"), str(out / "raw_a"), str(out / "raw_b"), str(raw)], capture_output=True, text=True)
    print("merge:", (r.stdout.strip().splitlines() or [r.stderr[-300:]])[-1])
if a.read_only: sys.exit(0)   # reading and merging only; a later run with --skip-ocr adds towns and builds the rows
CAPS = {"AA", "A+", "A", "B+", "B", "C+", "C", "D+", "D", "E", "F", "G", "H", "J", "K", "L", "M", ""}
CREDS = {"A1", "1", "1½", "2", "2½", "3", "3½", "4", ""}
review = []; n_lines = n_bad = n_city = 0
CITY = json.load(open(a.city_headings)) if a.city_headings else {}
HEADS = json.load(open(a.running_heads)) if a.running_heads else {}
sys.path.insert(0, str(Path(__file__).resolve().parent)); from dun_heads import STATES as _STATES
_pf = re.compile(r"_(\d{4})_([LR])_c\d_s\d\.txt$")
for f in sorted(raw.rglob("*_c?_s?.txt")):
    conf_p = f.with_suffix(".conf.json"); conf = json.load(open(conf_p)) if conf_p.exists() else []
    keep = []; seen_t = False
    for i, l in enumerate(f.read_text(encoding="utf-8").split("\n")):
        l = html.unescape(l.rstrip())
        if not l: continue
        c = conf[i] if i < len(conf) and conf[i] else None
        p = l.split("|"); kind = p[0]; why = None
        if kind == "T" and len(p) >= 4 and not p[1].strip() and p[2].strip() and not l.endswith("|cont"):
            # a firm line written as a town line with no name ("T||Rector W. H. & Co.|Whol Eggs||2|E"): build_rows.py
            # would start a nameless town there and leave every row below it without one
            l = "F|" + "|".join(p[1:]); p = l.split("|"); kind = "F"
            review.append(dict(file=f.name, line=l, reason="firm line written as a town line", min_p=c["min_p"] if c else ""))
        if kind == "T" and len(p) >= 2:
            if len(p[1].strip()) == 1 and p[1].strip() != "?": continue        # a letter divider ("B") read as a town heading
            if len(p) >= 5 and p[4].strip() and not p[4].strip().replace(",", "").isdigit():
                # the population field must be digits: keep the digits if it starts with them, move the rest to the note
                q = p + [""] * (7 - len(p)); m_ = re.match(r"^\s*([\d,]+)\b(.*)$", q[4])
                extra = (m_.group(2) if m_ else q[4]).strip(" ;,")
                q[4] = m_.group(1) if m_ else ""; q[6] = (q[6].strip() + ("; " if q[6].strip() and extra else "") + extra).strip()
                l = "|".join(q)
            seen_t = True
        elif kind == "F" and len(p) >= 6:
            if not seen_t: keep.append("T|?|||||cont"); seen_t = True
            n_lines += 1
            if not p[2].strip(): why = "empty firm name"
            elif p[4].strip() not in CAPS or p[5].strip() not in CREDS: why = "rating not a valid code"
        elif kind == "S":
            # a reader's state line is a map label or a piece of a county list far more often than a state (not one real
            # state among the S lines of four editions, 2026-12-11): only a state's name is let through
            if re.sub(r"[^A-Z ]", "", (p[1] if len(p) > 1 else "").upper()).strip() not in _STATES:
                keep.append("X|state line that names no state, ignored: " + l.replace("|", "/")[:120]); continue
        elif kind == "X": pass
        else:
            keep.append("X|unparsed model line: " + l.replace("|", "/")); n_bad += 1
            review.append(dict(file=f.name, line=l, reason="not in line format", min_p=c["min_p"] if c else "")); continue
        keep.append(l)
        if kind == "F" and (why or (c and c["min_p"] < a.review_below)):
            review.append(dict(file=f.name, line=l, reason=why or "low model confidence", min_p=c["min_p"] if c else ""))
    if not keep or not keep[0].startswith(("T|", "S|")): keep.insert(0, "T|?|||||cont")
    (out / f.name).write_text("\n".join(keep) + "\n", encoding="utf-8")
if CITY or HEADS or a.carry_town or a.carry_city:
    sys.path.insert(0, str(Path(__file__).resolve().parent)); import dun_towns
    tw = dun_towns.apply(out, a.crops, a.city_headings, a.carry_town, a.carry_city, HEADS); n_city = tw["named"]
    print("towns:", json.dumps(tw))

cmd = [sys.executable, str(R / "scripts/dun/build_rows.py"), str(out), "--edition", a.edition, "--loc-id", a.loc_id, "--towns-from-index"] + (["--state", a.state] if a.state else [])
r = subprocess.run(cmd, capture_output=True, text=True); print("build_rows:", " | ".join(r.stdout.strip().splitlines()[:3]))
rep = (out / "check_report.txt").read_text() if (out / "check_report.txt").exists() else ""
for l in rep.splitlines():
    m = re.match(r"^(\S+\.txt):(\d+): (.*)$", l)
    if m and "X problem" not in l and not m.group(3).startswith("unparsed model line"): review.append(dict(file=m.group(1), line=f"(line {m.group(2)})", reason=m.group(3)[:160], min_p=""))
if a.town_index:
    ti = out / "town_index.csv"
    for cmd in ([sys.executable, str(R / "scripts/dun/town_index.py"), a.loc_id, a.town_index[0], a.town_index[1], "--crops", a.crops, "--cache", str(out / "ocr"), "--out", str(ti)],
                [sys.executable, str(R / "scripts/dun/assign_towns.py"), str(out / "rows.csv"), str(ti), "--crops", a.crops, "--cache", str(out / "ocr"), "--replace", "--out", str(out / "rows.csv")]):
        r = subprocess.run(cmd, capture_output=True, text=True); print(Path(cmd[1]).name + ":", (r.stdout.strip().splitlines() or [r.stderr[-300:]])[-1][:200])
with open(out / "review.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["file", "line", "reason", "min_p"]); w.writeheader(); w.writerows(review)
import dun_trace, dun_merge as _dm
n_strips = dun_trace.write(out, a.crops, dict(
    edition=a.edition, loc_id=a.loc_id, state=a.state, carry_in=dict(town=a.carry_town, city=a.carry_city),
    pipeline=dict(reader_a=a.model, reader_b=a.second_model, pieces_a=a.pieces, pieces_b=a.second_pieces, merge_rules=_dm.RULES,
                  review_below=a.review_below, city_headings=bool(a.city_headings)),
    running_heads={k: v for k, v in HEADS.items() if any(f"_{k}_c" in f.name for f in out.glob("*_c?_s?.txt"))},
    city_headings={k: v for k, v in CITY.items() if any(f"_{k}_c" in f.name for f in out.glob("*_c?_s?.txt"))},
    counts=dict(firm_lines=n_lines, unparsed_lines=n_bad, review_lines=len(review))))
print(json.dumps(dict(firm_lines=n_lines, unparsed_lines=n_bad, city_bands_named=n_city, review_lines=len(review), review_share=round(len(review) / max(1, n_lines), 4))))
