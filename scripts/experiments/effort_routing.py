"""Effort sweep and size routing for the local-market reader (single-shot, no local/distant call).

Owner's hypothesis (2026-12-09): most reader errors are omissions, Opus's edge may come from thinking longer, and big
crops with many items need more thinking. This script tests it on the 13 adjudicated issues of adjudication.md and on
a validation set of queue-state issues whose two readers agree.

Reader = no_local_call.py's prompt and message (every report transcribed with its market town; local/distant decided
afterwards; scored against the adjudicated reference's local rows, label splits counted right), one call per issue,
no tools; only --model and --effort change. One automatic retry on an invalid file (as no_local_call.py).

  python3 scripts/experiments/effort_routing.py run MODEL EFFORT REP [--set main|val] [--par 4]
  python3 scripts/experiments/effort_routing.py nudge MODEL EFFORT REP [--set main|val] [--all]
  python3 scripts/experiments/effort_routing.py score            -> output/cost_tests/effort_routing_results.json

Runs: work/cost_tests/effort/<set>/<model>_<effort>_r<rep>/<tid>.json (gitignored). The medium-effort runs of
no_local_call.py (same prompt and command) are reused as <model>_medium_r<rep> (copied from
work/cost_tests/nolocal_adjcopy/).
"""
import argparse, concurrent.futures as cf, json, re, shutil, sys, collections
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "experiments"))
import no_local_call as nl  # noqa: E402
import cheap_models as cm  # noqa: E402

E = ROOT / "work" / "cost_tests" / "effort"
KITS = {"main": nl.KIT, "val": ROOT / "work" / "model_tests" / "market_local" / "effort_val"}
OUT = ROOT / "output" / "cost_tests" / "effort_routing_results.json"
PRICE = {"opus": (4, 20), "sonnet": (2, 10), "haiku": (0.10, 0.50)}   # $/M in, out (list)


def ids_of(s):
    if s == "main":
        return nl.IDS
    return sorted(p.name for p in KITS["val"].iterdir() if (p / "zooms.json").exists())


def cmd_for(model, effort):
    c, cwd = cm.single_cmd("local", model)
    c[c.index("--effort") + 1] = effort
    return c, cwd


def run_one(s, model, effort, rep, tid):
    A = E / s / f"{model}_{effort}_r{rep}"
    A.mkdir(parents=True, exist_ok=True)
    out = A / f"{tid}.json"
    if out.exists() and json.load(open(out)).get("done"):
        return tid, "cached"
    nl.KIT = KITS[s]
    c = nl.content(tid)
    cmd, cwd = cmd_for(model, effort)
    msg = json.dumps({"type": "user", "message": {"role": "user", "content": c}}) + "\n"
    rec = cm.claude(cmd, cwd, A / f"{tid}.jsonl", stdin=msg)
    rec["first_text"] = rec.get("text")
    errs, _ = nl.validate(rec.get("text"), tid)
    rec["first_errors"] = errs
    cost = rec.get("cost") or 0
    usage = [rec.get("usage") or {}]
    if errs:
        c2 = c + [{"type": "text", "text": "Your earlier reply:\n----\n" + (rec.get("text") or "").strip() + "\n----\n"
                   + nl.RETRY.format(errs="\n".join("- " + e for e in errs[:20]))}]
        msg2 = json.dumps({"type": "user", "message": {"role": "user", "content": c2}}) + "\n"
        rec2 = cm.claude(cmd, cwd, A / f"{tid}.retry.jsonl", stdin=msg2)
        errs2, _ = nl.validate(rec2.get("text"), tid)
        rec.update(retry_cost=rec2.get("cost") or 0, text=rec2.get("text"), retry_errors=errs2)
        cost += rec2.get("cost") or 0
        usage.append(rec2.get("usage") or {})
    rec.update(model=model, effort=effort, rep=rep, id=tid, total_cost=cost, done=True, retried=bool(errs),
               invalid=bool(nl.validate(rec.get("text"), tid)[0]),
               out_tokens=sum(u.get("output_tokens") or 0 for u in usage),
               think_tokens=sum((u.get("output_tokens_details") or {}).get("thinking_tokens") or 0 for u in usage))
    json.dump(rec, open(out, "w"), indent=1, ensure_ascii=False)
    return tid, f"${cost:.4f} out={rec['out_tokens']} think={rec['think_tokens']} retried={bool(errs)} inv={rec['invalid']}"


def run(a):
    ids = a.only or ids_of(a.set)
    with cf.ThreadPoolExecutor(a.par) as ex:
        for tid, st in ex.map(lambda t: run_one(a.set, a.model, a.effort, a.rep, t), ids):
            print(a.set, a.model, a.effort, a.rep, tid, st, flush=True)


