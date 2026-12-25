# TSUMIKI

**Analogue Circuit Layout Synthesis with Local Open-Weight Language Models Behind Foundry Firewalls**

[![Project Page](https://img.shields.io/badge/Project_Page-keio--csg.github.io%2Ftsumiki-0f766e.svg)](https://keio-csg.github.io/tsumiki/)
[![arXiv](https://img.shields.io/badge/arXiv-2612.03056-b31b1b.svg)](https://arxiv.org/abs/2612.03056)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![PDK](https://img.shields.io/badge/PDK-Open_SKY130A-green.svg)](https://github.com/google/skywater-pdk)
[![API](https://img.shields.io/badge/TSUMIKI_API-v1.0-orange.svg)](tsumiki/docs/API_DOC.md)
[![Hugging Face](https://img.shields.io/badge/Hugging_Face-TSUMIKI_Weights-yellow.svg)](https://huggingface.co/keio-csg/tsumiki-27b-lora)

> **Project Page:** https://keio-csg.github.io/tsumiki/ · **Preprint (arXiv):** https://arxiv.org/abs/2612.03056 · **Release:** `v3.0`

TSUMIKI (Japanese for *wooden building blocks*) is an open-source platform for **automated analogue and mixed-signal IC layout synthesis** with compact local open-weight language models. Rather than emitting fragile raw GDSII polygons or hiding layout decisions inside opaque circuit-specific generators, TSUMIKI decouples **schematic-bound floorplan intent** from foundry mask geometry: a local model writes concise Python specifying device grouping, symmetry, common-centroid interleaving, guard rings, power distribution and differential shielding, while a deterministic compiler instantiates unmodified foundry PCells and routes Manhattan interconnects inside an unprivileged Bubblewrap (`bwrap`) sandbox. An **independent mask-only verifier** grades solely the flat GDSII binary on disk using native Magic DRC, Netgen LVS, geometric constraints, active-area density (`ρ`), and zero-threshold native Magic R+C extraction followed by `ngspice` post-layout simulation.

---

## Headline Results (`v3.0`)

### 1. Open SKY130 Benchmark (`Leaf-164`, `Subsystem-16`, and `Blind-Elec-26`)

All models receive the identical unified API prompt, API documentation, task JSON, and **4-run × ≤5-round** budget under the unified flat mask-only verifier (`ρ >= 0.10` for leaf blocks, `ρ >= 0.09` for hierarchical subsystems):

| Model | Deployment | Easy (108)<br>best-of-4 | Medium (36)<br>best-of-4 | Electrical (20)<br>RC-PEX Bo4 | Leaf-164<br>Single-Run | Leaf-164<br>best-of-4 | Calls /<br>Solved | Subsystem-16<br>Hier. Bo4 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Base-27B` (reasoning off) | Local (Qwen3.8-27B) | 28/108 (25.9%) | 11/36 (30.6%) | 5/20 (25.0%) | 10.4% | 44/164 (26.8%) | 71.2 | 0/16 (0.0%) |
| `Base-27B` (reasoning on) | Local (Qwen3.8-27B) | 60/108 (55.6%) | 20/36 (55.6%) | 12/20 (60.0%) | 27.4% | 92/164 (56.1%) | 32.1 | 0/16 (0.0%) |
| `claude-haiku-5-5` | Cloud API | 75/108 (69.4%) | 25/36 (69.4%) | 14/20 (70.0%) | 52.9% | 114/164 (69.5%) | 19.4 | 3/16 (18.8%) |
| `claude-sonnet-5-5` | Cloud API | 102/108 (94.4%) | 31/36 (86.1%) | **19/20 (95.0%)** | 77.7% | 152/164 (92.7%) | 12.4 | 7/16 (43.8%) |
| `gpt-6.1-terra` | Cloud API | 101/108 (93.5%) | 34/36 (94.4%) | **19/20 (95.0%)** | 79.1% | 154/164 (93.9%) | 12.5 | 10/16 (62.5%) |
| `gpt-6.1-sol` | Cloud API | **103/108 (95.4%)** | **35/36 (97.2%)** | **19/20 (95.0%)** | **88.9%** | **157/164 (95.7%)** | **9.4** | **15/16 (93.8%)** |
| **TSUMIKI-9B** (local) | Local (1 GPU) | 87/108 (80.6%) | 31/36 (86.1%) | 16/20 (80.0%) | 58.1% | 134/164 (81.7%) | 16.3 | 6/16 (37.5%) |
| **TSUMIKI-27B (local)** | **Local (1–2 GPUs)** | 100/108 (92.6%) | 34/36 (94.4%) | 18/20 (90.0%) | 69.1% | **152/164 (92.7%)** | 13.4 | **12/16 (75.0%)** |

- **Strictly blind post-layout electrical signoff (`Blind-Elec-26`, 26 SHA-256-frozen topologies):** Local **TSUMIKI-27B** reaches **22/26 (84.6%)** full RC-PEX signoff (`24/26` strict physical, `63.5%` single-run, `7.27` calls/solved) and single-GPU **TSUMIKI-9B** reaches **21/26 (80.8%)**, ahead of `Base-27B` (**16/26 [61.5%]**, `20.25` calls/solved) and budget-matched simulated annealing over the identical L3 compiler (**19/26 [73.1%]**, `11.79` calls/solved).
- **Non-LLM baselines on the identical L3 compiler:** Greedy row placement (`32.9%`), random legal sampling (`42.7%`), and budget-matched simulated annealing (`N=20`: `72.0%` on Leaf-164, `1/16` on Subsystem-16) all trail learned intent policies markedly.
- **Hierarchical subsystem scaling:** Flat synthesis collapses at 58–110 devices (`4/16` for `gpt-6.1-sol`, `0/16` for all other models), whereas constraint-preserving hierarchical composition restores **12/16 (75.0%)** for local TSUMIKI-27B (`2/6` on `Confirmation-6`).

### 2. Behind-the-Firewall Commercial & Restricted Process Transfer (0 Bytes to Cloud)

Holding the intent API fixed and swapping only the local compiler backend transfers the open-130-nm policy strictly on-premise under native Siemens Calibre DRC, LVS, xRC and Synopsys PrimeSim HSPICE:

- **16-nm FinFET (`Transfer-32`, restricted academic PDK):** Warm-starting on-premise self-play from SKY130 weights reaches **23/32 (71.9%)** Calibre signoff (`1,200` budget) vs. **9/32 (28.1%)** cold-start (**2.56×** higher signoff, exact McNemar *p* = 0.00052).
- **65-nm Planar CMOS (`Transfer-32` & `Expert-25`, commercial foundry PDK):** Local adaptation reaches **29/32 (90.6%)** on Transfer-32 (vs. **25/32 [78.1%]** cold-start) and **6/7 (85.7%)** on strictly unseen unmodified 1:1 human-tapeout schematics (`23/25` Feasibility-RL+CG, `22/25` Area-RL+CG; `1.00×` median xRC `C_tot` across all 25 blocks; `120/120` 5-corner HSPICE PVT passes; `4,800/4,800` Monte Carlo runs converged).
- **Layout-Dependent Device Physics (WPE Discovery):** On a 65-nm current-steering DAC that passed Calibre DRC, LVS and capacitance checks (`1.06×` expert), fragmented per-device well islands caused simulated bias current to surge `+323.8%` via well-proximity effects (`+345.7%` WPE vs. `-11.8%` LOD stress and `+0.31%` RC); merging the islands into a unified well sheet with 1–2 µm pullback eliminated the WPE runaway (`676.0 → 140.7 µA`) and recovered output impedance `26.5×` at `ΔC_tot = 0.00 fF`.

*(Commercial PDK backends, rule decks, fine-tuned commercial adapters, and layouts remain strictly on-premise and are never distributed.)*

---

## Architecture: Three Pillars

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontFamily": "ui-sans-serif, system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif", "fontSize": "17px", "primaryColor": "#EAF2FF", "primaryBorderColor": "#A9C4F5", "primaryTextColor": "#1F2A44", "lineColor": "#8A94A6", "clusterBkg": "#F7F9FC", "clusterBorder": "#D8E0EC", "titleColor": "#1F2A44", "edgeLabelBackground": "#FFFFFF"}, "flowchart": {"curve": "basis", "nodeSpacing": 34, "rankSpacing": 46, "padding": 16, "wrappingWidth": 560}}}%%
flowchart TB
    P1("`**1 · TSUMIKI API v1.0** · tsumiki/
    Intent-level, schematic-bound task binding (no W/L/net re-typing)
    Device placement, shared-diffusion rows, guard rings, align_block
    Power rings/buses, diff_pair, shield_net + fail-closed bwrap sandbox`")
    P2("`**2 · Mask-Only Independent Verifier** · verifier/
    Native Magic DRC + Netgen LVS + exact unmerged W/L/nf/m structure
    Symmetry, common-centroid matching, guard-ring, area and density (rho)
    Zero-threshold Magic R+C extraction + ngspice post-layout testbenches`")
    P3("`**3 · 253-Task Open SKY130 Benchmark and Eval Harnesses** · benchmarks/, eval/
    Leaf-164 (108+36+20) · Constrained-9 · Subsystem-16 · Confirmation-6
    Blind-Elec-26 (SHA-256 frozen) · Stress-32 (Macro-20 + Hard-12 PEX)`")
    P1 -->|"output.gds (flat GDSII only)"| P2
    P2 -->|"Structured JSON feedback (multi-round)"| P3
    classDef blue fill:#EAF2FF,stroke:#A9C4F5,color:#1F2A44,stroke-width:1.5px
    classDef green fill:#E6F6EE,stroke:#9AD3B4,color:#173B2A,stroke-width:1.5px
    classDef amber fill:#FFF3DC,stroke:#F0C879,color:#4A3312,stroke-width:1.5px
    classDef rose fill:#FDEBF0,stroke:#F0AFC0,color:#4A1F2B,stroke-width:1.5px
    classDef grey fill:#F1F3F7,stroke:#C9D1DD,color:#2B3240,stroke-width:1.5px
    classDef violet fill:#F0EBFF,stroke:#BFAEF2,color:#2C2350,stroke-width:1.5px
    class P1 blue
    class P2 green
    class P3 amber
```

---

## How the Workspace Fits Together

The blocks of this repository, what calls what, and the two things outside it: the model endpoints and the EDA tools.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontFamily": "ui-sans-serif, system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif", "fontSize": "17px", "primaryColor": "#EAF2FF", "primaryBorderColor": "#A9C4F5", "primaryTextColor": "#1F2A44", "lineColor": "#8A94A6", "clusterBkg": "#F7F9FC", "clusterBorder": "#D8E0EC", "titleColor": "#1F2A44", "edgeLabelBackground": "#FFFFFF"}, "flowchart": {"curve": "basis", "nodeSpacing": 34, "rankSpacing": 46, "padding": 16, "wrappingWidth": 560}}}%%
flowchart TB
    T(["Task files<br/>benchmarks/ · suites/"])
    M(["models.toml<br/>named endpoints"])
    H("<b>Eval harness</b><br/>eval/")
    E("<b>Model endpoints</b><br/>MLX server on the Mac · hosted APIs")
    C("<b>Compiler in a sandbox</b><br/>tsumiki/")
    V("<b>Mask-only verifier</b><br/>verifier/")
    X(["Magic · Netgen · ngspice · KLayout<br/>SKY130A PDK"])
    R(["runs/<br/>summaries and tables"])
    T -->|"task + prompt"| H
    M -->|"--model NAME"| H
    H <-->|"chat request, program back"| E
    H -->|"program.py"| C
    C -->|"output.gds"| V
    V -->|"FEEDBACK.json"| H
    V --> X
    H --> R
    classDef blue fill:#EAF2FF,stroke:#A9C4F5,color:#1F2A44,stroke-width:1.5px
    classDef green fill:#E6F6EE,stroke:#9AD3B4,color:#173B2A,stroke-width:1.5px
    classDef amber fill:#FFF3DC,stroke:#F0C879,color:#4A3312,stroke-width:1.5px
    classDef rose fill:#FDEBF0,stroke:#F0AFC0,color:#4A1F2B,stroke-width:1.5px
    classDef grey fill:#F1F3F7,stroke:#C9D1DD,color:#2B3240,stroke-width:1.5px
    classDef violet fill:#F0EBFF,stroke:#BFAEF2,color:#2C2350,stroke-width:1.5px
    class T,M,R amber
    class H blue
    class E violet
    class C green
    class V rose
    class X grey
```

One level down: the modules inside each block, and the call that crosses each boundary.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontFamily": "ui-sans-serif, system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif", "fontSize": "17px", "primaryColor": "#EAF2FF", "primaryBorderColor": "#A9C4F5", "primaryTextColor": "#1F2A44", "lineColor": "#8A94A6", "clusterBkg": "#F7F9FC", "clusterBorder": "#D8E0EC", "titleColor": "#1F2A44", "edgeLabelBackground": "#FFFFFF"}, "flowchart": {"curve": "basis", "nodeSpacing": 34, "rankSpacing": 46, "padding": 16, "wrappingWidth": 560}}}%%
flowchart TB
    subgraph EVAL["eval/ · harnesses"]
        direction TB
        e1("compare_models.py"):::blue
        e2("eval_vllm.py"):::blue
        e3("eval_hier_vllm.py"):::blue
        e4("eval_non_llm.py"):::blue
        e5("models.py · prompts.py"):::blue
        e6("suite.py"):::blue
        e1 ~~~ e4
        e2 ~~~ e5
        e3 ~~~ e6
    end
    subgraph VER["verifier/ · mask-only grader"]
        direction TB
        v1("grade_one.py"):::rose
        v2("pipeline.py"):::rose
        v3("verify.py"):::rose
        v4("alw.py · density.py"):::rose
        v5("resistance.py · electrical.py"):::rose
        v6("klayout_crosscheck.py"):::rose
        v1 ~~~ v4
        v2 ~~~ v5
        v3 ~~~ v6
    end
    subgraph CORE["tsumiki/ · layout API and compiler"]
        direction TB
        c1("api/sandbox_v2.py"):::green
        c2("api/layout_api_v2.py"):::green
        c3("api/task_binding.py"):::green
        c4("backends/sky130_backend.py"):::green
        c5("experimental/hier"):::green
        c1 ~~~ c4
        c2 ~~~ c5
    end
    TOOLS(["Magic · Netgen · ngspice · KLayout · SKY130A PDK"]):::grey
    EVAL -->|"grade_one · program.py + task in, FEEDBACK.json out"| VER
    VER -->|"run_v2 · program in, output.gds out"| CORE
    CORE -->|"PDK PCells"| TOOLS
    VER -->|"DRC · LVS · extraction · simulation"| TOOLS
    classDef blue fill:#EAF2FF,stroke:#A9C4F5,color:#1F2A44,stroke-width:1.5px
    classDef green fill:#E6F6EE,stroke:#9AD3B4,color:#173B2A,stroke-width:1.5px
    classDef amber fill:#FFF3DC,stroke:#F0C879,color:#4A3312,stroke-width:1.5px
    classDef rose fill:#FDEBF0,stroke:#F0AFC0,color:#4A1F2B,stroke-width:1.5px
    classDef grey fill:#F1F3F7,stroke:#C9D1DD,color:#2B3240,stroke-width:1.5px
    classDef violet fill:#F0EBFF,stroke:#BFAEF2,color:#2C2350,stroke-width:1.5px
```

The interfaces between the blocks:

| Interface | Where | Form |
| :--- | :--- | :--- |
| **Layout API** | [`tsumiki/api/layout_api_v2.py`](tsumiki/api/layout_api_v2.py), documented in [`tsumiki/docs/API_DOC.md`](tsumiki/docs/API_DOC.md) | The model writes `def build(c)`. `c` is a `LayoutV2` already bound to the task's devices and nets: `c.row`, `c.place`, `c.shared_guard`, `c.power_ring`, `c.diff_pair`, `c.external_pin`, ... |
| **Sandbox** | [`tsumiki/api/sandbox_v2.py`](tsumiki/api/sandbox_v2.py) | `run_v2(program, task, work, level="L1", static=True)` runs the program under `bwrap` and returns `{exec, error, ...}`; the layout is `work/output.gds`. With no working `bwrap` it refuses to run. |
| **Grader** | [`verifier/grade_one.py`](verifier/grade_one.py) | `grade_program(program, task, out_dir, functional_required=, manifest_path=, package_dir=)`, or `python -m verifier.grade_one GRADE_REQ.json`. Writes `GRADE_RESULT.json` with `stages`, `feedback` and `telemetry`. |
| **Mask-only verifier** | [`verifier/pipeline.py`](verifier/pipeline.py) | `grade(gds, task, work, manifest=, package=)`. It reads the GDS file and the task, never the program. |
| **Model call** | [`eval/models.py`](eval/models.py) | `call_model(spec, payload)` takes an OpenAI-style chat request and returns an OpenAI-style response, for `api = "openai"` (`POST {base_url}/chat/completions`) and for `api = "anthropic"` (`POST {base_url}/messages`). |
| **Task file** | `benchmarks/*.json`, files built from [`suites/`](suites/) | `{"tasks": [{task_id, family, tier, task, messages}]}`; `task` holds `subckt`, `ports`, `devices`, `netlist`, `constraints`, `area_bound_um2`. Schema in [`benchmarks/README.md`](benchmarks/README.md). |
| **GUI HTTP API** | [`gui/server.py`](gui/server.py) | `/api/tasks`, `/api/task/ID`, `/api/parse_spice`, `/api/run`, `/api/grade`, `/api/llm`, `/api/llm/autorepair`, `/api/edit/*`, `/api/download_gds/ID`. The GUI has its own model client ([`gui/llm_engine.py`](gui/llm_engine.py), `TSUMIKI_9B_BASE_URL` and the like) and does not read `models.toml`. |
| **Launcher** | `ncc -i tsumiki-*`, [`scripts/nc_tsumiki.sh`](scripts/nc_tsumiki.sh) | One container per command, with this checkout mounted at its own path. Commands are listed under [Quickstart](#quickstart). |

### What the Workspace Needs to Run

Nothing from the EDA side is installed on the Mac. The tools, the PDK and TSUMIKI's Python environment are in the nc-apps image; the models are the one part that runs outside it.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontFamily": "ui-sans-serif, system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif", "fontSize": "17px", "primaryColor": "#EAF2FF", "primaryBorderColor": "#A9C4F5", "primaryTextColor": "#1F2A44", "lineColor": "#8A94A6", "clusterBkg": "#F7F9FC", "clusterBorder": "#D8E0EC", "titleColor": "#1F2A44", "edgeLabelBackground": "#FFFFFF"}, "flowchart": {"curve": "basis", "nodeSpacing": 34, "rankSpacing": 46, "padding": 16, "wrappingWidth": 560}}}%%
flowchart TB
    subgraph MAC["Apple-silicon Mac"]
        direction TB
        REPO("<b>This checkout</b><br/>code · benchmarks/ · suites/<br/>models.toml · runs/"):::blue
        NCC("<b>ncc + Docker</b><br/>the nc-apps launcher"):::blue
        KEYS("<b>API keys</b><br/>variables ending<br/>in _API_KEY"):::blue
    end
    subgraph CT["nc-apps container · one per ncc -i tsumiki-* command"]
        direction TB
        PY("<b>TSUMIKI Python</b><br/>/nc/apps/tsumiki"):::green
        TOOLS("<b>EDA tools</b><br/>Magic · Netgen · ngspice<br/>KLayout · bubblewrap"):::green
        PDK[("<b>SKY130A PDK</b><br/>/nc/pdks")]:::green
    end
    subgraph LOCAL["Local models · on the Mac, outside the container"]
        direction TB
        SRV("<b>mlx_lm.server</b><br/>127.0.0.1:8000"):::violet
        MDIR[("<b>MLX model folders</b><br/>built once from<br/>Hugging Face")]:::violet
    end
    HOSTED("<b>Hosted model API</b><br/>over HTTPS"):::amber
    MAC -->|"checkout mounted · keys passed in"| CT
    CT -->|"host.docker.internal:8000"| LOCAL
    CT -->|"hosted models only"| HOSTED
    classDef blue fill:#EAF2FF,stroke:#A9C4F5,color:#1F2A44,stroke-width:1.5px
    classDef green fill:#E6F6EE,stroke:#9AD3B4,color:#173B2A,stroke-width:1.5px
    classDef amber fill:#FFF3DC,stroke:#F0C879,color:#4A3312,stroke-width:1.5px
    classDef rose fill:#FDEBF0,stroke:#F0AFC0,color:#4A1F2B,stroke-width:1.5px
    classDef grey fill:#F1F3F7,stroke:#C9D1DD,color:#2B3240,stroke-width:1.5px
    classDef violet fill:#F0EBFF,stroke:#BFAEF2,color:#2C2350,stroke-width:1.5px
```

| Needed | For | Check |
| :--- | :--- | :--- |
| Docker, running | every `ncc -i` command is a container | `docker info` |
| `ncc` on `PATH` (nc-apps' `./install.sh`, or `NC_REPO` set to its checkout) | names the image, mounts the PDK and this checkout, gives the sandbox the container settings it needs | `ncc image` |
| The nc-apps image and its SKY130 PDK image, present locally | Magic, Netgen, ngspice, KLayout, bubblewrap, the PDK, TSUMIKI's Python | `ncc -i tsumiki-example --example ota_5t_diff --out-dir runs/ota_5t` |
| `mlx_lm` (`brew install mlx-lm`) | serving local models | `command -v mlx_lm.server` |
| `hf` and `uv` | building a local model, once | `command -v hf uv` |
| Built MLX model folders: about 17 GB (9B bf16), 10 GB (9B 8-bit), 5 GB (9B 4-bit), 29 GB (27B 8-bit) | what the server loads | `scripts/serve_tsumiki_mlx.sh 9b-8bit --print-model-dir` |
| `models.toml` in the checkout (git-ignored) | names every endpoint, local and hosted | `ncc -i tsumiki-models` |
| An API key in the shell that runs `ncc` | hosted models only | `ncc -i tsumiki-models --ping NAME` |

`scripts/setup.sh` runs every check in this table and prints the fix for whatever is missing ([Quickstart](#set-up-with-one-script)).

To look at a layout: a passing round keeps its `output.gds` under `runs/`. Open it in the editor with a GDS viewer extension, or with `klayout` on the image's desktop (`ncc desktop vnc`; `.vscode/settings.json` holds the Remote VNC settings that show that desktop in an editor tab).

### The Workflow Under Test

One trial is one task with one seed. The model gets the task, answers with a layout program, and gets the verifier's findings back until the layout passes or the rounds run out. [`docs/WORKFLOWS.md`](docs/WORKFLOWS.md) covers each workflow the harnesses run; this is the main one, [`eval/eval_vllm.py`](eval/eval_vllm.py).

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontFamily": "ui-sans-serif, system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif", "fontSize": "17px", "actorBkg": "#EAF2FF", "actorBorder": "#A9C4F5", "actorTextColor": "#1F2A44", "actorLineColor": "#B8C2D3", "signalColor": "#5B6678", "signalTextColor": "#1F2A44", "labelBoxBkgColor": "#F0EBFF", "labelBoxBorderColor": "#BFAEF2", "labelTextColor": "#2C2350", "loopTextColor": "#2C2350", "noteBkgColor": "#FFF3DC", "noteBorderColor": "#F0C879", "noteTextColor": "#4A3312", "activationBkgColor": "#E6F6EE", "activationBorderColor": "#9AD3B4"}, "sequence": {"mirrorActors": false, "actorMargin": 36, "width": 170, "height": 58, "boxMargin": 10, "messageMargin": 42, "noteMargin": 12, "wrap": false, "rightAngles": false}}}%%
sequenceDiagram
    autonumber
    participant H as Harness<br/>eval_vllm.py
    participant M as Model<br/>local or hosted
    participant C as Compiler<br/>in the sandbox
    participant V as Verifier<br/>mask-only
    rect rgb(247, 249, 252)
    Note over H,M: one trial = one task and one seed
    H->>M: rules + API doc + the task
    loop up to 5 rounds
        M-->>H: program: def build(c)
        H->>C: program.py + task
        C->>V: output.gds
        V-->>H: gates + FEEDBACK.json
        alt every gate passed
            Note over H: stop, record the round
        else a gate failed
            H->>M: last program + feedback
        end
    end
    Note over H,V: after all trials: EVAL_SUMMARY.json
    end
```

What "passes" means, gate by gate, in the order they are decided:

| Gate | Passes when | Decided in |
| :--- | :--- | :--- |
| `exec` | the program clears the static check and builds a GDS inside the sandbox | `tsumiki/api/sandbox_v2.py` |
| `DRC` | Magic reports no violation, and the added rule checks agree | `verifier/verify.py`, `verifier/drc_coverage.py` |
| `LVS` | Netgen matches the extracted layout to the task netlist | `verifier/verify.py` |
| `structure` | every device has the task's exact W, L, finger and copy count, unmerged | `verifier/verify.py` |
| `constraints` | symmetry, matching, guard rings and net widths of the task hold | `verifier/verify.py` |
| `area` | the bounding box is within `area_bound_um2` | `verifier/verify.py` |
| `ALW_eligibility` | active-area density `rho >= 0.10` and aspect ratio `<= 4` | `verifier/alw.py` |
| `KLayout` | an independent KLayout DRC run agrees (run only when the gates above pass) | `verifier/klayout_crosscheck.py` |
| `PEX` | with `--functional-pex`: the ngspice testbenches pass on the netlist with extracted R and C | `verifier/pipeline.py` |

`strict_pass` is DRC, LVS, structure, constraints and area together. `full_pass` adds density, the KLayout cross-check and, when asked for, PEX; it is the number the tables report.

The settings of a run, with their defaults: `--rounds 5`, `--seeds 4`, `--temperature 0.7`, `--max-tokens 4096`, 40 minutes per trial (`TSUMIKI_TRIAL_WALL_BUDGET`), 180 s per grading, 420 s with PEX (`TSUMIKI_GRADE_TIMEOUT`). A rerun into the same `--out-dir` keeps finished trials. Two things differ between local and hosted models: the per-request seed, `top_k` and the thinking switch are sent to local servers only, so a hosted model is not seeded and ignores `--thinking-mode`.

What a run leaves in its `--out-dir`:

```
EVAL_SUMMARY.json                         pass rates, per-gate rates, the model, the settings
PROGRESS.json                             trials done so far
trials/SEED/TASK_ID/STATE.json            the trial: rounds, gates, stop reason
trials/SEED/TASK_ID/round_NN/program.py   what the model wrote
trials/SEED/TASK_ID/round_NN/RAW.json     the model's full response
trials/SEED/TASK_ID/round_NN/FEEDBACK.json    what it was told
trials/SEED/TASK_ID/round_NN/grade/GRADE_RESULT.json
trials/SEED/TASK_ID/round_NN/grade/sandbox/output.gds    kept for a passing round only
```

In the summary, `pass@1` is the mean over seeds and `pass@k` the share of tasks passed by at least one seed; `round-1` (`oneshot`) counts the first answer only and `final` allows the repair rounds.

---

## Quickstart

### Set up with one script

[`scripts/setup.sh`](scripts/setup.sh) checks the machine, names the models and prints the next command at every step. Three things have to be installed before it: Docker, the nc-apps launcher `ncc` (`./install.sh` in the nc-apps checkout) and, for local models only, `brew install mlx-lm` and one built model (`scripts/build_tsumiki_mlx.sh 9b-8bit`, about 10 GB).

```bash
scripts/setup.sh                 # 1. what is ready, what is missing, and the next command
scripts/setup.sh models          # 2. name every built local model in models.toml
scripts/setup.sh add claude --preset anthropic --model claude-opus-5-5   # 3. optional: any hosted model
export ANTHROPIC_API_KEY=...     #    its key, in the shell that will run the comparison
scripts/setup.sh start           # 4. the local model server, in the background
scripts/setup.sh check --ping    # 5. every model answers a one-word request
scripts/setup.sh try             # 6. a first comparison: 2 tasks, 2 rounds, 1 seed
```

Step 1 looks like this when everything is in place:

```
Tools (the nc-apps image, through ncc)
  ok       Docker is running
  ok       ncc launcher: /Users/you/.local/bin/ncc
  ok       image ghcr.io/nativechips/nc-apps:latest: all tools and the sky130A PDK
Local models (MLX, on this Mac)
  ok       mlx_lm.server is installed
  ok       built in /Volumes/xwz/experiments-llm/models: tsumiki-9b-mlx-4bit tsumiki-9b-mlx-8bit tsumiki-9b-mlx
  ok       a model server answers on http://127.0.0.1:8000/v1
Models to benchmark (models.toml)
  ok       tsumiki-9b-8bit    openai    /Volumes/xwz/experiments-llm/models/tsumiki-9b-mlx-8bit  (on this Mac)
  MISSING  claude             anthropic claude-opus-5-5: $ANTHROPIC_API_KEY is not set in this shell
           fix: export ANTHROPIC_API_KEY=...   # in the shell that runs ncc; then scripts/setup.sh check --ping

Not ready: 1 thing(s) missing. Next: export ANTHROPIC_API_KEY=...   # in the shell that runs ncc; then scripts/setup.sh check --ping
```

Step 6 ends with a table in `runs/try_DATE_TIME/COMPARISON.md`. The script does not overwrite an entry `models.toml` already has, does not print a key, and stops only a server it started itself. `scripts/setup.sh --help` lists every option; [What You Can Benchmark](#what-you-can-benchmark) says what to run next.

### On this Mac: tools from the nc-apps image

Magic, Netgen, ngspice, KLayout, bubblewrap, the SKY130 PDK and the Python environment are the image's, reached through nc-apps' launcher `ncc`. The code that runs is this checkout's. Nothing below needs installing on the machine beyond what [What the Workspace Needs to Run](#what-the-workspace-needs-to-run) lists.

```bash
ncc -i tsumiki-example --example ota_2stage_miller --out-dir runs/ota_miller   # compile, DRC, LVS, RC-PEX of a shipped example
ncc -i tsumiki-run python3 -m unittest discover -s tests                        # the unit and end-to-end tests
scripts/nc_tsumiki.sh --help                                                    # every command and setting
```

The first compiles [`examples/ota_2stage_miller.py`](examples/ota_2stage_miller.py) inside the fail-closed sandbox, runs Magic DRC + Netgen LVS + structural/constraint/density checks, extracts full native R+C parasitics, and simulates the AC open-loop & DC follower `ngspice` testbenches.

| Command (`ncc -i ...`) | Runs | Use |
| :--- | :--- | :--- |
| `tsumiki-example` | `examples/run_example.py` | compile and sign off a shipped example |
| `tsumiki-models` | `eval/models.py` | list `models.toml`; `--ping` sends each model a one-word request |
| `tsumiki-eval` | `eval/eval_vllm.py` | one model on one task file, multi-round |
| `tsumiki-compare` | `eval/compare_models.py` | several models on the same task file, one table |
| `tsumiki-eval-hier` | `eval/eval_hier_vllm.py` | hierarchical flow for the subsystem tasks |
| `tsumiki-baseline` | `eval/eval_non_llm.py` | `--mode row_placer` or `random_legal`, no model |
| `tsumiki-grade` | `verifier/grade_one.py` | grade one program from a `GRADE_REQ.json` |
| `tsumiki-gui` | `gui.server` | the web workbench on `http://127.0.0.1:7860` |
| `tsumiki-run CMD` | any program | TSUMIKI's Python, this checkout importable, the sandbox working |

`scripts/nc_tsumiki.sh COMMAND` is the same as `ncc -i COMMAND`, from anywhere in the checkout.

### On a Linux machine with its own tools (the upstream path)

Running the Python files directly is refused outside the image, because the verifier takes its tools from the image only. `TSUMIKI_HOST_TOOLS=1` lifts that for a Linux machine set up as in steps 1 and 2. The sandbox needs Linux, so this path does not apply to the Mac itself.

#### 1. Install Open-Source EDA Tools & SKY130A PDK (Linux Required for Sandbox)

TSUMIKI relies on standard open-source SKY130 tooling:
- **Magic** (native DRC + LVS / native R+C extraction)
- **Netgen** (LVS)
- **ngspice** (post-layout RC-PEX simulation, KLU recommended)
- **SKY130A PDK** (e.g., via [Volare](https://github.com/efabless/volare) or OpenLane)
- **bubblewrap (`bwrap`)** + `libseccomp` (**Linux only** — fail-closed execution sandbox)

Configure your SKY130 environment (standard OpenLane / Volare convention):

```bash
export TSUMIKI_HOST_TOOLS=1          # use this machine's tools and PDK, not the nc-apps image
export PDK_ROOT=/path/to/volare/sky130/versions/<pdk_hash>
export PDK=sky130A
# Optional overrides if tools/files are in custom locations:
# export SKY130_MAGIC_TECH=$PDK_ROOT/$PDK/libs.tech/magic/sky130A.tech
# export SKY130_MAGIC_RC=$PDK_ROOT/$PDK/libs.tech/magic/sky130A.magicrc
# export SKY130_NETGEN_SETUP=$PDK_ROOT/$PDK/libs.tech/netgen/sky130A_setup.tcl
# export SKY130_SPICE_LIB=$PDK_ROOT/$PDK/libs.tech/ngspice/sky130.lib.spice
# export MAGIC_BIN=magic NETGEN_BIN=netgen NGSPICE_BIN=ngspice
```

#### 2. Install Python Package

```bash
git clone https://github.com/Keio-CSG/tsumiki.git
cd tsumiki
pip install -e ".[dev]"
```

#### 3. Run the End-to-End 2-Stage Miller OTA Example (GDS + Magic DRC + Netgen LVS + ngspice RC-PEX)

```bash
python examples/run_example.py --example ota_2stage_miller
```

#### 4. Run Unit & End-to-End Tests

```bash
pytest tests/test_unit.py
pytest tests/test_smoke_e2e.py
```

---

## What You Can Benchmark

Any set of models, on any set of SKY130 circuits, under one of three workflows. Every model in a run gets the same system prompt, the same tasks, the same number of rounds and the same verifier, so the rows of a table differ only by the model.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontFamily": "ui-sans-serif, system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif", "fontSize": "17px", "primaryColor": "#EAF2FF", "primaryBorderColor": "#A9C4F5", "primaryTextColor": "#1F2A44", "lineColor": "#8A94A6", "clusterBkg": "#F7F9FC", "clusterBorder": "#D8E0EC", "titleColor": "#1F2A44", "edgeLabelBackground": "#FFFFFF"}, "flowchart": {"curve": "basis", "nodeSpacing": 34, "rankSpacing": 46, "padding": 16, "wrappingWidth": 560}}}%%
flowchart TB
    subgraph PICK["You choose three things"]
        direction LR
        M("<b>Models</b><br/>any set in models.toml:<br/>local MLX · Claude ·<br/>any OpenAI-style API"):::violet
        T("<b>Circuits</b><br/>8 shipped tracks,<br/>253 tasks, or your<br/>own under suites/"):::blue
        W("<b>Workflow</b><br/>layout only ·<br/>+ electrical tests ·<br/>hierarchical"):::green
        M ~~~ T ~~~ W
    end
    RUN(["<b>The same run for every model</b><br/>same prompt · tasks · rounds · gates"]):::grey
    OUT(["<b>One table per run</b><br/>COMPARISON.md, and every program,<br/>layout and verdict kept on disk"]):::amber
    PICK --> RUN --> OUT
    classDef blue fill:#EAF2FF,stroke:#A9C4F5,color:#1F2A44,stroke-width:1.5px
    classDef green fill:#E6F6EE,stroke:#9AD3B4,color:#173B2A,stroke-width:1.5px
    classDef amber fill:#FFF3DC,stroke:#F0C879,color:#4A3312,stroke-width:1.5px
    classDef rose fill:#FDEBF0,stroke:#F0AFC0,color:#4A1F2B,stroke-width:1.5px
    classDef grey fill:#F1F3F7,stroke:#C9D1DD,color:#2B3240,stroke-width:1.5px
    classDef violet fill:#F0EBFF,stroke:#BFAEF2,color:#2C2350,stroke-width:1.5px
```

### Any set of models

A model is anything that answers an OpenAI-style `POST /v1/chat/completions` or an Anthropic-style `POST /v1/messages`. Each one is a named entry in `models.toml`, and a comparison takes any list of names, two or twenty.

| Kind of model | Add it with |
| :--- | :--- |
| The TSUMIKI MLX builds on this Mac (9B, 9B 8-bit, 9B 4-bit, 27B ...) | `scripts/setup.sh models` |
| Another Qwen-based model folder on the same MLX server | `scripts/setup.sh add NAME --preset mlx --model /path/to/folder` |
| Claude | `scripts/setup.sh add NAME --preset anthropic --model claude-opus-5-5` |
| OpenAI | `scripts/setup.sh add NAME --preset openai --model MODEL-ID` |
| OpenRouter (many vendors behind one key) | `scripts/setup.sh add NAME --preset openrouter --model VENDOR/MODEL-ID` |
| A company gateway or any other endpoint | `scripts/setup.sh add NAME --url https://HOST/v1 --model MODEL-ID --key-env NAME_API_KEY` |
| Another local server (Ollama, LM Studio) | `scripts/setup.sh add NAME --preset ollama --model MODEL-TAG` (or `lmstudio`) |
| No model at all, as a floor | `ncc -i tsumiki-baseline --mode row_placer` (or `random_legal`) |

The same model can be entered twice under two names with different settings, for example two quantizations, or one hosted model with and without a request field. Per entry you can set `params` (extra request fields), `drop` (fields the endpoint rejects), `headers`, `concurrency` and `timeout`; [`models.example.toml`](models.example.toml) explains each.

Three things are not the same for a local and a hosted model, and they matter when reading a table:

- **Seeds.** The seed is sent to local models only. For a hosted model the "seeds" are independent samples.
- **Thinking mode.** `--thinking-mode` switches reasoning on and off for the local Qwen-based models. A hosted model reasons as its own API decides.
- **Sampling.** `temperature` 0.7 and `top_p` are sent unless the entry drops them. The `anthropic` preset drops both, because current Claude models reject them, and raises `max_tokens` to 16000, because their reasoning counts against it.

The MLX path is the one exercised on this Mac. Check a hosted entry with `scripts/setup.sh check --ping` before a long run.

### Any set of circuits

| Task file | Tasks | Devices per circuit | Workflow |
| :--- | ---: | ---: | :---: |
| `benchmarks/easy_108.json` | 108 | 4 to 22 | A |
| `benchmarks/medium_45.json` | 45 | 9 to 27 | A |
| `benchmarks/hard_v2_macro_20.json` | 20 | 44 to 72 | A |
| `benchmarks/rc_pex_20.json` | 20 | 6 to 25 | B |
| `benchmarks/blind_elec_26.json` | 26 | 9 to 20 | B |
| `benchmarks/hard_v2_rcpex_12.json` | 12 | 28 to 38 | B |
| `benchmarks/hard_16.json` | 16 | 58 to 110 | C |
| `benchmarks/hard_frozen_6.json` | 6 | 70 to 90 | C |
| your own, built from [`suites/`](suites/) into `runs/suites/NAME.json` | any | any | A, or B for circuits with testbenches |

[Your Own Test Circuits](#your-own-test-circuits) shows how to add circuits. The shipped collection `suites/sky130A/nc-catalog` has 52, of which 47 can be built into a task file today.

### Three workflows

| | Workflow | A pass means | Command |
| :---: | :--- | :--- | :--- |
| **A** | Layout sign-off | DRC, LVS, structure, constraints, area and density all pass | `ncc -i tsumiki-compare ...` |
| **B** | Layout and electrical sign-off | all of A, and every post-layout test within its limits | `ncc -i tsumiki-compare ... -- --functional-pex` |
| **C** | Hierarchical assembly | every leaf block passes, and the assembled chip passes A | `ncc -i tsumiki-compare --hier ...` |

[The Workflow Under Test](#the-workflow-under-test) draws one trial gate by gate, and [`docs/WORKFLOWS.md`](docs/WORKFLOWS.md) describes each workflow.

### What comes out

- **`OUT/COMPARISON.md`** (and `.json`): one row per model with pass@k and pass@1 after repair rounds, the same two for the first answer only, strict pass@k, trials done, infrastructure errors and minutes.
- **`OUT/MODEL/EVAL_SUMMARY.json`**: the pass rate at every gate, at round 1 and at any round. This is where you see which gate a model fails at.
- **`OUT/MODEL/trials/SEED/TASK/round_NN/`**: the program the model wrote, its raw reply, the verifier's feedback, the grade, and the layout (`output.gds`) of every full pass.

### Every track for one set of models

```bash
MODELS=tsumiki-9b-8bit,claude      # any names from models.toml

for t in easy_108 medium_45 hard_v2_macro_20; do            # A: layout sign-off
  ncc -i tsumiki-compare --models $MODELS --tasks-json benchmarks/$t.json --out-dir runs/all/$t \
      -- --thinking-mode repair_only
done
for t in rc_pex_20 blind_elec_26 hard_v2_rcpex_12; do       # B: and the electrical tests
  ncc -i tsumiki-compare --models $MODELS --tasks-json benchmarks/$t.json --out-dir runs/all/$t \
      -- --thinking-mode repair_only --functional-pex
done
for t in hard_16 hard_frozen_6; do                          # C: hierarchical
  ncc -i tsumiki-compare --hier --models $MODELS --tasks-json benchmarks/$t.json --out-dir runs/all/$t
done
```

Add `--limit 3 --rounds 2 --seeds 1` to each line for a first pass that finishes the same day. A run that is stopped continues where it was when the same command is given again.

### How big a run is

A trial is one task with one seed, and takes up to `--rounds` requests to the model. The full budget of the paper is 4 seeds and 5 rounds, so `easy_108.json` is 432 trials and at most 2,160 requests per model.

- **A local 9B model on this Mac:** about one to two minutes per round, measured. The full Easy track therefore takes between half a day (every task passes at once) and more than two days (every task uses all five rounds) per local model. Start with `--limit`.
- **A hosted model:** eight requests at a time by default (`concurrency`). Each request carries a few thousand tokens of prompt, and a repair round also carries the previous program and the verifier's feedback. Runs cost money on the provider's side.

### What it does not do

- `tsumiki-compare` runs the models one after another. A local and a hosted model can run at the same time by hand ([Both at the same time](#models-local-and-hosted-side-by-side)).
- One MLX server holds one model in memory, so two local models are not run in parallel.
- Each run writes its own table. Nothing merges the tracks into one scoreboard.
- The endpoint path is fixed: `/v1/chat/completions` or `/v1/messages`. A provider with another path needs a gateway in front of it.
- Requests are plain chat: no tool calls and no streaming.
- SKY130 only. The verifier accepts the 1.8 V transistors (`01v8`, `lvt`, `hvt`), the MiM capacitor and the poly resistors. It refuses layouts with the 5 V and native transistors, although the compiler can draw them.

---

## Models: Local and Hosted, Side by Side

Every model, local or hosted, is one named entry in `models.toml`, and every eval command takes `--model NAME`. That is what lets a local MLX model and a hosted API run on the same tasks, seeds and rounds and land in one table. [`docs/MODELS.md`](docs/MODELS.md) has the full reference. [`scripts/setup.sh`](scripts/setup.sh) does steps 2, 3 and 5 for you and checks step 4 ([Quickstart](#set-up-with-one-script)); these are the same steps by hand.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontFamily": "ui-sans-serif, system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif", "fontSize": "17px", "primaryColor": "#EAF2FF", "primaryBorderColor": "#A9C4F5", "primaryTextColor": "#1F2A44", "lineColor": "#8A94A6", "clusterBkg": "#F7F9FC", "clusterBorder": "#D8E0EC", "titleColor": "#1F2A44", "edgeLabelBackground": "#FFFFFF"}, "flowchart": {"curve": "basis", "nodeSpacing": 34, "rankSpacing": 46, "padding": 16, "wrappingWidth": 560}}}%%
flowchart LR
    B(["<b>1 Build</b><br/>MLX model"]):::violet
    S(["<b>2 Serve</b><br/>on the Mac"]):::violet
    T(["<b>3 Name</b><br/>models.toml"]):::blue
    K(["<b>4 Key</b><br/>_API_KEY"]):::blue
    P(["<b>5 Ping</b><br/>every model"]):::green
    C(["<b>6 Compare</b><br/>one table"]):::amber
    B --> S --> T --> K --> P --> C
    classDef blue fill:#EAF2FF,stroke:#A9C4F5,color:#1F2A44,stroke-width:1.5px
    classDef green fill:#E6F6EE,stroke:#9AD3B4,color:#173B2A,stroke-width:1.5px
    classDef amber fill:#FFF3DC,stroke:#F0C879,color:#4A3312,stroke-width:1.5px
    classDef rose fill:#FDEBF0,stroke:#F0AFC0,color:#4A1F2B,stroke-width:1.5px
    classDef grey fill:#F1F3F7,stroke:#C9D1DD,color:#2B3240,stroke-width:1.5px
    classDef violet fill:#F0EBFF,stroke:#BFAEF2,color:#2C2350,stroke-width:1.5px
```

**1. Build the local models (once).** Needs `hf`, `uv` and `mlx_lm` (`brew install mlx-lm`). The script downloads the base model and the LoRA adapter, merges them and converts to MLX, into `$TSUMIKI_MODELS_DIR` (default `/Volumes/xwz/experiments-llm/models`):

```bash
scripts/build_tsumiki_mlx.sh --list          # the variants and their sizes
scripts/build_tsumiki_mlx.sh 9b-8bit 9b-4bit
```

**2. Start the local server and leave it running**, in a terminal of its own, on the Mac (not in the container):

```bash
scripts/serve_tsumiki_mlx.sh 9b-8bit         # http://127.0.0.1:8000/v1
curl -s http://127.0.0.1:8000/v1/models      # from another terminal: lists the built models
scripts/chat_mlx.py 9b-8bit                  # optional: talk to it
```

One server serves every built variant: it loads the model a request names and unloads the previous one.

**3. Name the models.** `scripts/setup.sh models` writes an entry for every built local model and `scripts/setup.sh add` one for any other. By hand, copy the example and edit it. `models.toml` is git-ignored because it may hold keys.

```bash
cp models.example.toml models.toml
```

```toml
# A local model: the server from step 2. `model` is the folder the server loads.
[models.tsumiki-9b-8bit]
base_url = "http://127.0.0.1:8000/v1"
model = "/Volumes/xwz/experiments-llm/models/tsumiki-9b-mlx-8bit"
local = true
concurrency = 2
timeout = 1800

# A hosted model with the Anthropic API.
[models.claude]
api = "anthropic"
base_url = "https://api.anthropic.com"
model = "claude-opus-5-5"
api_key_env = "ANTHROPIC_API_KEY"
drop = ["temperature", "top_p"]     # current Claude models reject sampling settings
params = { max_tokens = 16000 }     # they always reason, and that counts against max_tokens
concurrency = 8

# A hosted model behind an OpenAI-style API or gateway.
[models.gateway]
base_url = "https://YOUR-GATEWAY/v1"
model = "MODEL-ID"
api_key_env = "GATEWAY_API_KEY"
drop = ["top_p"]            # request fields this endpoint rejects, if any
```

Write `127.0.0.1` for a server on the Mac; inside the container the eval scripts turn it into `host.docker.internal` themselves.

**4. Give the key to the shell that will run `ncc`.** Only variables whose names end in `_API_KEY` (and those starting with `TSUMIKI_`) are passed into the container, so name the variable in `api_key_env` accordingly:

```bash
export ANTHROPIC_API_KEY=...
```

**5. Check that every model answers:**

```bash
ncc -i tsumiki-models --ping
#   tsumiki-9b-8bit   openai     /Volumes/.../tsumiki-9b-mlx-8bit  @ http://host.docker.internal:8000/v1  -> 'ok'
#   claude            anthropic  claude-opus-5-5  @ https://api.anthropic.com  -> 'ok'
```

**6. Compare.** Start small, then run the real thing:

```bash
# a first look: 3 tasks, 2 rounds, 1 seed
ncc -i tsumiki-compare --models tsumiki-9b-8bit,claude \
    --tasks-json benchmarks/easy_108.json --out-dir runs/cmp_try --limit 3 --rounds 2 --seeds 1

# the full budget of the paper: 4 seeds, up to 5 rounds
ncc -i tsumiki-compare --models tsumiki-9b-8bit,claude \
    --tasks-json benchmarks/easy_108.json --out-dir runs/cmp_easy \
    -- --thinking-mode repair_only
```

`tsumiki-compare` runs the models one after another into `runs/cmp_easy/MODEL/` and writes `runs/cmp_easy/COMPARISON.md` and `COMPARISON.json`. Arguments after `--` go to every eval. A rerun continues where it stopped.

**Both at the same time.** A local and a hosted model do not share a model server, so they can run together. Start one eval per model, each in its own terminal, into the folder `tsumiki-compare` would use, then build the table from what is on disk:

```bash
# terminal A
ncc -i tsumiki-eval --model tsumiki-9b-8bit --tasks-json benchmarks/easy_108.json \
    --out-dir runs/cmp_easy/tsumiki-9b-8bit --rounds 5 --seeds 4 --thinking-mode repair_only
# terminal B
ncc -i tsumiki-eval --model claude --tasks-json benchmarks/easy_108.json \
    --out-dir runs/cmp_easy/claude --rounds 5 --seeds 4
# when both are done
ncc -i tsumiki-compare --report-only --models tsumiki-9b-8bit,claude \
    --tasks-json benchmarks/easy_108.json --out-dir runs/cmp_easy --rounds 5 --seeds 4
```

Give `--report-only` the same `--rounds`, `--seeds` and `--limit` as the runs: it prints them in the table's heading and does not read them back. Two local models should still go one after the other, since the one server would swap models on every request. Both evals grade on the Mac's CPU, eight gradings at a time each by default (`--grade-workers`).

---

## Your Own Test Circuits

Circuits you want to evaluate models on go under [`suites/`](suites/), one folder per circuit, grouped by technology and collection:

```
suites/<technology>/<collection>/<circuit>/
    task.json           the circuit as the model is given it
    netlist.spice       the same netlist as a file
    pex_manifest.json   optional: post-layout tests and their limits
    tb/*.spice          optional: one ngspice testbench per test
```

[`eval/suite.py`](eval/suite.py) imports netlists into that form, checks them and builds the task file the eval commands take:

```bash
ncc -i tsumiki-run python3 -m eval.suite import-netlist my_amp.spice --to suites/sky130A/mine
ncc -i tsumiki-run python3 -m eval.suite list
ncc -i tsumiki-run python3 -m eval.suite check suites/sky130A/mine
ncc -i tsumiki-run python3 -m eval.suite build suites/sky130A/mine --out runs/suites/mine.json

ncc -i tsumiki-compare --models tsumiki-9b-8bit,claude \
    --tasks-json runs/suites/mine.json --out-dir runs/cmp_mine
```

[`docs/EVALUATION.md`](docs/EVALUATION.md) describes the folder and how to add circuits, and [`docs/TESTBENCHES.md`](docs/TESTBENCHES.md) the testbench packages. The compiler and the verifier are SKY130-only today: one backend, [`tsumiki/backends/sky130_backend.py`](tsumiki/backends/sky130_backend.py), which builds the `nfet`/`pfet` families (`01v8`, `lvt`, `hvt`, `g5v0d10v5`, `nvt`), `cap_mim_m3_1` and `res_high_po_0p35`/`0p69`. The verifier passes the 1.8 V transistors, the capacitor and the resistors; it refuses the layers of the 5 V (`g5v0d10v5`) and native (`nvt`) transistors, so a circuit with one of those cannot pass today, and `eval.suite` holds such circuits back. A circuit drawn in another PDK has to be ported first; [`examples/amp_e1/make_amp_e1_task.py`](examples/amp_e1/make_amp_e1_task.py) is a worked port of a gf180mcuD amplifier (`amp_e1.spice` at the repository root).

---

## 253-Task Open SKY130 Benchmark (154 Disjoint Families)

All 253 public tasks live under [`benchmarks/`](benchmarks/README.md) (and are mirrored on Hugging Face at [`keio-csg/tsumiki-sky130-bench`](https://huggingface.co/datasets/keio-csg/tsumiki-sky130-bench); Apache-2.0, sanitized evaluation inputs only — no training splits or reference solutions):

| Track | File | Tasks | Families | Verification |
| :--- | :--- | ---: | ---: | :--- |
| **Leaf-164 (Easy)** | `benchmarks/easy_108.json` | 108 | 39 | Magic DRC + Netgen LVS + Structure + Constraints + Density |
| **Leaf-164 (Medium-36) + Constrained-9** | `benchmarks/medium_45.json` | 45 | 15 | All Easy gates + multi-block constraints (**36** primary + **9** `min_width_um` power-rail constrained) |
| **Leaf-164 (Electrical)** | `benchmarks/rc_pex_20.json` | 20 | 20 | All Physical gates + native Magic R+C extraction + `ngspice` (`benchmarks/pex_testbenches/`) |
| **Subsystem-16** | `benchmarks/hard_16.json` | 16 | 16 | Flat mask-only signoff (`ρ >= 0.09`) on 58–110-device subsystems |
| **Confirmation-6** | `benchmarks/hard_frozen_6.json` | 6 | 6 | Additional 70–90-device unseen subsystems under frozen M3–M5 assembler |
| **Blind-Elec-26** | `benchmarks/blind_elec_26.json` | 26 | 26 | Strictly blind SHA-256-frozen RC-PEX topologies (`benchmarks/pex_testbenches_blind_elec_26/`) |
| **Stress-32 (Macro-20)** | `benchmarks/hard_v2_macro_20.json` | 20 | 20 | Large 44–72-device flat stress macros |
| **Stress-32 (Hard-12 RC-PEX)** | `benchmarks/hard_v2_rcpex_12.json` | 12 | 12 | 28–38-device stress RC-PEX circuits (`benchmarks/pex_testbenches_hard_v2/`) |
| **Total** | | **253** | **154** | |

---

## Pretrained Open Weights (Hugging Face)

All weights in the `v3.0` release are trained via **local verifier-guided self-play and reinforcement learning on open SKY130 netlists** (Apache-2.0):

| Model | Hugging Face Repo | Base Model & Precision | Hardware | SKY130 Performance |
| :--- | :--- | :--- | :--- | :--- |
| **TSUMIKI-27B-FP8 (Standalone)** | [`keio-csg/tsumiki-27b-fp8`](https://huggingface.co/keio-csg/tsumiki-27b-fp8) | Merged 128×128 Block-FP8 (`27.64 GiB`, no `--enable-lora` needed) | 1× 48–96-GB or 2× 24–32-GB GPUs | `24.7 tok/s` (1-req) / `89.6 tok/s` (4-req); `21/32` RC-PEX parity with BF16 (`17/20` Leaf-Elec + `4/12` Hard-12) |
| **TSUMIKI-27B-LoRA** | [`keio-csg/tsumiki-27b-lora`](https://huggingface.co/keio-csg/tsumiki-27b-lora) | `Qwen/Qwen3.8-27B` + `r=32` LoRA (`609 MB`) | 1× 48–96-GB or 2× 32-GB GPUs | `152/164 (92.7%)` Leaf-164 (`69.1%` 1-run), `12/16 (75.0%)` Subsystem-16, `22/26 (84.6%)` Blind-Elec-26 |
| **TSUMIKI-9B-LoRA** | [`keio-csg/tsumiki-9b-lora`](https://huggingface.co/keio-csg/tsumiki-9b-lora) | `Qwen/Qwen3.5-9B` + `r=32` LoRA (`223 MB`, distilled from TSUMIKI-27B) | 1× 12–32-GB GPU | `134/164 (81.7%)` Leaf-164 (`58.1%` 1-run), `6/16 (37.5%)` Subsystem-16, `21/26 (80.8%)` Blind-Elec-26 |

### Serving Locally

**On an Apple-silicon Mac (this checkout):** MLX, with [`scripts/build_tsumiki_mlx.sh`](scripts/build_tsumiki_mlx.sh) and [`scripts/serve_tsumiki_mlx.sh`](scripts/serve_tsumiki_mlx.sh), as in [Models: Local and Hosted, Side by Side](#models-local-and-hosted-side-by-side). The 27B is built from the BF16 base and the LoRA adapter; `keio-csg/tsumiki-27b-fp8` is a CUDA Block-FP8 checkpoint that MLX does not load.

**On a Linux machine with NVIDIA GPUs (the upstream path, zero cloud inference):** vLLM. Disable telemetry (`VLLM_NO_USAGE_STATS=1`, `DO_NOT_TRACK=1`, `HF_HUB_DISABLE_TELEMETRY=1`), and on air-gapped foundry servers also set `HF_HUB_OFFLINE=1` with local directories:

```bash
export VLLM_NO_USAGE_STATS=1 DO_NOT_TRACK=1 HF_HUB_DISABLE_TELEMETRY=1

# Option 1: Standalone merged TSUMIKI-27B-FP8 (1x 48-GB+ or 2x 24-32 GB GPUs)
vllm serve keio-csg/tsumiki-27b-fp8 \
  --language-model-only \
  --served-model-name tsumiki-27b \
  --max-model-len 16384 \
  --port 8000

# Option 2: TSUMIKI-27B-LoRA on Qwen/Qwen3.8-27B (BF16 or FP8 base + r=32 LoRA)
vllm serve Qwen/Qwen3.8-27B \
  --tensor-parallel-size 2 \
  --max-model-len 16384 \
  --enable-lora \
  --max-lora-rank 32 \
  --lora-modules tsumiki-27b=keio-csg/tsumiki-27b-lora \
  --port 8000

# Option 3: Single-GPU TSUMIKI-9B-LoRA
bash scripts/serve_tsumiki_9b.sh                        # BF16 LoRA (1x 24-32 GB GPU)
# bash scripts/serve_tsumiki_9b_4bit.sh                 # 4-bit NF4 LoRA (~6.5 GiB, 1x 12-24 GB GPU)
```

[`docker-compose.yml`](docker-compose.yml) and [`docker/Dockerfile`](docker/Dockerfile) are that same NVIDIA stack (vLLM plus the GUI) as containers.

### Running Evaluations

With the tools from the nc-apps image and a model named in `models.toml`:

```bash
# 1. Evaluate a model on Leaf-164 Easy
ncc -i tsumiki-eval --model tsumiki-9b-8bit \
  --tasks-json benchmarks/easy_108.json \
  --out-dir runs/eval_easy \
  --rounds 5 --seeds 4 --thinking-mode repair_only

# 2. Evaluate on Blind-Elec-26 post-layout RC-PEX signoff suite
ncc -i tsumiki-eval --model tsumiki-9b-8bit \
  --tasks-json benchmarks/blind_elec_26.json \
  --out-dir runs/eval_blind_elec_26 \
  --rounds 5 --seeds 4 --thinking-mode repair_only --functional-pex

# 3. Reproduce Subsystem-16 / Confirmation-6 Hierarchical Subcircuit Assembly
ncc -i tsumiki-eval-hier --model tsumiki-9b-8bit \
  --tasks-json benchmarks/hard_16.json \
  --out-dir runs/eval_sub16_hier \
  --seeds 4 --rounds 5 --temperature 0.6 --thinking-mode repair_only

# 4. Non-LLM baselines on the same compiler
ncc -i tsumiki-baseline --mode row_placer \
  --tasks-json benchmarks/easy_108.json --out-dir runs/baseline_row_placer
```

On a Linux machine with its own tools, the same scripts run directly, and a served model can be given without a `models.toml` entry:

```bash
python eval/eval_vllm.py \
  --tasks-json benchmarks/easy_108.json \
  --out-dir runs/eval_easy \
  --base-url http://127.0.0.1:8000 \
  --model-name tsumiki-27b \
  --rounds 5 --seeds 4 --thinking-mode repair_only
```

### Reproducing Paper Results

- **Primary `Medium-36` subset:** `benchmarks/medium_45.json` contains all 45 Medium macros; the 36 primary Leaf-164 tasks are those without `min_width_um` power-rail constraints (the 9 power-rail-constrained tasks are retained in the same file).
- **Thinking mode:** Pass `--thinking-mode repair_only` for TSUMIKI-27B and TSUMIKI-9B (direct code on round 1, `<think>` diagnostics on repair rounds 2–5), `--thinking-mode off` for Base reasoning-off, and `--thinking-mode all` for Base reasoning-on.
- **Compiler robustness audit:** Replaying fixed Leaf-164 programs under stricter widened-rail spacing defaults reduces zero-repair pass rates across both local and frontier models (`43/164 [26.2%]` for TSUMIKI-27B, `80/164 [48.8%]` for `gpt-6.1-sol`); closed-loop verifier-guided repair without retraining recovers `+40.2 pp` for TSUMIKI-27B to `109/164 (66.5%)` full pass (`136/164 [82.9%]` strict DRC/LVS).

---

## Repository Layout

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontFamily": "ui-sans-serif, system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif", "fontSize": "17px", "primaryColor": "#EAF2FF", "primaryTextColor": "#1F2A44", "primaryBorderColor": "#A9C4F5", "lineColor": "#B8C2D3", "cScale0": "#EAF2FF", "cScale1": "#E6F6EE", "cScale2": "#FFF3DC", "cScale3": "#FDEBF0", "cScale4": "#F0EBFF", "cScaleLabel0": "#1F2A44", "cScaleLabel1": "#173B2A", "cScaleLabel2": "#4A3312", "cScaleLabel3": "#4A1F2B", "cScaleLabel4": "#2C2350"}, "mindmap": {"padding": 14, "maxNodeWidth": 240}}}%%
mindmap
  root((TSUMIKI<br/>repository))
    (Code)
      (tsumiki/<br/>layout API, sandbox, SKY130 backend)
      (verifier/<br/>mask-only grader)
      (eval/<br/>harnesses, models, suites)
      (gui/<br/>web workbench)
      (xschem/simkit/<br/>SimKit for xschem)
    (Tasks and tests)
      (benchmarks/<br/>253 tasks, testbenches)
      (suites/<br/>your circuits)
      (examples/<br/>OTAs, amp_e1, inverter)
      (tests/<br/>unit and end-to-end)
    (Running it)
      (scripts/<br/>launcher, MLX, vLLM)
      (models.toml<br/>model endpoints)
      (docker/<br/>upstream NVIDIA stack)
      (runs/<br/>results, git-ignored)
    (Documents)
      (docs/<br/>guides, project page)
      (pyproject.toml<br/>CITATION.cff, LICENSE)
```

| Path | Contents |
| :--- | :--- |
| `tsumiki/` | TSUMIKI API v1.0 (`api/layout_api_v2.py`), task binding, fail-closed bwrap sandbox (`api/sandbox_v2.py`), SKY130 backend (`backends/`), legacy-API converter (`converter/`), experimental M3–M5 hierarchical assembler (`experimental/hier/`), `docs/API_DOC.md` |
| `verifier/` | Standalone mask-only verifier: Magic DRC, Netgen LVS, structure, constraints, density, KLayout cross-check, Magic R+C extraction and ngspice RC-PEX; tool and PDK resolution in `pdk_config.py` |
| `benchmarks/` | 253 sanitized SKY130 tasks (154 families) in 8 files, ngspice RC-PEX testbenches, Blind-Elec SHA-256 manifests |
| `suites/` | Your own circuits, one folder each, built into task files by `eval/suite.py` |
| `eval/` | Multi-round harness (`eval_vllm.py`), hierarchical assembler eval (`eval_hier_vllm.py`), non-LLM baselines (`eval_non_llm.py`), raw-GDS ablation (`eval_raw_gds.py`), model registry (`models.py`), model comparison (`compare_models.py`), prompts (`prompts.py`), circuit suites (`suite.py`) |
| `gui/` | TSUMIKI-GUI interactive web workbench |
| `examples/` | Runnable SKY130 OTA examples and the end-to-end runner (`run_example.py`); `amp_e1/`, a gf180mcuD amplifier ported to a SKY130 task; `xschem_sky130_inv/`, the inverter example for SimKit |
| `xschem/simkit/` | SimKit, an xschem add-on for simulation, corners, Monte Carlo, DRC, LVS and extraction in the nc-apps image |
| `tests/` | Unit tests and end-to-end Magic/Netgen/ngspice smoke tests |
| `scripts/` | `setup.sh` (check the machine, name the models, start the local server, first comparison); `nc_tsumiki.sh` (the `ncc -i tsumiki-*` commands); MLX on a Mac: `build_tsumiki_mlx.sh`, `serve_tsumiki_mlx.sh` (and the older 9B-only `build_tsumiki_9b_mlx.sh`, `serve_tsumiki_9b_mlx.sh`), `chat_mlx.py`, `merge_lora.py`; vLLM on NVIDIA: `serve_tsumiki_27b.sh`, `serve_tsumiki_9b.sh`, `serve_tsumiki_9b_4bit.sh`; `run_gui.sh`; clean-room auditor `audit_cleanroom.py` |
| `models.example.toml` | Template for `models.toml`, the named model endpoints (git-ignored) |
| `docker/`, `docker-compose.yml` | The upstream vLLM + GUI container stack for NVIDIA machines |
| `docs/` | `MODELS.md`, `WORKFLOWS.md`, `EVALUATION.md`, `TESTBENCHES.md`; the project page (`index.html`, `static/`, also at the repository root) |
| `runs/` | Results of examples, evals and comparisons (git-ignored) |
| `pyproject.toml`, `requirements.txt` | Package metadata and dependencies |
| `CITATION.cff`, `LICENSE` | Citation metadata, Apache-2.0 |

---

## Citation

If you use TSUMIKI in your research, please cite:

```bibtex
@misc{yoshioka2026tsumiki,
    author        = {Yoshioka, Kentaro},
    title         = {Analogue circuit layout synthesis with local open-weight language models behind foundry firewalls},
    year          = {2026},
    eprint        = {2612.03056},
    archivePrefix = {arXiv},
    primaryClass  = {cs.AR},
    url           = {https://arxiv.org/abs/2612.03056}
}
```

## License

Apache License 2.0 — see [LICENSE](LICENSE).
