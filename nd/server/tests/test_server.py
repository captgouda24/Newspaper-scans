import csv
import io
import json
import tarfile
import time
import zipfile

import pytest

from conftest import (ADMIN, KANSAS, TASKS_CSV, add_worker, auth, build_archive, claim, needs_data, sql, submit,
                      summary_for)


# ---------------------------------------------------------------- auth and public pages

def test_public_pages(client, env):
    assert client.get("/healthz").json() == {"ok": True}
    r = client.get("/")
    assert r.status_code == 200 and "invite token" in r.text and 'href="/results"' in r.text
    assert client.get("/install.sh").status_code == 404
    (env / "dl").mkdir(parents=True)
    (env / "dl" / "install.sh").write_text("#!/bin/sh\necho hi\n")
    r = client.get("/install.sh")
    assert r.status_code == 200 and "echo hi" in r.text


def test_token_auth_and_revoke(client, con, env):
    assert client.get("/api/hello").status_code == 401
    assert client.get("/api/hello", headers=auth("nope")).status_code == 401
    tok = add_worker(con, "alice")
    r = client.get("/api/hello", headers=auth(tok))
    assert r.status_code == 200
    j = r.json()
    assert j["worker"] == "alice" and j["models"] == [] and j["worker_version_min"] == "0.1.0"
    assert j["settings"] == {"pieces": 2, "stretch_tasks": 5}
    # token stored hashed only
    assert tok not in str(sql(env, "SELECT * FROM workers"))
    from ndserver.admin import main
    main(["revoke", "alice"])
    assert client.get("/api/hello", headers=auth(tok)).status_code == 401


def test_hello_lists_models(client, con, env):
    tok = add_worker(con, "alice")
    (env / "dl").mkdir(parents=True)
    models = [{"name": "dun", "path": "models/dun.tar", "sha256": "ab" * 32, "bytes": 123}]
    (env / "dl" / "models.json").write_text(json.dumps(models))
    assert client.get("/api/hello", headers=auth(tok)).json()["models"] == models


def test_admin_disabled_without_token(client, monkeypatch):
    monkeypatch.delenv("ND_ADMIN_TOKEN")
    assert client.get("/admin").status_code == 404
    assert client.get("/admin?key=x").status_code == 404
    assert client.get("/admin/export.zip").status_code == 404


def test_admin_requires_key(client):
    assert client.get("/admin").status_code == 401
    assert client.get("/admin?key=wrong").status_code == 401
    assert client.get(f"/admin?key={ADMIN}").status_code == 200
    assert client.get("/admin", headers=auth(ADMIN)).status_code == 200


# ---------------------------------------------------------------- downloads

def test_dl_range_and_traversal(client, con, env):
    tok = add_worker(con, "alice")
    (env / "dl" / "models").mkdir(parents=True)
    blob = bytes(range(256)) * 40
    (env / "dl" / "models" / "m.bin").write_bytes(blob)
    assert client.get("/dl/models/m.bin").status_code == 401
    r = client.get("/dl/models/m.bin", headers=auth(tok))
    assert r.status_code == 200 and r.content == blob and r.headers["accept-ranges"] == "bytes"
    r = client.get(f"/dl/models/m.bin?token={tok}", headers={"Range": "bytes=100-199"})
    assert r.status_code == 206 and r.content == blob[100:200]
    assert r.headers["content-range"] == f"bytes 100-199/{len(blob)}"
    r = client.get("/dl/models/m.bin", headers={**auth(tok), "Range": "bytes=10000-"})
    assert r.status_code == 206 and r.content == blob[10000:]
    r = client.get("/dl/models/m.bin", headers={**auth(tok), "Range": "bytes=-5"})
    assert r.content == blob[-5:]
    assert client.get("/dl/models/m.bin", headers={**auth(tok), "Range": f"bytes={len(blob)}-"}).status_code == 416
    # traversal: the database sits one level above dl/
    for p in ("/dl/..%2Fnd.sqlite3", "/dl/models/..%2F..%2Fnd.sqlite3", "/dl/%2e%2e/nd.sqlite3", "/dl//etc/passwd"):
        assert client.get(p, headers=auth(tok)).status_code == 404, p
    assert client.get("/dl/models/missing.bin", headers=auth(tok)).status_code == 404


