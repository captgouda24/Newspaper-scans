#!/bin/bash
# UNL Nebraska Newspapers on GitHub Actions (scrape_portals, site "unl"): the full job (monthly sample of every title-month
# not on Chronicling America + weekly fill), scripts/nebraska/unl_scrape.py, resuming from HF nebraska/unl/.
# Writes work/portal/unl/ALL_DONE when nothing is left; exit 75 = refused (the workflow waits 55 min).
# The pilot runner (one title per run) was retired 2026-12-12: all 12 pilot titles are on HF.
cd "$(dirname "$0")/../.."
mkdir -p work/portal/unl
python3 -I scripts/nebraska/unl_scrape.py fetch --hours "${UNL_HOURS:-5.2}"
rc=$?
# Then stage the shards new on HF (UNL's and Advantage's: the adv job is launched by main's workflow directly, so this
# job stages for both) for the reading queue, in the time left before the workflow's `timeout 19800` (5 min margin,
# at most 25 min). Never changes the exit code (75 = refused must reach the workflow).
left=$(( ${UNL_GHA_LIMIT:-19800} - 300 - SECONDS ))
[ $left -gt 1500 ] && left=1500
scripts/portal/stage_new.sh "$left" unl adv
exit $rc
