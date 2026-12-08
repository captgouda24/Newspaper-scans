"""Cost test #6, small real trial: "OCR transcribes, model checks" against a normal compact reading.

python3 scripts/experiments/ocr_check_trial.py prepare ID ...     copies the 13-issue kit's zooms and ALTO (no fetches)
python3 scripts/experiments/ocr_check_trial.py run MODE ID ...    MODE normal | textreply | ocrcheck; one headless `claude -p` each
python3 scripts/experiments/ocr_check_trial.py score              rows vs output/market_local_model_test_reference/

normal:   the feeder's compact reader prompt (prefetch_zooms.reader_prompt), unchanged; the reader Writes issue.json.
ocrcheck: the same rules and images, plus DRAFT rows built from LoC's OCR of each zoom's box (no model); the model
          replies with a compact JSON patch only (which draft rows to keep, fixes, missing rows, report fields), and
          this script builds issue.json from draft + patch.
prevdiff: like ocrcheck, but the draft is the previous issue's model reading of the same paper (cost test #3).
textreply_q: textreply on the prevdiff issues (prepared with prepare_from).
textreply: control for ocrcheck: the normal prompt, but the reader replies with issue.json as text (no Write call),
          to separate the saving from OCR drafts from the saving of answering in text.
Both are run as lanes.py runs readers: claude -p --agent scan-worker --permission-mode dontAsk --settings
.claude/headless-settings.json --output-format stream-json --verbose; tokens are read from the stream's result event.
The model never sees the reference (it is read only by `score`, after the runs). Work dir:
work/cost_tests/ocr_ideas/trial/<mode>/<id>; results output/cost_tests/ocr_check_trial.json.
"""
import collections, json, os, re, shutil, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ocr_lib as L  # noqa: E402
sys.path.insert(0, os.path.join(L.ROOT, "scripts", "markets"))
sys.path.insert(0, os.path.join(L.ROOT, "scripts", "models"))
import prefetch_zooms  # noqa: E402

KIT = os.path.join(L.ROOT, "work", "model_tests", "market_local")
T = os.path.join(L.CACHE, "trial")
REF = os.path.join(L.ROOT, "output", "market_local_model_test_reference")
COMM = re.compile(r"^[^A-Za-z]*([A-Za-z][A-Za-z.,'&()\- ]{1,40}?)[\s.,:;_\-—–…·]*(?=[\d$@]|$)")
PRICE = re.compile(r"([$]?\s?\d[\d\s/½¼¾.,@$c-]*(?:cts?|c)?)\s*$")


def ocr_draft(alto, box):
    """Draft rows from the OCR lines inside a zoom box. Price columns that the OCR put in a separate block are joined
    to the line at the same height on their left; prose reports ("Wheat $1.10; Corn, 75 cts.;") are split at ';'."""
    ls = L.box_raw_lines(alto, box, tol=0.0)
    used, merged = set(), []
    for i, l in enumerate(ls):
        if i in used:
            continue
        t = l["t"]; h = max(l["y1"] - l["y0"], 0.002); yc = (l["y0"] + l["y1"]) / 2
        right = [j for j, r in enumerate(ls) if j != i and j not in used and r["x0"] > l["x1"] - 0.005 and
                 r["x0"] - l["x1"] < 0.09 and abs((r["y0"] + r["y1"]) / 2 - yc) < 0.6 * h and
                 sum(ch.isdigit() or ch in "$@/.,-c½¼¾" for ch in r["t"]) >= 0.5 * len(r["t"].replace(" ", "") or "x")]
        for j in sorted(right, key=lambda j: ls[j]["x0"]):
            t += "  " + ls[j]["t"]; used.add(j)
        merged.append(t)
    rows = []
    for t in merged:
        for seg in re.split(r";", t):
            seg = seg.strip()
            m = PRICE.search(seg)
            if not m or not re.search(r"\d", m.group(1)):
                continue
            head = seg[:m.start()].strip(" .,:;_-—…·'\"")
            cm = re.search(r"[A-Za-z][A-Za-z.,'&()\- ]*$", head) or re.match(r"[A-Za-z][A-Za-z.,'&()\- ]*", head)
            if not cm or len(cm.group(0).strip(" .,")) < 3:
                continue
            rows.append(dict(ocr_line=seg, commodity_text=cm.group(0).strip(" .,'\""),
                             grade_text=None, price_text=re.sub(r"\s+", " ", m.group(1)).strip().rstrip(".,")))
    return rows