def import_medium():
    """no_local_call.py's medium runs -> <model>_medium_r<rep> (same prompt, same command)"""
    src = ROOT / "work" / "cost_tests" / "nolocal_adjcopy"
    for d in sorted(src.glob("*_r*")):
        model, rep = d.name.split("_r")
        A = E / "main" / f"{model}_medium_r{rep}"
        if A.exists():
            continue
        A.mkdir(parents=True)
        for f in d.glob("*.json"):
            rec = json.load(open(f))
            u, ot, tt = rec.get("usage") or {}, 0, 0
            ot += u.get("output_tokens") or 0
            tt += (u.get("output_tokens_details") or {}).get("thinking_tokens") or 0
            rp = d / f"{f.stem}.retry.jsonl"
            if rec.get("retried") and rp.exists():
                r = cm.parse_stream(rp)[0] or {}
                ru = r.get("usage") or {}
                ot += ru.get("output_tokens") or 0
                tt += (ru.get("output_tokens_details") or {}).get("thinking_tokens") or 0
            rec.update(effort="medium", out_tokens=ot, think_tokens=tt, imported_from=str(f.relative_to(ROOT)))
            json.dump(rec, open(A / f.name, "w"), indent=1, ensure_ascii=False)


# ---------------------------------------------------------------- size predictors and OCR line counts
PRICE_TOK = re.compile(r"^\$?\d{1,3}([.,]\d{1,2})?[¼½¾]?$|^\d{1,3}[@a-z]{0,2}\d{1,3}$|@|^\d+[¼½¾]$")
NUM = re.compile(r"\d")


def alto_lines(path):
    """[(x0,y0,x1,y1 as page fractions, [words])] for every TextLine of an ALTO file"""
    root = ET.parse(path).getroot()
    ns = {"a": root.tag.split("}")[0].strip("{")} if root.tag.startswith("{") else {}
    q = (lambda t: f"a:{t}") if ns else (lambda t: t)
    page = root.find(f".//{q('Page')}", ns)
    W, H = float(page.get("WIDTH")), float(page.get("HEIGHT"))
    out = []
    for tl in root.iter(f"{{{ns['a']}}}TextLine" if ns else "TextLine"):
        x, y = float(tl.get("HPOS")), float(tl.get("VPOS"))
        w, h = float(tl.get("WIDTH")), float(tl.get("HEIGHT"))
        words = [s.get("CONTENT") or "" for s in tl if s.tag.endswith("String")]
        out.append(((x / W, y / H, (x + w) / W, (y + h) / H), words))
    return out


def price_like(w):
    w = w.strip(".,;:'\"-*|")
    return bool(w) and (bool(PRICE_TOK.search(w)) or (sum(ch.isdigit() for ch in w) >= 2 and
                                                       sum(ch.isdigit() for ch in w) >= 0.6 * len(w)))


def ocr_counts(kit, tid):
    """price-like tokens and lines with a price-like token, in the OCR of the pre-located regions (zoom boxes)"""
    zs = json.load(open(kit / tid / "zooms.json"))
    toks = lines = 0
    by_box = []
    for z in zs:
        if z["kind"] != "zoom":
            continue
        al = kit / tid / "alto" / f"{z['page_id']}.xml"
        if not al.exists():
            continue
        b = z["box"]
        n_t = n_l = 0
        for (x0, y0, x1, y1), words in alto_lines(al):
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            if b[0] <= cx <= b[2] and b[1] <= cy <= b[3]:
                k = sum(price_like(w) for w in words)
                n_t += k
                n_l += k > 0
        toks += n_t
        lines += n_l
        by_box.append(dict(page=z["page_seq"], box=b, tokens=n_t, lines=n_l))
    return toks, lines, by_box


def size_of(kit, tid):
    from PIL import Image
    zs = json.load(open(kit / tid / "zooms.json"))
    px = 0
    for z in zs:
        with Image.open(z["path"]) as im:
            px += im.size[0] * im.size[1]
    t, l, bb = ocr_counts(kit, tid)
    return dict(crops=len(zs), mpx=round(px / 1e6, 2), ocr_price_tokens=t, ocr_price_lines=l, ocr_boxes=bb)


# ---------------------------------------------------------------- validation set: queue-state issues read twice
QS = "origin/queue-state"


def canon_price(v):
    return re.sub(r"[^0-9/?]", "", v or "")


def local_rows(issue):
    return [(nl.norm(w.get("commodity_text")) + "|" + nl.norm(w.get("grade_text")), canon_price(w.get("price_text")))
            for r in issue.get("reports") or [] if not r.get("distant") for w in r.get("rows") or []]


def agree(A, B):
    """greedy match of two row lists: same canonical price and the same label (no_local_call.label_same)"""
    used, both = set(), []
    for a in A:
        for j, b in enumerate(B):
            if j not in used and a[1] == b[1] and (a[0] == b[0] or nl.label_same(a[0], b[0])):
                used.add(j); both.append(a); break
    return both


