"""Single-shot reader for market_local: ONE model call per issue with every pre-fetched image in one message and no
tools (Sonnet, effort medium). The default Claude lane of scripts/lanes.py since 2026-12-09 (owner's decision;
notes/all_markets.md has the tests behind it).

Per issue: `feeder.py next --one` hands it out; the reply (the compact issue.tsv lines) is checked as `feeder.py
finish` would (compact_tsv.parse + repair, then validate_local.py's checks); an invalid reply is sent back ONCE with
the problems; then `feeder.py finish` submits it. Opus is kept where the single shot cannot do the job:
  - check readings (task ids ending in _R: the Claude re-reads that clear other models) are read by the Opus lean
    reader (the agent lane: it can fetch more zooms), as before;
  - an issue whose zooms could not be pre-fetched, or whose reply is still invalid after the retry, goes to the Opus
    lean reader too.

  python3 scripts/markets/single_reader.py lane --who NAME [--issues 6] [--model sonnet] [--effort medium] [--cmd claude]
      (started by scripts/lanes.py; reads up to --issues issues, stops at WAIT / FULL / FINISHED)
  python3 scripts/markets/single_reader.py prompt PARAMS.json WORKDIR      print the single-shot prompt text (no images)
"""
import argparse, base64, json, os, re, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compact_tsv  # noqa: E402
import prefetch_zooms as pz  # noqa: E402

PY = sys.executable
FEEDER = Path(os.environ.get("LANES_FEEDER", str(ROOT / "scripts" / "markets" / "feeder.py")))
MODEL, EFFORT, LEAN_MODEL = "sonnet", "medium", "opus"
SYS = ("You are a careful transcriber of historical newspaper scans. Reply with the transcription only, in the exact "
       "format the user gives. Never ask questions.")
SPEC_REPLY = compact_tsv.SPEC.replace("OUTPUT: write issue.tsv (path below), plain text,",
                                      "OUTPUT: reply with ONLY these lines (no code fences, no commentary), plain text,")
SPEC_REPLY += ("\nIf a market report runs past an edge of an image, so that rows or a price column are cut off, add "
               "a line MORE<TAB><image number><TAB>top, bottom, left or right, and write what you can read: the issue "
               "is then shown again with that image enlarged.")
TAIL = "Look at every image, then reply with the compact lines for this issue and nothing else."
RETRY = ("Your reply above failed the format check:\n{errs}\nReply again with the COMPLETE corrected lines for this "
         "issue, in the same format, and nothing else.")
# the lean (agent) reader: scripts/lanes.py's claude lane flags
LEAN_SYS = ("You are a careful transcriber of historical newspaper scans, running headless. Use the Read tool to open "
            "image files, the Write tool to write output files at the paths the user gives, and Bash only for the "
            "commands the user gives, exactly as written. Follow the user's rules exactly; never ask questions. Be brief.")


def _env():
    return dict(os.environ, FORCE_PROMPT_CACHING_5M="1")


# ---------------------------------------------------------------- the prompt
def head(tid, P, zooms):
    """the text part: rules, output format, the issue's paper and image list"""
    lines = [pz.RULES_BASE + "\n" + SPEC_REPLY + f"\n\nISSUE {tid}"] + pz.paper_lines(P)
    lines.append("IMAGES (attached below in this order; page_seq, page_id, page box shown):")
    for k, z in enumerate(zooms, 1):
        what = "overview of a page without OCR" if z["kind"] == "overview" else f"box {z['box']}"
        if "region" in z:
            what += " (a tile of a large region; tiles overlap: write a row seen in two tiles once)"
        lines.append(f"- image {k}: page {z['page_seq']}, {z['page_id']}, {what}")
    return "\n".join(lines)


def content(tid, P, zooms):
    c = [{"type": "text", "text": head(tid, P, zooms)}]
    for k, z in enumerate(zooms, 1):
        c += [{"type": "text", "text": f"image {k}: page {z['page_seq']}, box {z['box']}"},
              {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                           "data": base64.b64encode(open(z["path"], "rb").read()).decode()}}]
    c.append({"type": "text", "text": TAIL})
    return c


