"""Tests of the Codex single-shot reader (scripts/markets/single_reader.py --engine codex, notes/codex_single.md) with a
fake `codex` binary: the command line (images attached with -i in order, read-only sandbox, model and effort, the
prompt on stdin), the reply taken from --output-last-message or from the --json events on stdout, the tokens, the
retry on an invalid reply, the MORE re-read, the agent fallback, the lane loop, and the reader settings (central
Terra xhigh, --pin, a --who naming another model or setting) and the queue's model gate. No network, a few seconds.

  python3 scripts/tests/test_codex_single.py      # or: python3 -m pytest scripts/tests/test_codex_single.py
"""
import argparse, importlib.util, json, os, shutil, stat, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ["LANES_LOG_DIR"] = tempfile.mkdtemp(prefix="codex_single_logs_")   # never the checkout's work/lanes
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import compact_tsv  # noqa: E402
import prefetch_zooms as pz  # noqa: E402
import single_reader as sr  # noqa: E402

TID = "ML_sn83035083_18700113e1"


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# The fake codex: logs its argv and stdin (one JSON line per call) to FAKE_LOG, answers from FAKE_PLAN (a list of
# replies, one per single-shot call; "agent" calls write out/issue.json into FAKE_W). Each reply: {"text", "how"}
# with how = "file" (--output-last-message), "stdout" (agent_message event only) or "fail" (turn.failed, exit 1).
FAKE = r'''#!/usr/bin/env python3
import json, os, sys
argv = sys.argv[1:]
stdin = sys.stdin.read() if "-" in argv[-1:] else ""
log = os.environ["FAKE_LOG"]
n = sum(1 for _ in open(log)) if os.path.exists(log) else 0
open(log, "a").write(json.dumps({"argv": argv, "stdin": stdin, "cwd": os.getcwd()}) + "\n")
print(json.dumps({"type": "thread.started", "thread_id": "t%d" % n}))
if "-a" not in argv:          # the agent (lean) reader: writes the issue's out/issue.json
    w = os.environ["FAKE_W"]
    d = json.load(open(os.path.join(w, "out", "issue.json")))
    d["reports"] = [{"page_seq": 2, "bbox": [0.5, 0.72, 0.7, 0.99], "distant": False, "heading": "AGENT",
                     "market_place": "Ravenna", "date_text": None, "source_text": None, "note": None,
                     "rows": [{"section": None, "commodity_text": "Corn", "grade_text": None, "price_text": "40",
                               "per_text": None, "side": "unspecified", "legible": True}]}]
    json.dump(d, open(os.path.join(w, "out", "issue.json"), "w"))
    print(json.dumps({"type": "item.completed", "item": {"id": "i", "type": "agent_message", "text": "1 report"}}))
    print(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 5000, "cached_input_tokens": 4000,
                                                          "output_tokens": 300}}))
    sys.exit(0)
plan = json.load(open(os.environ["FAKE_PLAN"]))
singles = sum(1 for l in open(log) if '"-a"' in l) - 1
r = plan[min(singles, len(plan) - 1)]
if r["how"] == "fail":
    print(json.dumps({"type": "turn.failed", "error": {"message": "usage limit reached"}}))
    sys.exit(1)
if r["how"] == "file":
    open(argv[argv.index("--output-last-message") + 1], "w").write(r["text"])
print(json.dumps({"type": "item.completed", "item": {"id": "r", "type": "reasoning", "text": "thinking"}}))
print(json.dumps({"type": "item.completed", "item": {"id": "m", "type": "agent_message", "text": r["text"]}}))
print(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 19000, "cached_input_tokens": 13000,
                                                      "output_tokens": 1100, "reasoning_output_tokens": 450}}))
'''

GOOD = "P\t2\nR\t2\t0.5 0.72 0.7 0.99\tM\tRAVENNA MARKET.\tRavenna\t\t\t\n\t\tWheat\t\t1 10\tper bu\tb\t1\n"
BAD = "```\nP\t2\nR\t2\t0.5 0.72 0.7 0.99\tM\tRAVENNA MARKET.\tRavenna\t\t\t\n```\n"    # an M report with no rows


