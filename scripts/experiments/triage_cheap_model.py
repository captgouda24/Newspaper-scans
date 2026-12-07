"""Cost test #7: a cheap model triages market_local zoom images (YES/NO "local market prices here?") so the frontier
reader opens only YES zooms / YES issues. Labels: finished Opus readings in ~/.newspaper-queue/results/market_local.

  python3 scripts/experiments/triage_cheap_model.py select [--n-local 32 --n-other 18]   # pick issues, copy params+regions
  python3 scripts/experiments/triage_cheap_model.py fetch          # prefetch zooms (LoC, via scripts/loc_rate.py)
  python3 scripts/experiments/triage_cheap_model.py run --model haiku|sonnet [--jobs 3]
  python3 scripts/experiments/triage_cheap_model.py score

Scratch: work/cost_tests/triage/. One `claude -p` call per issue, all its zooms in one user message (stream-json input,
no tools, minimal system prompt); answer one line per image.
"""
import argparse, base64, concurrent.futures as cf, json, os, random, re, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "work" / "cost_tests" / "triage"
RES = Path.home() / ".newspaper-queue" / "results" / "market_local"
PAR = Path.home() / ".newspaper-queue" / "tasks" / "params"
REFDIR = ROOT / "output" / "market_local_model_test_reference"

SYSTEM = "You classify scans of 19th-century newspaper columns. Answer exactly in the requested format, nothing else."
ASK = """Paper: {paper}, published in {place}, {state}.
Above are {n} image(s) cut from this issue, numbered 1..{n} in order.
For EACH image: does it contain a LOCAL market price report, i.e. printed prices of farm produce, grain, live stock, \
hay, wood, butter, eggs, hides, etc. AT THIS TOWN or a nearby town ("Local Markets", "Home Markets", "<Town> Markets", \
"Corrected weekly by...", "prices paid for produce", a dealer's buying list, even a one-line item like "butter sells at \
20 cents")? Answer NO if it only has big-city markets (Chicago, New York, St. Louis, Cincinnati, Kansas City...), no \
prices, or only retail ads / statistics / tax lists. If unsure, or the report could be local, answer YES.
Reply with exactly {n} line(s): "<number>: YES" or "<number>: NO"."""

ASK3 = """Paper: {paper}, published in {place}, {state}.
Above are {n} image(s) cut from this issue, numbered 1..{n} in order.
Classify EACH image:
LOCAL = it contains a local market price report: printed prices of farm produce, grain, live stock, hay, wood, butter, \
eggs, hides, etc. at this town or a nearby town ("Local Markets", "Home Markets", "<Town> Markets", "Corrected weekly \
by...", "prices paid for produce", a dealer's buying list, even a one-line item like "butter sells at 20 cents").
DISTANT = no local prices, but it contains market reports or a commercial / markets column for big cities (Chicago, \
New York, St. Louis, Cincinnati, Kansas City...).
NONE = no market prices at all (articles, retail ads, statistics, tax lists...).
If unsure between LOCAL and anything else, answer LOCAL; if unsure between DISTANT and NONE, answer DISTANT.
Reply with exactly {n} line(s): "<number>: LOCAL", "<number>: DISTANT" or "<number>: NONE"."""


def issues():
    return sorted(p.name for p in (D / "issues").iterdir() if (p / "regions.json").exists())


def select(a):
    rnd = random.Random(7)
    ref = sorted(p.stem for p in REFDIR.glob("*.json"))
    loc, oth = [], []
    for d in sorted(RES.iterdir()):
        try:
            iss = json.load(open(d / "issue.json")); reg = json.load(open(d / "regions.json"))
        except Exception:
            continue
        if not reg.get("regions") or not (PAR / f"{d.name}.json").exists() or d.name in ref:
            continue
        (loc if any(not r.get("distant") for r in iss.get("reports") or []) else oth).append(d.name)
    pick = ref + rnd.sample(loc, a.n_local) + rnd.sample(oth, a.n_other)
    for t in pick:
        W = D / "issues" / t
        W.mkdir(parents=True, exist_ok=True)
        for f, src in (("params.json", PAR / f"{t}.json"), ("regions.json", RES / t / "regions.json"),
                       ("label.json", RES / t / "issue.json")):
            (W / f).write_text(src.read_text())
    print(f"{len(pick)} issues ({len(ref)} reference, {a.n_local} local, {a.n_other} other)")


