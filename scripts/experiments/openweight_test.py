"""Open-weight vision models via OpenRouter, single-shot, on the same two test sets as the Claude reader cost tests.

  python3 scripts/experiments/openweight_test.py run --models M1 M2 ... --set local|ads [--only ID ...] [--par 4]
  python3 scripts/experiments/openweight_test.py score [--models ...]      prints tables, writes results JSON
  python3 scripts/experiments/openweight_test.py prompt --set local|ads [--only ID]     shows one prompt (no images)

Sets (identical inputs, instructions and scoring to the Claude tests):
  local: the 13 market_local test issues (scripts/experiments/reader_cost.py, output/cost_tests/reader_variants.md).
         Images: the pre-fetched zooms of work/model_tests/market_local/compact2 (full size; the same zooms every Claude
         variant got, without the extra zooms some Claude readers fetched). Instructions: prefetch_zooms.RULES_BASE +
         compact_tsv.SPEC (the reply is the TSV). Converted with compact_tsv.parse, validated with validate_local.py and
         scored with the logic of scripts/models/market_local_test.py score (225 reference rows).
  ads:   the 10 ad pages of scripts/experiments/ads_reader_cost.py (output/cost_tests/ads_reader.md). Images: overview +
         all tiles from work/cost_tests/ads/prefetch (full size). Instructions: ads_reader_cost.RULES (the reply is the
         TSV). Converted with ads_reader_cost.tsv_to_json and scored with ads_reader_cost.score_page (307 ref prices).
Every model gets ONE chat-completions request per issue / page (all images in it), temperature 0. The OpenRouter key is
injected by the network proxy (the Authorization header sent here is a placeholder). Raw responses are cached under
work/cost_tests/openweight/raw/<model>/<set>/<id>.json; a rerun only sends what is missing or failed. Spending is
summed from each response's usage.cost; the run stops at BUDGET dollars.
"""
import argparse, base64, collections, concurrent.futures as cf, json, os, re, subprocess, sys, threading, time
import urllib.request, urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "work" / "cost_tests" / "openweight"
RAW = OUT / "raw"
KIT = ROOT / "work" / "model_tests" / "market_local"
SRC = KIT / "compact2"
RESULTS_JSON = ROOT / "output" / "cost_tests" / "openweight_results.json"
URL = "https://openrouter.ai/api/v1/chat/completions"
BUDGET = float(os.environ.get("OPENWEIGHT_BUDGET", "14.5"))

sys.path.insert(0, str(ROOT / "scripts" / "markets"))
sys.path.insert(0, str(ROOT / "scripts" / "experiments"))
sys.path.insert(0, str(ROOT / "scripts" / "models"))
import prefetch_zooms as pz  # noqa: E402
import compact_tsv  # noqa: E402
import ads_reader_cost as arc  # noqa: E402
import market_local_test as mlt  # noqa: E402

LOCAL_IDS = sorted(p.stem for p in (KIT / "params").glob("*.json"))
ADS_IDS = arc.IDS

# model id -> pinned provider endpoint (full precision where OpenRouter lists one; else the only/first-party one)
MODELS = {
    "qwen/qwen3-vl-235b-a22b-instruct": "parasail/fp8",     # all endpoints fp8
    "qwen/qwen3.8-27b": "alibaba",                          # first party
    "qwen/qwen4-35b-a3b": "featherless/bf16",
    "google/gemma-4-31b-it": "open-inference/bf16",
    "nvidia/nemotron-3.5-super-vl": "crusoe/bf16",
    "z-ai/glm-4.6v": "z-ai/fp8",                            # only endpoint
    "meta-llama/llama-4-maverick": "parasail/fp8",          # only endpoint
    "mistralai/mistral-large-2512": "mistral",              # only endpoint (first party)
    "moonshotai/kimi-k3": "moonshotai",                     # first party
}
MAX_TOKENS = {"local": 24000, "ads": 32000}
# long reasoners: more room (an answer cut at max_tokens has no content at all)
MAX_TOKENS_MODEL = {"nvidia/nemotron-3.5-super-vl": {"local": 64000, "ads": 96000},
                    "qwen/qwen3.8-27b": {"local": 24000, "ads": 64000},
                    "moonshotai/kimi-k3": {"local": 48000, "ads": 96000}}

