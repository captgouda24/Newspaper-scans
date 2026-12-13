#!/bin/sh
# nd-worker installer for Linux x86-64 (WSL2 included).
#   curl -fsSL https://nd.tteles.dev/install.sh | sh -s -- <token> [server URL]
# Runs the models with llama.cpp: the CUDA build on NVIDIA cards, the Vulkan build on AMD, Intel and others.
# ND_BACKEND=vllm (opt-in, NVIDIA cards of 16 GB or more with a C compiler and the Python headers) installs vLLM instead:
# several times faster than llama.cpp and not held back by a slow processor.
# Everything goes into ~/.nd-worker (or $ND_HOME); with vLLM also the released GLM-OCR model in the Hugging Face cache.
# No root needed. Running it again updates the worker and skips downloads that are already finished.
# Testing hooks (not for volunteers): ND_INSTALL_SKIP_ENV=1 skips the Python environment and the Hugging Face download;
# ND_INSTALL_PYTHON picks the Python used to read JSON; ND_INSTALL_GLIBC fakes the C library version;
# ND_INSTALL_NO_SYSTEM_VULKAN=1 / ND_INSTALL_NO_SYSTEM_GOMP=1 act as if the system's Vulkan / libgomp library were missing.
set -eu

main() {
    TOKEN=${1:-}
    SERVER=${2:-https://nd.tteles.dev}
    SERVER=${SERVER%/}
    ND_HOME=${ND_HOME:-$HOME/.nd-worker}
    BACKEND=${ND_BACKEND:-llamacpp}
    case "$BACKEND" in llamacpp|vllm) ;; *) die "ND_BACKEND must be llamacpp or vllm (it is '$BACKEND')." ;; esac
    if [ -z "$TOKEN" ]; then
        die "no token given. Use: curl -fsSL $SERVER/install.sh | sh -s -- YOUR-TOKEN"
    fi

    say "nd-worker installer: checking this computer."
    check_computer
    mkdir -p "$ND_HOME/dl" "$ND_HOME/models" "$ND_HOME/logs" "$ND_HOME/llama"

    if [ "${ND_INSTALL_SKIP_ENV:-}" != 1 ]; then
        find_uv
        export UV_PYTHON_INSTALL_DIR="$ND_HOME/python" UV_CACHE_DIR="$ND_HOME/cache/uv"
        if [ ! -x "$ND_HOME/venv/bin/python" ]; then
            say "Creating the Python 3.12 environment."
            "$UV" venv --python 3.12 "$ND_HOME/venv"
        fi
        say "Installing the Python packages."
        if [ "$BACKEND" = vllm ]; then
            # vLLM is pinned to the version the readers and the worker's server options were tested with.
            "$UV" pip install --python "$ND_HOME/venv/bin/python" "vllm==0.35.0" rapidocr onnxruntime pillow numpy
        else
            "$UV" pip install --python "$ND_HOME/venv/bin/python" rapidocr onnxruntime pillow numpy
        fi
    fi
    PY=${ND_INSTALL_PYTHON:-$ND_HOME/venv/bin/python}

    say "Contacting the server."
    code=$(curl -sS -o "$ND_HOME/dl/hello.json" -w '%{http_code}' -H "Authorization: Bearer $TOKEN" "$SERVER/api/hello") \
        || die "could not reach $SERVER. Check the internet connection and try again."
    case "$code" in
        200) ;;
        401|403) die "the server did not accept the token. Check that you copied the whole token." ;;
        *) die "the server answered with an error ($code). Please try again later." ;;
    esac

    say "Downloading the worker."
    get_file "$SERVER/dl/nd-worker.tar.gz?v=$(date +%s)" "$ND_HOME/dl/nd-worker.tar.gz" "" "" fresh
    rm -rf "$ND_HOME/app.new"; mkdir -p "$ND_HOME/app.new"
    tar -xzf "$ND_HOME/dl/nd-worker.tar.gz" -C "$ND_HOME/app.new" --no-same-owner
    [ -f "$ND_HOME/app.new/nd_worker.py" ] || die "the worker archive from the server is not complete."
    rm -rf "$ND_HOME/app.old"
    if [ -d "$ND_HOME/app" ]; then mv "$ND_HOME/app" "$ND_HOME/app.old"; fi
    mv "$ND_HOME/app.new" "$ND_HOME/app"; rm -rf "$ND_HOME/app.old"
    cp "$ND_HOME/app/nd-worker" "$ND_HOME/nd-worker"; chmod 755 "$ND_HOME/nd-worker"

    say "Downloading the reading models (several GB; an interrupted download resumes when you run this again)."
    # llama.cpp uses the .gguf files; vLLM uses the model folders (.tar archives)
    "$PY" -c '