def prepare(ids, modes=("normal", "ocrcheck", "textreply")):
    for mode in modes:
        for tid in ids:
            src = os.path.join(KIT, "compact", tid); W = os.path.join(T, mode, tid)
            if os.path.exists(W):
                shutil.rmtree(W)
            os.makedirs(os.path.join(W, "out"))
            for f in ("params.json", "regions.json", "_issues.json"):
                if os.path.exists(os.path.join(src, f)):
                    shutil.copy(os.path.join(src, f), W)
            P = json.load(open(os.path.join(W, "params.json")))
            P["task_id"] = tid
            reg = json.load(open(os.path.join(W, "regions.json")))
            json.dump({"schema": "market_local/v1", "issue": tid, "pages_checked": [], "reports": [],
                       "screen": {"regions": len(reg["regions"]), "pages_without_ocr": reg.get("pages_without_ocr") or []},
                       "notes": None}, open(os.path.join(W, "out", "issue.json"), "w"), indent=1)
            zs = json.load(open(os.path.join(src, "zooms.json")))
            for z in zs:
                rel = os.path.relpath(z["path"], src)
                os.makedirs(os.path.dirname(os.path.join(W, rel)), exist_ok=True)
                shutil.copy(z["path"], os.path.join(W, rel))
                z["path"] = os.path.join(W, rel)
            json.dump(zs, open(os.path.join(W, "zooms.json"), "w"), indent=1)
            os.makedirs(os.path.join(W, "alto"), exist_ok=True)
            for p in P["pages"]:
                a = os.path.join(KIT, "run", tid, "alto", p["page_id"] + ".xml")
                if os.path.exists(a):
                    shutil.copy(a, os.path.join(W, "alto"))
    print("prepared", ids)


OCR_PROMPT = """CHECK MODE. To save output, you do not write issue.json. Below, under each image, are DRAFT rows that \
a machine (OCR) read from it: numbered, with the OCR line they came from. OCR is often wrong (digits, fractions, \
commodity names), merges or drops lines, and cannot tell local from distant markets or market reports from ads.
Look at the images and reply with ONLY one JSON object (no prose, no code fence), this shape:
{"reports": [{"page_seq": 3, "bbox": [x0,y0,x1,y1], "distant": false, "heading": "...", "market_place": "..." or null,
   "date_text": null, "source_text": null, "note": null,
   "keep": [<draft ids that are correct rows of THIS report, exactly as drafted>],
   "fix": {"<draft id>": {only the fields that are wrong: "commodity_text", "grade_text", "price_text", "per_text", "side"}},
   "add": [<full rows the draft missed: {"section","commodity_text","grade_text","price_text","per_text","side","legible"}>]},
  {"page_seq": 6, "bbox": [...], "distant": true, "heading": "CHICAGO GRAIN", "market_place": "Chicago"}],
 "notes": null}
Draft rows not in any keep/fix are dropped. A drafted row has grade_text null, per_text null and side \
"unspecified" unless you fix them: fix grade_text when the printed line has a grade (the commodity is repeated on \
every grade line, as in the rules). A distant report needs no keep/fix/add. No report: {"reports": [], "notes": ...}.
STEPS: 1. Open ALL the images in ONE turn (parallel Read calls). 2. Only if a report is cut off at an image edge, \
fetch one more zoom as below and Read it. 3. Reply with the JSON object, nothing else."""


def ocr_block(tid, W):
    zs = json.load(open(os.path.join(W, "zooms.json")))
    P = json.load(open(os.path.join(W, "params.json")))
    by = {p["page_id"]: p for p in P["pages"]}
    out, drafts, k = [], {}, 0
    for z in zs:
        out.append(f"- {z['path']}  page {z['page_seq']}, {z['page_id']}, box {z['box']}")
        a = os.path.join(W, "alto", z["page_id"] + ".xml")
        rows = ocr_draft(a, z["box"]) if os.path.exists(a) and z["page_id"] in by else []
        if not rows:
            out.append("    (no draft rows)")
        for r in rows:
            k += 1
            drafts[str(k)] = dict(r, page_seq=z["page_seq"])
            out.append(f"    {k}. {r['commodity_text']} | {r['price_text']}    [OCR: {r['ocr_line'][:70]}]")
    json.dump(drafts, open(os.path.join(W, "drafts.json"), "w"), indent=1)
    return "\n".join(out), drafts


