#!/usr/bin/env python3
"""Stage the bluebook_routes page images on the public Hugging Face dataset, so readers fetch them from HF (fast,
no per-machine pacing) and archive.org only as a fallback (scripts/maps/bluebook_tasks.py _page_bytes).

  python3 scripts/maps/bluebook_stage_hf.py --tiers 1,2 --scratch /tmp/bbstage [--dry-run]

For each Blue Book volume with open tasks (data/maps/bluebook_shards.csv), in tier order:
  1. the volume's PDF: the copy already on HF (maps/bluebook/<id>.pdf), else archive.org's "Text PDF" of the item
     (one download, md5-checked, the project's User-Agent), which is then also uploaded to maps/bluebook/<id>.pdf;
  2. the leaf -> PDF page offset: archive.org's page image n<leaf> is compared with the rendered PDF pages around it
     (two sample leaves, one request a second); archive.org PDFs hold the same access pages as the page viewer, so
     the offset is 1 (n<leaf> = PDF page leaf + 1), but it is checked for every volume, and a volume that does not
     match is skipped;
  3. every leaf a task reads (core + extra), rendered from the PDF at 1600 px wide, greyscale JPEG (quality 75),
     uploaded in one commit to maps/bluebook/pages/<archive_id>/n<leaf>.jpg;
  4. a row in data/maps/bluebook_hf_pages.csv (archive_id, pages, bytes, pdf source, offset, date).
A volume already listed in that CSV is skipped (rerun to resume). Local files are deleted after each volume.
Then `--set-queue` writes hf_dir into the queue's bluebook_routes index (tasks not yet claimed) and pushes it with
queue.py push_change.

Newly staged volumes (data/maps/bluebook_new_volumes.csv, sharded by 32_bluebook_shards.py --append into
data/maps/bluebook_shards_append.csv) need no archive.org page images:

  python3 scripts/maps/bluebook_stage_hf.py --shards data/maps/bluebook_shards_append.csv --tiers 1,2,3,4

their PDF is the one at the volume's hf_path (e.g. maps/bluebook/OfficialAutomobileBlueBook_1921-01.pdf), and that
PDF is authoritative: leaf = PDF page - 1 (offset 1, the same rule the append shards were cut by), so step 2 is
skipped for them. --offset N forces an offset for every volume of the run (no archive.org check); --check-offset
runs step 2 even for the newly staged volumes.

Nothing else in the dataset is touched: uploads go only under maps/bluebook/, and nothing is ever deleted there.
"""
import argparse, csv, datetime as dt, gzip, hashlib, importlib.util, io, json, os, re, shutil, subprocess, sys, time
import urllib.request
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
ROOT = Path(__file__).resolve().parents[2]
SHARDS = ROOT / "data" / "maps" / "bluebook_shards.csv"
STAGED = ROOT / "data" / "maps" / "bluebook_hf_pages.csv"
NEW_VOLUMES = ROOT / "data" / "maps" / "bluebook_new_volumes.csv"
REPO = "captgouda24/newspaper-ads-data"
PREFIX = "maps/bluebook"
UA = "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
STAGED_COLS = ["archive_id", "hf_dir", "pages", "bytes", "pdf", "offset", "match", "staged_at"]
WIDTH, QUALITY = 1600, 75
_last = [0.0]


def get(url, dest=None, tries=4):
    """GET with the project's User-Agent, at most one archive.org request a second; to a file when dest is given"""
    err = None
    for i in range(tries):
        if "archive.org" in url:
            wait = 1.0 - (time.time() - _last[0])
            if wait > 0:
                time.sleep(wait)
            _last[0] = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=300) as r:
                if dest is None:
                    return r.read()
                with open(str(dest) + ".part", "wb") as f:
                    shutil.copyfileobj(r, f, 1 << 20)
                os.replace(str(dest) + ".part", dest)
                return dest
        except Exception as e:      # 5xx, timeouts: back off
            err = e
            if getattr(e, "code", None) in (403, 404):
                break
            time.sleep(10 * (i + 1))
    raise RuntimeError(f"{url}: {err}")


