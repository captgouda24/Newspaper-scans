"""Tests of the API reader engine (scripts/markets/single_reader.py --engine api, scripts/lanes.py --engine api,
scripts/markets/haiku_screen.py MARKET_SCREEN_API=1; notes/api_lane.md) with a FAKE `anthropic` module: no network, no
credits spent, a few seconds (plus about a minute for one live lanes.py run with a fake feeder and reader).

  python3 scripts/tests/test_api_single.py      # or: python3 -m pytest scripts/tests/test_api_single.py

The fake client records every messages.create() call and answers from a plan (responses or SDK exceptions), so the
tests check: the request shape (the alias mapped to the model id, system prompt, max_tokens, adaptive thinking and
effort for Sonnet and neither for Haiku, the cache marker on the rules block, images as base64 blocks), the cost
arithmetic against api_models.PRICES, the retry on an invalid reply and the MORE re-read, refusal and max_tokens, the
error chain (401/403 -> auth stop, "credit balance is too low" -> credits stop, also when met in the MORE re-read or
the retry; 429 -> wait, then give up as rate limited; 5xx -> one more request without SDK retries; connection errors
-> no extra try), the spend ledger ("t", who, "start" lines, the run's --who scope) and `spend`, one_issue's release
path (`feeder.py finish ID --release WHY`) for a check reading / no zooms / a reply still invalid / FIX NEEDED / a
rate-limited lane (which stops), the lane stopping when the calls themselves fail, the queue's `claim
--skip-released-note` and the feeder's `finish --release`, reader_auth's api texts, lanes.py's lane_cmd / api_label /
pinned model / budget_state / preflight / argument checks, a live lanes.py run pausing on a rate-limited lane and
stopping at --max-usd, and the Haiku page screen through the API (with the missing-SDK message).
"""
import argparse, atexit, base64, importlib.util, io, json, os, shutil, subprocess, sys, tempfile, time, types
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable
LOGS = tempfile.mkdtemp(prefix="api_single_logs_")
atexit.register(shutil.rmtree, LOGS, True)   # (also under pytest, which never reaches the __main__ block)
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

PLAN, CALLS, MADE, OPTS = [], [], [], []   # planned answers, recorded create kwargs, client kwargs, with_options kwargs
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

    def with_options(self, **kw):
        OPTS.append(kw)
        return self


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
WHO = "Tester (Claude Sonnet 5 API, medium)"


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
    OPTS.clear()


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def ledger_lines():
    f = Path(am.ledger_path())
    return [json.loads(l) for l in f.read_text().splitlines()] if f.exists() else []


def quiet_sleep():
    """patch time.sleep (the 429 waits) to record instead of sleeping; returns (sleeps, restore)"""
    sleeps, real = [], sr.time.sleep
    sr.time.sleep = lambda s: sleeps.append(s)
    return sleeps, (lambda: setattr(sr.time, "sleep", real))


def fake_fetch_box():
    """patch prefetch_zooms.fetch_box (the MORE re-read's enlarged zoom); returns (fetched boxes, restore)"""
    old, fetched = pz.fetch_box, []

    def fetch(page, page_id, box, P, pages):
        fetched.append(box)
        os.makedirs(pages, exist_ok=True)
        p = os.path.join(pages, f"big{len(fetched)}.jpg")
        open(p, "wb").write(b"\xff\xd8\xff\x09")
        return p
    pz.fetch_box = fetch
    return fetched, (lambda: setattr(pz, "fetch_box", old))


class Kit:
    """a temp issue: params, regions, the placeholder out/issue.json, two zoom images, zooms.json"""

    def __init__(self):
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
        assert r["ok"] and not r["retried"] and r["answered"] and not r["rate_limited"], r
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
        # the client: made once per process, no api key of its own, ONE SDK retry, a 600 s request timeout
        assert len(MADE) == 1 and MADE[0] == {"api_key": None, "max_retries": 1, "timeout": 600}, MADE
        assert not OPTS                                     # a plain call: no with_options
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