PREV_PROMPT = """DIFF MODE. To save output, you do not write issue.json. Below are DRAFT rows: the local market \
report(s) of this paper's PREVIOUS issue, as a careful reader transcribed them (numbered). Local reports are often \
reprinted with only some prices changed, but rows, grades and layout can change too, and the previous reading may \
itself have slips. Check every draft row against the images of THIS issue.
Reply with ONLY one JSON object (no prose, no code fence), this shape:
{"reports": [{"page_seq": 3, "bbox": [x0,y0,x1,y1], "distant": false, "heading": "...", "market_place": "..." or null,
   "date_text": null, "source_text": null, "note": null,
   "keep": [<draft ids printed in THIS issue exactly as drafted (commodity, grade, price, per, side)>],
   "fix": {"<draft id>": {only the fields that differ in THIS issue, e.g. "price_text"}},
   "add": [<full rows of THIS issue with no draft: {"section","commodity_text","grade_text","price_text","per_text","side","legible"}>]},
  {"page_seq": 6, "bbox": [...], "distant": true, "heading": "CHICAGO GRAIN", "market_place": "Chicago"}],
 "notes": null}
Draft rows not in any keep/fix are dropped (not printed this issue). A distant report needs no keep/fix/add. \
No report: {"reports": [], "notes": ...}.
STEPS: 1. Open ALL the images in ONE turn (parallel Read calls). 2. Only if a report is cut off at an image edge, \
fetch one more zoom as below and Read it. 3. Reply with the JSON object, nothing else."""


def prev_block(tid, W, prev_issue):
    zs = json.load(open(os.path.join(W, "zooms.json")))
    j = json.load(open(os.path.join(L.RES, prev_issue, "issue.json")))
    out = [f"- {z['path']}  page {z['page_seq']}, {z['page_id']}, box {z['box']}" for z in zs]
    drafts, k, seen = {}, 0, set()
    lines = [f"DRAFT (previous issue {prev_issue}):"]
    for r in j["reports"]:
        if r.get("distant") or not r.get("rows"):
            continue
        sig = (r.get("heading"), len(r["rows"]))
        if sig in seen:            # the reading lists one report twice
            continue
        seen.add(sig)
        lines.append(f"  report {r.get('heading')!r} (previous page {r.get('page_seq')})")
        for w in r["rows"]:
            k += 1
            drafts[str(k)] = dict(w)
            lines.append(f"    {k}. {w.get('commodity_text')} | {w.get('grade_text')} | {w.get('price_text')} | "
                         f"{w.get('per_text')} | {w.get('side')}")
    json.dump(drafts, open(os.path.join(W, "drafts.json"), "w"), indent=1)
    return "\n".join(out + lines)


def prepare_from(tid, src, mode):
    """Work dir for an issue read by the queue (zooms listed per page in pages/<page_id>/zooms.json)."""
    W = os.path.join(T, mode, tid)
    if os.path.exists(W):
        shutil.rmtree(W)
    os.makedirs(os.path.join(W, "out"))
    for f in ("params.json", "regions.json"):
        shutil.copy(os.path.join(src, f), W)
    reg = json.load(open(os.path.join(W, "regions.json")))
    json.dump({"schema": "market_local/v1", "issue": tid, "pages_checked": [], "reports": [],
               "screen": {"regions": len(reg["regions"]), "pages_without_ocr": reg.get("pages_without_ocr") or []},
               "notes": None}, open(os.path.join(W, "out", "issue.json"), "w"), indent=1)
    zs = []
    for pid in sorted(os.listdir(os.path.join(src, "pages"))):
        zf = os.path.join(src, "pages", pid, "zooms.json")
        if not os.path.exists(zf):
            continue
        os.makedirs(os.path.join(W, "pages", pid), exist_ok=True)
        for z in json.load(open(zf)):
            dst = os.path.join(W, "pages", pid, z["file"])
            shutil.copy(os.path.join(src, "pages", pid, z["file"]), dst)
            zs.append({"path": dst, "page_seq": int(pid[-2:]), "page_id": pid, "box": z["box"], "kind": "zoom"})
    json.dump(zs, open(os.path.join(W, "zooms.json"), "w"), indent=1)