def select(a):
    """candidates: issues with a replicate (_R) where both readers give local rows; agreement stats per issue"""
    import subprocess
    git = ["git", "-C", str(ROOT), ]
    dirs = subprocess.run(git + ["ls-tree", "-d", "--name-only", QS, "results/market_local/"], capture_output=True,
                          text=True).stdout.split()
    reps = [d for d in dirs if d.endswith("_R")]
    specs = []
    for d in reps:
        b = d[:-2]
        t = b.split("/")[-1]
        specs += [f"{QS}:{b}/issue.json", f"{QS}:{d}/issue.json", f"{QS}:done/{t}.json", f"{QS}:done/{t}_R.json"]
    p = subprocess.run(git + ["cat-file", "--batch"], input=("\n".join(specs) + "\n").encode(), capture_output=True)
    buf, out, i = p.stdout, [], 0
    while i < len(buf):
        nl_ = buf.index(b"\n", i)
        hdr = buf[i:nl_].decode().split()
        if hdr[-1] == "missing":
            out.append(None); i = nl_ + 1; continue
        n = int(hdr[2]); out.append(buf[nl_ + 1:nl_ + 1 + n]); i = nl_ + 1 + n + 1
    C = []
    for k, d in enumerate(reps):
        A, B, dA, dB = out[4 * k:4 * k + 4]
        if not A or not B:
            continue
        try:
            A, B = json.loads(A), json.loads(B)
            dA, dB = json.loads(dA or b"{}"), json.loads(dB or b"{}")
        except ValueError:
            continue
        ra, rb = local_rows(A), local_rows(B)
        if not ra or not rb:
            continue
        both = agree(ra, rb)
        t = d.split("/")[-1][:-2]
        C.append(dict(id=t, year=int(re.search(r"_(\d{4})\d{4}e", t).group(1)), rows_a=len(ra), rows_b=len(rb),
                      agreed=len(both), who_a=dA.get("who"), who_b=dB.get("who"),
                      local_reports=sum(1 for r in A["reports"] if not r.get("distant") and r.get("rows"))))
    json.dump(C, open(E / "val_candidates.json", "w"), indent=1)
    print(len(C), "candidates")


def pick(a):
    """16 issues, 1880s-1910s, 2 big (>= 30 agreed rows) + 2 small (5-29) per decade, readers agree on >= 95% of the
    rows of the longer reading; seeded draw"""
    import random
    C = json.load(open(E / "val_candidates.json"))
    rnd = random.Random(20261209)
    out = []
    for dec in (1880, 1890, 1900, 1910):
        for big in (True, False):
            pool = [c for c in C if c["year"] // 10 * 10 == dec and c["agreed"] >= 0.95 * max(c["rows_a"], c["rows_b"])
                    and (c["agreed"] >= 30 if big else 5 <= c["agreed"] < 30)]
            pool.sort(key=lambda c: c["id"])
            out += rnd.sample(pool, 2)
    json.dump(out, open(E / "val_issues.json", "w"), indent=1)
    for c in out:
        print(c)


def prepare_val(a):
    """params from queue-state; prelocate + zoom pre-fetch (as the feeder does); quasi-reference = rows both readers
    agree on, in reader A's report layout"""
    import subprocess
    sys.path.insert(0, str(ROOT / "scripts" / "markets"))
    import prefetch_zooms
    V = KITS["val"]
    REFV = E / "val_ref"
    REFV.mkdir(parents=True, exist_ok=True)
    for c in json.load(open(E / "val_issues.json")):
        t = c["id"]
        W = V / t
        (W / "out").mkdir(parents=True, exist_ok=True)
        P = W / "params.json"
        if not P.exists():
            P.write_text(subprocess.run(["git", "-C", str(ROOT), "show", f"{QS}:tasks/params/{t}.json"],
                                        capture_output=True, text=True, check=True).stdout)
        if not (REFV / f"{t}.json").exists():
            A = json.loads(subprocess.run(["git", "-C", str(ROOT), "show", f"{QS}:results/market_local/{t}/issue.json"],
                                          capture_output=True, text=True, check=True).stdout)
            B = json.loads(subprocess.run(["git", "-C", str(ROOT), "show",
                                           f"{QS}:results/market_local/{t}_R/issue.json"],
                                          capture_output=True, text=True, check=True).stdout)
            rb = local_rows(B)
            used = set()
            for r in A["reports"]:
                if r.get("distant"):
                    continue
                keep = []
                for w in r.get("rows") or []:
                    k = (nl.norm(w.get("commodity_text")) + "|" + nl.norm(w.get("grade_text")),
                         canon_price(w.get("price_text")))
                    for j, b in enumerate(rb):
                        if j not in used and k[1] == b[1] and (k[0] == b[0] or nl.label_same(k[0], b[0])):
                            used.add(j); keep.append(w); break
                r["rows"] = keep
            json.dump(A, open(REFV / f"{t}.json", "w"), indent=1, ensure_ascii=False)
        if not (W / "regions.json").exists():
            r = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/markets/prelocate.py"), str(P), str(W)],
                               capture_output=True, text=True)
            if r.returncode:
                print("prelocate failed", t, r.stderr[-300:]); continue
        if not (W / "zooms.json").exists():
            z = prefetch_zooms.prefetch(str(P.resolve()), str(W.resolve()))
            if z is None:
                print("prefetch failed", t); continue
            json.dump(z, open(W / "zooms.json", "w"), indent=1)
        print(t, len(json.load(open(W / "zooms.json"))), "images", flush=True)


