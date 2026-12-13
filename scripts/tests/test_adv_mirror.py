"""Tests of volunteers' adv_fetch uploads to their OWN Hugging Face dataset and the project's mirror (owner,
2026-12-13: no volunteer gets the project's write token). No network: fake HF API, fake queue folder.

  python3 scripts/tests/test_adv_mirror.py      # or: python3 -m pytest scripts/tests/test_adv_mirror.py

1. adv_scrape.ship_repo: the project's account -> captgouda24/newspaper-ads-data; anyone else -> <user>/
   newspaper-scans-shards (created public); ADV_SHIP_REPO wins.
2. fetch-block's summary lists repo, path, sha256 and size of every shipped file.
3. queue.py done (adv_fetch): the done record carries uploads + shard_repo, and a volunteer's task gets
   adv_fetch/pending/<id>.json; the project's own uploads do not.
4. adv_fetch.hf_target: no token or a read-only token -> refused before claiming (with the reason); write -> own repo.
5. adv_mirror.check_record: only well-formed portal/adv/ paths of this task's shards, never a captgouda24 repo.
6. adv_mirror.run: downloads, checks sha256 and the done list's host, uploads once into the project's dataset, moves
   pending -> mirrored; a bad sha256 is rejected (nothing uploaded); a missing file waits, then is rejected.
"""
import contextlib, gzip, hashlib, importlib.util, io, json, os, sys, tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
os.environ["QUEUE_NO_LIMITS"] = "1"
os.environ["QUEUE_CAP_HITS_FILE"] = os.path.join(tempfile.mkdtemp(), "cap_hits.json")
os.environ["QUEUE_ADV_FETCH_CAP"] = "3"
sys.path.insert(0, str(ROOT / "scripts" / "portal"))
TID = "AF_a_0123456789"
SHARD = "20261213-080000_00007_0123456789"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def load_queue(wt):
    os.environ["QUEUE_WORKTREE"] = str(wt)
    m = load(f"q_mirror_{id(wt)}", ROOT / "scripts" / "queue.py")
    m.WT = wt
    m.PUSHED = []
    m.push_change = lambda paths, msg, **k: (m.PUSHED.append((list(paths), msg)) or True)
    m.ensure_worktree = lambda: None
    m.main_commit = lambda: "abc"
    m.update_main = m.owner_notice = lambda: None
    m._MACHINE[:] = ["m-test"]
    return m


def mkwt(t):
    wt = Path(t) / "wt"
    for d in ("claims", "done", "tasks", "adv_fetch"):
        (wt / d).mkdir(parents=True)
    return wt


def quiet(f, *a, **k):
    with contextlib.redirect_stdout(io.StringIO()):
        return f(*a, **k)


class FakeApi:
    def __init__(self, name="vol", role="write", fail=False):
        self.name, self.role, self.fail = name, role, fail
        self.created, self.commits, self.files = [], [], {}

    def whoami(self):
        if self.fail:
            raise OSError("no token")
        return {"name": self.name, "auth": {"accessToken": {"role": self.role}}}

    def create_repo(self, repo, repo_type=None, private=None, exist_ok=False):
        self.created.append((repo, repo_type, private))

    def get_paths_info(self, repo, paths, repo_type=None):
        return [SimpleNamespace(path=p, lfs=SimpleNamespace(sha256=hashlib.sha256(self.files[p]).hexdigest()))
                for p in paths if p in self.files]

    def create_commit(self, repo, repo_type=None, operations=(), commit_message=""):
        assert repo == "captgouda24/newspaper-ads-data" and repo_type == "dataset"
        for o in operations:
            assert o.path_in_repo.startswith("portal/adv/")
            self.files[o.path_in_repo] = Path(o.path_or_fileobj).read_bytes()
        self.commits.append(commit_message)