def test_prices_names_and_usage_split():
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
    assert am.billed_tokens(am.usage_split(U)) == 53500 and am.RELEASE_PREFIX == "api lane:"
    # usage_split reads the SDK's usage object and the CLI's usage dict alike; single_reader.usage_of is the latter
    cli = {"input_tokens": 3476, "cache_read_input_tokens": 2247, "cache_creation_input_tokens": 0, "output_tokens": 1091,
           "output_tokens_details": {"thinking_tokens": 300}}
    want = {"in": 3476, "cache_read": 2247, "cache_write": 0, "out": 1091, "think": 300}
    assert am.usage_split(cli) == want and sr.usage_of(cli) == want
    assert sr.usage_of(None) == dict.fromkeys(am.USAGE_KEYS, 0) == sr.usage_of({}) == am.usage_split(None)
    assert sr.usage_of({"input_tokens": 5, "output_tokens_details": {}}) == {"in": 5, "cache_read": 0, "cache_write": 0,
                                                                            "out": 0, "think": 0}
    obj = types.SimpleNamespace(input_tokens=1, cache_creation_input_tokens=None, cache_read_input_tokens=2, output_tokens=3,
                                output_tokens_details=types.SimpleNamespace(thinking_tokens=2))
    assert am.usage_split(obj) == {"in": 1, "cache_read": 2, "cache_write": 0, "out": 3, "think": 2}
    assert am.sdk_available()                                   # (the fake module)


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
    fetched, restore = fake_fetch_box()
    try:
        r = read(k, resp(GOOD + "MORE\t1\tbottom\n"), resp(GOOD))
        assert r["ok"] and r["enlarged"] == 1 and r["more_rounds"] == 1 and len(CALLS) == 2, r
        assert fetched and fetched[0][3] == 1.0 and fetched[0][1] == 0.717, fetched      # grown downwards
        imgs = [b for b in CALLS[1]["messages"][0]["content"] if b["type"] == "image"]
        assert imgs[0]["source"]["data"] == base64.b64encode(b"\xff\xd8\xff\x09").decode()
        assert json.loads((Path(k.d) / "zooms.json").read_text())[0].get("enlarged")
    finally:
        restore()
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


def test_auth_met_in_more_reread_or_retry():
    """a 401/403 or the credits 400 after a MORE re-read or in the retry is still an auth stop (not an invalid reply)"""
    k = Kit()
    fetched, restore = fake_fetch_box()
    try:
        r = read(k, resp(GOOD + "MORE\t1\tbottom\n"), BadRequestError(CREDITS_MSG))
        assert r["auth"] and r["credits"] and not r["ok"] and r["call_failed"], r
        assert r["errors"][0].startswith(ra.CREDITS_FIX) and r["enlarged"] == 1 and r["calls"] == 2, r
        assert r["cost"] == SONNET_COST and r["tokens"] == 53500 and not r["retried"]     # the paid first call counted
        assert r["usage"]["in"] == 1000 and not k.tsv().exists()
        r = read(k, resp(BAD), AuthenticationError(AUTH_MSG))
        assert r["auth"] and not r["credits"] and r["retried"] and r["errors"][0].startswith("authentication_error"), r
        assert r["calls"] == 2 and r["cost"] == SONNET_COST
    finally:
        restore()
        k.close()


# ---------------------------------------------------------------- the error chain
def test_error_chain():
    sleeps, restore = quiet_sleep()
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
        # 429: wait the retry-after header (capped at 120, default 20) and try again, up to 4 times, then give up as
        # rate limited; the give-up text matches reader_auth.LIMIT_RE, the wait lines do not
        plan(RateLimitError("429", headers={"retry-after": "2"}), resp(GOOD))
        logged, real_log = [], sr.log
        sr.log = logged.append
        try:
            r = sr.api_call(c, "sonnet", "medium", tid="T")
            assert r["ok"] and r["calls"] == 2 and sleeps == [2.0] and not OPTS, (r, sleeps)
            assert len(logged) == 1 and "throttled" in logged[0] and not ra.LIMIT_RE.search(logged[0]), logged
            sleeps.clear()
            plan(RateLimitError("429", headers={"retry-after": "900"}), RateLimitError("429"), RateLimitError("429"),
                 RateLimitError("429"), RateLimitError("429"))
            r = sr.api_call(c, "sonnet", "medium")
            assert not r["ok"] and r["rate_limited"] and r["error"].startswith("rate limited (429) after 4 waits"), r
            assert r["calls"] == 5 and sleeps == [120.0, 20.0, 20.0, 20.0] and ra.LIMIT_RE.search(r["error"]), sleeps
            assert all(not ra.LIMIT_RE.search(l) for l in logged), logged
        finally:
            sr.log = real_log
        sleeps.clear()
        # 5xx: one more request, without the SDK's own retries on top (at most 3 requests of API_TIMEOUT in all)
        plan(InternalServerError("500"), resp(GOOD))
        r = sr.api_call(c, "sonnet", "medium")
        assert r["ok"] and r["calls"] == 2 and OPTS == [{"max_retries": 0}], (r, OPTS)
        plan(InternalServerError("500"), InternalServerError("500"))
        r = sr.api_call(c, "sonnet", "medium")
        assert not r["ok"] and not r["answered"] and r["error"] == "API error 500: 500" and r["calls"] == 2, r
        # a connection error or timeout: the SDK already retried once; no extra try here
        plan(APIConnectionError("Connection error."))
        r = sr.api_call(c, "sonnet", "medium")
        assert not r["ok"] and r["calls"] == 1 and r["error"].startswith("APIConnectionError") and not OPTS, r
        plan(APITimeoutError("Request timed out"))
        r = sr.api_call(c, "sonnet", "medium")
        assert not r["ok"] and r["error"].startswith("APITimeoutError") and r["calls"] == 1 and not sleeps, r
        assert not PLAN
    finally:
        restore()


