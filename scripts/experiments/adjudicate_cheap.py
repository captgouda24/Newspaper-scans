"""Blind adjudication of the local-market disagreements in output/cost_tests/cheap_models.md.

The reference (output/market_local_model_test_reference/) is ONE Opus reading. This script takes every row where
Sonnet single-shot or the production Opus lean reader disagreed with it (the stored row diffs in
output/cost_tests/cheap_models_results.json), finds the printed line on the page, cuts a tight high-resolution crop
from LoC, and asks a fresh Opus call (no tools, one message) which of two blind candidate readings is right.

  python3 scripts/experiments/adjudicate_cheap.py items       disputed rows -> work/adj/items.json
  python3 scripts/experiments/adjudicate_cheap.py crops       locate lines (ALTO), fetch hi-res regions, cut crops
  python3 scripts/experiments/adjudicate_cheap.py sheet       contact sheets of the crops for a visual check
  python3 scripts/experiments/adjudicate_cheap.py ask         one blind Opus call per question
  python3 scripts/experiments/adjudicate_cheap.py report      adjudication.md / .csv
  python3 scripts/experiments/adjudicate_cheap.py grade       the owner's hand-grading page (output/cost_tests/grade/)

Inputs it needs on disk: work/model_tests/market_local/combined_prod/<issue>/{params.json,alto/} (made by
`market_local_test.py prepare --dir work/model_tests/market_local/combined_prod --compact --tsv`), and, for the
models' own wording of rows, work/adj/repro_scores.json (the re-run of the two arms, made by
adjudicate_cheap_repro.py; optional; a copy is in output/cost_tests/adjudication_rerun.json).
"""
import argparse, base64, collections, concurrent.futures as cf, csv, difflib, hashlib, json, os, random, re, \
    subprocess, sys, time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "models"))
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import market_local_test as mlt  # noqa: E402
import compact_tsv  # noqa: E402

W = ROOT / "work" / "adj"
KIT = ROOT / "work" / "model_tests" / "market_local" / "combined_prod"
RES = ROOT / "output" / "cost_tests" / "cheap_models_results.json"
OUT = ROOT / "output" / "cost_tests"
GRADE = OUT / "grade"
ARMS = {"sonnet": "local/single_sonnet", "opus": "local/prior_opus"}
ARM_NAME = {"sonnet": "Sonnet single-shot", "opus": "Opus lean (production run)"}
REPRO_ARM = {"sonnet": "single:sonnet", "opus": "lean:opus"}
SEED = 20261208
norm = mlt.norm


# ------------------------------------------------------------------ items
def label_split(k1, k2):
    """same printed row, commodity/grade divided differently or a one-letter spelling difference"""
    a, b = k1.replace("|", ""), k2.replace("|", "")
    if any(w in x for x in (a, b) for w in ("cutoff", "illegible", "unknown")):
        return True     # a reader that saw the price but not its label (e.g. a zoom that cut the label off)
    if a == b or a.startswith(b) or b.startswith(a) or sorted(a) == sorted(b):
        return True
    if a.replace("no", "") == b.replace("no", ""):
        return True
    return levenshtein(a, b) <= 1


