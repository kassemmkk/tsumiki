"""Named model endpoints for the TSUMIKI eval scripts, read from a TOML file.

Each [models.NAME] table names one endpoint: a local mlx_lm.server / vLLM, an
OpenAI-compatible hosted API, or an Anthropic-style API (Claude directly or through
a gateway). The eval scripts take --model NAME and call it through call_model(), so
local and hosted models are run and compared the same way.

The file is --models-file, or the path in $TSUMIKI_MODELS_FILE, or models.toml in the
folder the command is run from, or models.toml next to the code (git-ignored, since it
may hold API keys). See models.example.toml, which is next to the code.

  python3 -m eval.models            # list the models in the file
  python3 -m eval.models --ping     # send each one a tiny request
  python3 -m eval.models --ping NAME [NAME ...]
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import sys
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODELS_FILE = REPO_ROOT / "models.toml"
ANTHROPIC_VERSION = "2023-06-01"

# Request fields only a local server (mlx_lm.server, vLLM) understands. They are
# dropped for hosted endpoints, which may reject them.
LOCAL_ONLY_FIELDS = ("top_k", "seed", "chat_template_kwargs", "continue_final_message", "add_generation_prompt")


@dataclass
class ModelSpec:
    name: str
    api: str  # "openai" or "anthropic"
    base_url: str
    model: str
    api_key: str = ""
    local: bool = False
    params: dict[str, Any] = field(default_factory=dict)
    drop: list[str] = field(default_factory=list)
    headers: dict[str, str] = field(default_factory=dict)
    concurrency: int | None = None
    timeout: int = 540

    def describe(self) -> dict[str, Any]:
        """The spec without secrets, for summaries and logs."""
        return {
            "name": self.name,
            "api": self.api,
            "base_url": self.base_url,
            "model": self.model,
            "local": self.local,
            "params": self.params,
            "drop": self.drop,
            "api_key_set": bool(self.api_key),
        }


def models_file_path(path: str | os.PathLike | None = None) -> Path:
    if path:
        return Path(path)
    env = os.environ.get("TSUMIKI_MODELS_FILE")
    if env:
        return Path(env)
    # The folder the command is run from comes first: the code may be a read-only
    # copy (the one in the nc-apps image), and the models are the user's, not the code's.
    here = Path.cwd() / "models.toml"
    return here if here.is_file() else DEFAULT_MODELS_FILE


def _in_container() -> bool:
    return Path("/.dockerenv").exists() or os.environ.get("TSUMIKI_IN_CONTAINER") == "1"


def _container_url(url: str) -> str:
    """Inside Docker, 127.0.0.1/localhost is the container; the Mac is host.docker.internal."""
    if not _in_container():
        return url
    parts = urllib.parse.urlsplit(url)
    if parts.hostname in ("127.0.0.1", "localhost", "0.0.0.0"):
        netloc = "host.docker.internal" + (f":{parts.port}" if parts.port else "")
        return urllib.parse.urlunsplit(parts._replace(netloc=netloc))
    return url


def _spec_from_table(name: str, t: dict[str, Any]) -> ModelSpec:
    api = str(t.get("api", "openai")).lower()
    if api not in ("openai", "anthropic"):
        raise ValueError(f"model {name!r}: api must be 'openai' or 'anthropic', not {api!r}")
    if "base_url" not in t or "model" not in t:
        raise ValueError(f"model {name!r}: base_url and model are required")
    key = str(t.get("api_key", ""))
    if not key and t.get("api_key_env"):
        key = os.environ.get(str(t["api_key_env"]), "")
    return ModelSpec(
        name=name,
        api=api,
        base_url=_container_url(str(t["base_url"])),
        model=str(t["model"]),
        api_key=key,
        local=bool(t.get("local", False)),
        params=dict(t.get("params", {})),
        drop=[str(x) for x in t.get("drop", [])],
        headers={str(k): str(v) for k, v in dict(t.get("headers", {})).items()},
        concurrency=int(t["concurrency"]) if "concurrency" in t else None,
        timeout=int(t.get("timeout", 540)),
    )


def load_models(path: str | os.PathLike | None = None) -> dict[str, ModelSpec]:
    p = models_file_path(path)
    if not p.exists():
        raise FileNotFoundError(
            f"models file not found: {p}. Copy {REPO_ROOT / 'models.example.toml'} to models.toml "
            "in the folder you run from, or name one with --models-file or $TSUMIKI_MODELS_FILE"
        )
    with p.open("rb") as fh:
        doc = tomllib.load(fh)
    tables = doc.get("models", {})
    if not isinstance(tables, dict) or not tables:
        raise ValueError(f"{p}: no [models.NAME] tables")
    return {name: _spec_from_table(name, t) for name, t in tables.items()}


def get_model(name: str, path: str | os.PathLike | None = None) -> ModelSpec:
    models = load_models(path)
    if name not in models:
        raise KeyError(f"model {name!r} is not in {models_file_path(path)}; have: {', '.join(models)}")
    return models[name]


def adhoc_spec(base_url: str, model: str, api_key: str = "") -> ModelSpec:
    """The old --base-url/--model-name/--api-key flags: a local OpenAI-style server."""
    return ModelSpec(name=model, api="openai", base_url=base_url, model=model, api_key=api_key, local=True)


def resolve_cli_model(args: argparse.Namespace) -> ModelSpec:
    """--model NAME (from the models file) or the legacy --base-url/--model-name flags."""
    if getattr(args, "model", None):
        return get_model(args.model, getattr(args, "models_file", None))
    if not getattr(args, "model_name", None):
        raise SystemExit("give --model NAME (from the models file) or --model-name with --base-url")
    return adhoc_spec(args.base_url, args.model_name, args.api_key)


def _endpoint(base_url: str, tail: str) -> str:
    """base_url with or without a trailing /v1, like the OpenAI and Anthropic SDKs."""
    b = base_url.rstrip("/")
    return b + tail if b.endswith("/v1") else b + "/v1" + tail


def _post(url: str, body: dict, headers: dict[str, str], timeout: int) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode(),
        headers={"Content-Type": "application/json", **headers},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:800]
        raise RuntimeError(f"HTTP {e.code} from {url}: {detail}") from None


def _prepare(spec: ModelSpec, payload: dict) -> dict:
    body = copy.deepcopy(payload)
    body["model"] = spec.model
    if not spec.local:
        for k in LOCAL_ONLY_FIELDS:
            body.pop(k, None)
    body.update(copy.deepcopy(spec.params))
    for k in spec.drop:
        body.pop(k, None)
    return body


def _call_openai(spec: ModelSpec, payload: dict) -> dict:
    headers = dict(spec.headers)
    if spec.api_key:
        headers.setdefault("Authorization", f"Bearer {spec.api_key}")
    return _post(_endpoint(spec.base_url, "/chat/completions"), _prepare(spec, payload), headers, spec.timeout)


def _call_anthropic(spec: ModelSpec, payload: dict) -> dict:
    body = _prepare(spec, payload)
    system = "\n\n".join(m["content"] for m in body.get("messages", []) if m.get("role") == "system")
    msgs = [{"role": m["role"], "content": m["content"]} for m in body.pop("messages", []) if m.get("role") != "system"]
    for k in ("stream", "top_k", "seed", "chat_template_kwargs", "continue_final_message", "add_generation_prompt"):
        if k not in spec.params:
            body.pop(k, None)
    if "top_p" in body and "temperature" in body and "top_p" not in spec.params:
        body.pop("top_p")  # newer Claude models accept only one of the two
    body["messages"] = msgs
    if system:
        body["system"] = system
    body.setdefault("max_tokens", 4096)
    headers = {"anthropic-version": ANTHROPIC_VERSION, **spec.headers}
    if spec.api_key and "Authorization" not in headers:
        headers.setdefault("x-api-key", spec.api_key)
    raw = _post(_endpoint(spec.base_url, "/messages"), body, headers, spec.timeout)
    text = "".join(b.get("text", "") for b in raw.get("content", []) if b.get("type") == "text")
    usage = raw.get("usage") or {}
    return {
        "choices": [{"message": {"role": "assistant", "content": text}, "finish_reason": raw.get("stop_reason")}],
        "usage": {
            "prompt_tokens": usage.get("input_tokens"),
            "completion_tokens": usage.get("output_tokens"),
        },
        "model": raw.get("model", spec.model),
        "anthropic_raw": raw,
    }


def call_model(spec: ModelSpec, payload: dict) -> dict:
    """Send an OpenAI-style chat payload to spec; return an OpenAI-style response."""
    if spec.api == "anthropic":
        return _call_anthropic(spec, payload)
    return _call_openai(spec, payload)


def ping(spec: ModelSpec) -> str:
    # Qwen thinks by default and would spend the few tokens on reasoning; switch it off.
    resp = call_model(
        spec,
        {
            "messages": [{"role": "user", "content": "Reply with the single word: ok"}],
            "max_tokens": 16,
            "temperature": 0.0,
            "chat_template_kwargs": {"enable_thinking": False},
        },
    )
    return (resp.get("choices", [{}])[0].get("message", {}).get("content") or "").strip()


def main() -> None:
    ap = argparse.ArgumentParser(description="List or ping the models in the TSUMIKI models file.")
    ap.add_argument("names", nargs="*", help="Models to ping (default: all).")
    ap.add_argument("--models-file", default=None)
    ap.add_argument("--ping", action="store_true", help="Send each model a tiny request.")
    args = ap.parse_args()

    models = load_models(args.models_file)
    print(f"models file: {models_file_path(args.models_file)}")
    names = args.names or list(models)
    rc = 0
    for n in names:
        if n not in models:
            print(f"  {n:<20} not in the file")
            rc = 1
            continue
        s = models[n]
        line = f"  {n:<20} {s.api:<9} {s.model}  @ {s.base_url}" + ("" if s.api_key or s.local else "  (no API key)")
        if args.ping:
            try:
                line += f"  -> {ping(s)!r}"
            except Exception as e:  # report and carry on
                line += f"  -> FAILED: {e}"
                rc = 1
        print(line, flush=True)
    sys.exit(rc)


if __name__ == "__main__":
    main()
