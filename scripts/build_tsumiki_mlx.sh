#!/usr/bin/env bash
# Build MLX copies of the TSUMIKI models (and their base models) for Apple silicon,
# to serve with scripts/serve_tsumiki_mlx.sh instead of vLLM, which needs an NVIDIA GPU.
#
#   scripts/build_tsumiki_mlx.sh VARIANT [VARIANT ...]
#   scripts/build_tsumiki_mlx.sh --list
#
# VARIANT       what it builds                                   MLX size  output dir ($MODELS/...)
#   9b          TSUMIKI-9B,  Qwen3.5-9B  + tsumiki-9b-lora, bf16    ~17 GB   tsumiki-9b-mlx
#   9b-8bit     same, 8-bit                                          ~10 GB   tsumiki-9b-mlx-8bit
#   9b-4bit     same, 4-bit  (Mac stand-in for the vLLM NF4 build)   ~5 GB    tsumiki-9b-mlx-4bit
#   27b         TSUMIKI-27B, Qwen3.8-27B + tsumiki-27b-lora, bf16   ~54 GB   tsumiki-27b-mlx
#   27b-8bit    same, 8-bit  (Mac stand-in for tsumiki-27b-fp8)      ~29 GB   tsumiki-27b-mlx-8bit
#   27b-4bit    same, 4-bit                                          ~15 GB   tsumiki-27b-mlx-4bit
#   base-9b     Qwen3.5-9B without the LoRA, bf16 (baseline)         ~17 GB   qwen3.5-9b-mlx
#   base-27b    Qwen3.8-27B without the LoRA, bf16 (baseline)        ~54 GB   qwen3.8-27b-mlx
#
# For a TSUMIKI variant the script downloads the base model and the LoRA adapter
# (Hugging Face cache), checks the adapter against the repo's SHA256SUMS.txt, merges
# the LoRA into the base weights once (W + alpha/r * B @ A, scripts/merge_lora.py,
# torch + safetensors only) into $MODELS/tsumiki-{9b,27b}-merged, and converts that
# to MLX. The bf16, 8-bit and 4-bit variants share the merged copy.
#
# The 27B is merged from the BF16 base + LoRA, not from keio-csg/tsumiki-27b-fp8:
# that checkpoint is CUDA Block-FP8, which MLX does not load.
#
# Disk: a 27B build needs about 55 GB download + 55 GB merged + the MLX output.
# Needs: hf (huggingface_hub CLI), uv, mlx_lm.convert (brew install mlx-lm).
#
# Settings: TSUMIKI_MODELS_DIR (default /Volumes/xwz/experiments-llm/models),
#   TSUMIKI_9B_BASE_MODEL, TSUMIKI_9B_ADAPTER, TSUMIKI_27B_BASE_MODEL, TSUMIKI_27B_ADAPTER,
#   TSUMIKI_MLX_FORCE=1 to rebuild an output that exists.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODELS="${TSUMIKI_MODELS_DIR:-/Volumes/xwz/experiments-llm/models}"
BASE_9B="${TSUMIKI_9B_BASE_MODEL:-Qwen/Qwen3.5-9B}"
ADAPTER_9B="${TSUMIKI_9B_ADAPTER:-keio-csg/tsumiki-9b-lora}"
BASE_27B="${TSUMIKI_27B_BASE_MODEL:-Qwen/Qwen3.8-27B}"
ADAPTER_27B="${TSUMIKI_27B_ADAPTER:-keio-csg/tsumiki-27b-lora}"
export HF_HUB_DISABLE_TELEMETRY=1 DO_NOT_TRACK=1

usage() { sed -n '2,/^set -euo/p' "${BASH_SOURCE[0]}" | sed '$d; s/^# \{0,1\}//'; }
die() { echo "build_tsumiki_mlx: $*" >&2; exit 2; }