# ---------------------------------------------------------------- completeness check
def ocr_price_lines(kit, tid):
    """[(page_seq, cx, cy)] for OCR lines with a price-like token inside a pre-fetched zoom box (deduplicated)"""
    zs = json.load(open(kit / tid / "zooms.json"))
    seen, out = set(), []
    for z in zs:
        if z["kind"] != "zoom":
            continue
        al = kit / tid / "alto" / f"{z['page_id']}.xml"
        if not al.exists():
            continue
        b = z["box"]
        for (x0, y0, x1, y1), words in alto_lines(al):
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            if b[0] <= cx <= b[2] and b[1] <= cy <= b[3] and any(price_like(w) for w in words):
                k = (z["page_seq"], round(cx, 4), round(cy, 4))
                if k not in seen:
                    seen.add(k); out.append(k)
    return out


def completeness(kit, tid, text, r_cov=0.75, slack=2, unc_min=8, unc_frac=0.3):
    """flag a reply whose row count is well below the OCR's price lines.
    covered = OCR price lines inside one of the reader's report boxes; uncovered = the rest of the zoom boxes.
    flag 'thin': rows < r_cov * covered - slack (a found report under-transcribed);
    flag 'uncovered': uncovered >= max(unc_min, unc_frac * all lines) (a whole report or table column left out)."""
    L = ocr_price_lines(kit, tid)
    s = [k for k, v in KITS.items() if v == kit][0]
    reps = content_reports(s, tid, text)[0] or []
    rows = sum(len(r["rows"]) for r in reps)

    def inside(l, r):
        b = r["bbox"]
        return len(b) == 4 and r["page_seq"] == l[0] and b[0] - .01 <= l[1] <= b[2] + .01 and b[1] - .01 <= l[2] <= b[3] + .01
    cov = sum(1 for l in L if any(inside(l, r) for r in reps))
    unc = len(L) - cov
    flags = []
    if rows < r_cov * cov - slack:
        flags.append("thin")
    if unc >= max(unc_min, unc_frac * len(L)):
        flags.append("uncovered")
    return dict(rows=rows, ocr_lines=len(L), covered=cov, uncovered=unc, flags=flags)


NUDGE = ("Your reply above returned {rows} price rows. A rough OCR count finds about {lines} lines with prices in "
         "these images{unc}. Market reports are easy to leave incomplete: look again at EVERY image, every report "
         "and every column of every table, and list EVERY printed price line, including lines you skipped. Do not "
         "add anything that is not printed. Reply again with the COMPLETE lines for this issue (all reports, the "
         "ones you had plus any you missed), in the same format, and nothing else.")


def nudge_one(s, arm, tid, force):
    A = E / s / arm
    N = A / "nudge"
    N.mkdir(exist_ok=True)
    out = N / f"{tid}.json"
    if out.exists():
        return tid, "cached"
    rec0 = json.load(open(A / f"{tid}.json"))
    kit = KITS[s]
    c0 = completeness(kit, tid, rec0.get("text"))
    if not (force or c0["flags"]):
        return tid, "not flagged"
    model, effort = rec0["model"], rec0["effort"]
    nl.KIT = kit
    c = nl.content(tid)
    unc = f", {c0['uncovered']} of them outside every report box you gave" if "uncovered" in c0["flags"] else ""
    c = c + [{"type": "text", "text": "Your earlier reply:\n----\n" + (rec0.get("text") or "").strip() + "\n----\n" +
              NUDGE.format(rows=c0["rows"], lines=c0["ocr_lines"], unc=unc)}]
    cmd, cwd = cmd_for(model, effort)
    msg = json.dumps({"type": "user", "message": {"role": "user", "content": c}}) + "\n"
    rec = cm.claude(cmd, cwd, N / f"{tid}.jsonl", stdin=msg)
    errs = nl.validate(rec.get("text"), tid)[0]
    u = rec.get("usage") or {}
    rec.update(id=tid, before=c0, errors=errs, invalid=bool(errs), total_cost=rec.get("cost") or 0,
               out_tokens=u.get("output_tokens") or 0,
               think_tokens=(u.get("output_tokens_details") or {}).get("thinking_tokens") or 0)
    json.dump(rec, open(out, "w"), indent=1, ensure_ascii=False)
    return tid, f"${rec['total_cost']:.4f} flags={c0['flags']} inv={bool(errs)}"


