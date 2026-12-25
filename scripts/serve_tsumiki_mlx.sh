#!/usr/bin/env bash
# Serve the MLX TSUMIKI models on Apple silicon with mlx_lm.server (OpenAI-style API),
# instead of vLLM, which needs an NVIDIA GPU. Build the models first with
# scripts/build_tsumiki_mlx.sh.
#
#   scripts/serve_tsumiki_mlx.sh [VARIANT] [mlx_lm.server args ...]
#
# VARIANT (default 9b) is the model loaded at start and answered for "default_model":
#   9b 9b-8bit 9b-4bit 27b 27b-8bit 27b-4bit base-9b base-27b
#
# One server serves every built model: mlx_lm.server loads the model a request names
# in its "model" field (the model's full directory path), swapping out the previous
# one. models.toml points each entry at its directory, so `--model NAME` in the eval
# scripts picks the model. Comparison runs go one model at a time, so models are
# not swapped back and forth mid-run.
#
# The API answers on http://127.0.0.1:${TSUMIKI_MLX_PORT:-8000}/v1. From the nc-apps
# container it is http://host.docker.internal:8000 (the eval scripts rewrite
# 127.0.0.1 to that themselves when they run in the container).
#
#   scripts/serve_tsumiki_mlx.sh 27b-8bit
#   curl http://127.0.0.1:8000/v1/models
set -euo pipefail

MODELS="${TSUMIKI_MODELS_DIR:-/Volumes/xwz/experiments-llm/models}"
HOST="${TSUMIKI_MLX_HOST:-127.0.0.1}"
PORT="${TSUMIKI_MLX_PORT:-${TSUMIKI_9B_PORT:-8000}}"

variant="9b"
if [[ $# -gt 0 && "$1" != -* ]]; then variant="$1"; shift; fi
case "$variant" in
  9b)       dir=tsumiki-9b-mlx ;;
  9b-8bit)  dir=tsumiki-9b-mlx-8bit ;;
  9b-4bit)  dir=tsumiki-9b-mlx-4bit ;;
  27b)      dir=tsumiki-27b-mlx ;;
  27b-8bit) dir=tsumiki-27b-mlx-8bit ;;
  27b-4bit) dir=tsumiki-27b-mlx-4bit ;;
  base-9b)  dir=qwen3.5-9b-mlx ;;
  base-27b) dir=qwen3.8-27b-mlx ;;
  *) echo "unknown variant '$variant'" >&2; exit 2 ;;
esac
MODEL_DIR="${TSUMIKI_MLX_MODEL_DIR:-$MODELS/$dir}"

[[ -f "$MODEL_DIR/config.json" ]] || { echo "No MLX model at $MODEL_DIR; run scripts/build_tsumiki_mlx.sh $variant first" >&2; exit 2; }
# Used by scripts/chat_mlx.py to resolve a variant without starting a server.
if [[ "${1:-}" == "--print-model-dir" ]]; then echo "$MODEL_DIR"; exit 0; fi
command -v mlx_lm.server >/dev/null || { echo "mlx_lm.server not found (brew install mlx-lm)" >&2; exit 2; }

echo "serving $MODEL_DIR on http://$HOST:$PORT/v1 (other built models load on request)" >&2
export HF_HUB_DISABLE_TELEMETRY=1 DO_NOT_TRACK=1
exec mlx_lm.server --model "$MODEL_DIR" --host "$HOST" --port "$PORT" --max-tokens 16384 "$@"