# ---------------------------------------------------------------- the format check (what feeder.py finish checks)
def clean(text):
    """the reply's record lines only (code fences, commentary and a confidence line dropped)"""
    keep = [l.rstrip("\r") for l in (text or "").splitlines() if re.match(r"^(P|R|N)\t", l) or l.startswith("\t")]
    return "\n".join(keep) + "\n"


def check(text, tid, P, zooms=None):
    """([problems], parsed dict or None): compact_tsv.parse + repair (bbox, page numbers), then validate_local.py's
    checks, plus: each report's page must be a page shown in the images"""
    try:
        got = compact_tsv.parse(clean(text), tid)
    except ValueError as e:
        return [str(e)], None
    compact_tsv.repair(got, zooms)
    seqs = {p["page_seq"] for p in json.load(open(P, encoding="utf-8"))["pages"]}
    shown = {z["page_seq"] for z in zooms or []}
    errs = []
    for i, r in enumerate(got["reports"]):
        w = f"R line {i + 1} ({r.get('market_place') or r.get('heading') or ''})"
        if r["page_seq"] not in seqs:
            errs.append(f"{w}: page_seq {r['page_seq']} is not a page of this issue")
        elif shown and r["page_seq"] not in shown:
            errs.append(f"{w}: page_seq {r['page_seq']} is not the page of any image shown (pages shown: "
                        f"{', '.join(map(str, sorted(shown)))}); page_seq is the page number given with the image, "
                        f"not the image number")
        b = r["bbox"]
        if not (len(b) == 4 and all(0 <= v <= 1 for v in b) and b[0] < b[2] and b[1] < b[3]):
            errs.append(f"{w}: bbox must be x0 y0 x1 y1 page fractions with x0 < x1 and y0 < y1")
        if r["distant"] and r["rows"]:
            errs.append(f"{w}: a W (wire) report gets no rows")
        if not r["distant"] and not r["rows"]:
            errs.append(f"{w}: an M report needs at least one price row (leave out reports with no readable price)")
        for j, x in enumerate(r["rows"]):
            if not x.get("commodity_text") or not x.get("price_text"):
                errs.append(f"{w} row {j + 1}: commodity_text and price_text are required")
    return errs, got


def to_tsv(d):
    """a parsed (and repaired) reading back to the compact lines, so issue.tsv holds the repaired reading"""
    f = lambda v: "" if v is None else str(v).replace("\t", " ").replace("\n", " ")
    out = ["P\t" + " ".join(map(str, d.get("pages_checked") or []))]
    for r in d["reports"]:
        out.append("\t".join(["R", str(r["page_seq"]), " ".join(f"{v:g}" for v in r["bbox"]), "W" if r["distant"] else "M",
                              f(r.get("heading")), f(r.get("market_place")), f(r.get("date_text")),
                              f(r.get("source_text")), f(r.get("note"))]))
        for w in r["rows"]:
            out.append("\t".join(["", f(w.get("section")), f(w.get("commodity_text")), f(w.get("grade_text")),
                                  f(w.get("price_text")), f(w.get("per_text")), (w.get("side") or "u")[0],
                                  "1" if w.get("legible", True) else "0"]))
    if d.get("notes"):
        out.append("N\t" + f(d["notes"]))
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- model calls
def _stream(out):
    res, text = None, ""
    for line in out.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "result":
            res = e
        elif e.get("type") == "assistant":
            for c in e["message"].get("content") or []:
                if c.get("type") == "text":
                    text += c["text"]
    if res and res.get("result"):
        text = res["result"]
    u = (res or {}).get("usage") or {}
    tok = sum(u.get(k) or 0 for k in ("input_tokens", "output_tokens", "cache_read_input_tokens",
                                      "cache_creation_input_tokens"))
    return dict(text=text, ok=bool(res) and not res.get("is_error"), cost=(res or {}).get("total_cost_usd") or 0,
                tokens=tok, error=(res or {}).get("result") if res and res.get("is_error") else None)


