# Local and hosted models, side by side

How to run a model that lives on this Mac and a model behind an API on the same circuits,
at the same time if you want, and read one table that compares them.

Every command below is run from the root of this checkout. `ncc` is the nc-apps launcher;
the [README](../README.md) covers installing it.

- [How the pieces connect](#how-the-pieces-connect)
- [1. Name the models](#1-name-the-models)
- [2. Start the local model](#2-start-the-local-model)
- [3. Check that every model answers](#3-check-that-every-model-answers)
- [4. Compare, one model after another](#4-compare-one-model-after-another)
- [5. Compare, both running at once](#5-compare-both-running-at-once)
- [What is the same for both, and what is not](#what-is-the-same-for-both-and-what-is-not)
- [Reading the results](#reading-the-results)
- [Traps](#traps)

## How the pieces connect

The eval scripts run in the nc-apps container, because that is where Magic, Netgen and
ngspice are. A model never runs there. A local model is a server on the Mac, and a hosted
model is an API on the internet; the eval scripts call both over HTTP and treat the
answers the same way.

```mermaid
flowchart LR
    subgraph mac["This Mac"]
        toml["models.toml<br/>one table per model"]
        mlx["mlx_lm.server<br/>127.0.0.1:8000<br/>(local models, Apple GPU)"]
        subgraph box["nc-apps container, started by ncc"]
            evalpy["eval/eval_vllm.py<br/>one run per model"]
            modelspy["eval/models.py<br/>call_model()"]
            grade["verifier/grade_one.py<br/>Magic, Netgen, ngspice"]
            cmp["eval/compare_models.py<br/>COMPARISON.md"]
        end
    end
    hosted["Hosted API<br/>Anthropic, OpenAI,<br/>or a gateway"]

    toml --> modelspy
    evalpy --> modelspy
    modelspy -- "host.docker.internal:8000<br/>OpenAI chat format" --> mlx
    modelspy -- "HTTPS<br/>OpenAI or Anthropic format" --> hosted
    evalpy -- "program.py" --> grade
    grade -- "FEEDBACK.json" --> evalpy
    evalpy -- "EVAL_SUMMARY.json" --> cmp
```

`eval/models.py` is the only code that knows what kind of endpoint a model is. It takes
the request the eval script built, removes the fields a hosted API would reject, converts
it to the Anthropic format when the entry says so, and returns the answer in one shape.

## 1. Name the models

Models are named in `models.toml` at the root of the checkout. The file is git-ignored
because it can hold API keys. Start from the example:

```bash
cp models.example.toml models.toml
```

`scripts/setup.sh` does the same without an editor, and never changes an entry that is
already there:

```bash
scripts/setup.sh                    # what is ready, what is missing, and the next command
scripts/setup.sh models             # an entry for every built MLX model
scripts/setup.sh add claude --preset anthropic --model claude-opus-5-5
scripts/setup.sh add NAME --url URL --model ID --key-env NAME_API_KEY
```

Its presets are `anthropic`, `openai`, `openrouter`, `mlx`, `ollama` and `lmstudio`. It
also starts and stops the local server (`start`, `stop`), pings (`check --ping`) and
runs a first small comparison (`try`); the
[README](../README.md#set-up-with-one-script) walks through it.
The rest of this page describes the file it writes and the commands it calls.

Each `[models.NAME]` table is one model, and `NAME` is what you pass to `--model` and
`--models`. A local model and two hosted ones:

```toml
[models.tsumiki-9b-8bit]
api = "openai"
base_url = "http://127.0.0.1:8000/v1"
model = "/Volumes/xwz/experiments-llm/models/tsumiki-9b-mlx-8bit"
local = true
concurrency = 2
timeout = 1800

[models.claude]
api = "anthropic"
base_url = "https://api.anthropic.com"
model = "claude-opus-5-5"
api_key_env = "ANTHROPIC_API_KEY"
drop = ["temperature", "top_p"]     # current Claude models reject both
params = { max_tokens = 16000 }     # they always reason, and reasoning counts against this
concurrency = 8

[models.openai]
api = "openai"
base_url = "https://api.openai.com/v1"
model = "YOUR-OPENAI-MODEL-ID"
api_key_env = "OPENAI_API_KEY"
concurrency = 8
```

| field | meaning |
|---|---|
| `api` | `"openai"` for any server that answers `/v1/chat/completions` (mlx_lm.server, vLLM, OpenAI, most gateways); `"anthropic"` for `/v1/messages`. Default `"openai"`. |
| `base_url` | The API root, with or without `/v1`. Write `127.0.0.1` for a server on this Mac: inside the container it is rewritten to `host.docker.internal`. |
| `model` | The model id sent in each request. For mlx_lm.server it is the full path of the model's folder. |
| `api_key` | The key itself. |
| `api_key_env` | The name of an environment variable that holds the key. `ncc` passes every variable whose name ends in `_API_KEY` into the container. |
| `local` | `true` for a local Qwen-based server. It keeps the sampling fields such a server understands (`top_k`, `seed`, `chat_template_kwargs`) and lets `--thinking-mode` take effect. |
| `params` | Extra request fields, merged into every request. They win over what the eval sends, so `max_tokens` here replaces `--max-tokens`. |
| `drop` | Request fields to remove, for an API that rejects them, for example `["temperature", "top_p"]`. |
| `headers` | Extra HTTP headers, for a gateway that wants `Authorization: Bearer ...`. |
| `concurrency` | How many trials run in parallel for this model. |
| `timeout` | Seconds per request. Default 540. |

A different file can be named with `--models-file FILE` or `TSUMIKI_MODELS_FILE`.

## 2. Start the local model

The local model runs on the Mac with MLX, not in the container: a container on macOS
cannot use the Apple GPU. In its own terminal:

```bash
scripts/serve_tsumiki_mlx.sh 9b-8bit
```

It answers on `http://127.0.0.1:8000/v1` and runs until Ctrl-C. The variants are `9b`,
`9b-8bit`, `9b-4bit`, `27b`, `27b-8bit`, `27b-4bit`, `base-9b` and `base-27b`. A variant
has to be built once before it can be served:

```bash
scripts/build_tsumiki_mlx.sh 9b-8bit      # download, merge the LoRA, convert to MLX
scripts/build_tsumiki_mlx.sh --list       # the variants and their sizes
```

One server serves every built model. A request names the model by its folder path, and
the server loads that model, unloading the one it had.

## 3. Check that every model answers

```bash
export ANTHROPIC_API_KEY=...              # only for entries that use api_key_env
ncc -i tsumiki-models                     # list the entries in models.toml
ncc -i tsumiki-models --ping              # send each one a one-word request
ncc -i tsumiki-models --ping tsumiki-9b-8bit claude
```

A working entry ends with `-> 'ok'`. A failing one ends with `-> FAILED:` and the HTTP
error. Fix or comment out a failing entry before a comparison, or every trial of that
model is recorded as an infrastructure error.

## 4. Compare, one model after another

One command runs each model in turn on the same tasks, with the same seeds and the same
number of rounds, and writes the table:

```bash
ncc -i tsumiki-compare \
    --models tsumiki-9b-8bit,claude \
    --tasks-json benchmarks/easy_108.json \
    --out-dir runs/cmp_easy \
    --rounds 5 --seeds 4 \
    -- --thinking-mode repair_only
```

- Results go to `runs/cmp_easy/<model>/`, and the table to `runs/cmp_easy/COMPARISON.md`
  and `COMPARISON.json`.
- Arguments after `--` go to every eval run. `--functional-pex` there adds the
  post-layout electrical tests; see [WORKFLOWS.md](WORKFLOWS.md).
- `--limit 5` runs the first five tasks only, which is the way to try a setup.
- `--hier` uses the hierarchical harness, for the subsystem tasks.
- Without `--models`, every model in the file is run.
- Running the command again resumes: finished trials are kept.

`--tasks-json` can be a shipped benchmark file or a file built from your own circuits;
[EVALUATION.md](EVALUATION.md) covers building one.

## 5. Compare, both running at once

`tsumiki-compare` runs the models in sequence. To have the local and the hosted model
working at the same time, start one eval per model yourself, each into the folder
`tsumiki-compare` would have used, and build the table afterwards.

```mermaid
sequenceDiagram
    participant T1 as Terminal 1
    participant T2 as Terminal 2
    participant L as Local MLX server
    participant H as Hosted API
    participant R as runs/cmp_easy/

    par local model
        T1->>L: tsumiki-eval --model tsumiki-9b-8bit
        L-->>T1: programs
        T1->>R: tsumiki-9b-8bit/EVAL_SUMMARY.json
    and hosted model
        T2->>H: tsumiki-eval --model claude
        H-->>T2: programs
        T2->>R: claude/EVAL_SUMMARY.json
    end
    T1->>R: tsumiki-compare --report-only
    R-->>T1: COMPARISON.md
```

Terminal 1, the local model:

```bash
ncc -i tsumiki-eval --model tsumiki-9b-8bit \
    --tasks-json benchmarks/easy_108.json \
    --out-dir runs/cmp_easy/tsumiki-9b-8bit \
    --rounds 5 --seeds 4 --thinking-mode repair_only
```

Terminal 2, the hosted model:

```bash
ncc -i tsumiki-eval --model claude \
    --tasks-json benchmarks/easy_108.json \
    --out-dir runs/cmp_easy/claude \
    --rounds 5 --seeds 4
```

When both have finished, in either terminal:

```bash
ncc -i tsumiki-compare --report-only \
    --models tsumiki-9b-8bit,claude \
    --tasks-json benchmarks/easy_108.json \
    --out-dir runs/cmp_easy \
    --rounds 5 --seeds 4
```

`--report-only` runs nothing. It reads `EVAL_SUMMARY.json` from each
`runs/cmp_easy/<model>/` and writes the table. Three things have to match for the table
to mean anything:

1. The folder name under `--out-dir` is the model's name in `models.toml`.
2. `--tasks-json`, `--rounds` and `--seeds` are the same in every eval run.
3. The `--rounds` and `--seeds` given to `--report-only` are the ones the runs used. The
   report prints them in its header and does not check them against the runs.

A model that has no `EVAL_SUMMARY.json` yet appears in the table as "no results".

## What is the same for both, and what is not

| | local model (`local = true`) | hosted model |
|---|---|---|
| System prompt, API document, task text | identical | identical |
| Tasks, number of seeds, number of rounds | identical | identical |
| Verifier and its feedback | identical | identical |
| `temperature`, `max_tokens` | as given (`--temperature` 0.7, `--max-tokens` 4096) | as given, unless the entry's `drop` or `params` changes them. The Claude entry above does: no temperature is sent, and `max_tokens` is 16000 |
| `seed` | sent: each trial and round has a fixed seed | removed: a rerun does not repeat the same answers |
| `top_k`, `chat_template_kwargs` | sent | removed |
| `top_p` | 0.8, or 0.95 on a thinking round | sent to OpenAI-style APIs; removed for `api = "anthropic"` when `temperature` is also set |
| `--thinking-mode` | `off` (the default), `repair_only` or `all` | ignored |
| Parallel trials | 1 or 2 is what mlx_lm.server handles | 8 is typical |

"Seeds" for a hosted model therefore means independent attempts, not reproducible ones.
The pass@k and pass@1 figures are computed the same way for both.

A current Claude model also reasons on every round, at a depth the API chooses unless
the entry sets it, while a local model reasons only where `--thinking-mode` says. Say
which settings each side ran with when you quote a comparison.

## Reading the results

`COMPARISON.md` has one row per model:

| column | meaning |
|---|---|
| pass@k final % | share of tasks that at least one seed passed, repair rounds allowed |
| pass@1 final % | share of trials that passed, averaged per task, repair rounds allowed |
| pass@k round-1 %, pass@1 round-1 % | the same, counting the first answer only |
| strict pass@k % | DRC, LVS, device structure, constraints and area passed; density, the KLayout cross-check and the electrical tests are not counted |
| trials done | finished trials out of tasks times seeds |
| infra errors | trials that stopped because the model did not answer |
| minutes | wall time of that model's run |

A trial is one task with one seed. Its files are in
`<out-dir>/<model>/trials/<seed>/<task>/`: `STATE.json` for the whole trial, and per
round `program.py` (what the model wrote), `RAW.json` (the model's full reply),
`FEEDBACK.json` (what the verifier told it) and `grade/` (the GDS and every tool log).
`EVAL_SUMMARY.json` in the model's folder has the totals, the 95 % intervals and the
share of trials that passed each verifier stage.

## Traps

- **Two local models at once.** One mlx_lm.server holds one model in memory. Two evals
  that name different local models make it swap on every request. Run local models one
  after another (`tsumiki-compare` does), and run a hosted model beside them.
- **Local trials are slow.** A measured run on this Mac: three tasks, two seeds, three
  rounds took 39 minutes with `tsumiki-9b-8bit`. Keep `concurrency` at 1 or 2 and
  `timeout` at 1800 for local entries, or queued requests time out.
- **Grading uses the Mac's cores.** Each eval run grades up to eight layouts in parallel
  (`--grade-workers`). Two runs at once double that. Lower it if the machine struggles.
- **A dead endpoint looks like a bad model.** Trials that fail to reach the model are
  counted under "infra errors", not as failures, and a rerun tries them again. Check
  that column before reading the pass rates.
- **Claude entries need two extra lines.** The current Claude models (`claude-opus-5-5`,
  `claude-sonnet-5-5`, `claude-haiku-5-5`, `claude-fable-5-2`) answer HTTP 400 to the
  `temperature` and `top_p` values the eval sends, and they reason before answering,
  which uses up `max_tokens`. Without `drop = ["temperature", "top_p"]` and
  `params = { max_tokens = 16000 }` the ping fails and every trial is an infra error.
  `models.example.toml` and `scripts/setup.sh add --preset anthropic` both write them.
  This follows the API reference; no key is configured here, so it has not been run
  against the live API. To set how deeply the model reasons, add
  `output_config = { effort = "high" }` to `params` (`low` to `max`; Opus 5.5 defaults
  to `medium`).
- **Keys.** `models.toml` is git-ignored; keep it that way. With `api_key_env` the key
  stays in your shell and is not written to any file.
