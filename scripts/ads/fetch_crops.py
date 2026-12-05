"""Fetch ad crops for an ads_transcribe task from the Library of Congress IIIF image server (rate-limited).

python3 -I scripts/ads/fetch_crops.py PARAMS.json OUTDIR
python3 -I scripts/ads/fetch_crops.py --zoom AD_ID X0 Y0 X1 Y1 PARAMS.json OUTDIR   (fractions of the ad crop)
"""
import json, os, sys, time, urllib.request, urllib.error, re

UA = {"User-Agent": "newspaper-scans-research (github.com/captgouda24/Newspaper-scans)"}
MAX_PX = 2000  # long side of saved image


def get(url, path, tries=5):
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=90) as r, open(path + ".part", "wb") as f:
                f.write(r.read())
            os.replace(path + ".part", path)
            return True
        except urllib.error.HTTPError as e:
            if 400 <= e.code < 500 and e.code not in (408, 429):
                print(f"  HTTP {e.code}, not retrying: {url}", file=sys.stderr)
                return False
            wait = 5 * (2 ** k)
            print(f"  retry {k+1} in {wait}s: {e}", file=sys.stderr)
            time.sleep(wait)
        except Exception as e:
            wait = 5 * (2 ** k)
            print(f"  retry {k+1} in {wait}s: {e}", file=sys.stderr)
            time.sleep(wait)
    return False


def region_url(base_url, sub=None):
    # base_url: .../service:.../pct:x,y,w,h/<size>/0/default.jpg  -> rebuild with best-fit size, optional sub-region
    m = re.match(r"(.*)/pct:([\d.]+),([\d.]+),([\d.]+),([\d.]+)/[^/]+/0/default\.jpg$", base_url)
    if not m:
        raise ValueError(base_url)
    svc, x, y, w, h = m.group(1), *map(float, m.groups()[1:])
    if sub:
        x0, y0, x1, y1 = sub
        x, y, w, h = x + w * x0, y + h * y0, w * (x1 - x0), h * (y1 - y0)
    # Never ask the server to enlarge: with !w,h larger than the region's native size, the LoC server upscales
    # and returns a blurred image. Ask for native size ("full") when the region is small enough.
    dims = info(svc)
    if dims:
        native = max(dims[0] * w / 100, dims[1] * h / 100)
        size = f"!{MAX_PX},{MAX_PX}" if native > MAX_PX else "full"
    else:
        size = f"!{MAX_PX},{MAX_PX}"
    return f"{svc}/pct:{x:.4f},{y:.4f},{w:.4f},{h:.4f}/{size}/0/default.jpg"


_INFO = {}


def info(svc):
    """(width, height) of the full page image, or None if info.json can't be read."""
    if svc not in _INFO:
        _INFO[svc] = None
        for k in range(3):
            try:
                req = urllib.request.Request(svc + "/info.json", headers=UA)
                with urllib.request.urlopen(req, timeout=90) as r:
                    d = json.load(r)
                _INFO[svc] = (d["width"], d["height"])
                break
            except urllib.error.HTTPError as e:
                if 400 <= e.code < 500 and e.code not in (408, 429):
                    break
                print(f"  info.json retry {k+1}: {e}", file=sys.stderr)
                time.sleep(5 * (2 ** k))
            except Exception as e:
                print(f"  info.json retry {k+1}: {e}", file=sys.stderr)
                time.sleep(5 * (2 ** k))
        time.sleep(1.0)
    return _INFO[svc]


def enlarge(path, min_long=1200):
    """Enlarge a small zoom locally (adds no detail, but makes small type easier to view). Needs Pillow."""
    try:
        from PIL import Image
    except ImportError:
        return
    im = Image.open(path)
    long = max(im.size)
    if long < min_long:
        f = min_long / long
        im.resize((round(im.size[0] * f), round(im.size[1] * f)), Image.LANCZOS).save(path, quality=92)


def fetch_region(base_url, path, sub=None):
    """Fetch a region; if the batch id 404s (LoC reissued the batch as _ver02, _ver03 ...), try later versions.
    Returns (ok, note). A reissued batch may be rescanned or recropped, so the note asks the transcriber to check."""
    url = region_url(base_url, sub)
    if get(url, path):
        return True, ""
    m = re.search(r"(batch_[a-z0-9_]+?_ver)(\d\d)", base_url)
    if m:
        for v in range(int(m.group(2)) + 1, int(m.group(2)) + 4):
            alt = base_url.replace(m.group(0), f"{m.group(1)}{v:02d}")
            try:
                ok = get(region_url(alt, sub), path, tries=2)
            except ValueError:
                ok = False
            if ok:
                return True, f"batch reissued as {m.group(1)}{v:02d}: check the crop shows the ad; if not, use legible 'no' with a note"
    return False, ""


def main():
    args = sys.argv[1:]
    zoom = None
    if args and args[0] == "--zoom":
        zoom = (args[1], tuple(map(float, args[2:6])))
        args = args[6:]
    params, out = args
    os.makedirs(out, exist_ok=True)
    P = json.load(open(params))
    ads = {a["ad_id"]: a for a in P["ads"]}
    if zoom:
        aid, sub = zoom
        n = len([f for f in os.listdir(out) if f.startswith(aid + "_zoom")]) + 1
        path = os.path.join(out, f"{aid}_zoom{n}.jpg")
        ok, note = fetch_region(ads[aid]["iiif_region_url"], path, sub)
        if note:
            print(note)
        if ok:
            enlarge(path)
        print(path if ok else "FAILED")
        return
    idx, notes = {}, {}
    for i, (aid, a) in enumerate(ads.items()):
        path = os.path.join(out, f"{aid}.jpg")
        if os.path.exists(path):
            idx[aid] = path
            continue
        ok, note = fetch_region(a["iiif_region_url"], path)
        idx[aid] = path if ok else "fetch_failed"
        if note:
            notes[aid] = note
        print(f"{i+1}/{len(ads)} {aid} {'ok' if ok else 'FAILED'} {note}")
        time.sleep(1.0)
    json.dump(idx, open(os.path.join(out, "index.json"), "w"), indent=1)
    if notes:
        json.dump(notes, open(os.path.join(out, "fetch_notes.json"), "w"), indent=1)
        print(f"{len(notes)} crops came from a reissued batch; see fetch_notes.json")
    print(f"done: {sum(v != 'fetch_failed' for v in idx.values())}/{len(idx)} crops")


main()
