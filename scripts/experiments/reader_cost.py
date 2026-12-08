"""Cost experiments for the market_local reader (headless `claude -p`), on the 13-issue accuracy test.

  python3 scripts/experiments/reader_cost.py setup NAME [--scale 0.75]
      work/cost_tests/NAME/<tid>/: params, regions, the pre-fetched zooms (copied from the compact2 test run, so no
      Library of Congress requests; optionally downscaled) and a blank out/issue.json.
  python3 scripts/experiments/reader_cost.py run NAME --mode base|minimal [--out json|tsv] [--batch 1] [--par 4]
      base: the production reader (prefetch_zooms.reader_prompt, lanes.py's claude flags: --agent scan-worker).
      minimal: --system-prompt (replaced) with a short reader prompt, --tools Read,Write, no settings sources, no
      MCP, no slash commands, cwd outside the repository (no CLAUDE.md).
      --out tsv: the reader writes out/rows.tsv (compact lines); `stats` converts it to issue.json.
      --batch N: N issues per claude call.
  python3 scripts/experiments/reader_cost.py stats NAME
      converts TSV if any, scores (scripts/models/market_local_test.py score), prints token use per issue.
Logs: work/cost_tests/NAME/logs/*.jsonl (stream-json).
"""
import argparse, concurrent.futures as cf, json, os, re, shutil, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "work" / "model_tests" / "market_local"
SRC = KIT / "compact2"
BASE = ROOT / "work" / "cost_tests"
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import prefetch_zooms as pz  # noqa: E402

IDS = sorted(p.stem for p in (KIT / "params").glob("*.json"))
NEUTRAL_CWD = Path(os.environ.get("MINIMAL_CWD", "/tmp/reader_minimal_cwd"))


# ---------------------------------------------------------------- setup
def setup(a):
    from PIL import Image
    D = BASE / a.name
    for tid in IDS:
        S, W = SRC / tid, D / tid
        if W.exists():
            shutil.rmtree(W)
        (W / "out").mkdir(parents=True)
        (W / "pages").mkdir()
        for f in ("params.json", "regions.json", "_issues.json"):
            if (S / f).exists():
                shutil.copy(S / f, W / f)
        if (S / "_issues.json").exists():
            shutil.copy(S / "_issues.json", W / "pages" / "_issues.json")
        old = json.load(open(S / "out" / "issue.json"))
        json.dump({"schema": "market_local/v1", "issue": tid, "pages_checked": [], "reports": [],
                   "screen": old.get("screen"), "notes": None}, open(W / "out" / "issue.json", "w"))
        zs = []
        for z in json.load(open(S / "zooms.json")):
            src = Path(z["path"])
            dst = W / "pages" / src.parent.name / src.name
            dst.parent.mkdir(exist_ok=True)
            if a.scale and a.scale != 1:
                im = Image.open(src)
                im = im.resize((round(im.width * a.scale), round(im.height * a.scale)), Image.LANCZOS)
                im.save(dst, quality=85)
            else:
                shutil.copy(src, dst)
            zs.append(dict(z, path=str(dst)))
        json.dump(zs, open(W / "zooms.json", "w"), indent=1)
    print(f"set up {len(IDS)} issues in {D} (scale {a.scale or 1})")


# ---------------------------------------------------------------- prompts
TSV_OUT = """OUTPUT: instead of issue.json, write {W}/out/rows.tsv: plain text, one record per line, fields separated by \
a TAB, an empty field = not printed (null). Lines:
P<TAB><page_seq of every image, space separated>
R<TAB>page_seq<TAB>x0 y0 x1 y1<TAB>L or D (local / distant)<TAB>heading<TAB>market_place<TAB>date_text<TAB>source_text<TAB>note
then, under each local R line, one line per price row (none for a distant report):
<TAB>section<TAB>commodity_text<TAB>grade_text<TAB>price_text<TAB>per_text<TAB>side b/s/u (buying/selling/unspecified)<TAB>legible 1/0
N<TAB>notes (anything odd; omit the line if none)
Example:
P\t3 6
R\t3\t0.06 0.70 0.18 0.84\tL\tOSKALOOSA MARKETS.\tOskaloosa\tCorrected Wednesday\t\t
\t\tWheat\tNo. 2\t60@65\tper bu\tb\t1
R\t6\t0.5 0.1 0.7 0.3\tD\tCHICAGO GRAIN\tChicago\t\t\t
An issue with no market report: only the P line (and N if useful)."""


def rules(out):
    r = pz.RULES
    if out == "tsv":
        r = r[:r.index("OUTPUT:")].rstrip()
    return r


