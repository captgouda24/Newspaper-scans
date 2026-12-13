"""Tests of the cooperative Advantage fetch (queue task type adv_fetch, 2026-12-13): scripts/queue.py claim --type
adv_fetch / adv-signal / adv-publish / done, scripts/portal/adv_fetch.py and adv_scrape.py fetch-block. No network:
fake queue folders (and, for the race test, a local bare git repository as the queue branch's remote).

  python3 scripts/tests/test_adv_fetch.py

1. The global cap: at most ADV_FETCH_CAP open adv_fetch claims across everyone (default 5 since 2026-12-13, ~1.7
   requests/s at a fixed 3 s each; tested at 3 via QUEUE_ADV_FETCH_CAP);
   a claim beyond it is refused (CLAIM CAP, counted like the claim-cap hits and recorded with the next done record).
2. One open claim per host; a claim expires ADV_FETCH_STALE_MIN minutes after its last heartbeat (other types keep
   their hours); a finished or released claim frees its slot and host.
3. Two machines racing for the last slot (or the same host) conflict on push: only one gets it (real git).
4. adv-signal (429 / 503 / slow): releases the claim, pauses every claim for everyone with doubling back-off, logs
   the signal; claims are refused while paused.
5. done records of adv_fetch tasks carry the shard names.
6. Blocks: per host, consecutive units in fetch order up to the request budget, stable ids; rest-of-month units keep
   their first issue and usual pages; fetch-block rebuilds them from the sample.
7. strict_get: fixed 3 s pace, honest User-Agent; 429, 503, slow, no answer, 403, challenge and a redirect off the
   platform raise Signal; redirects within the platform are followed.
8. fetch-block: a signal ships what was fetched, writes summary.json and signal.json, exits 75.
"""
import contextlib, datetime as dt, gzip, importlib.util, io, json, os, subprocess, sys, tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
os.environ["QUEUE_NO_LIMITS"] = "1"
os.environ["QUEUE_CAP_HITS_FILE"] = os.path.join(tempfile.mkdtemp(), "cap_hits.json")
os.environ["QUEUE_ADV_FETCH_CAP"] = "3"     # the cap logic is tested at 3; the default (5) in test_default_cap