class Kit:
    """a temp issue: params, regions, out/issue.json, two zoom images, the fake codex and its log"""

    def __init__(self, plan):
        self.d = tempfile.mkdtemp(prefix="codex_single_")
        t = Path(self.d)
        self.P = t / "params.json"
        self.P.write_text(json.dumps({"task_id": TID, "pages": [
            {"page_id": "sn83035083_18700113_e1_s02", "lccn": "sn83035083", "place": "ravenna", "state": "Ohio",
             "page_seq": 2}]}))
        (t / "regions.json").write_text(json.dumps({"regions": [
            {"page_id": "sn83035083_18700113_e1_s02", "page_seq": 2, "box": [0.5, 0.817, 0.689, 0.937]}]}))
        (t / "out").mkdir()
        (t / "out" / "issue.json").write_text(json.dumps({"schema": compact_tsv.SCHEMA, "issue": TID, "reports": [],
                                                          "pages_checked": [], "screen": None, "notes": None}))
        self.zooms = []
        for k, box in enumerate(([0.49, 0.717, 0.699, 0.997], [0.1, 0.1, 0.3, 0.3]), 1):
            img = t / f"z{k}.jpg"
            img.write_bytes(b"\xff\xd8\xff")
            self.zooms.append({"path": str(img), "page_seq": 2, "page_id": "sn83035083_18700113_e1_s02", "box": box,
                               "kind": "zoom"})
        (t / "zooms.json").write_text(json.dumps(self.zooms))
        self.fake = t / "codex"
        self.fake.write_text(FAKE)
        self.fake.chmod(self.fake.stat().st_mode | stat.S_IEXEC)
        (t / "plan.json").write_text(json.dumps(plan))
        self.log = t / "log"
        os.environ.update(FAKE_LOG=str(self.log), FAKE_PLAN=str(t / "plan.json"), FAKE_W=self.d)

    def calls(self):
        return [json.loads(l) for l in self.log.read_text().splitlines()] if self.log.exists() else []

    def close(self):
        shutil.rmtree(self.d, ignore_errors=True)


def test_command_line_images_and_stdin():
    k = Kit([{"how": "file", "text": GOOD}])
    try:
        r = sr.read_single(TID, str(k.P), k.d, k.zooms, "gpt-6.1-terra", "xhigh", str(k.fake), engine="codex")
        assert r["ok"] and not r["retried"], r
        (c,) = k.calls()
        a = c["argv"]
        assert a[:4] == ["-a", "never", "exec", "-m"] and a[4] == "gpt-6.1-terra", a
        assert a[a.index("-c") + 1] == 'model_reasoning_effort="xhigh"', a
        assert a[a.index("--sandbox") + 1] == "read-only" and "--json" in a and "--skip-git-repo-check" in a, a
        assert "--output-last-message" in a and a[-2:] == ["--", "-"], a
        imgs = [a[i + 1] for i, x in enumerate(a) if x == "-i"]
        assert imgs == [os.path.abspath(z["path"]) for z in k.zooms], imgs          # every image, in order
        p = c["stdin"]
        assert p.startswith(pz.RULES_BASE[:60]) and f"ISSUE {TID}" in p and "attached to this message" in p, p[:200]
        assert "image 2: page 2" in p and "NEAR THIS PAPER" in p and "reply with ONLY these lines" in p
        assert "Do not use tools" in p and "MORE<TAB>" in p
        assert os.path.realpath(c["cwd"]) != os.path.realpath(str(ROOT))     # a neutral, empty working directory
        assert not os.path.exists(c["cwd"])                                   # ... removed afterwards
        t = (Path(k.d) / compact_tsv.TSV_NAME).read_text()
        assert t.startswith("P\t2\nR\t2") and "Wheat\t\t1 10" in t
        assert r["tokens"] == 20100 and r["cost"] == 0, r                    # input (cached included) + output
        assert compact_tsv.to_json(k.d)["reports"][0]["rows"][0]["price_text"] == "1 10"   # what finish converts
    finally:
        k.close()