def fetch(a):
    sys.path.insert(0, str(ROOT / "scripts" / "markets"))
    import prefetch_zooms
    for t in issues():
        W = D / "issues" / t
        t0 = time.time()
        z = prefetch_zooms.prefetch(str(W / "params.json"), str(W))
        print(t, "FAILED" if z is None else f"{len(z)} images", f"{time.time() - t0:.0f}s", flush=True)


def run_one(t, model, v3=False):
    W = D / "issues" / t
    out = W / (f"triage_{model}_3c.json" if v3 else f"triage_{model}.json")
    if out.exists():
        return t, "cached"
    z = json.load(open(W / "zooms.json"))
    p0 = json.load(open(W / "params.json"))["pages"][0]
    content = []
    for i, x in enumerate(z, 1):
        content.append({"type": "text", "text": f"Image {i}:"})
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                     "data": base64.b64encode(open(x["path"], "rb").read()).decode()}})
    content.append({"type": "text", "text": (ASK3 if v3 else ASK).format(paper=p0["paper"], place=p0["place"].title(), state=p0["state"],
                                                       n=len(z))})
    msg = json.dumps({"type": "user", "message": {"role": "user", "content": content}})
    cmd = ["claude", "-p", "--model", model, "--input-format", "stream-json", "--output-format", "stream-json",
           "--verbose", "--tools", "", "--system-prompt", SYSTEM, "--no-session-persistence", "--strict-mcp-config",
           "--effort", "low"]
    t0 = time.time()
    r = subprocess.run(cmd, input=msg + "\n", capture_output=True, text=True, timeout=600, cwd=str(D))
    res, text, models = None, "", set()
    for line in r.stdout.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "result":
            res = e
        if e.get("type") == "assistant":
            models.add(e["message"].get("model"))
            for c in e["message"].get("content") or []:
                if c.get("type") == "text":
                    text += c["text"]
    if not res:
        return t, f"FAILED rc={r.returncode} {r.stderr[-300:]}"
    if v3:
        ans = {int(m.group(1)): m.group(2).upper() for m in re.finditer(r"(\d+)\s*:\s*(LOCAL|DISTANT|NONE)", text, re.I)}
    else:
        ans = {int(m.group(1)): m.group(2).upper() == "YES" for m in re.finditer(r"(\d+)\s*:\s*(YES|NO)", text, re.I)}
    json.dump({"issue": t, "model": model, "served": sorted(m for m in models if m), "text": text,
               "answers": [ans.get(i + 1) for i in range(len(z))], "usage": res.get("usage"),
               "modelUsage": res.get("modelUsage"), "cost_usd": res.get("total_cost_usd"),
               "secs": round(time.time() - t0, 1)}, open(out, "w"), indent=1)
    return t, text.strip().replace("\n", " ")


def run(a):
    ts = [t for t in issues() if (D / "issues" / t / "zooms.json").exists()]
    if a.limit:
        ts = ts[:a.limit]
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        for t, s in ex.map(lambda t: run_one(t, a.model, a.v3), ts):
            print(t, s, flush=True)


def overlap(b, z):
    ix = max(0, min(b[2], z[2]) - max(b[0], z[0])); iy = max(0, min(b[3], z[3]) - max(b[1], z[1]))
    area = max((b[2] - b[0]) * (b[3] - b[1]), 1e-9)
    return ix * iy / area


