"""Open-weight models as the market_local page SCREEN (scripts/markets/haiku_screen.py), on the 50-issue screen test
(notes/screen_test.md, data/markets/screen_test/, 334 pages).

  python3 -I scripts/markets/local_llm/run_screen.py views [--jobs 4]
      build the five views of every page with haiku_screen.page_views() into work/local_llm/screen/<issue>/pages
      (one LoC image request per page, through the shared loc_rate limiter)
  python3 -I scripts/markets/local_llm/run_screen.py run MODEL [--par 8] [--budget 3] [--overview-only] [--tag TAG]
      one OpenRouter chat request per page, same SYSTEM / image labels / QUESTION as haiku_screen.classify();
      replies cached in data/markets/local_llm_eval/screen_runs/<tag or model slug>/<issue>_p<seq>.json.
      A rerun sends only missing or failed pages. Stops sending once summed usage.cost passes --budget.

--overview-only sends only the whole-page image (1 image instead of 5) with the QUESTION's first sentence trimmed to
match; everything else is unchanged.
  python3 -I scripts/markets/local_llm/run_screen.py cli-haiku [--par 6]
      the Haiku baseline through haiku_screen.classify() itself (claude CLI), into screen_runs/claude_cli_haiku/.
Do not pass Claude/Anthropic models to `run` (owner instruction, 2026-12-08: no Claude via OpenRouter).
Scored by score_screen.py.
"""
import argparse, ast, concurrent.futures as cf, inspect, json, os, re, sys, threading, time
from pathlib import Path
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from common import ROOT, EVAL, OPENROUTER, chat, slug, b64, clean  # noqa: E402
import haiku_screen as hs  # noqa: E402  (common puts scripts/markets on sys.path)

TEST = ROOT / "data" / "markets" / "screen_test"
WORK = ROOT / "work" / "local_llm" / "screen"
OUT = EVAL / "screen_runs"


def _labels():
    """The image labels used inside haiku_screen.classify() (a local variable there), read from its source so the
    prompt here cannot drift from production."""
    for node in ast.walk(ast.parse(inspect.getsource(hs.classify))):
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == "labels":
            return ast.literal_eval(node.value)
    raise RuntimeError("labels not found in haiku_screen.classify")


LABELS = _labels()
OV_FROM = "the whole page, then its four quarters (slightly\noverlapping)."
assert OV_FROM in hs.QUESTION
QUESTION_OV = hs.QUESTION.replace(OV_FROM, "the whole page.")


def all_pages():
    out = []
    for idir in sorted(TEST.iterdir()):
        if not (idir / "params.json").exists():
            continue
        P = json.load(open(idir / "params.json"))
        for pg in P["pages"]:
            out.append((P["task_id"], pg))
    return out


def views_for(tid, pg):
    d = WORK / tid / "pages"
    names = ["overview.jpg"] + [f"q_{q}.jpg" for q in hs.QUARTERS]
    paths = [d / pg["page_id"] / "screen" / n for n in names]
    return [str(p) for p in paths] if all(p.exists() for p in paths) else None


def build_views(jobs):
    pages = all_pages()

    def one(item):
        tid, pg = item
        d = WORK / tid / "pages"
        d.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        try:
            p = hs.page_views(pg, str(d))
        except Exception as e:
            return tid, pg["page_seq"], f"ERROR {type(e).__name__}: {e}"[:200]
        return tid, pg["page_seq"], ("ok" if p else "FAILED") + f" {time.time() - t0:.1f}s"

    bad = 0
    with cf.ThreadPoolExecutor(jobs) as ex:
        for tid, s, msg in ex.map(one, pages):
            bad += not msg.startswith("ok")
            print(tid, s, msg, flush=True)
    print(f"{len(pages)} pages, {bad} without views")


