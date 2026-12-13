#!/usr/bin/env bash
# Put every portal shard staged on Hugging Face into the reading queue (run by .github/workflows/portal_queue.yml).
#
# The scrape jobs (scrape_portals.yml -> scripts/portal/stage_new.sh) stage new Advantage / UNL shards on HF
# (market_local/page_images/portal/, bulk_regions/portal/) but commit nothing: a shard is read only once it is in the
# queue's portal index on queue-state. This script runs main's scripts/portal/reading_stage.py queue-files and
#   1. commits the new regions files (data/markets/bulk_regions/portal/), data/portal/reading_titles.csv and the
#      MANIFEST row that counts the regions files (data/MANIFEST.md, .github/scripts/portal_manifest.py) to main
#      (data only: never scripts/ or anything else under queue.PIPELINE_PATHS, so no volunteer restarts),
#   2. commits tasks/sources/{markets_portal.json, index_markets_portal.tsv.gz, titles/portal_titles.json} to
#      queue-state, and, once any Texas / Oklahoma (UNT portals: tx, ok) shard is staged, their own source
#      tasks/sources/{markets_portal_unt.json, index_markets_portal_unt.tsv.gz, titles/portal_unt_titles.json}, and,
#      once an Advantage issue outside Nebraska is staged, tasks/sources/{markets_portal_adv.json,
#      index_markets_portal_adv.tsv.gz, titles/portal_adv_titles.json},
# each only when it changed, with [skip ci], retrying a refused push on a fresh copy of the branch (never a force
# push, never a rebase left behind). Refuses to commit an index that would drop any task already queued (an HF
# listing that failed half-way would otherwise empty the queue's portal source). The UNL student papers' rows go last
# in the index (.github/scripts/portal_titles_fix.py: low value, read after every other portal issue).
#
#   bash .github/scripts/portal_queue.sh [--dry-run]       # from the root of a main checkout
set -euo pipefail
export GIT_AUTHOR_NAME=${GIT_AUTHOR_NAME:-portal-queue} GIT_AUTHOR_EMAIL=${GIT_AUTHOR_EMAIL:-portal-queue@users.noreply.github.com}
export GIT_COMMITTER_NAME=${GIT_COMMITTER_NAME:-$GIT_AUTHOR_NAME} GIT_COMMITTER_EMAIL=${GIT_COMMITTER_EMAIL:-$GIT_AUTHOR_EMAIL}

DRY=0
[ "${1:-}" = "--dry-run" ] && DRY=1
ROOT=$(pwd)
TMP=${RUNNER_TEMP:-$(mktemp -d)}/portal_queue
rm -rf "$TMP"; mkdir -p "$TMP/out" "$TMP/main_files"
QWT="$TMP/queue"
SRC=tasks/sources
QFILES=("$SRC/markets_portal.json" "$SRC/index_markets_portal.tsv.gz" "$SRC/titles/portal_titles.json"
        "$SRC/markets_portal_unt.json" "$SRC/index_markets_portal_unt.tsv.gz" "$SRC/titles/portal_unt_titles.json"
        "$SRC/markets_portal_adv.json" "$SRC/index_markets_portal_adv.tsv.gz" "$SRC/titles/portal_adv_titles.json")
# the UNT one only once tx/ok are staged; the adv one once an Advantage issue outside Nebraska is staged
INDEXES=(index_markets_portal.tsv.gz index_markets_portal_unt.tsv.gz index_markets_portal_adv.tsv.gz)
MAIN_PATHS=(data/markets/bulk_regions/portal data/portal/reading_titles.csv)
MANIFEST=data/MANIFEST.md     # its portal regions row is recomputed (on a retry: on the fresh branch), never copied
manifest() { python3 -I .github/scripts/portal_manifest.py "$MANIFEST" data/markets/bulk_regions/portal; }

note() { echo "::notice::$*"; echo "- $*" >> "${GITHUB_STEP_SUMMARY:-/dev/null}"; }

