"""Download PRISM AN 4 km monthly tmax/tmin/ppt 1895-1920 and keep only a clip around KS NE IA OH MI MO.

Source: https://data.prism.oregonstate.edu/time_series/us/an/4km/{var}/monthly/{yyyy}/prism_{var}_us_25m_{yyyymm}.zip
(PRISM Group, Oregon State University, https://prism.oregonstate.edu; free to reproduce with citation).
Each national zip (~2 MB) is downloaded to scratch, clipped to lon -109..-75.5, lat 32.5..50 (6 states + 300 km station buffer) and deleted.
Output (scratch, not committed): {OUT}/{var}_{yyyy}.npy  float32 (12, rows, cols), NaN = no data, plus grid.json.
Usage: nice -n 19 python3 scripts/gaez/prism_fetch.py OUTDIR
"""
import json, os, subprocess, sys, time
import numpy as np, rasterio
from rasterio.windows import from_bounds

OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
BOX = (-109.0, 32.5, -75.5, 50.0)  # 6 states plus a ~300 km station buffer
URL = "https://data.prism.oregonstate.edu/time_series/us/an/4km/{v}/monthly/{y}/prism_{v}_us_25m_{y}{m:02d}.zip"

for v in ["tmax", "tmin", "ppt"]:
    for y in range(1895, 1921):
        fn = f"{OUT}/{v}_{y}.npy"
        if os.path.exists(fn):
            continue
        arr = []
        for m in range(1, 13):
            z = f"{OUT}/tmp_{v}_{y}{m:02d}.zip"
            for k in range(5):
                r = subprocess.run(["curl", "-sf", "--retry", "3", "-o", z, URL.format(v=v, y=y, m=m)])
                if r.returncode == 0:
                    break
                time.sleep(5 * (k + 1))
            else:
                sys.exit(f"failed {v} {y} {m}")
            with rasterio.open(f"/vsizip/{z}/prism_{v}_us_25m_{y}{m:02d}.tif") as src:
                w = from_bounds(*BOX, transform=src.transform).round_offsets().round_lengths()
                a = src.read(1, window=w).astype("float32")
                a[a == src.nodata] = np.nan
                if not os.path.exists(f"{OUT}/grid.json"):
                    t = src.window_transform(w)
                    json.dump({"a": t.a, "c": t.c, "e": t.e, "f": t.f, "shape": a.shape, "crs": str(src.crs)},
                              open(f"{OUT}/grid.json", "w"))
            os.remove(z)
            arr.append(a)
        np.save(fn, np.stack(arr))
        print(v, y, flush=True)