_lock = threading.Lock()


def split(m):
    """'model' or 'model@provider' (an override of the pinned provider, e.g. to retry on another endpoint)."""
    mid, _, prov = m.partition("@")
    return mid, prov or MODELS[mid]


def slug(m):
    return m.replace("/", "__").replace("@", "@@")


def spent():
    tot = 0.0
    for f in RAW.glob("*/*/*.json"):
        try:
            tot += float(json.load(open(f)).get("cost") or 0)
        except Exception:
            pass
    return tot


# ---------------------------------------------------------------- prompts
def local_rules():
    spec = compact_tsv.SPEC.replace("OUTPUT: write issue.tsv (path below), plain text,",
                                    "OUTPUT: reply with ONLY these lines (no code fences, no commentary), plain text,")
    return pz.RULES_BASE + "\n" + spec


def local_item(tid):
    S = SRC / tid
    zs = json.load(open(S / "zooms.json"))
    try:
        hints = {(r["page_seq"], tuple(r["box"])): r.get("distant_hint")
                 for r in json.load(open(S / "regions.json")).get("regions") or []}
    except Exception:
        hints = {}
    parts = [local_rules() + f"\n\nISSUE {tid}\nIMAGES (attached below in this order; page_seq, page_id, page box shown):"]
    imgs = []
    for k, z in enumerate(zs, 1):
        h = " (distant hint)" if z["kind"] == "zoom" and any(v and key[0] == z["page_seq"] for key, v in hints.items()
                                                               if pz._inside(key[1], z["box"])) else ""
        what = "overview of a page without OCR" if z["kind"] == "overview" else f"box {z['box']}"
        parts.append(f"- image {k}: page {z['page_seq']}, {z['page_id']}, {what}{h}")
        imgs.append((f"image {k}: page {z['page_seq']}, box {z['box']}", z["path"]))
    parts.append("Look at every image, then reply with the compact lines for this issue and nothing else.")
    return "\n".join(parts), imgs


def ads_rules():
    return arc.RULES.replace("OUTPUT: a plain-text file, one record per line,",
                             "OUTPUT: reply with ONLY these lines (no code fences, no commentary), one record per line,")


def ads_item(pid):
    D = arc.PRE / "pages" / pid
    tj = json.load(open(D / "tiles.json"))
    pp = next(p for p in arc.PARAMS["pages"] if p["page_id"] == pid)
    lines = [ads_rules(), "", f"PAGE {pid}: {pp.get('paper', pp['lccn'])}, {pp['pub_date']}, page {pp['page_seq']}",
             "IMAGES (attached below in this order):", "- image 1: overview (whole page)"]
    imgs = [("image 1: overview (whole page)", str(D / "overview.jpg"))]
    for k, t in enumerate(tj["tiles"], 2):
        box = " ".join(f"{x:.2f}" for x in t["box"])
        lines.append(f"- image {k}: tile, page box {box}")
        imgs.append((f"image {k}: tile, page box {box}", str(D / t["file"])))
    lines.append("Go through every tile, then reply with the lines for this page and nothing else.")
    return "\n".join(lines), imgs


def item(set_, i):
    return local_item(i) if set_ == "local" else ads_item(i)


def b64(path):
    return "data:image/jpeg;base64," + base64.b64encode(open(path, "rb").read()).decode()


# ---------------------------------------------------------------- requests
def post(body, timeout=600):
    """Streamed request (long reasoning replies take longer than any sane read timeout without it); returns a dict
    shaped like a non-streamed response: id, provider, choices[0].message.{content, reasoning}, finish_reason, usage.
    The timeout is per read, i.e. the longest silence allowed."""
    req = urllib.request.Request(URL, data=json.dumps(dict(body, stream=True)).encode(), method="POST", headers={
        "Content-Type": "application/json", "Authorization": "Bearer proxy-injected",
        "X-Title": "newspaper-scans openweight test"})
    out = {"choices": [{"message": {"content": "", "reasoning": ""}, "finish_reason": None}]}
    msg = out["choices"][0]["message"]
    with urllib.request.urlopen(req, timeout=timeout) as r:
        for raw in r:
            line = raw.decode("utf-8", errors="replace").strip()
            if not line.startswith("data:"):
                continue                      # SSE comments (": OPENROUTER PROCESSING") keep the line alive
            data = line[5:].strip()
            if data == "[DONE]":
                break
            ev = json.loads(data)
            if "error" in ev:
                out["error"] = ev["error"]
            out["id"] = ev.get("id", out.get("id"))
            out["provider"] = ev.get("provider", out.get("provider"))
            if ev.get("usage"):
                out["usage"] = ev["usage"]
            for ch in ev.get("choices") or []:
                d = ch.get("delta") or {}
                msg["content"] += d.get("content") or ""
                msg["reasoning"] += d.get("reasoning") or ""
                if ch.get("finish_reason"):
                    out["choices"][0]["finish_reason"] = ch["finish_reason"]
    if "error" in out and not msg["content"]:
        out.pop("choices")
    return out


