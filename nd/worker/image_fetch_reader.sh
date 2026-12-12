#!/bin/sh
# Used inside the Dockerfile only: fetch one reader folder archive from the coordinator, check it, and unpack and stamp
# it in $ND_HOME/models exactly as install.sh (install_model_folder) does.
#   image_fetch_reader.sh <server> <path under /dl/> <sha256> <bytes>
# The worker token comes from the BuildKit secret /run/secrets/nd_token, which never ends up in a layer.
set -eu
server=$1; path=$2; sha=$3; bytes=$4
[ -n "$path" ] && [ -n "$sha" ] || { echo "image_fetch_reader.sh: no reader path or checksum given" >&2; exit 1; }
md=$ND_HOME/models; base=$(basename "$path"); f=/tmp/$base
mkdir -p "$md"
t0=$(date +%s)
curl -fsSL --retry 5 --retry-delay 10 -A nd-worker -H "Authorization: Bearer $(cat /run/secrets/nd_token)" "$server/dl/$path" -o "$f"
t1=$(date +%s)
[ -z "$bytes" ] || [ "$(wc -c < "$f" | tr -d ' ')" = "$bytes" ] || { echo "$base: wrong size" >&2; exit 1; }
echo "$sha  $f" | sha256sum -c --quiet - || { echo "$base: checksum does not match" >&2; exit 1; }
tmp=$md/.unpack; rm -rf "$tmp"; mkdir -p "$tmp"
tar -xf "$f" -C "$tmp" --no-same-owner
n=$(ls -A "$tmp" | wc -l | tr -d ' '); first=$(ls -A "$tmp" | head -n 1)
if [ "$n" = 1 ] && [ -d "$tmp/$first" ]; then name=$first; src=$tmp/$first
else name=${base%.tar.gz}; name=${name%.tgz}; name=${name%.tar}; src=$tmp; fi
[ -f "$src/config.json" ] || { echo "$base: no config.json in the archive" >&2; exit 1; }
rm -rf "${md:?}/$name"; mv "$src" "$md/$name"; rm -rf "$tmp" "$f"
printf '%s' "$sha" > "$md/.$base.sha256"
echo "$name: $(du -sh "$md/$name" | cut -f1), downloaded in $((t1 - t0)) s"
