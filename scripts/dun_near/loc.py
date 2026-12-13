"""LoC fetches for the Dun-near-papers scripts: every request goes through scripts/loc_rate.py, sharing the machine's
rate file (set LOC_RATE_FILE to the live checkout's work/loc-rate.json so all processes share one clock), with an
honest User-Agent and a local cache."""
import os, sys, time, urllib.request, urllib.error
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parents[1]))
import loc_rate  # noqa: E402

UA = "newspaper-scans-dun-near/0.1 (research; github.com/captgouda24/Newspaper-scans)"
IIIF = "https://tile.loc.gov/image-services/iiif/service:stb:stbdandb:{id}:{img:04d}"
ALTO = "https://tile.loc.gov/storage-services/service/stb/stbdandb/{id}/{img:04d}.alto.xml"


def get(url, path, tries=4):
    """Download url to path (cached). Returns path or None."""
    path = Path(path)
    if path.exists() and path.stat().st_size > 200:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    for k in range(tries):
        loc_rate.wait(url)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=90) as r:
                data = r.read()
            if b"captcha" in data[:3000].lower():
                loc_rate.backoff(url); continue
            tmp = path.with_suffix(path.suffix + ".part"); tmp.write_bytes(data); os.replace(tmp, path)
            return path
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if e.code == 429:
                loc_rate.backoff(url)
            time.sleep(3 * (k + 1))
        except Exception:
            time.sleep(3 * (k + 1))
    return None