def _neutral():
    """an empty working directory: no project CLAUDE.md or settings reach the call"""
    d = os.path.join(__import__("tempfile").gettempdir(), "single_reader_cwd")
    os.makedirs(d, exist_ok=True)
    return d


def single_call(c, model=MODEL, effort=EFFORT, cmd="claude", timeout=900):
    """one `claude -p` call, no tools, the content as one user message; retried once if it returns no result"""
    argv = [cmd, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--tools", "",
            "--system-prompt", SYS, "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands",
            "--no-session-persistence", "--model", model, "--effort", effort]
    msg = json.dumps({"type": "user", "message": {"role": "user", "content": c}}) + "\n"
    r = {}
    for _ in (1, 2):
        try:
            p = subprocess.run(argv, cwd=_neutral(), env=_env(), input=msg, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=timeout)
            r2 = _stream(p.stdout)
        except subprocess.TimeoutExpired:
            r2 = dict(text="", ok=False, cost=0, tokens=0, error="timeout")
        r = {**r2, "cost": r2["cost"] + r.get("cost", 0), "tokens": r2["tokens"] + r.get("tokens", 0)}
        if r2["ok"]:
            break
    return r


EXT = {"top": 0.15, "bottom": 0.15, "left": 0.08, "right": 0.08}   # how far a zoom grows on a MORE request
CUT = re.compile(r"cut off|cut-off|cuts off|crop|truncat|continues (below|above|beyond|past|off|on)|runs? (off|past|"
                 r"beyond)|beyond the (image|edge|bottom|top)|past the (image|edge|bottom|top)|(bottom|top|right|left) "
                 r"edge", re.I)


def more_requests(text, tid, zooms):
    """{image index: sides} a reply asks to enlarge: its MORE lines, and, when it says a report is cut off (in a
    note), each side of a zoom that such a report's box reaches (not the page's edge)"""
    want = {}
    for l in (text or "").splitlines():
        m = re.match(r"^MORE\t\s*(?:image\s*)?(\d+)\s*\t\s*(top|bottom|left|right)", l, re.I)
        if m and 1 <= int(m.group(1)) <= len(zooms) and zooms[int(m.group(1)) - 1]["kind"] == "zoom":
            want.setdefault(int(m.group(1)) - 1, set()).add(m.group(2).lower())
    if not CUT.search(text or ""):
        return want
    try:
        d = compact_tsv.parse(clean(text), tid)
    except Exception:
        return want
    for r in d.get("reports") or []:
        b = r.get("bbox")
        if not (isinstance(b, list) and len(b) == 4):
            continue
        for k, z in enumerate(zooms):
            zb = z["box"]
            if z["kind"] != "zoom" or z["page_seq"] != r.get("page_seq") or not compact_tsv._holds(z, ((b[0] + b[2]) / 2,
                                                                                                    (b[1] + b[3]) / 2)):
                continue
            for side, hit, edge in (("bottom", b[3] >= zb[3] - 0.015, zb[3] < 1), ("top", b[1] <= zb[1] + 0.015,
                                    zb[1] > 0), ("right", b[2] >= zb[2] - 0.01, zb[2] < 1),
                                    ("left", b[0] <= zb[0] + 0.01, zb[0] > 0)):
                if hit and edge:
                    want.setdefault(k, set()).add(side)
    return want


