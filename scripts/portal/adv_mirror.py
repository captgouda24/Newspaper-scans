"""Copy volunteers' adv_fetch shards from their own Hugging Face datasets into the project's (owner, 2026-12-13:
volunteers upload without our write token). Run by .github/workflows/adv_mirror.yml with the repository's HF_TOKEN.

  python3 scripts/portal/adv_mirror.py --who "GitHub Actions (adv_mirror)" [--max-tasks 50] [--dry-run]

A volunteer's `queue.py done` for an adv_fetch task writes adv_fetch/pending/<task id>.json on queue-state: the
volunteer's dataset (shard_repo) and repo path, sha256 and size of every shard file (adv_scrape.py ship). For each:
  1. checks the record: a "<user>/<name>" repo that is not a captgouda24 one, only paths
     portal/adv/{pages,ocr,regions,done}/<time>_<n>_<task hash>.<ext> whose hash is this task's, a sha256 per file;
  2. downloads each file from the volunteer's public dataset (no token sent), checks size and sha256, and checks
     that every line of the done list is a unit of the task's host;
  3. uploads them in ONE commit to captgouda24/newspaper-ads-data at the same paths (files already there with the
     same sha256 are skipped; a different file at the same path is never overwritten);
  4. moves the record to adv_fetch/mirrored/<task id>.json (status "mirrored", or "rejected" with the reason when
     a check fails; a file not downloadable yet is retried on later runs, "rejected" after MAX_TRIES).
Only portal/adv/ of captgouda24/newspaper-ads-data is ever written; nothing else (never census_manufactures/ or
another repo). The scrape jobs' stage_new.sh (and this workflow) then stage the copied shards as any other.
"""
import argparse, hashlib, importlib.util, json, os, re, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TARGET = "captgouda24/newspaper-ads-data"
OWNER = TARGET.split("/")[0]
MAX_TRIES = 12            # runs (every 30 min: ~6 h) a record may wait for its files before it is rejected
MAX_BYTES = 2 * 1024 ** 3     # per file
REPO_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}/[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
PATH_RE = re.compile(r"^portal/adv/(pages|ocr|regions|done)/(\d{8}-\d{6}_\d{5}_([A-Za-z0-9]{1,10}))"
                     r"\.(tar|manifest\.jsonl|jsonl\.gz|txt)$")
KIND_EXT = {"pages": ("tar", "manifest.jsonl"), "ocr": ("jsonl.gz",), "regions": ("jsonl.gz",), "done": ("txt",)}


def _q():
    name = "adv_mirror_queue"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "queue.py")
        m = importlib.util.module_from_spec(spec)
        sys.modules[name] = m
        spec.loader.exec_module(m)
    return sys.modules[name]


def task_tag(tid):
    """The shard-name suffix adv_scrape.fetch_block gives a task's shards (SHARD_TAG)."""
    return re.sub(r"[^A-Za-z0-9]", "", tid.split("_")[-1])[:10]


def check_record(rec):
    """The reason the pending record cannot be mirrored, or "" if it is well formed."""
    tid, repo, ups = rec.get("task_id") or "", rec.get("shard_repo") or "", rec.get("uploads") or []
    if not re.match(r"^AF_[A-Za-z0-9_-]+$", tid):
        return f"bad task id {tid!r}"
    if not REPO_RE.match(repo) or ".." in repo:
        return f"bad repo {repo!r}"
    if repo.split("/")[0].lower() == OWNER.lower():
        return f"repo {repo} is the project's own (nothing to mirror)"
    if not ups:
        return "no uploads"
    seen, shards = set(), {}
    for u in ups:
        if u.get("repo") != repo:
            return f"upload in another repo ({u.get('repo')!r})"
        p = u.get("path") or ""
        m = PATH_RE.match(p)
        if not m or m.group(4) not in KIND_EXT[m.group(1)]:
            return f"path not allowed: {p!r}"
        if m.group(3) != task_tag(tid):
            return f"shard {m.group(2)} is not this task's (tag {task_tag(tid)})"
        if not re.match(r"^[0-9a-f]{64}$", str(u.get("sha256", ""))):
            return f"bad sha256 for {p}"
        if not isinstance(u.get("bytes"), int) or not 0 <= u["bytes"] <= MAX_BYTES:
            return f"bad size for {p}"
        if p in seen:
            return f"path twice: {p}"
        seen.add(p)
        shards.setdefault(m.group(2), set()).add(p)
    for sh, ps in shards.items():
        if f"portal/adv/done/{sh}.txt" not in ps:
            return f"shard {sh} has no done list"
    return ""


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def host_unit_prefix(host):
    return f"Padv_{(host or '').split('.')[0]}_"


def fetch_and_verify(rec, work, download=None):
    """Download every file of the record into `work` and verify it. Returns ({path: local file}, "") or
    (None, reason); reason starts with "retry:" when the files may simply not be there yet."""
    if download is None:
        from huggingface_hub import hf_hub_download

        def download(repo, path):
            return hf_hub_download(repo, path, repo_type="dataset", token=False, local_dir=work)
    got = {}
    for u in rec["uploads"]:
        try:
            f = Path(download(rec["shard_repo"], u["path"]))
        except Exception as e:
            return None, f"retry: {u['path']} not downloadable ({type(e).__name__}: {str(e)[:150]})"
        if f.stat().st_size != u["bytes"]:
            return None, f"size of {u['path']} is {f.stat().st_size}, the record says {u['bytes']}"
        if sha256_file(f) != u["sha256"]:
            return None, f"sha256 of {u['path']} does not match the done record"
        if u["path"].startswith("portal/adv/done/"):
            pre = host_unit_prefix(rec.get("host"))
            bad = [l for l in f.read_text(errors="replace").splitlines() if l.strip() and not l.startswith(pre)]
            if bad:
                return None, f"done list {u['path']} has units of another host ({bad[0][:60]!r})"
        got[u["path"]] = f
    return got, ""


