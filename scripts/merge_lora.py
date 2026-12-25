"""Merge a PEFT LoRA adapter into a Hugging Face safetensors checkpoint, shard by shard.

    python merge_lora.py BASE_DIR ADAPTER_DIR OUT_DIR

For each targeted linear weight W (shape out x in):  W' = W + (alpha / r) * B @ A,
with A = lora_A (r x in) and B = lora_B (out x r), computed in float32 and stored in
W's dtype. Every other tensor and every non-weight file (config, tokenizer, chat
template, preprocessors) is copied unchanged. Needs only torch + safetensors, so
it does not depend on transformers knowing the model architecture.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import torch
from safetensors import safe_open
from safetensors.torch import save_file


def adapter_target(key: str) -> tuple[str, str] | None:
    """'base_model.model.X.lora_A.weight' -> ('X.weight', 'A')."""
    for ab in ("A", "B"):
        tag = f".lora_{ab}.weight"
        if key.endswith(tag):
            stem = key[: -len(tag)]
            if stem.startswith("base_model.model."):
                stem = stem[len("base_model.model."):]
            return stem + ".weight", ab
    return None


def main() -> None:
    base, adapter, out = (Path(p) for p in sys.argv[1:4])
    cfg = json.loads((adapter / "adapter_config.json").read_text())
    scale = cfg["lora_alpha"] / cfg["r"]
    if cfg.get("use_dora") or cfg.get("use_rslora"):
        sys.exit("DoRA / rsLoRA adapters are not handled by this script")

    pairs: dict[str, dict[str, torch.Tensor]] = {}
    with safe_open(adapter / "adapter_model.safetensors", "pt") as f:
        for k in f.keys():
            t = adapter_target(k)
            if t is None:
                sys.exit(f"unexpected adapter tensor: {k}")
            pairs.setdefault(t[0], {})[t[1]] = f.get_tensor(k)
    for name, ab in pairs.items():
        if set(ab) != {"A", "B"}:
            sys.exit(f"incomplete LoRA pair for {name}")

    index = json.loads((base / "model.safetensors.index.json").read_text())
    missing = sorted(set(pairs) - set(index["weight_map"]))
    if missing:
        sys.exit(f"{len(missing)} adapter targets not in base, e.g. {missing[:3]}")

    out.mkdir(parents=True, exist_ok=True)
    merged = 0
    for shard in sorted(set(index["weight_map"].values())):
        tensors = {}
        with safe_open(base / shard, "pt") as f:
            meta = f.metadata()
            for k in f.keys():
                w = f.get_tensor(k)
                if k in pairs:
                    a, b = pairs[k]["A"].float(), pairs[k]["B"].float()
                    assert b.shape[0] == w.shape[0] and a.shape[1] == w.shape[1], (k, w.shape, a.shape, b.shape)
                    w = (w.float() + scale * (b @ a)).to(w.dtype)
                    merged += 1
                tensors[k] = w.contiguous()
        save_file(tensors, out / shard, metadata=meta or {"format": "pt"})
        print(f"wrote {shard} ({len(tensors)} tensors)", flush=True)

    for p in base.iterdir():
        if p.is_file() and not p.name.endswith(".safetensors"):
            shutil.copyfile(p, out / p.name)
    # The adapter ships its own chat template and tokenizer files: use those.
    for name in ("chat_template.jinja", "tokenizer.json", "tokenizer_config.json"):
        if (adapter / name).is_file():
            shutil.copyfile(adapter / name, out / name)
    print(f"merged {merged}/{len(pairs)} LoRA pairs (scale {scale}) into {out}")
    if merged != len(pairs):
        sys.exit("not every adapter pair was merged")


if __name__ == "__main__":
    main()
