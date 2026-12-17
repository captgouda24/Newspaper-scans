"""Fallback work beyond bluebook_routes (2026-12-14, owner: when LoC is down every reader should have non-LoC work):
the stat_table / news_items lane module (scripts/stat_tables/table_tasks.py: prompt from work/types/*.md, page fetch
from archive.org / HF only, Grain Dealers' Journal leaf shift, crops, reply parsing and the validator, the news_items
gold scorer), the feeder's fallback order and its Codex rules (claimed for a calibrated Codex --who; handed only to
single-shot readers), queue.py's model gate for calibrated page types, and single_reader's Codex side-task call and
calibration. No network, no real queue, no model.

  python3 scripts/tests/test_fallback_tables.py
"""
import argparse, contextlib, csv, importlib.util, io, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "scripts" / "stat_tables"))
import table_tasks as TT  # noqa: E402
import validate as V  # noqa: E402
from test_queue_speed import load_feeder, feeder_state  # noqa: E402

NG = ROOT / "work" / "gold" / "news_items"
SG = ROOT / "work" / "gold" / "stat_table"
NP = json.load(open(NG / "params.json"))["tasks"]
SP = json.load(open(SG / "params.json"))["tasks"]


def quiet(f, *a, **k):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        r = f(*a, **k)
    return r, out.getvalue()


def reply_of(gold, P):
    """the reply a perfect reader would give: page.json, the mark, the CSV"""
    t = P["type"]
    d = gold / "answers" / P["task_id"]
    return (d / "page.json").read_text(encoding="utf-8") + "\n" + TT.CSV_MARK + "\n" + \
        (d / TT.CSV_NAME[t]).read_text(encoding="utf-8")


def jpeg(w=300, h=400, cols=None):
    from PIL import Image, ImageDraw
    im = Image.new("L", (w, h), 200)
    dr = ImageDraw.Draw(im)
    for x0, x1 in cols or []:
        for y in range(int(h * 0.1), int(h * 0.97), 6):
            dr.rectangle((x0, y, x1, y + 2), fill=20)
    b = io.BytesIO()
    im.save(b, "JPEG")
    return b.getvalue()


def test_rules_and_prompt():
    for t in TT.TYPES:
        r = TT.rules(t)
        md = (ROOT / "work" / "types" / f"{t}.md").read_text(encoding="utf-8").strip()
        assert md[:200] in r and TT.CSV_MARK in r and ",".join(TT.COLUMNS[t]) in r, t
    b = TT.task_block(NP[0], None)
    assert f"leaf_read {NP[0]['leaf'] - 1}" in b and "STATES: IA, KS, NE" in b, b
    b = TT.task_block(SP[0], None)
    assert f"leaf_read {SP[0]['leaf']}" in b and "STATES" not in b
    print("ok   rules: each type's own work/types/*.md plus the reply format; GDJ leaf shown as n-1")