# ---- 0. stage every site's shards not staged yet (Nebraska's adv/unl first; the scrape jobs stage too, but a job
# cut short or skipped must not stall the queue -- owner 2026-12-13. Also: the tx/ok jobs' staging
# step was limited to adv/unl until d79aa459ac, so no Texas / Oklahoma shard was ever staged and the
# markets_portal_unt source was never written). Idempotent (shards already staged are skipped); time-boxed; never
# fails the run. PORTAL_QUEUE_STAGE=0 skips it; PORTAL_QUEUE_STAGE_SITES / _BUDGET change it.
if [ "$DRY" = 0 ] && [ "${PORTAL_QUEUE_STAGE:-1}" != 0 ]; then
  timeout "${PORTAL_QUEUE_STAGE_BUDGET:-900}" nice -n 19 python3 -I scripts/portal/reading_stage.py stage \
    --sites ${PORTAL_QUEUE_STAGE_SITES:-adv unl tx ok fl sc ga} --upload --work "$TMP/stage" --repo-regions '' \
    || echo "::warning::portal staging exited $? (the queue files are still built from what is staged)"
  rm -rf "$TMP/stage"
fi

# ---- 1. build the queue files from what is staged on HF (regions copied into the checkout's data/)
python3 -I scripts/portal/reading_stage.py queue-files --out "$TMP/out" \
  --titles-csv data/portal/reading_titles.csv | tee "$TMP/result.json"
# a scrape town that is no gazetteer place ("Lincoln (UNL campus)"): retry without the "(...)"; and the UNL student
# papers' index rows last
python3 -I .github/scripts/portal_titles_fix.py data/portal/reading_titles.csv \
  "$TMP/out/titles/portal_titles.json,$TMP/out/titles/portal_unt_titles.json,$TMP/out/titles/portal_adv_titles.json" \
  "$TMP/out/index_markets_portal.tsv.gz" \
  > "$TMP/nocoords.json"

# ---- the queue branch's current portal source (sparse, shallow clone: only tasks/sources)
git clone -q --depth 1 --filter=blob:none --sparse -b queue-state \
  "https://github.com/${GITHUB_REPOSITORY:-captgouda24/Newspaper-scans}.git" "$QWT"
git -C "$QWT" sparse-checkout set "$SRC"

python3 -I - "$QWT/$SRC" "$TMP/out" "$TMP/nocoords.json" "${INDEXES[@]}" <<'EOF'
import collections, gzip, json, sys
def ids(p):
    try:
        with gzip.open(p, "rt", encoding="utf-8") as fh:
            next(fh)
            return {(r.split("\t")[1], r.split("\t")[6]): r.split("\t")[13] for r in fh if r.strip()}
    except FileNotFoundError:
        return {}
old, new = {}, {}
for ix in sys.argv[4:]:      # every portal index (Nebraska; Texas / Oklahoma): none may lose a queued issue
    old.update(ids(f"{sys.argv[1]}/{ix}"))
    new.update(ids(f"{sys.argv[2]}/{ix}"))
lost = set(old) - set(new)
if lost:
    sys.exit(f"::error::the new portal index would drop {len(lost)} queued issue(s) (e.g. {sorted(lost)[:3]}): "
             "HF listing incomplete? nothing committed")
added = collections.Counter(new[k] for k in set(new) - set(old))
print(f"portal index: {len(old)} -> {len(new)} issues, added by site {dict(added)}")
for t in json.loads(open(sys.argv[3]).read()):
    print(f"::warning::portal title without coordinates (no town in the gazetteer): {t}")
EOF

# ---- 2. main: regions + titles CSV + the MANIFEST row of the regions (data only)
manifest
git add -A -- "${MAIN_PATHS[@]}" "$MANIFEST"
changed_main=$(git diff --cached --name-only)
if [ -n "$changed_main" ]; then
  bad=$(echo "$changed_main" | grep -v '^data/' || true)
  [ -z "$bad" ] || { echo "::error::refusing to commit outside data/: $bad"; exit 1; }
  for p in "${MAIN_PATHS[@]}"; do mkdir -p "$TMP/main_files/$(dirname "$p")"; cp -a "$p" "$TMP/main_files/$p"; done
fi

