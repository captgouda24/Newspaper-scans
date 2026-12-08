"""Re-read the local reports the re-screen found on pages the readers never saw (verify_rescreen.py output), with
Qwen4-35B-A3B and a Claude (Haiku, our CLI) fallback when Qwen4's reply fails validation. Results stay here, not in
the queue (owner decision 2026-12-08: the cheap hybrid, for review).

  python3 -I scripts/markets/local_llm/backfill.py QUEUE_WORKTREE [--par 4] [--limit N]

Per confirmed page: (1) zoom of each flagged quarter (LoC, up to 2000 px); (2) Qwen4 transcribes it (production rules
with the best-guess digit rule, prompts.GUESS) and gives each report's bbox; (3) a tight zoom of each local report's
bbox, transcribed again; (4) if that reply does not parse and validate, Haiku through `claude -p` on the same zooms.
Output: data/markets/local_llm_eval/backfill/<issue>_p<seq>.json (reply, parsed reports, reader, zoom boxes, cost).
"""
import argparse, concurrent.futures as cf, json, os, re, shutil, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from common import ROOT, EVAL, OPENROUTER, chat, clean, b64, compact_tsv  # noqa: E402
import prefetch_zooms as pz  # noqa: E402
import haiku_screen as hs  # noqa: E402
from prompts import GUESS  # noqa: E402
import score_transcribe as st  # noqa: E402
import run_claude_cli as rcc  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("qs"); ap.add_argument("--par", type=int, default=4)
ap.add_argument("--limit", type=int); ap.add_argument("--model", default="qwen/qwen4-35b-a3b")
a, _ = ap.parse_known_args()
OUT = EVAL / "backfill"; OUT.mkdir(parents=True, exist_ok=True)
WORK = ROOT / "work" / "local_llm" / "backfill"
todo = []
for l in open(EVAL / "rescreen" / "verify_opus.jsonl"):
    x = json.loads(l)
    c = x.get("claude") or {}
    if c.get("market_report") in ("local", "both") and not (OUT / f"{x['issue']}_p{x['page_seq']}.json").exists():
        todo.append(x)
todo = todo[:a.limit] if a.limit else todo


def zoom(P, W, pid, box):
    line = pz._run(["--zoom", pid, *map(str, box), P, os.path.join(W, "pages")])
    m = re.match(r"(\S+\.jpg)\s+\(scale", line)
    if not m:
        return None
    pz._shrink(m.group(1))
    return m.group(1)


