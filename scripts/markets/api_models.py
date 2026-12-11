"""The Claude Platform API as a reader engine: model ids, prices, the client and the spend ledger. Shared by
scripts/markets/single_reader.py (--engine api) and scripts/markets/haiku_screen.py (MARKET_SCREEN_API=1), so the two
never disagree about what a token costs (notes/api_lane.md).

Nothing here imports `anthropic` at module load: the claude and codex engines run on machines without the SDK.
"""
import datetime as dt, json, os, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# the release note prefix of an issue the API lane gives back for a Claude Code lane (single_reader.api_release);
# lanes.py passes it to its feeder as `--skip-released-note`, so this engine's feeder never re-claims (and pays for)
# such an issue, while Claude Code lanes still see it
RELEASE_PREFIX = "api lane:"

# The Claude Code CLI's model aliases and the API model ids they stood for, measured 2026-12-10 with
# `claude -p --model <alias>` (the result event's model): the API lane reads with the same model as the plan lanes.
# A full model id passes through unchanged (model_id()).
ALIASES = {"sonnet": "claude-sonnet-5", "haiku": "claude-haiku-4-5-20251001", "opus": "claude-opus-5-5"}

# USD per million tokens: (input, 5-minute cache write, cache read, output),
# platform.claude.com/docs/en/about-claude/pricing as of 2026-12-10. Haiku 5.5: the rate for prompts up to 100k tokens.
PRICES = {
    "claude-sonnet-5": (2.00, 2.50, 0.20, 10.00),
    "claude-sonnet-5-5": (2.00, 2.50, 0.10, 10.00),
    "claude-haiku-4-5-20251001": (1.00, 1.25, 0.10, 5.00),
    "claude-haiku-5-5": (0.10, 0.125, 0.01, 0.50),
    "claude-opus-5-5": (4.00, 5.00, 0.20, 20.00),
    "claude-opus-5": (5.00, 6.25, 0.50, 25.00),
}
PRICES_DATE = "2026-12-10"

# display names for the queue's --who label ("Jane (Claude Sonnet 5 API, medium)"): it must contain "Claude" so that
# scripts/queue.py non_claude() stays False (CLAUDE_WORDS) and the lane gets second readings like a Claude lane
NAMES = {"claude-sonnet-5": "Claude Sonnet 5", "claude-sonnet-5-5": "Claude Sonnet 5.5",
         "claude-haiku-4-5-20251001": "Claude Haiku 4.5", "claude-haiku-5-5": "Claude Haiku 5.5",
         "claude-opus-5-5": "Claude Opus 5.5", "claude-opus-5": "Claude Opus 5"}

USAGE_KEYS = ("in", "cache_read", "cache_write", "out", "think")
_WARNED = set()


def model_id(alias_or_id):
    """the API model id for a CLI alias (sonnet, haiku, opus); any other name is taken as a model id"""
    s = (alias_or_id or "").strip()
    return ALIASES.get(s.lower(), s)


def display_name(mid):
    """"Claude Sonnet 5" for claude-sonnet-5; an unknown id is prettified ("Claude X Y") so it still says Claude"""
    mid = model_id(mid)
    if mid in NAMES:
        return NAMES[mid]
    parts = [p for p in mid.replace("claude-", "", 1).split("-") if p]
    name = " ".join(p.capitalize() for p in parts if not (p.isdigit() and len(p) == 8))
    return ("Claude " + name).strip()


def no_thinking(mid):
    """True for the models that take neither adaptive thinking nor output_config.effort (Haiku 4.5)"""
    return model_id(mid).startswith("claude-haiku-4")


def price_of(mid):
    return PRICES.get(model_id(mid))


def usage_split(u):
    """{"in", "cache_read", "cache_write", "out", "think"} from an API response's usage (object or dict); think is the
    thinking part of out when the API reports it (output_tokens_details.thinking_tokens), else 0"""
    if u is None:
        return dict.fromkeys(USAGE_KEYS, 0)
    g = (lambda k: u.get(k)) if isinstance(u, dict) else (lambda k: getattr(u, k, None))
    det = g("output_tokens_details")
    think = (det.get("thinking_tokens") if isinstance(det, dict) else getattr(det, "thinking_tokens", None)) if det else 0
    return {"in": g("input_tokens") or 0, "cache_read": g("cache_read_input_tokens") or 0,
            "cache_write": g("cache_creation_input_tokens") or 0, "out": g("output_tokens") or 0, "think": think or 0}


