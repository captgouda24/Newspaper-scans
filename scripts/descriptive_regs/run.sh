#!/bin/bash
# Re-run of the standard descriptive regressions on a fresh canonical build (notes/descriptive_regs_2026-12-13.md).
# Usage: scripts/descriptive_regs/run.sh <build_dir with prices.parquet, papers.parquet> <scratch dir>
set -euo pipefail
cd "$(dirname "$0")/../.."
B=$1; P=$2; O=output/descriptive_regs
PY="nice -n 19 python3"
mkdir -p "$P" "$O"
$PY scripts/descriptive_regs/prep.py "$B" "$P"
# rail distances for papers not in the 2026-12-11 file (new CA papers and the portal papers)
if true; then
  $PY scripts/rail/rail_network_distance.py data/raw/maps/atack/RR1826-1911Modified103123.zip \
      "$P/papers_all.parquet" "$P/lccns_missing.csv" "$P/town_rail_dist_new.csv.gz"
fi
$PY - "$P" <<'PYEOF'
import sys, pandas as pd
P = sys.argv[1]
a = pd.read_csv("data/rail_distance/town_rail_dist.csv.gz"); b = pd.read_csv(f"{P}/town_rail_dist_new.csv.gz")
pd.concat([a, b[~b.lccn.isin(set(a.lccn))]]).to_csv(f"{P}/town_rail_dist.csv.gz", index=False, float_format="%.2f")
PYEOF
for s in all ne ne_ca ne_portal; do
  $PY scripts/rail/rail_distance_panel.py "$P/prices_$s.parquet" "$P/town_rail_dist.csv.gz" \
      data/gaez/link/lccn_year_measures.csv.gz "$P/panel_$s"
  $PY scripts/rail/rail_distance_regs.py "$P/panel_$s" "$O/rail_distance/$s"
  $PY scripts/rail/rail_distance_figs.py "$P/panel_$s" "$O/rail_distance/$s/results.csv" "$O/rail_distance/$s" || true
  # market access (county MA) and dispersion, then pass-through on the same panel
  $PY - "$P" "$s" <<'PYEOF'
import sys, pandas as pd
P, s = sys.argv[1:3]
g = pd.read_csv(f"{P}/ma_panel.csv.gz")
sel = {"all": g.index == g.index, "ne": g.state == "NE", "ne_ca": (g.state == "NE") & (g.source == "ca"),
       "ne_portal": (g.state == "NE") & (g.source == "portal")}[s]
g[sel].to_csv(f"{P}/ma_panel_{s}.csv.gz", index=False)
PYEOF
  MA_PANEL="$P/ma_panel_$s.csv.gz" MA_TOWNS="$P/town_county1890.csv" MA_OUT="$O/market_access/$s" \
      $PY scripts/market_access/ma_price_regs.py --reps 999 > "$O/market_access/$s.log" 2>&1 || echo "MA $s failed"
  PT_PANEL="$O/market_access/$s/panel_ma.csv.gz" PT_OUT="$O/passthrough/$s" \
      $PY scripts/passthrough/passthrough.py --reps 999 > "$O/passthrough/$s.log" 2>&1 || echo "PT $s failed"
done
$PY scripts/descriptive_regs/seasonality.py "$P" "$O/seasonality"