def test_reply_from_stdout_events():
    """no --output-last-message file: the last agent message of the --json events on stdout is the reply"""
    k = Kit([{"how": "stdout", "text": "Here it is:\n" + GOOD}])
    try:
        r = sr.read_single(TID, str(k.P), k.d, k.zooms, "gpt-6.1-terra", "xhigh", str(k.fake), engine="codex")
        assert r["ok"], r
        assert "Wheat" in (Path(k.d) / compact_tsv.TSV_NAME).read_text()
        text, tok, err, done = sr._codex_events('{"type":"turn.failed","error":{"message":"x"}}\nnot json\n')
        assert (text, tok, err, done) == ("", 0, "x", False)
    finally:
        k.close()


def test_retry_on_invalid_reply():
    k = Kit([{"how": "file", "text": BAD}, {"how": "file", "text": GOOD}])
    try:
        r = sr.read_single(TID, str(k.P), k.d, k.zooms, "gpt-6.1-terra", "xhigh", str(k.fake), engine="codex")
        assert r["ok"] and r["retried"], r
        assert "needs at least one price row" in r["first_errors"][0]
        c1, c2 = k.calls()
        assert "failed the format check" not in c1["stdin"]
        assert "failed the format check" in c2["stdin"] and "Your earlier reply" in c2["stdin"]
        assert c2["stdin"].index("Your earlier reply") > c2["stdin"].index(f"ISSUE {TID}")
        assert [x for x in c2["argv"] if x.endswith(".jpg")] == [x for x in c1["argv"] if x.endswith(".jpg")]
        assert r["tokens"] == 2 * 20100
    finally:
        k.close()


def test_failed_call_is_retried_once_then_reported():
    k = Kit([{"how": "fail", "text": ""}])
    try:
        r = sr.read_single(TID, str(k.P), k.d, k.zooms, "gpt-6.1-terra", "xhigh", str(k.fake), engine="codex")
        assert not r["ok"] and "usage limit" in r["errors"][0], r
        assert len(k.calls()) == 2 and not r["retried"]          # the call is retried once; no format retry
        assert not (Path(k.d) / compact_tsv.TSV_NAME).exists()
    finally:
        k.close()


def test_more_enlarges_and_rereads():
    more = GOOD + "MORE\t1\tbottom\n"
    k = Kit([{"how": "file", "text": more}, {"how": "file", "text": GOOD}])
    old = pz.fetch_box
    fetched = []

    def fake_fetch(page, page_id, box, P, pages):
        fetched.append(box)
        os.makedirs(pages, exist_ok=True)
        p = os.path.join(pages, f"big{len(fetched)}.jpg")
        open(p, "wb").write(b"\xff\xd8\xff")
        return p
    pz.fetch_box = fake_fetch
    try:
        r = sr.read_single(TID, str(k.P), k.d, k.zooms, "gpt-6.1-terra", "xhigh", str(k.fake), engine="codex")
        assert r["ok"] and r["enlarged"] == 1, r
        c1, c2 = k.calls()
        assert fetched and fetched[0][3] == 1.0 and fetched[0][1] == 0.717, fetched      # grown downwards
        i2 = [x for x in c2["argv"] if x.endswith(".jpg")]
        assert any("big" in x for x in i2) and len(i2) >= 2, i2
        assert json.loads((Path(k.d) / "zooms.json").read_text())[0].get("enlarged")
    finally:
        pz.fetch_box = old
        k.close()


