"""Shared helpers for the yearbook Phase 2 pilot: polite HTTP with a disk cache, paths."""
import json, os, time, urllib.request, urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CACHE = Path(os.environ.get("YB_PILOT_CACHE", "/home/user/yb_cache/pilot"))
DATA = ROOT / "data" / "yearbooks" / "pilot"
INVENTORY = ROOT / "data" / "yearbooks" / "inventory" / "yearbooks_inventory.csv"
UA = "Mozilla/5.0 (compatible; yearbook-research-pilot; one request per second)"
HF_REPO = "captgouda24/newspaper-ads-data"
_last = {}


def get(url, dest=None, min_gap=1.0, retries=4, timeout=120):
    """GET url politely (>= min_gap s between requests to the same host). If dest exists, return it (cache)."""
    if dest is not None:
        dest = Path(dest)
        if dest.exists() and dest.stat().st_size > 0:
            return dest.read_bytes()
    host = url.split("/")[2]
    err = None
    for a in range(retries):
        wait = _last.get(host, 0) + min_gap - time.time()
        if wait > 0:
            time.sleep(wait)
        _last[host] = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                b = r.read()
            if dest is not None:
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_suffix(dest.suffix + ".part")
                tmp.write_bytes(b)
                tmp.replace(dest)
            return b
        except urllib.error.HTTPError as e:
            err = e
            if e.code in (400, 401, 403, 404, 410):
                break
            time.sleep(5 * 2 ** a)
        except Exception as e:  # network
            err = e
            time.sleep(5 * 2 ** a)
    raise RuntimeError(f"GET failed {url}: {err!r}")


def ia_metadata(ident):
    f = CACHE / "ia_meta" / f"{ident}.json"
    return json.loads(get(f"https://archive.org/metadata/{ident}", f))


def thumb_url(source, ident, leaf, width=300):
    """leaf: 0-based image index (IA) / 1-based page (Texas portal)."""
    if source == "texas_portal":
        return f"https://texashistory.unt.edu/iiif/ark:/67531/{ident}/m1/{leaf}/full/{width},/0/default.jpg"
    return f"https://iiif.archive.org/iiif/{ident}${leaf}/full/{width},/0/default.jpg"
