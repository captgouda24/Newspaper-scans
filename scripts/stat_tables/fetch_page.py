#!/usr/bin/env python3
"""Fetch the page image of a stat_table / news_items task and cut it into overlapping crops for reading.

  python3 scripts/stat_tables/fetch_page.py --params <params.json> --out <dir> [--rotate 90] [--strips 3]
                                            [--leaf N] [--width 2400]

Writes <dir>/page.jpg (the whole page, rotated if asked) and, when Pillow is installed, <dir>/crop_1.jpg ...: N
horizontal strips with 8% overlap (for a narrow, tall table, --vertical cuts columns instead). --leaf reads a
neighbouring leaf (archive.org leaf numbers sometimes differ by one from the OCR's). Images come from the params'
image_url (archive.org, the project's User-Agent, at most one request every 2 seconds on this machine) and, if that
fails, image_alt (the Hugging Face copy, where there is one). Standard library only, except the optional crops.
"""
import argparse, json, os, re, sys, tempfile, time, urllib.request
from pathlib import Path

UA = "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
PACE_S = 2.0
STAMP = Path(tempfile.gettempdir()) / "stat_tables_fetch.last"


def _pace():
    try:
        wait = PACE_S - (time.time() - STAMP.stat().st_mtime)
        if wait > 0:
            time.sleep(wait)
    except OSError:
        pass
    try:
        STAMP.touch()
    except OSError:
        pass


def get(url, tries=3, timeout=120):
    err = None
    for i in range(tries):
        _pace()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:      # noqa: BLE001 (network: retried, then reported)
            err = e
            if getattr(e, "code", None) in (404, 403):
                break
            if getattr(e, "code", None) in (429, 503):
                time.sleep(30 * (i + 1))     # the server asks us to slow down
            else:
                time.sleep(3 * (i + 1))
    raise RuntimeError(f"could not fetch {url}: {err}")


def leaf_url(url, leaf, width=None):
    """The same image URL for another leaf (archive.org .../page/n<leaf>[_w<width>].jpg)."""
    u = re.sub(r"/page/n\d+", f"/page/n{int(leaf)}", url)
    if width:
        u = re.sub(r"(/page/n\d+)(_w\d+)?\.jpg", rf"\1_w{int(width)}.jpg", u)
    return u


def crops(img_path, out, strips=3, vertical=False, rotate=0):
    try:
        from PIL import Image
    except ImportError:
        return []
    im = Image.open(img_path)
    if rotate:
        im = im.rotate(-rotate, expand=True)    # PIL turns counter-clockwise; --rotate is clockwise
        im.save(img_path, quality=92)
    W, H = im.size
    n = max(1, strips)
    size = (H if not vertical else W) / n
    ov = int(size * 0.08)
    made = []
    for k in range(n):
        a, b = max(0, int(k * size) - ov), min(H if not vertical else W, int((k + 1) * size) + ov)
        box = (0, a, W, b) if not vertical else (a, 0, b, H)
        p = Path(out) / f"crop_{k + 1}.jpg"
        im.crop(box).save(p, quality=92)
        made.append(str(p))
    return made


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--params", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--leaf", type=int, help="read this leaf instead of the task's (a neighbour)")
    ap.add_argument("--rotate", type=int, default=0, choices=(0, 90, 180, 270))
    ap.add_argument("--strips", type=int, default=3)
    ap.add_argument("--vertical", action="store_true")
    ap.add_argument("--width", type=int, default=0, help="archive.org image width (default: the params' URL)")
    a = ap.parse_args(argv)
    P = json.loads(Path(a.params).read_text(encoding="utf-8"))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    leaf = a.leaf if a.leaf is not None else P.get("leaf")
    urls = []
    if P.get("image_url"):
        urls.append(leaf_url(P["image_url"], leaf, a.width) if leaf is not None else P["image_url"])
    if P.get("image_alt") and (a.leaf is None or a.leaf == P.get("leaf")):
        urls.append(P["image_alt"])
    data, used, errs = None, None, []
    for u in urls:
        try:
            data, used = get(u), u
            break
        except RuntimeError as e:
            errs.append(str(e))
    if data is None:
        sys.exit("NO IMAGE: " + " | ".join(errs or ["the params name no image"]))
    page = out / "page.jpg"
    page.write_bytes(data)
    made = crops(page, out, a.strips, a.vertical, a.rotate)
    print(json.dumps({"leaf": leaf, "image": str(page), "from": used, "crops": made,
                      "note": "" if made or a.strips <= 1 else "Pillow not installed: no crops; read page.jpg in parts"},
                     indent=1))


if __name__ == "__main__":
    main()