def test_ship_repo():
    import huggingface_hub
    S = load("adv_scrape_m1", ROOT / "scripts" / "portal" / "adv_scrape.py")
    real = huggingface_hub.HfApi
    try:
        for name, want in (("captgouda24", "captgouda24/newspaper-ads-data"), ("vol", "vol/newspaper-scans-shards")):
            api = FakeApi(name)
            huggingface_hub.HfApi = lambda *a, **k: api
            S._ship_repo[0] = None
            os.environ.pop("ADV_SHIP_REPO", None)
            assert S.ship_repo() == want
            assert api.created == ([] if name == "captgouda24" else [(want, "dataset", False)])   # public
        api = FakeApi("vol")
        huggingface_hub.HfApi = lambda *a, **k: api
        S._ship_repo[0] = None
        os.environ["ADV_SHIP_REPO"] = "captgouda24/newspaper-ads-data"
        assert S.ship_repo() == "captgouda24/newspaper-ads-data" and api.created == []
    finally:
        huggingface_hub.HfApi = real
        os.environ.pop("ADV_SHIP_REPO", None)
    print("ok ship_repo")


def test_summary_files():
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        os.environ["ADV_SHIP_DIR"] = str(t / "hf")
        try:
            S = load("adv_scrape_m2", ROOT / "scripts" / "portal" / "adv_scrape.py")
            S.W = t / "w"
            rows = [{"unit": f"Padv_a_1_1880{m:02d}", "host": "a.advantage-preservation.com", "pub_id": "1",
                     "year": "1880", "month": str(m), "town": "A", "layer": "1"} for m in (1, 2)]
            sp = t / "sample.tsv.gz"
            with gzip.open(sp, "wt") as f:
                f.write("\t".join(rows[0]) + "\n" + "".join("\t".join(r.values()) + "\n" for r in rows))
            S.hf_done = lambda: ({}, 7)
            S.fetch_unit, S.year_count = (lambda u, pre: {"unit": u["unit"], "empty": True}), (lambda u: 1)
            sys.modules.setdefault("prelocate", SimpleNamespace())
            blk = t / "block.json"
            blk.write_text(json.dumps({"task_id": TID, "host": "a.advantage-preservation.com",
                                       "units": [r["unit"] for r in rows]}))
            assert S.fetch_block(blk, t / "res", sample_path=sp) == 0
            summ = json.loads((t / "res" / "summary.json").read_text())
            assert len(summ["files"]) == 5 and summ["repo"].startswith("local:")
            for f in summ["files"]:
                data = (t / "hf" / f["path"]).read_bytes()
                assert f["sha256"] == hashlib.sha256(data).hexdigest() and f["bytes"] == len(data)
            assert {f["path"].split("/")[2] for f in summ["files"]} == {"pages", "ocr", "regions", "done"}
        finally:
            os.environ.pop("ADV_SHIP_DIR", None)
    print("ok summary files with sha256")