def load_queue(wt, real_git=False):
    os.environ["QUEUE_WORKTREE"] = str(wt)
    spec = importlib.util.spec_from_file_location(f"q_af_{id(wt)}_{real_git}", ROOT / "scripts" / "queue.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    if not real_git:
        m.WT = wt
        m.push_change = lambda paths, msg, **k: (m.PUSHED.append((list(paths), msg)) or True)
        m.ensure_worktree = lambda: None
        m.main_commit = lambda: "abc"
        m._MACHINE[:] = ["m-test"]
    m.PUSHED = []
    return m


def mkwt(t):
    wt = Path(t) / "wt"
    for d in ("claims", "done", "tasks", "adv_fetch"):
        (wt / d).mkdir(parents=True)
    return wt


def blocks_file(wt, blocks):
    data = "\n".join([json.dumps({"meta": {"published_at": "2026-12-13T00:00:00+00:00"}})] +
                     [json.dumps(b) for b in blocks]) + "\n"
    (wt / "adv_fetch" / "blocks.jsonl.gz").write_bytes(gzip.compress(data.encode()))


def B(tid, host):
    return {"task_id": tid, "host": f"{host}.advantage-preservation.com", "group": 0, "state": "Nebraska",
            "tier": "A", "units": [f"Padv_{host}_1_188001"]}


def quiet(f, *a):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        r = f(*a)
    return r, out.getvalue()


A = lambda who="Ann": SimpleNamespace(who=who, type="adv_fetch", pilot=False, no_status=True)


def test_cap_and_hosts():
    with tempfile.TemporaryDirectory() as t:
        wt = mkwt(t)
        q = load_queue(wt)
        assert q.ADV_FETCH_CAP == 3
        blocks_file(wt, [B("AF_a_1", "a"), B("AF_a_2", "a"), B("AF_b_1", "b"), B("AF_c_1", "c"), B("AF_d_1", "d")])
        got = [quiet(q.claim_adv_fetch, A(w))[0] for w in ("Ann", "Bob", "Actions")]
        assert [g["claimed"] for g in got] == ["AF_a_1", "AF_b_1", "AF_c_1"]      # AF_a_2: host a is being fetched
        assert sorted(g["slot"] for g in got) == [0, 1, 2]
        rec = json.loads((wt / "claims" / "AF_a_1.json").read_text())
        assert rec["type"] == "adv_fetch" and rec["host"] == "a.advantage-preservation.com" and rec["params"]["units"]
        paths = q.PUSHED[0][0]
        assert paths == ["claims/AF_a_1.json", "adv_fetch/slots/0.json", "adv_fetch/hosts/a.json"]
        # the cap: a fourth client is refused and the hit is counted for its next done record
        r, out = quiet(q.claim_adv_fetch, A("Cy"))
        assert r is None and "CLAIM CAP" in out and '"cap": 3' in out
        h = q.pending_cap_hits()
        assert h["scope"] == "adv_fetch" and h["held"] == 3
        # finishing one frees its slot: the next claim gets slot 0 and host a's second block
        (wt / "done" / "AF_a_1.json").write_text("{}")
        r, _ = quiet(q.claim_adv_fetch, A("Cy"))
        assert r["claimed"] == "AF_a_2" and r["slot"] == 0
        # a release (claim file gone) frees it as well, and the released block is the first open one again
        (wt / "claims" / "AF_b_1.json").unlink()
        r, _ = quiet(q.claim_adv_fetch, A("Dee"))
        assert r["claimed"] == "AF_b_1" and r["slot"] == 1 and r["params"]["host"].startswith("b.")
        # nothing left that is not on a busy host
        r, out = quiet(q.claim_adv_fetch, A("Eve"))
        assert r is None and "CLAIM CAP" in out
    print("ok cap and hosts")


def test_default_cap():
    """Owner, 2026-12-13: 5 clients at a fixed 3 s each (~1.7 requests/s at the server), the Actions job included."""
    sv = os.environ.pop("QUEUE_ADV_FETCH_CAP")
    try:
        with tempfile.TemporaryDirectory() as t:
            q = load_queue(mkwt(t))
            assert q.ADV_FETCH_CAP == 5
    finally:
        os.environ["QUEUE_ADV_FETCH_CAP"] = sv
    sys.path.insert(0, str(ROOT / "scripts" / "portal"))
    import adv_scrape as S
    assert S.BLOCK_PACE == 3.0
    assert abs(5 / S.BLOCK_PACE - 1.67) < 0.01
    import yaml
    wf = yaml.safe_load((ROOT / ".github/workflows/scrape_portals.yml").read_text())
    run = [s for s in wf["jobs"]["scrape"]["steps"] if s.get("id") == "work"][0]["run"]
    adv = run[run.index("adv)"):run.index(";;", run.index("adv)"))]
    assert "adv_fetch.py work" in adv and "adv_scrape.py fetch " not in adv and "--min-pace" not in adv
    print("ok default cap 5, fixed 3 s, Actions is a capped client")


def test_expiry_and_cap_constant():
    with tempfile.TemporaryDirectory() as t:
        wt = mkwt(t)
        q = load_queue(wt)
        old = lambda m: (q.now() - dt.timedelta(minutes=m)).isoformat()
        assert q.claim_state({"type": "adv_fetch", "claimed_at": old(30)}) == "claimed"
        assert q.claim_state({"type": "adv_fetch", "claimed_at": old(50)}) == "stale"
        assert q.claim_state({"type": "adv_fetch", "claimed_at": old(300), "heartbeat": old(10)}) == "claimed"
        assert q.claim_state({"type": "market_local", "claimed_at": old(50)}) == "claimed"     # others: hours
        blocks_file(wt, [B("AF_a_1", "a"), B("AF_b_1", "b"), B("AF_c_1", "c"), B("AF_d_1", "d")])
        for w in ("Ann", "Bob", "Cy"):
            quiet(q.claim_adv_fetch, A(w))
        # Ann's machine died: no heartbeat for 50 minutes -> her slot and host are free; her block is claimed again
        c = json.loads((wt / "claims" / "AF_a_1.json").read_text())
        c["claimed_at"] = old(50)
        (wt / "claims" / "AF_a_1.json").write_text(json.dumps(c))
        r, _ = quiet(q.claim_adv_fetch, A("Dee"))
        assert r["claimed"] == "AF_a_1" and r["slot"] == 0
        assert json.loads((wt / "claims" / "AF_a_1.json").read_text())["who"] == "Dee"
    with tempfile.TemporaryDirectory() as t:
        os.environ["QUEUE_ADV_FETCH_CAP"] = "5"
        try:
            wt = mkwt(t)
            q = load_queue(wt)
            assert q.ADV_FETCH_CAP == 5
            blocks_file(wt, [B(f"AF_{h}_1", h) for h in "abcdef"])
            got = [quiet(q.claim_adv_fetch, A(f"P{i}"))[0] for i in range(6)]
            assert [bool(g) for g in got] == [True] * 5 + [False]
        finally:
            os.environ["QUEUE_ADV_FETCH_CAP"] = "3"
    print("ok expiry and cap constant")


def test_pause_and_signal():
    with tempfile.TemporaryDirectory() as t:
        wt = mkwt(t)
        q = load_queue(wt)
        blocks_file(wt, [B("AF_a_1", "a"), B("AF_b_1", "b")])
        quiet(q.claim_adv_fetch, A("Ann"))
        sig = SimpleNamespace(who="Ann", id="AF_a_1", code="429", seconds=0.8, url="https://a.advantage-preservation.com/x",
                              retry_after=0.0)
        quiet(q.cmd_adv_signal, sig)
        assert not (wt / "claims" / "AF_a_1.json").exists()                     # released
        p = json.loads((wt / "adv_fetch" / "pause.json").read_text())
        mins = (dt.datetime.fromisoformat(p["until"]) - q.now()).total_seconds() / 60
        assert p["level"] == 0 and 14 < mins <= 15 and p["code"] == "429"
        assert "429" in (wt / "adv_fetch" / "signals.csv").read_text()
        assert "adv_fetch signal 429" in (wt / "released" / "log.csv").read_text()
        assert set(q.PUSHED[-1][0]) >= {"adv_fetch/pause.json", "adv_fetch/signals.csv", "claims/AF_a_1.json"}
        assert q.pending_cap_hits()["scope"] == "adv_signal_429"
        # everyone's claims are refused while paused
        r, out = quiet(q.claim_adv_fetch, A("Bob"))
        assert r is None and "ADV PAUSE" in out and "paused_until" in out
        # a second signal within 6 h doubles the pause; Retry-After longer than that wins; 403 pauses the longest
        assert q.adv_pause_after(p, "503")[0] == 1 and q.adv_pause_after(p, "503")[1] == 30
        assert q.adv_pause_after(p, "slow", retry_after=3600)[1] == 60
        assert q.adv_pause_after(p, "403")[1] == q.ADV_PAUSE_MAX_MIN
        assert q.adv_pause_after({**p, "level": 9}, "503")[1] == q.ADV_PAUSE_MAX_MIN
        old = {**p, "at": (q.now() - dt.timedelta(hours=7)).isoformat(), "level": 4}
        assert q.adv_pause_after(old, "503") == (0, 15)                          # reset after 6 h
        # the pause ends: claims go on
        p["until"] = (q.now() - dt.timedelta(minutes=1)).isoformat()
        (wt / "adv_fetch" / "pause.json").write_text(json.dumps(p))
        r, _ = quiet(q.claim_adv_fetch, A("Bob"))
        assert r["claimed"] == "AF_a_1"
    print("ok pause and signal")


def test_done_record_has_shards():
    with tempfile.TemporaryDirectory() as t:
        wt = mkwt(t)
        q = load_queue(wt)
        q.update_main = q.owner_notice = lambda: None
        blocks_file(wt, [B("AF_a_1", "a")])
        quiet(q.claim_adv_fetch, A("Ann"))
        res = Path(t) / "res"
        res.mkdir()
        (res / "summary.json").write_text(json.dumps({"shards": ["20261213-080000_00210_abc"], "issues": 31}))
        q.note_cap_hit("adv_fetch", 3, 3, 3, 3)
        quiet(q.cmd_done, SimpleNamespace(who="Ann", id="AF_a_1", results=str(res), items=31, tokens=0, notes=""))
        d = json.loads((wt / "done" / "AF_a_1.json").read_text())
        assert d["shards"] == ["20261213-080000_00210_abc"] and d["type"] == "adv_fetch" and d["items"] == 31
        assert d["claim_cap"]["scope"] == "adv_fetch"                            # cap hits recorded like the others
        assert (wt / "results" / "adv_fetch" / "AF_a_1" / "summary.json").exists()
    print("ok done record")


def git(*a, cwd=None):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, check=True).stdout