def test_parse_validate_write(tmp):
    for gold, P in [(NG, p) for p in NP] + [(SG, p) for p in SP]:
        d = TT.parse_reply("```json\n" + reply_of(gold, P) + "```")
        assert TT.validate(P, d) == [], (P["task_id"], TT.validate(P, d)[:3])
        W = tmp / ("w_" + P["task_id"])
        pf = tmp / ("p_" + P["task_id"] + ".json")
        pf.write_text(json.dumps(P))
        TT.write(str(W), P, d)
        errs, n = TT.check_out(str(pf), str(W / "out"))
        assert errs == [] and n == len(list(csv.DictReader(io.StringIO(d["csv"])))), (errs, n)
        before = (W / "out" / TT.CSV_NAME[P["type"]]).read_text()
        TT.write(str(W), P, json.load(open(W / "out" / "page.json")))     # feeder finish: page.json only, kept as is
        assert (W / "out" / TT.CSV_NAME[P["type"]]).read_text() == before
        assert sorted(os.listdir(W / "out")) == sorted(["page.json", TT.CSV_NAME[P["type"]]])
    P = NP[0]
    d = TT.parse_reply(reply_of(NG, P).replace(P["task_id"], "NI_wrong"))      # the task id is put right
    assert TT.validate(P, d) == []
    d = TT.parse_reply(reply_of(NG, P).replace(",KS,", ",MN,", 1))             # another state's item
    assert any("not one of this task's states" in e for e in TT.validate(P, d))
    d = TT.parse_reply(reply_of(NG, P).replace(",building,", ",erected,", 1))
    assert any("unknown events" in e for e in TT.validate(P, d))
    for bad in ("no json here", '{"is_news_page": true}', "[1]\n" + TT.CSV_MARK):
        try:
            TT.parse_reply(bad)
            raise AssertionError(bad)
        except ValueError:
            pass
    S, k = next((S, k) for S in SP for k, r in enumerate(csv.reader(io.StringIO(TT.parse_reply(reply_of(SG, S))["csv"])))
                if k and r[9] == "1" and r[8].isdigit() and "not_a_sum" not in r[10] and "total_mismatch" not in r[10])
    d = TT.parse_reply(reply_of(SG, S))
    rows = list(csv.reader(io.StringIO(d["csv"])))
    rows[k][8] = str(int(rows[k][8]) + 7)                                     # a misread total
    b = io.StringIO(); csv.writer(b, lineterminator="\n").writerows(rows)
    d["csv"] = b.getvalue()
    assert any("printed total" in e for e in TT.validate(S, d)), TT.validate(S, d)[:3]
    print("ok   reply: page.json + CSV parsed, normalised and checked by validate.py; finish keeps the files")


def test_fetch_and_crops(tmp):
    P = dict(NP[1])
    pf = tmp / "pn.json"
    pf.write_text(json.dumps(P))
    got = []
    page = jpeg(900, 1300, cols=[(40, 280), (320, 580), (620, 860)])
    imgs = TT.prepare(str(pf), str(tmp / "wn"), download=lambda u: (got.append(u), page)[1])
    assert got == [P["image_url"].replace(f"/n{P['leaf']}_", f"/n{P['leaf'] - 1}_")], got     # archive.org n<L-1>
    labs = [z["label"] for z in imgs]
    assert imgs[0]["box"] == "page" and sum("column 1 of 3" in x for x in labs) >= 2 and any("column 3 of 3" in x for x in labs), labs
    assert [z["image"] for z in imgs] == list(range(1, len(imgs) + 1)) and all(os.path.exists(z["path"]) for z in imgs)
    S = dict(SP[0], image_alt="https://huggingface.co/datasets/x/resolve/main/p.jpg")
    pf.write_text(json.dumps(S))
    got.clear()
    imgs = TT.prepare(str(pf), str(tmp / "ws"), download=lambda u: (got.append(u), jpeg(1200, 1600))[1])
    assert got == [S["image_alt"]] and all("strip" in z["label"] for z in imgs[1:]) and len(imgs) >= 4, (got, imgs)
    L = dict(SP[0], image_url="https://tile.loc.gov/image-services/iiif/x/full/pct:50/0/default.jpg", image_alt="")
    pf.write_text(json.dumps(L))
    try:
        TT.prepare(str(pf), str(tmp / "wl"), download=lambda u: page)
        raise AssertionError("a LoC image was fetched")
    except RuntimeError as e:
        assert "Library of Congress" in str(e)
    assert TT.is_loc("https://chroniclingamerica.loc.gov/x") and not TT.is_loc("https://archive.org/download/x")
    assert TT.read_leaf(dict(NP[0], leaf_shift=0)) == NP[0]["leaf"]
    print("ok   prepare: GDJ page from archive.org n<leaf-1>, HF copy first for tables, LoC refused; column/strip crops")