def msgs(tid, seq, pid, imgs):
    content = [{"type": "text", "text": GUESS + f"\n\nISSUE {tid}. Every image below is from page {seq}; "
                "bbox values are fractions of the WHOLE PAGE (read them from the edge ticks), not of the image.\n"
                "IMAGES (page_seq, page_id, page box shown):"}]
    for k, (p, box) in enumerate(imgs, 1):
        content.append({"type": "text", "text": f"Image {k}: page {seq}, {pid}, box {box}"})
        content.append({"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b64(p)}})
    content.append({"type": "text", "text": "Now reply with the lines (P, R, price rows, N) for this issue."})
    return [{"role": "user", "content": content}]


def parsed(text, tid, prm, seq=None):
    t = st.repair(clean(text or ""))
    if seq is not None:                     # page field: every image is from page seq
        t = "\n".join(("\t".join([l.split("\t")[0], str(seq)] + l.split("\t")[2:]) if l.startswith("R\t") else l)
                      for l in t.splitlines())
    try:
        iss = compact_tsv.parse(t, tid)
    except ValueError:
        return None
    return iss if st.validate(iss, prm) and any(not r.get("distant") and r.get("rows") for r in iss["reports"]) else None


def one(x):
    tid, seq, pid = x["issue"], x["page_seq"], x["page_id"]
    W = str(WORK / tid); os.makedirs(W, exist_ok=True)
    P = os.path.join(W, "params.json")
    shutil.copy(os.path.join(a.qs, "tasks", "params", f"{tid}.json"), P)
    prm = json.load(open(P))
    qs = sorted(set((x.get("claude") or {}).get("local_quarters") or []) | set((x.get("qwen4") or {}).get("local_quarters") or [])) or list(hs.QUARTERS)
    imgs = [(zoom(P, W, pid, hs.quarter_box(q)), hs.quarter_box(q)) for q in qs]
    imgs = [(p, b) for p, b in imgs if p]
    rec = {"issue": tid, "page_seq": seq, "page_id": pid, "quarters": qs, "cost": 0.0, "steps": []}
    if not imgs:
        rec["error"] = "zoom fetch failed"; return rec
    r1 = chat(OPENROUTER, a.model, msgs(tid, seq, pid, imgs), max_tokens=16000)
    rec["cost"] += r1.get("cost") or 0; rec["steps"].append({"step": "locate", "ok": r1.get("ok"), "text": r1.get("text")})
    loc = parsed(r1.get("text"), tid, prm, seq)
    tight, boxes = [], []
    for r in (loc or {}).get("reports") or []:
        if r.get("distant"):
            continue
        b = r["bbox"]
        if len(imgs) == 1 and not pz._inside(b, imgs[0][1]):    # crop-relative fractions: map onto the page
            z = imgs[0][1]
            b = [z[0] + b[0] * (z[2] - z[0]), z[1] + b[1] * (z[3] - z[1]), z[0] + b[2] * (z[2] - z[0]), z[1] + b[3] * (z[3] - z[1])]
        boxes.append(b)
    if boxes:      # one generous box over all local reports (positions read from a quarter view are rough)
        x0, y0 = min(b[0] for b in boxes) - 0.05, min(b[1] for b in boxes) - 0.04
        x1, y1 = max(b[2] for b in boxes) + 0.05, max(b[3] for b in boxes) + 0.04
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(1, x1), min(1, y1)
        parts = [[x0, y0, x1, y1]] if y1 - y0 <= 0.45 else [[x0, y0, x1, (y0 + y1) / 2 + 0.02], [x0, (y0 + y1) / 2 - 0.02, x1, y1]]
        for box in parts:
            box = [round(v, 3) for v in box]
            p = zoom(P, W, pid, box)
            if p:
                tight.append((p, box))
    use = tight or imgs
    rec["zooms"] = [b for _, b in use]
    final, reader = None, None
    if tight:
        r2 = chat(OPENROUTER, a.model, msgs(tid, seq, pid, tight), max_tokens=16000)
        rec["cost"] += r2.get("cost") or 0; rec["steps"].append({"step": "read", "ok": r2.get("ok"), "text": r2.get("text")})
        final, reader = parsed(r2.get("text"), tid, prm, seq), "qwen4"
    elif loc:
        final, reader = loc, "qwen4 (quarter zoom)"
    if not final:          # Claude fallback through our own CLI
        content = rcc.to_anthropic(msgs(tid, seq, pid, use))
        r3 = rcc.call("haiku", content, "medium")
        rec["cost"] += r3.get("cost") or 0; rec["steps"].append({"step": "haiku fallback", "ok": r3.get("ok"), "text": r3.get("text")})
        final, reader = parsed(r3.get("text"), tid, prm, seq), "haiku fallback"
    rec["reader"] = reader if final else None
    for r in (final or {}).get("reports") or []:
        r["page_seq"] = seq                 # every image is from this page; models sometimes number it 1
    rec["reports"] = (final or {}).get("reports") or []
    return rec


with cf.ThreadPoolExecutor(a.par) as ex:
    for rec in ex.map(one, todo):
        json.dump(rec, open(OUT / f"{rec['issue']}_p{rec['page_seq']}.json", "w"), indent=1, ensure_ascii=False)
        n = sum(len(r.get("rows") or []) for r in rec.get("reports") or [] if not r.get("distant"))
        print(rec["issue"], rec["page_seq"], rec.get("reader"), n, "rows", f"${rec['cost']:.4f}", rec.get("error") or "", flush=True)
