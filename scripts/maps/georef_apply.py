"""Apply a transform written by 05_georef.py: pixel <-> lon/lat."""
import json, numpy as np
from pyproj import Transformer
_f = Transformer.from_crs(4326, 5070, always_xy=True); _i = Transformer.from_crs(5070, 4326, always_xy=True)
class Georef:
    def __init__(self, path):
        self.t = json.load(open(path)); self.o = self.t["order"]
    def _d(self, p):
        x, y = p[:, 0] / 1000, p[:, 1] / 1000
        return np.c_[np.ones(len(x)), x, y] if self.o == 1 else np.c_[np.ones(len(x)), x, y, x * x, x * y, y * y]
    def pix2ll(self, px, py):
        q = self._d(np.c_[np.atleast_1d(px), np.atleast_1d(py)].astype(float)) @ np.array(self.t["pix2xy"])
        return _i.transform(q[:, 0], q[:, 1])
    def ll2pix(self, lon, lat):
        x, y = _f.transform(np.atleast_1d(lon), np.atleast_1d(lat))
        p = self._d(np.c_[x, y]) @ np.array(self.t["xy2pix"]); return p[:, 0], p[:, 1]