def labels(t):
    """Per zoom: True if a local report (Opus reading) lies mostly inside it. Also the local reports in no zoom."""
    W = D / "issues" / t
    z = json.load(open(W / "zooms.json"))
    lab = json.load(open(W / "label.json"))
    loc = [r for r in lab.get("reports") or [] if not r.get("distant")]
    zl = [False] * len(z)
    orphan = []
    for r in loc:
        hit = [i for i, x in enumerate(z) if x["page_seq"] == r["page_seq"] and
               (x["kind"] == "overview" or overlap(r["bbox"], x["box"]) >= 0.25)]
        for i in hit:
            zl[i] = True
        if not hit:
            orphan.append(r)
    return z, loc, zl, orphan


def score(a):
    PRICE = {"opus": (4.0, 20.0, 0.20, 5.0), "sonnet": (2.0, 10.0, 0.10, 2.5), "haiku": (0.10, 0.50, 0.01, 0.125)}
    models = a.models.split(",")
    rows = {}
    for m in models:
        S = dict(issues=0, iss_local=0, iss_local_yes=0, iss_other=0, iss_other_no=0, zooms=0, zl=0, zl_yes=0,
                 zn=0, zn_no=0, rep=0, rep_found=0, orphan=0, in_tok=0, out_tok=0, cr=0, cw=0, cost=0.0, missed=[],
                 skip_img_px=0, img_px=0, secs=0.0)
        for t in issues():
            f = D / "issues" / t / f"triage_{m}.json"
            if not f.exists():
                continue
            tr = json.load(open(f))
            z, loc, zl, orphan = labels(t)
            ans = tr["answers"]
            if any(x is None for x in ans):
                print(f"{m} {t}: unparsed answer {tr['text']!r}; treating missing as YES")
                ans = [True if x is None else x for x in ans]
            S["issues"] += 1
            u = tr["usage"] or {}
            S["in_tok"] += u.get("input_tokens", 0); S["out_tok"] += u.get("output_tokens", 0)
            S["cr"] += u.get("cache_read_input_tokens", 0); S["cw"] += u.get("cache_creation_input_tokens", 0)
            S["cost"] += tr.get("cost_usd") or 0; S["secs"] += tr.get("secs") or 0
            S["orphan"] += len(orphan)
            if loc:
                S["iss_local"] += 1; S["iss_local_yes"] += any(ans)
            else:
                S["iss_other"] += 1; S["iss_other_no"] += not any(ans)
            from PIL import Image
            for i, x in enumerate(z):
                w, h = Image.open(x["path"]).size
                S["zooms"] += 1; S["img_px"] += w * h
                if zl[i]:
                    S["zl"] += 1; S["zl_yes"] += ans[i]
                    if not ans[i]:
                        S["missed"].append(f"{t} image {i + 1}")
                else:
                    S["zn"] += 1; S["zn_no"] += not ans[i]
                if not ans[i]:
                    S["skip_img_px"] += w * h
            for r in loc:
                hit = [i for i, x in enumerate(z) if x["page_seq"] == r["page_seq"] and
                       (x["kind"] == "overview" or overlap(r["bbox"], x["box"]) >= 0.25)]
                S["rep"] += 1; S["rep_found"] += any(ans[i] for i in hit)
            S.setdefault("per_issue", []).append((t, bool(loc), ans, zl))
        rows[m] = S
    print(json.dumps({m: {k: v for k, v in S.items() if k != "per_issue"} for m, S in rows.items()}, indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("select"); p.add_argument("--n-local", type=int, default=32); p.add_argument("--n-other", type=int, default=18)
    sp.add_parser("fetch")
    p = sp.add_parser("run"); p.add_argument("--model", required=True); p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--v3", action="store_true", help="3-class prompt LOCAL/DISTANT/NONE")
    p = sp.add_parser("score"); p.add_argument("--models", default="haiku,sonnet")
    a = ap.parse_args()
    {"select": select, "fetch": fetch, "run": run, "score": score}[a.cmd](a)


if __name__ == "__main__":
    main()
