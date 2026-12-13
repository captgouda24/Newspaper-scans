#!/usr/bin/env python3
"""Tesseract OCR of every Ord Quiz page (notes/ord_quiz.md, step 1). Runs on GitHub Actions
(.github/workflows/ord_quiz_ocr.yml, a matrix of shards), or locally at nice 19.

Work unit: a chunk of up to CHUNK consecutive pages of one monthly/yearly PDF in the PRIVATE HF dataset
captgouda24/newspaper-scans-data (ord_quiz/<year>/<stem>.pdf). Chunks are dealt round-robin over the shards in a fixed
order, so every shard gets a similar page count. A chunk whose output already exists on HF is skipped, so a re-run
resumes. Output per chunk (PRIVATE dataset only; page images never leave this machine):
  ord_quiz/ocr/<year>/<stem>_p<first:04d>-<last:04d>.tar.gz   holding p<NNNN>.hocr (word boxes, 300-dpi pixels) and
                                                               p<NNNN>.txt for each page.
Pages are rendered with pdftoppm at the scans' native 300 ppi, 1-bit, and read with tesseract (eng, --psm 3,
OMP_THREAD_LIMIT=1, `--workers` pages in parallel).

  python3 scripts/portal/ord_quiz_ocr.py --shard 0 --nshards 20 [--workers 4] [--hours 5.3] [--only 1909_03] [--dry]
"""
import argparse, concurrent.futures as cf, csv, io, os, shutil, subprocess, sys, tarfile, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPO = "captgouda24/newspaper-scans-data"
CHUNK = int(os.environ.get("ORD_OCR_CHUNK", "40"))


def chunks(csv_path):
    files = [r for r in csv.DictReader(open(csv_path)) if r["http_status"] == "200"]
    out = []
    for r in files:
        n = int(r["pages"]); stem = Path(r["hf_path"]).stem
        for a in range(1, n + 1, CHUNK):
            b = min(n, a + CHUNK - 1)
            out.append(dict(hf_path=r["hf_path"], year=r["year"], stem=stem, first=a, last=b,
                            out=f"ord_quiz/ocr/{r['year']}/{stem}_p{a:04d}-{b:04d}.tar.gz"))
    return out


def ocr_page(pdf, k, tmp):
    base = Path(tmp) / f"p{k:04d}"
    subprocess.run(["pdftoppm", "-f", str(k), "-l", str(k), "-r", "300", "-mono", "-singlefile", str(pdf), str(base)],
                   check=True, capture_output=True)
    img = base.with_suffix(".pbm")
    env = dict(os.environ, OMP_THREAD_LIMIT="1")
    r = subprocess.run(["tesseract", str(img), str(base), "--dpi", "300", "--psm", "3", "-l", "eng", "hocr", "txt"],
                       capture_output=True, env=env)
    img.unlink(missing_ok=True)
    if r.returncode:
        raise RuntimeError(f"tesseract page {k}: {r.stderr.decode()[-300:]}")
    return k


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--nshards", type=int, default=1)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2)))
    ap.add_argument("--hours", type=float, default=5.3)
    ap.add_argument("--csv", default=str(ROOT / "data/sources/ord_quiz_files.csv"))
    ap.add_argument("--work", default=None)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--dry", action="store_true", help="list this shard's chunks and stop")
    ap.add_argument("--no-upload", action="store_true", help="keep the tar.gz in --work (local test)")
    a = ap.parse_args()
    t0 = time.time()
    from huggingface_hub import HfApi, hf_hub_download
    api = HfApi()
    allc = chunks(a.csv)
    if a.only:
        allc = [c for c in allc if f"{c['stem']}" in a.only or c["stem"].replace("_year", "") in a.only]
    mine = allc[a.shard::a.nshards]
    have = set(api.list_repo_files(REPO, repo_type="dataset")) if not a.no_upload else set()
    todo = [c for c in mine if c["out"] not in have]
    print(f"shard {a.shard}/{a.nshards}: {len(mine)} chunks, {sum(c['last'] - c['first'] + 1 for c in mine)} pages; "
          f"{len(todo)} to do", flush=True)
    if a.dry:
        for c in todo:
            print(c["out"])
        return
    work = Path(a.work or tempfile.mkdtemp(prefix="ordocr_")); work.mkdir(parents=True, exist_ok=True)
    cur_pdf, cur_path = None, None
    done_pages = 0
    for c in todo:
        if time.time() - t0 > a.hours * 3600:
            print("time budget used; stopping (a re-run resumes)", flush=True)
            break
        if c["hf_path"] != cur_pdf:
            if cur_path:
                Path(cur_path).unlink(missing_ok=True)
            for k in range(5):
                try:
                    cur_path = hf_hub_download(REPO, c["hf_path"], repo_type="dataset", local_dir=str(work / "dl"))
                    break
                except Exception as e:
                    print(f"download retry {k}: {e}", flush=True); time.sleep(30 * (k + 1))
            else:
                sys.exit(f"cannot download {c['hf_path']}")
            cur_pdf = c["hf_path"]
        tmp = work / "pages"; shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir()
        t1 = time.time()
        with cf.ThreadPoolExecutor(a.workers) as ex:
            list(ex.map(lambda k: ocr_page(cur_path, k, tmp), range(c["first"], c["last"] + 1)))
        tgz = work / Path(c["out"]).name
        with tarfile.open(tgz, "w:gz") as tf:
            for f in sorted(tmp.iterdir()):
                tf.add(f, arcname=f.name)
        n = c["last"] - c["first"] + 1; done_pages += n
        print(f"{c['out']}: {n} pages in {time.time() - t1:.0f} s, {tgz.stat().st_size / 1e6:.1f} MB", flush=True)
        if not a.no_upload:
            for k in range(12):          # HF allows 128 commits/hour per repo (shared with other writers): wait it out
                try:
                    api.upload_file(path_or_fileobj=str(tgz), path_in_repo=c["out"], repo_id=REPO,
                                    repo_type="dataset", commit_message=f"ord_quiz OCR {Path(c['out']).name}")
                    break
                except Exception as e:
                    print(f"upload retry {k}: {str(e)[:200]}", flush=True); time.sleep(min(600, 30 * 2 ** k))
            else:
                sys.exit(f"cannot upload {c['out']}")
            tgz.unlink()
        shutil.rmtree(tmp, ignore_errors=True)
    if cur_path:
        Path(cur_path).unlink(missing_ok=True)
    print(f"shard {a.shard}: {done_pages} pages OCRed in {(time.time() - t0) / 60:.0f} min", flush=True)


if __name__ == "__main__":
    main()