# ---------------------------------------------------------------- load-tasks

@needs_data
def test_load_tasks_chains(con, capsys):
    from ndserver import db
    from ndserver.admin import main
    main(["load-tasks", str(TASKS_CSV), "--editions", "1905-01,1910-01"])
    out = capsys.readouterr().out
    n_chains, n_tasks, n_str = con.execute(
        "SELECT (SELECT COUNT(*) FROM chains), (SELECT COUNT(*) FROM tasks), (SELECT COUNT(*) FROM stretches)").fetchone()
    print(out)
    assert f"loaded {n_chains} chains, {n_tasks} tasks, {n_str} stretches" in out
    # 1905-01 has 560 dun tasks (12 replicates), 1910-01 has 648 (19 replicates)
    assert n_tasks == (560 - 12) + (648 - 19)
    assert 100 < n_chains < 300
    assert n_str == sum((r[0] + 4) // 5 for r in con.execute("SELECT n_tasks FROM chains"))
    # every chain: one loc_id and state, consecutive images
    for c in con.execute("SELECT * FROM chains"):
        ts = con.execute("SELECT * FROM tasks WHERE chain_id=? ORDER BY idx", (c["id"],)).fetchall()
        assert len(ts) == c["n_tasks"]
        for a, b in zip(ts, ts[1:]):
            assert b["first_image"] == a["last_image"] + 1
    # the 1910 Kansas chain starts at image 327 and is 14 tasks long
    k = con.execute("SELECT * FROM chains WHERE loc_id='jan1910v167p1' AND state_hint='KANSAS'").fetchone()
    assert k["n_tasks"] == 14
    assert con.execute("SELECT first_image FROM tasks WHERE chain_id=? AND idx=0", (k["id"],)).fetchone()[0] == 327
    # loading the same edition again adds nothing
    r = db.load_tasks(con, str(TASKS_CSV), {"1910-01"}, 5)
    assert r["chains"] == 0 and r["skipped_editions"] == ["1910-01"]


# ---------------------------------------------------------------- claiming

@needs_data
def test_claim_order_and_reclaim(client, con):
    from ndserver import db
    db.load_tasks(con, str(TASKS_CSV), {"1910-01"}, 5)
    a, b = add_worker(con, "a"), add_worker(con, "b")
    c1 = claim(client, a)
    first = con.execute("SELECT c.*, t.first_image FROM chains c JOIN tasks t ON t.chain_id=c.id AND t.idx=0 "
                        "ORDER BY c.id LIMIT 1").fetchone()
    assert c1["loc_id"] == first["loc_id"] and c1["state_hint"] == first["state_hint"]
    assert c1["first_image"] == first["first_image"]
    assert c1["last_image"] == first["first_image"] + 2 * min(5, first["n_tasks"]) - 1
    assert c1["per_task"] == 2 and c1["carry_town"] is None and c1["lease_seconds"] == 3600
    s = con.execute("SELECT * FROM stretches WHERE id=?", (c1["stretch_id"],)).fetchone()
    assert s["start_idx"] == 0
    # second worker: another chain
    c2 = claim(client, b)
    assert c2["stretch_id"] != c1["stretch_id"]
    ch = lambda sid: con.execute("SELECT chain_id FROM stretches WHERE id=?", (sid,)).fetchone()[0]
    assert ch(c2["stretch_id"]) != ch(c1["stretch_id"])
    # same worker again: same stretch
    assert claim(client, a)["stretch_id"] == c1["stretch_id"]


def test_old_worker_waits(client, con):
    tok = add_worker(con, "a")
    j = claim(client, tok, version="0.0.9")
    assert j["wait_seconds"] > 0 and "update" in j["reason"]


def test_no_work_waits(client, con):
    tok = add_worker(con, "a")
    j = claim(client, tok)
    assert "stretch_id" not in j and j["wait_seconds"] == 300


@needs_data
def test_heartbeat_and_expiry(client, con, env, kansas_csv):
    from ndserver import db
    db.load_tasks(con, str(kansas_csv), {"1910-01"}, 5)
    a, b = add_worker(con, "a"), add_worker(con, "b")
    c = claim(client, a)
    sid = c["stretch_id"]
    sql(env, "UPDATE stretches SET lease_until=? WHERE id=?", time.time() + 10, sid)
    r = client.post("/api/heartbeat", json={"stretch_id": sid, "tasks_done": 2, "note": "page 335"}, headers=auth(a))
    assert r.json() == {"ok": True, "cancel": False}
    lease, done, note = sql(env, "SELECT lease_until, tasks_done, note FROM stretches WHERE id=?", sid)[0]
    assert lease > time.time() + 3000 and done == 2 and note == "page 335"
    # only one stretch of the chain can be out: b waits
    assert "wait_seconds" in claim(client, b)
    # lease runs out -> b gets the same stretch, a is told to cancel
    sql(env, "UPDATE stretches SET lease_until=? WHERE id=?", time.time() - 1, sid)
    assert claim(client, b)["stretch_id"] == sid
    r = client.post("/api/heartbeat", json={"stretch_id": sid, "tasks_done": 3}, headers=auth(a))
    assert r.json() == {"ok": True, "cancel": True}
    assert submit(client, a, sid, b"x", {}).status_code == 409


# ---------------------------------------------------------------- submit

@needs_data
def test_submit_advances_chain_and_carries(client, con, env, kansas_csv):
    from ndserver import db
    r = db.load_tasks(con, str(kansas_csv), {"1910-01"}, 5)
    assert (r["chains"], r["tasks"], r["stretches"]) == (1, 10, 2)
    a, b = add_worker(con, "a"), add_worker(con, "b")
    c = claim(client, a)
    assert (c["first_image"], c["last_image"]) == (331, 340)
    first5 = KANSAS[:5]
    summ = summary_for(first5)
    r = submit(client, a, c["stretch_id"], build_archive(first5), summ)
    assert r.status_code == 200 and r.json() == {"ok": True}
    stored = env / "results" / str(c["stretch_id"]) / "1"
    assert (stored / KANSAS[0] / "rows.csv").is_file() and (stored / "run_log.jsonl").is_file()
    assert sql(env, "SELECT next_index FROM chains")[0][0] == 5
    # resubmitting is refused: the stretch is done
    assert submit(client, a, c["stretch_id"], build_archive(first5), summ).status_code == 409
    # next stretch of the chain goes to b, with the carry from a's summary
    n = claim(client, b)
    assert (n["first_image"], n["last_image"]) == (341, 350)
    assert n["carry_town"] == summ["carry_town"] and n["carry_city"] == summ["carry_city"]
    sub = sql(env, "SELECT rows, hard_errors, review_lines FROM submissions")[0]
    assert sub[0] == sum(t["rows"] for t in summ["tasks"]) and sub[1] == 5 and sub[2] == 50
    # admin page shows the worker and progress
    page = client.get(f"/admin?key={ADMIN}").text
    assert "1910-01" in page and ">a<" in page and "5/10" in page


@needs_data
@pytest.mark.parametrize("case", ["missing_task", "bad_header", "not_gzip", "traversal", "symlink", "absolute",
                                  "too_many_files", "bad_summary"])
def test_submit_rejects_malformed(client, con, env, kansas_csv, case):
    from ndserver import db
    db.load_tasks(con, str(kansas_csv), {"1910-01"}, 5)
    a = add_worker(con, "a")
    sid = claim(client, a)["stretch_id"]
    summ = summary_for(KANSAS[:5])
    if case == "missing_task":
        data = build_archive(KANSAS[:5], drop=KANSAS[2])
    elif case == "bad_header":
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tf:
            for t in KANSAS[:5]:
                body = b"firm,town\nx,y\n"
                ti = tarfile.TarInfo(f"{t}/rows.csv"); ti.size = len(body)
                tf.addfile(ti, io.BytesIO(body))
        data = buf.getvalue()
    elif case == "not_gzip":
        data = b"this is not an archive"
    else:
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tf:
            for t in KANSAS[:5]:
                tf.add(f"/tmp/sm/e2e/{t}/rows.csv", arcname=f"{t}/rows.csv")
            if case == "traversal":
                ti = tarfile.TarInfo("../evil.txt"); ti.size = 1
                tf.addfile(ti, io.BytesIO(b"x"))
            elif case == "absolute":
                ti = tarfile.TarInfo("/tmp/evil.txt"); ti.size = 1
                tf.addfile(ti, io.BytesIO(b"x"))
            elif case == "symlink":
                ti = tarfile.TarInfo("link"); ti.type = tarfile.SYMTYPE; ti.linkname = "/etc/passwd"
                tf.addfile(ti)
            elif case == "too_many_files":
                for i in range(400):
                    ti = tarfile.TarInfo(f"junk/{i}.txt"); ti.size = 0
                    tf.addfile(ti, io.BytesIO(b""))
        data = buf.getvalue()
    if case == "bad_summary":
        r = client.post(f"/api/submit/{sid}", headers=auth(a),
                        files={"results": ("r.tar.gz", build_archive(KANSAS[:5]), "application/gzip")},
                        data={"summary": "not json"})
    else:
        r = submit(client, a, sid, data, summ)
    assert r.status_code == 400, (case, r.text)
    assert sql(env, "SELECT next_index FROM chains")[0][0] == 0
    assert sql(env, "SELECT status FROM stretches WHERE id=?", sid)[0][0] == "leased"
    assert not (env / "results").exists() or not any((env / "results").iterdir())
    assert not (env.parent / "evil.txt").exists()


# ---------------------------------------------------------------- failures

@needs_data
def test_fail_three_times_parks(client, con, env, kansas_csv):
    from ndserver import db
    db.load_tasks(con, str(kansas_csv), {"1910-01"}, 5)
    a = add_worker(con, "a")
    for i in range(3):
        c = claim(client, a)
        assert "stretch_id" in c
        assert client.post(f"/api/fail/{c['stretch_id']}", json={"reason": f"boom {i}"},
                           headers=auth(a)).json() == {"ok": True}
    st, fails, err = sql(env, "SELECT status, failures, last_error FROM stretches WHERE id=?", c["stretch_id"])[0]
    assert (st, fails, err) == ("parked", 3, "boom 2")
    # chain is blocked: nothing to claim
    assert "wait_seconds" in claim(client, a)
    assert "Requeue" in client.get(f"/admin?key={ADMIN}").text
    r = client.post(f"/admin/requeue/{c['stretch_id']}", headers=auth(ADMIN))
    assert r.json() == {"ok": True}
    assert claim(client, a)["stretch_id"] == c["stretch_id"]


# ---------------------------------------------------------------- verification

@needs_data
def test_verification(client, con, env, kansas_csv, monkeypatch):
    from ndserver import db
    monkeypatch.setenv("ND_VERIFY_RATE", "1")
    db.load_tasks(con, str(kansas_csv), {"1910-01"}, 5)
    a, b = add_worker(con, "a"), add_worker(con, "b")
    c = claim(client, a)
    first5 = KANSAS[:5]
    assert submit(client, a, c["stretch_id"], build_archive(first5), summary_for(first5)).status_code == 200
    v = sql(env, "SELECT id, verify_of, status FROM stretches WHERE kind='verify'")
    assert len(v) == 1 and v[0][1] == c["stretch_id"]
    # a never gets its own verification; it gets the chain's next stretch
    n = claim(client, a)
    assert n["stretch_id"] != v[0][0] and n["first_image"] == 341
    # b gets the verification, with the carry the original was given (none: start of chain)
    vb = claim(client, b)
    assert vb["stretch_id"] == v[0][0] and (vb["first_image"], vb["last_image"]) == (331, 340)
    assert vb["carry_town"] is None
    assert submit(client, b, vb["stretch_id"], build_archive(first5), summary_for(first5)).status_code == 200
    assert sql(env, "SELECT next_index FROM chains")[0][0] == 5  # unchanged by the verification
    agreement = sql(env, "SELECT agreement FROM submissions WHERE stretch_id=?", vb["stretch_id"])[0][0]
    assert agreement == pytest.approx(1.0)
    assert (env / "results" / str(vb["stretch_id"]) / "1" / KANSAS[0] / "rows.csv").is_file()
    assert "100.0%" in client.get(f"/admin?key={ADMIN}").text
    # export holds only the original
    z = zipfile.ZipFile(io.BytesIO(client.get(f"/admin/export.zip?key={ADMIN}").content))
    man = list(csv.DictReader(io.StringIO(z.read("manifest.csv").decode())))
    assert [m["task"] for m in man] == first5 and {m["worker"] for m in man} == {"a"}


# ---------------------------------------------------------------- export

@needs_data
def test_export_zip(client, con, env, kansas_csv):
    from ndserver import db
    db.load_tasks(con, str(kansas_csv), {"1910-01"}, 5)
    a = add_worker(con, "a")
    for part in (KANSAS[:5], KANSAS[5:]):
        c = claim(client, a)
        r = submit(client, a, c["stretch_id"], build_archive(part), summary_for(part))
        assert r.status_code == 200, r.text
    r = client.get("/admin/export.zip", headers=auth(ADMIN))
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert z.testzip() is None
    names = set(z.namelist())
    for t in KANSAS:
        for f in ("rows.csv", "review.csv", "check_report.txt", "carry.json"):
            assert f"{t}/{f}" in names
    assert z.read(f"{KANSAS[3]}/rows.csv") == open(f"/tmp/sm/e2e/{KANSAS[3]}/rows.csv", "rb").read()
    man = list(csv.DictReader(io.StringIO(z.read("manifest.csv").decode())))
    assert list(man[0].keys()) == ["task", "stretch_id", "worker", "submitted_at", "rows", "hard_errors",
                                   "review_lines"]
    assert [m["task"] for m in man] == KANSAS
    assert man[-1]["rows"] == "0"  # 0349: real empty rows.csv (no firms on the page)
    assert int(man[0]["rows"]) == summary_for(KANSAS[:1])["tasks"][0]["rows"]
    assert sql(env, "SELECT next_index, n_tasks FROM chains")[0] == (10, 10)
    assert "wait_seconds" in claim(client, a)
    assert client.get("/admin/api/tasks").status_code == 401
    lst = client.get("/admin/api/tasks", headers=auth(ADMIN)).json()["tasks"]
    assert [t["task"] for t in lst] == KANSAS and lst[0]["worker"] == "a" and lst[0]["trace"] is False
    assert client.get("/admin/api/tasks?loc=nosuch", headers=auth(ADMIN)).json()["tasks"] == []
    r = client.get(f"/admin/api/task/{KANSAS[3]}/rows.csv", headers=auth(ADMIN))
    assert r.status_code == 200 and r.content == open(f"/tmp/sm/e2e/{KANSAS[3]}/rows.csv", "rb").read()
    assert client.get(f"/admin/api/task/{KANSAS[3]}/trace.json.gz", headers=auth(ADMIN)).status_code == 404
    assert client.get(f"/admin/api/task/{KANSAS[3]}/run_log.jsonl", headers=auth(ADMIN)).status_code == 404
    assert client.get(f"/admin/api/task/nosuch/rows.csv", headers=auth(ADMIN)).status_code == 404


def test_results_page_is_public(client, env):
    (env / "pages" / "samples").mkdir(parents=True)
    (env / "pages" / "samples" / "a.jpg").write_bytes(b"jpg")
    (env / "pages" / "samples.json").write_text(json.dumps([dict(
        img="a.jpg", w=10, h=20, edition="1905-01", state="IOWA", image=3, side="L", column=1, segment=2,
        rows=[["ADEL", "T", "Smith & Co.", "Gro.", "G", "3", ""]])]))
    r = client.get("/results")
    assert r.status_code == 200 and "Smith &amp; Co." in r.text and "spot check" in r.text
    assert client.get("/results/img/a.jpg").content == b"jpg"
    assert client.get("/results/img/..%2Fsamples.json").status_code == 404
    assert client.get("/results/img/missing.jpg").status_code == 404


def test_report_page_is_public(client, env):
    d = env / "pages" / "report"
    d.mkdir(parents=True)
    (d / "a.jpg").write_bytes(b"jpg")
    r = client.get("/report")
    assert r.status_code == 200 and "Fine-tuning the two readers" in r.text and "__" not in r.text
    (d / "symbols.html").write_text("<p>symbols note</p>")
    assert "symbols note" in client.get("/report").text
    assert client.get("/report/img/a.jpg").content == b"jpg"
    assert client.get("/report/img/symbols.html").status_code == 404


def test_check_pages(client, env):
    d = env / "pages" / "check"
    d.mkdir(parents=True)
    r1, r2 = dict(name="A", trade="Gro", cap="K", cred="4"), dict(name="B", trade="Gro", cap="K", cred="4")
    (d / "items.json").write_text(json.dumps([dict(id="c001", r1=r1, r2=r2, edition="1910-01", town="X", w=10, h=5)]))
    (d / "key.json").write_text(json.dumps({"c001": dict(kept=1, opus_blind_match="1", opus_choice="2")}))
    (d / "c001.jpg").write_bytes(b"jpg")
    assert client.get("/check").status_code == 404                       # no key file yet
    (d / "access_key.txt").write_text("sesame\n")
    assert client.get("/check").status_code == 404 and client.get("/check?k=wrong").status_code == 404
    assert "Which reading" in client.get("/check?k=sesame").text
    assert client.get("/check/items?k=sesame&who=me").json()["answers"] == {}
    assert client.post("/check/answer?k=sesame", json=dict(item="c001", who="me", answer="5")).status_code == 400
    assert client.post("/check/answer?k=sesame", json=dict(item="nope", who="me", answer="1")).status_code == 400
    assert client.post("/check/answer?k=sesame", json=dict(item="c001", who="me", answer="2")).status_code == 200
    assert client.post("/check/answer?k=sesame", json=dict(item="c001", who="me", answer="1")).status_code == 200
    assert client.get("/check/items?k=sesame&who=me").json()["answers"] == {"c001": "1"}
    assert client.post("/check/answer?k=sesame", json=dict(item="c001", who="me", answer="typed")).status_code == 400
    fix = dict(name="C", trade="Gro", cap="K", cred="4")
    assert client.post("/check/answer?k=sesame", json=dict(item="c001", who="you", answer="typed", correction=fix)).status_code == 200
    assert client.get("/check/items?k=sesame&who=you").json()["corrections"] == {"c001": fix}
    assert "typed the reading" in client.get("/check/summary?k=sesame").text and "class=bars" in client.get("/check/summary?k=sesame").text
    s = client.get("/check/summary?k=sesame").text
    assert "Reviewer: me (1 lines answered)" in s and "Pipeline" in s and "kept" not in client.get("/check/items?k=sesame&who=me").text
    assert client.get("/check/img/c001.jpg").content == b"jpg"
    assert "/check/export.csv?k=sesame" in s and client.get("/check/export.csv").status_code == 404
    x = client.get("/check/export.csv?k=sesame")
    assert x.headers["content-type"].startswith("text/csv") and len(x.text.strip().splitlines()) == 3 and ",me,1," in x.text
    assert client.get("/check/img/key.json").status_code == 404
