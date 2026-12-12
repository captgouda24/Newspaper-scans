#!/bin/bash
# One look at an unattended run: progress per edition, each worker's last sign of life, rented cards, Vast credit.
# Usage: nd/tools/night_check.sh            (reads only; changes nothing)
# Written for the scheduled check that watches a night run; see the schedule's prompt for what to do with the output.
set -u
DB=${ND_DB:-$HOME/src/docker/nd/data/nd.sqlite3}; here=$(cd "$(dirname "$0")" && pwd)
SSH="ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=12 -o LogLevel=ERROR -o BatchMode=yes"
now=$(date +%s); echo "time: $(date '+%F %H:%M')"
echo "== progress"
sqlite3 "$DB" "SELECT c.edition_date, SUM(c.n_tasks),
  SUM(COALESCE((SELECT SUM(end_idx-start_idx) FROM stretches WHERE chain_id=c.id AND kind='main' AND status='done'),0))
  FROM chains c GROUP BY 1" | awk -F'|' '{printf "%s: %d of %d tasks done\n", $1, $3, $2}'
sqlite3 "$DB" "SELECT kind||' '||status||': '||COUNT(*)||' stretches' FROM stretches WHERE status!='done' GROUP BY kind, status"
echo "tasks finished in the last hour: $(sqlite3 "$DB" "SELECT COALESCE(SUM(s.end_idx-s.start_idx),0) FROM submissions sub JOIN stretches s ON s.id=sub.stretch_id WHERE sub.submitted_at > $now-3600")"
echo "== workers seen in the last 2 hours (minutes since last contact, what they hold)"
sqlite3 "$DB" "SELECT w.name, CAST(($now-w.last_seen)/60 AS INT), COALESCE(w.version,''), COALESCE((SELECT 'stretch '||s.id||', '||s.tasks_done||' of '||(s.end_idx-s.start_idx)||' tasks, leased '||CAST(($now-s.claimed_at)/60 AS INT)||' min ago' FROM stretches s WHERE s.worker_id=w.id AND s.status='leased'),'nothing')
  FROM workers w WHERE w.revoked_at IS NULL AND w.last_seen > $now-7200 ORDER BY w.name" | awk -F'|' '{printf "%-18s %4s min  %-7s %s\n", $1, $2, $3, $4}'
echo "== stretches that failed more than once"
sqlite3 "$DB" "SELECT 'stretch '||id||' ('||kind||', '||status||'): '||failures||' failures; '||substr(COALESCE(last_error,''),1,160) FROM stretches WHERE failures>1 AND status!='done'"
echo "== rented cards"
vastai show instances --raw 2>/dev/null | python3 -c "
import json, sys, time
for x in json.load(sys.stdin):
    p = (x.get('ports') or {}).get('22/tcp') or [{}]
    print(x['id'], x.get('actual_status') or 'none', '%.3f' % (x.get('dph_total') or 0), '%.1f' % ((time.time() - (x.get('start_date') or time.time())) / 3600), x.get('public_ipaddr') or '-', p[0].get('HostPort') or '-', (x.get('geolocation') or '').replace(' ', '_'), ' '.join((x.get('status_msg') or '').split())[-60:].replace(' ', '_') or '-')" |
while read -r id st price hours ip port geo msg; do
    echo "instance $id  $st  \$$price/h  up ${hours} h  $geo  ($msg)"
    if [ "$st" = running ] && [ "$port" != - ]; then
        $SSH -p "$port" "root@$ip" 'f=/root/.nd-worker/logs/run.out; if [ -f $f ]; then echo "   log age: $(( ($(date +%s) - $(stat -c %Y $f)) / 60 )) min; model servers running: $(ps aux | grep -c "[v]llm serve")"; tail -n 2 $f | cut -c1-170 | sed "s/^/   /"; else echo "   no worker log yet"; fi' </dev/null 2>/dev/null || echo "   (could not reach it over ssh)"
    fi
done
echo "Vast credit: \$$(vastai show user --raw 2>/dev/null | python3 -c "import json,sys; print(round(json.load(sys.stdin).get('credit', 0), 2))")"
echo "== this machine's worker (reads through the tunnel to the project's own GPU machine)"
echo "worker service: $(systemctl --user is-active nd-blazar-worker 2>&1)   tunnel service: $(systemctl --user is-active nd-blazar-tunnel 2>&1)"
echo "model servers reachable through the tunnel: $(curl -s -m 6 localhost:18104/v1/models | grep -c '"dun"') (1 = yes)"
tail -n 2 "$HOME/.nd-worker-blazar/logs/run.out" 2>/dev/null | cut -c1-170 | sed 's/^/   /'
echo "== coordinator"
echo "site: $(curl -s -o /dev/null -m 10 -w '%{http_code}' https://nd.tteles.dev/healthz)   disk free: $(df -h / | awk 'NR==2{print $4}')"