def billed_tokens(use):
    """the four billed categories summed (thinking is part of out), as single_reader's tokens field"""
    return sum((use or {}).get(k) or 0 for k in ("in", "cache_read", "cache_write", "out"))


def cost_usd(mid, use, warn=print):
    """the call's cost in USD from its usage split and PRICES; 0 (and one warning per model) for an unknown model"""
    p = price_of(mid)
    if not p:
        if model_id(mid) not in _WARNED:
            _WARNED.add(model_id(mid))
            warn(f"WARNING: no price known for model {model_id(mid)!r} (api_models.PRICES, {PRICES_DATE}): its cost is "
                 "recorded as 0; add it to the table")
        return 0.0
    use = use or {}
    return round(((use.get("in") or 0) * p[0] + (use.get("cache_write") or 0) * p[1]
                  + (use.get("cache_read") or 0) * p[2] + (use.get("out") or 0) * p[3]) / 1e6, 6)


# ---------------------------------------------------------------- the client
def sdk_available():
    """True if the anthropic package imports here (the api engine and the screen's API mode need it)"""
    try:
        import anthropic  # noqa: F401
        return True
    except Exception:
        return False


def credential_hint():
    """where the client's credentials come from, for logs: never requires ANTHROPIC_API_KEY (scripts/doctor.py fails
    when it is set, because the `claude` CLI would then bill the API)"""
    if os.environ.get("MARKET_API_KEY"):
        return "MARKET_API_KEY is set (a Console API key)"
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "ANTHROPIC_API_KEY is set (note: scripts/doctor.py fails with it set, because the claude CLI would bill the API)"
    return ("SDK default: ANTHROPIC_AUTH_TOKEN or the `ant` profile (~/.config/anthropic; the SDK refreshes the "
            "profile's token itself)")


def make_client(timeout=600.0, max_retries=1):
    """anthropic.Anthropic for the reader: MARKET_API_KEY if set, else the SDK's own resolution (ANTHROPIC_API_KEY,
    ANTHROPIC_AUTH_TOKEN, the `ant auth login` profile). max_retries: the SDK's own retries of 408/409/429/5xx and
    connection errors, with backoff, before our error handling sees anything (one, so a hung connection costs at
    most 2 x timeout; single_reader adds one more try on a 5xx only)."""
    import anthropic
    return anthropic.Anthropic(api_key=os.environ.get("MARKET_API_KEY") or None, max_retries=max_retries,
                               timeout=timeout)


# ---------------------------------------------------------------- the spend ledger (work/lanes/api_spend.jsonl)
def ledger_path():
    return Path(os.environ.get("LANES_LOG_DIR", str(ROOT / "work" / "lanes"))) / "api_spend.jsonl"


_LEDGER_WARNED = []


def ledger_line(who, tid, mid, use, cost, calls, kind):
    return {"ts": dt.datetime.now().isoformat(timespec="seconds"), "t": round(time.time(), 3), "who": who, "tid": tid,
            "model": model_id(mid), "usage": {k: (use or {}).get(k) or 0 for k in USAGE_KEYS},
            "cost": round(cost or 0.0, 6), "calls": calls, "kind": kind}


def append_line(line):
    """append one JSON line to the ledger (raises OSError when it cannot)"""
    f = ledger_path()
    f.parent.mkdir(parents=True, exist_ok=True)
    with open(f, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(line) + "\n")


def record_spend(who, tid, mid, use, cost, calls, kind="read"):
    """append one line: {"ts": ISO local time, "t": POSIX seconds, "who", "tid", "model", "usage", "cost", "calls",
    "kind"}; kind "read" (single_reader) or "screen" (haiku_screen). Never raises: the first failure is one warning
    on stderr (the call is already paid; lanes.py's preflight checks the ledger can be written before a run)."""
    line = ledger_line(who, tid, mid, use, cost, calls, kind)
    try:
        append_line(line)
    except OSError as e:
        if not _LEDGER_WARNED:
            _LEDGER_WARNED.append(str(e))
            print(f"WARNING: the API spend ledger {ledger_path()} cannot be written ({e}): this call's cost "
                  f"${line['cost']:.4f} and any later one are not recorded", file=sys.stderr, flush=True)
    return line