def test_more_second_round_capped():
    """a re-read that still says a report is cut off gets one more enlargement (MORE_ROUNDS = 2), no third; a request
    that cannot grow the zoom (page edge) ends the rounds (Alma 1889; notes/crop_headnote_fix.md)"""
    old = pz.fetch_box
    fetched = []

    def fake_fetch(page, page_id, box, P, pages):
        fetched.append(box)
        os.makedirs(pages, exist_ok=True)
        p = os.path.join(pages, f"big{len(fetched)}.jpg")
        open(p, "wb").write(b"\xff\xd8\xff")
        return p
    pz.fetch_box = fake_fetch
    assert sr.MORE_ROUNDS == 2
    k = Kit([{"how": "file", "text": GOOD + "MORE\t1\tbottom\n"}, {"how": "file", "text": GOOD + "MORE\t1\ttop\n"},
             {"how": "file", "text": GOOD + "MORE\t1\tleft\n"}, {"how": "file", "text": GOOD}])
    try:
        r = sr.read_single(TID, str(k.P), k.d, k.zooms, "gpt-6.1-terra", "xhigh", str(k.fake), engine="codex")
        assert r["ok"] and r["more_rounds"] == 2 and r["enlarged"] == 2, r
        assert len(k.calls()) == 3, k.calls()                               # first read + 2 re-reads, no third
        assert fetched == [[0.49, 0.717, 0.699, 1.0], [0.49, 0.567, 0.699, 1.0]], fetched
    finally:
        k.close()
    fetched.clear()
    k = Kit([{"how": "file", "text": GOOD + "MORE\t1\tbottom\n"}, {"how": "file", "text": GOOD + "MORE\t1\tbottom\n"},
             {"how": "file", "text": GOOD}])
    try:
        r = sr.read_single(TID, str(k.P), k.d, k.zooms, "gpt-6.1-terra", "xhigh", str(k.fake), engine="codex")
        assert r["ok"] and r["more_rounds"] == 1 and len(k.calls()) == 2, (r, k.calls())   # at the page's edge
    finally:
        pz.fetch_box = old
        k.close()


def test_codex_agent_fallback_argv():
    k = Kit([])
    try:
        it = {"task_id": TID, "params_file": str(k.P), "workdir": k.d, "zooms": k.zooms}
        r = sr.read_lean(it, "gpt-6.1-terra", "xhigh", str(k.fake), engine="codex", codex_args=None)
        (c,) = k.calls()
        a = c["argv"]
        assert a[:3] == ["exec", "-m", "gpt-6.1-terra"] and "-a" not in a, a
        assert a[a.index("--sandbox") + 1] == "workspace-write" and "--add-dir" in a, a
        assert "out/issue.json" in a[-1].replace(os.sep, "/") and a[-2] == "--", a[-2:]
        assert os.path.realpath(c["cwd"]) == os.path.realpath(str(ROOT))
        assert r["ok"] and r["tokens"] == 5300, r
        r = sr.read_lean(it, "m", "low", str(k.fake), engine="codex", codex_args="--sandbox danger-full-access")
        a = k.calls()[-1]["argv"]
        assert a[a.index("--sandbox") + 1] == "danger-full-access" and "--add-dir" not in a, a
    finally:
        k.close()


FAKE_FEEDER = r'''import json, os, sys
log = os.environ["FAKE_FLOG"]
open(log, "a").write("feeder " + " ".join(sys.argv[1:3]) + "\n")
if sys.argv[1] == "next":
    n = sum(1 for l in open(log) if l.startswith("feeder next"))
    tids = json.loads(os.environ["FAKE_TIDS"])
    if n <= len(tids):
        print("WIDTH 1 | running 0\n\nSTART %s  (1 regions, 2 images pre-fetched)\nPROMPT: ..." % tids[n - 1])
    else:
        print("WAIT: nothing ready yet")
elif sys.argv[1] == "finish":
    w = os.environ["FAKE_W"]
    t = os.path.join(w, "issue.tsv")
    d = json.load(open(os.path.join(w, "out", "issue.json")))
    print("OK" if os.path.exists(t) or d["reports"] else "FIX NEEDED")
    open(log, "a").write("tokens " + sys.argv[sys.argv.index("--tokens") + 1] + "\n")
'''


