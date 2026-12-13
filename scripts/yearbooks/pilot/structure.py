#!/usr/bin/env python3
"""Stage 5: page structure. For every leaf of a pilot book:
  faces    InsightFace RetinaFace (buffalo_l det_10g, CPU) on a copy whose long side is 1600 px; boxes stored in
           full-resolution pixels
  features word count, ad words, face count / size / size spread (from the OCR of stage 3)
  rule     a rule-based page type from those features (free, no model)
  vlm      a cheap vision model (google/gemini-3.5-flash-lite) reads a 1024 px grey copy of the page and returns
           page type, senior layout type, section heading and the printed page number
Writes $YB_PILOT_CACHE/struct/<id>/pages.json. Usage: structure.py <book_id> [--no-vlm] [--workers N]
"""
import io, json, re, statistics, sys, time, zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0, str(Path(__file__).parent))
from common import CACHE
import vlm

PAGE_PROMPT = """This is one scanned page of a US high-school yearbook (1920-1940). Return ONLY a JSON object:
"page_type": one of "cover_front" (cover, endpaper, title, dedication, foreword, contents, divider/section title page),
 "senior_portraits" (individual portraits of graduating seniors), "underclass_portraits" (individual portraits of
 juniors/sophomores/freshmen or a grade), "faculty_portraits", "group_photos" (team/club/class group pictures),
 "activities_text" (write-ups, class history, prophecy, will, poems, calendar, lists), "sports", "ads", "snapshots"
 (informal candid photos), "autographs_blank", "other";
"senior_layout": only for senior_portraits pages, else null. One of "row_bio" (one portrait per row, name and write-up
 beside it), "grid_below" (grid, each name/write-up directly below its portrait), "grid_side" (grid, each name and
 write-up beside its portrait), "name_block" (portraits without captions; names printed together elsewhere on the
 page, keyed by position or order), "ovals_below" (small ovals/vignettes, only a name below each), "page_single" (one
 senior per page), "other";
"n_individual_portraits": number of individual (one-person) portrait photos on the page;
"has_writeups": true if seniors have a write-up (activities, quote) beyond the name; null if not a senior page;
"section_heading": heading text printed at the top of the page or null;
"printed_page_number": the page number printed on the page (as printed, e.g. "23", "xii", "Page Twenty") or null."""


def leaf_names(z):
    out = {}
    for n in z.namelist():
        m = re.search(r"_(\d{4})\.jp2$", n)
        if m:
            out[int(m.group(1))] = n
    return out


def load(z, name):
    """decode a page at reduced resolution; some IA jp2 files fail at one reduce level ("broken data stream"),
    so try the others before giving up (OSError propagates if none works)"""
    data = z.read(name)
    W, H = Image.open(io.BytesIO(data)).size
    first = (2 if max(W, H) > 6000 else 1) if max(W, H) > 3000 else 0
    err = None
    for red in dict.fromkeys([first, 1, 0, 2]):
        im = Image.open(io.BytesIO(data))
        im.reduce = red
        try:
            return im.convert("RGB"), W, H
        except OSError as e:
            err = e
    raise err


_det = None


def detector():
    global _det
    if _det is None:
        from insightface.app import FaceAnalysis
        _det = FaceAnalysis(name="buffalo_l", allowed_modules=["detection"], providers=["CPUExecutionProvider"])
        _det.prepare(ctx_id=-1, det_size=(1280, 1280), det_thresh=0.5)
    return _det


def faces(im, W):
    s = 1600 / max(im.size)
    small = im.resize((round(im.size[0] * s), round(im.size[1] * s)))
    k = W / small.size[0]
    out = []
    for f in detector().get(np.asarray(small)[:, :, ::-1]):
        out.append({"bbox": [round(float(v) * k) for v in f.bbox], "score": round(float(f.det_score), 3),
                    "kps": [[round(float(a) * k), round(float(b) * k)] for a, b in f.kps]})
    return out