import json, sys
for m in json.load(open(sys.argv[1])).get("models", []):
    p = m["path"]
    if (p.endswith(".gguf") if sys.argv[2] == "llamacpp" else p.endswith((".tar", ".tar.gz", ".tgz"))):
        print(p, m["sha256"], m.get("bytes") or "")
' "$ND_HOME/dl/hello.json" "$BACKEND" > "$ND_HOME/dl/models.txt"
    [ -s "$ND_HOME/dl/models.txt" ] || die "the server did not list any models for $BACKEND. Please tell the project."
    while read -r path sha bytes; do
        if [ "$BACKEND" = vllm ]; then install_model_folder "$path" "$sha" "$bytes"; else install_model_file "$path" "$sha" "$bytes"; fi
    done < "$ND_HOME/dl/models.txt"

    if [ "$BACKEND" = llamacpp ]; then install_llama; install_server_patch; fi

    write_config

    if [ "$BACKEND" = vllm ] && [ "${ND_INSTALL_SKIP_ENV:-}" != 1 ]; then
        say "Downloading the released GLM-OCR model from Hugging Face."
        if [ -x "$ND_HOME/venv/bin/hf" ]; then
            "$ND_HOME/venv/bin/hf" download zai-org/GLM-OCR >/dev/null
        else
            "$ND_HOME/venv/bin/python" -c 'from huggingface_hub import snapshot_download; snapshot_download("zai-org/GLM-OCR")'
        fi
    fi

    say ""
    say "Done. The worker is installed in $ND_HOME."
    say "Start it (it keeps working until you stop it; the first start takes a few minutes):"
    say "    $ND_HOME/nd-worker run"
    say "Stop it (or press Ctrl-C in its window):"
    say "    $ND_HOME/nd-worker stop"
}

say() { printf '%s\n' "$*"; }
die() { printf '\nCannot continue: %s\n' "$*" >&2; exit 1; }

glibc_version() {
    if [ -n "${ND_INSTALL_GLIBC:-}" ]; then echo "$ND_INSTALL_GLIBC"; return; fi
    v=$(getconf GNU_LIBC_VERSION 2>/dev/null | awk '{print $2}') || v=""
    if [ -z "$v" ]; then v=$(ldd --version 2>/dev/null | head -n 1 | awk '{print $NF}') || v=""; fi
    echo "$v"
}

has_vulkan() {
    command -v vulkaninfo >/dev/null 2>&1 && return 0
    [ "${ND_INSTALL_NO_SYSTEM_VULKAN:-}" = 1 ] && return 1
    has_lib libvulkan.so.1
}

has_lib() {    # has_lib <file name>: a shared library the system's loader can find
    if command -v ldconfig >/dev/null 2>&1 && ldconfig -p 2>/dev/null | grep -q "$1"; then return 0; fi
    if [ -x /sbin/ldconfig ] && /sbin/ldconfig -p 2>/dev/null | grep -q "$1"; then return 0; fi
    for d in /usr/lib/x86_64-linux-gnu /lib/x86_64-linux-gnu /usr/lib64 /lib64 /usr/lib /usr/local/lib /usr/lib/wsl/lib; do
        [ -e "$d/$1" ] && return 0
    done
    return 1
}

has_gomp() {
    [ "${ND_INSTALL_NO_SYSTEM_GOMP:-}" = 1 ] && return 1
    has_lib libgomp.so.1
}

# The CUDA build of llama-server needs the system's OpenMP library (libgomp.so.1), which a bare system may lack.
# As root on Debian/Ubuntu, offer to install it; otherwise say which command to run.
check_gomp() {
    has_gomp && return 0
    if [ "$(id -u)" = 0 ] && command -v apt-get >/dev/null 2>&1 && (: > /dev/tty) 2>/dev/null && [ "${ND_INSTALL_NO_SYSTEM_GOMP:-}" != 1 ]; then
        printf 'The library libgomp.so.1 (needed by llama.cpp) is missing. Install it now with "apt-get install -y libgomp1"? [Y/n] ' > /dev/tty
        read -r ans < /dev/tty || ans=n
        case "$ans" in
            ''|y|Y|yes|YES) apt-get install -y libgomp1 && has_gomp && return 0 ;;
        esac
    fi
    problems="$problems
 - The system library libgomp.so.1 (OpenMP), which the NVIDIA build of llama.cpp needs, is missing. Install it with:
       sudo apt install libgomp1          (Debian, Ubuntu)
       sudo dnf install libgomp           (Fedora)
   then run this installer again."
}