def _lane(k, tids, plan_engine="codex"):
    t = Path(k.d)
    fd = t / "feed" / "tester-gpt-6-1-terra-xhigh"
    fd.mkdir(parents=True)
    handed = {tid: {"task_id": tid, "params_file": str(k.P), "workdir": k.d, "zooms": k.zooms} for tid in tids}
    (fd / "state.json").write_text(json.dumps({"handed": handed}))
    (t / "fake_feeder.py").write_text(FAKE_FEEDER)
    os.environ.update(FAKE_FLOG=str(t / "flog"), FAKE_TIDS=json.dumps(tids), MARKET_FEED_DIR=str(t / "feed"))
    old = sr.FEEDER
    sr.FEEDER = t / "fake_feeder.py"
    try:
        sr.lane(argparse.Namespace(who="Tester (GPT-6.1 Terra, xhigh)", issues=5, model="gpt-6.1-terra",
                                   lean_model="gpt-6.1-terra", effort="xhigh", cmd=str(k.fake), engine=plan_engine,
                                   codex_args=None))
    finally:
        sr.FEEDER = old
        os.environ.pop("MARKET_FEED_DIR")
    return (t / "flog").read_text().splitlines()


def test_lane_single_then_check_reading_goes_to_agent():
    k = Kit([{"how": "file", "text": GOOD}])
    try:
        fl = _lane(k, [TID, TID + "_R"])
        c = k.calls()
        assert [("-a" in x["argv"]) for x in c] == [True, False], c        # single-shot, then the agent for _R
        assert fl == ["feeder next --who", "feeder finish " + TID, "tokens 20100", "feeder next --who",
                      "feeder finish " + TID + "_R", "tokens 5300", "feeder next --who"], fl
    finally:
        k.close()


def test_lane_rescue_reread_stays_single_shot():
    # a rescue re-read (_R of a failed/empty first reading: params "reread": "rescue") is read like a first reading,
    # by the codex single shot; a check reading ("reread": "check") still goes to the agent
    k = Kit([{"how": "file", "text": GOOD}])
    try:
        P = json.loads(k.P.read_text())
        k.P.write_text(json.dumps({**P, "reread": "rescue"}))
        fl = _lane(k, [TID + "_R"])
        c = k.calls()
        assert [("-a" in x["argv"]) for x in c] == [True], c
        assert fl[:3] == ["feeder next --who", "feeder finish " + TID + "_R", "tokens 20100"], fl
        k.log.unlink()
        k.P.write_text(json.dumps({**P, "reread": "check"}))
        (Path(k.d) / "flog").unlink()
        shutil.rmtree(Path(k.d) / "feed")
        _lane(k, [TID + "_R"])
        assert [("-a" in x["argv"]) for x in k.calls()] == [False], k.calls()
    finally:
        k.close()


def test_lane_invalid_after_retry_goes_to_agent():
    k = Kit([{"how": "file", "text": BAD}])
    try:
        fl = _lane(k, [TID])
        c = k.calls()
        assert [("-a" in x["argv"]) for x in c] == [True, True, False], [x["argv"][:3] for x in c]
        assert not (Path(k.d) / compact_tsv.TSV_NAME).exists()
        assert json.loads((Path(k.d) / "out" / "issue.json").read_text())["reports"][0]["heading"] == "AGENT"
        assert fl[1:3] == ["feeder finish " + TID, "tokens " + str(2 * 20100 + 5300)], fl
    finally:
        k.close()


# ---- reader settings and the queue's gate
def _lanes():
    return _load("lanes_cx", "scripts/lanes.py")