def block(tid, W, out, batch):
    zs = json.load(open(W / "zooms.json"))
    b = pz.issue_block(tid, str((W / "params.json").resolve()), str(W.resolve()), zs)
    if out == "tsv":
        b = b.replace(f"Write {W.resolve()}/out/issue.json with ONE Write call.",
                      f"Write {W.resolve()}/out/rows.tsv with ONE Write call.")
        b = re.sub(r"SCREEN: .*\n", "", b)
    if batch:
        b = b[:b.index("STEPS")].rstrip()
    return b


def prompt(D, tids, out, mode):
    Ws = [D / t for t in tids]
    head = rules(out)
    if out == "tsv":
        head += "\n\n" + TSV_OUT.replace("{W}/out/rows.tsv", "<work dir>/out/rows.tsv")
    if len(tids) == 1:
        p = head + "\n\n" + block(tids[0], Ws[0], out, False)
        if out == "tsv":
            p = p.replace("<work dir>", str(Ws[0].resolve()))
    else:
        parts = [head, f"\nThis call has {len(tids)} issues. Read each one separately; never mix issues."]
        for t, W in zip(tids, Ws):
            parts.append(block(t, W, out, True))
            f = "out/rows.tsv" if out == "tsv" else "out/issue.json"
            parts.append(f"WORK DIR: {W.resolve()}\nWRITE TO: {W.resolve()}/{f}" + (
                "" if out == "tsv" else f"   SCREEN for this issue: {json.dumps(json.load(open(W / 'out' / 'issue.json')).get('screen'))}"))
        f = "rows.tsv" if out == "tsv" else "issue.json"
        parts.append(f"""STEPS (nothing else: don't read other files, don't run other commands)
1. Open ALL the images of ALL issues above in ONE turn (parallel Read calls).
2. Only if a market report is cut off at an image's edge, fetch one more zoom (page fractions) and Read the path it prints:
   python3 -I scripts/ads/fetch_page_tiles.py --zoom <page_id> <x0> <y0> <x1> <y1> <that issue's work dir>/params.json <that issue's work dir>/pages
   One fetch per Bash call, exactly this form with full paths: no cd, ;, &&, variables or pipes (they are refused).
3. Write every issue's {f} (its WRITE TO path) in ONE turn: one Write call per issue, all in parallel.""")
        p = "\n\n".join(parts)
    if mode == "minimal":
        p = p.replace("2. Only if a market report is cut off", "2. (No fetching: tools are Read and Write only.) If a "
                      "market report is cut off at an image's edge, transcribe what is visible and say so in notes. "
                      "IGNORE: Only if a market report is cut off")
        p = re.sub(r"\n   python3 -I scripts/ads/fetch_page_tiles.py[^\n]*", "", p)
        p = p.replace("Only if a market report is cut off at an image's edge (or a page overview shows a market report), "
                      "fetch one more zoom, page fractions x0 y0 x1 y1, and Read the path it prints:",
                      "If a market report is cut off at an image's edge, transcribe what is visible and say so in notes.")
        p = p.replace("IGNORE: Only if a market report is cut off at an image's edge, fetch one more zoom (page "
                      "fractions) and Read the path it prints:", "")
    if mode == "minimal_bash":
        p = p.replace("python3 -I scripts/ads/", f"python3 -I {ROOT}/scripts/ads/")
    n = len(tids)
    p += ("\nReply with one line: local reports, local price rows, distant reports." if n == 1 else
          "\nReply with one line per issue: issue id, local reports, local price rows, distant reports.")
    return p


MIN_SYS = ("You are a careful transcriber of historical newspaper scans, running headless. Use the Read tool to open "
           "image files and the Write tool to write output files, at the absolute paths the user gives (and Bash, if "
           "available, only for the one fetch command the user gives). Follow the "
           "user's rules exactly; never ask questions. Be brief.")


def cmd(mode, p):
    if mode == "base":
        return ["claude", "-p", p, "--agent", "scan-worker", "--strict-mcp-config", "--permission-mode", "dontAsk",
                "--settings", str(ROOT / ".claude" / "headless-settings.json"), "--model", "opus", "--effort", "medium",
                "--output-format", "stream-json", "--verbose"], ROOT
    if mode == "minimal":
        NEUTRAL_CWD.mkdir(exist_ok=True)
        return ["claude", "-p", p, "--system-prompt", MIN_SYS, "--tools", "Read,Write",
                "--allowedTools", "Read", "Write", "--setting-sources", "", "--strict-mcp-config",
                "--disable-slash-commands", "--no-session-persistence", "--permission-mode", "dontAsk",
                "--add-dir", str(BASE), "--model", "opus", "--effort", "medium",
                "--output-format", "stream-json", "--verbose"], NEUTRAL_CWD
    if mode == "minimal_bash":    # minimal + Bash, allowed only for the zoom fetch; 5-minute prompt cache
        NEUTRAL_CWD.mkdir(exist_ok=True)
        return ["claude", "-p", p, "--system-prompt", MIN_SYS, "--tools", "Read,Write,Bash",
                "--allowedTools", "Read", "Write", f"Bash(python3 -I {ROOT}/scripts/ads/fetch_page_tiles.py:*)",
                "--setting-sources", "", "--strict-mcp-config",
                "--disable-slash-commands", "--no-session-persistence", "--permission-mode", "dontAsk",
                "--add-dir", str(BASE), "--model", "opus", "--effort", "medium",
                "--output-format", "stream-json", "--verbose"], NEUTRAL_CWD
    raise SystemExit(mode)