def call(model, set_, i):
    f = RAW / slug(model) / set_ / f"{i}.json"
    if f.exists():
        old = json.load(open(f))
        if old.get("ok"):
            return old
    with _lock:
        if spent() > BUDGET:
            return {"ok": False, "error": "budget reached", "cost": 0}
    text, imgs = item(set_, i)
    content = [{"type": "text", "text": text}]
    for label, p in imgs:
        content += [{"type": "text", "text": label}, {"type": "image_url", "image_url": {"url": b64(p)}}]
    mid, prov = split(model)
    body = {"model": mid, "messages": [{"role": "user", "content": content}], "temperature": 0,
            "max_tokens": MAX_TOKENS_MODEL.get(mid, MAX_TOKENS)[set_], "usage": {"include": True},
            "provider": {"order": [prov], "allow_fallbacks": False}}
    rec, t0 = {"model": model, "set": set_, "id": i, "provider_pinned": prov}, time.time()
    for attempt in range(int(os.environ.get("OPENWEIGHT_TRIES", "5"))):
        try:
            r = post(body)
            if "error" in r and not r.get("choices"):
                raise RuntimeError(json.dumps(r["error"])[:500])
            ch = r["choices"][0]
            if r.get("error"):
                rec["stream_error"] = json.dumps(r["error"])[:500]
            u = r.get("usage") or {}
            rec.update(ok=True, error=None, text=ch["message"].get("content") or "", finish=ch.get("finish_reason"),
                       provider=r.get("provider"), gen_id=r.get("id"), usage=u, cost=u.get("cost") or 0,
                       reasoning_chars=len(ch["message"].get("reasoning") or ""), wall=time.time() - t0)
            if not rec["text"].strip():
                rec["ok"] = False
                rec["error"] = f"empty content (finish {rec['finish']})"
            break
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:800]
            rec.update(ok=False, error=f"HTTP {e.code}: {msg}", cost=0)
            if e.code in (402, 408, 429, 500, 502, 503, 504, 520, 524, 529):
                time.sleep(10 * 2 ** attempt)
                continue
            break
        except Exception as e:   # timeouts, transient errors in the body
            rec.update(ok=False, error=f"{type(e).__name__}: {e}"[:800], cost=0)
            time.sleep(10 * 2 ** attempt)
    f.parent.mkdir(parents=True, exist_ok=True)
    json.dump(rec, open(f, "w"), indent=1)
    return rec


def run(a):
    ids = a.only or (LOCAL_IDS if a.set == "local" else ADS_IDS)
    jobs = [(m, a.set, i) for m in a.models for i in ids]
    with cf.ThreadPoolExecutor(a.par) as ex:
        for r in ex.map(lambda j: call(*j), jobs):
            u = r.get("usage") or {}
            print(f"{r.get('model', '?'):40} {r.get('id', '?'):30} ok={r.get('ok')} prov={r.get('provider')} "
                  f"in={u.get('prompt_tokens')} out={u.get('completion_tokens')} ${r.get('cost', 0):.4f} "
                  f"{r.get('finish') or ''} {(r.get('error') or '')[:150]}", flush=True)
    print(f"total spent so far: ${spent():.3f}")


# ---------------------------------------------------------------- scoring
def clean(text):
    t = text.strip()
    t = re.sub(r"^```[a-zA-Z]*\n", "", t)
    t = re.sub(r"\n```\s*$", "", t)
    return t.replace("```", "")


