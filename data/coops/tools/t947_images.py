"""Harvest NARA T947 card images (one microfilm frame = one side of one co-op record card) and stage them on the
public Hugging Face dataset captgouda24/newspaper-ads-data under coops/t947/images/reelNN/T947-00NN-FFFFF.jpg.

Source: each reel's whole-film PDF on NARA's catalog server
(https://catalog.archives.gov/medialz/dc-metro/rg-103/688989625/T947/T947-00NN/T947-00NN.pdf, 70-400 MB, 14.7 GB for
all 38 reels). Page n of the PDF is frame n (T947-00NN-0000n.tif, a 24 MB 300-dpi TIFF; 1.4 TB for the series), so the
PDF gives every frame for about 1% of the transfer. Its pages are mixed raster content: a 300-dpi bilevel (JBIG2)
text layer over a 100-dpi grayscale background, i.e. the typed and written text at full resolution. Each page is
rendered at 110 dpi (pdftoppm, poppler), cut to the card (the bright area inside the film border) and saved as a
grayscale JPEG at most 1500 px wide (quality 82; 50-140 KB). One reel at a time: download the PDF, render with
--procs processes, upload the reel's folder in one commit, delete everything local. Reels already complete on HF
are skipped.

  python3 -I data/coops/tools/t947_images.py <fileunits.json> <work dir> <log.csv> [--reels 21,22,...] [--procs 3]

log.csv gets one row per staged image (reel, frame, id, hf_path, w, h, bytes, crop box at 110 dpi).
Public domain: US federal records (RG 103, Bureau of Agricultural Economics); NAID 688989625.
"""
import argparse, concurrent.futures as cf, csv, glob, json, os, re, shutil, subprocess, sys, time

os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
UA = "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
URL = "https://catalog.archives.gov/medialz/dc-metro/rg-103/688989625/T947/T947-{reel:04d}/T947-{reel:04d}.pdf"
REPO = "captgouda24/newspaper-ads-data"
HF_DIR = "coops/t947/images"
MAXW = 1500
DPI = 110
ORDER = [21, 22, 23, 25, 26, 28, 30, 31, 32, 37, 38, 8, 9, 10, 11, 13, 14, 15, 20, 27, 35, 36,
         1, 2, 3, 4, 5, 6, 7, 12, 16, 17, 18, 19, 24, 29, 33, 34]