def enlarge(zooms, want, P, W):
    """the image list with each wanted zoom replaced by a larger one (tiled if long), fetched into W/pages; None if
    a fetch failed. W/zooms.json is rewritten (feeder.py finish checks pages against it)."""
    try:
        prm = json.load(open(P, encoding="utf-8"))
    except Exception:
        return None
    by_id = {p["page_id"]: p for p in prm.get("pages") or []}
    out = []
    for k, z in enumerate(zooms):
        if k not in want:
            out.append(z)
            continue
        x0, y0, x1, y1 = z["box"]
        s = want[k]
        box = [round(max(0.0, x0 - EXT["left"] * ("left" in s)), 3), round(max(0.0, y0 - EXT["top"] * ("top" in s)), 3),
               round(min(1.0, x1 + EXT["right"] * ("right" in s)), 3),
               round(min(1.0, y1 + EXT["bottom"] * ("bottom" in s)), 3)]
        for t in pz._tiles_of(dict(z, box=box)):
            t = {key: v for key, v in t.items() if key != "path"}
            path = pz.fetch_box(by_id.get(t["page_id"]), t["page_id"], t["box"], P, os.path.join(W, "pages"))
            if not path:
                return None
            out.append(dict(t, path=path, kind="zoom", enlarged=True))
    try:
        json.dump(out, open(os.path.join(W, "zooms.json"), "w", encoding="utf-8"), indent=1)
    except Exception:
        pass
    return out


def read_single(tid, P, W, zooms, model=MODEL, effort=EFFORT, cmd="claude"):
    """read one issue single-shot. A reply that asks for more of an image (MORE, or a report it says is cut off at a
    zoom's edge) is read again once with that zoom enlarged; then one retry on an invalid reply. On success writes
    W/issue.tsv. Returns a record (with "zooms": the images finally shown)."""
    c = content(tid, P, zooms)
    r = single_call(c, model, effort, cmd)
    enlarged = 0
    want = more_requests(r["text"], tid, zooms) if r["ok"] and W else {}
    if want:
        z2 = enlarge(zooms, want, P, W)
        if z2:
            cost, tokens = r["cost"], r["tokens"]
            zooms, enlarged = z2, len(want)
            c = content(tid, P, zooms)
            r = single_call(c, model, effort, cmd)
            r = {**r, "cost": r["cost"] + cost, "tokens": r["tokens"] + tokens}
    errs = check(r["text"], tid, P, zooms)[0] if r["ok"] else [r.get("error") or "no reply"]
    rec = dict(cost=r["cost"], tokens=r["tokens"], retried=False, first_errors=errs, enlarged=enlarged, zooms=zooms)
    if errs and r["ok"]:
        c2 = c + [{"type": "text", "text": "Your earlier reply:\n----\n" + (r["text"] or "").strip() + "\n----\n" +
                   RETRY.format(errs="\n".join("- " + e for e in errs[:20]))}]
        r = single_call(c2, model, effort, cmd)
        errs = check(r["text"], tid, P, zooms)[0] if r["ok"] else [r.get("error") or "no reply"]
        rec.update(retried=True, cost=rec["cost"] + r["cost"], tokens=rec["tokens"] + r["tokens"])
    rec.update(ok=not errs, errors=errs, text=r["text"])
    if not errs and W:
        tmp = os.path.join(W, compact_tsv.TSV_NAME + ".tmp")
        open(tmp, "w", encoding="utf-8").write(to_tsv(check(r["text"], tid, P, zooms)[1]))
        os.replace(tmp, os.path.join(W, compact_tsv.TSV_NAME))
    return rec


def read_lean(it, model=LEAN_MODEL, effort=EFFORT, cmd="claude", fix=None, timeout=1800):
    """the Opus lean (agent) reader for one handed-out issue: the compact prompt (it writes W/issue.tsv and may fetch
    more zooms), or, without pre-fetched images, the old prompt (it writes out/issue.json)"""
    tid, P, W = it["task_id"], it["params_file"], it["workdir"]
    if it.get("zooms"):
        p = pz.reader_prompt(tid, P, W, it["zooms"], reply=False, out="tsv")
    else:
        p = (f"Transcribe the market prices in one newspaper issue. Read {ROOT}/work/types/market_local.md, section "
             f"\"Worker rules\", and follow it exactly. Params: {P}. Regions: {W}/regions.json. Work dir: {W}. Write "
             f"{W}/out/issue.json (it already exists: replace `reports`, `pages_checked` and `notes`, keep `schema`, "
             f"`issue` and `screen`).")
    if fix:
        p += "\nAn earlier reading of this issue failed the format check:\n" + fix + "\nWrite a correct file."
    p += "\nThen stop with a one-line summary. Run no other commands."
    argv = [cmd, "-p", p, "--system-prompt", LEAN_SYS, "--tools", "Read,Write,Bash", "--setting-sources", "",
            "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence", "--permission-mode",
            "dontAsk", "--settings", str(ROOT / ".claude" / "headless-settings.json"), "--model", model,
            "--effort", effort, "--output-format", "stream-json", "--verbose"]
    try:
        out = subprocess.run(argv, cwd=ROOT, env=_env(), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=timeout).stdout
    except subprocess.TimeoutExpired:
        out = ""
    return _stream(out)


