"""Tests of the API reader engine (scripts/markets/single_reader.py --engine api, scripts/lanes.py --engine api,
scripts/markets/haiku_screen.py MARKET_SCREEN_API=1; notes/api_lane.md) with a FAKE `anthropic` module: no network, no
credits spent, a few seconds (plus about half a minute for one live lanes.py run with a fake feeder and reader).

  python3 scripts/tests/test_api_single.py      # or: python3 -m pytest scripts/tests/test_api_single.py

The fake client records every messages.create() call and answers from a plan (responses or SDK exceptions), so the
tests check: the request shape (the alias mapped to the model id, system prompt, max_tokens, adaptive thinking and
effort for Sonnet and neither for Haiku, the cache marker on the rules block, images as base64 blocks), the cost
arithmetic against api_models.PRICES, the retry on an invalid reply and the MORE re-read, refusal and max_tokens, the
error chain (401/403 -> auth stop, "credit balance is too low" -> credits stop, 429 -> wait and retry, 5xx and
connection errors -> one more try), the spend ledger and `spend`, one_issue's release path for a check reading / no
zooms / a reply still invalid / FIX NEEDED (with a fake feeder) and the lane stopping when the calls themselves fail,
reader_auth's api texts, lanes.py's lane_cmd / qwho / budget_state / preflight / argument checks, a live lanes.py run
stopping at --max-usd, and the Haiku page screen through the API.
"""
import argparse, base64, importlib.util, json, os, shutil, subprocess, sys, tempfile, time, types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable
LOGS = tempfile.mkdtemp(prefix="api_single_logs_")
os.environ["LANES_LOG_DIR"] = LOGS         # the ledger, the login marker and lane logs: never the checkout's work/lanes
os.environ.pop("MARKET_API_KEY", None)
sys.path.insert(0, str(ROOT / "scripts" / "markets"))


# ---------------------------------------------------------------- the fake anthropic SDK
class APIError(Exception):
    def __init__(self, message="boom", status_code=None, headers=None):
        super().__init__(message)
        self.message, self.status_code = message, status_code
        self.response = types.SimpleNamespace(headers=dict(headers or {}))


class APIStatusError(APIError):
    pass


class APIConnectionError(APIError):
    pass


class APITimeoutError(APIConnectionError):
    pass


def _status(name, code):
    return type(name, (APIStatusError,), {"__init__": lambda self, message="boom", headers=None:
                                           APIStatusError.__init__(self, message, code, headers)})


BadRequestError = _status("BadRequestError", 400)
AuthenticationError = _status("AuthenticationError", 401)
PermissionDeniedError = _status("PermissionDeniedError", 403)
RateLimitError = _status("RateLimitError", 429)
InternalServerError = _status("InternalServerError", 500)

PLAN, CALLS, MADE = [], [], []          # planned answers (responses or exceptions), recorded kwargs, client kwargs
MODELS = {"fail": None}


class _Messages:
    def create(self, **kw):
        CALLS.append(kw)
        assert PLAN, "the fake client has no planned answer for this call"
        r = PLAN.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


class _Models:
    def list(self, **kw):
        if MODELS["fail"]:
            raise MODELS["fail"]
        return []


class Anthropic:
    def __init__(self, **kw):
        MADE.append(kw)
        self.messages, self.models = _Messages(), _Models()


fake = types.ModuleType("anthropic")
for _n, _c in (("APIError", APIError), ("APIStatusError", APIStatusError), ("APIConnectionError", APIConnectionError),
               ("APITimeoutError", APITimeoutError), ("BadRequestError", BadRequestError),
               ("AuthenticationError", AuthenticationError), ("PermissionDeniedError", PermissionDeniedError),
               ("RateLimitError", RateLimitError), ("InternalServerError", InternalServerError), ("Anthropic", Anthropic)):
    setattr(fake, _n, _c)
fake.__version__ = "0.0-fake"
sys.modules["anthropic"] = fake

import compact_tsv  # noqa: E402
import prefetch_zooms as pz  # noqa: E402
import api_models as am  # noqa: E402
import reader_auth as ra  # noqa: E402
import single_reader as sr  # noqa: E402
import haiku_screen as hs  # noqa: E402

TID = "ML_sn83035083_18700113e1"
U = {"input_tokens": 1000, "cache_creation_input_tokens": 2000, "cache_read_input_tokens": 50000, "output_tokens": 500}
SONNET_COST = round((1000 * 2.00 + 2000 * 2.50 + 50000 * 0.20 + 500 * 10.00) / 1e6, 6)     # 0.022
HAIKU_COST = round((1000 * 1.00 + 2000 * 1.25 + 50000 * 0.10 + 500 * 5.00) / 1e6, 6)       # 0.011
GOOD = "P\t2\nR\t2\t0.5 0.72 0.7 0.99\tM\tRAVENNA MARKET.\tRavenna\t\t\t\n\t\tWheat\t\t1 10\tper bu\tb\t1\n"
BAD = "```\nP\t2\nR\t2\t0.5 0.72 0.7 0.99\tM\tRAVENNA MARKET.\tRavenna\t\t\t\n```\n"    # an M report with no rows
CREDITS_MSG = ("Error code: 400 - {'type': 'error', 'error': {'type': 'invalid_request_error', 'message': 'Your credit "
               "balance is too low to access the Anthropic API. Please go to Plans & Billing to upgrade or purchase "
               "credits.'}}")
AUTH_MSG = "Error code: 401 - {'type': 'error', 'error': {'type': 'authentication_error', 'message': 'invalid x-api-key'}}"
PERM_MSG = "Error code: 403 - {'type': 'error', 'error': {'type': 'permission_error', 'message': 'no access to model'}}"


