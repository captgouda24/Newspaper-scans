#!/bin/sh
# Builds libllama-server-impl.so for the official llama.cpp b13070 Linux x64 releases, with
# b13070-server-fast-logprobs.patch applied. Only this one library is replaced: it holds the HTTP server and links
# against the release's own libllama, libmtmd and libggml, so it works with the CUDA and the Vulkan archives alike
# (tested with the CUDA one). Same compiler family as the release (Ubuntu 24.04, GCC 13).
#   docker run --rm -v "$PWD":/p:ro -v /some/out:/out ubuntu:24.04 sh /p/build_linux_server_lib.sh /out
# What the patch does: when a request asks for token probabilities (our pipeline does, for its review list), the stock
# server builds an array of the whole vocabulary, sorts it and calls expf once per token id, for every generated token,
# on its single main thread: about 1.2 ms a token for OvisOCR3's 248,320-token vocabulary. The patch computes the same
# numbers in three vectorised passes (0.18 ms). Measured on a rented RTX 3080 with an old 3.4 GHz Xeon, 12 crops:
# OvisOCR3 42.2 s -> 24.1-26.2 s (20.9 s without probabilities), GLM-OCR 23.7 s -> 18.6 s; a full task 4 min 8 s -> 3 min 8 s.
set -e
OUT=${1:-/out}
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq >/dev/null
apt-get install -y -qq cmake g++ make libssl-dev git ca-certificates >/dev/null 2>&1
git clone -q --depth 1 --branch b13070 https://github.com/ggml-org/llama.cpp.git /b
cd /b
git apply /p/b13070-server-fast-logprobs.patch
cmake -B build -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=ON -DGGML_BACKEND_DL=ON -DGGML_NATIVE=OFF -DLLAMA_OPENSSL=ON \
  -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_NUMBER=13070 -DLLAMA_BUILD_COMMIT=b40e0de >/dev/null
cmake --build build --target llama-server -j "$(nproc)" >/dev/null
cp build/bin/libllama-server-impl.so "$OUT/libllama-server-impl-b13070-fastprobs.so"
sha256sum "$OUT/libllama-server-impl-b13070-fastprobs.so"
