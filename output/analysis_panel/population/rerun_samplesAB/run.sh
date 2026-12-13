#!/bin/bash
cd /tmp/claude-0/s/621309755768/scratchpad/pop2
R=/home/user/Newspaper-scans
for S in A B; do
nice -n 19 python3 -I pop_price_regs.py --sample $S --rows $R/output/analysis_panel/rows.parquet --towns in/paper_towns.csv \
 --cpop $R/data/raw/population/county2010_hist_pops.xlsx --citypop $R/data/raw/population/cesta_1790-2010_MASTER.csv \
 --dh $R/output/analysis_panel/population/dh_cost_to_markets.csv --rail $R/data/national/town_rail_arrival.csv.gz \
 --markets $R/data/market_cities.csv --out out_$S > log_$S.txt 2>&1
done