def resp(text, stop="end_turn", usage=None, category=None, think=None):
    u = dict(usage or U)
    det = types.SimpleNamespace(thinking_tokens=think) if think is not None else None
    return types.SimpleNamespace(content=[types.SimpleNamespace(type="thinking", thinking=""),
                                          types.SimpleNamespace(type="text", text=text)],
                                 stop_reason=stop, usage=types.SimpleNamespace(output_tokens_details=det, **u),
                                 stop_details=types.SimpleNamespace(type="refusal", category=category, explanation=None)
                                 if stop == "refusal" else None)


def plan(*items):
    PLAN[:] = list(items)
    CALLS.clear()


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def ledger_lines():
    f = Path(am.ledger_path())
    return [json.loads(l) for l in f.read_text().splitlines()] if f.exists() else []


class Kit:
    """a temp issue: params, regions, the placeholder out/issue.json, two zoom images, zooms.json"""

    def __init__(self, zooms=True):
        self.d = tempfile.mkdtemp(prefix="api_single_")
        t = Path(self.d)
        self.P = t / "params.json"
        self.P.write_text(json.dumps({"task_id": TID, "pages": [
            {"page_id": "sn83035083_18700113_e1_s02", "lccn": "sn83035083", "place": "ravenna", "state": "Ohio",
             "page_seq": 2}]}))
        (t / "regions.json").write_text(json.dumps({"regions": [
            {"page_id": "sn83035083_18700113_e1_s02", "page_seq": 2, "box": [0.5, 0.817, 0.689, 0.937]}]}))
        (t / "out").mkdir()
        self.placeholder()
        self.zooms = []
        for k, box in enumerate(([0.49, 0.717, 0.699, 0.997], [0.1, 0.1, 0.3, 0.3]), 1):
            img = t / f"z{k}.jpg"
            img.write_bytes(b"\xff\xd8\xff" + bytes([k]))
            self.zooms.append({"path": str(img), "page_seq": 2, "page_id": "sn83035083_18700113_e1_s02", "box": box,
                               "kind": "zoom"})
        (t / "zooms.json").write_text(json.dumps(self.zooms))

    def placeholder(self):
        (Path(self.d) / "out" / "issue.json").write_text(json.dumps(
            {"schema": compact_tsv.SCHEMA, "issue": TID, "reports": [], "pages_checked": [], "screen": None, "notes": None}))

    def issue(self):
        return json.loads((Path(self.d) / "out" / "issue.json").read_text())

    def tsv(self):
        return Path(self.d) / compact_tsv.TSV_NAME

    def close(self):
        shutil.rmtree(self.d, ignore_errors=True)


def read(k, *plan_items, model="sonnet", effort="medium"):
    plan(*plan_items)
    return sr.read_single(TID, str(k.P), k.d, k.zooms, model, effort, None, engine="api")


# ---------------------------------------------------------------- the request and the record
def test_request_shape_and_record():
    k = Kit()
    try:
        r = read(k, resp(GOOD))
        assert r["ok"] and not r["retried"] and r["answered"], r
        (kw,) = CALLS
        assert kw["model"] == "claude-sonnet-5" and kw["max_tokens"] == 16000 and kw["system"] == sr.SYS, kw.keys()
        assert kw["thinking"] == {"type": "adaptive"} and kw["output_config"] == {"effort": "medium"}, kw
        assert set(kw) == {"model", "max_tokens", "system", "messages", "thinking", "output_config"}, kw.keys()
        (m,) = kw["messages"]
        assert m["role"] == "user"
        c = m["content"]
        assert c[0] == {"type": "text", "text": sr.rules_text(), "cache_control": {"type": "ephemeral"}}
        assert c[1]["type"] == "text" and c[1]["text"].startswith(f"\n\nISSUE {TID}") and "cache_control" not in c[1]
        imgs = [b for b in c if b["type"] == "image"]
        assert len(imgs) == 2 and all(b["source"]["type"] == "base64" and b["source"]["media_type"] == "image/jpeg"
                                      for b in imgs), imgs
        assert imgs[0]["source"]["data"] == base64.b64encode(open(k.zooms[0]["path"], "rb").read()).decode()
        assert c[c.index(imgs[0]) - 1]["text"].startswith("image 1: page 2, box") and c[-1]["text"] == sr.TAIL
        assert sum(1 for b in c if "cache_control" in b) == 1
        # the same text as the CLI path sees
        assert "".join(b["text"] for b in c if b["type"] == "text" and "image " not in b["text"][:6]).startswith(
            sr.head(TID, str(k.P), k.zooms))
        assert r["cost"] == SONNET_COST and r["tokens"] == 53500 and r["calls"] == 1, r
        assert r["usage"] == {"in": 1000, "cache_read": 50000, "cache_write": 2000, "out": 500, "think": 0}, r["usage"]
        t = k.tsv().read_text()
        assert t.startswith("P\t2\nR\t2") and "Wheat\t\t1 10" in t
        assert compact_tsv.to_json(k.d)["reports"][0]["rows"][0]["price_text"] == "1 10"    # what finish converts
        # the client: made once per process, no api key of its own, the SDK's retries and the lane's timeout
        assert len(MADE) == 1 and MADE[0] == {"api_key": None, "max_retries": 2, "timeout": 900}, MADE
    finally:
        k.close()
    # Haiku: neither thinking nor effort; a full model id passes through; thinking tokens when reported
    plan(resp(GOOD, think=120))
    r = sr.api_call([{"type": "text", "text": "x"}], "haiku", "medium")
    kw = CALLS[-1]
    assert kw["model"] == "claude-haiku-4-5-20251001" and "thinking" not in kw and "output_config" not in kw, kw
    assert r["ok"] and r["cost"] == HAIKU_COST and r["usage"]["think"] == 120 and r["tokens"] == 53500, r
    plan(resp(GOOD))
    sr.api_call([{"type": "text", "text": "x"}], "claude-opus-5", "high")
    assert CALLS[-1]["model"] == "claude-opus-5" and CALLS[-1]["output_config"] == {"effort": "high"}
    # MARKET_API_KEY: a key of the organization that holds the credits, else the SDK's own resolution
    sr._CLIENT.clear()
    os.environ["MARKET_API_KEY"] = "sk-test"
    try:
        sr.api_client()
        assert MADE[-1]["api_key"] == "sk-test", MADE[-1]
        assert "MARKET_API_KEY" in am.credential_hint()
    finally:
        os.environ.pop("MARKET_API_KEY")
        sr._CLIENT.clear()
    assert am.credential_hint().startswith("SDK default")
    assert sr.api_request([], "sonnet", "xhigh")["output_config"] == {"effort": "xhigh"}