def volumes(tiers, shards=None):
    """[(archive_id, min tier, sorted leaves)] of the volumes with tasks in these tiers, tier order"""
    leaves, tier = {}, {}
    rows = [r for p in (shards or [SHARDS]) for r in csv.DictReader(open(p, encoding="utf-8"))]
    for r in rows:
        if int(r["tier"]) not in tiers:
            continue
        a = r["archive_id"]
        leaves.setdefault(a, set()).update(int(x) for x in re.findall(r"\d+", r["leaves"] + " " + r["extra_leaves"]))
        tier[a] = min(tier.get(a, 9), int(r["tier"]))
    return [(a, tier[a], sorted(leaves[a])) for a in sorted(leaves, key=lambda a: (tier[a], a))]


def new_volumes():
    """{identifier: row} of data/maps/bluebook_new_volumes.csv (the PDFs already on HF, with their hf_path)"""
    if not NEW_VOLUMES.exists():
        return {}
    return {r["identifier"]: r for r in csv.DictReader(open(NEW_VOLUMES, encoding="utf-8"))}


def staged():
    if not STAGED.exists():
        return {}
    return {r["archive_id"]: r for r in csv.DictReader(open(STAGED, encoding="utf-8"))}


def api():
    from huggingface_hub import HfApi
    return HfApi(token=os.environ.get("HF_TOKEN", "dummy"))     # the session proxy supplies the real token


def hf_has(path):
    try:
        return api().file_exists(REPO, path, repo_type="dataset")
    except Exception:
        return False


def pdf_paths(a, nv=None):
    """the HF paths to try for a volume's PDF: its hf_path in bluebook_new_volumes.csv, then maps/bluebook/<id>.pdf"""
    nv = new_volumes() if nv is None else nv
    out = []
    if (nv.get(a) or {}).get("hf_path"):
        out.append(nv[a]["hf_path"])
    if f"{PREFIX}/{a}.pdf" not in out:
        out.append(f"{PREFIX}/{a}.pdf")
    return out


def get_pdf(a, scratch, nv=None):
    """(local pdf path, source text, uploaded?)"""
    pdf = scratch / f"{a}.pdf"
    for hp in pdf_paths(a, nv):
        if hf_has(hp):
            get(f"https://huggingface.co/datasets/{REPO}/resolve/main/{hp}", pdf)
            want = ((nv or {}).get(a) or {}).get("md5")
            if want and hashlib.md5(pdf.read_bytes()).hexdigest() != want:
                raise RuntimeError(f"{a}: md5 mismatch for HF {hp}")
            return pdf, f"hf:{hp}", False
    files = json.loads(get(f"https://archive.org/metadata/{a}/files"))["result"]
    cand = [f for f in files if f["name"].endswith(".pdf") and f.get("format") in ("Text PDF", "Image Container PDF")]
    cand.sort(key=lambda f: f.get("format") != "Text PDF")
    if not cand:
        raise RuntimeError(f"{a}: no PDF on archive.org")
    f = cand[0]
    get(f"https://archive.org/download/{a}/{urllib.request.quote(f['name'])}", pdf)
    md5 = hashlib.md5(pdf.read_bytes()).hexdigest()
    if f.get("md5") and md5 != f["md5"]:
        raise RuntimeError(f"{a}: md5 mismatch for {f['name']}")
    return pdf, f"archive.org:{f['name']}", True


def render(pdf, first, last, out_prefix, width=WIDTH, quality=QUALITY):
    subprocess.run(["nice", "-n", "19", "pdftoppm", "-f", str(first), "-l", str(last), "-scale-to-x", str(width),
                    "-scale-to-y", "-1", "-gray", "-jpeg", "-jpegopt", f"quality={quality}", str(pdf),
                    str(out_prefix)], check=True, capture_output=True)