def _row_ok(g):
    return bool(g[2].strip() and re.search(r"[0-9?]", g[4]) and g[6].strip().lower()[:1] in ("b", "s", "u")
                and len(g[6].strip()) <= 11 and g[7].strip().lower() in ("", "0", "1", "true", "false"))


def _fix_row(f):
    """The first reading of a price row's fields that gives commodity, a price with a digit and b/s/u + 0/1 at the
    end: as written; with one empty field dropped (an extra TAB); with an empty field added after the leading TAB (a
    missing one); read from the right. None if no reading works."""
    cands = [f]
    if len(f) > 8:
        cands += [f[:k] + f[k + 1:] for k in range(1, len(f) - 2) if not f[k].strip()]
    if len(f) < 8:
        cands.append(f[:1] + [""] + f[1:])
    if len(f) >= 7:
        cands.append(["", " ".join(x.strip() for x in f[1:-6] if x.strip())] + f[-6:])
    for c in cands:
        g = (c + [""] * 8)[:8] if len(c) <= 8 else c[:7] + ["\t".join(c[7:])]
        if _row_ok(g):
            return g
    return None


def local_tsv_fix(t):
    """Deterministic repair of the compact reply, the same for every model ("repaired" scores; "strict" uses the reply
    as is): keep only lines the format allows (models sometimes add a sentence); price rows with a missing or extra
    TAB are re-aligned (_fix_row), rows that still lack commodity or price are dropped, and so are local reports left
    without rows (validate_local.py rejects the whole issue for those, and a single-shot reader cannot be sent back to
    fix them)."""
    out = []
    for l in t.splitlines():
        if re.match(r"^(P|R|N)\t", l):
            out.append(l)
        elif l.startswith("\t") and l.strip():
            f = l.split("\t")
            g = _fix_row(f)
            if g is None:
                g = (f + [""] * 8)[:max(8, len(f))]
                if not (g[2].strip() and g[4].strip()):
                    continue
            out.append("\t".join(g))
    keep, i = [], 0
    while i < len(out):                     # drop local R lines with no rows under them
        l = out[i]
        if l.startswith("R\t"):
            f = l.split("\t")
            local = not (len(f) > 3 and f[3].strip().upper().startswith("D"))
            has_rows = i + 1 < len(out) and out[i + 1].startswith("\t")
            if local and not has_rows:
                i += 1
                continue
        keep.append(l)
        i += 1
    return "\n".join(keep)


def joined_rows(issue):
    """Like market_local_test.rows_of but with commodity and grade joined into one string (so "Hides, flint" + no
    grade equals "Hides" + grade "flint") and a leading "no" on grades dropped ("No. 2" = "2"). A side measure of
    how many disagreements are only where a model put the words."""
    out = []
    for r in issue.get("reports") or []:
        if r.get("distant"):
            continue
        for w in r.get("rows") or []:
            g = re.sub(r"^no", "", mlt.norm(w.get("grade_text")))
            out.append((mlt.norm(w.get("commodity_text")) + g, mlt.norm(w.get("price_text"))))
    return out


def joined_match(ref, got):
    return sum((collections.Counter(joined_rows(ref)) & collections.Counter(joined_rows(got))).values())


def claude_local():
    """The Claude COMBINED reader's run (work/cost_tests/combo1, 211/225) scored the same way, for the joined measure."""
    tot = collections.Counter()
    for tid in LOCAL_IDS:
        ref = json.load(open(mlt.REF / f"{tid}.json"))
        got = json.load(open(ROOT / "work" / "cost_tests" / "combo1" / tid / "out" / "issue.json"))
        R, G = collections.Counter(mlt.rows_of(ref)), collections.Counter(mlt.rows_of(got))
        tot["matched"] += sum((R & G).values())
        tot["joined_matched"] += joined_match(ref, got)
    return dict(tot)


