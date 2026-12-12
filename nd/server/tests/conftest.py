import csv
import io
import json
import sqlite3
import tarfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

TASKS_CSV = Path("/tmp/qs/tasks/tasks.csv")
E2E = Path("/tmp/sm/e2e")
ADMIN = "admin-secret"
# The ten tasks with real results in /tmp/sm/e2e: images 331-350 of the 1910 Kansas pages.
KANSAS = [f"Djan1910v167p1_{i:04d}" for i in range(331, 350, 2)]

needs_data = pytest.mark.skipif(not (TASKS_CSV.is_file() and (E2E / KANSAS[0]).is_dir()),
                                reason="real tasks.csv or /tmp/sm/e2e not available")


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("ND_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("ND_ADMIN_TOKEN", ADMIN)
    monkeypatch.setenv("ND_VERIFY_RATE", "0")
    monkeypatch.setenv("ND_LEASE_SECONDS", "3600")
    monkeypatch.delenv("ND_STRETCH_TASKS", raising=False)
    monkeypatch.delenv("ND_WORKER_VERSION_MIN", raising=False)
    return tmp_path / "data"


@pytest.fixture
def client(env):
    from ndserver.api import app
    return TestClient(app)


@pytest.fixture
def con(env):
    from ndserver import db
    c = db.connect()
    yield c
    c.close()


def add_worker(con, name):
    from ndserver import db
    return db.add_worker(con, name)


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def claim(client, token, version="0.1.0"):
    r = client.post("/api/claim", json={"worker_version": version, "gpu": "RTX 3060", "vram_gb": 12},
                    headers=auth(token))
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def kansas_csv(tmp_path):
    """A tasks.csv holding only the ten real tasks with e2e results (one chain, two stretches of five)."""
    out = tmp_path / "kansas_tasks.csv"
    with open(TASKS_CSV, newline="") as f, open(out, "w", newline="") as g:
        r = csv.DictReader(f)
        w = csv.DictWriter(g, r.fieldnames)
        w.writeheader()
        for row in r:
            if row["task_id"] in KANSAS:
                w.writerow(row)
    return out


def build_archive(task_ids, drop=None, files=("rows.csv", "review.csv", "check_report.txt", "carry.json")) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for top in ("run_log.jsonl", "city_headings.json"):
            tf.add(E2E / top, arcname=top)
        for t in task_ids:
            if t == drop:
                continue
            for f in files:
                tf.add(E2E / t / f, arcname=f"{t}/{f}")
    return buf.getvalue()


def summary_for(task_ids) -> dict:
    carry = json.loads((E2E / task_ids[-1] / "carry.json").read_text())
    tasks = []
    for t in task_ids:
        with open(E2E / t / "rows.csv", newline="") as f:
            n = sum(1 for _ in csv.reader(f)) - 1
        tasks.append({"task": t, "rows": n, "hard_errors": 1, "review_lines": 10, "sec": 100.0})
    return {"tasks": tasks, "carry_town": carry["carry_town"], "carry_city": carry["carry_city"],
            "worker_version": "0.1.0", "gpu": "RTX 3060", "seconds": 500.0}


def submit(client, token, stretch_id, data: bytes, summary: dict):
    return client.post(f"/api/submit/{stretch_id}", headers=auth(token),
                       files={"results": ("results.tar.gz", data, "application/gzip")},
                       data={"summary": json.dumps(summary)})


def sql(env, q, *args):
    c = sqlite3.connect(env / "nd.sqlite3")
    try:
        r = c.execute(q, args).fetchall()
        c.commit()
        return r
    finally:
        c.close()