def test_prices_and_names():
    for mid, (pi, pw, pr, po) in am.PRICES.items():
        use = {"in": 1_000_000, "cache_write": 1_000_000, "cache_read": 1_000_000, "out": 1_000_000}
        assert abs(am.cost_usd(mid, use) - (pi + pw + pr + po)) < 1e-6, mid
    assert am.cost_usd("sonnet", am.usage_split(U)) == SONNET_COST
    assert am.cost_usd("claude-haiku-5-5", {"in": 100000, "out": 1000}) == round((100000 * 0.10 + 1000 * 0.5) / 1e6, 6)
    warned = []
    assert am.cost_usd("claude-foo-9", {"in": 5}, warn=warned.append) == 0.0 and len(warned) == 1, warned
    assert am.cost_usd("claude-foo-9", {"in": 5}, warn=warned.append) == 0.0 and len(warned) == 1   # warned once
    assert "no price known" in warned[0] and am.PRICES_DATE in warned[0]
    assert am.model_id("sonnet") == "claude-sonnet-5" and am.model_id("Haiku") == "claude-haiku-4-5-20251001"
    assert am.model_id("opus") == "claude-opus-5-5" and am.model_id("claude-sonnet-5-5") == "claude-sonnet-5-5"
    assert am.display_name("sonnet") == "Claude Sonnet 5" and am.display_name("claude-haiku-4-5-20251001") == "Claude Haiku 4.5"
    assert am.display_name("claude-foo-9").startswith("Claude Foo 9")
    assert am.no_thinking("haiku") and not am.no_thinking("claude-haiku-5-5") and not am.no_thinking("sonnet")
    assert am.usage_split(None) == dict.fromkeys(am.USAGE_KEYS, 0) and am.usage_split(U)["cache_write"] == 2000
    assert am.billed_tokens(am.usage_split(U)) == 53500


# ---------------------------------------------------------------- retry, MORE, refusal, max_tokens
def test_retry_on_invalid_reply():
    k = Kit()
    try:
        r = read(k, resp(BAD), resp(GOOD))
        assert r["ok"] and r["retried"] and "needs at least one price row" in r["first_errors"][0], r
        c1, c2 = [c["messages"][0]["content"] for c in CALLS]
        assert c1[-1]["text"] == sr.TAIL and c2[-2]["text"] == sr.TAIL
        assert "failed the format check" in c2[-1]["text"] and "Your earlier reply" in c2[-1]["text"]
        assert c2[:len(c1)] == c1                       # the same message, the retry text after it
        assert r["cost"] == round(2 * SONNET_COST, 6) and r["tokens"] == 2 * 53500 and r["calls"] == 2
    finally:
        k.close()


def test_more_enlarges_and_rereads():
    k = Kit()
    old, fetched = pz.fetch_box, []

    def fake_fetch(page, page_id, box, P, pages):
        fetched.append(box)
        os.makedirs(pages, exist_ok=True)
        p = os.path.join(pages, f"big{len(fetched)}.jpg")
        open(p, "wb").write(b"\xff\xd8\xff\x09")
        return p
    pz.fetch_box = fake_fetch
    try:
        r = read(k, resp(GOOD + "MORE\t1\tbottom\n"), resp(GOOD))
        assert r["ok"] and r["enlarged"] == 1 and r["more_rounds"] == 1 and len(CALLS) == 2, r
        assert fetched and fetched[0][3] == 1.0 and fetched[0][1] == 0.717, fetched      # grown downwards
        imgs = [b for b in CALLS[1]["messages"][0]["content"] if b["type"] == "image"]
        assert imgs[0]["source"]["data"] == base64.b64encode(b"\xff\xd8\xff\x09").decode()
        assert json.loads((Path(k.d) / "zooms.json").read_text())[0].get("enlarged")
    finally:
        pz.fetch_box = old
        k.close()


def test_refusal_and_max_tokens():
    k = Kit()
    try:
        n0 = len(ledger_lines())
        r = read(k, resp("", stop="refusal", category="cyber"))
        assert not r["ok"] and r["call_failed"] and r["answered"] and r["errors"] == ["refusal (cyber)"], r
        assert len(CALLS) == 1 and not k.tsv().exists() and r["cost"] == SONNET_COST   # no retry; the call is paid
        r = read(k, resp(GOOD[:30], stop="max_tokens"))
        assert not r["ok"] and r["errors"][0].startswith("max_tokens: the reply was cut off at 16000"), r
        assert len(CALLS) == 1 and r["answered"]
        assert len(ledger_lines()) == n0 + 2
    finally:
        k.close()