def nudge(a):
    arm = f"{a.model}_{a.effort}_r{a.rep}"
    ids = a.only or ids_of(a.set)
    nl.KIT = KITS[a.set]
    with cf.ThreadPoolExecutor(a.par) as ex:
        for tid, st in ex.map(lambda t: nudge_one(a.set, arm, t, a.all), ids):
            print(a.set, arm, "nudge", tid, st, flush=True)


# ---------------------------------------------------------------- scoring
def targets():
    """ADJ for the main set (adjudicated) and the validation set (rows both readers agree on)"""
    nl.ADJ, changes = nl.adjudicated()
    REFV = E / "val_ref"
    for f in REFV.glob("*.json") if REFV.exists() else []:
        ref = json.load(open(f))
        nl.ADJ[f.stem] = [dict(key=nl.norm(w.get("commodity_text")) + "|" + nl.norm(w.get("grade_text")),
                               val=nl.norm(w.get("price_text")), rep=ri)
                          for ri, r in enumerate(ref["reports"]) if not r.get("distant") for w in r["rows"]]
    return changes


def score_issue(s, tid, text, lumber):
    nl.mlt.REF = (ROOT / "output" / "market_local_model_test_reference") if s == "main" else E / "val_ref"
    return nl.score_text(text, tid, nl.target_of(tid, lumber), lumber)


def repair(kit, tid, reps):
    """content repair, for scoring what the reader read rather than its form:
    - page_seq: a report on a page with no image is put on the page of the image whose box holds its centre
      (Sonnet often writes the IMAGE number as page_seq); else, if page_seq == k for image k, on image k's page;
    - an inverted bbox is put in order;
    - rows without commodity or price are dropped."""
    zs = json.load(open(kit / tid / "zooms.json"))
    pages = {z["page_seq"] for z in zs}
    fixed = 0
    for r in reps:
        b = r["bbox"]
        if len(b) == 4:
            r["bbox"] = b = [min(b[0], b[2]), min(b[1], b[3]), max(b[0], b[2]), max(b[1], b[3])]
        if r["page_seq"] not in pages:
            cx, cy = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) if len(b) == 4 else (-1, -1)
            hit = [z for z in zs if z["kind"] == "zoom" and z["box"][0] <= cx <= z["box"][2] and
                   z["box"][1] <= cy <= z["box"][3]]
            if len(hit) >= 1:
                r["page_seq"] = hit[0]["page_seq"]; fixed += 1
            elif 1 <= r["page_seq"] <= len(zs):
                r["page_seq"] = zs[r["page_seq"] - 1]["page_seq"]; fixed += 1
        r["rows"] = [w for w in r["rows"] if w.get("commodity_text") and w.get("price_text")]
    return fixed


def content_reports(s, tid, text):
    t = re.sub(r"(?m)^R\t(\d+)\t([\d.]+)\t([\d.]+)\t([\d.]+)\t([\d.]+)\t", r"R\t\1\t\2 \3 \4 \5\t",
               cm.strip_conf(nl.ow.clean(text or ""))[0])     # bbox written with TABs
    if nl.validate(text, tid)[0]:           # only an invalid reply is re-aligned (the fix can misplace valid rows)
        t = nl.ow.local_tsv_fix(t)
    reps = nl.reports_of(t, tid)
    if reps is None:
        return None, 0
    return reps, repair(KITS[s], tid, reps)


def score_content(s, tid, text, lumber):
    """rows as read: TAB shifts re-aligned (openweight_test.local_tsv_fix), page/bbox repaired, invalid rows dropped, an otherwise invalid file still scored"""
    nl.mlt.REF = (ROOT / "output" / "market_local_model_test_reference") if s == "main" else E / "val_ref"
    tg = nl.target_of(tid, lumber)
    reps, fx = content_reports(s, tid, text)
    if reps is None:
        return dict(target=len(tg), matched=0, missed=len(tg), invalid=True, page_fixed=0)
    out = score_all_rows(tg, nl.reader_rows(reps, tid, lumber))
    out.update(invalid=False, page_fixed=fx)
    return out


STOP = {"per", "lb", "lbs", "bu", "bushel", "gross", "gal", "gallon", "doz", "dozen", "cwt", "ton", "no", "the", "and",
        "grain", "produce", "retail", "prices", "buying", "selling", "paid", "market", "markets"}