def test_settings_resolution():
    su = _load("self_update_cx", "scripts/self_update.py")
    lanes = _lanes()
    d = lanes.reader_defaults("codex")
    none = {"structure": None, "model": None, "effort": None}
    assert su.reader_settings("codex")["model"] == "gpt-6.1-terra"           # the repository's own settings
    c, n = su.effective("codex", none, False, "GPT-6.1 Terra, xhigh", d)
    assert (c["structure"], c["model"], c["effort"], n) == ("single", "gpt-6.1-terra", "xhigh", []), (c, n)
    c, n = su.effective("codex", none, False, "GPT-6.1 Sol, medium", d)       # an older --who: the central setting
    assert (c["model"], c["effort"]) == ("gpt-6.1-terra", "xhigh") and len(n) == 1, (c, n)
    assert "--who names GPT-6.1 Sol, medium" in n[0] and "--pin" in n[0], n
    c, n = su.effective("codex", none, True, "GPT-6.1 Sol, medium", d)        # --pin: the --who's model and setting
    assert (c["structure"], c["model"], c["effort"], n) == ("single", "gpt-6.1-sol", "medium", []), (c, n)
    c, n = su.effective("codex", {"structure": None, "model": "gpt-6.1-sol", "effort": "medium"}, False,
                        "GPT-6.1 Terra, xhigh", d)                            # flags without --pin: central wins
    assert (c["model"], c["effort"]) == ("gpt-6.1-terra", "xhigh") and len(n) == 2 and "--pin" in n[0], (c, n)
    c, n = su.effective("codex", {"structure": "agent", "model": None, "effort": None}, True, "", d)
    assert (c["structure"], c["model"], c["effort"]) == ("agent", "gpt-6.1-sol", "medium"), c   # --pin --reader lean
    assert su.pretty_model("gpt-6.1-terra") == "GPT-6.1 Terra" and su.pretty_model("o9") == "o9"
    assert su.who_label("Jane Doe", "gpt-6.1-terra", "xhigh") == "Jane Doe (GPT-6.1 Terra, xhigh)"
    assert su.who_label("Jane Doe (GPT-6.1 Sol, medium)", "gpt-6.1-terra", "xhigh") == "Jane Doe (GPT-6.1 Terra, xhigh)"
    assert su.split_who("GPT-6.1 Sol, medium") == ("gpt-6.1-sol", "medium")

    def a(**kw):
        b = dict(engine="codex", who="Jane", reader=None, model=None, effort=None, pin=False,
                 cmd=None, codex_args=None, issues_per_run=6, lanes=1)
        b.update(kw)
        return argparse.Namespace(**b)

    def start(x):          # what lanes.py main() does for Codex before the first lane
        c0 = lanes.reader_conf(x)
        x._codex_fixed = (c0["model"], c0["effort"])
        x.qwho = su.who_label(x.who, c0["model"], c0["effort"])
        return x
    x = start(a())
    assert x.qwho == "Jane (GPT-6.1 Terra, xhigh)", x.qwho
    cmd = lanes.lane_cmd(x, 1)
    assert cmd[1].endswith("single_reader.py") and cmd[2:5] == ["lane", "--engine", "codex"], cmd
    v = lambda f: cmd[cmd.index(f) + 1]
    assert (v("--who"), v("--model"), v("--effort"), v("--lean-model"), v("--cmd")) == (
        "Jane (GPT-6.1 Terra, xhigh)", "gpt-6.1-terra", "xhigh", "gpt-6.1-terra", "codex"), cmd
    x = start(a(who="Jane (GPT-6.1 Sol, medium)"))                           # old label: central wins, recorded
    cmd = lanes.lane_cmd(x, 1)
    assert (v("--who"), v("--model"), v("--effort")) == ("Jane (GPT-6.1 Terra, xhigh)", "gpt-6.1-terra", "xhigh"), cmd
    x = start(a(who="Jane (GPT-6.1 Sol, medium)", pin=True))                 # --pin keeps the --who's
    cmd = lanes.lane_cmd(x, 1)
    assert (v("--who"), v("--model"), v("--effort")) == ("Jane (GPT-6.1 Sol, medium)", "gpt-6.1-sol", "medium"), cmd
    x = start(a(reader="lean", pin=True, model="gpt-6.1-sol", effort="medium"))   # the old agent lane
    cmd = lanes.lane_cmd(x, 1)
    assert cmd[:2] == ["codex", "exec"] and cmd[cmd.index("-m") + 1] == "gpt-6.1-sol", cmd[:6]
    assert "--sandbox" in cmd and cmd[cmd.index("--sandbox") + 1] == "workspace-write"
    assert 'feeder.py next --who "Jane (GPT-6.1 Sol, medium)"' in cmd[-1]
    cmd = lanes.lane_cmd(start(a(codex_args="--sandbox x")), 1)
    assert cmd[-2:] == ["--codex-args", "--sandbox x"], cmd