def _local_variant(txt, tid, W, R):
    """Parse, validate and score one reply text exactly as market_local_test.score does. Returns a dict."""
    n = sum(R.values())
    d = {"invalid": None, "matched": 0, "differs": 0, "missed": n, "extra": 0}
    W.mkdir(parents=True, exist_ok=True)
    (W / "out").mkdir(exist_ok=True)
    (W / "params.json").write_text((SRC / W.name / "params.json").read_text())
    (W / "issue.tsv").write_text(txt)
    screen = json.load(open(SRC / W.name / "out" / "issue.json")).get("screen")
    try:
        got = compact_tsv.parse(txt, tid, screen)
    except ValueError as e:
        d["invalid"] = f"TSV: {e}"
        return d
    json.dump(got, open(W / "out" / "issue.json", "w"), indent=1, ensure_ascii=False)
    v = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/markets/validate_local.py"), str(W / "params.json"),
                        str(W / "out")], capture_output=True, text=True)
    G = collections.Counter(mlt.rows_of(got))
    matched = sum((R & G).values())
    rc = collections.Counter(k for k, _ in (R - G).elements())
    gc = collections.Counter(k for k, _ in (G - R).elements())
    differs = sum((rc & gc).values())
    d["joined_matched"] = joined_match(json.load(open(mlt.REF / f"{tid}.json")), got)
    d["local_reports"] = sum(1 for r in got["reports"] if not r.get("distant") and r.get("rows"))
    d["distant_reports"] = sum(1 for r in got["reports"] if r.get("distant"))
    if v.returncode != 0:
        d["invalid"] = "validator: " + (v.stdout + v.stderr).strip()[-200:]
        return d
    d.update(matched=matched, differs=differs, missed=n - matched - differs, extra=sum(G.values()) - matched - differs)
    return d


def score_local(model, tid):
    """strict: the reply as is (code fences removed) through compact_tsv.parse + validate_local + the reference
    scorer, as a Claude reader's file would be. repaired: after local_tsv_fix."""
    rec = json.load(open(RAW / slug(model) / "local" / f"{tid}.json"))
    ref = json.load(open(mlt.REF / f"{tid}.json"))
    R = collections.Counter(mlt.rows_of(ref))
    s = {"id": tid, "ref_rows": sum(R.values()), "ok": bool(rec.get("ok")), "cost": rec.get("cost") or 0,
         "provider": rec.get("provider"), "in_tokens": (rec.get("usage") or {}).get("prompt_tokens"),
         "out_tokens": (rec.get("usage") or {}).get("completion_tokens"), "finish": rec.get("finish"),
         "error": None if rec.get("ok") else (rec.get("error") or "")[:300]}
    for var in ("strict", "repaired"):
        if not rec.get("ok"):
            s[var] = {"invalid": "request failed", "matched": 0, "differs": 0, "missed": sum(R.values()), "extra": 0}
            continue
        txt = clean(rec["text"])
        if var == "repaired":
            txt = local_tsv_fix(txt)
        s[var] = _local_variant(txt, tid, OUT / slug(model) / "local" / var / tid, R)
    return s


def score_ads(model, pid):
    rec = json.load(open(RAW / slug(model) / "ads" / f"{pid}.json"))
    W = OUT / slug(model) / "ads" / pid
    (W / "out").mkdir(parents=True, exist_ok=True)
    (W / "pages" / pid).mkdir(parents=True, exist_ok=True)
    pp = next(p for p in arc.PARAMS["pages"] if p["page_id"] == pid)
    json.dump({"task_id": f"OW_{pid}", "type": "ads_page", "instructions_version": "v2", "pages": [pp]},
              open(W / "params.json", "w"), indent=1)
    R = arc.load_recs(arc.ref_dir(pid))
    s = {"id": pid, "ok": bool(rec.get("ok")), "cost": rec.get("cost") or 0, "provider": rec.get("provider"),
         "in_tokens": (rec.get("usage") or {}).get("prompt_tokens"),
         "out_tokens": (rec.get("usage") or {}).get("completion_tokens"), "finish": rec.get("finish"), "invalid": None}
    if rec.get("ok"):
        (W / "out" / f"{pid}.tsv").write_text(clean(rec["text"]))
        try:
            arc.tsv_to_json(W, pid)
            M = arc.load_recs(W / "out" / pid)
        except Exception as e:
            s["invalid"] = f"TSV: {type(e).__name__}: {e}"[:200]
            M = []
        if rec.get("finish") == "length":
            s["invalid"] = (s["invalid"] or "") + " output cut at max_tokens"
    else:
        s["invalid"] = "request failed: " + (rec.get("error") or "")[:200]
        M = []
    s.update(arc.score_page(R, M))
    return s


