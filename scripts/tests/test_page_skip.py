"""Tests of the page-skip setting (scripts/markets/page_skip.py, single_reader.read_issue; notes/page_skip.md): OFF by
default (one call with every image); with it on, the Haiku-local page is read alone first, the other pages are
skipped when that reading has a local report with enough products, and read in a second call (readings merged)
when it does not; no Haiku-local page or one page only: one call as before. The model calls are replaced by a stub;
no network, under a few seconds (the place lookup loads its gazetteer once).

  python3 scripts/tests/test_page_skip.py      # or: python3 -m pytest scripts/tests/test_page_skip.py
"""
import json, os, shutil, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import compact_tsv  # noqa: E402
import page_skip  # noqa: E402
import single_reader as sr  # noqa: E402

LCCN = "sn83035083"          # Ravenna, Ohio (as in test_codex_single.py)
TID = f"ML_{LCCN}_18700113e1"
PID = LCCN + "_18700113_e1_s{:02d}"

ROWS8 = "".join(f"\t\t{c}\t\t{p}\tper bu\tb\t1\n" for c, p in
                (("Wheat", "1 10"), ("Corn", "40"), ("Oats", "30"), ("Rye", "60"), ("Barley", "50"),
                 ("Butter", "20"), ("Eggs", "15"), ("Potatoes", "50")))
LOCAL8 = "P\t3\nR\t3\t0.5 0.72 0.7 0.99\tM\tHOME MARKETS.\t\t\t\t\n" + ROWS8
LOCAL2 = "P\t3\nR\t3\t0.5 0.72 0.7 0.99\tM\tHOME MARKETS.\t\t\t\t\n\t\tWheat\t\t1 10\tper bu\tb\t1\n" \
         "\t\tCorn\t\t40\tper bu\tb\t1\n"
PAGE1 = "P\t1\nR\t1\t0.1 0.1 0.3 0.4\tM\tProduce.\tRavenna\t\t\t\n\t\tHay\t\t8 00\tper ton\tb\t1\n"


class Kit:
    """a temp issue with images on pages 1 and 3; Haiku called page 3 local (unless haiku=())"""

    def __init__(self, haiku=(3,), pages=(1, 3)):
        self.d = tempfile.mkdtemp(prefix="page_skip_")
        t = Path(self.d)
        self.P = t / "params.json"
        self.P.write_text(json.dumps({"task_id": TID, "pages": [
            {"page_id": PID.format(s), "lccn": LCCN, "place": "ravenna", "state": "Ohio", "page_seq": s}
            for s in (1, 2, 3, 4)]}))
        boxes = {1: [0.05, 0.05, 0.35, 0.45], 3: [0.49, 0.7, 0.71, 1.0]}
        (t / "regions.json").write_text(json.dumps({
            "pages": [{"page_seq": s, "candidates": 2} for s in (1, 2, 3, 4)],
            "regions": [{"page_id": PID.format(s), "page_seq": s, "box": boxes[s], "ocr_hint": "Wheat 1 10"}
                        for s in pages],
            "haiku_screen": {"local_pages": list(haiku), "screened": [1, 2, 3, 4]}}))
        (t / "out").mkdir()
        (t / "out" / "issue.json").write_text(json.dumps({"schema": compact_tsv.SCHEMA, "issue": TID, "reports": [],
                                                          "pages_checked": [], "screen": None, "notes": None}))
        self.zooms = []
        for s in pages:
            img = t / f"z{s}.jpg"
            img.write_bytes(b"\xff\xd8\xff")
            self.zooms.append({"path": str(img), "page_seq": s, "page_id": PID.format(s), "box": boxes[s],
                               "kind": "zoom"})
        (t / "zooms.json").write_text(json.dumps(self.zooms))
        self.calls = []

    def stub(self, replies):
        """replace single_reader.ask: answer each call by the pages it was shown"""
        def ask(tid, P, zooms, model, effort, cmd, engine="claude", extra=None):
            seqs = tuple(sorted({z["page_seq"] for z in zooms}))
            self.calls.append(seqs)
            return dict(text=replies[seqs], ok=True, cost=0.01, tokens=1000 * len(zooms), error=None)
        sr.ask = ask

    def tsv(self):
        return (Path(self.d) / compact_tsv.TSV_NAME).read_text()

    def close(self):
        shutil.rmtree(self.d, ignore_errors=True)


_ASK = sr.ask


def _run(kit, replies, skip):
    kit.stub(replies)
    try:
        return sr.read_issue(TID, str(kit.P), kit.d, kit.zooms, skip=skip)
    finally:
        sr.ask = _ASK


