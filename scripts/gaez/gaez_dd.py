"""Degree days from daily min/max temperature (single-sine method) and the monthly approximation.

dd_sine(tmin, tmax, lo, hi): degree days per day above `lo` capped at `hi` (deg C), assuming temperature follows a
sine curve between tmin and tmax over the day (Baskerville-Emin / Schlenker-Roberts). GDD 10-29 = dd_sine(.,.,10,29);
extreme heat EDD>29 = dd_sine(.,.,29,inf).

dd_month(tmin_m, tmax_m, sd, ndays, lo, hi): expected monthly degree days when only monthly mean tmin/tmax are known:
daily tmin/tmax = monthly mean + e, e ~ N(0, sd^2) common to both (day-to-day weather shifts the whole diurnal
cycle), integrated with 20-point Gauss-Hermite quadrature, times ndays. sd is calibrated from GHCN-Daily station
data 1895-1920 by calendar month (see weather_panel.py).
"""
import numpy as np

def _above(tmin, tmax, b):
    """mean over the day of max(T - b, 0) for a sine between tmin and tmax."""
    tmin = np.asarray(tmin, float); tmax = np.asarray(tmax, float)
    M = (tmax + tmin) / 2; W = np.maximum((tmax - tmin) / 2, 1e-9)
    out = np.where(b <= tmin, M - b, 0.0)
    mid = (b > tmin) & (b < tmax)
    th = np.arcsin(np.clip((b - M) / W, -1, 1))
    val = ((M - b) * (np.pi / 2 - th) + W * np.cos(th)) / np.pi
    return np.where(mid, val, out)

def dd_sine(tmin, tmax, lo, hi):
    return _above(tmin, tmax, lo) - (_above(tmin, tmax, hi) if hi < 900 else 0.0)

_X, _W = np.polynomial.hermite_e.hermegauss(20)
_W = _W / _W.sum()

def dd_month(tmin_m, tmax_m, sd, ndays, lo, hi):
    tmin_m = np.asarray(tmin_m, float); tmax_m = np.asarray(tmax_m, float); sd = np.asarray(sd, float)
    acc = np.zeros(np.broadcast(tmin_m, tmax_m, sd).shape)
    for x, w in zip(_X, _W):
        acc = acc + w * dd_sine(tmin_m + sd * x, tmax_m + sd * x, lo, hi)
    acc = np.where(np.isfinite(tmin_m) & np.isfinite(tmax_m), acc, np.nan)
    return acc * ndays