# ---------------------------------------------------------------- the spend ledger
def test_ledger_and_spend():
    f = Path(am.ledger_path())
    assert f == Path(LOGS) / "api_spend.jsonl"
    f.unlink(missing_ok=True)
    sr.API_WHO["who"] = WHO
    try:
        plan(resp(GOOD), resp(GOOD, usage=dict(U, output_tokens=1500)))
        sr.api_call([{"type": "text", "text": "x"}], "sonnet", "medium", tid="A")
        sr.api_call([{"type": "text", "text": "x"}], "sonnet", "medium", tid="B")
        plan(InternalServerError("500"), resp(GOOD))
        sr.api_call([{"type": "text", "text": "x"}], "haiku", "medium", tid="B")
        lines = ledger_lines()
        assert len(lines) == 3 and set(lines[0]) == {"ts", "t", "who", "tid", "model", "usage", "cost", "calls", "kind"}, lines
        assert lines[0]["who"] == WHO and lines[0]["tid"] == "A"
        assert lines[0]["model"] == "claude-sonnet-5" and lines[0]["cost"] == SONNET_COST and lines[0]["calls"] == 1
        assert lines[0]["usage"] == {"in": 1000, "cache_read": 50000, "cache_write": 2000, "out": 500, "think": 0}
        assert lines[2]["model"] == "claude-haiku-4-5-20251001" and lines[2]["calls"] == 2 and lines[2]["kind"] == "read"
        assert abs(time.time() - lines[0]["t"]) < 60 and am.line_time(lines[0]) == lines[0]["t"]
        assert am.line_time({"ts": "2026-12-10T10:00:00"}) == time.mktime((2026, 12, 10, 10, 0, 0, 0, 0, -1))  # old lines
        assert am.line_time({"t": "bad", "ts": "nope"}) is None and am.line_time({}) is None
        s = am.spend_summary(0)
        assert s["calls"] == 4 and s["issues"] == 2 and s["lines"] == 3, s
        assert abs(s["usd"] - (2 * SONNET_COST + 0.01 + HAIKU_COST)) < 1e-6, s     # 1000 more output tokens: $0.01
        assert s["read_usd"] == s["usd"] and s["screen_usd"] == 0
        line = am.spend_line("2026-01-01")
        head = f"API spend since 2026-01-01: ${s['usd']:.2f} in 4 calls on 2 issues"
        assert line.startswith(head) and "reading $" in line and "page screen $0.00" in line and "this checkout" in line, line
        assert am.spend_line().startswith("API spend since " + time.strftime("%Y-%m-01")), am.spend_line()
        out = subprocess.run([PY, str(ROOT / "scripts/markets/single_reader.py"), "spend", "--since", "2026-01-01"],
                             capture_output=True, text=True, env=dict(os.environ, LANES_LOG_DIR=LOGS), timeout=60)
        assert out.returncode == 0 and out.stdout.startswith(head), out
        # the incremental reader: new lines only; a half-written line waits; "start" lines are not counted
        t0 = lines[1]["t"]
        L = am.Ledger(t0).update()
        assert L.pos == f.stat().st_size and L.total(0) == s["usd"] and L.month_total() == s["usd"], (L.pos, L.rows)
        # from line 1 on (line 0 too when both were written within the same millisecond)
        since1 = {round(s["usd"] - SONNET_COST, 6), round(s["usd"], 6)}
        assert L.run_total() in since1, L.run_total()
        assert am.ledger_start(WHO) is None and len(ledger_lines()) == 4 and ledger_lines()[-1]["kind"] == "start"
        L.update()
        assert L.total(0) == s["usd"] and len(L.rows) == 3                     # the start line is ignored
        with open(f, "a") as fh:
            fh.write(json.dumps({"ts": "2026-12-10T10:00:00", "t": 1.0, "cost": 1.5, "tid": "C", "calls": 1,
                                 "kind": "screen", "who": "Other (Claude Sonnet 5 API, medium)"}) + "\n")
            fh.write('{"ts": "2026-12-10T10:00:01", "t": ' + str(t0 + 1) + ', "cost": 9')       # being written
        pos = L.pos
        L.update()
        assert L.pos == pos + f.stat().st_size - pos - len('{"ts": "2026-12-10T10:00:01", "t": ' + str(t0 + 1) + ', "cost": 9')
        assert abs(L.total(0) - (s["usd"] + 1.5)) < 1e-6
        with open(f, "a") as fh:
            fh.write(', "who": "' + WHO + '"}\n')
        L.update()
        assert abs(L.total(0) - (s["usd"] + 10.5)) < 1e-6 and L.pos == f.stat().st_size
        assert am.spend_summary(0)["screen_usd"] == 1.5
        # the run total counts this run's --who only (two runs on one machine); the month total every line
        mine = am.Ledger(t0, who=WHO).update()
        assert any(abs(mine.run_total() - (x + 9)) < 1e-6 for x in since1), mine.run_total()   # not the other run's 1.5
        # the month total takes every line of the file whatever its who (the 1.5 line is dated 1970 by its "t": out)
        assert abs(mine.month_total() - (s["usd"] + 9)) < 1e-6, mine.month_total()
        assert abs(am.Ledger(0, who="Other (Claude Sonnet 5 API, medium)").update().run_total() - 1.5) < 1e-6
        assert am.Ledger(t0, who="Nobody").update().run_total() == 0.0
        # a ledger that cannot be written: one warning on stderr, the call's record still returned; ledger_start says why
        os.environ["LANES_LOG_DIR"] = str(f)          # a file where a directory is needed
        am._LEDGER_WARNED.clear()
        err = io.StringIO()
        try:
            with __import__("contextlib").redirect_stderr(err):
                l1 = am.record_spend(WHO, "X", "sonnet", {"in": 1}, 0.5, 1)
                l2 = am.record_spend(WHO, "X", "sonnet", {"in": 1}, 0.5, 1)
            assert l1["cost"] == 0.5 and l2["cost"] == 0.5 and err.getvalue().count("WARNING") == 1, err.getvalue()
            assert "cannot be written" in err.getvalue() and "0.5000" in err.getvalue()
            why = am.ledger_start(WHO)
            assert why and "cannot be written" in why, why
        finally:
            os.environ["LANES_LOG_DIR"] = LOGS
            am._LEDGER_WARNED.clear()
        f.unlink()
    finally:
        sr.API_WHO["who"] = None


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
    if "--release" in argv:                      # finish ID --release WHY: given back unread, nothing submitted
        why = argv[argv.index("--release") + 1]
        open(log, "a").write("release " + why + "\n")
        print("RELEASED BY READER %s: %s" % (argv[1], why))
        sys.exit(0)
    if compact_tsv.pending(w):
        compact_tsv.to_json(w)                   # as the real finish: the reply becomes out/issue.json
    if compact_tsv.no_reading(w):
        open(log, "a").write("no-reading\n")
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
LANE_ENV = ("FAKE_FLOG", "FAKE_TIDS", "FAKE_W", "MARKETS", "FAKE_FIX", "MARKET_FEED_DIR")


