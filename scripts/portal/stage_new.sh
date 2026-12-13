#!/bin/bash
# Stage newly shipped portal shards for the market_local reading queue, at the end of a scrape job.
#   scripts/portal/stage_new.sh BUDGET_SECONDS SITE...      e.g. scripts/portal/stage_new.sh 900 unl adv
# Runs scripts/portal/reading_stage.py stage --sites SITE... --upload (no --force: only source shards not yet under
# HF market_local/bulk_regions/portal/). Each staged shard is one atomic HF commit and source shards never change once
# shipped, so a run cut off by the budget is simply resumed by the next one. reading_stage.py lives on main (until it
# is merged, on claude/portal-reading), not on this branch: it is fetched from there (STAGE_REFS, first ref that has
# it) with the UNL titles table it reads. Never fails the scrape job: always exits 0.
#   STAGE_PORTAL=0       do nothing
#   STAGE_CODE_DIR=DIR   use DIR/scripts/portal/reading_stage.py instead of fetching (tests)
#   STAGE_REFS="a b"     branches to take the code from (default: main claude/portal-reading)
cd "$(dirname "$0")/../.." || exit 0
budget=${1:-0}; shift
[ "${STAGE_PORTAL:-1}" = 0 ] && { echo "stage_new: STAGE_PORTAL=0, skipped"; exit 0; }
[ $# -gt 0 ] || { echo "stage_new: no site given, skipped"; exit 0; }
if [ "$budget" -lt 120 ] 2>/dev/null || ! [ "$budget" -eq "$budget" ] 2>/dev/null; then
  echo "stage_new: budget ${budget}s too short, skipped (the next job stages these shards)"; exit 0
fi
tmp=$(mktemp -d "${TMPDIR:-/tmp}/stage_new.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
code=${STAGE_CODE_DIR:-}
if [ -z "$code" ]; then
  for ref in ${STAGE_REFS:-main claude/portal-reading}; do
    if git fetch -q --depth 1 origin "$ref" 2>/dev/null && \
       git cat-file -e FETCH_HEAD:scripts/portal/reading_stage.py 2>/dev/null; then
      mkdir -p "$tmp/code"
      git archive FETCH_HEAD scripts/portal/reading_stage.py data/portal/unl_titles.tsv | tar -x -C "$tmp/code" && \
        code=$tmp/code && echo "stage_new: reading_stage.py from $ref" && break
    fi
  done
fi
[ -n "$code" ] && [ -f "$code/scripts/portal/reading_stage.py" ] || { echo "stage_new: reading_stage.py not found, skipped"; exit 0; }
python3 -c "import PIL, huggingface_hub" 2>/dev/null || pip install -q pillow huggingface_hub >/dev/null 2>&1
timeout "$budget" nice -n 19 python3 -I "$code/scripts/portal/reading_stage.py" stage --sites "$@" --upload \
  --work "$tmp/work"
rc=$?
case $rc in
  0) echo "stage_new: done" ;;
  124) echo "stage_new: budget of ${budget}s used up; the next job goes on" ;;
  *) echo "::warning::stage_new: reading_stage.py exited $rc (the scrape itself is not affected)" ;;
esac
exit 0