def test_race_real_git():
    """Two machines, each with an up-to-date view showing one free slot, claim at once: the second push conflicts
    on the slot file, the claim retries from the branch, sees the cap full and refuses."""
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        bare = t / "remote.git"
        git("init", "-q", "--bare", str(bare))
        seed = t / "seed"
        git("init", "-q", "-b", "queue-state", str(seed))
        for d in ("claims", "done", "adv_fetch"):
            (seed / d).mkdir()
            (seed / d / ".keep").write_text("")
        blocks_file(seed, [B("AF_a_1", "a"), B("AF_b_1", "b"), B("AF_c_1", "c")])
        git("-c", "user.name=t", "-c", "user.email=t@t", "add", "-A", cwd=seed)
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "seed", cwd=seed)
        git("push", "-q", str(bare), "queue-state", cwd=seed)
        os.environ.update(QUEUE_REPO_URL=str(bare), QUEUE_FULL_CHECKOUT="1", QUEUE_ADV_FETCH_CAP="1")
        try:
            q1 = load_queue(t / "m1" / "wt", real_git=True)
            q2 = load_queue(t / "m2" / "wt", real_git=True)
            for q in (q1, q2):
                q.write_status = lambda *a, **k: None
                q.time.sleep = lambda s: None
                q.ensure_worktree()
            # both machines read the branch now (one free slot), then both claim
            r2_view = q2.adv_blocks()
            assert len(r2_view) == 3
            r1, _ = quiet(q1.claim_adv_fetch, A("Ann"))
            assert r1["claimed"] == "AF_a_1"
            calls, real = [], q2.push_change      # m2's view is from before m1's push: its first try conflicts
            q2.push_change = lambda paths, msg, **k: (calls.append(paths) or real(paths, msg, **k))
            r2, out = quiet(q2.claim_adv_fetch, A("Bob"))
            assert calls and calls[0][1] == "adv_fetch/slots/0.json"
            assert r2 is None and "CLAIM CAP" in out, out
            # on the branch: exactly one open claim
            q1.sync()
            assert sorted(p.name for p in Path(t / "m1" / "wt" / "claims").glob("AF_*.json")) == ["AF_a_1.json"]
        finally:
            os.environ["QUEUE_ADV_FETCH_CAP"] = "3"
            for k in ("QUEUE_REPO_URL", "QUEUE_FULL_CHECKOUT"):
                os.environ.pop(k, None)
    print("ok race (real git)")


