# syntax=docker/dockerfile:1.7
# Ready-made nd worker for rented NVIDIA cards (vLLM backend): build with nd/worker/build_image.sh, not by hand.
# Same layout as `ND_BACKEND=vllm sh install.sh` produces in /root/.nd-worker (venv, app, models, nd-worker launcher), so
# `nd-worker status/stop/update` and the worker's own reader downloads keep working. No token or other secret is in any
# layer: the readers are fetched with a BuildKit secret, and the worker's token is given at start (see nd-start).
# Layers, biggest and most stable first, so a new worker version or a new reader set is a small pull:
#   ubuntu + apt (the packages Vast's ssh setup would otherwise install, and gcc/Python headers for Triton)
#   CUDA libraries from PyPI | torch, Triton, FlashInfer | vLLM 0.35.0 and the rest (pinned in image-requirements.txt)
#   stock GLM-OCR (Hugging Face cache) | reader dun | reader dunb | worker code and settings
FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8 \
    NVIDIA_VISIBLE_DEVICES=all NVIDIA_DRIVER_CAPABILITIES=compute,utility \
    ND_HOME=/root/.nd-worker HF_HOME=/root/.cache/huggingface \
    UV_PYTHON_INSTALL_DIR=/root/.nd-worker/python UV_COMPILE_BYTECODE=1 UV_NO_CACHE=1 UV_LINK_MODE=copy
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends \
        ca-certificates curl gcc g++ libc6-dev libgomp1 python3-dev \
        openssh-server locales sudo tmux wget rsync less software-properties-common >/dev/null \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv
COPY image-requirements.txt /tmp/req.txt
# Python 3.12 environment as the installer makes it; the pinned packages in three layers that can download side by side
RUN uv venv -q --python 3.12 $ND_HOME/venv \
    && grep -E '^nvidia-' /tmp/req.txt > /tmp/r1.txt \
    && uv pip install -q --python $ND_HOME/venv/bin/python --no-deps -r /tmp/r1.txt
RUN grep -E '^(torch|triton|tokenspeed|flashinfer)' /tmp/req.txt > /tmp/r2.txt \
    && uv pip install -q --python $ND_HOME/venv/bin/python --no-deps -r /tmp/r2.txt
RUN uv pip install -q --python $ND_HOME/venv/bin/python --no-deps -r /tmp/req.txt \
    && uv pip check --python $ND_HOME/venv/bin/python \
    && $ND_HOME/venv/bin/python -c "import vllm, rapidocr, onnxruntime, PIL, numpy; print('vllm', vllm.__version__)"
# the released GLM-OCR, where vLLM looks for "zai-org/GLM-OCR"
ARG GLM_OCR_REVISION=main
RUN $ND_HOME/venv/bin/hf download zai-org/GLM-OCR --revision "$GLM_OCR_REVISION" >/dev/null \
    && du -sh $HF_HOME/hub
# The reader set the coordinator named at build time (build_image.sh passes names, paths and checksums from its hello),
# unpacked and stamped exactly as install.sh / the worker do, so the worker finds them in place and downloads nothing.
ARG ND_SERVER=https://nd.tteles.dev
ARG DUN_PATH DUN_SHA DUN_BYTES
RUN --mount=type=secret,id=nd_token,required=true --mount=type=bind,source=image_fetch_reader.sh,target=/tmp/fetch.sh \
    sh /tmp/fetch.sh "$ND_SERVER" "$DUN_PATH" "$DUN_SHA" "$DUN_BYTES"
ARG DUNB_PATH DUNB_SHA DUNB_BYTES
RUN --mount=type=secret,id=nd_token,required=true --mount=type=bind,source=image_fetch_reader.sh,target=/tmp/fetch.sh \
    sh /tmp/fetch.sh "$ND_SERVER" "$DUNB_PATH" "$DUNB_SHA" "$DUNB_BYTES"
# Triton's compiled kernels from a worker that ran on the fleet's card (optional, see build_image.sh). Triton keys each
# entry by kernel source, card architecture and compiler, so on another card they are simply not used. They save the
# dun reader (Qwen3.5 linear attention) about a minute of kernel compiling at start on an RTX 5060 Ti.
COPY triton-cache/ /root/.triton/cache/
# the worker (build_archive.sh output, unpacked as install.sh does), its settings without a token, and the start script
COPY --chmod=755 nd-start /usr/local/bin/nd-start
COPY app $ND_HOME/app
COPY readers.json $ND_HOME/models/.readers.json
ARG ND_IMAGE=nd-worker
RUN cp $ND_HOME/app/nd-worker $ND_HOME/nd-worker && chmod 755 $ND_HOME/nd-worker \
    && mkdir -p $ND_HOME/logs $ND_HOME/dl \
    && printf '{"server": "%s", "backend": "vllm", "llamacpp_extra_args": [], "vllm_extra_args": []}\n' "$ND_SERVER" > $ND_HOME/config.json \
    && chmod 600 $ND_HOME/config.json && echo "$ND_IMAGE" > $ND_HOME/IMAGE \
    && $ND_HOME/nd-worker version
WORKDIR /root
CMD ["/usr/local/bin/nd-start"]