def models_done():
    return sorted(p.name.replace("@@", "@").replace("__", "/") for p in RAW.iterdir() if p.is_dir()) if RAW.exists() else []


def score(a):
    res = {"spent_total": round(spent(), 4), "models": {}}
    if (ROOT / "work" / "cost_tests" / "combo1").exists():
        res["claude_combo1_local"] = claude_local()
        print("Claude combo1 local:", res["claude_combo1_local"])
    for m in a.models or models_done():
        e = {"provider_pinned": split(m)[1]}
        for set_, ids, fn in (("local", LOCAL_IDS, score_local), ("ads", ADS_IDS, score_ads)):
            have = [i for i in ids if (RAW / slug(m) / set_ / f"{i}.json").exists()]
            if not have:
                continue
            items = [fn(m, i) for i in have]
            tot = collections.Counter()
            for s in items:
                flat = dict(s)
                for var in ("strict", "repaired"):
                    for k, v in (s.get(var) or {}).items():
                        if k != "invalid":
                            flat[f"{var}_{k}"] = v
                    tot[f"{var}_invalid"] += 1 if (s.get(var) or {}).get("invalid") else 0
                for k, v in flat.items():
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        tot[k] += v
                tot["n"] += 1
                tot["failed"] += 0 if s["ok"] else 1
                tot["invalid"] += 1 if s.get("invalid") else 0
            provs = collections.Counter(str(s.get("provider")) for s in items if s["ok"])
            e[set_] = {"n": len(items), "complete": len(items) == len(ids), "totals": dict(tot),
                       "cost_per_item": round(tot["cost"] / max(len(items), 1), 5), "providers": dict(provs),
                       "items": items}
        res["models"][m] = e
        for set_ in ("local", "ads"):
            if set_ in e:
                t = e[set_]["totals"]
                if set_ == "local":
                    print(f"{m:40} local n={t['n']:2} STRICT {t['strict_matched']}/{t['ref_rows']} inv {t['strict_invalid']} | "
                          f"REPAIRED {t['repaired_matched']}/{t['ref_rows']} (joined {t['repaired_joined_matched']}) differ {t['repaired_differs']} missed "
                          f"{t['repaired_missed']} extra {t['repaired_extra']} inv {t['repaired_invalid']} | failed {t['failed']} "
                          f"${e[set_]['cost_per_item']:.4f}/issue {e[set_]['providers']}")
                else:
                    print(f"{m:40} ads   n={t['n']:2} prices {t['prices_matched']}/{t['prices_ref']} ads "
                          f"{t['ads_matched']}/{t['ads_ref']} differ {t['prices_differ']} decimal {t['prices_decimal']} "
                          f"missed {t['prices_missed']} extra {t['prices_extra']} invalid {t['invalid']} failed {t['failed']} "
                          f"${e[set_]['cost_per_item']:.4f}/page {e[set_]['providers']}")
    print(f"total spent: ${res['spent_total']:.3f}")
    if a.write:
        RESULTS_JSON.parent.mkdir(parents=True, exist_ok=True)
        json.dump(res, open(RESULTS_JSON, "w"), indent=1, ensure_ascii=False)
        print(f"wrote {RESULTS_JSON.relative_to(ROOT)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("run"); r.add_argument("--models", nargs="+", required=True); r.add_argument("--set", required=True,
                                                                                                 choices=["local", "ads"])
    r.add_argument("--only", nargs="*"); r.add_argument("--par", type=int, default=4)
    s = sp.add_parser("score"); s.add_argument("--models", nargs="*"); s.add_argument("--write", action="store_true")
    p = sp.add_parser("prompt"); p.add_argument("--set", default="local"); p.add_argument("--only", default=None)
    a = ap.parse_args()
    if a.cmd == "prompt":
        i = a.only or (LOCAL_IDS if a.set == "local" else ADS_IDS)[0]
        t, imgs = item(a.set, i)
        print(t + "\n\n" + "\n".join(f"[{l}] {p}" for l, p in imgs))
        return
    {"run": run, "score": score}[a.cmd](a)


if __name__ == "__main__":
    main()