check_computer() {
    problems=""
    os=$(uname -s); arch=$(uname -m)
    if [ "$os" != Linux ] || [ "$arch" != x86_64 ]; then
        problems="$problems
 - This installer needs Linux on a 64-bit Intel/AMD processor (this is $os $arch). On Windows, use install.ps1."
    fi
    for tool in curl tar gzip sha256sum awk; do
        command -v "$tool" >/dev/null 2>&1 || problems="$problems
 - The program '$tool' is missing; install it with your system's package manager."
    done
    NV_LINE=""; NV_MIB=""
    if command -v nvidia-smi >/dev/null 2>&1; then
        NV_LINE=$(nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits 2>/dev/null | head -n 1) || NV_LINE=""
        NV_MIB=$(printf '%s' "$NV_LINE" | awk -F, 'NF > 1 {gsub(/ /, "", $NF); print int($NF)}')
        [ -n "$NV_MIB" ] || NV_LINE=""
    fi
    need_gb=12
    if [ "$BACKEND" = vllm ]; then
        need_gb=25
        if [ -z "$NV_LINE" ]; then
            problems="$problems
 - ND_BACKEND=vllm needs a working NVIDIA card and driver (nvidia-smi). Leave ND_BACKEND out to use llama.cpp."
        elif [ "$NV_MIB" -lt 15000 ]; then
            problems="$problems
 - ND_BACKEND=vllm needs a card with 16 GB or more (this one: $NV_LINE MiB). Leave ND_BACKEND out to use llama.cpp."
        fi
        command -v gcc >/dev/null 2>&1 || command -v cc >/dev/null 2>&1 || problems="$problems
 - ND_BACKEND=vllm needs a C compiler at run time; install gcc (Ubuntu: sudo apt install gcc)."
        [ -f /usr/include/python3.12/Python.h ] || [ "${ND_INSTALL_SKIP_ENV:-}" = 1 ] || problems="$problems
 - ND_BACKEND=vllm needs the Python 3.12 headers at run time (Ubuntu 24.04: sudo apt install python3-dev)."
    else
        v=$(glibc_version); maj=${v%%.*}; min=${v#*.}; min=${min%%.*}
        case "$maj$min" in ''|*[!0-9]*) maj=0; min=0 ;; esac
        if [ "$maj" -lt 2 ] || { [ "$maj" -eq 2 ] && [ "$min" -lt 38 ]; }; then
            problems="$problems
 - This Linux is too old: its C library (glibc) is version ${v:-unknown}, and the model runner needs 2.38 or newer.
   Ubuntu 24.04 or newer works, as does any equally recent distribution (Debian 13, Fedora 39 and later, ...)."
        fi
        if [ -n "$NV_LINE" ]; then
            BUILD=cuda; say "Graphics card: $NV_LINE MiB (NVIDIA: using the CUDA build of llama.cpp)"
            check_gomp
        else
            BUILD=vulkan
            if has_vulkan; then
                say "No NVIDIA card found: using the Vulkan build of llama.cpp (AMD, Intel and other cards)."
            else
                problems="$problems
 - No NVIDIA card was found, and Vulkan (used for AMD, Intel and other cards) is not installed. Install the Vulkan
   loader and your card's driver, for example on Ubuntu: sudo apt install libvulkan1 mesa-vulkan-drivers vulkan-tools"
            fi
        fi
    fi
    d=$ND_HOME
    while [ ! -d "$d" ]; do d=$(dirname "$d"); done
    free_kb=$(df -Pk "$d" | awk 'NR==2 {print $4}')
    if [ -n "$free_kb" ] && [ "$free_kb" -lt $((need_gb * 1024 * 1024)) ]; then
        problems="$problems
 - Only $((free_kb / 1024 / 1024)) GB free on the disk holding $ND_HOME; $need_gb GB are needed."
    fi
    if [ -n "$problems" ]; then
        printf '\nThis computer cannot run the worker yet:%s\n' "$problems" >&2
        exit 1
    fi
}

find_uv() {
    UV=""
    if command -v uv >/dev/null 2>&1; then UV=$(command -v uv); fi
    for c in "$ND_HOME/uv/uv" "$ND_HOME/uv/bin/uv"; do
        if [ -z "$UV" ] && [ -x "$c" ]; then UV=$c; fi
    done
    if [ -z "$UV" ]; then
        say "Installing uv (the Python package manager) into $ND_HOME/uv."
        curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="$ND_HOME/uv" UV_NO_MODIFY_PATH=1 INSTALLER_NO_MODIFY_PATH=1 sh
        for c in "$ND_HOME/uv/uv" "$ND_HOME/uv/bin/uv"; do
            if [ -z "$UV" ] && [ -x "$c" ]; then UV=$c; fi
        done
        [ -n "$UV" ] || die "uv could not be installed."
    fi
}