def label_loose(a, b):
    """same row under a different label layout: a section or unit word added, words reordered ('wheat|milling' vs
    'grain|millingwheat'), a one-letter typo. Used only together with the same digits in the price."""
    if nl.label_same(a, b):
        return True
    x, y = a.replace("|", ""), b.replace("|", "")
    for w in sorted(STOP, key=len, reverse=True):
        x2, y2 = x.replace(w, ""), y.replace(w, "")
        if len(x2) >= 3 and len(y2) >= 3:
            x, y = x2, y2
    if not x or not y:
        return False
    if x in y or y in x or sorted(x) == sorted(y):
        return True
    return False


def score_all_rows(target, rows):
    """local/distant call ignored: target rows are matched against EVERY transcribed row (exact, then label split),
    whatever report the reader put it in (reader boxes are often off by a few lines, so box mapping loses whole
    reports). Same label, other price (differ) is paired only with rows not in a report that maps to a reference
    distant report; extras are counted the same way."""
    T, M = [dict(t) for t in target], [dict(w) for w in rows]
    used_t, used_m = set(), set()

    def pair(cond, pool):
        n = 0
        for i in pool:
            if i in used_m:
                continue
            for j, t in enumerate(T):
                if j not in used_t and cond(t, M[i]):
                    used_t.add(j); used_m.add(i); n += 1
                    break
        return n
    allm = range(len(M))
    loc = [i for i in allm if M[i]["bucket"] == "local"]
    exact = pair(lambda t, m: t["key"] == m["key"] and t["val"] == m["val"], allm)
    lab = pair(lambda t, m: t["val"] == m["val"] and nl.label_same(t["key"], m["key"]), allm)
    loose = pair(lambda t, m: canon_price(t["val"]) == canon_price(m["val"]) and canon_price(t["val"]) and
                 label_loose(t["key"], m["key"]), allm)
    differ = pair(lambda t, m: t["key"] == m["key"] or label_loose(t["key"], m["key"]), loc)
    missed = [T[j] for j in range(len(T)) if j not in used_t]
    extra = [M[i] for i in loc if i not in used_m]
    return dict(target=len(T), matched=exact + lab + loose, exact=exact, label_split=lab, loose=loose, differ=differ,
                missed=len(missed),
                extra=len(extra), nonlocal_rows=sum(1 for w in M if w["bucket"] == "nonlocal"),
                missed_rows=[(t["key"], t["val"]) for t in missed], extra_rows=[(m["key"], m["val"]) for m in extra])


def score(a):
    changes = targets()
    R = dict(adjudicated_changes=changes, sizes={}, arms={})
    for s in ("main", "val"):
        if not KITS[s].exists() or not (E / s).exists():
            continue
        ids = ids_of(s)
        nl.KIT = KITS[s]
        R["sizes"][s] = {}
        for t in ids:
            z = size_of(KITS[s], t)
            z["ref_rows"] = len(nl.target_of(t, False))
            z["ref_rows_lumber_in"] = len(nl.target_of(t, True))
            R["sizes"][s][t] = z
        for A in sorted((E / s).glob("*_r*")):
            recs = {t: json.load(open(A / f"{t}.json")) for t in ids if (A / f"{t}.json").exists()}
            if len(recs) < len(ids):
                continue
            arm = dict(model=recs[ids[0]]["model"], effort=recs[ids[0]]["effort"], rep=recs[ids[0]]["rep"],
                       cost_per_issue=sum(r["total_cost"] for r in recs.values()) / len(ids),
                       out_tokens=sum(r.get("out_tokens", 0) for r in recs.values()),
                       think_tokens=sum(r.get("think_tokens", 0) for r in recs.values()),
                       retries=sum(bool(r.get("retried")) for r in recs.values()))
            for lumber in ((True, False) if s == "main" else (False,)):
                L = "lumber_in" if lumber else "lumber_out"
                per = {}
                for t, r in recs.items():
                    per[t] = score_issue(s, t, r["text"], lumber)
                    per[t].update(cost=r["total_cost"], out_tokens=r.get("out_tokens", 0),
                                  think_tokens=r.get("think_tokens", 0))
                    if L == "lumber_out" or s == "main" and L == "lumber_in":
                        per[t]["check"] = completeness(KITS[s], t, r["text"])
                arm[L] = dict(totals=nl.tot(per), per_issue=per)
                perc = {t: score_content(s, t, r["text"], lumber) for t, r in recs.items()}
                arm[L + "_content"] = dict(totals=nl.tot(perc), per_issue=perc,
                                           page_fixed=sum(p["page_fixed"] for p in perc.values()))
                # completeness re-read: the nudged reply replaces the first for issues that were re-read and valid
                Nd = A / "nudge"
                if Nd.exists():
                    per2, extra_cost, n_re = {}, 0, 0
                    for t in ids:
                        f = Nd / f"{t}.json"
                        if f.exists():
                            nr = json.load(open(f))
                            extra_cost += nr["total_cost"]
                            n_re += 1
                            if not nr["invalid"]:     # an invalid re-read is discarded (the first reply stands)
                                per2[t] = score_content(s, t, nr["text"], lumber)
                                per2[t]["renudged"] = True
                                continue
                        per2[t] = perc[t]
                    arm[L + "_nudged"] = dict(totals=nl.tot(per2), per_issue=per2, reread=n_re,
                                              extra_cost_per_issue=extra_cost / len(ids),
                                              forced=any(not json.load(open(Nd / f"{t}.json"))["before"]["flags"]
                                                         for t in ids if (Nd / f"{t}.json").exists()))
            arm["texts"] = {t: r["text"] for t, r in recs.items()}
            R["arms"][f"{s}/{A.name}"] = arm
    json.dump(R, open(OUT, "w"), indent=1, ensure_ascii=False)
    for name, v in R["arms"].items():
        for L in ("lumber_out", "lumber_out_content", "lumber_in_content", "lumber_out_nudged", "lumber_in_nudged"):
            if L in v:
                t = v[L]["totals"]
                print(f"{name:28} {L:18} {t['matched']}/{t['target']} differ {t['differ']} missed {t['missed']} "
                      f"extra {t['extra']} inv {t['invalid_files']} ${v['cost_per_issue']:.4f} "
                      f"out {v['out_tokens']} think {v['think_tokens']}"
                      + (f" +${v[L]['extra_cost_per_issue']:.4f} reread {v[L]['reread']}" if "nudged" in L else ""))