def build_prompt(mode, tid, W):
    P = os.path.join(W, "params.json")
    zs = json.load(open(os.path.join(W, "zooms.json")))
    if mode == "normal":
        return prefetch_zooms.reader_prompt(tid, P, W, zs)
    if mode in ("textreply", "textreply_q"):     # control: same as normal, but the answer comes back as text instead of a Write call
        p = prefetch_zooms.reader_prompt(tid, P, W, zs, reply=False)
        p = p.replace(f"3. Write {W}/out/issue.json with ONE Write call.",
                      "3. Reply with the issue.json content ONLY: one JSON object, no prose, no code fence. Do not write files.")
        return p
    if mode == "prevdiff":
        rules = prefetch_zooms.RULES.split("\nOUTPUT:")[0]
        steps_zoom = f"   python3 -I scripts/ads/fetch_page_tiles.py --zoom <page_id> <x0> <y0> <x1> <y1> {P} {W}/pages"
        prev = json.load(open(os.path.join(W, "prev_issue.json")))["prev"]
        return (rules + "\n\n" + PREV_PROMPT + "\n" + steps_zoom + f"\n\nISSUE {tid}\nIMAGES (page_seq, page_id, page box):\n"
                + prev_block(tid, W, prev))
    imgs, _ = ocr_block(tid, W)
    steps_zoom = f"   python3 -I scripts/ads/fetch_page_tiles.py --zoom <page_id> <x0> <y0> <x1> <y1> {P} {W}/pages"
    rules = prefetch_zooms.RULES.split("\nOUTPUT:")[0]
    return (rules + "\n\n" + OCR_PROMPT + "\n" + steps_zoom + f"\n\nISSUE {tid}\nIMAGES (page_seq, page_id, page box) "
            "and OCR DRAFT rows:\n" + imgs)


def run(mode, ids):
    for tid in ids:
        W = os.path.join(T, mode, tid)
        prompt = build_prompt(mode, tid, W)
        open(os.path.join(W, "prompt.txt"), "w").write(prompt)
        cmd = ["claude", "-p", prompt, "--agent", "scan-worker", "--strict-mcp-config", "--permission-mode", "dontAsk",
               "--settings", os.path.join(L.ROOT, ".claude", "headless-settings.json"), "--model", "opus",
               "--output-format", "stream-json", "--verbose"]
        t0 = time.time()
        r = subprocess.run(cmd, capture_output=True, text=True, cwd=L.ROOT, timeout=1800)
        open(os.path.join(W, "stream.jsonl"), "w").write(r.stdout)
        res = [json.loads(x) for x in r.stdout.splitlines() if x.startswith("{") and '"type":"result"' in x.replace(" ", "")]
        res = res[-1] if res else {}
        u = res.get("usage") or {}
        rec = dict(issue=tid, mode=mode, seconds=round(time.time() - t0), turns=res.get("num_turns"),
                   cost_usd=res.get("total_cost_usd"), usage=u, modelUsage=res.get("modelUsage"),
                   result=(res.get("result") or "")[-3000:], rc=r.returncode)
        if mode in ("ocrcheck", "prevdiff"):
            rec["built"] = build_issue(tid, W, res.get("result") or "")
        if mode in ("textreply", "textreply_q"):
            rec["built"] = write_text_issue(tid, W, res.get("result") or "")
        json.dump(rec, open(os.path.join(W, "run.json"), "w"), indent=1)
        print(tid, mode, rec["seconds"], "s", rec["turns"], "turns", "out", u.get("output_tokens"), "in",
              u.get("input_tokens"), "cache_r", u.get("cache_read_input_tokens"), "cache_w",
              u.get("cache_creation_input_tokens"), "$", rec["cost_usd"], flush=True)


def write_text_issue(tid, W, text):
    m = re.search(r"\{.*\}", text, re.S)
    try:
        j = json.loads(m.group(0))
    except Exception as e:
        return f"reply unreadable: {e}"
    base = json.load(open(os.path.join(W, "out", "issue.json")))
    for k in ("pages_checked", "reports", "notes"):
        base[k] = j.get(k, base.get(k))
    json.dump(base, open(os.path.join(W, "out", "issue.json"), "w"), indent=1)
    return f"{len(base['reports'])} reports"