def _lane(k, tids, *plan_items, zooms=True, fix=False, issues=5):
    """run sr.lane() against the fake feeder; returns (the feeder's log lines, the lane's log lines, the args)"""
    t = Path(k.d)
    fd = t / "feed" / "tester-claude-sonnet-5-api-medium"
    fd.mkdir(parents=True, exist_ok=True)
    handed = {tid: {"task_id": tid, "params_file": str(k.P), "workdir": k.d, "zooms": k.zooms if zooms else []} for tid in tids}
    (fd / "state.json").write_text(json.dumps({"handed": handed}))
    (t / "fake_feeder.py").write_text(FAKE_FEEDER)
    (t / "flog").unlink(missing_ok=True)
    saved = {v: os.environ.get(v) for v in LANE_ENV}
    os.environ.update(FAKE_FLOG=str(t / "flog"), FAKE_TIDS=json.dumps(tids), FAKE_W=k.d, MARKET_FEED_DIR=str(t / "feed"),
                      MARKETS=str(ROOT / "scripts" / "markets"), FAKE_FIX="1" if fix else "0")
    plan(*plan_items)
    old, logged, real_log = sr.FEEDER, [], sr.log
    sr.FEEDER = t / "fake_feeder.py"
    sr.log = lambda m: (logged.append(m), real_log(m))
    a = argparse.Namespace(who=WHO, issues=issues, model="sonnet", lean_model=None, effort="medium", cmd=None,
                           engine="api", codex_args=None)
    try:
        sr.lane(a)
    finally:
        sr.FEEDER, sr.log = old, real_log
        sr.API_WHO["who"] = None
        for v, val in saved.items():
            if val is None:
                os.environ.pop(v, None)
            else:
                os.environ[v] = val
    return (t / "flog").read_text().splitlines(), logged, a


