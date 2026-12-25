#!/usr/bin/env python3
"""Chat client for a running OpenAI-compatible server (mlx_lm.server); it never starts one.

Start the server first, in its own terminal:
  scripts/serve_tsumiki_mlx.sh 9b

Then chat:
  scripts/chat_mlx.py [MODEL] [--url URL] [--think] [--system "..." | --system-file F] [--max-tokens N]
  scripts/chat_mlx.py --list

MODEL (default 9b) is a variant name: 9b 9b-8bit 9b-4bit 27b 27b-8bit 27b-4bit base-9b
base-27b, resolved to its MLX directory; anything else is sent as the model id as-is.
One mlx_lm.server serves every built variant: it loads the one a request names.
URL defaults to http://127.0.0.1:${TSUMIKI_MLX_PORT:-8000}/v1.

Sampling follows Qwen's recommendations (non-thinking: temp 0.7, top_p 0.8, top_k 20,
presence_penalty 1.5; thinking: temp 0.6, top_p 0.95, top_k 20). Plain `mlx_lm.chat`
decodes greedily with no penalty and a 256-token cap, which makes Qwen3.5 loop.

Chat commands: /think (toggle reasoning), /reset (clear history),
/system (show the system prompt), /system TEXT (replace it and clear history), /quit.
Standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

SERVE = Path(__file__).resolve().parent / "serve_tsumiki_mlx.sh"
HOST = os.environ.get("TSUMIKI_MLX_HOST", "127.0.0.1")
PORT = os.environ.get("TSUMIKI_MLX_PORT", os.environ.get("TSUMIKI_9B_PORT", "8000"))
URL = f"http://{HOST}:{PORT}/v1"
VARIANTS = ["9b", "9b-8bit", "9b-4bit", "27b", "27b-8bit", "27b-4bit", "base-9b", "base-27b"]
TSUMIKI_SYSTEM = "You are TSUMIKI, an analog IC layout assistant for SKY130. Answer in English, concisely."
BASE_SYSTEM = "You are a helpful assistant. Answer in English, concisely."


# ---------------------------------------------------------------- server lookup

def model_dir(variant: str) -> tuple[str | None, str]:
    """Resolve a variant to its MLX directory via serve_tsumiki_mlx.sh (single source of truth)."""
    r = subprocess.run([str(SERVE), variant, "--print-model-dir"], capture_output=True, text=True)
    return (r.stdout.strip() or None) if r.returncode == 0 else None, r.stderr.strip()


def server_up(url: str) -> bool:
    try:
        with urllib.request.urlopen(f"{url}/models", timeout=3) as r:
            return r.status == 200
    except (urllib.error.URLError, OSError):
        return False


# ---------------------------------------------------------------- chat

def sampling(think: bool) -> dict:
    if think:
        return {"temperature": 0.6, "top_p": 0.95, "top_k": 20, "presence_penalty": 1.5}
    return {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "presence_penalty": 1.5}


def stream_chat(url: str, model: str, messages: list, think: bool, max_tokens: int) -> str:
    body = {"model": model, "messages": messages, "max_tokens": max_tokens, "stream": True,
            "chat_template_kwargs": {"enable_thinking": think}, **sampling(think)}
    req = urllib.request.Request(f"{url}/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    reply, dim = [], False
    with urllib.request.urlopen(req, timeout=600) as r:
        for raw in r:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            delta = (json.loads(data).get("choices") or [{}])[0].get("delta") or {}
            reasoning = delta.get("reasoning") or delta.get("reasoning_content")
            if reasoning:  # shown dimmed, never sent back as history
                if not dim:
                    sys.stdout.write("\033[2m")
                    dim = True
                sys.stdout.write(reasoning)
            text = delta.get("content")
            if text:
                if dim:
                    sys.stdout.write("\033[0m\n")
                    dim = False
                sys.stdout.write(text)
                reply.append(text)
            sys.stdout.flush()
    if dim:
        sys.stdout.write("\033[0m")
    print()
    return "".join(reply)


def chat_loop(url: str, model: str, system: str, think: bool, max_tokens: int) -> None:
    history = [{"role": "system", "content": system}]
    print(f"model: {model}\nthinking: {'on' if think else 'off'}   commands: /think /reset /system /quit")
    print(f"system: {system}\n")
    while True:
        try:
            user = input(">> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not user:
            continue
        if user in ("/quit", "/q", "/exit"):
            return
        if user == "/reset":
            history = history[:1]
            print("(history cleared)")
            continue
        if user == "/system":
            print(history[0]["content"])
            continue
        if user.startswith("/system "):
            history = [{"role": "system", "content": user[8:].strip()}]
            print("(system prompt replaced, history cleared)")
            continue
        if user == "/think":
            think = not think
            print(f"(thinking {'on' if think else 'off'})")
            continue
        history.append({"role": "user", "content": user})
        try:
            reply = stream_chat(url, model, history, think, max_tokens)
        except KeyboardInterrupt:
            print("\n(interrupted)")
            history.pop()
            continue
        except (urllib.error.URLError, OSError) as e:
            print(f"(request failed: {e})")
            history.pop()
            continue
        history.append({"role": "assistant", "content": reply})


# ---------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("model", nargs="?", default="9b",
                    help="variant name (9b, 9b-4bit, 27b-8bit, ...) or a model id/path")
    ap.add_argument("--url", default=URL, help=f"server base URL (default {URL})")
    ap.add_argument("--list", action="store_true", help="show which variants are built")
    ap.add_argument("--think", action="store_true", help="start with thinking mode on")
    sp = ap.add_mutually_exclusive_group()
    sp.add_argument("--system", default=None, help="system prompt")
    sp.add_argument("--system-file", type=Path, default=None, help="read the system prompt from a file")
    ap.add_argument("--max-tokens", type=int, default=8192)
    args = ap.parse_args()

    if args.list:
        for v in VARIANTS:
            d, _ = model_dir(v)
            print(f"  {v:9s} {d or f'(not built: scripts/build_tsumiki_mlx.sh {v})'}")
        return

    model = args.model
    if model in VARIANTS:
        model, err = model_dir(args.model)
        if not model:
            sys.exit(err or f"cannot resolve variant {args.model}")

    if args.system_file:
        args.system = args.system_file.read_text().strip()
    system = args.system or (BASE_SYSTEM if args.model.startswith("base-") else TSUMIKI_SYSTEM)

    url = args.url.rstrip("/")
    if not server_up(url):
        sys.exit(f"no server answering at {url}\nstart one first, e.g.:  scripts/serve_tsumiki_mlx.sh "
                 f"{args.model if args.model in VARIANTS else '9b'}")
    chat_loop(url, model, system, args.think, args.max_tokens)


if __name__ == "__main__":
    main()
