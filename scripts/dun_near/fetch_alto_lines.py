#!/usr/bin/env python3
"""Fetch the Library of Congress OCR (ALTO XML) of Dun Reference Book images and keep only a compact copy: page size,
and per text line its box and words (x, y, w, h, text). About 1/10 of the XML. One storage-services request per image
(several in flight, since LoC takes 3-40 s per file), through scripts/loc_rate.py (shared machine clock) plus our own floor of --gap seconds, so a bulk run stays well under
the published limit and leaves room for the market_local readers.

  LOC_RATE_FILE=<live checkout>/work/loc-rate.json \
  python3 scripts/dun_near/fetch_alto_lines.py OUTDIR VOL:FIRST:LAST [VOL:FIRST:LAST ...] [--gap 1.5]

Writes OUTDIR/<vol>/<img>.json.gz (resumable; "missing" marker files for images with no OCR).
"""
import argparse, gzip, json, os, sys, time, urllib.request, urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent))
import loc  # noqa: E402
import threading
from concurrent.futures import ThreadPoolExecutor
LOCK, LAST = threading.Lock(), 0.0


def compact(xml_bytes):
    root = ET.fromstring(xml_bytes)
    A = root.tag.split("}")[0] + "}" if root.tag.startswith("{") else ""
    page = root.find(f".//{A}Page")
    out = dict(W=int(float(page.get("WIDTH"))), H=int(float(page.get("HEIGHT"))), lines=[])
    for ln in root.iter(A + "TextLine"):
        box = [int(float(ln.get(k, 0))) for k in ("HPOS", "VPOS", "WIDTH", "HEIGHT")]
        ws = [[int(float(s.get("HPOS", 0))), int(float(s.get("VPOS", 0))), int(float(s.get("WIDTH", 0))),
               int(float(s.get("HEIGHT", 0))), s.get("CONTENT", "")] for s in ln.findall(A + "String")]
        if not ws and box[2] < 200:
            continue
        out["lines"].append(box + [ws])
    return out


def fetch(vol, img, outdir, gap):
    f = Path(outdir) / vol / f"{img:04d}.json.gz"
    miss = f.with_suffix("").with_suffix(".missing")
    if f.exists() or miss.exists():
        return "cached"
    f.parent.mkdir(parents=True, exist_ok=True)
    url = loc.ALTO.format(id=vol, img=img)
    for k in range(4):
        with LOCK:                      # this process starts at most one request per `gap` seconds
            global LAST
            time.sleep(max(0, LAST + gap - time.time())); LAST = time.time()
        loc.loc_rate.wait(url)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": loc.UA, "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=120) as r:
                data = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    data = gzip.decompress(data)
            if b"captcha" in data[:3000].lower():
                loc.loc_rate.backoff(url); continue
            d = compact(data)
            tmp = f.with_suffix(".part")
            with gzip.open(tmp, "wt") as g:
                json.dump(d, g, separators=(",", ":"))
            os.replace(tmp, f)
            return "ok"
        except urllib.error.HTTPError as e:
            if e.code == 404:
                miss.write_text(""); return "missing"
            if e.code == 429:
                loc.loc_rate.backoff(url)
            time.sleep(5 * (k + 1))
        except ET.ParseError:           # often a truncated download: retry, and give up only after the last try
            if k == 3:
                miss.write_text("parse"); return "missing"
            time.sleep(5 * (k + 1))
        except Exception:
            time.sleep(5 * (k + 1))
    return "failed"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir"); ap.add_argument("specs", nargs="+"); ap.add_argument("--gap", type=float, default=1.5)
    ap.add_argument("--threads", type=int, default=4, help="requests in flight (LoC answers slowly: 3-40 s a file)")
    a = ap.parse_args()
    for spec in a.specs:
        vol, first, last, *step = spec.split(":")     # VOL:FIRST:LAST[:STEP] (STEP: every n-th image, for sampling)
        with ThreadPoolExecutor(a.threads) as ex:
            res = list(ex.map(lambda i: fetch(vol, i, a.outdir, a.gap), range(int(first), int(last) + 1, int(step[0]) if step else 1)))
        print(vol, first, last, {k: res.count(k) for k in set(res)}, flush=True)


if __name__ == "__main__":
    main()
