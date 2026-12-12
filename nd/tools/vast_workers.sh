#!/bin/bash
# Rent Vast.ai cards as nd workers, list them, and release them. Needs the `vastai` CLI (logged in) and, for `up`, to
# run on the coordinator's machine (it creates one invite token per card with the admin CLI).
#   nd/tools/vast_workers.sh offers [gpu]           cheapest suitable cards right now (default RTX_5060_Ti; "any" = any 16 GB+)
#   nd/tools/vast_workers.sh up <offer id> [name]   rent it and start a worker on it (detached) from the ready-made image
#   nd/tools/vast_workers.sh fleet <n> [gpu]        rent the n cheapest offers of that card, one worker each
#   nd/tools/vast_workers.sh list                   rented cards and what each worker last logged
#   nd/tools/vast_workers.sh down <instance id>     stop the worker cleanly (its stretch goes back), release the card
# up/fleet use the image built by nd/worker/build_image.sh (ND_IMAGE, default nd.tteles.dev/nd-worker:latest, pulled
# with the registry user "nd" and the password in ~/.nd-vast/registry.pw). The token is written over ssh into the
# instance (/root/.ndtok, mode 600), never put in the instance's settings; the image's start script (nd-start, run by
# Vast at start) waits for it. ND_VAST_MODE=install uses the old path instead: the stock CUDA image, then install.sh.
# up, list and down were run as written on 2026-12-10 against RTX 5060 Ti 16 GB hosts, rented to first finished task:
#   install path (worker 0.5.0, servers one after another): 14 min on a fast host (3 min install, 6 min for the three
#     model servers), up to about 25 min on slower ones;
#   image path (nd-worker:0.5.0-v3, 9.8 GB to pull, servers together): 9.5 min with one card pulling (4.5 min pull,
#     1.5-2.3 min servers); 11 and 16 min with two cards pulling at once, because every pull shares the registry's one
#     home uplink (about 45-50 MB/s in all through Cloudflare). For many cards, rent a few at a time.
# The cards were listed at $0.08-0.11/h and charged about $0.10-0.15/h with disk and network.
# Choice of card: see output/smallmodel_test/README.md. In short: 16 GB is enough, the cheapest 16 GB card per hour
# wins on cost (RTX 5060 Ti: about $0.002 a task), a 4090 is the fastest (about 35-55 s a task).
# The worker's PyTorch build needs an NVIDIA driver of 580 or newer (CUDA 13); offers filters on that.
# Avoid hosts that stay in "loading" for more than a few minutes: release them and take another.
set -eu
COORD=${ND_COORD_DIR:-$HOME/src/docker/nd}; SERVER=${ND_SERVER:-https://nd.tteles.dev}; KEEP=${ND_TOKENS:-$HOME/.nd-vast}
IMAGE=${ND_IMAGE:-nd.tteles.dev/nd-worker:latest}; MODE=${ND_VAST_MODE:-image}
SSH="ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=15 -o LogLevel=ERROR"
mkdir -p "$KEEP"; chmod 700 "$KEEP"
addr() { vastai show instances --raw | python3 -c "
import json, sys
for x in json.load(sys.stdin):
    if str(x['id']) == sys.argv[1]:
        p = (x.get('ports') or {}).get('22/tcp') or [{}]
        print(x.get('actual_status') or '', x.get('public_ipaddr') or '', p[0].get('HostPort') or '')" "$1"; }
case "${1:-}" in
offers)
    # ND_VAST_SKIP (default CN): countries left out. The image comes from a home server through Cloudflare, and a host
    # in China could not pull it at all on 2026-12-10 ("unexpected eof", stuck in loading).
    gpu=${2:-RTX_5060_Ti}; [ "$gpu" = any ] && gq="" || gq="gpu_name=$gpu "
    vastai search offers "${gq}num_gpus=1 gpu_ram>=15.5 reliability>0.98 verified=true rentable=true inet_down>300 cpu_cores_effective>=6 disk_space>=45 driver_version>=580.0.0" -o dph_total --raw | python3 -c "
import json, sys
for x in [o for o in json.load(sys.stdin) if (o.get('geolocation') or '').split(', ')[-1] not in '${ND_VAST_SKIP-CN}'.replace(',', ' ').split()][:15]: print(x['id'], x['gpu_name'], round(x['gpu_ram'] / 1024), 'GB', '\$%.3f/h' % x['dph_total'], (x.get('cpu_name') or '')[:26], x.get('geolocation'), 'driver', x.get('driver_version'))" ;;
up)
    offer=$2; name=${3:-vast-$offer}; tf="$KEEP/$name.token"
    if [ ! -s "$tf" ]; then (umask 077; docker exec nd-web bun run api/coordinator/admin_cli.ts add-worker "$name" > "$tf"); chmod 600 "$tf"; fi
    tok=$(grep -oE '[A-Za-z0-9_-]{30,}' "$tf" | tail -1)
    if [ "$MODE" = install ]; then
        id=$(vastai create instance "$offer" --image nvidia/cuda:12.8.1-runtime-ubuntu24.04 --disk 45 --ssh --direct --label nd-worker --raw | python3 -c "import json,sys; print(json.load(sys.stdin).get('new_contract') or '')")
    else
        pw=$(cat "$KEEP/registry.pw")
        id=$(vastai create instance "$offer" --image "$IMAGE" --login "-u nd -p $pw ${IMAGE%%/*}" --disk 40 --ssh --direct --label nd-worker \
             --onstart-cmd "setsid nohup /usr/local/bin/nd-start > /dev/null 2>&1 < /dev/null &" --raw | python3 -c "import json,sys; print(json.load(sys.stdin).get('new_contract') or '')")
        unset pw
    fi
    [ -n "$id" ] || { echo "could not rent offer $offer"; exit 1; }
    echo "instance $id: waiting for it to start (the image pull takes a few minutes)"
    for _ in $(seq 90); do set -- $(addr "$id"); [ "${1:-}" = running ] && [ -n "${3:-}" ] && break; sleep 10; done
    [ "${1:-}" = running ] || { echo "instance $id did not start; release it with: $0 down $id"; exit 1; }
    ip=$2; port=$3
    for _ in $(seq 12); do $SSH -p "$port" "root@$ip" true </dev/null && break; sleep 10; done
    if [ "$MODE" = install ]; then
        printf '%s' "$tok" | $SSH -p "$port" "root@$ip" "umask 077; cat > /root/.ndtok; touch ~/.no_auto_tmux; cat > /root/go.sh <<'E'