def test_release_paths_and_lane_goes_on():
    k = Kit()
    rel = lambda why: f"release {sr.API_RELEASE_WHY} ({why})"     # noqa: E731
    try:
        P = json.loads(k.P.read_text())
        # a check reading: released for a Claude Code lane without a model call; the lane goes on to the next issue
        k.P.write_text(json.dumps({**P, "reread": "check"}))
        fl, lg, a = _lane(k, [TID + "_R", TID], resp(GOOD))
        assert fl == ["feeder next --who", "feeder finish " + TID + "_R", rel("check reading"), "feeder next --who",
                      "feeder finish " + TID, "tokens 53500 reports 1", "feeder next --who"], fl
        assert len(CALLS) == 1 and a.issues == 5 and f"{TID}_R: released for a Claude Code lane (check reading)" in lg
        assert sr.API_RELEASE_WHY.startswith(am.RELEASE_PREFIX) and sr.API_RATE_WHY.startswith(am.RELEASE_PREFIX)
        k.P.write_text(json.dumps(P))
        # a rescue re-read stays on the single shot
        k.P.write_text(json.dumps({**P, "reread": "rescue"}))
        k.placeholder()
        fl, lg, a = _lane(k, [TID + "_R"], resp(GOOD))
        assert fl[1:3] == ["feeder finish " + TID + "_R", "tokens 53500 reports 1"], fl
        k.P.write_text(json.dumps(P))
        # no pre-fetched zooms
        k.placeholder()
        fl, lg, a = _lane(k, [TID], zooms=False)
        assert fl[1:3] == ["feeder finish " + TID, rel("no images pre-fetched")] and not CALLS, fl
        # a reply still invalid after the retry: released, and the next issue is read
        k.placeholder()
        fl, lg, a = _lane(k, [TID, TID], resp(BAD), resp(BAD), resp(GOOD))
        assert fl[1:3] == ["feeder finish " + TID, rel("reply still invalid after the retry")], fl
        assert fl[4:6] == ["feeder finish " + TID, "tokens 53500 reports 1"] and len(CALLS) == 3 and a.issues == 5, fl
        assert any("released for a Claude Code lane (reply still invalid after the retry) $0.0440" in l for l in lg), lg
        # a refusal: released with its reason
        k.placeholder()
        fl, lg, a = _lane(k, [TID], resp("", stop="refusal", category="bio"))
        assert fl[2] == rel("refusal (bio)"), fl
        # FIX NEEDED from finish: the issue is released as it stands (the feeder's files are left alone)
        k.placeholder()
        fl, lg, a = _lane(k, [TID], resp(GOOD), fix=True)
        assert fl[1:4] == ["feeder finish " + TID, "feeder finish " + TID, rel("FIX NEEDED from finish")], fl
        assert k.tsv().exists() and k.issue()["reports"]
        # the model calls themselves failed: finish prints NO READING (the default note) and the lane stops
        k.placeholder()
        k.tsv().unlink()
        fl, lg, a = _lane(k, [TID, TID], InternalServerError("500"), InternalServerError("500"))
        assert fl == ["feeder next --who", "feeder finish " + TID, "no-reading"] and a.issues == 0, fl
    finally:
        k.close()


def test_rate_limited_lane_releases_and_stops():
    """giving up on 429s: the lane logs an API RATE LIMIT line (reader_auth.LIMIT_RE), releases the issue with the
    "api lane: rate limited" note and stops; lanes.py pauses on that line"""
    k = Kit()
    sleeps, restore = quiet_sleep()
    try:
        fl, lg, a = _lane(k, [TID, TID], *[RateLimitError("429", headers={"retry-after": "1"})] * 5)
        assert fl == ["feeder next --who", "feeder finish " + TID, "release " + sr.API_RATE_WHY] and a.issues == 0, fl
        assert sleeps == [1.0] * 4 and len(CALLS) == 5
        hit = [l for l in lg if "API RATE LIMIT:" in l]
        assert len(hit) == 1 and ra.LIMIT_RE.search(hit[0]) and "this lane stops" in hit[0], lg
        assert all(not ra.LIMIT_RE.search(l) for l in lg if "throttled" in l), lg
        logf = Path(k.d) / "lane.log"
        logf.write_text("\n".join(lg) + "\n")
        assert ra.log_limit_error(logf) and "rate limited (429) after 4 waits" in ra.log_limit_error(logf)
        # a lane that was throttled once and then read on is not a rate-limited lane
        k.placeholder()
        fl, lg, a = _lane(k, [TID], RateLimitError("429", headers={"retry-after": "1"}), resp(GOOD))
        assert fl[1:3] == ["feeder finish " + TID, "tokens 53500 reports 1"] and a.issues == 5, fl
        logf.write_text("\n".join(lg) + "\n")
        assert ra.log_limit_error(logf) is None, lg
    finally:
        restore()
        k.close()


def test_auth_and_credits_stop_the_lane():
    k = Kit()
    marker = Path(ra.marker_file())
    try:
        marker.unlink(missing_ok=True)
        fl, lg, a = _lane(k, [TID, TID], AuthenticationError(AUTH_MSG))
        assert fl == ["feeder next --who", "feeder release-left --who", "release-left api login expired"], fl
        assert a.issues == 0 and len(CALLS) == 1          # no retry, no second issue
        m = json.loads(marker.read_text())
        assert m["engine"] == "api" and m["kind"] == "login" and "authentication_error" in m["error"], m
        assert ra.expired_since(time.time() - 60) and ra.log_auth_error(ROOT / "README.md") is None
        marker.unlink()
        fl, lg, a = _lane(k, [TID, TID], BadRequestError(CREDITS_MSG))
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