# ---------------------------------------------------------------- the error chain
def test_error_chain():
    sleeps = []
    real_sleep = sr.time.sleep
    sr.time.sleep = lambda s: sleeps.append(s)
    c = [{"type": "text", "text": "x"}]
    try:
        plan(AuthenticationError(AUTH_MSG))
        r = sr.api_call(c, "sonnet", "medium", tid="T")
        assert r["auth"] and not r["ok"] and not r.get("credits") and r["calls"] == 1, r
        assert r["error"].startswith("authentication_error (401)") and ra.is_auth_error(r["error"]), r["error"]
        plan(PermissionDeniedError(PERM_MSG))
        r = sr.api_call(c, "sonnet", "medium")
        assert r["auth"] and r["error"].startswith("permission_error (403)") and ra.is_auth_error(r["error"]), r
        plan(BadRequestError(CREDITS_MSG))
        r = sr.api_call(c, "sonnet", "medium")
        assert r["auth"] and r["credits"] and r["error"].startswith(ra.CREDITS_FIX), r
        assert ra.is_credits_error(r["error"]) and not ra.is_auth_error(r["error"])
        plan(BadRequestError("Error code: 400 - {'error': {'message': 'max_tokens too large'}}"))
        r = sr.api_call(c, "sonnet", "medium")
        assert not r["auth"] and not r["ok"] and r["error"].startswith("API error 400") and r["calls"] == 1, r
        # 429: wait the retry-after header (capped, default 30) and try again, up to 4 times
        plan(RateLimitError("429", headers={"retry-after": "2"}), resp(GOOD))
        r = sr.api_call(c, "sonnet", "medium", tid="T")
        assert r["ok"] and r["calls"] == 2 and sleeps == [2.0], (r, sleeps)
        sleeps.clear()
        plan(RateLimitError("429", headers={"retry-after": "900"}), RateLimitError("429"), RateLimitError("429"),
             RateLimitError("429"), RateLimitError("429"))
        r = sr.api_call(c, "sonnet", "medium")
        assert not r["ok"] and r["error"].startswith("rate limited (429) after 4 waits") and r["calls"] == 5, r
        assert sleeps == [120.0, 30.0, 30.0, 30.0], sleeps
        sleeps.clear()
        # 5xx and connection errors: one more try, as the CLI path
        plan(InternalServerError("500"), resp(GOOD))
        r = sr.api_call(c, "sonnet", "medium")
        assert r["ok"] and r["calls"] == 2, r
        plan(InternalServerError("500"), InternalServerError("500"))
        r = sr.api_call(c, "sonnet", "medium")
        assert not r["ok"] and not r["answered"] and r["error"] == "API error 500: 500" and r["calls"] == 2, r
        plan(APIConnectionError("Connection error."), resp(GOOD))
        assert sr.api_call(c, "sonnet", "medium")["ok"]
        plan(APITimeoutError("Request timed out"), APITimeoutError("Request timed out"))
        r = sr.api_call(c, "sonnet", "medium")
        assert not r["ok"] and r["error"].startswith("APITimeoutError") and r["calls"] == 2 and not sleeps, r
        assert not PLAN
    finally:
        sr.time.sleep = real_sleep


# ---------------------------------------------------------------- the spend ledger
def test_ledger_and_spend():
    f = Path(am.ledger_path())
    assert f == Path(LOGS) / "api_spend.jsonl"
    f.unlink(missing_ok=True)
    sr.API_WHO["who"] = "Jane (Claude Sonnet 5 API, medium)"
    plan(resp(GOOD), resp(GOOD, usage=dict(U, output_tokens=1500)))
    sr.api_call([{"type": "text", "text": "x"}], "sonnet", "medium", tid="A")
    sr.api_call([{"type": "text", "text": "x"}], "sonnet", "medium", tid="B")
    plan(InternalServerError("500"), resp(GOOD))
    sr.api_call([{"type": "text", "text": "x"}], "haiku", "medium", tid="B")
    lines = ledger_lines()
    assert len(lines) == 3 and set(lines[0]) == {"ts", "who", "tid", "model", "usage", "cost", "calls", "kind"}, lines
    assert lines[0]["who"] == "Jane (Claude Sonnet 5 API, medium)" and lines[0]["tid"] == "A"
    assert lines[0]["model"] == "claude-sonnet-5" and lines[0]["cost"] == SONNET_COST and lines[0]["calls"] == 1
    assert lines[0]["usage"] == {"in": 1000, "cache_read": 50000, "cache_write": 2000, "out": 500, "think": 0}
    assert lines[2]["model"] == "claude-haiku-4-5-20251001" and lines[2]["calls"] == 2 and lines[2]["kind"] == "read"
    assert abs(float(time.time()) - am.line_time(lines[0])) < 60
    s = am.spend_summary(0)
    assert s["calls"] == 4 and s["issues"] == 2 and s["lines"] == 3, s
    assert abs(s["usd"] - (2 * SONNET_COST + 0.01 + HAIKU_COST)) < 1e-6, s     # 1000 more output tokens: $0.01
    assert s["read_usd"] == s["usd"] and s["screen_usd"] == 0
    line = am.spend_line("2026-01-01")
    head = f"API spend since 2026-01-01: ${s['usd']:.2f} in 4 calls on 2 issues"
    assert line.startswith(head) and "reading $" in line and "page screen $0.00" in line, line
    assert am.spend_line().startswith("API spend since " + time.strftime("%Y-%m-01")), am.spend_line()
    out = subprocess.run([PY, str(ROOT / "scripts/markets/single_reader.py"), "spend", "--since", "2026-01-01"],
                         capture_output=True, text=True, env=dict(os.environ, LANES_LOG_DIR=LOGS), timeout=60)
    assert out.returncode == 0 and out.stdout.startswith(head), out
    # the incremental reader: new lines only, a half-written line waits
    t0 = am.line_time(lines[1])
    L = am.Ledger(t0).update()
    assert L.pos == f.stat().st_size and L.total(0) == s["usd"] and L.month_total() == s["usd"], (L.pos, L.rows)
    assert L.run_total() == round(s["usd"] - SONNET_COST, 6) or L.run_total() == s["usd"]   # from line 1 on (same second)
    with open(f, "a") as fh:
        fh.write(json.dumps({"ts": "2026-12-10T10:00:00", "cost": 1.5, "tid": "C", "calls": 1, "kind": "screen"}) + "\n")
        fh.write('{"ts": "2026-12-10T10:00:01", "cost": 9')       # being written
    pos = L.pos
    L.update()
    assert L.pos == pos + len(json.dumps({"ts": "2026-12-10T10:00:00", "cost": 1.5, "tid": "C", "calls": 1, "kind": "screen"})) + 1
    assert abs(L.total(0) - (s["usd"] + 1.5)) < 1e-6
    with open(f, "a") as fh:
        fh.write("}\n")
    L.update()
    assert abs(L.total(0) - (s["usd"] + 10.5)) < 1e-6 and L.pos == f.stat().st_size
    assert am.spend_summary(0)["screen_usd"] == 1.5
    f.unlink()