def existing(api, paths):
    """{path: sha256 or ""} of the given paths that already exist in the target dataset."""
    out = {}
    try:
        for info in api.get_paths_info(TARGET, list(paths), repo_type="dataset"):
            lfs = getattr(info, "lfs", None)
            out[info.path] = (getattr(lfs, "sha256", "") if lfs else "") or ""
    except Exception:
        pass
    return out


def upload(rec, got, api=None):
    """One commit of the verified files into TARGET; files already there with the same sha256 are skipped. Returns
    (n uploaded, "") or (0, reason)."""
    from huggingface_hub import HfApi, CommitOperationAdd
    api = api or HfApi()
    want = {u["path"]: u["sha256"] for u in rec["uploads"]}
    have = existing(api, want)
    ops = []
    for p, f in got.items():
        if p in have:
            h = have[p] or hashlib.sha256(Path(api.hf_hub_download(TARGET, p, repo_type="dataset")).read_bytes()
                                          ).hexdigest()
            if h != want[p]:
                return 0, f"{p} already exists in {TARGET} with other content"
            continue
        if not p.startswith("portal/adv/"):
            return 0, f"refusing path {p}"
        ops.append(CommitOperationAdd(p, str(f)))
    if ops:
        api.create_commit(TARGET, repo_type="dataset", operations=ops,
                          commit_message=f"portal/adv: mirror {rec['task_id']} ({len(ops)} files) from "
                                         f"{rec['shard_repo']} (sha256 checked)")
    return len(ops), ""


def run(who, max_tasks=50, dry=False, download=None, api=None, log=print):
    q = _q()
    q.ensure_worktree()
    pdir = q.WT / q.ADV_DIR / "pending"
    if not pdir.exists():
        log("adv_mirror: nothing pending")
        return {"mirrored": 0, "rejected": 0, "waiting": 0}
    stats = {"mirrored": 0, "rejected": 0, "waiting": 0}
    for f in sorted(pdir.iterdir(), key=lambda x: x.name)[:max_tasks]:
        if not f.name.endswith(".json"):
            continue
        rec = q.read_json(f) or {}
        tid = rec.get("task_id") or f.stem
        prev = q.read_json(q.WT / q.ADV_DIR / "mirror_tries" / f.name) or {}
        why = check_record(rec) if rec.get("task_id") == f.stem else f"record names {rec.get('task_id')!r}"
        n = 0
        with tempfile.TemporaryDirectory(prefix="adv_mirror_") as work:
            if not why:
                got, why = fetch_and_verify(rec, work, download)
                if got is not None and not dry:
                    try:
                        n, why = upload(rec, got, api)
                    except Exception as e:
                        why = f"retry: upload to {TARGET} failed ({type(e).__name__}: {str(e)[:150]})"
        tries = int(prev.get("tries", 0)) + 1
        if why.startswith("retry:") and tries < MAX_TRIES:
            stats["waiting"] += 1
            log(f"adv_mirror: {tid} waits ({why}; try {tries})")
            if dry:
                continue
            (q.WT / q.ADV_DIR / "mirror_tries").mkdir(parents=True, exist_ok=True)
            (q.WT / q.ADV_DIR / "mirror_tries" / f.name).write_text(json.dumps({"tries": tries, "last": why}))
            q.push_change([f"{q.ADV_DIR}/mirror_tries/{f.name}"], f"queue: adv_mirror {tid} waits (try {tries})")
            continue
        status = "rejected" if why else "mirrored"
        stats[status] += 1
        log(f"adv_mirror: {tid} {status}" + (f": {why}" if why else f" ({n} files copied from {rec.get('shard_repo')})"))
        if dry:
            continue
        out = dict(rec, status=status, reason=why, mirrored_at=q.now().isoformat(), by=who, files_copied=n,
                   target=TARGET)
        (q.WT / q.ADV_DIR / "mirrored").mkdir(parents=True, exist_ok=True)
        (q.WT / q.ADV_DIR / "mirrored" / f.name).write_text(json.dumps(out, indent=1))
        f.unlink()
        paths = [f"{q.ADV_DIR}/mirrored/{f.name}", f"{q.ADV_DIR}/pending/{f.name}"]
        t = q.WT / q.ADV_DIR / "mirror_tries" / f.name
        if t.exists():
            t.unlink()
            paths.append(f"{q.ADV_DIR}/mirror_tries/{f.name}")
        if not q.push_change(paths, f"queue: adv_mirror {tid} {status}"):
            log(f"adv_mirror: push of {tid} failed; the next run sees it pending again (the copy is idempotent)")
            q.ensure_worktree()
    log(f"adv_mirror: {stats}")
    return stats


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--who", default="GitHub Actions (adv_mirror)")
    ap.add_argument("--max-tasks", type=int, default=50)
    ap.add_argument("--dry-run", action="store_true", help="download and verify only: no upload, no queue change")
    a = ap.parse_args()
    s = run(a.who, a.max_tasks, a.dry_run)
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as fh:
            fh.write(f"mirrored={s['mirrored']}\n")


if __name__ == "__main__":
    main()