def test_off_by_default():
    assert os.environ.get("MARKET_PAGE_SKIP") or page_skip.ENABLED is False
    k = Kit()
    try:
        r = _run(k, {(1, 3): PAGE1.replace("P\t1", "P\t1 3") + LOCAL8.split("\n", 1)[1]}, skip=None)
        assert k.calls == [(1, 3)] and r["ok"] and "page_skip" not in r, (k.calls, r)
    finally:
        k.close()


def test_first_page_choice():
    k = Kit()
    try:
        reg = json.loads((Path(k.d) / "regions.json").read_text())
        assert page_skip.first_page(k.zooms, reg) == 3                       # the Haiku-local page, not page 1
        assert page_skip.first_page(k.zooms[:1], reg) is None                 # one page: nothing to skip
        reg["haiku_screen"]["local_pages"] = []
        assert page_skip.first_page(k.zooms, reg) is None                     # no Haiku-local page: no two stages
        reg["haiku_screen"]["local_pages"] = [1, 3]
        reg["regions"][1]["ocr_hint"] = "HOME MARKET. Wheat 1 10"           # strong local cue breaks the tie
        assert page_skip.first_page(k.zooms, reg) == 3
    finally:
        k.close()


def test_skip_when_first_page_definitely_local():
    k = Kit()
    try:
        r = _run(k, {(3,): LOCAL8}, skip=True)
        assert k.calls == [(3,)], k.calls                                     # page 1 never shown
        assert r["ok"] and r["page_skip"] == {"first": 3, "skipped": [1], "second_call": False}, r
        d = compact_tsv.parse(k.tsv(), TID)
        assert len(d["reports"]) == 1 and len(d["reports"][0]["rows"]) == 8
        assert "page skip" in (d["notes"] or "") and "pages 1 not read" in d["notes"], d["notes"]
        shown = json.loads((Path(k.d) / "zooms.json").read_text())
        assert {z["page_seq"] for z in shown} == {3}                          # finish repairs against what was shown
    finally:
        k.close()


def test_second_call_when_not_enough_products():
    k = Kit()
    try:
        r = _run(k, {(3,): LOCAL2, (1,): PAGE1}, skip=True)
        assert k.calls == [(3,), (1,)], k.calls
        assert r["ok"] and r["page_skip"]["second_call"] and r["tokens"] == 2000, r
        d = compact_tsv.parse(k.tsv(), TID)
        assert sorted(x["page_seq"] for x in d["reports"]) == [1, 3] and d["pages_checked"] == [1, 3], d
        shown = json.loads((Path(k.d) / "zooms.json").read_text())
        assert sorted(z["page_seq"] for z in shown) == [1, 3]
    finally:
        k.close()


def test_threshold_setting():
    k = Kit()
    old = page_skip.MIN_PRODUCTS
    try:
        page_skip.MIN_PRODUCTS = 2
        r = _run(k, {(3,): LOCAL2}, skip=True)
        assert k.calls == [(3,)] and r["page_skip"]["skipped"] == [1], (k.calls, r)
    finally:
        page_skip.MIN_PRODUCTS = old
        k.close()


def test_no_haiku_local_page_reads_whole_issue():
    k = Kit(haiku=())
    try:
        both = "P\t1 3\n" + PAGE1.split("\n", 1)[1] + LOCAL8.split("\n", 1)[1]
        r = _run(k, {(1, 3): both}, skip=True)
        assert k.calls == [(1, 3)] and "page_skip" not in r, (k.calls, r)
    finally:
        k.close()


def test_distant_report_does_not_count_as_local():
    rd = compact_tsv.parse(LOCAL8.replace("HOME MARKETS.\t", "CHICAGO MARKETS.\tChicago"), TID)
    assert page_skip.local_products(rd, LCCN) == set()
    rl = compact_tsv.parse(LOCAL8, TID)
    assert len(page_skip.local_products(rl, LCCN)) == 8
    assert page_skip.definitely_local(rl, LCCN, 8) and not page_skip.definitely_local(rl, LCCN, 9)


def test_merge_readings():
    a = {"pages_checked": [3], "reports": [{"page_seq": 3}], "notes": "x"}
    b = {"pages_checked": [1], "reports": [{"page_seq": 1}], "notes": None}
    m = page_skip.merge_readings(a, b)
    assert m["pages_checked"] == [1, 3] and [r["page_seq"] for r in m["reports"]] == [3, 1] and m["notes"] == "x"


if __name__ == "__main__":
    n = 0
    for name, f in list(globals().items()):
        if name.startswith("test_") and callable(f):
            f()
            n += 1
            print("ok", name)
    print(f"{n} tests passed")