def load_mod(name, path):
    sys.path.insert(0, str(ROOT / "scripts" / "portal"))
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_blocks():
    F = load_mod("adv_fetch_t", ROOT / "scripts" / "portal" / "adv_fetch.py")
    u = lambda h, i, g=0: {"unit": f"Padv_{h}_1_18{i:04d}", "host": f"{h}.advantage-preservation.com", "group": g,
                           "state": "Iowa"}
    todo = [("A", u("a", i)) for i in range(50)] + [("B", u("b", 1)), ("W", dict(u("a", 99), unit="Padv_a_1_189912_rest",
                                                                                 first_issue="Padv_a_1_189912_18991203",
                                                                                 usual_pages="2,3"))]
    bl = F.make_blocks(todo, budget=480)
    assert [b["host"].split(".")[0] for b in bl] == ["a", "a", "b"]   # 40 units of a, a's other 10 and its rest, b
    assert len(bl[0]["units"]) == 40 and bl[0]["est_requests"] == 480 and bl[0]["tier"] == "A"
    assert bl[1]["units"][-1] == {"unit": "Padv_a_1_189912_rest", "first_issue": "Padv_a_1_189912_18991203",
                                  "usual_pages": "2,3"} and bl[1]["tier"] == "AW" and len(bl[1]["units"]) == 11
    assert bl[0]["task_id"].startswith("AF_a_") and F.make_blocks(todo)[0]["task_id"] == bl[0]["task_id"]
    assert len(F.make_blocks(todo, max_blocks=2)) == 2
    S = load_mod("adv_scrape_t", ROOT / "scripts" / "portal" / "adv_scrape.py")
    rows = [dict(u("a", 99), unit="Padv_a_1_189912", pub_id="1", year="1899", month="12", layer="1"),
            dict(u("a", 1), unit="Padv_a_1_180001")]
    got = S.block_units({"units": ["Padv_a_1_180001", bl[1]["units"][-1], "Padv_gone"]}, rows)
    assert [t for t, _ in got] == ["M", "W"] and got[1][1]["first_issue"].endswith("18991203")
    assert got[1][1]["layer"] == "5" and got[1][1]["year"] == "1899"
    assert F.last_json('note\n{"a": 1}') == {"a": 1} and F.last_json('{"b": 2}') == {"b": 2}
    print("ok blocks")