# ---------------------------------------------------------------- the lane loop
def _slug(who):
    return re.sub(r"[^a-z0-9]+", "-", who.lower()).strip("-") or "anon"


def handed(who, tid):
    f = Path(os.environ.get("MARKET_FEED_DIR", str(ROOT / "work" / "market-feed"))) / _slug(who) / "state.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))["handed"].get(tid)
    except Exception:
        return None


def feeder(*args, timeout=600):
    p = subprocess.run([PY, str(FEEDER), *args], cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    return p.returncode, p.stdout + p.stderr


def log(msg):
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


def one_issue(a, it):
    tid, P, W = it["task_id"], it["params_file"], it["workdir"]
    lean = tid.endswith("_R") or not it.get("zooms")
    tok, how = 0, "lean (check reading)" if tid.endswith("_R") else "lean (no images pre-fetched)"
    if not lean:
        r = read_single(tid, P, W, it["zooms"], a.model, a.effort, a.cmd)
        tok, how = r["tokens"], f"single {a.model}" + (" + retry" if r["retried"] else "") + f" ${r['cost']:.4f}"
        if not r["ok"]:
            log(f"{tid}: single-shot reply invalid after the retry ({'; '.join(r['errors'][:3])}): Opus lean reads it")
            lean = True
            how += " -> lean"
    if lean:
        try:
            os.remove(os.path.join(W, compact_tsv.TSV_NAME))
        except OSError:
            pass
        r = read_lean(it, a.lean_model, a.effort, a.cmd)
        tok += r["tokens"]
    rc, out = feeder("finish", tid, "--who", a.who, "--tokens", str(tok))
    if "FIX NEEDED" in out:
        r = read_lean(it, a.lean_model, a.effort, a.cmd, fix=out[-1500:])
        tok += r["tokens"]
        rc, out = feeder("finish", tid, "--who", a.who, "--tokens", str(tok))
    log(f"{tid}: {how}; " + (out.strip().splitlines() or ["?"])[-1])


def lane(a):
    for _ in range(a.issues):
        rc, out = feeder("next", "--who", a.who, "--one", "--wait", "240", "--brief", "--tsv")
        m = re.search(r"^START (\S+)", out, re.M)
        if not m:
            log((out.strip().splitlines() or ["no answer from the feeder"])[-1])
            return
        it = handed(a.who, m.group(1))
        if not it:
            log(f"{m.group(1)}: not in the feeder's handed-out list; stopping")
            return
        one_issue(a, it)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd_", required=True)
    l = sp.add_parser("lane")
    l.add_argument("--who", required=True)
    l.add_argument("--issues", type=int, default=6)
    l.add_argument("--model", default=MODEL)
    l.add_argument("--lean-model", default=LEAN_MODEL)
    l.add_argument("--effort", default=EFFORT)
    l.add_argument("--cmd", default="claude")
    p = sp.add_parser("prompt")
    p.add_argument("params"); p.add_argument("workdir")
    a = ap.parse_args()
    if a.cmd_ == "lane":
        lane(a)
    else:
        z = json.load(open(os.path.join(a.workdir, "zooms.json"), encoding="utf-8"))
        print(head(json.load(open(a.params, encoding="utf-8"))["task_id"], a.params, z) + "\n" + TAIL)


if __name__ == "__main__":
    main()
