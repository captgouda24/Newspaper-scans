#!/bin/bash
# Score an ads_text_pass.py work dir with the earlier test's own scorer (output/ads_text_pass_test/score.py), unchanged
# except for its two hard-coded paths. Usage: ads_score.sh <queue-state results/ads_page dir> <work dir>
set -e
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
sed -e "s#^Q=.*#Q='$1'; T='$2'#" "$ROOT/output/ads_text_pass_test/score.py" > "$2/_score.py"
cd "$2" && FIX=1 OUT=out python3 -I _score.py