def fake_curl(S, answers):
    """Patch adv_scrape's subprocess.run / time with canned curl answers [(body, code, redirect, seconds)]."""
    calls, clock = [], [1000.0]

    def run(cmd, capture_output=True):
        body, code, loc, secs = answers.pop(0)
        calls.append((clock[0], cmd))
        clock[0] += secs
        return subprocess.CompletedProcess(cmd, 0, body + f"\n{code} {loc}".encode(), b"")
    S.subprocess = SimpleNamespace(run=run, CompletedProcess=subprocess.CompletedProcess)
    S.time = SimpleNamespace(time=lambda: clock[0], sleep=lambda s: clock.__setitem__(0, clock[0] + s))
    S.U._last[0] = 0.0
    return calls


def test_strict_get():
    S = load_mod("adv_scrape_t2", ROOT / "scripts" / "portal" / "adv_scrape.py")
    calls = fake_curl(S, [(b"%PDF-1.4 x", "200", "", 0.5), (b"<html>ok</html>", "200", "", 0.4)])
    assert S.strict_get("https://a.advantage-preservation.com/viewer/GetPdfFile?1").startswith(b"%PDF")
    S.strict_get("https://a.advantage-preservation.com/x")
    assert calls[1][0] - calls[0][0] >= 3.0                                  # fixed 3 s pace
    cmd = calls[0][1]
    assert cmd[cmd.index("-A") + 1] == "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
    assert "-L" not in cmd and "-sL" not in cmd
    cases = [([(b"", "429", "", 0.3)], "429"), ([(b"", "503", "", 0.3)], "503"),
             ([(b"<html>x</html>", "200", "", 12.0)], "slow"), ([(b"", "000", "", 60.0)], "timeout"),
             ([(b"", "403", "", 0.2)], "403"),
             ([(b"<!DOCTYPE html><div class=challenge-platform>", "200", "", 0.3)], "challenge"),
             ([(b"", "301", "https://x.historyarchives.online/", 0.2)], "moved"),
             ([(b"", "502", "", 0.2)] * 3, "502")]
    for ans, want in cases:
        fake_curl(S, list(ans))
        try:
            S.strict_get("https://a.advantage-preservation.com/x")
            raise AssertionError(f"no signal for {want}")
        except S.Signal as e:
            assert e.code == want, (e.code, want)
    calls = fake_curl(S, [(b"", "302", "https://a.advantage-preservation.com/search?x", 0.2), (b"<html>r</html>", "200", "", 0.2)])
    assert S.strict_get("https://a.advantage-preservation.com/x") == b"<html>r</html>" and len(calls) == 2
    fake_curl(S, [(b"", "404", "", 0.2)])
    assert S.strict_get("https://a.advantage-preservation.com/x") is None
    print("ok strict_get")