# ---------------------------------------------------------------- one_issue with a fake feeder
FAKE_FEEDER = r'''import json, os, sys
sys.path.insert(0, os.environ["MARKETS"])
import compact_tsv
log, argv = os.environ["FAKE_FLOG"], sys.argv[1:]
open(log, "a").write("feeder " + " ".join(argv[:2]) + "\n")
if argv[0] == "next":
    n = sum(1 for l in open(log) if l.startswith("feeder next"))
    tids = json.loads(os.environ["FAKE_TIDS"])
    if n <= len(tids):
        print("WIDTH 1 | running 0\n\nSTART %s  (1 regions, 2 images pre-fetched)\nPROMPT: ..." % tids[n - 1])
    else:
        print("WAIT: nothing ready yet")
elif argv[0] == "finish":
    w = os.environ["FAKE_W"]
    why = argv[argv.index("--why") + 1] if "--why" in argv else None
    if compact_tsv.pending(w):
        compact_tsv.to_json(w)                   # as the real finish: the reply becomes out/issue.json
    if compact_tsv.no_reading(w):
        open(log, "a").write("why " + (why or "DEFAULT") + "\n")
        print("NO READING %s: no issue.tsv was written and out/issue.json is untouched, so nothing was submitted; "
              "the issue is released (open for others again)." % argv[1])
        sys.exit(4)
    d = json.load(open(os.path.join(w, "out", "issue.json")))
    if os.environ.get("FAKE_FIX") == "1" and not os.path.exists(os.path.join(w, ".fixed")):
        open(os.path.join(w, ".fixed"), "w").write("x")
        print("FIX NEEDED: fix %s, then run the same finish again" % os.path.join(w, "issue.tsv"))
        sys.exit(1)
    open(log, "a").write("tokens " + argv[argv.index("--tokens") + 1] + " reports " + str(len(d["reports"])) + "\n")
    print("OK submitted")
elif argv[0] == "release-left":
    open(log, "a").write("release-left " + argv[argv.index("--why") + 1] + "\n")
    print("RELEASED 1 unread issues; they are open for others again.")
'''


def _lane(k, tids, *plan_items, zooms=True, fix=False, issues=5):
    t = Path(k.d)
    who = "Tester (Claude Sonnet 5 API, medium)"
    fd = t / "feed" / "tester-claude-sonnet-5-api-medium"
    fd.mkdir(parents=True, exist_ok=True)
    handed = {tid: {"task_id": tid, "params_file": str(k.P), "workdir": k.d, "zooms": k.zooms if zooms else []} for tid in tids}
    (fd / "state.json").write_text(json.dumps({"handed": handed}))
    (t / "fake_feeder.py").write_text(FAKE_FEEDER)
    (t / "flog").unlink(missing_ok=True)
    os.environ.update(FAKE_FLOG=str(t / "flog"), FAKE_TIDS=json.dumps(tids), FAKE_W=k.d, MARKET_FEED_DIR=str(t / "feed"),
                      MARKETS=str(ROOT / "scripts" / "markets"), FAKE_FIX="1" if fix else "0")
    plan(*plan_items)
    old = sr.FEEDER
    sr.FEEDER = t / "fake_feeder.py"
    a = argparse.Namespace(who=who, issues=issues, model="sonnet", lean_model=None, effort="medium", cmd=None,
                           engine="api", codex_args=None)
    try:
        sr.lane(a)
    finally:
        sr.FEEDER = old
        os.environ.pop("MARKET_FEED_DIR")
    return (t / "flog").read_text().splitlines(), a