[[ $# -gt 0 ]] || { usage; exit 2; }
case "$1" in -h|--help|--list) usage; exit 0 ;; esac
for tool in hf uv mlx_lm.convert; do command -v "$tool" >/dev/null || die "$tool not found"; done
mkdir -p "$MODELS"

# A merged dir is complete when every shard its index names is present.
merged_complete() {
  local d="$1"
  [[ -f "$d/config.json" && -f "$d/model.safetensors.index.json" ]] || return 1
  python3 - "$d" <<'EOF'
import json, sys
from pathlib import Path
d = Path(sys.argv[1])
shards = set(json.loads((d / "model.safetensors.index.json").read_text())["weight_map"].values())
sys.exit(0 if all((d / s).is_file() for s in shards) else 1)
EOF
}

# merge SIZE BASE_REPO ADAPTER_REPO -> prints the merged dir; reuses a complete one.
merge() {
  local size="$1" base_repo="$2" adapter_repo="$3"
  local merged="$MODELS/tsumiki-$size-merged"
  if merged_complete "$merged"; then
    echo "== using merged $merged" >&2
  else
    echo "== downloading $base_repo and $adapter_repo" >&2
    local base_dir adapter_dir
    base_dir=$(hf download "$base_repo" --quiet)
    adapter_dir=$(hf download "$adapter_repo" --quiet)
    echo "== checking adapter checksum" >&2
    ( cd "$adapter_dir" && grep ' adapter_model.safetensors$' SHA256SUMS.txt | shasum -a 256 -c - ) >&2
    echo "== merging LoRA into $merged" >&2
    local venv="$MODELS/.merge-venv"
    [[ -x "$venv/bin/python" ]] || { uv venv -q --python 3.12 "$venv"; uv pip install -q --python "$venv/bin/python" torch safetensors numpy; }
    rm -rf "$merged"
    "$venv/bin/python" "$SCRIPT_DIR/merge_lora.py" "$base_dir" "$adapter_dir" "$merged" >&2
  fi
  echo "$merged"
}

# convert SRC OUT_NAME BITS(0 = bf16) [CHAT_TEMPLATE_DIR]
convert() {
  local src="$1" out="$MODELS/$2" bits="$3"
  if [[ -f "$out/config.json" && "${TSUMIKI_MLX_FORCE:-0}" != 1 ]]; then
    echo "== $out exists, skipping (TSUMIKI_MLX_FORCE=1 to rebuild)"
    return
  fi
  echo "== converting to MLX in $out" "$( [[ $bits == 0 ]] && echo '(bf16)' || echo "($bits-bit)")"
  rm -rf "$out"
  local q=()
  [[ $bits != 0 ]] && q=(-q --q-bits "$bits" --q-group-size 64)
  mlx_lm.convert --hf-path "$src" --mlx-path "$out" --dtype bfloat16 ${q[@]+"${q[@]}"}
  # The LoRA repos ship their own chat template; the merged dir carries it.
  [[ -f "$src/chat_template.jinja" ]] && cp "$src/chat_template.jinja" "$out/"
  echo "done: $out"
}

for v in "$@"; do
  case "$v" in
    9b)        convert "$(merge 9b "$BASE_9B" "$ADAPTER_9B")"    tsumiki-9b-mlx        0 ;;
    9b-8bit)   convert "$(merge 9b "$BASE_9B" "$ADAPTER_9B")"    tsumiki-9b-mlx-8bit   8 ;;
    9b-4bit)   convert "$(merge 9b "$BASE_9B" "$ADAPTER_9B")"    tsumiki-9b-mlx-4bit   4 ;;
    27b)       convert "$(merge 27b "$BASE_27B" "$ADAPTER_27B")" tsumiki-27b-mlx       0 ;;
    27b-8bit)  convert "$(merge 27b "$BASE_27B" "$ADAPTER_27B")" tsumiki-27b-mlx-8bit  8 ;;
    27b-4bit)  convert "$(merge 27b "$BASE_27B" "$ADAPTER_27B")" tsumiki-27b-mlx-4bit  4 ;;
    base-9b)   convert "$BASE_9B"  qwen3.5-9b-mlx  0 ;;
    base-27b)  convert "$BASE_27B" qwen3.8-27b-mlx 0 ;;
    *) die "unknown variant '$v' (--list shows them)" ;;
  esac
done
