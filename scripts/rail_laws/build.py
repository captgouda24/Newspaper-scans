#!/usr/bin/env python3
"""Build data/rail_laws/{laws.csv,federal.csv,panel.csv} from the hand-coded rows in scripts/rail_laws/rows/.

Each rows/<ST>.py defines ROWS, a list of dicts (one per act, commission schedule or court decision).
rows/federal.py defines FEDERAL. See data/rail_laws/README.md for the codebook and coding rules.

Usage: python3 scripts/rail_laws/build.py
"""
import csv, datetime as dt, importlib.util, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
ROWDIR = pathlib.Path(__file__).resolve().parent / "rows"
OUT = ROOT / "data" / "rail_laws"
Y0, Y1 = 1865, 1925

LAW_COLS = ["law_id", "state", "year_enacted", "date_enacted", "date_effective", "date_ended", "end_how",
            "law_types", "grain_specific", "covers_grain", "commission_powers", "provisions", "numeric_details",
            "citation", "source_urls", "quote", "source_type", "verified_primary", "coding_confidence", "notes"]
FED_COLS = ["event_id", "kind", "name", "date", "citation", "effect", "source_urls", "source_type", "notes"]

# law_types vocabulary (a row may carry several, separated by ';')
TYPES = {
    "commission": "creates or restructures a railroad commission/commissioner; commission_powers gives its power",
    "max_freight_rates": "statutory maximum freight-rate schedule or distance tariff",
    "commission_rate_schedule": "maximum freight schedule actually prescribed by a commission",
    "passenger_rate_cap": "maximum passenger fare",
    "anti_discrimination": "prohibits unjust discrimination between persons/places (incl. equal-rates clauses)",
    "long_short_haul": "prohibits charging more for a shorter than a longer haul (in same direction)",
    "pooling_ban": "prohibits pooling of freight or earnings",
    "rebate_ban": "prohibits rebates, drawbacks, special rates",
    "pass_ban": "prohibits free passes",
    "tariff_publication": "requires posting/filing of tariffs",
    "joint_rates": "commission power over joint/through rates",
    "warehouse_regulation": "licensing/bonding/receipts/supervision of public grain warehouses or elevators",
    "elevator_rate_cap": "statutory or commission maximum storage/handling charges at elevators/warehouses",
    "grain_inspection": "state grain inspection and/or grading",
    "elevator_access": "railroads must allow elevators/warehouses on right of way, side-tracks, or connections",
    "car_distribution": "railroads must furnish cars without discrimination (incl. to farmers / flat warehouses)",
    "grain_trade": "other grain-market rules (e.g. bans on grain-buyer combinations, weighing)",
    "coop_enabling": "general cooperative-association enabling act",
    "constitution": "constitutional provision",
    "repeal": "repeals earlier regulation",
    "court_invalidation": "court decision invalidating (or upholding, see notes) a state law",
}

COMM_RANK = {"none": 0, "statistical": 1, "advisory": 2, "enforcement": 3, "rate-setting": 4}


def parse_date(s, default_md=(7, 1)):
    """'1874-07-04' -> date; '1874-07' -> 1st of month; '1874' -> July 1 (documented convention)."""
    s = (s or "").strip()
    if not s:
        return None
    p = s.split("-")
    y = int(p[0])
    if len(p) == 1:
        return dt.date(y, *default_md)
    if len(p) == 2:
        return dt.date(y, int(p[1]), 1)
    return dt.date(y, int(p[1]), int(p[2]))


def load_rows():
    rows, fed = [], []
    for f in sorted(ROWDIR.glob("*.py")):
        spec = importlib.util.spec_from_file_location(f.stem, f)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        rows += getattr(m, "ROWS", [])
        fed += getattr(m, "FEDERAL", [])
    return rows, fed


def check(rows):
    ids = set()
    for r in rows:
        assert r["law_id"] not in ids, r["law_id"]
        ids.add(r["law_id"])
        for t in r["law_types"].split(";"):
            assert t in TYPES, (r["law_id"], t)
        if "commission" in r["law_types"].split(";"):
            assert r.get("commission_powers") in COMM_RANK, (r["law_id"], r.get("commission_powers"))
        assert r.get("source_type") in ("primary", "secondary", "primary+secondary"), r["law_id"]
        assert r.get("coding_confidence") in ("high", "medium", "low"), r["law_id"]
        assert r.get("verified_primary") in ("y", "n", "partial"), r["law_id"]
        eff = parse_date(r.get("date_effective") or str(r["year_enacted"]))
        end = parse_date(r.get("date_ended"))
        assert end is None or end >= eff, r["law_id"]


