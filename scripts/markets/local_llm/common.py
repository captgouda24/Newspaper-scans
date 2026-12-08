"""Shared pieces of the local/open-weight LLM evaluation for market_local (notes/local_llm/REPORT.md)."""
import base64, json, os, re, sys, threading, time, urllib.request, urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import prefetch_zooms as pz  # noqa: E402
import compact_tsv  # noqa: E402

EVAL = ROOT / "data" / "markets" / "local_llm_eval"
ISSUES = EVAL / "issues"
RUNS = EVAL / "runs"                      # committed: one JSON per model x issue (reply text, usage, timing)
IMG = ROOT / "work" / "local_llm" / "eval"
OPENROUTER = "https://openrouter.ai/api/v1/chat/completions"

# Single-shot transcription prompt: the production reader rules + compact TSV spec, "write issue.tsv" -> "reply".
SPEC_REPLY = compact_tsv.SPEC.replace("OUTPUT: write issue.tsv (path below), plain text,",
                                      "OUTPUT: reply with ONLY these lines (no code fence, no prose), plain text,")
RULES = pz.RULES_BASE + "\n" + SPEC_REPLY


def slug(m):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", m)


def b64(path):
    return base64.b64encode(open(path, "rb").read()).decode()


FEWSHOT = ["ML_sn88078580_18750820e1", "ML_sn85038120_19080521e1"]   # dev issues; their Opus readings (checked by
# hand against the image for the first) are the worked answers. Excluded from scoring of few-shot variants.


def transcribe_messages(tid, variant="v1", only=None):
    if variant.startswith("fs_"):          # few-shot: worked examples as earlier turns, then the issue
        base = variant[3:]
        msgs = []
        for ex in FEWSHOT:
            ans = json.load(open(RUNS / "claude_cli_opus" / f"{ex}.json"))["text"]
            msgs += transcribe_messages(ex, base)
            msgs.append({"role": "assistant", "content": clean(ans)})
        return msgs + transcribe_messages(tid, base, only)
    """OpenAI-style messages for one issue: rules (prompts.VARIANTS[variant]), then each zoom labelled as the
    production reader prompt does. only: indices (0-based) of the zooms to include (one-zoom-per-request mode)."""
    from prompts import VARIANTS
    zooms = json.load(open(ISSUES / tid / "zooms.json"))
    reg = json.load(open(ISSUES / tid / "regions.json"))
    hints = [(r["page_seq"], r["box"]) for r in reg.get("regions") or [] if r.get("distant_hint")]
    content = [{"type": "text", "text": VARIANTS[variant] + f"\n\nISSUE {tid}\nIMAGES (page_seq, page_id, page box shown):"}]
    for k, z in enumerate(zooms, 1):
        if only is not None and k - 1 not in only:
            continue
        h = " (distant hint)" if any(s == z["page_seq"] and pz._inside(b, z["box"]) for s, b in hints) else ""
        content.append({"type": "text", "text": f"Image {k}: page {z['page_seq']}, {z['page_id']}, box {z['box']}{h}"})
        content.append({"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b64(IMG / z["path"])}})
    content.append({"type": "text", "text": "Now reply with the lines (P, R, price rows, N) for this issue."})
    return [{"role": "user", "content": content}]


def chat(url, model, messages, max_tokens=16000, extra=None, timeout=900, headers=None):
    """One chat-completions request (streamed off; OpenRouter or any OpenAI-compatible local server).
    Returns dict(ok, text, usage, provider, finish, seconds, error, cost)."""
    body = {"model": model, "messages": messages, "temperature": 0, "max_tokens": max_tokens}
    body.update(extra or {})
    h = {"Content-Type": "application/json", "Authorization": "Bearer proxy-injected"}
    h.update(headers or {})
    t0 = time.time()
    try:
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=h)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            x = json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"ok": False, "error": f"HTTP {e.code}: {e.read()[:400].decode(errors='replace')}", "seconds": time.time() - t0}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"[:400], "seconds": time.time() - t0}
    if x.get("error") or not x.get("choices"):
        return {"ok": False, "error": json.dumps(x.get("error") or x)[:400], "seconds": time.time() - t0}
    ch = x["choices"][0]
    txt = (ch.get("message") or {}).get("content") or ""
    u = x.get("usage") or {}
    return {"ok": bool(txt.strip()), "text": txt, "usage": u, "provider": x.get("provider"),
            "finish": ch.get("finish_reason"), "seconds": round(time.time() - t0, 2), "cost": u.get("cost"),
            "error": None if txt.strip() else "empty reply"}


def clean(t):
    t = re.sub(r"<think>.*?</think>", "", t or "", flags=re.S)
    t = re.sub(r"^```[a-zA-Z]*\s*$", "", t, flags=re.M)
    t = re.sub(r"^BEGIN COPY\s*$.*?^END COPY\s*$", "", t, flags=re.M | re.S)
    return t.strip("\n")
