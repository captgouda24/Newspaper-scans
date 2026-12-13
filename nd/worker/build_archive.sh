#!/bin/sh
# Build the worker archive nd-worker-<version>.tar.gz from the repository.
# Usage: nd/worker/build_archive.sh [out dir]      (default: nd/worker/dist)
# The archive keeps the repository layout (scripts/smallmodel/..., scripts/dun/..., data/dun/...) so the scripts'
# relative paths keep working, and adds nd_worker.py, VERSION and the launchers nd-worker (Linux) and nd-worker.cmd
# (Windows) at the top.
# It also writes nd-worker.tar.gz (same bytes, the name the installer and `nd-worker update` fetch from /dl/) and a
# .sha256 file next to each. Copy both to the server's data/dl/.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
out=${1:-$here/dist}
version=$(tr -d ' \n' < "$here/VERSION")

# Exactly what dun_run.py needs at run time (traced from the imports and subprocess calls):
#   dun_run.py -> dun_crops_local.py, dun_heads.py (imports), dun_city_headings.py, dun_pipeline.py (subprocesses)
#   dun_pipeline.py -> dun_split.py, dun_merge.py, dun_towns.py, dun_trace.py, dun_heads.py (imports), ocr_api.py, scripts/dun/build_rows.py
#   build_rows.py -> data/dun/keys_ratings.csv
FILES="
scripts/smallmodel/dun_run.py
scripts/smallmodel/dun_crops_local.py
scripts/smallmodel/dun_city_headings.py
scripts/smallmodel/dun_pipeline.py
scripts/smallmodel/dun_split.py
scripts/smallmodel/dun_merge.py
scripts/smallmodel/dun_trace.py
scripts/smallmodel/dun_towns.py
scripts/smallmodel/dun_heads.py
scripts/smallmodel/ocr_api.py
scripts/dun/build_rows.py
data/dun/keys_ratings.csv
"

stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
for f in $FILES; do
    [ -f "$repo/$f" ] || { echo "missing: $f" >&2; exit 1; }
    mkdir -p "$stage/$(dirname "$f")"
    cp "$repo/$f" "$stage/$f"
done
cp "$here/nd_worker.py" "$here/VERSION" "$here/nd-worker" "$here/nd-worker.cmd" "$stage/"
chmod 755 "$stage/nd-worker" "$stage/nd_worker.py"
chmod 644 "$stage/VERSION" "$stage/nd-worker.cmd"

mkdir -p "$out"
name="nd-worker-$version.tar.gz"
(cd "$stage" && tar --sort=name --owner=0 --group=0 --numeric-owner --mode='u+rwX,go+rX,go-w' --mtime='2026-01-01 00:00:00' \
    -cf - nd-worker nd-worker.cmd nd_worker.py VERSION data scripts) | gzip -n -9 > "$out/$name"
cp "$out/$name" "$out/nd-worker.tar.gz"
for n in "$name" nd-worker.tar.gz; do
    (cd "$out" && sha256sum "$n" > "$n.sha256")
done
echo "built $out/$name ($(wc -c < "$out/$name") bytes)"
tar -tzvf "$out/$name"