def ledger_start(who):
    """lanes.py --engine api preflight: append a {"kind": "start"} line for this run (totals ignore it). Returns None,
    or why the ledger cannot be written."""
    try:
        append_line(ledger_line(who, None, "", {}, 0.0, 0, "start"))
    except OSError as e:
        return f"the spend ledger {ledger_path()} cannot be written ({e})"
    return None


def month_start(now=None):
    """the first of the current month, local time (POSIX seconds)"""
    n = dt.datetime.now() if now is None else dt.datetime.fromtimestamp(now)
    return n.replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()


def line_time(line):
    """POSIX seconds of a ledger line: its "t" (POSIX time, written since 2026-12-10), else its "ts" parsed as local
    time (older lines; a DST change can shift those by an hour), else None"""
    try:
        return float(line["t"])
    except (KeyError, TypeError, ValueError):
        pass
    try:
        return dt.datetime.fromisoformat(line["ts"]).timestamp()
    except (KeyError, TypeError, ValueError):
        return None


class Ledger:
    """Reads the ledger incrementally (only the bytes added since the last update): totals since t0 (a run's start,
    counting only the lines of this run's --who when `who` is given, so two runs on one machine do not count each
    other) and since the first of the current month (every line of THIS CHECKOUT's ledger: a wiped cloud session
    starts at 0 and two machines do not share it; the authoritative balance is platform.claude.com/spending/billing).
    A run's "start" lines (ledger_start) are not counted."""

    def __init__(self, t0, path=None, who=None):
        self.t0, self.path, self.who, self.pos, self.rows = t0, path, who, 0, []

    def update(self):
        p = Path(self.path) if self.path else ledger_path()
        try:
            with open(p, "rb") as f:
                f.seek(self.pos)
                chunk = f.read()
        except OSError:
            return self
        if not chunk:
            return self
        tail = chunk.rfind(b"\n")      # a line still being written is read next time
        if tail < 0:
            return self
        self.pos += tail + 1
        for raw in chunk[:tail].decode("utf-8", "replace").splitlines():
            try:
                d = json.loads(raw)
            except ValueError:
                continue
            t = line_time(d)
            if t is not None and (d.get("kind") or "read") != "start":
                self.rows.append((t, float(d.get("cost") or 0), d.get("tid"), int(d.get("calls") or 0),
                                  d.get("kind") or "read", d.get("who")))
        return self

    def total(self, since, who=None):
        return round(sum(r[1] for r in self.rows if r[0] >= since and (who is None or r[5] == who)), 6)

    def run_total(self):
        return self.total(self.t0, self.who)

    def month_total(self, now=None):
        return self.total(month_start(now))


def spend_summary(since, path=None):
    """{"usd", "calls", "issues", "read_usd", "screen_usd", "lines"} of the ledger lines at or after POSIX time since"""
    L = Ledger(since, path).update()
    rows = [r for r in L.rows if r[0] >= since]
    return {"usd": round(sum(r[1] for r in rows), 4), "calls": sum(r[3] for r in rows),
            "issues": len({r[2] for r in rows if r[2]}), "lines": len(rows),
            "read_usd": round(sum(r[1] for r in rows if r[4] == "read"), 4),
            "screen_usd": round(sum(r[1] for r in rows if r[4] == "screen"), 4)}


def spend_line(since_date=None, path=None):
    """one line for `single_reader.py spend [--since YYYY-MM-DD]`: total USD, calls and issues since the date (default:
    the first of the current month)"""
    if since_date:
        since = dt.datetime.strptime(since_date, "%Y-%m-%d").timestamp()
    else:
        since = month_start()
    s = spend_summary(since, path)
    day = dt.datetime.fromtimestamp(since).strftime("%Y-%m-%d")
    return (f"API spend since {day}: ${s['usd']:.2f} in {s['calls']} calls on {s['issues']} issues "
            f"(reading ${s['read_usd']:.2f}, page screen ${s['screen_usd']:.2f}; {s['lines']} ledger lines, "
            f"{ledger_path() if not path else path}; this checkout's ledger only: the balance is at "
            "platform.claude.com/spending/billing)")


if __name__ == "__main__":
    print(spend_line(sys.argv[1] if len(sys.argv) > 1 else None))