# ---------------------------------------------------------------- tables for effort_routing.md
def tables(a):
    R = json.load(open(OUT))
    for s in ("main", "val"):
        arms = sorted((k for k in R["arms"] if k.startswith(s + "/")),
                      key=lambda k: (R["arms"][k]["model"], ["low", "medium", "high", "xhigh"].index(R["arms"][k]["effort"]),
                                     R["arms"][k]["rep"]))
        if not arms:
            continue
        ids = sorted(R["sizes"][s])
        n = len(ids)
        print(f"\n### {s}: {n} issues")
        print("| model | effort | run | strict matched | content matched | misread (differ) | missed | extra | "
              "invalid files (strict) | page numbers repaired | $/issue | output tok/issue | thinking tok/issue |")
        print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for k in arms:
            v = R["arms"][k]
            st, ct = v["lumber_out"]["totals"], v["lumber_out_content"]["totals"]
            print(f"| {v['model']} | {v['effort']} | {v['rep']} | {st['matched']}/{st['target']} | **{ct['matched']}** | "
                  f"{ct['differ']} | {ct['missed']} | {ct['extra']} | {st['invalid_files']} | "
                  f"{v['lumber_out_content']['page_fixed']} | {v['cost_per_issue']:.4f} | {v['out_tokens'] / n:.0f} | "
                  f"{v['think_tokens'] / n:.0f} |")
        if s == "main":
            print("\nlumber list in scope (247 rows), content:")
            for k in arms:
                v = R["arms"][k]; ct = v["lumber_in_content"]["totals"]
                print(f"| {v['model']} | {v['effort']} | {v['rep']} | {v['lumber_in']['totals']['matched']}/247 | "
                      f"**{ct['matched']}**/247 | {ct['differ']} | {ct['missed']} | {ct['extra']} |")
        print("\nper issue (content: missed/misread; strict missed in brackets when different):")
        hdr = ["issue", "crops", "Mpx", "OCR price tokens", "OCR price lines", "ref rows"] + \
            [f"{R['arms'][k]['model'][0].upper()} {R['arms'][k]['effort']} {R['arms'][k]['rep']}" for k in arms]
        print("| " + " | ".join(hdr) + " |\n|" + "---|" * len(hdr))
        for t in sorted(ids, key=lambda t: R["sizes"][s][t]["ref_rows"]):
            z = R["sizes"][s][t]
            cells = []
            for k in arms:
                c = R["arms"][k]["lumber_out_content"]["per_issue"][t]
                st = R["arms"][k]["lumber_out"]["per_issue"][t]
                x = f"{c['missed']}/{c.get('differ', 0)}"
                if st["missed"] != c["missed"]:
                    x += f" ({'I' if st.get('invalid') else ''}{st['missed']})"
                cells.append(x)
            print(f"| {t[3:]} | {z['crops']} | {z['mpx']} | {z['ocr_price_tokens']} | {z['ocr_price_lines']} | "
                  f"{z['ref_rows']} | " + " | ".join(cells) + " |")
        print("\nre-read (completeness nudge):")
        for k in arms:
            v = R["arms"][k]
            if "lumber_out_nudged" in v:
                b, c = v["lumber_out_content"]["totals"], v["lumber_out_nudged"]["totals"]
                extra = f" lumber in: {v['lumber_in_content']['totals']['matched']} -> {v['lumber_in_nudged']['totals']['matched']}" \
                    if "lumber_in_nudged" in v else ""
                print(f"| {k} | re-read {v['lumber_out_nudged']['reread']} | forced {v['lumber_out_nudged']['forced']} | "
                      f"{b['matched']} -> {c['matched']} | missed {b['missed']} -> {c['missed']} | differ {b['differ']} -> "
                      f"{c['differ']} | extra {b['extra']} -> {c['extra']} | +${v['lumber_out_nudged']['extra_cost_per_issue']:.4f}/issue |{extra}")