# ---------------------------------------------------------------- the queue and the feeder: skipping and releasing
def test_queue_skip_released_note():
    Q = _load("queue_api_skip", "scripts/queue.py")
    tmp = Path(tempfile.mkdtemp(prefix="api_skip_"))
    old = Q.WT
    try:
        Q.WT = tmp
        ns = lambda p: argparse.Namespace(skip_released_note=p)       # noqa: E731
        assert Q.released_note_skips(ns("api lane:")) == set()         # no log yet
        (tmp / "released").mkdir()
        rows = [["2026-12-10T10:00:00", "T1", "Jane (Claude Sonnet 5 API, medium)", "api lane: needs the Opus agent reader (check reading)"],
                ["2026-12-10T10:01:00", "T2", "Jane (Claude Sonnet 5 API, medium)", "api lane: rate limited"],
                ["2026-12-10T10:02:00", "T2", "Someone", "no reading: the reader produced nothing (model calls failed?)"],
                ["2026-12-10T10:03:00", "T3", "Someone", "other reason"],
                ["2026-12-10T10:04:00", "T4", "Someone"],
                ["2026-12-10T10:05:00", "T5", "Jane", "API lane: upper case does not count"],
                ["2026-12-10T10:06:00", "T6", "Jane", "x"], ["2026-12-10T10:07:00", "T6", "Jane", "api lane: later"]]
        import csv
        with open(tmp / "released" / "log.csv", "w", newline="") as fh:
            csv.writer(fh).writerows(rows)
        assert Q.released_note_skips(ns("api lane:")) == {"T1", "T6"}             # the LAST row per tid wins
        assert Q.released_note_skips(ns("no reading")) == {"T2"} and Q.released_note_skips(ns(None)) == set()
        assert Q.released_note_skips(argparse.Namespace()) == set()
        # claim --skip-released-note is a flag of the CLI
        r = subprocess.run([PY, str(ROOT / "scripts/queue.py"), "claim", "--help"], capture_output=True, text=True, timeout=60)
        assert "--skip-released-note PREFIX" in r.stdout, r.stdout[-500:]
    finally:
        Q.WT = old
        shutil.rmtree(tmp, ignore_errors=True)