def test_fetch_block_signal():
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        os.environ["ADV_SHIP_DIR"] = str(t / "hf")
        try:
            S = load_mod("adv_scrape_t3", ROOT / "scripts" / "portal" / "adv_scrape.py")
            S.W = t / "w"
            rows = [{"unit": f"Padv_a_1_1880{m:02d}", "host": "a.advantage-preservation.com", "pub_id": "1",
                     "year": "1880", "month": str(m), "town": "A", "layer": "1"} for m in (1, 2, 3)]
            sp = t / "sample.tsv.gz"
            with gzip.open(sp, "wt") as f:
                f.write("\t".join(rows[0]) + "\n" + "".join("\t".join(r.values()) + "\n" for r in rows))
            S.hf_done = lambda: ({"Padv_a_1_188001": "empty"}, 7)
            n = [0]

            def fu(u, pre):
                n[0] += 1
                if n[0] == 2:
                    raise S.Signal("503", 0.4, "https://a.advantage-preservation.com/viewer/GetPdfFile?9", 120)
                return {"unit": u["unit"], "empty": True}
            S.fetch_unit, S.year_count = fu, lambda u: 1
            sys.modules.setdefault("prelocate", SimpleNamespace())
            blk = t / "block.json"
            blk.write_text(json.dumps({"task_id": "AF_a_0123456789", "host": "a.advantage-preservation.com",
                                       "units": [r["unit"] for r in rows]}))
            rc = S.fetch_block(blk, t / "res", sample_path=sp)
            assert rc == 75
            summ = json.loads((t / "res" / "summary.json").read_text())
            sig = json.loads((t / "res" / "signal.json").read_text())
            assert sig["code"] == "503" and sig["retry_after"] == 120
            assert summ["units_fetched"] == 1 and summ["units_left"] == 1 and summ["stopped"] == "signal"
            assert len(summ["shards"]) == 1 and summ["shards"][0].endswith("_00007_0123456789")
            done = (t / "hf" / "portal" / "adv" / "done" / f"{summ['shards'][0]}.txt").read_text()
            assert done == "Padv_a_1_188002\tempty\n"
        finally:
            os.environ.pop("ADV_SHIP_DIR", None)
    print("ok fetch-block signal")


if __name__ == "__main__":
    for f in (test_cap_and_hosts, test_default_cap, test_expiry_and_cap_constant, test_pause_and_signal, test_done_record_has_shards,
              test_race_real_git, test_blocks, test_strict_get, test_fetch_block_signal):
        f()
    print("all adv_fetch tests passed")
