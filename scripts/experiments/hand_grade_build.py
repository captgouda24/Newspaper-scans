"""Hand-grade page for the reader "errors" of the cost-lever test's production arm (owner, 2026-12-09).

The cost-lever accuracy test (claude/cost-accuracy, notes/cost_levers_test.md, scripts/experiments/cost_levers.py)
scored the production single-shot reader (zoom 0.75, Sonnet medium) 5 times on 80 issues against a gold made of the
rows two stored readings agree on. This script lists every distinct disagreement of those 5 runs, so the owner can
grade whether the reader or the gold is wrong:
  digit   - the gold row's label came back with other digits (cost_levers score_one step 3, "differ")
  missed  - the gold row did not come back at all ("missed")
  extra   - a reader row (local report) that matched no gold row (not scored by the test: gold covers agreed rows only)
Deduped across runs (key: issue + label + gold digits + reader digits), with the number of runs (of 5) making it.

  python3 scripts/experiments/hand_grade_build.py prep [--par 3]   params/regions from queue-state, zooms at 0.75 (LoC),
                                                                    ALTO OCR of the report pages
  python3 scripts/experiments/hand_grade_build.py items             -> output/hand_grade/items.csv, items.json
  python3 scripts/experiments/hand_grade_build.py site              -> $HAND_GRADE_DIR/site (index.html, items.json, img/)

Inputs: $COST_LEVERS_DIR (the test's work dir: readings/ and runs/s0.75_medium_r1..5; the production replies are
also kept here as output/hand_grade/prod_replies.json.gz, used when the work dir is gone).
Work dir: $HAND_GRADE_DIR (default work/hand_grade; gitignored).
"""
import argparse, collections, concurrent.futures as cf, csv, gzip, json, os, random, re, shutil, sys
from pathlib import Path

os.environ.setdefault("MARKET_STAGED_IMAGES", "0")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts" / "experiments"), str(ROOT / "scripts" / "markets"), str(ROOT / "scripts" / "models")]
import cost_levers as cl  # noqa: E402
import prefetch_zooms as pz  # noqa: E402
import single_reader as sr  # noqa: E402
import sonnet_gate as sg  # noqa: E402

H = Path(os.environ.get("HAND_GRADE_DIR", str(ROOT / "work" / "hand_grade")))
OUTD = ROOT / "output" / "hand_grade"
REPLIES = OUTD / "prod_replies.json.gz"
ARM, REPS = "s0.75_medium", range(1, 6)
SAMPLE_MAX = 250
SEED = 20261209


def kit(tid):
    return H / "kit" / tid


# ---------------------------------------------------------------- prep
def alto_url(issues_json, page_seq):
    try:
        pages = next(iter(json.load(open(issues_json)).values()))["pages"]
        base = pages[page_seq - 1]
        return "https://tile.loc.gov/storage-services/service/" + base.split("service:")[1].replace(":", "/") + ".xml"
    except Exception:
        return None


def prep_one(tid):
    W = kit(tid)
    (W / "out").mkdir(parents=True, exist_ok=True)
    if not (W / "params.json").exists():
        json.dump(sg.show(f"tasks/params/{tid}.json"), open(W / "params.json", "w"), indent=1)
        json.dump(sg.show(f"results/market_local/{tid}/regions.json"), open(W / "regions.json", "w"), indent=1)
    z = pz.prefetch(str(W / "params.json"), str(W))
    return tid, "FETCH FAILED" if z is None else len(z)


def fetch_alto(tid):
    """ALTO OCR of the pages that hold a gold or reader report (to place the row's line on the zoom)"""
    import fetch_page_tiles as fpt
    W = kit(tid)
    R = readings()[tid]
    seqs = {r["page_seq"] for r in (R["first"] or {}).get("reports") or []}
    got = 0
    for s in sorted(seqs):
        f = W / "alto" / f"{s}.xml"
        if f.exists():
            got += 1
            continue
        u = alto_url(W / "pages" / "_issues.json", s)
        if not u:
            continue
        b = fpt.get(u)
        if b:
            f.parent.mkdir(exist_ok=True)
            f.write_bytes(b)
            got += 1
    return tid, f"alto {got}/{len(seqs)}"


def prep(a):
    sys.path.insert(0, str(ROOT / "scripts" / "ads"))
    pz.SCALE, pz.SCALED = 0.75, b"prefetch_zooms scale 0.75"
    I = cl.ids()
    with cf.ThreadPoolExecutor(a.par) as ex:
        for tid, s in ex.map(prep_one, I):
            print("zooms", tid, s, flush=True)
        for tid, s in ex.map(fetch_alto, I):
            print(tid, s, flush=True)