#!/bin/bash
apt-get update -qq; apt-get install -y -qq curl ca-certificates libgomp1 gcc g++ python3-dev >/dev/null 2>&1
curl -fsSL -A nd-worker $SERVER/install.sh -o /root/install.sh && ND_BACKEND=vllm sh /root/install.sh \"\$(cat /root/.ndtok)\" > /root/install.log 2>&1
cd /root/.nd-worker && ./nd-worker run > logs/run.out 2>&1
E
chmod +x /root/go.sh; (setsid nohup /root/go.sh > /dev/null 2>&1 < /dev/null &)"
        echo "instance $id ($name): installing (3 to 10 minutes), then it works until released. Check with: $0 list"
    else
        # the token file appears whole (rename), nd-start picks it up; start nd-start here if Vast did not run it
        printf '%s' "$tok" | $SSH -p "$port" "root@$ip" "umask 077; cat > /root/.ndtok.new && mv /root/.ndtok.new /root/.ndtok; touch ~/.no_auto_tmux
sleep 3; pgrep -f '[n]d-start|[n]d_worker.py run' > /dev/null || (setsid nohup /usr/local/bin/nd-start > /dev/null 2>&1 < /dev/null &)"
        echo "instance $id ($name): the worker is starting (a few minutes for the model servers), then it works until released. Check with: $0 list"
    fi ;;
fleet)
    n=$2; gpu=${3:-RTX_5060_Ti}
    "$0" offers "$gpu" | head -n "$n" | while read -r offer rest; do
        echo "renting $offer ($rest)"; "$0" up "$offer" "vast-$offer" </dev/null || true
    done ;;
list)
    vastai show instances --raw | python3 -c "
import json, sys
for x in json.load(sys.stdin): print(x['id'], x['gpu_name'].replace(' ', '_'), x.get('actual_status'), '\$%.3f/h' % (x.get('dph_total') or 0), x.get('public_ipaddr'), ((x.get('ports') or {}).get('22/tcp') or [{}])[0].get('HostPort'))" | while read -r id gpu st price ip port; do
        echo "$id $gpu $st $price"
        [ "$st" = running ] && $SSH -p "$port" "root@$ip" 'grep -E "task [0-9]|sent|rror|stopped|ready|waiting" /root/.nd-worker/logs/run.out 2>/dev/null | tail -n 1 | cut -c1-150' </dev/null || true
    done ;;
down)
    id=$2; set -- $(addr "$id")
    [ -n "${3:-}" ] && $SSH -p "$3" "root@$2" '/root/.nd-worker/nd-worker stop 2>&1 | tail -n 1' </dev/null || true
    echo y | vastai destroy instance "$id" | tail -n 1 ;;
*) sed -n 2,8p "$0"; exit 1 ;;
esac
