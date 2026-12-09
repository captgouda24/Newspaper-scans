"""Unit tests of scripts/markets/staged_images.py and its use in haiku_screen.page_views and prefetch_zooms.prefetch:
a staged page is read with no LoC request; a hung Hugging Face download falls back to LoC after the timeout.
No network (a fake shard in a temp dir; LoC calls raise or are counted), a few seconds.

  python3 scripts/tests/test_staged_images.py      # or: python3 -m pytest scripts/tests/test_staged_images.py
"""
import io, json, os, sys, tarfile, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "markets"))
import staged_images as SI  # noqa: E402
import haiku_screen  # noqa: E402
import prefetch_zooms  # noqa: E402

BATCH, LCCN, DATE = "test_batch_ver01", "sn00000001", "1890-05-23"


def page(k):
    return {"page_id": f"{LCCN}_{DATE.replace('-', '')}_e1_s{k:02d}", "lccn": LCCN, "paper": "x", "pub_date": DATE,
            "edition": 1, "page_seq": k, "issue_n_pages": 2, "batch": BATCH, "resolve": True}


def shard(d):
    """A fake shard: page 2 staged (2400 x 3000 = 75% of 3200 x 4000); page 1 not."""
    from PIL import Image, ImageDraw
    im = Image.new("L", (2400, 3000), 230)
    ImageDraw.Draw(im).rectangle([1200, 1500, 1800, 2100], fill=20)
    b = io.BytesIO(); im.save(b, "JPEG", quality=85)
    name = f"{LCCN}_18900523_e1_s02.jpg"
    man = {"issue": "ML_x", "lccn": LCCN, "date": DATE, "edition": 1,
           "pages": [{"page_seq": 2, "file": name, "width": 2400, "height": 3000, "regions": [[0.5, 0.5, 0.75, 0.7]]}]}
    (d / f"{BATCH}.manifest.jsonl").write_text(json.dumps(man) + "\n")
    with tarfile.open(d / f"{BATCH}.tar", "w") as t:
        for n, data in (("manifest.jsonl", json.dumps(man).encode()), (name, b.getvalue())):
            ti = tarfile.TarInfo(n); ti.size = len(data); t.addfile(ti, io.BytesIO(data))


def reset():
    SI._BATCH.clear(); SI._TAR.clear(); SI._LOCKS.clear()


def no_loc(calls, fail=True):
    def get(url, *a, **k):
        calls.append(url)
        if fail:
            raise RuntimeError("LoC request: " + url)
        return None
    for F in (haiku_screen._fetcher(), prefetch_zooms._tiles()):
        F.get = get
    prefetch_zooms._run = lambda args: calls.append(args) or ""


def issue(W):
    P = os.path.join(W, "params.json")
    json.dump({"task_id": "ML_x", "pages": [page(1), page(2)]}, open(P, "w"))
    json.dump({"regions": [{"page_id": page(2)["page_id"], "page_seq": 2, "box": [0.5, 0.5, 0.75, 0.7]}],
               "pages_without_ocr": [2]}, open(os.path.join(W, "regions.json"), "w"))
    return P


def test_staged_no_loc():
    from PIL import Image
    with tempfile.TemporaryDirectory() as td:
        d = Path(td); shard(d); reset()
        SI._dl = lambda name: (str(d / name) if (d / name).exists() else (_ for _ in ()).throw(FileNotFoundError(name)))
        calls = []; no_loc(calls)
        assert SI.page_image(page(1)) is None                       # not staged
        t0 = time.time()
        while SI.page_image(page(2)) is None and time.time() - t0 < 10:   # the tar loads in a background thread
            time.sleep(0.05)
        im = SI.page_image(page(2))
        assert im.size == (2400, 3000)
        v = haiku_screen.page_views(page(2), os.path.join(td, "pages"))
        assert v and Image.open(v[0]).size[0] <= 1600
        W = os.path.join(td, "w"); os.makedirs(W)
        z = prefetch_zooms.prefetch(issue(W), W)
        assert [x["kind"] for x in z] == ["zoom", "zoom", "overview"]    # + the continuation zoom (0.77-0.90)
        assert z[1]["box"] == [0.49, 0.77, 0.76, 0.9] and z[0]["box"][0::2] == [0.49, 0.76], z
        # box 0.48-0.76 x 0.40-0.80 (padded 0.10 above and below since 2026-12-09) of a 3200 x 4000 page is 896 x 1600
        # full-size px: LoC sends that, the reader gets 75%
        zi = Image.open(z[0]["path"])
        assert abs(zi.size[1] - 0.75 * 1600) <= 2, zi.size
        assert calls == [], calls


def test_hung_download_falls_back():
    with tempfile.TemporaryDirectory() as td:
        reset()
        SI._dl = lambda name: time.sleep(60)
        SI.TIMEOUT = 0.5
        calls = []; no_loc(calls, fail=False)
        t0 = time.time()
        assert SI.page_image(page(2)) is None
        assert haiku_screen.page_views(page(2), os.path.join(td, "pages")) is None   # went to LoC (which "failed")
        assert time.time() - t0 < 3 and calls                        # one timeout per batch, then straight to LoC
        assert SI._BATCH[BATCH][1] is None


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("ok", name)