def test_feeder_finish_release():
    F = _load("feeder_api_rel", "scripts/markets/feeder.py")
    tmp = Path(tempfile.mkdtemp(prefix="api_finish_"))
    saved = os.environ.get("MARKET_FEED_DIR")
    os.environ["MARKET_FEED_DIR"] = str(tmp)
    rel = []
    old = F.release_many
    try:
        who = "Jane (Claude Sonnet 5 API, medium)"
        d = F.sdir(who)
        d.mkdir(parents=True, exist_ok=True)
        it = {"task_id": "T1", "params_file": "p", "workdir": "w", "at": "2026-12-10T10:00:00", "tok0": 5, "regions": 1}
        F.save(d, {"who": who, "handed": {"T1": it, "T2": dict(it, task_id="T2")}, "ready": [], "finished": []})
        F.release_many = lambda w, items, notes: rel.append((w, [i["task_id"] for i in items], notes)) or []
        base = dict(who=who, id="T1", tokens=0, notes="", next=False, brief=False, tsv=False)
        ns = lambda **kw: argparse.Namespace(**{**base, **kw})      # noqa: E731
        out = io.StringIO()
        with redirect_stdout(out):
            F.cmd_finish(ns(release="api lane: needs the Opus agent reader (check reading)"))
        assert out.getvalue().strip() == "RELEASED BY READER T1: api lane: needs the Opus agent reader (check reading)", out.getvalue()
        assert rel == [(who, ["T1"], "api lane: needs the Opus agent reader (check reading)")], rel
        s = F.load(d)
        assert "T1" not in s["handed"] and "T2" in s["handed"] and s["ready"] == [], s
        # the queue branch was busy: the issue goes back to this feeder's ready list (as the NO READING branch does)
        F.release_many = lambda w, items, notes: list(items)
        out = io.StringIO()
        with redirect_stdout(out):
            F.cmd_finish(ns(id="T2", release="api lane: rate limited"))
        assert out.getvalue().startswith("RELEASED BY READER T2: api lane: rate limited (the release failed"), out.getvalue()
        s = F.load(d)
        assert not s["handed"] and [x["task_id"] for x in s["ready"]] == ["T2"] and "at" not in s["ready"][0], s
        assert F.RELEASED_MARK == sr.RELEASED_MARK
        # finish --release and run --no-rereads / --skip-released-note are flags of the CLI
        for sub, flag in (("finish", "--release WHY"), ("run", "--skip-released-note PREFIX"), ("run", "--no-rereads")):
            r = subprocess.run([PY, str(ROOT / "scripts/markets/feeder.py"), sub, "--help"], capture_output=True,
                               text=True, timeout=60)
            assert flag in r.stdout, (sub, flag, r.stdout[-400:])
    finally:
        F.release_many = old
        if saved is None:
            os.environ.pop("MARKET_FEED_DIR", None)
        else:
            os.environ["MARKET_FEED_DIR"] = saved
        shutil.rmtree(tmp, ignore_errors=True)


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
    a._api_fixed = (c0["model"], c0["effort"])
    a.qwho = L.api_label(a.who, c0["model"], c0["effort"])
    assert a.qwho == "Jane (Claude Sonnet 5 API, medium)" and L.qwho(a) == a.qwho
    assert L.api_label("Jane (GPT-6.1 Terra, xhigh)", "sonnet", "medium") == "Jane (Claude Sonnet 5 API, medium)"
    assert L.api_label("Jane Doe", "claude-opus-5", "high") == "Jane Doe (Claude Opus 5 API, high)"
    cmd = L.lane_cmd(a, 1)
    assert cmd == [L.PY, str(ROOT / "scripts" / "markets" / "single_reader.py"), "lane", "--engine", "api", "--who",
                   a.qwho, "--issues", "6", "--model", "sonnet", "--effort", "medium"], cmd
    assert L.lane_env(a) is None and L.read_meters("api", None) == {}
    q = _load("queue_api", "scripts/queue.py")
    assert not q.non_claude(a.qwho) and q.model_gate(a.qwho, "market_local") is None
    old = L.self_update.reader_settings
    try:
        # a central change mid-run: the lanes keep the model and effort the queue label names (pinned at start)
        L.self_update.reader_settings = lambda e: {"structure": "single", "model": "opus", "effort": "high"} if e == "claude" else {}
        cmd = L.lane_cmd(a, 2)
        assert cmd[cmd.index("--model") + 1] == "sonnet" and cmd[cmd.index("--effort") + 1] == "medium", cmd
        # a central "lean" structure runs as the single shot, with a notice (a fresh start: nothing pinned yet)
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
    # the preflight: the ledger must take a "start" line, then one free models.list call; the login fix on a refusal
    f = Path(am.ledger_path())
    f.unlink(missing_ok=True)
    MODELS["fail"] = AuthenticationError(AUTH_MSG)
    try:
        why = L.api_preflight("Jane (Claude Sonnet 5 API, medium)")
        assert why and "did not accept the credentials" in why and "`ant auth login`" in why and "SDK default" in why, why
        lines = ledger_lines()
        assert len(lines) == 1 and lines[0]["kind"] == "start" and lines[0]["who"] == "Jane (Claude Sonnet 5 API, medium)"
        assert lines[0]["cost"] == 0 and am.Ledger(0).update().total(0) == 0.0 and not am.Ledger(0).update().rows
        MODELS["fail"] = BadRequestError(CREDITS_MSG)
        assert L.api_preflight("J").startswith(ra.CREDITS_FIX)
        MODELS["fail"] = None
        assert L.api_preflight("J") is None
        MODELS["fail"] = AuthenticationError(AUTH_MSG)
        os.environ["LANES_SKIP_API_CHECK"] = "1"
        assert L.api_preflight("J") is None and len(ledger_lines()) == 4
        os.environ["LANES_LOG_DIR"] = str(f)              # the ledger cannot be written: API NOT READY, even when skipped
        why = L.api_preflight("J")
        assert why and "spend ledger" in why and "cannot be written" in why, why
    finally:
        MODELS["fail"] = None
        os.environ.pop("LANES_SKIP_API_CHECK", None)
        os.environ["LANES_LOG_DIR"] = LOGS
        f.unlink(missing_ok=True)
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
argv = sys.argv[1:]
who = argv[argv.index("--who") + 1]
open(os.environ["EVENTS"], "a").write("lane-start " + " ".join(argv) + "\n")
f = Path(os.environ["LANES_LOG_DIR"]) / "api_spend.jsonl"
with open(f, "a") as fh:          # one read issue of $1.25 under this run's --who, and one of another run's
    for w, c in ((who, 1.25), ("Other (Claude Sonnet 5 API, medium)", 7.0)):
        fh.write(json.dumps({"ts": dt.datetime.now().isoformat(timespec="seconds"), "t": time.time(), "who": w, "tid": "T",
                             "model": "claude-sonnet-5", "usage": {}, "cost": c, "calls": 1, "kind": "read"}) + "\n")
if os.environ.get("FAKE_RATE") == "1":
    time.sleep(3)
    print("12:00:00 T: API RATE LIMIT: rate limited (429) after 4 waits: 429; releasing the issue, this lane stops", flush=True)
    open(os.environ["EVENTS"], "a").write("lane-exit\n")
    sys.exit(0)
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