def run_one(D, tids, a, k):
    p = prompt(D, tids, a.out, a.mode)
    c, cwd = cmd(a.mode, p)
    L = D / "logs"
    L.mkdir(exist_ok=True)
    (L / f"call{k:02d}.prompt.txt").write_text(p)
    t0 = time.time()
    with open(L / f"call{k:02d}.jsonl", "w") as f:
        env = dict(os.environ, **({"FORCE_PROMPT_CACHING_5M": "1"} if a.cache5m else {}))
        r = subprocess.run(c, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, timeout=1800)
    json.dump({"tids": tids, "wall": time.time() - t0, "rc": r.returncode, "mode": a.mode, "out": a.out, "cache5m": a.cache5m},
              open(L / f"call{k:02d}.meta.json", "w"))
    return k, r.returncode, time.time() - t0


def run(a):
    D = BASE / a.name
    groups = [IDS[i:i + a.batch] for i in range(0, len(IDS), a.batch)]
    if a.only:
        groups = [g for g in groups if any(t in a.only for t in g)]
    with cf.ThreadPoolExecutor(a.par) as ex:
        for k, rc, w in ex.map(lambda kg: run_one(D, kg[1], a, kg[0]), enumerate(groups, 1)):
            print(f"call {k}: rc {rc}, {w:.0f} s", flush=True)


# ---------------------------------------------------------------- stats
def tsv_to_json(W):
    tid = W.name
    old = json.load(open(W / "out" / "issue.json"))
    out = {"schema": "market_local/v1", "issue": tid, "pages_checked": [], "reports": [], "screen": old.get("screen"),
           "notes": None}
    side = {"b": "buying", "s": "selling", "u": "unspecified"}
    nul = lambda s: (s.strip() or None) if s is not None else None
    for line in open(W / "out" / "rows.tsv", encoding="utf-8"):
        line = line.rstrip("\n").rstrip("\r")
        if not line.strip():
            continue
        f = line.split("\t")
        if f[0] == "P":
            out["pages_checked"] = [int(x) for x in f[1].split()] if len(f) > 1 else []
        elif f[0] == "N":
            out["notes"] = nul("\t".join(f[1:]))
        elif f[0] == "R":
            f += [""] * (9 - len(f))
            out["reports"].append({"page_seq": int(f[1]), "bbox": [float(x) for x in f[2].replace(",", " ").split()],
                                   "distant": f[3].strip().upper() == "D", "heading": nul(f[4]),
                                   "market_place": nul(f[5]), "date_text": nul(f[6]), "source_text": nul(f[7]),
                                   "note": nul("\t".join(f[8:])), "rows": []})
        elif f[0] == "" and out["reports"]:
            f += [""] * (8 - len(f))
            out["reports"][-1]["rows"].append({"section": nul(f[1]), "commodity_text": nul(f[2]),
                                               "grade_text": nul(f[3]), "price_text": nul(f[4]), "per_text": nul(f[5]),
                                               "side": side.get(f[6].strip().lower()[:1], "unspecified"),
                                               "legible": f[7].strip() != "0"})
    json.dump(out, open(W / "out" / "issue.json", "w"), indent=1)


def usage(log):
    msgs, res = {}, None
    for line in open(log):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "assistant":
            m = e["message"]
            msgs[m["id"]] = m.get("usage") or {}
        elif e.get("type") == "result":
            res = e
    turns = [{"in": u.get("input_tokens", 0), "cr": u.get("cache_read_input_tokens", 0),
              "cc": u.get("cache_creation_input_tokens", 0), "out": u.get("output_tokens", 0)} for u in msgs.values()]
    return turns, res


