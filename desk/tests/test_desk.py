#!/usr/bin/env python3
"""End-to-end test of the desk on a throwaway queue copy (no real queue, no loc.gov, no model).

  python3 desk/tests/test_desk.py [--tmp DIR] [--keep]

Builds the fixture queue (setup_fixture_queue.py), starts desk/server.py on localhost with short leases, and plays
scripted volunteers: bad input, the model gate, next -> images -> a bad then a good submit, an expired lease (taken
by someone else, and one nobody took), release, a non-Claude reading that creates a Claude re-read (<id>_R) offered
only to Claude volunteers. Then checks what the desk recorded in the queue copy (done records under the volunteer's
name, results, checks/). Prints PASS/FAIL per check; exit 1 on any failure.
"""
import argparse, json, os, socket, subprocess, sys, tempfile, time, urllib.error, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FAILS = []


def check(cond, what):
    print(("PASS " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAILS.append(what)


def call(B, path, body=None, raw=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(B + path, data=data, headers={"Content-Type": "application/json"} if data else {})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            code, b, ct = r.status, r.read(), r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        code, b, ct = e.code, e.read(), e.headers.get("Content-Type", "")
    if "json" in ct:
        return code, json.loads(b)
    return code, (b if "image" in ct else b.decode())


def next_ok(B, who, model, tries=40):
    for _ in range(tries):
        code, r = call(B, "/next", {"who": who, "model": model})
        if code == 200 and isinstance(r, dict) and r.get("status") == "OK":
            return r
        if code != 200 or r.get("status") != "WAIT":
            return r if isinstance(r, dict) else {"status": f"HTTP {code}", "message": r}
        time.sleep(3)
    return {"status": "TIMEOUT"}


def good_result(tmp, issue, pages):
    ref = Path(tmp) / "reference" / f"{issue.removesuffix('_R')}.json"
    if ref.exists():
        j = json.load(open(ref))
        return {k: j.get(k) for k in ("pages_checked", "reports", "notes")}
    return {"pages_checked": pages[:1], "reports": [], "notes": "test: nothing found"}


def queue_file(bare, path):
    r = subprocess.run(["git", "--git-dir", str(bare), "show", f"queue-state:{path}"], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tmp", default=None)
    ap.add_argument("--keep", action="store_true", help="leave the server running at the end (prints its URL)")
    a = ap.parse_args()
    tmp = Path(a.tmp or tempfile.mkdtemp(prefix="desk-test-")).resolve()
    subprocess.run([sys.executable, str(HERE / "setup_fixture_queue.py"), str(tmp)], check=True, capture_output=True)
    env_fx = json.load(open(tmp / "env.json"))
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    env = {**os.environ, **env_fx["env"], "PORT": str(port), "DESK_PUBLIC": "0", "LEASE_SECONDS": "6",
           "DESK_BATCH": "4", "DESK_LOW_WATER": "2", "DESK_MAX_LEASES_WHO": "2",
           "DESK_NEXT_WAIT": "5"}
    logf = open(tmp / "server.log", "w")
    srv = subprocess.Popen([sys.executable, str(ROOT / "desk" / "server.py")], env=env, stdout=logf, stderr=subprocess.STDOUT)
    B = f"http://127.0.0.1:{port}"
    try:
        for _ in range(50):
            try:
                if call(B, "/health")[0] == 200:
                    break
            except OSError:
                time.sleep(0.2)
        code, txt = call(B, "/join")
        check(code == 200 and "LOOP" in txt and "RULES" in txt and f"{B}/submit" in txt, "/join gives the loop and rules")

        # input checks and the model gate (queue.py model_gate)
        code, r = call(B, "/next", {"who": "", "model": "Claude Opus 5.5"})
        check(code == 400 and "NAME NEEDED" in r, "missing name refused")
        code, r = call(B, "/next", {"who": "Tester X", "model": ""})
        check(code == 400 and "MODEL NEEDED" in r, "missing model refused")
        code, r = call(B, "/next", {"who": "Tester X", "model": "GPT-6.2 Astra, ultra"})
        check(code == 403 and "WRONG MODEL" in r, "model gate: wrong GPT setting refused (queue.py rule)")
        code, r = call(B, "/submit", raw=b"x" * 300_000)
        check(code == 413, "oversized body refused")
        code, r = call(B, "/submit", {"lease": "nope"})
        check(code == 404 and "UNKNOWN LEASE" in r, "unknown lease refused")

        A = ("Tester A", "Claude Opus 5.5")
        t0 = time.time()
        r1 = next_ok(B, *A)
        check(r1.get("status") == "OK", f"/next gives an issue ({time.time() - t0:.0f} s incl. first batch claim): {r1.get('issue')}")
        if r1.get("status") != "OK":
            raise SystemExit(f"cannot continue: {r1}")
        code, img = call(B, urllib.request.urlparse(r1["images"][0]["url"]).path)
        check(code == 200 and isinstance(img, bytes) and img[:2] == b"\xff\xd8", "image served for the lease (JPEG)")
        x = next_ok(B, *A)
        code, r = call(B, "/next", {"who": A[0], "model": A[1]})
        check(x.get("status") == "OK" and code == 429 and "TOO MANY OPEN" in r, "per-volunteer open-issue limit (2 here)")
        call(B, "/release", {"lease": x.get("lease"), "reason": "test"})
        check("curl -sf" in r1["download"] and r1["issue"] in r1["download"], "download command given")

        bad = {"pages_checked": [1], "reports": [{"page_seq": 99, "bbox": [0.1, 0.1, 0.05, 0.2], "distant": False,
                                                  "rows": [{"commodity_text": "Wheat", "price_text": "60", "side": "bought"}]}]}
        code, r = call(B, "/submit", {"lease": r1["lease"], "result": bad})
        check(code == 422 and "FIX NEEDED" in r and "page_seq 99" in r and "side must be" in r,
              "bad result: FIX NEEDED with the validator's reasons")
        code, r = call(B, "/submit", {"lease": r1["lease"], "result": "not json"})
        check(code == 422 and "FIX NEEDED" in r, "non-object result: FIX NEEDED")
        code, r = call(B, "/submit", {"lease": r1["lease"], "result": good_result(tmp, r1["issue"], r1["pages"]), "tokens": 1234})
        check(code == 200 and r.startswith("OK"), f"good result accepted: {r.strip()[:90]}")
        code, r = call(B, "/submit", {"lease": r1["lease"], "result": {}})
        check(code == 404, "lease is gone after an accepted submit")

        # expired lease, taken by someone else meanwhile
        Bv = ("Tester B", "Gemini 3 Pro")       # non-Claude: on trial for market_local, its work gets Claude re-reads
        r2 = next_ok(B, *Bv)
        check(r2.get("status") == "OK", f"non-Claude volunteer gets an issue: {r2.get('issue')}")
        time.sleep(8); call(B, "/status"); time.sleep(16)     # lease 6 s; the janitor runs every 15 s
        st = call(B, "/status")[1]
        check(r2["issue"] in st["pool_ids"] and not any(L["issue"] == r2["issue"] for L in st["leases"]),
              "expired lease: issue back in the pool")
        code, r = call(B, "/beat", {"lease": r2["lease"]})   # nobody took it yet: the late beat revives it
        check(code == 200, "late beat on an expired lease nobody took: kept")
        time.sleep(8); time.sleep(16)
        C = ("Tester C", "Claude Sonnet 5")
        got = []
        for _ in range(4):
            x = next_ok(B, *C)
            if x.get("status") != "OK":
                break
            got.append(x)
            if x["issue"] == r2["issue"]:
                break
        check(any(x["issue"] == r2["issue"] for x in got), "expired issue handed to the next volunteer")
        code, r = call(B, "/submit", {"lease": r2["lease"], "result": good_result(tmp, r2["issue"], r2["pages"])})
        check(code == 410 and "LEASE EXPIRED" in r, "submit on a lease that went to someone else: LEASE EXPIRED")
        # release everything C took
        for x in got:
            code, r = call(B, "/release", {"lease": x["lease"], "reason": "test"})
            check(code == 200 and "RELEASED" in r, f"release {x['issue']}")
        st = call(B, "/status")[1]
        check(all(x["issue"] in st["pool_ids"] for x in got), "released issues back in the pool")

        # a non-Claude reading creates a Claude re-read
        r3 = next_ok(B, *Bv)
        check(r3.get("status") == "OK", f"non-Claude volunteer gets {r3.get('issue')}")
        code, r = call(B, "/submit", {"lease": r3["lease"], "result": good_result(tmp, r3["issue"], r3["pages"])})
        check(code == 200 and r.startswith("OK"), "non-Claude result accepted")
        for _ in range(60):
            st = call(B, "/status")[1]
            if not st["outbox"]:
                break
            time.sleep(2)
        check(not st["outbox"], "accepted results recorded in the queue (outbox empty)")
        bare = Path(env_fx["env"]["QUEUE_REPO_URL"].removeprefix("file://"))
        d1 = json.loads(queue_file(bare, f"done/{r1['issue']}.json") or "{}")
        check(d1.get("who") == "Tester A (Claude Opus 5.5)" and d1.get("tokens") == 1234 and "via desk" in (d1.get("notes") or ""),
              f"done record under the volunteer's name and model: {d1.get('who')!r}")
        check(queue_file(bare, f"results/market_local/{r1['issue']}/issue.json") is not None, "results pushed to the queue copy")
        c1 = json.loads(queue_file(bare, f"claims/{r1['issue']}.json") or "{}")
        check(c1.get("who") == "Tester A (Claude Opus 5.5)" and c1.get("via") == "desk",
              "the desk's claim was handed to the volunteer before done")
        d3 = json.loads(queue_file(bare, f"done/{r3['issue']}.json") or "{}")
        check(d3.get("who") == "Tester B (Gemini 3 Pro)", "non-Claude done recorded")
        chk = queue_file(bare, f"checks/{r3['issue']}")
        check(chk is not None and "Gemini 3 Pro" in chk, "non-Claude reading marked for a Claude re-read (checks/)")
        check(queue_file(bare, f"tasks/virtual/{r3['issue']}_R.json") is not None, "re-read task <id>_R created")

        # the re-read reaches Claude volunteers only: drain the pool as Claude, watching for the _R
        rid = r3["issue"] + "_R"
        seen_b, seen_c = [], []
        for _ in range(12):
            x = next_ok(B, *Bv, tries=10)
            if x.get("status") != "OK":
                break
            seen_b.append(x["issue"])
            call(B, "/release", {"lease": x["lease"], "reason": "test"})
            if len(seen_b) >= 3:
                break
        check(rid not in seen_b, "re-read never offered to a non-Claude volunteer")
        # Claude volunteers hold issues (no release) until the pool runs low and the desk claims again: the queue
        # puts re-reads (priority -2) first in that claim
        for k in range(8):
            if rid in seen_c:
                break
            x = next_ok(B, f"Tester D{k}", "Claude Opus 5.5", tries=30)
            if x.get("status") != "OK":
                break
            seen_c.append(x["issue"])
            if x["issue"] == rid:
                code, r = call(B, "/submit", {"lease": x["lease"], "result": good_result(tmp, rid, x["pages"])})
                check(code == 200, "Claude volunteer reads the re-read")
        check(rid in seen_c, f"re-read offered to a Claude volunteer (saw {seen_c})")
        print(json.dumps(call(B, "/status")[1]["stats"]))
        if a.keep:
            print(f"server still running at {B} (pid {srv.pid}); tmp {tmp}")
            return
    finally:
        if not a.keep:
            srv.terminate()
            srv.wait(10)
        print(f"server log: {tmp / 'server.log'}")
    print(f"\n{'ALL PASS' if not FAILS else f'{len(FAILS)} FAILED'}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