commit_push() {      # dir branch message paths... ; files to restore are in $RESTORE (a copy of the paths; a path
                     # not there is left as the fresh branch has it), then $REFRESH (a command) runs in dir
  local dir=$1 branch=$2 msg=$3; shift 3
  for k in 1 2 3 4 5 6; do
    git -C "$dir" add -A -- "$@"
    if git -C "$dir" diff --cached --quiet; then echo "$branch: nothing to commit"; return 0; fi
    git -C "$dir" commit -q -m "$msg"
    if [ "$DRY" = 1 ]; then
      echo "dry run: would push to $branch:"; git -C "$dir" show --stat --format='%s' HEAD | tail -n +1 | head -20
      return 0
    fi
    if git -C "$dir" push -q origin "HEAD:$branch"; then
      note "$branch: pushed $(git -C "$dir" rev-parse --short HEAD) ($msg)"
      return 0
    fi
    echo "push to $branch refused (attempt $k); retrying on a fresh copy of the branch"
    sleep $((k * 5 + RANDOM % 10))
    git -C "$dir" fetch -q --depth 1 origin "$branch"
    git -C "$dir" reset -q --hard FETCH_HEAD
    (cd "$RESTORE" && for p in "$@"; do
       if [ -e "$p" ]; then mkdir -p "$dir/$(dirname "$p")" && cp -a "$p" "$dir/$(dirname "$p")/"; fi; done)
    if [ -n "${REFRESH:-}" ]; then (cd "$dir" && eval "$REFRESH"); fi
  done
  echo "::error::could not push to $branch"; return 1
}

N=$(python3 -c "import json;d=json.load(open('$TMP/out/markets_portal.json'));print(f\"{d['n_issues']:,} issues, {d['n_pages']:,} pages, {d['n_papers']} papers\")")
if [ -f "$TMP/out/markets_portal_unt.json" ]; then
  N="$N; Texas/Oklahoma $(python3 -c "import json;d=json.load(open('$TMP/out/markets_portal_unt.json'));print(f\"{d['n_issues']:,} issues, {d['n_pages']:,} pages, {d['n_papers']} papers\")")"
fi
if [ -f "$TMP/out/markets_portal_adv.json" ]; then
  N="$N; Advantage outside Nebraska $(python3 -c "import json;d=json.load(open('$TMP/out/markets_portal_adv.json'));print(f\"{d['n_issues']:,} issues, {d['n_pages']:,} pages, {d['n_papers']} papers\")")"
fi
if [ -n "$changed_main" ]; then
  git reset -q      # unstage; commit_push stages again
  RESTORE="$TMP/main_files" REFRESH=manifest commit_push "$ROOT" main \
    "data: portal regions + reading titles for the queue's portal source ($N) [skip ci]" "${MAIN_PATHS[@]}" "$MANIFEST"
fi

# ---- 3. queue-state: the portal source
mkdir -p "$TMP/qfiles/$SRC/titles"
for f in markets_portal.json index_markets_portal.tsv.gz markets_portal_unt.json index_markets_portal_unt.tsv.gz \
         markets_portal_adv.json index_markets_portal_adv.tsv.gz; do
  if [ -f "$TMP/out/$f" ]; then cp "$TMP/out/$f" "$TMP/qfiles/$SRC/"; fi      # (no UNT files before tx/ok are staged)
done
for f in portal_titles.json portal_unt_titles.json portal_adv_titles.json; do
  if [ -f "$TMP/out/titles/$f" ]; then cp "$TMP/out/titles/$f" "$TMP/qfiles/$SRC/titles/"; fi
done
# the gzip header holds the time it was written: keep the branch's file when the rows are the same
for ix in "${INDEXES[@]}"; do
  if [ -f "$QWT/$SRC/$ix" ] && [ -f "$TMP/qfiles/$SRC/$ix" ] && \
     cmp -s <(gzip -dc "$QWT/$SRC/$ix") <(gzip -dc "$TMP/qfiles/$SRC/$ix"); then
    cp "$QWT/$SRC/$ix" "$TMP/qfiles/$SRC/$ix"
  fi
done
QPATHS=()      # the queue files written this run (git add fails on a path that is neither there nor tracked)
for p in "${QFILES[@]}"; do if [ -e "$TMP/qfiles/$p" ]; then QPATHS+=("$p"); fi; done
(cd "$TMP/qfiles" && for p in "${QPATHS[@]}"; do mkdir -p "$QWT/$(dirname "$p")"; cp -a "$p" "$QWT/$p"; done)
RESTORE="$TMP/qfiles" commit_push "$QWT" queue-state \
  "queue: portal sources refreshed from HF ($N; .github/scripts/portal_queue.sh) [skip ci]" "${QPATHS[@]}"
