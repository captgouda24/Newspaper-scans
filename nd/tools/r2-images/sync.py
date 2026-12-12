#!/usr/bin/env python3
"""Copy the private registry's layer files into the R2 bucket, through the nd-images Worker.
Usage: sync.py [registry data dir]      (default ~/src/docker/nd/registry/data)
Every file under docker/registry/v2/blobs/ that the bucket does not have at the same size is uploaded, in 64 MB parts,
four at a time. Run it after every push to the registry (nd/worker/build_image.sh does): the registry sends pulls of
layers to the Worker, so a layer that is not in the bucket cannot be pulled.
Needs ~/.nd-vast/r2_upload_key. ND_IMAGES_URL overrides the Worker address.
The upload can be capped while it runs, for a shared uplink: `nd/tools/upcap on [kB/s]` and `nd/tools/upcap off` write
the cap to ~/.nd-vast/up_kbps, which is looked at about once a second (0 or no file: no cap). ND_UP_KBPS sets the cap
for a run when that file is absent."""
import json, os, sys, time, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

URL = os.environ.get("ND_IMAGES_URL", "https://nd-images.tteles.workers.dev")
KEY = (Path.home() / ".nd-vast/r2_upload_key").read_text().strip()
ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else Path.home() / "src/docker/nd/registry/data")
PART = 64 * 1024 * 1024
CAP = Path.home() / ".nd-vast/up_kbps"                 # the cap in kB/s for the whole run, changed with nd/tools/upcap
_cap = [0.0, 0.0]                                      # value, when it was last looked up


def kbps():
    if time.time() - _cap[1] > 1:
        try: v = float(CAP.read_text().split()[0])
        except (OSError, ValueError, IndexError): v = float(os.environ.get("ND_UP_KBPS") or 0)
        _cap[0], _cap[1] = max(0.0, v), time.time()
    return _cap[0]


def slowly(data):
    """`data` in 16 kB pieces, paced so that four uploads together stay under the cap of the moment."""
    step = 16 * 1024
    for i in range(0, len(data), step):
        t = time.time(); yield data[i:i + step]; k = kbps()
        if k: time.sleep(max(0.0, step / (k * 1000 / 4) - (time.time() - t)))


def call(method, op, params, data=None, tries=5):
    u = f"{URL}/_up/{op}?{urllib.parse.urlencode(params)}"
    for t in range(tries):
        try:
            hdr = {"x-upload-key": KEY, "User-Agent": "nd-worker"}; body = data
            if data and len(data) > 64 * 1024: body = slowly(data); hdr["Content-Length"] = str(len(data))
            r = urllib.request.Request(u, method=method, data=body, headers=hdr)
            return json.load(urllib.request.urlopen(r, timeout=600))
        except urllib.error.HTTPError as e:
            if e.code == 404 and op == "head": return None
            if t == tries - 1: raise
        except OSError:
            if t == tries - 1: raise
        time.sleep(3 * (t + 1))


def upload(f, key):
    size = f.stat().st_size
    if size <= PART:
        call("PUT", "put", {"key": key}, f.read_bytes()); return
    uid = call("POST", "create", {"key": key})["uploadId"]
    def part(n):
        with open(f, "rb") as fh:
            fh.seek((n - 1) * PART); return call("PUT", "part", {"key": key, "uploadId": uid, "n": n}, fh.read(PART))
    with ThreadPoolExecutor(4) as ex: parts = list(ex.map(part, range(1, (size + PART - 1) // PART + 1)))
    call("POST", "complete", {"key": key, "uploadId": uid}, json.dumps(parts).encode())


def main():
    files = sorted((ROOT / "docker/registry/v2/blobs").rglob("data")); sent = skipped = 0; t0 = time.time(); nbytes = 0
    for f in files:
        key = f.relative_to(ROOT).as_posix(); size = f.stat().st_size
        have = call("GET", "head", {"key": key})
        if have and have.get("size") == size: skipped += 1; continue
        upload(f, key); sent += 1; nbytes += size
        print(f"  sent {key.split('/')[-2][:12]} {size / 1e6:.0f} MB", flush=True)
    dt = max(time.time() - t0, 1e-6)
    print(f"{sent} layer files sent ({nbytes / 1e9:.2f} GB, {nbytes / 1e6 / dt:.0f} MB/s), {skipped} already there")


if __name__ == "__main__":
    main()