def in_force(r, day):
    if "court_invalidation" in r["law_types"].split(";") and r["law_types"] == "court_invalidation":
        return False  # decisions are events, not regimes
    eff = parse_date(r.get("date_effective") or str(r["year_enacted"]))
    end = parse_date(r.get("date_ended"))
    return eff <= day and (end is None or end > day)


def snapshot(R, day):
    """Indicators for one state on one day."""
    if True:
        if True:
            y = day.year
            live = [r for r in R if in_force(r, day)]
            T = lambda r: set(r["law_types"].split(";"))
            has = lambda t: int(any(t in T(r) for r in live))
            comm = [r for r in live if "commission" in T(r)]
            rank = max([COMM_RANK[r["commission_powers"]] for r in comm], default=0)
            rate = [r for r in live if T(r) & {"max_freight_rates", "commission_rate_schedule"}]
            return {
                "commission_any": int(rank >= 1),
                "commission_advisory_only": int(rank in (1, 2)),
                "commission_rate_setting": int(rank == 4),
                "commission_power_rank": rank,
                "max_rate_law_in_force": int(bool(rate)),
                "max_rate_statutory": int(any("max_freight_rates" in T(r) for r in rate)),
                "max_rate_commission": int(any("commission_rate_schedule" in T(r) for r in rate)),
                "grain_rate_cap_in_force": int(any(r.get("covers_grain") == "y" for r in rate)),
                "grain_specific_rate_cap": int(any(r.get("grain_specific") == "y" for r in rate)),
                "passenger_rate_cap": has("passenger_rate_cap"),
                "anti_discrimination": int(any(T(r) & {"anti_discrimination", "long_short_haul", "rebate_ban"} for r in live)),
                "long_short_haul": has("long_short_haul"),
                "pooling_ban": has("pooling_ban"),
                "rebate_ban": has("rebate_ban"),
                "warehouse_regulation": has("warehouse_regulation"),
                "elevator_rate_cap": has("elevator_rate_cap"),
                "inspection_grading": has("grain_inspection"),
                "elevator_access": has("elevator_access"),
                "car_distribution": has("car_distribution"),
                "grain_trade_rules": has("grain_trade"),
                "coop_enabling": has("coop_enabling"),
                "n_acts_enacted": sum(1 for r in R if int(r["year_enacted"]) == y and r["law_types"] != "court_invalidation"),
                "n_court_events": sum(1 for r in R if int(r["year_enacted"]) == y and "court_invalidation" in T(r)),
                "n_rows_in_force": len(live),
                "law_ids_in_force": ";".join(r["law_id"] for r in live),
            }


COUNT_COLS = ("n_acts_enacted", "n_court_events", "n_rows_in_force", "law_ids_in_force", "commission_power_rank")


def panel(rows):
    """panel.csv: indicators as of July 1 of each year; panel_frac.csv: share of the year in force
    (average over the 1st of each month)."""
    out, frac = [], []
    for st in sorted({r["state"] for r in rows}):
        R = [r for r in rows if r["state"] == st]
        for y in range(Y0, Y1 + 1):
            out.append({"state": st, "year": y, **snapshot(R, dt.date(y, 7, 1))})
            months = [snapshot(R, dt.date(y, m, 1)) for m in range(1, 13)]
            frac.append({"state": st, "year": y, **{k: round(sum(s[k] for s in months) / 12, 3)
                         for k in months[0] if k not in COUNT_COLS}})
    return out, frac


def write(path, cols, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="raise")
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cols})


def main():
    rows, fed = load_rows()
    for r in rows:
        r.setdefault("covers_grain", r.get("grain_specific", ""))
    check(rows)
    rows.sort(key=lambda r: (r["state"], int(r["year_enacted"]), r["law_id"]))
    OUT.mkdir(parents=True, exist_ok=True)
    write(OUT / "laws.csv", LAW_COLS, rows)
    write(OUT / "federal.csv", FED_COLS, sorted(fed, key=lambda r: r["date"]))
    P, F = panel(rows)
    write(OUT / "panel.csv", list(P[0].keys()), P)
    write(OUT / "panel_frac.csv", list(F[0].keys()), F)
    n_ver = sum(r["verified_primary"] == "y" for r in rows)
    print(f"{len(rows)} state rows ({n_ver} verified against primary text), {len(fed)} federal rows, "
          f"{len(P)} panel rows, states: {' '.join(sorted({r['state'] for r in rows}))}")


if __name__ == "__main__":
    sys.exit(main())
