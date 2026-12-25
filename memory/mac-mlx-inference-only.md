---
name: mac-mlx-inference-only
description: "User runs TSUMIKI models locally on the Mac with MLX, not on a GPU/vLLM — default all serving/inference advice to MLX"
metadata:
  node_type: memory
  type: user
  originSessionId: 9563d5bd-55fb-48d8-a902-cf728848b0b8
  modified: 2026-12-21T23:31:55.603Z
---

The user has no GPU and runs TSUMIKI models on their Apple-silicon Mac via MLX (Homebrew mlx-lm: `mlx_lm.server`, `mlx_lm.convert`). Serving: scripts/serve_tsumiki_9b_mlx.sh (OpenAI API on 127.0.0.1:8000/v1); build: scripts/build_tsumiki_9b_mlx.sh; model at /Volumes/xwz/experiments-llm/models/tsumiki-9b-mlx.

**Why:** User said (2026-12-21): "I'm not using a GPU. I will run the model on the Mac. Stick to that."

**How to apply:** Don't suggest vLLM, CUDA, NVIDIA-only paths or FP8 GPU builds. When the repo's docs or scripts assume vLLM, adapt them to the MLX server instead (from Docker containers, use host.docker.internal:8000).

Measured 2026-12-24: Docker containers on this Mac cannot use the Apple GPU. MLX inside a Linux container (mlx 0.33, CPU, one core busy) did not finish a 48-token reply from tsumiki-9b-mlx-4bit in about 9 minutes, so a "model container" here means CPU-only and is not usable that way. The working arrangement is the MLX server on the host as the model service, reached from containers at host.docker.internal:8000. See [[tsumiki-vscode-extension-and-nc-apps-locations]].
