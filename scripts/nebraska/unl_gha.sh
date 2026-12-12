#!/bin/bash
# UNL Nebraska Newspapers on GitHub Actions (scrape_portals, site "unl"): the full job (monthly sample of every title-month
# not on Chronicling America + weekly fill), scripts/nebraska/unl_scrape.py, resuming from HF nebraska/unl/.
# Writes work/portal/unl/ALL_DONE when nothing is left; exit 75 = refused (the workflow waits 55 min).
# The pilot runner (one title per run) was retired 2026-12-12: all 12 pilot titles are on HF.
cd "$(dirname "$0")/../.."
mkdir -p work/portal/unl
exec python3 -I scripts/nebraska/unl_scrape.py fetch --hours "${UNL_HOURS:-5.2}"
