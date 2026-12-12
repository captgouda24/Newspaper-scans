#!/bin/sh
# Build the ready-made worker image (nd/worker/Dockerfile) from this checkout and push it to the project's registry.
# Usage: nd/worker/build_image.sh [tag]
#   default tag: <worker version>-<reader set>, e.g. 0.5.0-v3; the image is also tagged :latest, which
#   nd/tools/vast_workers.sh rents by default.
# Needs Docker with BuildKit and, on this machine:
#   ~/.nd-vast/vast-build.token    a worker token (admin_cli.ts add-worker vast-build): reads the coordinator's hello to learn
#                                  the reader set and fetches the readers. Given to the build as a BuildKit secret, so it
#                                  is in no layer and not in the image history. (ND_BUILD_TOKEN_FILE overrides the path.)
#   ~/.nd-vast/registry.pw         password of the registry user "nd" (ND_REGISTRY_PW_FILE overrides the path)
# Pushes 127.0.0.1:5005/nd-worker:<tag> and :latest; rented machines pull them as nd.tteles.dev/nd-worker:<tag>.
# After a worker change: run it again; only the last layer (a few MB) changes. After a new reader set is published on
# the coordinator: run it again; the reader layers (about 4 GB) and the worker layer change, the rest is reused.
# Optional, ~/.cache/nd-image/triton-cache.tgz (ND_IMAGE_TRITON_CACHE overrides): Triton's kernel cache from a worker
# that has run at least one stretch on the fleet's card, baked in so the next ones skip that compiling. Fetch it from a
# rented worker after a vLLM/Triton version change (it holds compiled kernels only, nothing secret):
#   ssh -p <port> root@<ip> 'tar -C /root/.triton -czf - cache' > ~/.cache/nd-image/triton-cache.tgz
# ND_IMAGE_NO_PUSH=1 builds without pushing. ND_IMAGE_NAME (default nd-worker), ND_REGISTRY (default 127.0.0.1:5005).
set -eu
here=$(cd "$(dirname "$0")" && pwd)
SERVER=${ND_SERVER:-https://nd.tteles.dev}; REG=${ND_REGISTRY:-127.0.0.1:5005}; NAME=${ND_IMAGE_NAME:-nd-worker}
TF=${ND_BUILD_TOKEN_FILE:-$HOME/.nd-vast/vast-build.token}; PW=${ND_REGISTRY_PW_FILE:-$HOME/.nd-vast/registry.pw}
TRITON=${ND_IMAGE_TRITON_CACHE:-$HOME/.cache/nd-image/triton-cache.tgz}
[ -s "$TF" ] || { echo "no build token in $TF (docker exec nd-web bun run api/coordinator/admin_cli.ts add-worker vast-build > $TF)" >&2; exit 1; }
ND_TOKEN_SECRET=$(grep -oE '[A-Za-z0-9_-]{30,}' "$TF" | tail -n 1); export ND_TOKEN_SECRET
version=$(tr -d ' \n' < "$here/VERSION")
ctx=$(mktemp -d); trap 'rm -rf "$ctx"' EXIT

# the reader set the coordinator names now, with the archive paths and checksums it lists
curl -fsS -A nd-worker -H "Authorization: Bearer $ND_TOKEN_SECRET" "$SERVER/api/hello" > "$ctx/hello.json"
python3 - "$ctx" <<'EOF' > "$ctx/readers.env"
import json, sys
ctx = sys.argv[1]; h = json.load(open(ctx + "/hello.json"))
names = (h.get("settings") or {}).get("dun_models") or {}
listed = {m["path"].rsplit("/", 1)[-1]: m for m in h.get("models") or [] if isinstance(m, dict) and m.get("path")}
for key, var in (("dun", "DUN"), ("dunb", "DUNB")):
    model = names.get(key) or sys.exit(f"the coordinator names no {key} reader")
    m = next((listed[model + e] for e in (".tar", ".tar.gz", ".tgz") if model + e in listed), None) or sys.exit(f"no folder archive listed for {model}")
    print(f"{var}_MODEL={model} {var}_PATH={m['path']} {var}_SHA={m['sha256']} {var}_BYTES={m.get('bytes') or ''}")
json.dump({"dun_models": {"dun": names["dun"], "dunb": names["dunb"]}}, open(ctx + "/readers.json", "w"))
EOF
rm -f "$ctx/hello.json"
eval "$(tr ' ' '\n' < "$ctx/readers.env")"
if [ "${DUN_MODEL##*_}" = "${DUNB_MODEL##*_}" ]; then set_tag=${DUN_MODEL##*_}; else set_tag=$DUN_MODEL-$DUNB_MODEL; fi
tag=${1:-$version-$set_tag}
echo "worker $version, readers $DUN_MODEL and $DUNB_MODEL -> $REG/$NAME:$tag"

# the worker exactly as the published archive holds it
sh "$here/build_archive.sh" "$ctx/dist" > /dev/null
mkdir "$ctx/app"; tar -xzf "$ctx/dist/nd-worker-$version.tar.gz" -C "$ctx/app"; rm -rf "$ctx/dist"
cp "$here/image-requirements.txt" "$here/image_fetch_reader.sh" "$here/nd-start" "$ctx/"
mkdir "$ctx/triton-cache"
if [ -s "$TRITON" ]; then tar -xzf "$TRITON" -C "$ctx/triton-cache" --strip-components=1 --no-same-owner; echo "Triton cache: $TRITON"
else echo "no Triton cache ($TRITON): the image works, the dun reader compiles its kernels at first start (about a minute)"; fi

DOCKER_BUILDKIT=1 docker build -f "$here/Dockerfile" --secret id=nd_token,env=ND_TOKEN_SECRET \
    --build-arg ND_SERVER="$SERVER" --build-arg ND_IMAGE="$NAME:$tag" \
    --build-arg DUN_PATH="$DUN_PATH" --build-arg DUN_SHA="$DUN_SHA" --build-arg DUN_BYTES="$DUN_BYTES" \
    --build-arg DUNB_PATH="$DUNB_PATH" --build-arg DUNB_SHA="$DUNB_SHA" --build-arg DUNB_BYTES="$DUNB_BYTES" \
    -t "$REG/$NAME:$tag" -t "$REG/$NAME:latest" "$ctx"
unset ND_TOKEN_SECRET
# a token must never be in the image: check its files' history and settings
if docker history --no-trunc "$REG/$NAME:$tag" | grep -qF "$(grep -oE '[A-Za-z0-9_-]{30,}' "$TF" | tail -n 1)"; then
    echo "the build token appears in the image history: not pushing" >&2; exit 1
fi
docker run --rm --entrypoint cat "$REG/$NAME:$tag" /root/.nd-worker/config.json | grep -q '"token"' && { echo "config.json in the image holds a token: not pushing" >&2; exit 1; }
docker history --format '{{.Size}}\t{{.CreatedBy}}' "$REG/$NAME:$tag" | cut -c1-110 | head -n 16
[ "${ND_IMAGE_NO_PUSH:-}" = 1 ] && exit 0
docker login -u nd --password-stdin "$REG" < "$PW" > /dev/null
# The registry sends every check of a layer to the image bucket (registry/config.yml, redirect), so a push stops with
# "unknown blob" at the first new layer that is not in the bucket yet. Copy what the registry holds to the bucket
# (nd/tools/r2-images/sync.py; nd/tools/upcap caps its upload) and push again, until the push goes through: one round
# for each batch of new layers (four rounds for 5.4 GB of new layers on 2026-12-12).
sync="$here/../tools/r2-images/sync.py"; ok=0
for _ in 1 2 3 4 5 6 7 8 9 10; do
    python3 "$sync" | tail -n 1
    if docker push -q "$REG/$NAME:$tag"; then ok=1; break; fi
done
[ "$ok" = 1 ] || { echo "the push did not go through after ten rounds" >&2; exit 1; }
docker push -q "$REG/$NAME:latest"; python3 "$sync" | tail -n 1
docker logout "$REG" > /dev/null
echo "pushed $REG/$NAME:$tag (rented machines: nd.tteles.dev/$NAME:$tag)"
# Layer downloads are served from the R2 bucket (nd/tools/r2-images): copy what was just pushed there, or it cannot be pulled.
if [ "${ND_IMAGE_NO_PUSH:-}" != 1 ]; then python3 "$here/../tools/r2-images/sync.py"; fi