def build_issue(tid, W, text):
    m = re.search(r"\{.*\}", text, re.S)
    try:
        patch = json.loads(m.group(0))
    except Exception as e:
        return f"patch unreadable: {e}"
    drafts = json.load(open(os.path.join(W, "drafts.json")))
    base = json.load(open(os.path.join(W, "out", "issue.json")))
    reps = []
    for r in patch.get("reports") or []:
        rows = []
        if not r.get("distant"):
            ids = [str(i) for i in (r.get("keep") or [])] + [str(i) for i in (r.get("fix") or {}) if str(i) not in
                                                             {str(x) for x in (r.get("keep") or [])}]
            ids = sorted(set(ids), key=lambda s: int(s) if s.isdigit() else 0)
            for i in ids:
                d = drafts.get(i)
                if not d:
                    continue
                row = {"section": d.get("section"), "commodity_text": d["commodity_text"], "grade_text": d.get("grade_text"),
                       "price_text": d["price_text"], "per_text": d.get("per_text"), "side": d.get("side") or "unspecified",
                       "legible": d.get("legible", True)}
                row.update((r.get("fix") or {}).get(i) or {})
                rows.append(row)
            for a in r.get("add") or []:
                row = {"section": None, "commodity_text": None, "grade_text": None, "price_text": None,
                       "per_text": None, "side": "unspecified", "legible": True}
                row.update(a); rows.append(row)
        reps.append({k: r.get(k) for k in ("page_seq", "bbox", "distant", "heading", "market_place", "date_text",
                                           "source_text", "note")} | {"rows": rows})
    base["reports"] = reps
    base["pages_checked"] = sorted({z["page_seq"] for z in json.load(open(os.path.join(W, "zooms.json")))})
    base["notes"] = patch.get("notes")
    json.dump(base, open(os.path.join(W, "out", "issue.json"), "w"), indent=1)
    return f"{len(reps)} reports, {sum(len(r['rows']) for r in reps)} rows"


def score():
    import market_local_test as MT
    out = []
    for mode in ("normal", "textreply", "ocrcheck", "prevdiff", "textreply_q"):
        d = os.path.join(T, mode)
        if not os.path.isdir(d):
            continue
        for tid in sorted(os.listdir(d)):
            W = os.path.join(d, tid)
            if not os.path.exists(os.path.join(W, "run.json")):
                continue
            run_ = json.load(open(os.path.join(W, "run.json")))
            rp = os.path.join(REF, tid + ".json")
            # issues outside the 13-issue test set: the queue's own (normal) reading stands in for the reference
            ref = json.load(open(rp if os.path.exists(rp) else os.path.join(L.RES, tid, "issue.json")))
            got = json.load(open(os.path.join(W, "out", "issue.json")))
            v = subprocess.run([sys.executable, "-I", os.path.join(L.ROOT, "scripts/markets/validate_local.py"),
                                os.path.join(W, "params.json"), os.path.join(W, "out")], capture_output=True, text=True)
            R, G = collections.Counter(MT.rows_of(ref)), collections.Counter(MT.rows_of(got))
            matched = sum((R & G).values())
            rc = collections.Counter(k for k, _ in (R - G).elements()); gc = collections.Counter(k for k, _ in (G - R).elements())
            differs = sum((rc & gc).values())
            # looser: same printed price on a row whose commodity matches (grade ignored)
            Rp = collections.Counter((k.split("|")[0], p) for k, p in R.elements())
            Gp = collections.Counter((k.split("|")[0], p) for k, p in G.elements())
            u = run_.get("usage") or {}
            out.append(dict(issue=tid, mode=mode, valid=v.returncode == 0, ref_rows=sum(R.values()), got_rows=sum(G.values()),
                            matched=matched, differs=differs, missed=sum(R.values()) - matched - differs,
                            extra=sum(G.values()) - matched - differs, price_matched_ignoring_grade=sum((Rp & Gp).values()),
                            drafts=len(json.load(open(os.path.join(W, "drafts.json")))) if mode in ("ocrcheck", "prevdiff") else None,
                            reference="test reference" if os.path.exists(rp) else "queue reading",
                            output_tokens=u.get("output_tokens"), input_tokens=u.get("input_tokens"),
                            cache_read=u.get("cache_read_input_tokens"), cache_write=u.get("cache_creation_input_tokens"),
                            cost_usd=run_.get("cost_usd"), turns=run_.get("turns"), seconds=run_.get("seconds")))
    for o in out:
        print(o)
    json.dump(out, open(os.path.join(L.OUT, "ocr_check_trial.json"), "w"), indent=1)


if __name__ == "__main__":
    c = sys.argv[1]
    if c == "prepare":           # prepare [--mode M] ID ...  (re-creates that mode's work dirs)
        a = sys.argv[2:]
        if a and a[0] == "--mode":
            prepare(a[2:], (a[1],))
        else:
            prepare(a)
    elif c == "prepare_from":     # prepare_from MODE ID SRC_DIR [PREV_ID]
        prepare_from(sys.argv[3], sys.argv[4], sys.argv[2])
        if len(sys.argv) > 5:
            json.dump({"prev": sys.argv[5]}, open(os.path.join(T, sys.argv[2], sys.argv[3], "prev_issue.json"), "w"))
    elif c == "run":
        run(sys.argv[2], sys.argv[3:])
    elif c == "score":
        score()
