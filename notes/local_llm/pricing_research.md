# Prices and throughput benchmarks (web research, 2026-12-08)

A research subagent collected these. Direct fetches of runpod.io, lambda.ai, modal.com, vast.ai and openai.com were
blocked from this container, so those numbers come from search snippets and price trackers ("2nd-hand", ±20%).
The Hugging Face and Anthropic prices were read from their own pages.

## Rented GPUs, $ per GPU-hour

| GPU | Runpod | Lambda | Vast.ai (median) | Modal | HF Endpoints (verified) |
|---|---|---|---|---|---|
| RTX 4090 (24 GB) | 0.89 | – | 0.47–0.50 (from 0.27) | – | – |
| RTX 5090 (32 GB) | ? | – | 0.63–0.78 (from 0.37) | – | – |
| L40S (48 GB) | ? | – | ~1.54 | ~1.95 | 1.80 |
| A100 80GB | 1.79 (community from 1.39) | ? | ? | 2.50–2.69 | 2.50 |
| H100 80GB | 3.99 (community from 2.69) | 3.29–4.29 | ~1.93 | 3.95–4.29 | 10.00 (GCP) |
| H200 | 5.29 | ? | ~5.25 | 4.54–4.99 | 5.00 |

## Hosted open models, $ per M tokens in / out (OpenRouter unless noted)

| model | price |
|---|---|
| Qwen4-35B-A3B (vision, released 2026-12-04) | 0.06 / 0.36 |
| Gemma 4 26B-A4B | 0.04 / 0.15 |
| Gemma 4 31B | 0.10 / 0.34 |
| Qwen3-VL-30B-A3B | 0.13 / 0.52 |
| Qwen3-VL-32B | ~0.16 / 0.64 |
| Qwen3-VL-8B | 0.08 / 0.20 |
| Qwen3-VL-235B-A22B | 0.20 / 0.88 |
| Mistral Small 3.2 24B | 0.075 / 0.20 |
| MiniCPM-V 4.7, InternVL3.5 | no hosted API (self-host: vLLM / llama.cpp) |

Image tokens: Qwen3-VL ≈ (h/32)×(w/32), capped at about 1,280 tokens by the default max_pixels. Gemma 4 uses a fixed
per-image budget of 70 to 1,120 tokens (default 280).

## Claude list prices, $ per M tokens in / out (Batch API halves these)

Haiku 5.5: 0.10 / 0.50. Sonnet 5.5: 2 / 10. Opus 5.5: 4 / 20.

## Throughput reference points (unverified unless stated)

- vLLM, Qwen2.5-VL-7B, 1× A100: about 21 requests/s with small images (GitHub issue, not an official benchmark).
- vLLM, Qwen3-VL-30B-A3B-FP8, 1× GB200, 64 concurrent requests: about 3,000 output tokens/s, about 20 requests/s
  (NVIDIA Dynamo recipe).
- llama.cpp on CPU, 8B model at Q4: about 200 prompt tokens/s and 26 output tokens/s on 16 threads. Image encoding
  on CPU is the bottleneck.
- Mac M4 Max, Qwen3-VL-8B (oMLX): about 840 prompt tokens/s and 50 output tokens/s.

Sources are listed in the agent transcript. The key ones: openrouter.ai model pages,
huggingface.co/docs/inference-endpoints/pricing, platform.claude.com pricing, pricingsaas.com (Runpod and Modal price
changes), docs.nvidia.com/dynamo/benchmarks/qwen3-vl-embedding-cache, github.com/vllm-project/vllm/issues/24728.
