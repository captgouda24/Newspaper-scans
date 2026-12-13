#!/usr/bin/env python3
"""Tesseract OCR of every page of the City of Wayne (NE) newspaper archive (notes/wayne.md, step 1). Adapted from
scripts/portal/ord_quiz_ocr.py (branch claude/ord-quiz). Runs on GitHub Actions (.github/workflows/wayne_ocr.yml, a
matrix of shards), or locally at nice 19.

Work unit: one PDF of data/sources/wayne_files.csv (one issue, or a monthly bundle for the Wayne Republican 1903), read
from the PRIVATE HF dataset captgouda24/newspaper-scans-data (wayne/<title>/<year>/<stem>.pdf). Files are dealt over
the shards largest-first, round-robin, so every shard gets a similar page count. A file whose output already exists on
HF is skipped, so a re-run resumes. Output per PDF (PRIVATE dataset only; page images never leave the runner):
  wayne/ocr/<title>/<year>/<stem>.tar.gz   holding p<NNNN>.hocr (word boxes in rendered pixels), p<NNNN>.txt and
                                           meta.json {page: {ppi, img_w, img_h, scale, W, H}} for each page.
Rendering: the scans are 1-bit JBIG2 at 150-300 ppi. A page is rendered in grey at its native pixel size times
scale = max(1, round(400 / ppi)) (so 150-ppi pages are read 3x upscaled: grey upscaling read 4-10x more words than
1-bit native in tests), capped at 7,000 px wide; tesseract eng --psm 3, OMP_THREAD_LIMIT=1, `--workers` in parallel.
Uploads are batched: one HF commit per --batch files or --batch-min minutes (HF allows 128 commits/hour per repository,
shared with every other writer); 429s are waited out.

  python3 scripts/portal/wayne_ocr.py --shard 0 --nshards 40 [--workers 4] [--hours 5] [--only STEM ...] [--dry]
"""
import argparse, concurrent.futures as cf, csv, json, os, re, shutil, subprocess, sys, tarfile, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPO = "captgouda24/newspaper-scans-data"


def out_path(hf_path):
    p = Path(hf_path)                       # wayne/<title>/<year>/<stem>.pdf
    return f"wayne/ocr/{p.parts[1]}/{p.parts[2]}/{p.stem}.tar.gz"


def units(csv_path):
    rows = list(csv.DictReader(open(csv_path)))
    out = [dict(hf_path=r["hf_path"], pages=int(r["pages"] or 0), out=out_path(r["hf_path"])) for r in rows]
    out.sort(key=lambda u: (-u["pages"], u["hf_path"]))
    return out


def page_images(pdf):
    """page -> (img_w, img_h, ppi) of the largest image on the page (pdfimages -list)"""
    r = subprocess.run(["pdfimages", "-list", str(pdf)], capture_output=True, text=True).stdout.splitlines()[2:]
    out = {}
    for l in r:
        f = l.split()
        if len(f) < 14 or f[2] != "image":
            continue
        k, w, h = int(f[0]), int(f[3]), int(f[4])
        try:
            ppi = float(f[12])
        except ValueError:
            ppi = 300.0
        if k not in out or w * h > out[k][0] * out[k][1]:
            out[k] = (w, h, ppi)
    return out


def ocr_page(pdf, k, info, tmp):
    base = Path(tmp) / f"p{k:04d}"
    w, h, ppi = info.get(k, (0, 0, 300.0))
    scale = max(1, round(400 / max(ppi, 50)))
    if w:
        tw = min(7000, w * scale)
        args = ["-scale-to-x", str(tw), "-scale-to-y", "-1"]
    else:
        args = ["-r", "300"]
    subprocess.run(["pdftoppm", "-f", str(k), "-l", str(k)] + args + ["-gray", "-singlefile", str(pdf), str(base)],
                   check=True, capture_output=True)
    img = base.with_suffix(".pgm")
    env = dict(os.environ, OMP_THREAD_LIMIT="1")
    r = subprocess.run(["tesseract", str(img), str(base), "--psm", "3", "-l", "eng", "hocr", "txt"],
                       capture_output=True, env=env)
    hdr = img.read_bytes()[:40].split()
    W, H = int(hdr[1]), int(hdr[2])
    img.unlink(missing_ok=True)
    if r.returncode:
        raise RuntimeError(f"tesseract page {k}: {r.stderr.decode()[-300:]}")
    return k, dict(ppi=ppi, img_w=w, img_h=h, scale=scale, W=W, H=H)