def test_news_gold_scorer(tmp):
    res = tmp / "nres"
    for P in NP:
        shutil.copytree(NG / "answers" / P["task_id"], res / P["task_id"])
    ok, out = quiet(TT.score_news, NG, res)
    assert ok and '"pass": true' in out, out
    f = res / NP[0]["task_id"] / "items.csv"
    rows = list(csv.reader(f.read_text(encoding="utf-8").splitlines()))
    keep = [rows[0]] + rows[1:len(rows) // 2]                                  # half the items missed
    b = io.StringIO(); csv.writer(b, lineterminator="\n").writerows(keep)
    f.write_text(b.getvalue(), encoding="utf-8")
    ok, out = quiet(TT.score_news, NG, res)
    assert not ok and '"pass": false' in out
    shutil.rmtree(res / NP[1]["task_id"])
    ok, _ = quiet(TT.score_news, NG, res)
    assert not ok
    cmd = (NG / "score_cmd.txt").read_text().strip()
    assert cmd.startswith("python3 scripts/stat_tables/table_tasks.py score-news") and "{gold}" in cmd
    n = sum(1 for P in NP for _ in csv.DictReader(open(NG / "answers" / P["task_id"] / "items.csv", encoding="utf-8")))
    assert len(NP) >= 2 and n >= 50, n
    print(f"ok   news_items gold: {len(NP)} pages, {n} items; scored against itself passes, half missing fails")


def test_feeder_fallback(tmp):
    F = load_feeder(tmp / "feedt")
    assert F.FALLBACK_TYPES == ("bluebook_routes", "coop_cards", "news_items", "stat_table"), F.FALLBACK_TYPES
    assert F.side_mod("news_items").__name__ == F.side_mod("stat_table").__name__ == "table_tasks"
    assert F.side_mod("coop_cards").__name__ == "coop_tasks"
    F.calibrate_side = lambda who, t, d: t not in ("bluebook_routes", "coop_cards")   # not passed: the next type
    calls = []

    def q(*args, timeout=600):
        calls.append(args)
        t = args[args.index("--type") + 1]
        return subprocess.CompletedProcess(args, 0, json.dumps({"tasks": [{"claimed": f"X_{t}", "params": {}}]}), "")
    F.q = q
    F.engine_for = lambda who, qm=None: "codex"
    d = feeder_state(F, "Cy (GPT-6.1 Terra, xhigh)")
    got = F.claim_fallback("Cy (GPT-6.1 Terra, xhigh)", d, "test")
    assert [x["type"] for x in got] == ["news_items"] and calls[0][calls[0].index("--type") + 1] == "news_items"
    # hand-out: a Codex agent lane (no --tsv) gets market issues only; the single-shot reader (--tsv) gets the rest
    s = F.load(d)
    s["ready"] = [{"task_id": "NI_a", "kind": "news_items", "params_file": "/p", "workdir": "/w", "regions": 3,
                   "zooms": [{"path": "/x", "image": 1, "box": "page", "label": "p"}]},
                  {"task_id": "ML_b_19000101e1", "params_file": "/p", "workdir": "/w", "regions": 2}]
    F.save(d, s)
    F.reader_text = lambda it, brief=False, out="json": "PROMPT"
    _, out = quiet(F.cmd_next, argparse.Namespace(who="Cy (GPT-6.1 Terra, xhigh)", wait=0, one=True, brief=True, tsv=False))
    assert "START ML_b_19000101e1" in out and "NI_a" not in out, out
    _, out = quiet(F.cmd_next, argparse.Namespace(who="Cy (GPT-6.1 Terra, xhigh)", wait=0, one=True, brief=True, tsv=True))
    assert "START NI_a" in out, out
    print("ok   feeder: fallback order bluebook_routes, coop_cards, news_items, stat_table; Codex claims once calibrated; side "
          "tasks never handed to a Codex agent lane")


def test_queue_gate(tmp):
    spec = importlib.util.spec_from_file_location("queue_gate_t", ROOT / "scripts" / "queue.py")
    q = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(q)
    q.WT = q.QPath(tmp / "qwt")
    (tmp / "qwt" / "calibration").mkdir(parents=True)
    who = "Cy (GPT-6.1 Terra, xhigh)"
    assert q.non_claude(who)
    for t in q.CALIBRATED_TYPES:
        assert q.gold_dir(t), t
        assert q.model_gate(who, t) and "MODEL TEST NEEDED" in q.model_gate(who, t)
        (tmp / "qwt" / "calibration" / f"{q.slug(who)}__{t}.json").write_text(json.dumps({"pass": True}))
        assert q.model_gate(who, t) is None, t
    other = "Cy (GPT-6.1 Sol, medium)"                         # calibration is per model and setting
    assert q.model_gate(other, "news_items")
    assert q.model_gate(who, "ads_page")                       # only the calibrated page types
    print("ok   queue: a non-Claude --who claims a fallback page type only after passing its calibration")


def test_single_reader_codex(tmp):
    spec = importlib.util.spec_from_file_location("sr_tt", ROOT / "scripts" / "markets" / "single_reader.py")
    SR = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(SR)
    assert SR.codex_conf("Cy (GPT-6.1 Terra, xhigh)") == ("gpt-6.1-terra", "xhigh")
    assert SR.codex_conf("Cy")[0]
    P = NP[0]
    W = tmp / "wc"
    (W / "img").mkdir(parents=True)
    (W / "img" / "c1.jpg").write_bytes(b"\xff\xd8x")
    pf = tmp / "pc.json"
    pf.write_text(json.dumps(P))
    it = {"task_id": P["task_id"], "params_file": str(pf), "workdir": str(W), "kind": "news_items",
          "zooms": [{"path": str(W / "img" / "c1.jpg"), "image": 1, "box": "1", "label": "column 1 of 3, part 1 of 3"}]}
    replies = [{"ok": True, "text": "{}", "tokens": 7}, {"ok": True, "text": reply_of(NG, P), "tokens": 9}]
    calls, fin = [], []
    SR.codex_call = lambda prompt, images, model, effort, cmd: (calls.append((prompt, images, model, effort)),
                                                                replies[len(calls) - 1])[1]
    SR.single_call = lambda *a, **k: (_ for _ in ()).throw(AssertionError("claude called for a Codex lane"))
    SR.feeder = lambda *a, **k: (fin.append(a), (0, "DONE"))[1]
    a = argparse.Namespace(who="Cy (GPT-6.1 Terra, xhigh)", model="gpt-6.1-terra", effort="xhigh", cmd="codex",
                           engine="codex", issues=1)
    quiet(SR.one_issue, a, it)
    assert len(calls) == 2 and calls[0][1] == [str(W / "img" / "c1.jpg")] and calls[0][2:] == ("gpt-6.1-terra", "xhigh")
    assert calls[0][0].startswith(TT.HEAD["news_items"]) and "failed the format check" in calls[1][0]
    assert fin and fin[0][0] == "finish" and (W / "out" / "items.csv").exists()
    # a rail task is still never read by Codex
    calls.clear(); fin.clear()
    it2 = dict(it, kind="rail_town")
    quiet(SR.rail_one, a, it2)
    assert not calls and fin
    print("ok   single_reader: a Codex lane reads a fallback page task with `codex exec` and its images, retried once")


def test_calibrate_codex(tmp):
    spec = importlib.util.spec_from_file_location("sr_cal", ROOT / "scripts" / "markets" / "single_reader.py")
    SR = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(SR)
    seen = []
    SR.table_tasks.prepare = lambda pf, W: [{"path": "/x.jpg", "image": 1, "box": "page", "label": "p"}]
    SR.SIDE["news_items"] = SR.table_tasks

    def codex(prompt, images, model, effort, cmd):
        tid = next(P["task_id"] for P in NP if P["task_id"] in prompt)
        seen.append((tid, model, effort))
        P = next(P for P in NP if P["task_id"] == tid)
        return {"ok": True, "text": reply_of(NG, P), "tokens": 5}
    SR.codex_call = codex
    a = argparse.Namespace(who="Cy (GPT-6.1 Sol, medium)", type="news_items", engine="codex", cmd=None, model=None,
                           effort=None, workdir=str(tmp / "cal"), score_only=True)
    rc, out = quiet(SR.calibrate, a)
    assert rc == 0 and '"pass": true' in out, out
    assert {s[1:] for s in seen} == {("gpt-6.1-sol", "medium")} and len(seen) == len(NP)
    print("ok   calibrate: --engine codex reads the gold pages with the --who's model; scored here with --score-only")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        os.environ.setdefault("LOC_RATE_FILE", str(t / "loc-rate.json"))
        test_rules_and_prompt()
        test_parse_validate_write(t)
        test_fetch_and_crops(t)
        test_news_gold_scorer(t)
        test_feeder_fallback(t)
        test_queue_gate(t)
        test_single_reader_codex(t)
        test_calibrate_codex(t)
    print("all ok")