file_size() { wc -c < "$1" | tr -d ' '; }
file_sha() { sha256sum "$1" | awk '{print $1}'; }

# get_file <url> <dest> <sha256 or ""> <bytes or ""> [fresh]
# Downloads to <dest>.part with resume, checks size and checksum, then renames. "fresh" always fetches again.
# The token is sent only to the project's server.
get_file() {
    url=$1; dest=$2; sha=$3; bytes=$4; fresh=${5:-}
    case "$url" in "$SERVER"/*) set -- -H "Authorization: Bearer $TOKEN" ;; *) set -- ;; esac
    if [ "$fresh" = fresh ]; then rm -f "$dest" "$dest.part"; fi
    if [ -f "$dest" ] && [ -n "$sha" ] && [ "$(file_sha "$dest")" = "$sha" ]; then return 0; fi
    if [ -f "$dest.part" ] && [ -n "$bytes" ] && [ "$(file_size "$dest.part")" -gt "$bytes" ]; then rm -f "$dest.part"; fi
    if [ ! -f "$dest.part" ] || [ -z "$bytes" ] || [ "$(file_size "$dest.part")" -ne "$bytes" ]; then
        curl -fL -C - --retry 5 --retry-delay 10 --progress-bar "$@" -o "$dest.part" "$url" \
            || die "the download of $url stopped. Run the install command again to resume it."
    fi
    if [ -z "$sha" ] && [ "$#" -gt 0 ]; then              # from our server without a known checksum: a .sha256 file next to it
        sha=$(curl -fsS "$@" "${url%%\?*}.sha256" 2>/dev/null | awk '{print $1}') || sha=""
    fi
    if [ -n "$sha" ] && [ "$(file_sha "$dest.part")" != "$sha" ]; then
        rm -f "$dest.part"
        die "the download of $url is damaged (checksum does not match). Run the install command again."
    fi
    mv "$dest.part" "$dest"
}

# install_model_file <path under /dl/> <sha256> <bytes>: a .gguf file straight into $ND_HOME/models/
install_model_file() {
    base=$(basename "$1"); stamp="$ND_HOME/models/.$base.sha256"
    if [ -f "$ND_HOME/models/$base" ] && [ -f "$stamp" ] && [ "$(cat "$stamp")" = "$2" ]; then
        say "  $base: already downloaded."
        return 0
    fi
    say "  $base"
    get_file "$SERVER/dl/$1" "$ND_HOME/models/$base" "$2" "$3"
    printf '%s' "$2" > "$stamp"
}

# install_model_folder <path under /dl/> <sha256> <bytes>: a .tar model folder unpacked into $ND_HOME/models/ (vLLM)
install_model_folder() {
    base=$(basename "$1"); stamp="$ND_HOME/models/.$base.sha256"
    if [ -f "$stamp" ] && [ "$(cat "$stamp")" = "$2" ]; then
        say "  $base: already installed."
        return 0
    fi
    say "  $base"
    get_file "$SERVER/dl/$1" "$ND_HOME/dl/$base" "$2" "$3"
    tmp="$ND_HOME/models/.unpack"
    rm -rf "$tmp"; mkdir -p "$tmp"
    tar -xf "$ND_HOME/dl/$base" -C "$tmp" --no-same-owner || die "could not unpack $base (disk full?)."
    n=$(ls -A "$tmp" | wc -l | tr -d ' ')
    first=$(ls -A "$tmp" | head -n 1)
    if [ "$n" = 1 ] && [ -d "$tmp/$first" ]; then
        name=$first; src="$tmp/$first"
    else
        name=${base%.tar.gz}; name=${name%.tgz}; name=${name%.tar}; src=$tmp
    fi
    rm -rf "${ND_HOME:?}/models/$name"
    mv "$src" "$ND_HOME/models/$name"
    rm -rf "$tmp" "$ND_HOME/dl/$base"
    printf '%s' "$2" > "$stamp"
}

# llama.cpp release archives from the URLs in the hello settings, all unpacked into $ND_HOME/llama/
install_llama() {
    say "Downloading llama.cpp ($BUILD build), the program that runs the models on the graphics card."
    "$PY" -c '
import json, sys
s = json.load(open(sys.argv[1])).get("settings") or {}
u = s.get("llamacpp_linux_cuda_urls") if sys.argv[2] == "cuda" else s.get("llamacpp_linux_vulkan_url")
for x in ([u] if isinstance(u, str) else (u or [])): print(x)
' "$ND_HOME/dl/hello.json" "$BUILD" > "$ND_HOME/dl/llama_urls.txt"
    [ -s "$ND_HOME/dl/llama_urls.txt" ] || die "the server did not say where to get llama.cpp ($BUILD build). Please tell the project."
    stamp="$ND_HOME/llama/.source-urls"
    if [ -f "$stamp" ] && cmp -s "$stamp" "$ND_HOME/dl/llama_urls.txt" && [ -n "$(find "$ND_HOME/llama" -name llama-server -type f | head -n 1)" ]; then
        say "  already installed."
        return 0
    fi
    rm -rf "$ND_HOME/llama.new"; mkdir -p "$ND_HOME/llama.new"
    i=0
    while read -r url; do
        i=$((i + 1)); f="$ND_HOME/dl/llama-$i"
        get_file "$url" "$f" "" "" fresh
        case "$url" in
            *.zip) "$PY" -m zipfile -e "$f" "$ND_HOME/llama.new" || die "could not unpack $url." ;;
            *) tar -xf "$f" -C "$ND_HOME/llama.new" --no-same-owner || die "could not unpack $url." ;;
        esac
        rm -f "$f"
    done < "$ND_HOME/dl/llama_urls.txt"
    bin=$(find "$ND_HOME/llama.new" -name llama-server -type f | head -n 1)
    [ -n "$bin" ] || die "the llama.cpp download has no llama-server program. Please tell the project."
    find "$ND_HOME/llama.new" -type f \( -name 'llama-*' -o -name '*.so*' \) -exec chmod u+x {} +
    rm -rf "$ND_HOME/llama"; mv "$ND_HOME/llama.new" "$ND_HOME/llama"
    cp "$ND_HOME/dl/llama_urls.txt" "$stamp"
}

# Optional replacement for llama.cpp's server library (settings key llamacpp_linux_server_lib): the same release with the
# per-token probability code vectorised (nd/worker/llama-patches/b13070-server-fast-logprobs.patch). Applied only when the
# installed llama.cpp came from one of the URLs the setting names; the stock file is kept as *.stock.
install_server_patch() {
    bin=$(find "$ND_HOME/llama" -name llama-server -type f | head -n 1)
    [ -n "$bin" ] || return 0
    dir=$(dirname "$bin"); lib="$dir/libllama-server-impl.so"; stamp="$dir/.server-lib.sha256"
    [ -f "$lib" ] || return 0
    line=$("$PY" -c '
import json, sys
s = json.load(open(sys.argv[1])).get("settings") or {}
x = s.get("llamacpp_linux_server_lib") or {}
urls = [l.strip() for l in open(sys.argv[2]) if l.strip()]
if x.get("path") and x.get("sha256") and any(u in (x.get("for_urls") or []) for u in urls):
    print(x["path"], x["sha256"], x.get("bytes") or "")
' "$ND_HOME/dl/hello.json" "$ND_HOME/dl/llama_urls.txt" 2>/dev/null) || line=""
    [ -n "$line" ] || return 0
    set -- $line
    if [ -f "$stamp" ] && [ "$(cat "$stamp")" = "$2" ]; then return 0; fi
    say "Downloading the faster server library for llama.cpp."
    get_file "$SERVER/dl/$1" "$ND_HOME/dl/server-lib.new" "$2" "$3"
    [ -f "$lib.stock" ] || cp "$lib" "$lib.stock"
    mv "$ND_HOME/dl/server-lib.new" "$lib"; chmod u+x "$lib"
    printf '%s' "$2" > "$stamp"
}

write_config() {
    vram=""
    if [ -n "$NV_MIB" ]; then vram=$(awk -v m="$NV_MIB" 'BEGIN {printf "%.1f", m / 1024}'); fi
    "$PY" -c '
import json, os, sys
p, token, server, backend, vram = sys.argv[1:6]
try: cfg = json.load(open(p))
except (OSError, ValueError): cfg = {}
cfg.update(token=token, server=server, backend=backend)
if vram: cfg["vram_gb"] = float(vram)
cfg.setdefault("llamacpp_extra_args", []); cfg.setdefault("vllm_extra_args", [])
tmp = p + ".tmp"
with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f: json.dump(cfg, f, indent=1)
os.replace(tmp, p)
' "$ND_HOME/config.json" "$TOKEN" "$SERVER" "$BACKEND" "$vram"
}

main "$@"