def commit(api, staged, msg):
    from huggingface_hub import CommitOperationAdd
    ops = [CommitOperationAdd(path_in_repo=p, path_or_fileobj=str(f)) for p, f in staged]
    for k in range(14):
        try:
            api.create_commit(REPO, repo_type="dataset", operations=ops, commit_message=msg)
            return
        except Exception as e:
            print(f"commit retry {k}: {str(e)[:200]}", flush=True); time.sleep(min(900, 30 * 2 ** k))
    sys.exit("cannot commit " + msg)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--nshards", type=int, default=1)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2)))
    ap.add_argument("--hours", type=float, default=5.0)
    ap.add_argument("--batch", type=int, default=40, help="files per HF commit")
    ap.add_argument("--batch-min", type=float, default=40, help="minutes between HF commits at most")
    ap.add_argument("--csv", default=str(ROOT / "data/sources/wayne_files.csv"))
    ap.add_argument("--work", default=None)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--dry", action="store_true", help="list this shard's files and stop")
    ap.add_argument("--no-upload", action="store_true", help="keep the tar.gz in --work (local test)")
    a = ap.parse_args()
    t0 = time.time()
    from huggingface_hub import HfApi, hf_hub_download
    api = HfApi()
    allu = units(a.csv)
    if a.only:
        allu = [u for u in allu if Path(u["hf_path"]).stem in a.only or u["hf_path"] in a.only]
    mine = allu[a.shard::a.nshards]
    have = set(api.list_repo_files(REPO, repo_type="dataset")) if not a.no_upload else set()
    todo = [u for u in mine if u["out"] not in have]
    print(f"shard {a.shard}/{a.nshards}: {len(mine)} files, {sum(u['pages'] for u in mine)} pages; {len(todo)} files "
          f"({sum(u['pages'] for u in todo)} pages) to do", flush=True)
    if a.dry:
        for u in todo:
            print(u["out"], u["pages"])
        return
    work = Path(a.work or tempfile.mkdtemp(prefix="wayneocr_")); work.mkdir(parents=True, exist_ok=True)
    stage = work / "stage"; stage.mkdir(exist_ok=True)
    staged, last_commit, done_pages, done_files = [], time.time(), 0, 0
    for u in todo:
        if time.time() - t0 > a.hours * 3600:
            print("time budget used; stopping (a re-run resumes)", flush=True)
            break
        for k in range(5):
            try:
                pdf = Path(hf_hub_download(REPO, u["hf_path"], repo_type="dataset", local_dir=str(work / "dl")))
                break
            except Exception as e:
                print(f"download retry {k}: {e}", flush=True); time.sleep(30 * (k + 1))
        else:
            print(f"cannot download {u['hf_path']}; skipped", flush=True)
            continue
        n = int(re.search(r"Pages:\s+(\d+)", subprocess.run(["pdfinfo", str(pdf)], capture_output=True,
                                                             text=True).stdout).group(1))
        info = page_images(pdf)
        tmp = work / "pages"; shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir()
        t1 = time.time()
        meta = {}
        try:
            with cf.ThreadPoolExecutor(a.workers) as ex:
                for k, m in ex.map(lambda k: ocr_page(pdf, k, info, tmp), range(1, n + 1)):
                    meta[k] = m
        except Exception as e:
            print(f"{u['hf_path']}: OCR failed ({str(e)[:200]}); skipped", flush=True)
            pdf.unlink(missing_ok=True)
            continue
        (tmp / "meta.json").write_text(json.dumps(meta))
        tgz = stage / u["out"]
        tgz.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(tgz, "w:gz") as tf:
            for f in sorted(tmp.iterdir()):
                tf.add(f, arcname=f.name)
        pdf.unlink(missing_ok=True)
        shutil.rmtree(tmp, ignore_errors=True)
        done_pages += n; done_files += 1
        print(f"{u['out']}: {n} pages in {time.time() - t1:.0f} s, {tgz.stat().st_size / 1e6:.1f} MB", flush=True)
        staged.append((u["out"], tgz))
        if not a.no_upload and (len(staged) >= a.batch or time.time() - last_commit > a.batch_min * 60):
            commit(api, staged, f"wayne OCR shard {a.shard}: {len(staged)} files")
            for _, f in staged:
                f.unlink()
            staged, last_commit = [], time.time()
    if staged and not a.no_upload:
        commit(api, staged, f"wayne OCR shard {a.shard}: {len(staged)} files")
        for _, f in staged:
            f.unlink()
    print(f"shard {a.shard}: {done_files} files, {done_pages} pages OCRed in {(time.time() - t0) / 60:.0f} min",
          flush=True)


if __name__ == "__main__":
    main()