def _small(img):
    from PIL import Image
    im = Image.open(img).convert("L").resize((60, 100))
    px = list(im.tobytes())
    m = sum(px) / len(px)
    v = [p - m for p in px]
    n = sum(x * x for x in v) ** 0.5 or 1.0
    return [x / n for x in v]


def corr(a, b):
    return sum(x * y for x, y in zip(a, b))


def find_offset(a, pdf, leaves, scratch):
    """the PDF page offset (page = leaf + offset) checked on two sample leaves, and the match scores"""
    picks = [leaves[len(leaves) // 3], leaves[2 * len(leaves) // 3]]
    best = []
    for lf in picks:
        ia = scratch / f"ia_{lf}.jpg"
        ia.write_bytes(get(f"https://archive.org/download/{a}/page/n{lf}_w800.jpg"))
        ref = _small(ia)
        sc = {}
        for off in (0, 1, 2):
            p = lf + off
            render(pdf, p, p, scratch / f"off{off}", width=600)
            f = next(scratch.glob(f"off{off}-*.jpg"))
            sc[off] = corr(ref, _small(f))
            f.unlink()
        ia.unlink()
        off = max(sc, key=sc.get)
        best.append((off, sc[off], sorted(sc.values())[-2]))
    offs = {b[0] for b in best}
    ok = len(offs) == 1 and all(s > 0.8 and s - s2 > 0.05 for _, s, s2 in best)
    return (offs.pop() if ok else None), best


def offset_rule(a, nv, offset=None, check=False):
    """(offset, match text) when the offset is fixed without archive.org page images, else (None, None): --offset,
    or a newly staged volume whose HF PDF is authoritative (leaf = page - 1)"""
    if offset is not None:
        return offset, f"forced offset {offset}"
    if a in nv and nv[a].get("hf_path") and not check:
        return 1, "hf pdf authoritative (leaf = page - 1)"
    return None, None


def stage_volume(a, leaves, scratch, dry=False, offset=None, check=False):
    scratch.mkdir(parents=True, exist_ok=True)
    nv = new_volumes()
    pdf, src, fresh = get_pdf(a, scratch, nv)
    npages = int(re.search(r"Pages:\s+(\d+)", subprocess.run(["pdfinfo", str(pdf)], capture_output=True,
                                                             text=True).stdout).group(1))
    off, rule = offset_rule(a, nv, offset, check)
    best = []
    if off is None:
        off, best = find_offset(a, pdf, leaves, scratch)
    if off is None:
        pdf.unlink()
        raise RuntimeError(f"{a}: leaf/page offset not certain: {best}")
    out = scratch / a
    out.mkdir(exist_ok=True)
    # consecutive leaves in one pdftoppm call
    runs, cur = [], [leaves[0]]
    for lf in leaves[1:]:
        if lf == cur[-1] + 1:
            cur.append(lf)
        else:
            runs.append(cur)
            cur = [lf]
    runs.append(cur)
    for run in runs:
        first, last = run[0] + off, min(run[-1] + off, npages)
        if first > npages:
            continue
        render(pdf, first, last, out / "p")
        for f in out.glob("p-*.jpg"):
            pg = int(f.stem.split("-")[1])
            f.rename(out / f"n{pg - off}.jpg")
    jpgs = sorted(out.glob("n*.jpg"))
    nbytes = sum(f.stat().st_size for f in jpgs)
    hf_dir = f"{PREFIX}/pages/{a}"
    if not dry:
        A = api()
        if fresh:
            A.upload_file(path_or_fileobj=str(pdf), path_in_repo=f"{PREFIX}/{a}.pdf", repo_id=REPO, repo_type="dataset",
                          commit_message=f"maps/bluebook: {a}.pdf (archive.org, public domain)")
        A.upload_folder(folder_path=str(out), path_in_repo=hf_dir, repo_id=REPO, repo_type="dataset",
                        allow_patterns=["n*.jpg"], commit_message=f"maps/bluebook/pages: {a} ({len(jpgs)} leaves, "
                        f"greyscale {WIDTH}px, from the archive.org PDF)")
    row = {"archive_id": a, "hf_dir": hf_dir, "pages": len(jpgs), "bytes": nbytes,
           "pdf": src + (" (uploaded to " + f"{PREFIX}/{a}.pdf)" if fresh else ""), "offset": off,
           "match": rule or ";".join(f"{s:.3f}/{s2:.3f}" for _, s, s2 in best), "staged_at": dt.date.today().isoformat()}
    shutil.rmtree(out)
    pdf.unlink()
    return row


def set_queue(who):
    """hf_dir into the queue's bluebook_routes index rows of the staged volumes; pushed with queue.py push_change"""
    st = staged()
    spec = importlib.util.spec_from_file_location("newspaper_queue_bbstage", ROOT / "scripts" / "queue.py")
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    q.ensure_worktree()
    rel = "tasks/sources/index_bluebook_routes.tsv.gz"
    for attempt in range(5):
        q.sync()
        p = Path(str(q.WT / rel))
        rows = list(csv.DictReader(io.StringIO(gzip.decompress(p.read_bytes()).decode("utf-8")), delimiter="\t"))
        cols = list(rows[0].keys())
        n = 0
        for r in rows:
            P = json.loads(r["params_json"])
            want = st.get(r["archive_id"], {}).get("hf_dir", "")
            if want and P.get("hf_dir") != want:
                P["hf_dir"] = want
                r["params_json"] = json.dumps(P, separators=(",", ":"))
                n += 1
        if not n:
            print("queue index already up to date")
            return True
        buf = io.StringIO()
        buf.write("\t".join(cols) + "\n")
        for r in rows:
            buf.write("\t".join(r[c] for c in cols) + "\n")
        p.write_bytes(gzip.compress(buf.getvalue().encode("utf-8"), mtime=0))
        if q.push_change([rel], f"queue: {who}: hf_dir for {n} bluebook_routes tasks (page images staged on HF "
                                f"maps/bluebook/pages/)"):
            print(f"PUSHED hf_dir for {n} tasks")
            return True
        time.sleep(30)
    return False


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tiers", default="1,2")
    ap.add_argument("--scratch", default="/tmp/bbstage")
    ap.add_argument("--only", help="comma-separated archive ids")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--set-queue", action="store_true", help="write hf_dir into the queue index and push it")
    ap.add_argument("--who", default="bluebook_stage_hf")
    ap.add_argument("--shards", help="comma-separated shard CSVs (default data/maps/bluebook_shards.csv), e.g. "
                                     "data/maps/bluebook_shards_append.csv")
    ap.add_argument("--offset", type=int, help="leaf -> PDF page offset for every volume (skips the archive.org check)")
    ap.add_argument("--check-offset", action="store_true",
                    help="check the offset on archive.org page images even for newly staged volumes")
    a = ap.parse_args(argv)
    if a.set_queue:
        sys.exit(0 if set_queue(a.who) else 1)
    tiers = {int(x) for x in a.tiers.split(",")}
    only = set(a.only.split(",")) if a.only else None
    shards = [Path(x) for x in a.shards.split(",")] if a.shards else None
    for aid, tier, leaves in volumes(tiers, shards):
        if aid in staged() or (only and aid not in only):     # re-read: another run may have staged it
            continue
        t0 = time.time()
        try:
            row = stage_volume(aid, leaves, Path(a.scratch) / aid, a.dry_run, a.offset, a.check_offset)
        except Exception as e:
            print(f"{aid}: FAILED {e}", flush=True)
            continue
        if not a.dry_run:
            new = not STAGED.exists()
            with open(STAGED, "a", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=STAGED_COLS)
                if new:
                    w.writeheader()
                w.writerow(row)
        print(f"{aid} (tier {tier}): {row['pages']} pages, {row['bytes'] / 1e6:.0f} MB, offset {row['offset']} "
              f"({row['match']}), {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main()