def test_lanes_api_live_rate_limit_pause_and_max_usd():
    """lanes.py --engine api with a fake feeder and reader: the queue label, --no-rereads and --skip-released-note to
    the feeder, a rate-limited lane (found by its log, however long it ran) pausing new lanes and lowering the --auto
    count, the ledger read every meter check for THIS run's --who only, a gentle stop at --max-usd (exit 0)"""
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
                   LANES_SKIP_SCREEN_CHECK="1", LANES_METER_EVERY="5", FAKE_RATE="1")
        env.pop("LANES_METER_FILE", None)
        who = "Api Live Test"
        out = open(tmp / "run.log", "w")
        p = subprocess.Popen([PY, str(ROOT / "scripts/lanes.py"), "--who", who, "--engine", "api", "--auto", "--lanes", "4",
                              "--min-lanes", "2", "--max-usd", "2"], cwd=ROOT, env=env, stdout=out, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL)
        try:
            caps.wait_for(lambda: p.poll() is not None, 240, "lanes.py stops at --max-usd")
        finally:
            if p.poll() is None:
                p.terminate()
            out.close()
        log = (tmp / "run.log").read_text()
        ev = (tmp / "events.txt").read_text().splitlines()
        assert p.returncode == 0, log
        assert "API RATE LIMIT hit (" in log and "no new lanes until" in log, log
        assert "--auto: 2 lanes after the rate limit" in log, log
        n = [l for l in log.splitlines() if "USD budget reached ($" in l]
        assert n and "of --max-usd 2 spent since the start)" in n[0], log
        usd = float(n[0].split("USD budget reached ($")[1].split(" ")[0])
        starts = [l for l in ev if l.startswith("lane-start")]
        assert abs(usd - 1.25 * len(starts)) < 1e-6 and 1 <= len(starts) <= 4, (usd, starts)   # this run's lines only
        assert "recorded in the queue as 'Api Live Test (Claude Sonnet 5 API, medium)'" in log and "runs unmetered" in log, log
        assert any(l.startswith("feeder-argv run ") and "--no-rereads --skip-released-note api lane:" in l
                   and "Api Live Test (Claude Sonnet 5 API, medium)" in l for l in ev), ev
        assert all("--engine api" in l and "--model sonnet --effort medium" in l for l in starts), starts
        assert "feeder-release-left" in ev or "feeder-released" in ev, ev
        assert "queue cleanup: done" in log, log
        led = [json.loads(l) for l in (tmp / "lanes" / "api_spend.jsonl").read_text().splitlines()]
        assert led[0]["kind"] == "start" and led[0]["who"] == "Api Live Test (Claude Sonnet 5 API, medium)", led[0]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- the Haiku page screen through the API
def test_haiku_screen_api_path():
    saved = {k: os.environ.get(k) for k in ("MARKET_SCREEN_API", "MARKET_SCREEN_WHO")}
    os.environ["MARKET_SCREEN_API"] = "1"
    os.environ["MARKET_SCREEN_WHO"] = WHO
    d = tempfile.mkdtemp(prefix="api_screen_")
    old_which = hs.shutil.which
    try:
        assert hs.api_mode() and hs.available() and hs.broken_here() is None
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
        assert MADE[-1] == {"api_key": None, "max_retries": 1, "timeout": 240}, MADE[-1]
        lines = ledger_lines()
        assert len(lines) == 1 and lines[0]["kind"] == "screen" and lines[0]["tid"] == "T9" and lines[0]["who"] == WHO
        assert am.spend_summary(0)["screen_usd"] == round(HAIKU_COST, 4)
        assert am.Ledger(0, who=WHO).update().run_total() == round(HAIKU_COST, 6)      # the run's total includes its screen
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
            import PIL.Image  # noqa: F401
            plan(resp('{"market_report": "local", "local_quarters": ["r1c1"], "confidence": "medium"}'))
            ok, why = hs.self_test()
            assert ok and why == f"local (medium), ${round(HAIKU_COST, 5)}", (ok, why)
        except ImportError:
            pass
        # the CLI path parses the verdict the same way
        assert hs._verdict('x {"market_report": "both", "local_quarters": ["r1c1"]} y') == {"market_report": "both", "local_quarters": ["r1c1"]}
        assert hs._verdict('{"market_report": "maybe"}') is None and hs._verdict("no json") is None and hs._verdict("{bad") is None
        # without the SDK the screen is broken in API mode, and the stop names the SDK fix (not Pillow)
        F = _load("feeder_api_screen", "scripts/markets/feeder.py")
        sys.modules["anthropic"] = None
        try:
            assert not am.sdk_available() and not hs.available()
            bh = hs.broken_here()
            assert bh and bh.startswith("HAIKU SCREEN BROKEN HERE") and hs.SDK_FIX in bh and "pillow" not in bh.lower(), bh
            hs._LAST.reason = None
            assert hs._classify_api([], page) is None
            why = hs.last_failure()
            # (ModuleNotFoundError or ImportError, by Python version: either matches the feeder's LOCAL_FAIL)
            assert ("anthropic package is not installed (ImportError:" in why
                    or "anthropic package is not installed (ModuleNotFoundError:" in why) and hs.SDK_FIX in why, why
            assert F.local_screen_failure({"failed": [1], "fail_reason": why}) == why       # the feeder stops on it
            assert hs.SDK_FIX in F.haiku_screen.broken_here()                             # ... naming the SDK fix
        finally:
            sys.modules["anthropic"] = fake
        # the CLI mode is unchanged: available() asks for the claude command (whatever this machine has)
        os.environ["MARKET_SCREEN_API"] = "0"
        assert not hs.api_mode()
        hs.shutil.which = lambda x: "/usr/bin/claude"
        assert hs.available()
        hs.shutil.which = lambda x: None
        assert not hs.available() and hs.broken_here() is None
        Path(am.ledger_path()).unlink(missing_ok=True)
    finally:
        hs.shutil.which = old_which
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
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
    sys.exit(1 if fails else 0)