def uploads(repo, files):
    return [{"repo": repo, "path": p, "sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)}
            for p, b in files.items()]


def shard_files(host="a", done=None):
    return {f"portal/adv/pages/{SHARD}.tar": b"tar-bytes",
            f"portal/adv/pages/{SHARD}.manifest.jsonl": b"{}\n",
            f"portal/adv/ocr/{SHARD}.jsonl.gz": gzip.compress(b"{}\n"),
            f"portal/adv/regions/{SHARD}.jsonl.gz": gzip.compress(b"{}\n"),
            f"portal/adv/done/{SHARD}.txt": done if done is not None else f"Padv_{host}_1_188001\tempty\n".encode()}


def claimed(q, wt):
    data = "\n".join([json.dumps({"meta": {}}), json.dumps(
        {"task_id": TID, "host": "a.advantage-preservation.com", "group": 0, "state": "Iowa", "tier": "A",
         "units": ["Padv_a_1_188001"]})]) + "\n"
    (wt / "adv_fetch" / "blocks.jsonl.gz").write_bytes(gzip.compress(data.encode()))
    quiet(q.claim_adv_fetch, SimpleNamespace(who="Ann", type="adv_fetch", pilot=False, no_status=True))


def test_done_pending():
    for repo, pending in (("vol/newspaper-scans-shards", True), ("captgouda24/newspaper-ads-data", False)):
        with tempfile.TemporaryDirectory() as t:
            wt = mkwt(t)
            q = load_queue(wt)
            claimed(q, wt)
            res = Path(t) / "res"
            res.mkdir()
            ups = uploads(repo, shard_files())
            (res / "summary.json").write_text(json.dumps({"shards": [SHARD], "issues": 0, "files": ups,
                                                          "repo": repo}))
            quiet(q.cmd_done, SimpleNamespace(who="Ann", id=TID, results=str(res), items=0, tokens=0, notes=""))
            d = json.loads((wt / "done" / f"{TID}.json").read_text())
            assert d["uploads"] == ups and d["shard_repo"] == repo
            p = wt / "adv_fetch" / "pending" / f"{TID}.json"
            assert p.exists() == pending
            if pending:
                assert json.loads(p.read_text())["uploads"] == ups
                assert f"adv_fetch/pending/{TID}.json" in q.PUSHED[-1][0]     # same commit as the done record
    print("ok done record + pending")


def test_hf_target():
    import huggingface_hub
    F = load("adv_fetch_m", ROOT / "scripts" / "portal" / "adv_fetch.py")
    real = huggingface_hub.HfApi
    os.environ.pop("ADV_SHIP_DIR", None)
    try:
        for api, ok in ((FakeApi(fail=True), False), (FakeApi(role="read"), False), (FakeApi(role="write"), True),
                        (FakeApi(role="fineGrained"), True)):
            huggingface_hub.HfApi = lambda *a, **k: api
            S = F._scrape()
            S._ship_repo[0] = None
            repo, why = F.hf_target()
            assert bool(repo) == ok, (api.role, repo, why)
            assert ok == (why == "")
            if ok:
                assert repo == "vol/newspaper-scans-shards"
            elif api.role == "read":
                assert "read-only" in why
        # work() stops before any claim without a usable token
        api = FakeApi(fail=True)
        huggingface_hub.HfApi = lambda *a, **k: api
        F.queue = lambda *a, **k: (_ for _ in ()).throw(AssertionError("claimed without a token"))
        try:
            F.work("Ann", 1)
            raise AssertionError("work did not stop")
        except SystemExit as e:
            assert "Nothing was claimed" in str(e) and "reading tasks do not need" in str(e)
    finally:
        huggingface_hub.HfApi = real
    print("ok hf_target")


def M():
    return load(f"adv_mirror_{os.urandom(3).hex()}", ROOT / "scripts" / "portal" / "adv_mirror.py")


def rec_for(repo="vol/newspaper-scans-shards", files=None):
    return {"task_id": TID, "who": "Ann", "host": "a.advantage-preservation.com", "shard_repo": repo,
            "shards": [SHARD], "uploads": uploads(repo, files or shard_files())}


def test_check_record():
    m = M()
    assert m.check_record(rec_for()) == ""
    assert "project's own" in m.check_record(rec_for("captgouda24/x"))
    assert "bad repo" in m.check_record(rec_for("../x"))
    bad = shard_files()
    bad["portal/adv/../../census_manufactures/x.txt"] = b"x"
    assert "path not allowed" in m.check_record(rec_for(files=bad))
    other = {k.replace("0123456789", "9999999999"): v for k, v in shard_files().items()}
    assert "not this task's" in m.check_record(rec_for(files=other))
    nodone = {k: v for k, v in shard_files().items() if "/done/" not in k}
    assert "no done list" in m.check_record(rec_for(files=nodone))
    r = rec_for()
    r["uploads"][0]["sha256"] = "zz"
    assert "bad sha256" in m.check_record(r)
    print("ok check_record")


def run_mirror(t, rec, files, api):
    wt = mkwt(t)
    q = load_queue(wt)
    (wt / "adv_fetch" / "pending").mkdir()
    (wt / "adv_fetch" / "pending" / f"{TID}.json").write_text(json.dumps(rec))
    m = M()
    m._q = lambda: q
    src = Path(t) / "vol"

    def download(repo, path):
        assert repo == rec["shard_repo"]
        if path not in files:
            raise FileNotFoundError(path)
        p = src / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(files[path])
        return str(p)
    return wt, q, m, download


def test_mirror_run():
    files = shard_files()
    with tempfile.TemporaryDirectory() as t:
        api = FakeApi()
        wt, q, m, dl = run_mirror(t, rec_for(files=files), files, api)
        s = m.run("GitHub Actions (adv_mirror)", download=dl, api=api, log=lambda x: None)
        assert s == {"mirrored": 1, "rejected": 0, "waiting": 0}
        assert api.files == files and len(api.commits) == 1
        assert not (wt / "adv_fetch" / "pending" / f"{TID}.json").exists()
        out = json.loads((wt / "adv_fetch" / "mirrored" / f"{TID}.json").read_text())
        assert out["status"] == "mirrored" and out["files_copied"] == 5
        # run again with the same record: files already there with the same sha256 -> nothing uploaded again
        (wt / "adv_fetch" / "pending" / f"{TID}.json").write_text(json.dumps(rec_for(files=files)))
        s = m.run("x", download=dl, api=api, log=lambda x: None)
        assert s["mirrored"] == 1 and len(api.commits) == 1
    # a file whose bytes do not match the record: rejected, nothing uploaded
    with tempfile.TemporaryDirectory() as t:
        api = FakeApi()
        bad = dict(files)
        bad[f"portal/adv/ocr/{SHARD}.jsonl.gz"] = gzip.compress(b"other\n")
        wt, q, m, dl = run_mirror(t, rec_for(files=files), bad, api)
        s = m.run("x", download=dl, api=api, log=lambda x: None)
        assert s["rejected"] == 1 and api.commits == []
        out = json.loads((wt / "adv_fetch" / "mirrored" / f"{TID}.json").read_text())
        assert out["status"] == "rejected" and ("sha256" in out["reason"] or "size" in out["reason"])
    # a done list with another host's units: rejected
    with tempfile.TemporaryDirectory() as t:
        api = FakeApi()
        f2 = shard_files(done=b"Padv_zz_1_188001\tempty\n")
        wt, q, m, dl = run_mirror(t, rec_for(files=f2), f2, api)
        assert m.run("x", download=dl, api=api, log=lambda x: None)["rejected"] == 1 and api.commits == []
    # a file not there yet: waits (tries counted), rejected after MAX_TRIES
    with tempfile.TemporaryDirectory() as t:
        api = FakeApi()
        part = {k: v for k, v in files.items() if "/pages/" not in k}
        wt, q, m, dl = run_mirror(t, rec_for(files=files), part, api)
        s = m.run("x", download=dl, api=api, log=lambda x: None)
        assert s["waiting"] == 1 and (wt / "adv_fetch" / "pending" / f"{TID}.json").exists()
        m.MAX_TRIES = 2
        s = m.run("x", download=dl, api=api, log=lambda x: None)
        assert s["rejected"] == 1 and not (wt / "adv_fetch" / "pending" / f"{TID}.json").exists()
        assert api.commits == []
    print("ok mirror run")


def test_workflow():
    import yaml
    wf = yaml.safe_load((ROOT / ".github/workflows/adv_mirror.yml").read_text())
    job = wf["jobs"]["mirror"]
    assert job["env"]["HF_TOKEN"] == "${{ secrets.HF_TOKEN }}"
    run = " ".join(s.get("run", "") for s in job["steps"])
    assert "adv_mirror.py" in run and "QUEUE_REPO_URL" in run
    sp = yaml.safe_load((ROOT / ".github/workflows/scrape_portals.yml").read_text())
    w = [s for s in sp["jobs"]["scrape"]["steps"] if s.get("id") == "work"][0]["run"]
    assert "ADV_SHIP_REPO=captgouda24/newspaper-ads-data" in w
    print("ok workflows")


if __name__ == "__main__":
    for f in (test_ship_repo, test_summary_files, test_done_pending, test_hf_target, test_check_record,
              test_mirror_run, test_workflow):
        f()
    print("all adv_mirror tests passed")