def card_crop(im, maxw=MAXW):
    """the card inside the film border (Pillow only): columns and rows of a 1/8 thumbnail more than half bright"""
    from PIL import Image
    im = im.convert("L")
    sw, sh = max(1, im.width // 8), max(1, im.height // 8)
    b = im.resize((sw, sh), Image.BOX).point(lambda v: 255 if v > 150 else 0)
    cols = list(b.resize((sw, 1), Image.BOX).getdata())
    rows = list(b.resize((1, sh), Image.BOX).getdata())
    cx = [i for i, v in enumerate(cols) if v > 127]
    ry = [i for i, v in enumerate(rows) if v > 127]
    if len(cx) < sw // 4 or len(ry) < sh // 4:
        box = (0, 0, im.width, im.height)
    else:
        p = 3
        box = (max(0, (cx[0] - p) * 8), max(0, (ry[0] - p) * 8), min(im.width, (cx[-1] + p + 1) * 8),
               min(im.height, (ry[-1] + p + 1) * 8))
    c = im.crop(box)
    if c.width > maxw:
        c = c.resize((maxw, round(c.height * maxw / c.width)), Image.LANCZOS)
    return c, box


def render_range(pdf, first, last, outdir, reel):
    """render pages first..last and crop each; returns [(frame, w, h, bytes, box)]"""
    from PIL import Image
    tmp = os.path.join(outdir, f"_r{first}")
    os.makedirs(tmp, exist_ok=True)
    subprocess.run(["pdftoppm", "-f", str(first), "-l", str(last), "-r", str(DPI), "-gray", "-jpeg", "-jpegopt",
                    "quality=95", pdf, os.path.join(tmp, "p")], check=True, capture_output=True, timeout=7200)
    out = []
    for f in sorted(glob.glob(os.path.join(tmp, "p-*.jpg"))):
        n = int(re.search(r"p-0*(\d+)\.jpg$", f).group(1))
        with Image.open(f) as im:
            c, box = card_crop(im)
        dest = os.path.join(outdir, f"T947-{reel:04d}-{n:05d}.jpg")
        c.save(dest, quality=82, optimize=True)
        out.append((n, c.width, c.height, os.path.getsize(dest), box))
        os.remove(f)
    shutil.rmtree(tmp, ignore_errors=True)
    return out


def npages(pdf):
    r = subprocess.run(["pdfinfo", pdf], capture_output=True, text=True, check=True)
    return int(re.search(r"Pages:\s+(\d+)", r.stdout).group(1))


def on_hf(api):
    have = {}
    try:
        for f in api.list_repo_tree(REPO, repo_type="dataset", path_in_repo=HF_DIR, recursive=True):
            m = re.search(r"reel(\d\d)/T947-\d{4}-\d{5}\.jpg$", getattr(f, "path", ""))
            if m:
                have[int(m.group(1))] = have.get(int(m.group(1)), 0) + 1
    except Exception as e:
        print("HF listing:", repr(e)[:200], flush=True)
    return have


def finish(api, a, reel, res, outdir, pdf, t0):
    """upload one rendered reel, log its images, delete the local files (runs while the next reel renders)"""
    t1 = time.time()
    for tries in range(6):
        try:
            api.upload_folder(folder_path=a.work, path_in_repo=HF_DIR, repo_id=REPO, repo_type="dataset",
                              allow_patterns=[f"reel{reel:02d}/*.jpg"],
                              commit_message=f"coops/t947: reel {reel}, {len(res)} card images (NARA T947, public domain)")
            break
        except Exception as e:
            print(f"reel {reel}: upload failed: {repr(e)[:300]}", flush=True)
            time.sleep(60 * (tries + 1))
    else:
        sys.exit(f"reel {reel}: upload failed repeatedly; stopping (images kept in {outdir})")
    new_log = not os.path.exists(a.log)
    with open(a.log, "a", newline="") as g:
        w = csv.writer(g)
        if new_log:
            w.writerow(["reel", "frame", "id", "hf_path", "w", "h", "jpg_bytes", "crop_box_110dpi"])
        for fr, wd, ht, nb, box in sorted(res):
            fid = f"T947-{reel:04d}-{fr:05d}"
            w.writerow([reel, fr, fid, f"{HF_DIR}/reel{reel:02d}/{fid}.jpg", wd, ht, nb, " ".join(map(str, box))])
    mb = sum(x[3] for x in res) / 1e6
    shutil.rmtree(outdir, ignore_errors=True)
    os.remove(pdf)
    print(f"reel {reel}: {len(res)} images, {mb:.0f} MB, download+render {t1 - t0:.0f} s, upload {time.time() - t1:.0f} s",
          flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("fileunits")
    ap.add_argument("work")
    ap.add_argument("log")
    ap.add_argument("--reels", default=",".join(map(str, ORDER)))
    ap.add_argument("--procs", type=int, default=3)
    a = ap.parse_args()
    from huggingface_hub import HfApi
    api = HfApi(token=os.environ.get("HF_TOKEN", "dummy"))
    frames, pdf_size = {}, {}
    for x in json.load(open(a.fileunits))["body"]["hits"]["hits"]:
        rec = x["_source"]["record"]
        tif = [d for d in rec.get("digitalObjects", []) if d["objectFilename"].endswith(".tif")]
        reel = int(re.search(r"T947-(\d{4})-", tif[0]["objectFilename"]).group(1))
        frames[reel] = len(tif)
        pdf_size[reel] = next((int(d["objectFileSize"]) for d in rec.get("digitalObjects", [])
                               if d["objectFilename"].endswith(".pdf")), 0)
    have = on_hf(api)
    os.makedirs(a.work, exist_ok=True)
    up = cf.ThreadPoolExecutor(1)
    pending = None
    for reel in [int(x) for x in a.reels.split(",") if x]:
        if have.get(reel, 0) >= frames[reel]:
            print(f"reel {reel}: {have[reel]} images on HF already", flush=True)
            continue
        t0 = time.time()
        pdf = os.path.join(a.work, f"T947-{reel:04d}.pdf")
        for tries in range(4):
            if os.path.exists(pdf) and os.path.getsize(pdf) == pdf_size[reel]:
                break
            r = subprocess.run(["curl", "-sS", "-f", "--max-time", "1800", "-A", UA, "-o", pdf, URL.format(reel=reel)],
                               capture_output=True, text=True)
            if r.returncode == 0:
                break
            print(f"reel {reel}: download failed ({r.stderr.strip()[-200:]}); retry", flush=True)
            time.sleep(60 * (tries + 1))
        else:
            print(f"reel {reel}: FAILED download", flush=True)
            continue
        n = npages(pdf)
        if n != frames[reel]:
            print(f"reel {reel}: WARNING {n} PDF pages but {frames[reel]} frames in the catalog", flush=True)
        outdir = os.path.join(a.work, f"reel{reel:02d}")
        os.makedirs(outdir, exist_ok=True)
        step = (n + a.procs - 1) // a.procs
        res = []
        with cf.ProcessPoolExecutor(a.procs) as ex:
            futs = [ex.submit(render_range, pdf, s, min(n, s + step - 1), outdir, reel) for s in range(1, n + 1, step)]
            for f in futs:
                res += f.result()
        got = {x[0] for x in res}
        for p in range(1, n + 1):          # a page the range render missed: once more on its own
            if p not in got:
                res += render_range(pdf, p, p, outdir, reel)
        if len({x[0] for x in res}) != n:
            sys.exit(f"reel {reel}: {len(res)} of {n} pages rendered; stopping (nothing uploaded)")
        if pending is not None:
            pending.result()
        pending = up.submit(finish, api, a, reel, res, outdir, pdf, t0)
    if pending is not None:
        pending.result()
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
