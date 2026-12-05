"""Tiny loc.gov fetch helper. loc.gov's Cloudflare front blocks curl's default user agent;
python-urllib works. Polite: sleeps between calls, retries on 429/5xx."""
import json, time, urllib.request, urllib.error
UA = {"User-Agent": "python-urllib/3 (research; newspaper-scans)"}
_last = [0.0]
def get(url, timeout=120, tries=6, delay=1.0, raw=False):
    for k in range(tries):
        wait = delay - (time.time() - _last[0])
        if wait > 0: time.sleep(wait)
        _last[0] = time.time()
        try:
            b = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()
            return b if raw else json.loads(b)
        except urllib.error.HTTPError as e:
            if e.code == 404: raise
            time.sleep(10 * (k + 1))
        except Exception:
            time.sleep(5 * (k + 1))
    raise RuntimeError("failed: " + url)