def test_release_paths_and_lane_goes_on():
    k = Kit()
    try:
        P = json.loads(k.P.read_text())
        # a check reading: released for a Claude Code lane without a model call; the lane goes on to the next issue
        k.P.write_text(json.dumps({**P, "reread": "check"}))
        fl, a = _lane(k, [TID + "_R", TID], resp(GOOD))
        assert fl == ["feeder next --who", "feeder finish " + TID + "_R", f"why {sr.API_RELEASE_WHY} (check reading)",
                      "feeder next --who", "feeder finish " + TID, "tokens 53500 reports 1", "feeder next --who"], fl
        assert len(CALLS) == 1 and a.issues == 5
        k.P.write_text(json.dumps(P))
        # a rescue re-read stays on the single shot
        k.P.write_text(json.dumps({**P, "reread": "rescue"}))
        k.placeholder()
        fl, a = _lane(k, [TID + "_R"], resp(GOOD))
        assert fl[1:3] == ["feeder finish " + TID + "_R", "tokens 53500 reports 1"], fl
        k.P.write_text(json.dumps(P))
        # no pre-fetched zooms
        k.placeholder()
        fl, a = _lane(k, [TID], zooms=False)
        assert fl[1:3] == ["feeder finish " + TID, f"why {sr.API_RELEASE_WHY} (no images pre-fetched)"] and not CALLS, fl
        # a reply still invalid after the retry: released, and the next issue is read
        k.placeholder()
        fl, a = _lane(k, [TID, TID], resp(BAD), resp(BAD), resp(GOOD))
        assert fl[1:3] == ["feeder finish " + TID, f"why {sr.API_RELEASE_WHY} (reply still invalid after the retry)"], fl
        assert fl[4:6] == ["feeder finish " + TID, "tokens 53500 reports 1"] and len(CALLS) == 3 and a.issues == 5, fl
        assert not k.tsv().exists() or k.issue()["reports"]
        # a refusal: released with its reason
        k.placeholder()
        fl, a = _lane(k, [TID], resp("", stop="refusal", category="bio"))
        assert fl[2] == f"why {sr.API_RELEASE_WHY} (refusal (bio))", fl
        # FIX NEEDED from finish: the converted reply is undone (placeholder back, no issue.tsv) and the issue released
        k.placeholder()
        fl, a = _lane(k, [TID], resp(GOOD), fix=True)
        assert fl[1:4] == ["feeder finish " + TID, "feeder finish " + TID, f"why {sr.API_RELEASE_WHY} (FIX NEEDED from finish)"], fl
        assert not k.tsv().exists() and k.issue()["reports"] == [] and k.issue()["schema"] == compact_tsv.SCHEMA
        # the model calls themselves failed: finish prints NO READING with the default note and the lane stops
        k.placeholder()
        fl, a = _lane(k, [TID, TID], InternalServerError("500"), InternalServerError("500"))
        assert fl == ["feeder next --who", "feeder finish " + TID, "why DEFAULT"] and a.issues == 0, fl
    finally:
        k.close()


def test_auth_and_credits_stop_the_lane():
    k = Kit()
    marker = Path(ra.marker_file())
    try:
        marker.unlink(missing_ok=True)
        fl, a = _lane(k, [TID, TID], AuthenticationError(AUTH_MSG))
        assert fl == ["feeder next --who", "feeder release-left --who", "release-left api login expired"], fl
        assert a.issues == 0 and len(CALLS) == 1          # no retry, no second issue
        m = json.loads(marker.read_text())
        assert m["engine"] == "api" and m["kind"] == "login" and "authentication_error" in m["error"], m
        assert ra.expired_since(time.time() - 60) and ra.log_auth_error(ROOT / "README.md") is None
        marker.unlink()
        fl, a = _lane(k, [TID, TID], BadRequestError(CREDITS_MSG))
        assert fl == ["feeder next --who", "feeder release-left --who", "release-left api credits exhausted"], fl
        assert a.issues == 0 and len(CALLS) == 1
        m = json.loads(marker.read_text())
        assert m["kind"] == "credits" and m["error"].startswith(ra.CREDITS_FIX), m
        assert ra.expired_line("api", "CMD", m["error"]) == f"{ra.CREDITS_FIX}; then start again with: CMD"
        marker.unlink()
    finally:
        k.close()
        marker.unlink(missing_ok=True)


def test_reader_auth_api_texts():
    assert "`ant auth login`" in ra.login_fix("api") and "MARKET_API_KEY" in ra.login_fix("api")
    assert ra.short_fix("api") == "`ant auth login`" and ra.short_fix("claude") == "`claude /login`"
    line = ra.expired_line("api", "python3 scripts/lanes.py --who Jane --engine api --max-usd 5")
    assert line.startswith("LOGIN EXPIRED: run `ant auth login`") and "MARKET_API_KEY" in line and line.endswith(
        "start again with: python3 scripts/lanes.py --who Jane --engine api --max-usd 5"), line
    assert ra.expired_line("codex", "X") == ra.expired_line("codex", "X", "some other error")
    assert ra.is_auth_error(AUTH_MSG) and ra.is_auth_error(PERM_MSG) and not ra.is_auth_error(CREDITS_MSG)
    assert ra.is_credits_error(CREDITS_MSG) and not ra.is_credits_error("rate limit") and not ra.is_credits_error(None)
    assert not ra.is_auth_error("Error code: 500 - overloaded") and not ra.is_auth_error("permission to read the page")


# ---------------------------------------------------------------- lanes.py: the api engine (unit level)
def _lanes():
    return _load("lanes_api", "scripts/lanes.py")


def _args(**kw):
    b = dict(engine="api", who="Jane", reader=None, model=None, effort=None, pin=False, cmd=None, codex_args=None,
             issues_per_run=6, lanes=8, max_issues=None, hours=None, max_usd=None, month_cap=200.0, _t0=time.time())
    b.update(kw)
    return argparse.Namespace(**b)