# ---------------------------------------------------------------- inputs
_CACHE = {}


def _load():
    """{"readings": {tid: {first, check}}, "runs": {rep: {tid: reply text or ""}}} from the test's work dir, else from
    the kept copy (written when the work dir is there)"""
    if "d" in _CACHE:
        return _CACHE["d"]
    G = Path(os.environ.get("COST_LEVERS_DIR", str(ROOT / "work" / "cost_tests" / "cost_levers")))
    I = cl.ids()
    if all((G / "runs" / f"{ARM}_r{k}" / f"{t}.json").exists() for k in REPS for t in I):
        d = {"readings": {t: json.load(open(G / "readings" / f"{t}.json")) for t in I}, "runs": {}}
        for k in REPS:
            d["runs"][str(k)] = {}
            for t in I:
                r = json.load(open(G / "runs" / f"{ARM}_r{k}" / f"{t}.json"))
                d["runs"][str(k)][t] = r["text"] if r.get("ok") else ""
        OUTD.mkdir(parents=True, exist_ok=True)
        with gzip.open(REPLIES, "wt", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
    else:
        with gzip.open(REPLIES, "rt", encoding="utf-8") as f:
            d = json.load(f)
    _CACHE["d"] = d
    return d


def readings():
    return _load()["readings"]


# ---------------------------------------------------------------- the error list
def _row(w, rep, ri):
    return {"lab": sg.lab(w), "dig": sg.canon(w.get("price_text")), "price": w.get("price_text") or "",
            "commodity": w.get("commodity_text") or "", "grade": w.get("grade_text") or "",
            "section": w.get("section") or "", "per": w.get("per_text") or "", "product": cl.product(w),
            "page_seq": rep.get("page_seq"), "bbox": rep.get("bbox"), "report": ri,
            "market": rep.get("market_place") or rep.get("heading") or ""}


def local_rows(d):
    return [_row(w, r, i) for i, r in enumerate((d or {}).get("reports") or []) if not r.get("distant")
            for w in r.get("rows") or []]


def target(tid):
    """cost_levers.target_rows, keeping the first reading's row (rows of the first reading whose (label, digits) the
    check reading also has, multiset-wise)"""
    R = readings()[tid]
    cb = collections.Counter((x, y) for x, y, _ in sg.stored_rows(R["check"]))
    out = []
    for w in local_rows(R["first"]):
        if cb[(w["lab"], w["dig"])] > 0:
            cb[(w["lab"], w["dig"])] -= 1
            out.append(w)
    return out


def score_detail(text, tid):
    """cost_levers.score_one's matching, keeping which rows matched: (counts, [(kind, target row, reader row)])"""
    T = target(tid)
    W = kit(tid)
    zs = json.load(open(W / "zooms.json"))
    errs, got = sr.check(text, tid, str(W / "params.json"), zs) if text else (["empty"], None)
    if errs and all("is not the page of any image shown" in e for e in errs):
        # a MORE re-read enlarged a page the first images did not show (the run's own zooms.json is gone): count
        # every page of the issue as shown, as the test's scoring (with the run's zooms) did
        P = json.load(open(W / "params.json"))
        zs = zs + [{"page_seq": p["page_seq"], "page_id": p["page_id"], "box": [0, 0, 1, 1], "kind": "overview",
                    "path": ""} for p in P["pages"] if p["page_seq"] not in {z["page_seq"] for z in zs}]
        errs, got = sr.check(text, tid, str(W / "params.json"), zs)
    if errs:
        return dict(matched=0, differ=0, missed=len(T), invalid=True), [("missed", dict(t, k=k), None) for k, t in enumerate(T)]
    rows = local_rows(got)
    used = [False] * len(rows)
    hit = [False] * len(T)
    for k, t in enumerate(T):                                   # 1. same words, same digits
        j = next((j for j, r in enumerate(rows) if not used[j] and (r["lab"], r["dig"]) == (t["lab"], t["dig"])), None)
        if j is not None:
            used[j] = hit[k] = True
    for k, t in enumerate(T):                                   # 2. same digits, one label inside the other
        if hit[k]:
            continue
        j = next((j for j, r in enumerate(rows) if not used[j] and r["dig"] == t["dig"] and sg.lab_near(r["lab"], t["lab"])), None)
        if j is not None:
            used[j] = hit[k] = True
    out, n = [], collections.Counter()
    for k, t in enumerate(T):                                   # 3. same label, other digits; else missed
        if hit[k]:
            n["matched"] += 1
            continue
        j = next((j for j, r in enumerate(rows) if not used[j] and r["lab"] == t["lab"]), None)
        if j is not None:
            used[j] = True
            n["differ"] += 1
            out.append(("digit", dict(t, k=k), rows[j]))
        else:
            n["missed"] += 1
            out.append(("missed", dict(t, k=k), None))
    for j, r in enumerate(rows):
        if not used[j]:
            out.append(("extra", None, r))
    return dict(matched=n["matched"], differ=n["differ"], missed=n["missed"], invalid=False), out


def _vals(rows, lab):
    return sorted({r["price"] for r in rows if r["lab"] == lab or sg.lab_near(r["lab"], lab)})


def items(a):
    res = json.load(open(ROOT / "output" / "cost_tests" / "cost_levers_results.json"))["arms"]
    D = _load()
    found, bad = {}, 0
    for tid in cl.ids():
        P = json.load(open(kit(tid) / "params.json"))
        pg = P["pages"][0]
        R = readings()[tid]
        first, check = local_rows(R["first"]), local_rows(R["check"])
        for k in REPS:
            n, errs = score_detail(D["runs"][str(k)][tid], tid)
            ref = res[f"{ARM}_r{k}"]["per_issue"][tid]
            if any(n[x] != ref[x] for x in ("matched", "differ", "missed")):
                bad += 1
                print("MISMATCH", tid, k, n, {x: ref[x] for x in ("matched", "differ", "missed")}, flush=True)
            occ = collections.Counter()
            for kind, t, r in errs:
                if kind == "extra":
                    occ[(r["lab"], r["dig"])] += 1
                    key = (tid, kind, r["lab"], r["dig"], occ[(r["lab"], r["dig"])])
                elif kind == "digit":
                    key = (tid, kind, t["k"], r["dig"])
                else:
                    key = (tid, kind, t["k"])
                it = found.get(key)
                if not it:
                    g, x = t or {}, r or {}
                    lab = (t or r)["lab"]
                    it = found[key] = dict(
                        issue=tid, type=kind, paper=pg["paper"], date=pg["pub_date"], lccn=pg["lccn"],
                        page=(t or r)["page_seq"], market=(t or r)["market"], section=(t or r)["section"],
                        product=(t or r)["product"],
                        commodity=" | ".join(v for v in ((t or r)["commodity"], (t or r)["grade"]) if v),
                        reader_commodity=" | ".join(v for v in (x.get("commodity"), x.get("grade")) if v),
                        unit=g.get("per") or x.get("per") or "", gold=g.get("price", ""), reader=set(),
                        first_vals=" ; ".join(_vals(first, lab)), check_vals=" ; ".join(_vals(check, lab)),
                        runs=set(), bbox=(t or r)["bbox"], reader_bbox=x.get("bbox"), reader_page=x.get("page_seq"),
                        gold_dig=g.get("dig", ""), reader_dig=x.get("dig", ""))
                it["runs"].add(k)
                if r:
                    it["reader"].add(r["price"])
    print("score mismatches:", bad)
    L = list(found.values())
    for it in L:
        it["run_count"] = len(it["runs"])
        it["runs"] = ",".join(map(str, sorted(it["runs"])))
        it["reader"] = " / ".join(sorted(it["reader"]))
    L.sort(key=lambda x: (x["type"], x["issue"], x["page"], x["commodity"]))
    by = collections.defaultdict(list)
    for it in L:
        by[it["type"]].append(it)
    per_run = {t: sum(i["run_count"] for i in v) / 5 for t, v in by.items()}
    print("distinct:", {t: len(v) for t, v in by.items()}, "per run:", per_run)
    # sample (SAMPLE_MAX items): every digit item; missed rows and extra rows sampled (extras are not in the accuracy:
    # a smaller sample describes them). Within a type, strata by run count; a stratum's share of the type's quota is its
    # share of the type's errors per run, so items made by more runs are drawn more often; weight = stratum size / drawn
    rnd = random.Random(SEED)
    nd = len(by.get("digit", []))
    quota = {"digit": nd, "missed": min(len(by.get("missed", [])), round((SAMPLE_MAX - nd) * 0.65))}
    quota["extra"] = max(0, SAMPLE_MAX - quota["digit"] - quota["missed"])
    keep, how = [], {}
    for t, v in by.items():
        st = collections.defaultdict(list)
        for i in v:
            st[i["run_count"]].append(i)
        mass = sum(i["run_count"] for i in v)
        alloc = {c: min(len(st[c]), round(quota[t] * c * len(st[c]) / mass)) for c in st}
        while sum(alloc.values()) < min(quota[t], len(v)):        # top up rounding shortfalls, frequent strata first
            c = next(c for c in sorted(st, reverse=True) if alloc[c] < len(st[c]))
            alloc[c] += 1
        while sum(alloc.values()) > quota[t]:
            c = next(c for c in sorted(st) if alloc[c] > 0)
            alloc[c] -= 1
        how[t] = {c: f"{alloc[c]} of {len(st[c])}" for c in sorted(st)}
        for c, L in st.items():
            pick = rnd.sample(L, alloc[c]) if alloc[c] < len(L) else L
            for i in pick:
                i["weight"] = round(len(L) / len(pick), 4)
            keep += pick
        print(f"{t}: {len(v)} distinct; drawn by run count {how[t]}")
    keep.sort(key=lambda x: (x["issue"], x["page"], x["type"], x["commodity"]))
    for n, it in enumerate(keep, 1):
        it["id"] = f"e{n:03d}"
    OUTD.mkdir(parents=True, exist_ok=True)
    cols = ["id", "issue", "type", "run_count", "runs", "weight", "paper", "date", "page", "market", "section", "product",
            "commodity", "reader_commodity", "unit", "gold", "reader", "first_vals", "check_vals", "gold_dig", "reader_dig"]
    with open(OUTD / "items.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(keep)
    meta = dict(about="hand_grade_build.py items: distinct disagreements of the 5 production runs (s0.75_medium) of the "
                      "cost-lever test, sampled", distinct={t: len(v) for t, v in by.items()},
                per_run=per_run, target_rows=1986, drawn_by_run_count=how, sampled={t: sum(1 for i in keep if i["type"] == t) for t in by},
                runs=5, seed=SEED)
    json.dump(dict(meta=meta, items=keep), open(OUTD / "items.json", "w"), indent=1, ensure_ascii=False)
    print("items:", len(keep), meta["sampled"])


# ---------------------------------------------------------------- whole pages (the page's W view)
def page_img(tid, seq):
    return kit(tid) / "whole" / f"{seq}.jpg"


def pages(a):
    """each item page in full (long side 2000 px, from LoC's IIIF service), for the W view"""
    sys.path.insert(0, str(ROOT / "scripts" / "ads"))
    import fetch_page_tiles as fpt
    D = json.load(open(OUTD / "items.json"))
    for tid, seq in sorted({(it["issue"], it["page"]) for it in D["items"]}):
        f = page_img(tid, seq)
        if f.exists():
            continue
        P = json.load(open(kit(tid) / "params.json"))
        pid = next(p["page_id"] for p in P["pages"] if p["page_seq"] == seq)
        sv = kit(tid) / "pages" / pid / "service.json"
        if not sv.exists():
            print("no service", tid, seq, flush=True)
            continue
        b = fpt.get(json.load(open(sv))["service"] + "/full/!2000,2000/0/default.jpg")
        if b:
            f.parent.mkdir(exist_ok=True)
            f.write_bytes(b)
        print(tid, seq, "ok" if b else "FAILED", flush=True)


# ---------------------------------------------------------------- the page
def alto_lines(f):
    """[(x0, y0, x1, y1 page fractions, text)] of an ALTO file"""
    import xml.etree.ElementTree as ET
    try:
        root = ET.parse(f).getroot()
    except Exception:
        return []
    tag = lambda e: e.tag.rsplit("}", 1)[-1]
    page = next((e for e in root.iter() if tag(e) == "Page"), None)
    if page is None:
        return []
    PW, PH = float(page.get("WIDTH")), float(page.get("HEIGHT"))
    out = []
    for ln in root.iter():
        if tag(ln) != "TextLine":
            continue
        x, y, w, h = (float(ln.get(k, 0)) for k in ("HPOS", "VPOS", "WIDTH", "HEIGHT"))
        txt = " ".join(s.get("CONTENT", "") for s in ln if tag(s) == "String")
        out.append((x / PW, y / PH, (x + w) / PW, (y + h) / PH, txt))
    return out


def _words(s):
    return [w for w in re.findall(r"[a-zäöüß]+", (s or "").lower()) if len(w) >= 3]


def _digit_groups(s):
    return re.findall(r"\d+", s or "")


def locate(lines, it):
    """the OCR line most like the item's row (label words + price digits) near its report box, or None"""
    b = it["bbox"] or [0, 0, 1, 1]
    lw = _words(it["commodity"] or it["reader_commodity"])
    dg = _digit_groups(it["gold"]) + _digit_groups(it["reader"])
    if not lw:
        return None
    best, bs = None, 0.0
    for x0, y0, x1, y1, txt in lines:
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        if not (b[0] - 0.03 <= cx <= b[2] + 0.03 and b[1] - 0.05 <= cy <= b[3] + 0.05):
            continue
        tw = _words(txt)
        lab = sum(any(t == w or (len(w) >= 4 and t.startswith(w[:4])) for t in tw) for w in lw) / len(lw)
        td = _digit_groups(txt)
        dig = sum(d in td for d in dg) / len(dg) if dg else 0
        s = 0.6 * lab + 0.4 * dig
        if lab > 0 and s > bs:
            best, bs = (x0, y0, x1, y1), s
    return (best, round(bs, 2)) if best and bs >= 0.45 else None


def _inter(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


def site(a):
    from PIL import Image
    S = H / "site"
    shutil.rmtree(S / "img", ignore_errors=True)
    (S / "img").mkdir(parents=True, exist_ok=True)
    D = json.load(open(OUTD / "items.json"))
    alto, imgs, found = {}, {}, 0
    for it in D["items"]:
        tid, seq = it["issue"], it["page"]
        zs = json.load(open(kit(tid) / "zooms.json"))
        if (tid, seq) not in alto:
            f = kit(tid) / "alto" / f"{seq}.xml"
            alto[(tid, seq)] = alto_lines(f) if f.exists() else []
        loc = locate(alto[(tid, seq)], it)
        b = it["bbox"] or [0, 0, 1, 1]
        on = [z for z in zs if z["page_seq"] == seq]
        cand = sorted(on, key=lambda z: -_inter(z["box"], b)) or zs
        if loc:
            found += 1
            L = loc[0]
            cen = ((L[0] + L[2]) / 2, (L[1] + L[3]) / 2)
            inside = [z for z in on if z["box"][0] <= cen[0] <= z["box"][2] and z["box"][1] <= cen[1] <= z["box"][3]]
            cand = inside[:1] + [z for z in cand if z not in inside[:1]]
        show = [z for z in cand if _inter(z["box"], b) > 0][:3] or cand[:1]
        it["imgs"] = []
        for z in show:
            name = imgs.get(z["path"])
            if not name:
                name = imgs[z["path"]] = f"img/{tid}_{len(imgs):03d}.jpg"
                im = Image.open(z["path"]).convert("L")
                f = min(1.0, 1400 / max(im.size))
                if f < 1:
                    im = im.resize((round(im.width * f), round(im.height * f)), Image.LANCZOS)
                im.save(S / name, quality=72, optimize=True, progressive=True)
            it["imgs"].append({"src": name, "box": z["box"]})
        wp = page_img(tid, seq)
        if wp.exists():
            name = imgs.get(str(wp))
            if not name:
                name = imgs[str(wp)] = f"img/page_{tid}_{seq}.jpg"
                im = Image.open(wp).convert("L")
                f = min(1.0, 2000 / max(im.size))
                if f < 1:
                    im = im.resize((round(im.width * f), round(im.height * f)), Image.LANCZOS)
                im.save(S / name, quality=70, optimize=True, progressive=True)
            it["whole"] = name
        it["crops"] = [z["box"] for z in on]
        it["line"] = [round(v, 4) for v in loc[0]] if loc else None
        it["line_score"] = loc[1] if loc else None
    json.dump(D, open(S / "items.json", "w"), ensure_ascii=False)
    shutil.copy(Path(__file__).parent / "hand_grade" / "index.html", S / "index.html")
    tot = sum((S / v).stat().st_size for v in imgs.values())
    print(f"items {len(D['items'])}, line located {found}, images {len(imgs)} ({tot / 1e6:.1f} MB)")


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("prep"); p.add_argument("--par", type=int, default=3); p.set_defaults(f=prep)
    p = sp.add_parser("items"); p.set_defaults(f=items)
    p = sp.add_parser("pages"); p.set_defaults(f=pages)
    p = sp.add_parser("site"); p.set_defaults(f=site)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