def stats(a):
    D = BASE / a.name
    for tid in IDS:
        if (D / tid / "out" / "rows.tsv").exists():
            try:
                tsv_to_json(D / tid)
            except Exception as e:
                print(f"TSV conversion failed for {tid}: {e}")
    sc = subprocess.run([sys.executable, str(ROOT / "scripts/models/market_local_test.py"), "score", "--dir", str(D)],
                        capture_output=True, text=True).stdout
    tot = dict(think=0, denials=0, calls=0, issues=0, turns=0, sent=0, out=0, cost=0.0, wall=0.0, first=0, cr=0, cc=0, inp=0)
    rows = []
    for m in sorted((D / "logs").glob("call*.meta.json")):
        meta = json.load(open(m))
        turns, res = usage(m.with_name(m.name.replace(".meta.json", ".jsonl")))
        n = len(meta["tids"])
        sent = sum(t["in"] + t["cr"] + t["cc"] for t in turns)
        ru = (res or {}).get("usage") or {}
        o = ru.get("output_tokens", sum(t["out"] for t in turns))   # stream events carry partial output counts
        think = (ru.get("output_tokens_details") or {}).get("thinking_tokens", 0)
        den = len((res or {}).get("permission_denials") or [])
        cost = (res or {}).get("total_cost_usd") or 0
        first = turns[0]["in"] + turns[0]["cr"] + turns[0]["cc"] if turns else 0
        rows.append((m.name[:6], n, len(turns), sent, o, cost, meta["wall"], first,
                     " ".join(str(t["in"] + t["cr"] + t["cc"]) for t in turns)))
        for k, v in (("calls", 1), ("issues", n), ("turns", len(turns)), ("sent", sent), ("out", o), ("cost", cost),
                     ("wall", meta["wall"]), ("first", first), ("think", think), ("denials", den), ("cr", sum(t["cr"] for t in turns)),
                     ("cc", sum(t["cc"] for t in turns)), ("inp", sum(t["in"] for t in turns))):
            tot[k] += v
    print(f"{'call':6} {'iss':>3} {'turns':>5} {'sent':>8} {'out':>6} {'cost$':>6} {'wall':>5} {'turn1':>6}  sent per turn")
    for r in rows:
        print(f"{r[0]:6} {r[1]:3} {r[2]:5} {r[3]:8} {r[4]:6} {r[5]:6.3f} {r[6]:5.0f} {r[7]:6}  {r[8]}")
    n = max(tot["issues"], 1)
    summ = {"variant": a.name, "issues": tot["issues"], "calls": tot["calls"], "sent_per_issue": round(tot["sent"] / n),
            "cache_read_per_issue": round(tot["cr"] / n), "cache_create_per_issue": round(tot["cc"] / n),
            "uncached_in_per_issue": round(tot["inp"] / n), "out_per_issue": round(tot["out"] / n), "thinking_per_issue": round(tot["think"] / n),
            "permission_denials": tot["denials"],
            "turns_per_issue": round(tot["turns"] / n, 2), "cost_per_issue": round(tot["cost"] / n, 4),
            "wall_per_call": round(tot["wall"] / max(tot["calls"], 1)), "first_turn_sent": round(tot["first"] / max(tot["calls"], 1))}
    t = re.search(r"TOTAL: (\d+) reference local price rows; matched exactly (\d+) \(\d+%\); same commodity, different "
                  r"price (\d+) \(\d+%\); missed (\d+) \(\d+%\); extra rows not in the reference (\d+)", sc)
    if t:
        summ.update(ref_rows=int(t[1]), matched=int(t[2]), differs=int(t[3]), missed=int(t[4]), extra=int(t[5]))
    inv = re.search(r"invalid files: (\d+)", sc)
    summ["invalid"] = int(inv[1]) if inv else None
    lr = re.search(r"Local reports with prices: (\d+) \(reference (\d+)\); distant reports: (\d+) \(reference (\d+)\)", sc)
    if lr:
        summ.update(local_reports=int(lr[1]), distant_reports=int(lr[3]))
    print(sc)
    print(json.dumps(summ))
    json.dump(summ, open(D / "summary.json", "w"), indent=1)
    (D / "score.txt").write_text(sc)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("setup"); s.add_argument("name"); s.add_argument("--scale", type=float, default=None)
    r = sp.add_parser("run"); r.add_argument("name"); r.add_argument("--mode", default="base", choices=["base", "minimal", "minimal_bash"])
    r.add_argument("--cache5m", action="store_true", help="FORCE_PROMPT_CACHING_5M=1 (5-minute prompt cache)")
    r.add_argument("--out", default="json", choices=["json", "tsv"]); r.add_argument("--batch", type=int, default=1)
    r.add_argument("--par", type=int, default=4); r.add_argument("--only", nargs="*")
    t = sp.add_parser("stats"); t.add_argument("name")
    p = sp.add_parser("prompt"); p.add_argument("name"); p.add_argument("--mode", default="base")
    p.add_argument("--out", default="json"); p.add_argument("--batch", type=int, default=1)
    a = ap.parse_args()
    if a.cmd == "prompt":
        print(prompt(BASE / a.name, IDS[:a.batch], a.out, a.mode))
        return
    {"setup": setup, "run": run, "stats": stats}[a.cmd](a)


if __name__ == "__main__":
    main()