def levenshtein(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def ref_rows(tid):
    ref = json.load(open(mlt.REF / f"{tid}.json"))
    out = []
    for ri, r in enumerate(ref["reports"]):
        if r.get("distant"):
            continue
        for w in r["rows"]:
            out.append(dict(w, key=norm(w.get("commodity_text")) + "|" + norm(w.get("grade_text")),
                            val=norm(w.get("price_text")), page_seq=r["page_seq"], bbox=r["bbox"],
                            market=r.get("market_place"), report=ri))
    return out


def model_rows(model, tid):
    """the re-run's rows (raw wording), if the re-run exists"""
    f = W / "repro_scores.json"
    if not f.exists():
        return []
    d = json.load(open(f)).get(REPRO_ARM[model], {}).get(tid)
    if not d:
        return []
    t = re.sub(r"(?m)^C[\t|](sure|unsure).*$", "", re.sub(r"```\w*", "", d["text"] or ""))
    try:
        got = compact_tsv.parse(t, tid)
    except ValueError:
        return []
    out = []
    for r in got["reports"]:
        if r.get("distant"):
            continue
        for w in r["rows"]:
            out.append(dict(w, key=norm(w.get("commodity_text")) + "|" + norm(w.get("grade_text")),
                            val=norm(w.get("price_text")), page_seq=r["page_seq"], bbox=r["bbox"],
                            market=r.get("market_place")))
    return out


def label_of(w):
    s = w.get("commodity_text") or ""
    if w.get("grade_text"):
        s += ", " + w["grade_text"]
    if w.get("per_text") and norm(w["per_text"]):
        s += " (" + w["per_text"] + ")"
    return s


def pretty_key(k):
    c, g = k.split("|")
    return c + (", " + g if g else "")


def items(a):
    res = json.load(open(RES))["arms"]
    rows = []
    for model, arm in ARMS.items():
        for tid, v in res[arm]["items"].items():
            R = ref_rows(tid)
            M = model_rows(model, tid)
            used = collections.Counter()

            def find(L, k, val, tag):
                for j, w in enumerate(L):
                    if w["key"] == k and w["val"] == val and used[(tag, j)] == 0:
                        used[(tag, j)] = 1
                        return w
                return None
            ds = [list(x) for x in v["diffs"]]
            miss = [d for d in ds if d[1] is not None and d[2] is None]
            extra = [d for d in ds if d[1] is None]
            diff = [d for d in ds if d[1] is not None and d[2] is not None]
            # label-only: a missed and an extra row with the same price whose labels are the same text split differently
            pairs = []
            for m in miss[:]:
                for e in extra:
                    if e[2] == m[1] and label_split(m[0], e[0]):
                        pairs.append((m, e)); miss.remove(m); extra.remove(e); break
            for kind, lst in (("differ", diff), ("missed", miss), ("extra", extra), ("label_only", pairs)):
                for d in lst:
                    if kind == "label_only":
                        m, e = d
                        k, vref, vmod, kmod = m[0], m[1], e[2], e[0]
                    else:
                        k, vref, vmod = d
                        kmod = k
                    rw = find(R, k, vref, "R") if vref is not None else None
                    mw = find(M, kmod, vmod, "M") if vmod is not None else None
                    rows.append(dict(
                        issue=tid, model=model, kind=kind, key=k, key_model=kmod, ref_norm=vref, model_norm=vmod,
                        ref_text=(rw or {}).get("price_text"), model_text=(mw or {}).get("price_text"),
                        label=label_of(rw) if rw else (label_of(mw) if mw else LABEL_FIX.get(kmod, pretty_key(kmod))),
                        label_model=label_of(mw) if mw else LABEL_FIX.get(kmod, pretty_key(kmod)),
                        market=(rw or mw or {}).get("market"), section=(rw or mw or {}).get("section"),
                        page_seq=(rw or mw or {}).get("page_seq"), bbox=(rw or mw or {}).get("bbox"),
                        ref_legible=(rw or {}).get("legible")))
    # model raw text fallback: put the model's characters into the reference's layout when lengths match
    for r in rows:
        if r["model_norm"] is not None and not r["model_text"] and re.fullmatch(r"\d{1,2}00", r["model_norm"]) \
                and r["kind"] == "extra" and r["issue"] == "ML_sn87058333_18700825e1":
            r["model_text"] = r["model_norm"][:-2] + " 00"     # the lumber list prints dollars and cents apart
        if r["model_norm"] is not None and not r["model_text"]:
            r["model_text"] = respell(r["ref_text"], r["ref_norm"], r["model_norm"])
        if r["ref_norm"] is not None and not r["ref_text"]:
            r["ref_text"] = r["ref_norm"]
    # commodity disputes: the reference's missed row and the model's extra row are the same printed line
    for (tid, k, v), k2 in LABEL_DISPUTES.items():
        m = [r for r in rows if r["issue"] == tid and r["kind"] == "missed" and r["key"] == k and r["ref_norm"] == v]
        e = [r for r in rows if r["issue"] == tid and r["kind"] == "extra" and r["key_model"] == k2 and r["model_norm"] == v]
        for a_, b_ in zip(m, e):
            for r in (a_, b_):
                r.update(kind="label_differ", key=k, key_model=k2,
                         label=f"the commodity on the line priced {a_['ref_text']} (which word is printed?)", label_model=b_["label_model"],
                         ref_norm=f"{k}={v}", model_norm=f"{k2}={v}", ref_text=f"{a_['label']}: {a_['ref_text']}",
                         model_text=f"{b_['label_model']}: {b_['model_text']}", market=a_["market"],
                         section=a_["section"], page_seq=a_["page_seq"], bbox=a_["bbox"])
            b_["dup"] = True
    for r in rows:      # rows of the lumber list the re-run did not reproduce: same report
        if r["issue"] == LUMBER_ISSUE and r["kind"] == "extra" and not r["market"]:
            r["market"] = "Tama City"
    # questions: one per distinct (issue, row, reading A, reading B); both models can share one
    Q = {}
    for r in rows:
        if r["kind"] == "label_only":
            r["qid"] = None
            continue
        sig = (r["issue"], r["key"] if r["ref_norm"] is not None else r["key_model"], r["ref_norm"], r["model_norm"])
        if r["kind"] == "missed":
            sig = (r["issue"], r["key"], r["ref_norm"], None)
        qid = "q" + hashlib.sha1(json.dumps(sig).encode()).hexdigest()[:8]
        r["qid"] = qid
        q = Q.setdefault(qid, dict(qid=qid, issue=r["issue"], kind=r["kind"], key=sig[1], label=r["label"],
                                   market=r["market"], section=r["section"], page_seq=r["page_seq"], bbox=r["bbox"],
                                   ref=r["ref_text"], ref_norm=r["ref_norm"], alt=r["model_text"],
                                   alt_norm=r["model_norm"], models=[]))
        if r["model"] not in q["models"]:
            q["models"].append(r["model"])
        if r["kind"] == "missed" and r["model_text"] is None:
            pass
    json.dump({"rows": rows, "questions": list(Q.values())}, open(W / "items.json", "w"), indent=1, ensure_ascii=False)
    c = collections.Counter((r["model"], r["kind"]) for r in rows)
    print(dict(c))
    print(len(Q), "questions")


def respell(ref_text, ref_norm, mod_norm):
    """the model's reading written in the reference's layout (spaces, $ and decimal points), for a fair display"""
    if not ref_text or not ref_norm:
        return mod_norm
    pos, k = [], 0          # index in ref_text of each normalised character
    for n, ch in enumerate(ref_text):
        c = norm(ch)
        if len(c) == 1 and k < len(ref_norm) and c == ref_norm[k]:
            pos.append(n); k += 1
        elif c:
            return mod_norm
    if k != len(ref_norm):
        return mod_norm
    edits = {}
    for op, a1, a2, b1, b2 in difflib.SequenceMatcher(None, ref_norm, mod_norm, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        new = mod_norm[b1:b2]
        if a1 == a2:            # insertion before ref char a1
            at = pos[a1] if a1 < len(pos) else len(ref_text)
            edits.setdefault(at, ["", None])[0] += new
        else:
            for t in range(a1, a2):
                edits.setdefault(pos[t], ["", None])[1] = new if t == a1 else ""
    out = []
    for n, ch in enumerate(ref_text):
        e = edits.get(n)
        if e:
            out.append(e[0]); out.append(ch if e[1] is None else e[1])
        else:
            out.append(ch)
    if len(ref_text) in edits:
        out.append(edits[len(ref_text)][0])
    return re.sub(r"\s+", " ", "".join(out)).strip()


# wording for rows only a model had, where the re-run did not give the model's own wording
LABEL_FIX = {"hens|live": "Hens, live", "lumber|joiststuddingandtimber16foot": "Lumber, Joist, Studding and Timber 16 foot",
             "lumber|squarepickets": "Lumber, Square Pickets (per M)", "lumber|flatpickets": "Lumber, Flat Pickets",
             "lumber|joiststuddingandtimber12and14foot": "Lumber, Joist, Studding and Timber 12 and 14 foot"}
# one printed line whose COMMODITY the reference and a model read differently (same price): adjudicated as one question
LUMBER_ISSUE = "ML_sn87058333_18700825e1"     # every Sonnet extra here is the Tama City lumber dealer's price list
LABEL_DISPUTES = {("ML_sn87058333_18700825e1", "hogs|live", "7c"): "hens|live"}


# ------------------------------------------------------------------ locating lines in the OCR
def params(tid):
    return json.load(open(KIT / tid / "params.json"))


def page_of(tid, seq):
    return next(p for p in params(tid)["pages"] if int(p["page_seq"]) == int(seq))


def alto_lines(tid, page_id):
    f = KIT / tid / "alto" / f"{page_id}.xml"
    t = ET.parse(f).getroot()
    ns = {"a": t.tag.split("}")[0][1:]} if t.tag.startswith("{") else {}
    pfx = "a:" if ns else ""
    pg = t.find(f".//{pfx}Page", ns)
    PW, PH = float(pg.get("WIDTH")), float(pg.get("HEIGHT"))
    out = []
    for tl in t.iter("{%s}TextLine" % ns["a"] if ns else "TextLine"):
        words = []
        for s in tl.iter("{%s}String" % ns["a"] if ns else "String"):
            x, y, w, h = (float(s.get(k)) for k in ("HPOS", "VPOS", "WIDTH", "HEIGHT"))
            words.append(dict(t=s.get("CONTENT") or "", x0=x / PW, y0=y / PH, x1=(x + w) / PW, y1=(y + h) / PH))
        if words:
            out.append(words)
    return out


def bands(lines, box):
    """OCR words inside box, grouped into printed lines (rows of a table may be split across ALTO blocks)"""
    x0, y0, x1, y1 = box
    ws = [w for L in lines for w in L if w["x0"] >= x0 - 0.005 and w["x1"] <= x1 + 0.005
          and (w["y0"] + w["y1"]) / 2 >= y0 and (w["y0"] + w["y1"]) / 2 <= y1]
    ws.sort(key=lambda w: (w["y0"] + w["y1"]) / 2)
    out = []
    for w in ws:
        c = (w["y0"] + w["y1"]) / 2
        if out and abs(c - out[-1]["c"]) < 0.45 * max(0.002, out[-1]["h"]):
            b = out[-1]; b["w"].append(w)
            b["c"] = sum((v["y0"] + v["y1"]) / 2 for v in b["w"]) / len(b["w"])
        else:
            out.append({"c": c, "h": w["y1"] - w["y0"], "w": [w]})
    for b in out:
        b["w"].sort(key=lambda w: w["x0"])
        b["y0"] = min(w["y0"] for w in b["w"]); b["y1"] = max(w["y1"] for w in b["w"])
        b["x0"] = min(w["x0"] for w in b["w"]); b["x1"] = max(w["x1"] for w in b["w"])
        b["text"] = " ".join(w["t"] for w in b["w"])
    return out


def sim(a, b):
    return difflib.SequenceMatcher(None, a, b).ratio()


def score_band(b, label, value):
    toks = [norm(w["t"]) for w in b["w"]]
    lw = [norm(x) for x in re.split(r"[\s,.]+", label or "") if len(norm(x)) >= 3][:3]
    s = 0.0
    for x in lw:
        s += max([sim(x, t) for t in toks if t] + [0])
    if not lw:
        s += 0.3
    digits = re.sub(r"[^0-9]", "", value or "")
    if digits:
        bd = re.sub(r"[^0-9]", "", b["text"])
        best = max([sim(digits, bd[i:i + len(digits)]) for i in range(max(1, len(bd) - len(digits) + 1))] + [0])
        s += 0.8 * best
    return s


def locate(q, overrides):
    """(page_id, line box, region box) for a question"""
    tid = q["issue"]
    if q["qid"] in overrides:
        o = overrides[q["qid"]]
        p = page_of(tid, o["page_seq"])
        return p["page_id"], o["line"], o.get("region") or o["line"]
    label = q["label"].split("(")[0]
    val = q["ref"] if q["ref"] is not None else q["alt"]
    if q.get("bbox") and q.get("page_seq"):
        cands = [(q["page_seq"], q["bbox"])]
    else:       # no report box (a row only a model had, re-run not available): search every pre-fetched zoom
        cands = [(z["page_seq"], z["box"]) for z in json.load(open(KIT / tid / "zooms.json")) if z["kind"] == "zoom"]
    found = []
    for seq, bb in cands:
        p = page_of(tid, seq)
        x0, y0, x1, y1 = bb
        region = [max(0, x0 - 0.01), max(0, y0 - 0.01), min(1, x1 + 0.01), min(1, y1 + 0.01)]
        for b in bands(alto_lines(tid, p["page_id"]), region):
            found.append((score_band(b, label, val), p, region, b))
    if not found:
        p = page_of(tid, cands[0][0])
        return p["page_id"], region, region
    _, p, region, best = max(found, key=lambda t: t[0])
    if not (q.get("bbox") and q.get("page_seq")):    # a row outside any report box: use its block of lines as region
        region = [max(0, best["x0"] - 0.03), max(0, best["y0"] - 0.03), min(1, best["x1"] + 0.03), min(1, best["y1"] + 0.03)]
    h = max(0.004, best["y1"] - best["y0"])
    return p["page_id"], [region[0], best["y0"] - 0.25 * h, region[2], best["y1"] + 0.25 * h], region


# ------------------------------------------------------------------ fetching hi-res regions (LoC IIIF, rate-limited)
def fpt():
    import importlib.util
    spec = importlib.util.spec_from_file_location("fetch_page_tiles", ROOT / "scripts" / "ads" / "fetch_page_tiles.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


_F = None


def hires(tid, page_id, region):
    """the region at native resolution (capped at 2000 px), cached in work/adj/hires/"""
    global _F
    _F = _F or fpt()
    tag = "_".join(f"{v:.3f}" for v in region)
    d = W / "hires" / tid
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{page_id}_{tag}.jpg"
    if path.exists():
        return path
    P = params(tid)
    page = next(p for p in P["pages"] if p["page_id"] == page_id)
    svc, note = _F.page_service(page, str(KIT / tid / "pages"))
    if not svc:
        raise SystemExit(f"{tid} {page_id}: {note}")
    info = _F.get(f"{svc}/info.json", as_json=True)
    sc = _F.fetch_region(svc, (info["width"], info["height"]), tuple(region), str(path), label=False)
    if sc is None:
        raise SystemExit(f"fetch failed {tid} {page_id}")
    return path


def cut(src, region, box, dst, min_w=900, q=80):
    from PIL import Image
    im = Image.open(src).convert("RGB")
    rx0, ry0, rx1, ry1 = region
    fx = lambda v: round((v - rx0) / (rx1 - rx0) * im.width)
    fy = lambda v: round((v - ry0) / (ry1 - ry0) * im.height)
    b = (max(0, fx(box[0])), max(0, fy(box[1])), min(im.width, fx(box[2])), min(im.height, fy(box[3])))
    c = im.crop(b)
    if c.width < min_w:
        f = min_w / c.width
        c = c.resize((round(c.width * f), round(c.height * f)), Image.LANCZOS)
    if c.width > 1600:
        f = 1600 / c.width
        c = c.resize((round(c.width * f), round(c.height * f)), Image.LANCZOS)
    c.save(dst, quality=q, optimize=True)
    return c.size


# lines the OCR search put on the wrong line (checked by eye on the contact sheets)
OVERRIDES = {
    "qdd578f9c": {"page_seq": 3, "line": [0.36, 0.785, 0.51, 0.7925], "region": [0.36, 0.674, 0.51, 0.81]},   # Dried Apples
    "q20cf1b79": {"page_seq": 3, "line": [0.47, 0.2237, 0.59, 0.2279], "region": [0.47, 0.156, 0.59, 0.257]},  # Toledo "?, live 7c"
}


def crops(a):
    D = json.load(open(W / "items.json"))
    ov = OVERRIDES
    (W / "crops").mkdir(exist_ok=True)
    for q in D["questions"]:
        page_id, line, region = locate(q, ov)
        lh = line[3] - line[1]
        # fetch the report region with room for context
        reg = [round(max(0, region[0] - 0.005), 3), round(max(0, min(region[1], line[1] - 4 * lh) - 0.005), 3),
               round(min(1, region[2] + 0.005), 3), round(min(1, max(region[3], line[3] + 4 * lh) + 0.005), 3)]
        src = hires(q["issue"], page_id, reg)
        tight = [line[0], line[1] - 0.9 * lh, line[2], line[3] + 0.9 * lh]
        wide = [region[0], max(region[1], line[1] - 12 * lh), region[2], min(region[3], line[3] + 12 * lh)]
        wide = [min(wide[0], tight[0]), min(wide[1], tight[1]), max(wide[2], tight[2]), max(wide[3], tight[3])]
        q.update(page_id=page_id, line_box=[round(v, 4) for v in line], region_box=reg,
                 tight_box=[round(v, 4) for v in tight], wide_box=[round(v, 4) for v in wide],
                 hires=str(src.relative_to(ROOT)))
        cut(src, reg, tight, W / "crops" / f"{q['qid']}.jpg")
        cut(src, reg, wide, W / "crops" / f"{q['qid']}_wide.jpg", min_w=700, q=75)
        print(q["qid"], q["issue"], q["label"], q["ref"], q["alt"], line)
    json.dump(D, open(W / "items.json", "w"), indent=1, ensure_ascii=False)


def sheet(a):
    from PIL import Image, ImageDraw
    D = json.load(open(W / "items.json"))
    Qs = D["questions"]
    for s in range(0, len(Qs), 10):
        ims = []
        for q in Qs[s:s + 10]:
            im = Image.open(W / "crops" / f"{q['qid']}.jpg")
            im = im.resize((800, round(im.height * 800 / im.width)))
            c = Image.new("RGB", (800, im.height + 22), "white")
            c.paste(im, (0, 22))
            ImageDraw.Draw(c).text((4, 4), f"{q['qid']} {q['issue'][3:]} | {q['label']} | ref {q['ref']} | alt {q['alt']}",
                                   fill="red")
            ims.append(c)
        H = sum(i.height + 6 for i in ims)
        out = Image.new("RGB", (800, H), "gray")
        y = 0
        for i in ims:
            out.paste(i, (0, y)); y += i.height + 6
        out.save(W / f"sheet_{s // 10:02d}.jpg", quality=80)
    print("sheets in", W)


# ------------------------------------------------------------------ the blind Opus call
ASK_SYS = ("You are a careful reader of 19th-century newspaper scans. Judge only what is printed in the image. "
           "Reply with one JSON object and nothing else.")
ABSENT = "(no price printed for this item here)"


def candidates(q):
    a = q["ref"] if q["ref"] is not None else ABSENT
    b = q["alt"] if q["alt"] is not None else ABSENT
    return a, b


def order(qid):
    """deterministic blind order: True = the reference is X"""
    return random.Random(f"{SEED}-{qid}").random() < 0.5


def ask_prompt(q):
    a, b = candidates(q)
    x, y = (a, b) if order(q["qid"]) else (b, a)
    where = f"the {q['market']} market report" if q.get("market") else "a local market report"
    sec = f", section \"{q['section']}\"" if q.get("section") else ""
    return f"""The image is a tight crop of one printed line (with a little of the lines above and below) from {where}{sec} in a newspaper of 1870.
The line of interest is the price of: {q['label']}
(If the report is a table with several price columns, the price in question is the one in the {q['market']} column.)

Two transcriptions of that price disagree:
X: {x}
Y: {y}

Spacing, commas versus periods, "@" versus "to", and "c"/"cts" are not significant; judge the digits, fractions and words. A "?" in a candidate claims the digit cannot be read.
Look closely at the image and answer with JSON:
{{"answer": "X" | "Y" | "both_wrong" | "neither_present" | "illegible", "reading": "<the price as printed, if both_wrong>", "confidence": "high" | "medium" | "low", "why": "<one short sentence>"}}
- X or Y: that candidate matches what is printed (a candidate with "?" is right only if that digit really cannot be read).
- both_wrong: a price for this item is printed but neither candidate matches it; give your reading.
- neither_present: no price for this item is printed in the image.
- illegible: the print is too damaged to decide."""


def ask_one(q):
    f = W / "answers" / f"{q['qid']}.json"
    if f.exists():
        return json.load(open(f))
    p = ask_prompt(q)
    img = base64.b64encode(open(W / "crops" / f"{q['qid']}.jpg", "rb").read()).decode()
    msg = {"type": "user", "message": {"role": "user", "content": [
        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": img}},
        {"type": "text", "text": p}]}}
    cmd = ["claude", "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
           "--tools", "", "--system-prompt", ASK_SYS, "--setting-sources", "", "--strict-mcp-config",
           "--disable-slash-commands", "--no-session-persistence", "--model", "opus", "--effort", "medium"]
    cwd = Path("/tmp/adj_cwd"); cwd.mkdir(exist_ok=True)
    for att in (1, 2):
        r = subprocess.run(cmd, input=json.dumps(msg) + "\n", capture_output=True, text=True, cwd=cwd, timeout=600)
        res, text, served = None, "", set()
        for line in r.stdout.splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if e.get("type") == "result":
                res = e
            elif e.get("type") == "assistant":
                served.add(e["message"].get("model"))
        text = (res or {}).get("result") or ""
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            try:
                ans = json.loads(m.group(0))
                break
            except ValueError:
                pass
        ans = {"answer": "error", "raw": text[-500:]}
    ans.update(qid=q["qid"], x_is_ref=order(q["qid"]), cost=(res or {}).get("total_cost_usd"),
               served=sorted(s for s in served if s), prompt=p)
    f.parent.mkdir(exist_ok=True)
    json.dump(ans, open(f, "w"), indent=1, ensure_ascii=False)
    return ans


def ask(a):
    D = json.load(open(W / "items.json"))
    Qs = D["questions"] if not a.only else [q for q in D["questions"] if q["qid"] in a.only]
    with cf.ThreadPoolExecutor(a.par) as ex:
        for q, r in zip(Qs, ex.map(ask_one, Qs)):
            print(q["qid"], q["label"], "|", q["ref"], "vs", q["alt"], "->", r.get("answer"), r.get("reading", ""),
                  r.get("confidence"), flush=True)


# ------------------------------------------------------------------ mapping verdicts back
def verdict(q, ans):
    """the adjudicated reading of the row: ('ref'|'alt'|'other'|'absent'|'illegible', normalised value or None)"""
    a = ans.get("answer")
    xr = ans.get("x_is_ref")
    if a in ("X", "Y"):
        who = "ref" if (a == "X") == xr else "alt"
        v = q["ref_norm"] if who == "ref" else q["alt_norm"]
        return who, v
    if a == "both_wrong":
        return "other", norm(ans.get("reading") or "")
    if a == "neither_present":
        return "absent", None
    return "illegible", None


OUTCOMES = ("X", "Y", "both_wrong", "neither_present", "illegible")


def holders(q):
    """value each model holds on the question's row: the alternative for the models in q['models'], else the
    reference's value (they agreed with it) or absent (a row only the other model had)"""
    return {m: ("alt" if m in q["models"] else ("ref" if q["ref_norm"] is not None else None)) for m in ARMS}


def contrib(q, outcome, x_is_ref, reading=None):
    """(denominator, {model: correct}) of one question's row under an outcome"""
    h = holders(q)
    if outcome in ("X", "Y"):
        win = "ref" if (outcome == "X") == x_is_ref else "alt"
        val = q["ref_norm"] if win == "ref" else q["alt_norm"]
        if val is None:
            return 0, {m: 0 for m in ARMS}
        return 1, {m: int(h[m] == win) for m in ARMS}
    if outcome == "both_wrong":
        r = norm(reading or "")
        return 1, {m: int(bool(r) and h[m] is not None and (q["ref_norm"] if h[m] == "ref" else q["alt_norm"]) == r)
                   for m in ARMS}
    return 0, {m: 0 for m in ARMS}


def base_counts(D):
    """rows outside every question: all readers agree with the reference there (label-only splits aside)"""
    n_ref = sum(len(ref_rows(t)) for t in mlt_ids())
    slots = {(q["issue"], q["key"], q["ref_norm"]) for q in D["questions"] if q["ref_norm"] is not None}
    lab = collections.Counter(r["model"] for r in D["rows"] if r["kind"] == "label_only")
    return n_ref, len(slots), dict(lab)


def mlt_ids():
    return sorted(p.stem for p in mlt.REF.glob("*.json"))


def scores(D, verdicts):
    """verdicts: qid -> (outcome, reading). Returns per model: correct, denominator, strict-label correct."""
    n_ref, n_slots, lab = base_counts(D)
    den = n_ref - n_slots
    cor = {m: den for m in ARMS}
    for q in D["questions"]:
        o, rd = verdicts.get(q["qid"], ("illegible", None))
        d, c = contrib(q, o, order(q["qid"]), rd)
        den += d
        for m in ARMS:
            cor[m] += c[m]
    return {m: dict(correct=cor[m], strict=cor[m] - lab.get(m, 0), den=den) for m in ARMS}


def load_answers(D):
    A = {}
    for q in D["questions"]:
        f = W / "answers" / f"{q['qid']}.json"
        if f.exists():
            A[q["qid"]] = json.load(open(f))
    return A


def who_right(q, ans):
    o = ans.get("answer")
    if o in ("X", "Y"):
        return "reference" if (o == "X") == ans["x_is_ref"] else "model"
    return {"both_wrong": "both wrong", "neither_present": "not printed", "illegible": "illegible"}.get(o, o)


def report(a):
    D = json.load(open(W / "items.json"))
    A = load_answers(D)
    Q = {q["qid"]: q for q in D["questions"]}
    V = {k: (v.get("answer"), v.get("reading")) for k, v in A.items()}
    S = scores(D, V)
    S0 = {m: dict(correct=sum(len(ref_rows(t)) for t in mlt_ids()) - sum(
        1 for r in D["rows"] if r["model"] == m and r["kind"] != "extra" and not r.get("dup")), den=225) for m in ARMS}
    # scope variant: the Tama City lumber dealer's list (prices printed, but the reference left it out as not a market
    # report) counted as not a market row
    VL = {k: (("neither_present", None) if Q[k]["kind"] == "extra" and Q[k]["issue"] == LUMBER_ISSUE else v) for k, v in V.items()}
    SL = scores(D, VL)
    # csv: one line per disputed row (both models), label-only splits included
    with open(OUT / "adjudication.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["item_id", "model", "kind", "issue", "page_seq", "market", "commodity_label", "reference_value",
                    "model_value", "x_is", "opus_answer", "opus_reading", "opus_confidence", "who_is_right",
                    "opus_why", "line_box", "region_box", "crop"])
        for r in D["rows"]:
            q = Q.get(r["qid"]) or {}
            an = A.get(r["qid"]) or {}
            w.writerow([r["qid"] or "", ARM_NAME[r["model"]], r["kind"], r["issue"], r["page_seq"], r["market"],
                        r["label"] if r["kind"] != "label_only" else f"{r['label']}  /  model: {r['label_model']}",
                        r["ref_text"] if r["ref_norm"] is not None else "absent",
                        r["model_text"] if r["model_norm"] is not None else "absent",
                        ("reference" if an.get("x_is_ref") else "model") if an else "",
                        an.get("answer", "" if r["qid"] else "n/a (same price, label split)"), an.get("reading", ""),
                        an.get("confidence", ""), who_right(q, an) if an else "", an.get("why", ""),
                        " ".join(map(str, q.get("line_box") or [])), " ".join(map(str, q.get("region_box") or [])),
                        f"grade/crops/{r['qid']}.jpg" if r["qid"] else ""])
    # tallies
    T = collections.defaultdict(collections.Counter)
    for r in D["rows"]:
        if r["qid"] and r["qid"] in A and not r.get("dup"):
            T[(r["model"], r["kind"])][who_right(Q[r["qid"]], A[r["qid"]])] += 1
    cost = sum((v.get("cost") or 0) for v in A.values())
    L = []
    L.append("# Blind adjudication of the cheap-model local-market disagreements (2026-12-08)\n")
    L.append("Question: of the gap between Sonnet single-shot (196/225) and the production Opus lean reader (212/225) "
             "in `cheap_models.md`, how much is real Sonnet error and how much is error in the reference, which is "
             "itself one Opus reading that nobody checked by hand?\n")
    L.append("Script: `scripts/experiments/adjudicate_cheap.py` (items, crops, ask, report, grade). "
             "Per-row table: `adjudication.csv`. Hand-grading page for the owner: `grade/index.html`.\n")
    L.append("## Headline\n")
    L.append("| reader | as scored in cheap_models.md (vs one Opus reading) | vs adjudicated reference, label splits counted wrong (as the scorer does) | vs adjudicated reference, label splits counted right |")
    L.append("|---|---|---|---|")
    for m in ARMS:
        L.append(f"| {ARM_NAME[m]} | {S0[m]['correct']}/225 | {S[m]['strict']}/{S[m]['den']} | **{S[m]['correct']}/{S[m]['den']}** |")
    L.append("")
    L.append("@@HEADLINE@@\n")
    L.append("## How the disagreements were settled\n")
    L.append("| reader | kind | n | reference right | reader right | both wrong | not printed | illegible |")
    L.append("|---|---|---|---|---|---|---|---|")
    for m in ARMS:
        for k in ("differ", "missed", "label_differ", "extra"):
            t = T[(m, k)]
            n = sum(1 for r in D["rows"] if r["model"] == m and r["kind"] == k and not r.get("dup"))
            if n:
                L.append(f"| {ARM_NAME[m]} | {k} | {n} | {t['reference']} | {t['model']} | {t['both wrong']} | "
                         f"{t['not printed']} | {t['illegible']} |")
        n = sum(1 for r in D["rows"] if r["model"] == m and r["kind"] == "label_only")
        L.append(f"| {ARM_NAME[m]} | label only (same price; commodity/grade split differently or one-letter spelling) | {n} | not adjudicated | | | | |")
    L.append("")
    L.append("@@NOTES@@\n")
    L.append("## Every adjudicated question\n")
    L.append("X/Y order was random per question; the adjudicator never saw which reader wrote which reading. "
             "\"model\" = the reader(s) in the last column.\n")
    L.append("| id | issue | row | reference | model reading | readers | Opus verdict | reading | conf. | why |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for q in D["questions"]:
        an = A.get(q["qid"], {})
        esc = lambda x: str(x if x is not None else "absent").replace("|", "\\|")
        L.append(f"| {q['qid']} | {q['issue'][3:]} p{q['page_seq']} | {esc(q['label'])} | {esc(q['ref'])} | "
                 f"{esc(q['alt'])} | {', '.join(q['models'])} | {who_right(q, an) if an else ''} | "
                 f"{esc(an.get('reading') or '')} | {an.get('confidence', '')} | {esc(an.get('why', ''))} |")
    L.append("")
    L.append("@@METHOD@@\n")
    txt = "\n".join(L)
    json.dump(dict(scores=S, scores_no_lumber=SL, scores_orig=S0, tallies={f"{m}/{k}": dict(v) for (m, k), v in T.items()},
                   adjudication_cost=cost, n_questions=len(D["questions"]), n_answered=len(A)),
              open(W / "report_numbers.json", "w"), indent=1)
    (W / "adjudication_draft.md").write_text(txt)
    print(json.dumps(S), json.dumps(SL), json.dumps(S0), json.dumps({f"{m}/{k}": dict(v) for (m, k), v in T.items()}, indent=1),
          "cost", round(cost, 3))


def grade(a):
    import shutil
    D = json.load(open(W / "items.json"))
    A = load_answers(D)
    n_ref, n_slots, lab = base_counts(D)
    (GRADE / "crops").mkdir(parents=True, exist_ok=True)
    items, key = [], {}
    for q in D["questions"]:
        xr = order(q["qid"])
        a_, b_ = candidates(q)
        x, y = (a_, b_) if xr else (b_, a_)
        readers = " + ".join(ARM_NAME[m] for m in q["models"])
        key[q["qid"]] = {"X": "reference (one Opus reading)" if xr else readers,
                         "Y": readers if xr else "reference (one Opus reading)", "x_is_ref": xr}
        an = A.get(q["qid"], {})
        for suf in ("", "_wide"):
            shutil.copy(W / "crops" / f"{q['qid']}{suf}.jpg", GRADE / "crops" / f"{q['qid']}{suf}.jpg")
        outc = {}
        for o in OUTCOMES:
            d, c = contrib(q, o, xr)
            outc[o] = [d, c["sonnet"], c["opus"]]
        items.append(dict(id=q["qid"], label=q["label"], market=q.get("market") or "", issue=q["issue"],
                          page=q["page_seq"], x=x, y=y, outc=outc,
                          adj=an.get("answer"), adj_reading=an.get("reading") or "", adj_why=an.get("why") or ""))
    random.Random(SEED).shuffle(items)
    json.dump(key, open(GRADE / "key.json", "w"), indent=1, ensure_ascii=False)
    base = {"den": n_ref - n_slots, "sonnet": n_ref - n_slots, "opus": n_ref - n_slots, "lab_sonnet": lab.get("sonnet", 0),
            "lab_opus": lab.get("opus", 0), "orig_sonnet": 196, "orig_opus": 212}
    data = json.dumps({"items": items, "key": key, "base": base}, ensure_ascii=False)
    html = (Path(__file__).with_name("adjudicate_grade_template.html")).read_text().replace("/*@@DATA@@*/null", data)
    (GRADE / "index.html").write_text(html)
    tot = sum(f.stat().st_size for f in GRADE.rglob("*") if f.is_file())
    print(len(items), "cards;", round(tot / 1e6, 1), "MB in", GRADE)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    for n in ("items", "crops", "sheet", "ask", "report", "grade"):
        p = sp.add_parser(n)
        if n == "ask":
            p.add_argument("--par", type=int, default=4)
            p.add_argument("--only", nargs="*")
    a = ap.parse_args()
    W.mkdir(parents=True, exist_ok=True)
    globals()[a.cmd](a)


if __name__ == "__main__":
    main()