def size_table(a):
    """miss and misread rates on small vs big issues, by model x effort (both sets pooled, runs pooled)"""
    R = json.load(open(OUT))
    Z = {(s, t): z for s in R["sizes"] for t, z in R["sizes"][s].items()}
    groups = collections.defaultdict(list)
    for k, v in R["arms"].items():
        groups[(v["model"], v["effort"])].append(k)

    def rank(xs):
        o = sorted(range(len(xs)), key=lambda i: xs[i]); r = [0] * len(xs)
        for j, i in enumerate(o):
            r[i] = j
        return r

    def spearman(x, y):
        rx, ry = rank(x), rank(y); n = len(x)
        mx, my = sum(rx) / n, sum(ry) / n
        c = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
        d = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** .5
        return c / d if d else 0
    keys = [k for k in Z if Z[k]["ref_rows"] > 0]
    for pr in ("crops", "mpx", "ocr_price_tokens", "ocr_price_lines"):
        print(f"spearman(ref_rows, {pr}) over {len(keys)} issues with local rows: "
              f"{spearman([Z[k]['ref_rows'] for k in keys], [Z[k][pr] for k in keys]):.2f}")
    for cut_name, cut in (("ref rows", lambda z: z["ref_rows"] >= 30), ("OCR price lines", lambda z: z["ocr_price_lines"] >= 50)):
        print(f"\nbig = {cut_name} {'>= 30' if cut_name == 'ref rows' else '>= 50'}: "
              f"{sum(cut(Z[k]) for k in keys)} big, {sum(not cut(Z[k]) for k in keys)} small issues")
        print("| model | effort | runs | small: missed | small: misread | small rows | big: missed | big: misread | big rows | big: missed % | $/issue |")
        print("|---|---|---|---|---|---|---|---|---|---|---|")
        for (m, e), arms in sorted(groups.items(), key=lambda x: (x[0][0], ["low", "medium", "high", "xhigh"].index(x[0][1]))):
            c = collections.Counter(); cost = []
            runs = collections.Counter(k.split("/")[0] for k in arms)
            for k in arms:
                s = k.split("/")[0]
                v = R["arms"][k]
                cost.append(v["cost_per_issue"])
                for t, p in v["lumber_out_content"]["per_issue"].items():
                    if Z[(s, t)]["ref_rows"] == 0:
                        continue
                    b = "big" if cut(Z[(s, t)]) else "small"
                    c[b + "m"] += p["missed"]; c[b + "d"] += p.get("differ", 0); c[b + "n"] += p["target"]
            print(f"| {m} | {e} | {dict(runs)} | {c['smallm']} | {c['smalld']} | {c['smalln']} | {c['bigm']} | {c['bigd']} | "
                  f"{c['bign']} | {100 * c['bigm'] / max(c['bign'], 1):.1f} | {sum(cost) / len(cost):.4f} |")


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    for n in ("run", "nudge"):
        r = sp.add_parser(n); r.add_argument("model"); r.add_argument("effort"); r.add_argument("rep", type=int)
        r.add_argument("--set", default="main"); r.add_argument("--par", type=int, default=4)
        r.add_argument("--only", nargs="*"); r.add_argument("--all", action="store_true")
    sp.add_parser("import"); sp.add_parser("select"); sp.add_parser("pick"); sp.add_parser("prepare_val"); sp.add_parser("score"); sp.add_parser("tables"); sp.add_parser("size_table"); sp.add_parser("sizes")
    a = ap.parse_args()
    if a.cmd == "run":
        run(a)
    elif a.cmd == "nudge":
        nudge(a)
    elif a.cmd == "size_table":
        size_table(a)
    elif a.cmd == "tables":
        tables(a)
    elif a.cmd == "pick":
        pick(a)
    elif a.cmd == "prepare_val":
        prepare_val(a)
    elif a.cmd == "select":
        select(a)
    elif a.cmd == "import":
        import_medium()
    elif a.cmd == "sizes":
        for s in ("main", "val"):
            if KITS[s].exists():
                for t in ids_of(s):
                    z = size_of(KITS[s], t); z.pop("ocr_boxes")
                    print(s, t, z)
    else:
        score(a)


if __name__ == "__main__":
    main()