AD_WORDS = re.compile(r"^(compliments|phone|telephone|co\.?|company|inc\.?|street|st\.|ave\.?|avenue|dealers?|store|"
                      r"bank|insurance|groceries|hardware|furniture|motor|service|prices?|jewelers?|drugs?|bros\.?)$", re.I)


def features(ocr, fc, W, H):
    words = ocr["words"] if ocr else []
    hs = [f["bbox"][3] - f["bbox"][1] for f in fc if f["score"] >= 0.6]
    return {"n_words": len(words), "n_ad_words": sum(1 for w in words if AD_WORDS.match(w[5])),
            "n_faces": len(hs), "face_h_med": round(statistics.median(hs) / H, 4) if hs else 0,
            "face_h_cv": round(statistics.pstdev(hs) / statistics.mean(hs), 3) if len(hs) > 1 else 0}


def rule_type(ft, leaf, n_leaves):
    n, h, cv = ft["n_faces"], ft["face_h_med"], ft["face_h_cv"]
    if n == 0:
        if ft["n_ad_words"] >= 4 and ft["n_ad_words"] >= 0.03 * ft["n_words"]:
            return "ads"
        if leaf < 0.08 * n_leaves or ft["n_words"] < 15:
            return "cover_front"
        return "activities_text"
    if 1 <= n <= 24 and h >= 0.03 and cv <= 0.3:
        return "portraits"          # senior/underclass/faculty not separated by the rule
    if n >= 4:
        return "group_photos"
    return "other_photo"


def main():
    book = sys.argv[1]
    use_vlm = "--no-vlm" not in sys.argv
    workers = int(sys.argv[sys.argv.index("--workers") + 1]) if "--workers" in sys.argv else 4
    out_dir = CACHE / "struct" / book; out_dir.mkdir(parents=True, exist_ok=True)
    of = out_dir / "pages.json"
    done = {p["leaf"]: p for p in json.loads(of.read_text())} if of.exists() else {}
    z = zipfile.ZipFile(next((CACHE / "books" / book).glob("*_jp2.zip")))
    names = leaf_names(z)
    leaves = sorted(names)
    pool = ThreadPoolExecutor(workers)
    futs = {}
    t0 = time.time()
    tdet = 0
    for leaf in leaves:
        p = done.get(leaf)
        if p and (p.get("vlm") or not use_vlm):
            continue
        try:
            im, W, H = load(z, names[leaf])
        except OSError as e:
            print(f"UNREADABLE {book} leaf {leaf}: {e}", flush=True)
            done[leaf] = {"leaf": leaf, "unreadable": str(e), "faces": [], "rule_type": "unreadable"}
            continue
        if not p:
            t1 = time.time()
            fc = faces(im, W)
            tdet += time.time() - t1
            of_ = CACHE / "ocr" / book / f"{leaf:04d}.json"
            ocr = json.loads(of_.read_text()) if of_.exists() else None
            ft = features(ocr, fc, W, H)
            p = {"leaf": leaf, "w": W, "h": H, "faces": fc, **ft, "rule_type": rule_type(ft, leaf, len(leaves))}
            done[leaf] = p
        if use_vlm:
            futs[leaf] = pool.submit(vlm.call, PAGE_PROMPT, [vlm.b64(im, 1024, gray=True, quality=80)], vlm.PAGE_MODEL,
                                     f"page:{book}:{leaf}", 600)
    for leaf, fu in futs.items():
        res, rec = fu.result()
        done[leaf]["vlm"] = res
        done[leaf]["vlm_cost"] = rec.get("cost")
    pages = [done[l] for l in sorted(done)]
    of.write_text(json.dumps(pages))
    from collections import Counter
    print(book, len(pages), "pages", round(time.time() - t0), "s total,", round(tdet), "s face detection;",
          "rule:", dict(Counter(p["rule_type"] for p in pages)),
          "vlm:", dict(Counter((p.get("vlm") or {}).get("page_type") for p in pages)), flush=True)


if __name__ == "__main__":
    main()
