#!/bin/bash
# inventory (resumes) -> commit inventory -> sample -> commit sample -> fetch (ships shards to HF), for one site.
set -u
cd "$(dirname "$0")/../.."
s=$1; shift
commit() { git add "data/portal/$s" && git commit -qm "$1

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_014M8YDkpGyrzd9XGMUy1dak"; for k in 1 2 3 4; do git pull -q --rebase origin claude/nebraska-sources && git push -q origin HEAD:claude/nebraska-sources && break; sleep $((k*20)); done; }
while pgrep -f "unt_scrape.py inventory --site $s" >/dev/null; do sleep 30; done
nice -n 19 python3 -I scripts/portal/unt_scrape.py inventory --site $s || exit 1
nice -n 19 python3 -I scripts/portal/unt_scrape.py sample --site $s || exit 1
commit "portal/$s: OAI inventory and claim-ordered monthly sample 1850-1922"
nice -n 19 python3 -I scripts/portal/unt_scrape.py fetch --site $s "$@"