def test_lanes_api_units():
    L = _lanes()
    a = _args()
    c0 = L.reader_conf(a)
    assert (c0["structure"], c0["model"], c0["effort"]) == ("single", "sonnet", "medium"), c0   # the claude settings
    a.qwho = L.api_label(a.who, c0["model"], c0["effort"])
    assert a.qwho == "Jane (Claude Sonnet 5 API, medium)" and L.qwho(a) == a.qwho
    assert L.api_label("Jane (GPT-6.1 Terra, xhigh)", "sonnet", "medium") == "Jane (Claude Sonnet 5 API, medium)"
    assert L.api_label("Jane", "claude-opus-5", "high") == "Jane (Claude Opus 5 API, high)"
    cmd = L.lane_cmd(a, 1)
    assert cmd == [L.PY, str(ROOT / "scripts" / "markets" / "single_reader.py"), "lane", "--engine", "api", "--who",
                   a.qwho, "--issues", "6", "--model", "sonnet", "--effort", "medium"], cmd
    assert L.lane_env(a) is None and L.read_meters("api", None) == {}
    q = _load("queue_api", "scripts/queue.py")
    assert not q.non_claude(a.qwho) and q.model_gate(a.qwho, "market_local") is None
    # a central "lean" structure runs as the single shot, with a notice
    su = _load("self_update_api", "scripts/self_update.py")
    old = su.reader_settings
    try:
        L.self_update.reader_settings = lambda e: {"structure": "lean", "model": "opus", "effort": "medium"} if e == "claude" else {}
        b = _args()
        c1 = L.reader_conf(b)
        assert c1["structure"] == "single" and c1["model"] == "opus", c1
        assert "no agent lane" in json.loads(b._conf_key)[1][0]
    finally:
        L.self_update.reader_settings = old
    # the budget: --max-usd since the start, --month-cap this month
    a = _args(max_usd=5.0)
    assert L.budget_state(a, 0, spend={"run": 4.99, "month": 100.0}) is None
    assert L.budget_state(a, 0, spend={"run": 5.0, "month": 100.0}) == "USD budget reached ($5.00 of --max-usd 5 spent since the start)"
    assert L.budget_state(a, 0, spend={"run": 1.0, "month": 200.0}) == "monthly cap reached ($200.00 of --month-cap 200 spent this month)"
    assert L.budget_state(a, 0, spend=None) is None and L.budget_state(_args(max_issues=3), 3) == "issue budget reached (3 of --max-issues 3 read)"
    # the preflight: one free models.list call; the login fix on a refusal; skipped for tests
    MODELS["fail"] = AuthenticationError(AUTH_MSG)
    try:
        why = L.api_preflight()
        assert why and "did not accept the credentials" in why and "`ant auth login`" in why and "SDK default" in why, why
        MODELS["fail"] = BadRequestError(CREDITS_MSG)
        assert L.api_preflight().startswith(ra.CREDITS_FIX)
        MODELS["fail"] = None
        assert L.api_preflight() is None
        MODELS["fail"] = AuthenticationError(AUTH_MSG)
        os.environ["LANES_SKIP_API_CHECK"] = "1"
        assert L.api_preflight() is None
    finally:
        MODELS["fail"] = None
        os.environ.pop("LANES_SKIP_API_CHECK", None)
    # argument checks (argparse, before any lock or network)
    env = dict(os.environ, LANES_LOG_DIR=LOGS)
    r = subprocess.run([PY, str(ROOT / "scripts/lanes.py"), "--who", "Jane", "--engine", "api"], capture_output=True,
                       text=True, env=env, cwd=ROOT, timeout=60)
    assert r.returncode == 2 and "--engine api needs a budget" in r.stderr, r.stderr
    r = subprocess.run([PY, str(ROOT / "scripts/lanes.py"), "--who", "Jane", "--engine", "claude", "--max-usd", "5"],
                       capture_output=True, text=True, env=env, cwd=ROOT, timeout=60)
    assert r.returncode == 2 and "--max-usd is for --engine api only" in r.stderr, r.stderr
    r = subprocess.run([PY, str(ROOT / "scripts/lanes.py"), "--who", "Jane", "--engine", "api", "--max-usd", "0"],
                       capture_output=True, text=True, env=env, cwd=ROOT, timeout=60)
    assert r.returncode == 2 and "--max-usd must be more than 0" in r.stderr, r.stderr


FAKE_API_READER = r'''#!/usr/bin/env python3
import json, os, sys, time, datetime as dt
from pathlib import Path
open(os.environ["EVENTS"], "a").write("lane-start " + " ".join(sys.argv[1:]) + "\n")
f = Path(os.environ["LANES_LOG_DIR"]) / "api_spend.jsonl"
with open(f, "a") as fh:          # one read issue of $1.25
    fh.write(json.dumps({"ts": dt.datetime.now().isoformat(timespec="seconds"), "who": "x", "tid": "T", "model": "claude-sonnet-5",
                         "usage": {}, "cost": 1.25, "calls": 1, "kind": "read"}) + "\n")
d = Path(os.environ["MARKET_FEED_DIR"])
for _ in range(600):
    time.sleep(1)
    try:
        if any(json.loads(p.read_text()).get("stopping") for p in d.glob("*/state.json")):
            break
    except ValueError:
        pass
open(os.environ["EVENTS"], "a").write("lane-exit\n")
'''