def messages(paths, pg, overview_only):
    content = []
    use = list(zip(LABELS, paths))[:1] if overview_only else list(zip(LABELS, paths))
    for lab, p in use:
        content.append({"type": "text", "text": lab})
        content.append({"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b64(p)}})
    q = QUESTION_OV if overview_only else hs.QUESTION
    content.append({"type": "text", "text": q.format(paper=pg.get("paper", ""), date=pg.get("pub_date", ""),
                                                     seq=pg["page_seq"])})
    return [{"role": "system", "content": hs.SYSTEM}, {"role": "user", "content": content}]


def parse(text):
    """As classify(): the JSON object in the reply, market_report one of the four values. Tries the greedy match
    classify() uses first, then each {...} span (some models echo the schema or add prose)."""
    t = clean(text)
    cands = []
    m = re.search(r"\{.*\}", t, re.S)
    if m:
        cands.append(m.group(0))
    cands += re.findall(r"\{[^{}]*\}", t)[::-1]
    for c in cands:
        try:
            v = json.loads(c)
        except ValueError:
            continue
        if isinstance(v, dict) and v.get("market_report") in ("none", "local", "distant", "both"):
            return {"market_report": v["market_report"],
                    "local_quarters": [q for q in (v.get("local_quarters") or []) if q in hs.QUARTERS],
                    "confidence": v.get("confidence")}
    return None


def run(model, par, budget, overview_only, tag, max_tokens, extra):
    out = OUT / slug(tag or model)
    out.mkdir(parents=True, exist_ok=True)
    spent = [0.0]
    lock = threading.Lock()
    stop = threading.Event()
    for f in out.glob("*.json"):
        spent[0] += json.load(open(f)).get("cost") or 0
    pages = all_pages()

    def one(item):
        tid, pg = item
        f = out / f"{tid}_p{pg['page_seq']}.json"
        if f.exists() and json.load(open(f)).get("verdict"):
            return f.name, "cached"
        if stop.is_set():
            return f.name, "stopped"
        with lock:
            if spent[0] > budget:
                return f.name, "budget"
        paths = views_for(tid, pg)
        if not paths:
            return f.name, "no views"
        msgs = messages(paths, pg, overview_only)
        for k in range(5):      # upstream rate limits (429) and transient 5xx: back off and retry
            r = chat(OPENROUTER, model, msgs, max_tokens=max_tokens, extra=extra, timeout=600)
            if not re.match(r"HTTP (429|5\d\d)", r.get("error") or ""):
                break
            time.sleep(10 * 2 ** k)
        if (r.get("error") or "").startswith("HTTP 402"):
            stop.set()
        r["verdict"] = parse(r.get("text")) if r.get("ok") else None
        if r.get("ok") and not r["verdict"]:
            r["error"] = "reply not understood"
        u = r.get("usage") or {}
        r["reasoning_tokens"] = (u.get("completion_tokens_details") or {}).get("reasoning_tokens")
        r.update(model=model, issue=tid, page_seq=pg["page_seq"], page_id=pg["page_id"],
                 images=1 if overview_only else 5, extra=extra)
        with lock:
            spent[0] += r.get("cost") or 0
        json.dump(r, open(f, "w"), indent=1, ensure_ascii=False)
        v = r["verdict"]
        return f.name, (v["market_report"] if v else "FAIL " + (r.get("error") or "")[:150]) + \
            f" {r.get('seconds')}s ${r.get('cost')}"

    with cf.ThreadPoolExecutor(par) as ex:
        for name, msg in ex.map(one, pages):
            print(name, msg, flush=True)
    if stop.is_set():
        print("STOPPED: OpenRouter returned 402 (credit)")
    print(f"spent ${spent[0]:.3f}")


def run_cli(par):
    """Baseline through the project's own path: haiku_screen.classify() (headless `claude -p --model haiku`, the
    production screen call), cached in screen_runs/claude_cli_haiku/. No Claude model is called through OpenRouter."""
    out = OUT / "claude_cli_haiku"
    out.mkdir(parents=True, exist_ok=True)

    def one(item):
        tid, pg = item
        f = out / f"{tid}_p{pg['page_seq']}.json"
        if f.exists() and json.load(open(f)).get("verdict"):
            return f.name, "cached"
        paths = views_for(tid, pg)
        if not paths:
            return f.name, "no views"
        t0 = time.time()
        v = hs.classify(paths, pg)
        r = {"ok": bool(v), "verdict": ({k: v[k] for k in ("market_report", "local_quarters", "confidence")}
                                        if v else None),
             "cost": v.get("cost_usd") if v else None, "usage": {"total_tokens": v.get("tokens") if v else None},
             "seconds": round(time.time() - t0, 2), "provider": "claude CLI (haiku_screen.classify)",
             "error": None if v else "classify returned None", "model": "claude -p --model " + hs.MODEL,
             "issue": tid, "page_seq": pg["page_seq"], "page_id": pg["page_id"], "images": 5}
        json.dump(r, open(f, "w"), indent=1, ensure_ascii=False)
        return f.name, (v["market_report"] if v else "FAIL") + f" {r['seconds']}s ${r['cost']}"

    with cf.ThreadPoolExecutor(par) as ex:
        for name, msg in ex.map(one, all_pages()):
            print(name, msg, flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["views", "run", "cli-haiku"]); ap.add_argument("model", nargs="?")
    ap.add_argument("--jobs", type=int, default=4); ap.add_argument("--par", type=int, default=8)
    ap.add_argument("--budget", type=float, default=3.0); ap.add_argument("--overview-only", action="store_true")
    ap.add_argument("--tag"); ap.add_argument("--max-tokens", type=int, default=8000)
    ap.add_argument("--extra", default="{}")
    a = ap.parse_args()
    if a.cmd == "views":
        build_views(a.jobs)
    elif a.cmd == "cli-haiku":
        run_cli(a.par)
    else:
        run(a.model, a.par, a.budget, a.overview_only, a.tag, a.max_tokens, json.loads(a.extra))


if __name__ == "__main__":
    main()