def test_repeated_call_failures_switch_to_agent_lane():
    """single-shot calls failing on 3 issues in a row: single_reader marks it; lanes.py starts agent lanes (same model)
    for a while; a good call resets the count"""
    lanes = _lanes()
    su = _load("self_update_cx2", "scripts/self_update.py")
    f = sr.health_file()
    assert f == lanes.SINGLE_HEALTH, (f, lanes.SINGLE_HEALTH)
    f.unlink(missing_ok=True)
    try:
        assert not sr.record_health(True, "boom") and not sr.record_health(True, "boom")
        assert not sr.record_health(False)                                   # reset
        assert not sr.record_health(True, "x") and not sr.record_health(True, "x")
        assert lanes.single_disabled() is None
        assert sr.record_health(True, "codex exited 2: unknown flag")       # the third in a row
        assert "unknown flag" in lanes.single_disabled()
        x = argparse.Namespace(engine="codex", who="Jane", reader=None, model=None, effort=None, pin=False, cmd=None,
                               codex_args=None, issues_per_run=6, lanes=1)
        c0 = lanes.reader_conf(x)
        x._codex_fixed, x.qwho = (c0["model"], c0["effort"]), su.who_label("Jane", c0["model"], c0["effort"])
        cmd = lanes.lane_cmd(x, 1)
        assert cmd[:2] == ["codex", "exec"] and cmd[cmd.index("-m") + 1] == "gpt-6.1-terra", cmd[:6]
        h = json.loads(f.read_text())
        h["disabled_at"] -= lanes.SINGLE_OFF_HOURS * 3600 + 1                # later: single-shot again
        f.write_text(json.dumps(h))
        assert lanes.single_disabled() is None and lanes.lane_cmd(x, 1)[1].endswith("single_reader.py")
        # in the lane: the third failing issue stops the lane after it (each issue still goes to the agent reader)
        f.unlink()
        k = Kit([{"how": "fail", "text": ""}])
        try:
            fl = _lane(k, [TID, TID, TID, TID, TID])
            assert sum(1 for l in fl if l.startswith("feeder finish")) == 3, fl
            assert json.loads(f.read_text())["disabled_at"]
        finally:
            k.close()
    finally:
        f.unlink(missing_ok=True)


def test_queue_gate_allows_terra_xhigh_and_sol_medium():
    q = _load("queue_cx", "scripts/queue.py")
    ok = [m for m in ("gpt-6.1 terra, xhigh", "gpt-6.1 sol, medium", "gpt-6.1 terra, high", "gpt-6.1 terra, low",
                      "gpt-6.2 astra, medium", "gpt-6.1 sol, xhigh") if q.gpt_allowed(m)]
    assert ok == ["gpt-6.1 terra, xhigh", "gpt-6.1 sol, medium"], ok
    g = q.model_gate("Jane (GPT-6.2 Astra, ultra)", "market_local")
    assert g and "WRONG MODEL" in g and '"Jane (GPT-6.1 Terra, xhigh)"' in g, g


if __name__ == "__main__":
    fails = 0
    for n, f in list(globals().items()):
        if n.startswith("test_") and callable(f):
            try:
                f()
                print("ok  ", n)
            except Exception as e:
                fails += 1
                import traceback
                traceback.print_exc()
                print("FAIL", n, repr(e))
    sys.exit(1 if fails else 0)