def test_lanes_api_live_stops_at_max_usd():
    """lanes.py --engine api with a fake feeder and reader: the queue label, --no-rereads to the feeder, the ledger read
    every meter check, a gentle stop at --max-usd (exit 0)"""
    caps = _load("test_lanes_caps_api", "scripts/tests/test_lanes_caps.py")
    tmp = Path(tempfile.mkdtemp(prefix="api_lanes_live_"))
    try:
        env, _ = caps.setup(tmp)
        (tmp / "env_feeder.py").write_text(
            "import os, sys\nopen(os.environ['EVENTS'], 'a').write('feeder-argv ' + ' '.join(sys.argv[1:]) + '\\n')\n"
            f"exec(open({str(tmp / 'fake_feeder.py')!r}).read())\n")
        reader = tmp / "fake_api_reader.py"
        reader.write_text(FAKE_API_READER)
        reader.chmod(0o755)
        env.update(LANES_FEEDER=str(tmp / "env_feeder.py"), LANES_SINGLE_READER=str(reader), LANES_SKIP_API_CHECK="1",
                   LANES_SKIP_SCREEN_CHECK="1", LANES_METER_EVERY="5")
        env.pop("LANES_METER_FILE", None)
        who = "Api Live Test"
        out = open(tmp / "run.log", "w")
        p = subprocess.Popen([PY, str(ROOT / "scripts/lanes.py"), "--who", who, "--engine", "api", "--lanes", "2",
                              "--max-usd", "2"], cwd=ROOT, env=env, stdout=out, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL)
        try:
            caps.wait_for(lambda: caps.events(tmp).count("lane-exit") >= 2 or p.poll() is not None, 150, "two lanes ran")
            caps.wait_for(lambda: p.poll() is not None, 120, "lanes.py stops at --max-usd")
        finally:
            if p.poll() is None:
                p.terminate()
            out.close()
        log = (tmp / "run.log").read_text()
        ev = (tmp / "events.txt").read_text().splitlines()
        assert p.returncode == 0, log
        assert "USD budget reached ($2.50 of --max-usd 2 spent since the start)" in log, log
        assert "recorded in the queue as 'Api Live Test (Claude Sonnet 5 API, medium)'" in log and "runs unmetered" in log, log
        assert any(l.startswith("feeder-argv run ") and "--no-rereads" in l and "Api Live Test (Claude Sonnet 5 API, medium)" in l
                   for l in ev), ev
        starts = [l for l in ev if l.startswith("lane-start")]
        assert len(starts) == 2 and all("--engine api" in l and "--model sonnet --effort medium" in l for l in starts), starts
        assert "feeder-release-left" in ev or "feeder-released" in ev, ev
        assert "queue cleanup: done" in log, log
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- the Haiku page screen through the API
def test_haiku_screen_api_path():
    os.environ["MARKET_SCREEN_API"] = "1"
    d = tempfile.mkdtemp(prefix="api_screen_")
    try:
        assert hs.api_mode() and hs.available()
        paths = []
        for n in ["overview.jpg"] + [f"q_{q}.jpg" for q in hs.QUARTERS]:
            p = os.path.join(d, n)
            open(p, "wb").write(b"\xff\xd8\xff" + n.encode())
            paths.append(p)
        page = {"page_seq": 3, "paper": "The True Northerner", "pub_date": "1903-10-16", "task_id": "T9"}
        Path(am.ledger_path()).unlink(missing_ok=True)
        plan(resp('{"market_report": "local", "local_quarters": ["r2c1", "nope"], "confidence": "high"}'))
        v = hs.classify(paths, page)
        assert v == {"market_report": "local", "local_quarters": ["r2c1"], "confidence": "high",
                     "cost_usd": round(HAIKU_COST, 5), "tokens": 53500}, v
        kw = CALLS[-1]
        assert kw["model"] == "claude-haiku-4-5-20251001" and kw["max_tokens"] == 256 and kw["system"] == hs.SYSTEM, kw
        assert set(kw) == {"model", "max_tokens", "system", "messages"}, kw.keys()
        c = kw["messages"][0]["content"]
        assert len([b for b in c if b["type"] == "image"]) == 5 and not any("cache_control" in b for b in c)
        assert c[0] == {"type": "text", "text": "whole page"} and "page 3" in c[-1]["text"]
        assert c[1]["source"]["data"] == base64.b64encode(open(paths[0], "rb").read()).decode()
        lines = ledger_lines()
        assert len(lines) == 1 and lines[0]["kind"] == "screen" and lines[0]["tid"] == "T9" and lines[0]["who"] == "screen"
        assert am.spend_summary(0)["screen_usd"] == round(HAIKU_COST, 4)
        # failures reach last_failure()
        plan(InternalServerError("Error code: 500 - overloaded"))
        assert hs.classify(paths, page) is None and hs.last_failure().startswith("api error 500 (InternalServerError)")
        plan(APIConnectionError("Connection error."))
        assert hs.classify(paths, page) is None and "APIConnectionError" in hs.last_failure()
        plan(resp("I cannot tell"))
        assert hs.classify(paths, page) is None and hs.last_failure().startswith("reply not understood")
        plan(resp("", stop="refusal"))
        assert hs.classify(paths, page) is None and "refusal" in hs.last_failure()
        # screen_issue passes the task id and records the model
        P = Path(d) / "params.json"
        P.write_text(json.dumps({"task_id": "T9", "pages": [{"page_id": "p1", "page_seq": 1, "paper": "x", "pub_date": "y"}]}))
        old = hs.page_views
        hs.page_views = lambda pg, pages_dir, native=False: paths
        try:
            plan(resp('{"market_report": "none", "local_quarters": [], "confidence": "high"}'))
            out = hs.screen_issue(str(P), d)
            assert out["model"] == "claude-haiku-4-5-20251001 (api)" and out["pages"]["1"]["market_report"] == "none", out
            assert out["cost_usd"] == round(HAIKU_COST, 5) and ledger_lines()[-1]["tid"] == "T9"
        finally:
            hs.page_views = old
        try:
            from PIL import Image  # noqa: F401
            plan(resp('{"market_report": "local", "local_quarters": ["r1c1"], "confidence": "medium"}'))
            ok, why = hs.self_test()
            assert ok and why == f"local (medium), ${round(HAIKU_COST, 5)}", (ok, why)
        except ImportError:
            pass
        # without the SDK the screen is not available in API mode; the CLI mode is unchanged
        sys.modules["anthropic"] = None
        try:
            assert not hs.sdk_available() and not hs.available()
        finally:
            sys.modules["anthropic"] = fake
        os.environ["MARKET_SCREEN_API"] = "0"
        assert not hs.api_mode() and hs.available() == (shutil.which(hs.CLAUDE) is not None)
        Path(am.ledger_path()).unlink(missing_ok=True)
    finally:
        os.environ.pop("MARKET_SCREEN_API", None)
        shutil.rmtree(d, ignore_errors=True)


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
    shutil.rmtree(LOGS, ignore_errors=True)
    sys.exit(1 if fails else 0)
