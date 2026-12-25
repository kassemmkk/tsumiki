# Fine-tuning experiment for analog circuit design: proposal and build plan

Surveyed 18 December 2026. Nothing is built: plan mode is on, and `/Volumes/xwz/fine-tuning` is empty and is not a git repository.

## Context

You asked for a proposition to fine-tune open-weight LLMs on your circuit-design data (layouts, schematics, documents, datasheets, tool know-how), to use what is learned to generate a second dataset with simulators (ngspice and Xyce; I read "ZYUS" as Xyce), and to teach layout rules such as symmetry and matching. You then added: build a full-scale experiment in this workspace where you can provide a model, provide a dataset, generate additional data and start fine-tuning, and say what hardware it needs.

**Intended outcome.** A tool in this workspace, `ft`, that covers those four actions plus the evaluation that says whether tuning worked; a pilot on this Mac; and a prepared package for an NVIDIA GPU machine. The tuned model reaches your flows through the local-model switch they already have.

**How this plan was checked.** Two fact-check passes re-opened 93 claims at their sources: 79 confirmed, 13 corrected in part, 1 not verifiable, none contradicted. Five independent reviews read the draft against your decision register, your tools, data leakage, ML design and analog practice. Their blockers are fixed in this text. What only you can settle is in the questions table at the end.

## Answer in brief

- **Proposal.** Tune a small open-weight model for the narrow, high-volume steps a tool can check: the next sizing move against a simulator, layout decisions under your 66 rules, reading tool output, answers with page citations. The model proposes; your checkers decide. The experiment measures one thing: on tasks it has not seen, does the tuned model beat the same model given your skills, retrieval and a checker loop?
- **The experiment.** `ft model add`, `ft data add`, `ft gen`, `ft train`, plus `ft eval` and `ft serve`. Anything that downloads, installs, trains or spends needs your go-ahead: for the bring-up, your request to bring everything (FT-15); after it, an approval file you write, as your tool contract requires.
- **Data.** Five tracks, from open sources and the four design folders you marked as company-owned training data. Every label comes from a simulator, a checker or a file hash, never from a model's opinion. Round 0 builds about 5,000 training examples with no model. In round 1 the tuned model answers new tasks and the tools keep what passes: that is your second dataset.
- **A source my first survey missed.** `/Volumes/xyz/designs/foss-designs` holds 651 public analog repositories (176 GB): 16,087 xschem schematics, 7,213 GDS files, 382 repositories with a permissive licence file. It is the largest body of schematics and layouts on this machine and the route to enough circuit families.
- **Models.** Pilot on this Mac: `Qwen/Qwen3-8B`. Main run on an NVIDIA GPU: `Qwen/Qwen3.5-4B` for sizing; `Qwen/Qwen3.5-9B`, then `Qwen/Qwen3.8-27B`, for layout and rules. These are the bases of the two published results closest to this work. All are Apache-2.0. The analog models you already have are set up too: TSUMIKI 9B and 27B (layout), AnalogSeeker (analog Q&A) and CircuitFormer (topology from text). You and I query any of them with `ft ask`; they are baselines and tools, not bases for tuning.
- **Hardware.** This Mac trains the pilot (Qwen3-8B) and runs the untuned baselines. One NVIDIA RTX PRO 6000 Blackwell with 96 GB covers every main-run model (Qwen3.5-4B, Qwen3.5-9B, Qwen3.8-27B) for supervised and reinforcement tuning: $1.80 to $2.69 an hour to rent, about $30,000 to own as a workstation. Two B200 or one H200 are needed only for reinforcement at the published speed or for the 35B comparison model. A first GPU campaign is roughly $1,000 to $2,500 (my estimate). Section 9 has the table per model.
- **What happens first.** On approval, step 0b fetches the models and public test sets, links the datasets and benchmarks already on this machine and the four design folders you marked, and writes `SOURCES.md`, the one list where you add more links. Step 1b then makes the analog models already on this machine usable (FT-17). Steps 0 to 3 and 4a need no simulator. Heavy steps wait for a load guard: this Mac was saturated through 18 December (load averages above 300 on 16 cores).
- **Two limits found in review.** Your planner already finds an exact common-centroid pattern, so the model is taught the decisions around it, not the pattern. And the three proof layouts that ran KLayout DRC fail it while Magic passes, so no layout can be labelled clean by both tools until that is understood (Q10).
- **Your first decisions.** Whether text drafted with a cloud model (your skills, the engine's prompts) may be in training records; a GPU budget; whether the open design collection may be used; what may go to a rented machine. Each has a safe default in the questions table.

## Bring-up: what I fetch and link first (step 0b)

You asked me to bring everything the experiment needs. On approval, step 0b does that right after step 0 sets up the workspace, and `plans/DECISIONS.md` records your request as the go-ahead (FT-15). Downloads are pinned by commit and checked against the checksum their host publishes. Models come down with the installed `hf` command, with `HF_HOME=/Volumes/xwz/hf` and no token, since every model listed is public. Downloaded code is read as data and never run. Datasets already on disk are linked, not copied, and your trees are only read. A source with an open licence question is fetched and linked, but not used until you answer.

**Models**, into `/Volumes/xwz/models`, about 77 GB, all Apache-2.0:

| Model | Link | Size | Used for |
|---|---|---|---|
| `Qwen/Qwen3-0.6B` | huggingface.co/Qwen/Qwen3-0.6B | 1.5 GB | smoke test (S1) |
| `Qwen/Qwen3-8B` | huggingface.co/Qwen/Qwen3-8B | 16.4 GB | pilot base |
| `mlx-community/Qwen3-8B-4bit` | huggingface.co/mlx-community/Qwen3-8B-4bit | 4.6 GB | pilot base if memory is short |
| `mlx-community/Qwen3.8-27B-4bit` | huggingface.co/mlx-community/Qwen3.8-27B-4bit | 16.1 GB | local teacher; untuned 27B baseline |
| `Qwen/Qwen3.5-4B` | huggingface.co/Qwen/Qwen3.5-4B | 9.3 GB | untuned sizing baseline on this Mac now; main-run base |
| `Qwen/Qwen3.5-9B` | huggingface.co/Qwen/Qwen3.5-9B | 19.3 GB | untuned layout baseline on this Mac now; main-run base |
| SLIC released checkpoint (`qwen3.5-4b-slic-random`: Qwen3.5-4B tuned for sizing) | huggingface.co/slic-agent/slic-models | 9.7 GB | a published sizing model as a baseline |

Already on disk: the four analog models in the next table. Left to the GPU machine, which downloads its own copy: `Qwen/Qwen3.8-27B` in full (56 GB), the comparison models (about 260 GB), and `keio-csg/tsumiki-27b-fp8`, the authors' FP8 build for NVIDIA serving, which the Mac software cannot read.

**Analog models already on this machine** (your request, FT-17). They are linked where they are, never copied; the conversions below write new files only under `/Volumes/xwz/models`. "Your cache" is `/Users/zeus/.cache/huggingface/hub`.

| Model | What it does | Where it is | Licence | How it runs here | Role |
|---|---|---|---|---|---|
| TSUMIKI-9B (`keio-csg/tsumiki-9b-lora`) | writes a Python layout-intent program; TSUMIKI's compiler and router turn it into SKY130 GDS | LoRA adapter, 233 MB, `P/…/open-analog-models/huggingface/model-keio-csg__tsumiki-9b-lora` | Apache-2.0 | adapter converted to MLX form, on `Qwen/Qwen3.5-9B` from the list above: about 20 GB of memory | layout baseline; first test on your SKY130 blocks (step E0) |
| TSUMIKI-27B (`keio-csg/tsumiki-27b-lora`) | the same, larger | LoRA adapter, 638 MB, your cache (a copy also in `references/`) | Apache-2.0 | adapter on the 4-bit `Qwen3.8-27B` from the list above: about 17 GB. On a 4-bit base its scores are a working check, not a reproduction | layout baseline |
| AnalogSeeker (`analogllm/analog_model`) | answers analog-design questions: Qwen2.5-32B fully tuned on textbook-derived Q&A | 65 GB in 16-bit, your cache | "other"; its paper says research use only | converted once to a 4-bit MLX copy of about 18 GB | knowledge-track baseline; a second opinion for you and me |
| CircuitFormer (`touhid314/circuitformer`) | turns a text description into a SPICE topology, with no polarity and no sizes | 2.05 GB, your cache, with its text encoder `all-mpnet-base-v2` | Apache-2.0 for weights and code; trained on netlists from 62 textbooks | its own PyTorch code from a pinned copy, inside the container on the CPU: about 90 s a prompt in your trial | topology-from-text baseline; first sketches for small blocks |

- **Access for you and me.** `ft serve <name>` starts one model at a time on a local port, under the memory guard; `ft ask <name> "<prompt>"` sends one prompt and prints the answer. Your flows can point at a served model through `ANA_MODEL_SOURCE=local`, but none of the four makes tool calls, so none drops into your tool-calling flows.
- **TSUMIKI's compiler and router** run only inside the container through `nc-run`, from a pinned copy of the code on disk. Lesson rows RF-0024 and RF-0029 stay yours to mark.
- **Outputs are results, not training data.** What the four models write is kept as evaluation results and answers; none of it enters a training record unless you decide otherwise (Q13).
- **Not on disk,** although your cache lists them: `tsumiki-27b-fp8` and the SLIC checkpoint. Only their file lists were saved. The SLIC checkpoint is fetched as listed above.

**Test cases and datasets already on this machine**, linked under `data/links/`, read in place:

| Source | Where | Licence | Role here |
|---|---|---|---|
| TSUMIKI layout benchmark: 253 SKY130 tasks | `P/nc-ana-agent.v5/references/external/open-analog-models/` (`github/tsumiki`, `huggingface/dataset-keio-csg__tsumiki-sky130-bench`) | Apache-2.0 | test only; running its code waits for Q13 |
| SLIC sizing tasks | same folder (`github/slic-agent`, `huggingface/dataset-slic-agent__slic-data`) | code Apache-2.0; tasks CC BY 4.0; 65 nm model cards "for research use" | test only (Q13) |
| AnalogPortBench: 54 sizing and porting tasks, some infeasible on purpose | same folder | MIT | test only |
| analog-design-bench: 50 two-hour design tasks | same folder | tasks CC BY-NC 4.0 | test only, after permission (Q13) |
| AnalogGenie: unsized topology netlists by circuit kind | same folder | MIT | sizing seeds once a bench and spec exist per family |
| OSIRIS: about 87,000 layout variants of five circuits, with parasitics (5.3 GB zip) | same folder | Apache-2.0 | parasitic estimates; layout geometry |
| Open IP blocks: 15 `sky130_ef_ip__*` folders (12-bit ADC, 12-bit and 8-bit DACs, op-amp, comparator, two power-on resets, RC and crystal oscillators, sample-and-hold, analog switches) | `/Users/mox/platform/nc/nc-ip-lib` | Apache-2.0 on 12 of the 13 checked so far; every block's licence file is read at bring-up, and one without Apache-2.0 is held | schematics, layouts, testbenches; train and test |
| Open design collection: 651 repositories | `/Volumes/xyz/designs/foss-designs`, `INDEX.csv` | per repository | train and test after Q3 |
| Your proof runs: 102 runs on 25 netlists | `P/nc-ana-agent.v5/runs/_toolproof` | yours | grader fixtures; layout test cases |
| Your layout attempts: 218 folders | `/Volumes/xwz/designs/runs` | yours | failure statistics; test cases |
| The 66-rule policy | `P/nc-ana-agent.main/engine/reference/layout_rules/planar.json` | yours (Q9) | the rules track |
| Open PDKs | `/Users/mox/platform/pdks/` (sky130A, gf180mcuD, ihp-sg13g2) and the PDK images | Apache-2.0 | device profiles, models, documents |

**Your own data.** You marked four folders as training data (FT-16). They are linked in step 0b, tier company-owned, and train only on machines you own:

- `/Volumes/xwz/designs/adc10_sar`: 48 Magic layouts, 4,447 OASIS files, 24 SPICE netlists
- `/Volumes/xwz/designs/parts` and `parts2`: 6,012 Magic layouts, 1,582 SPICE netlists
- `/Volumes/xwz/designs/xschem_examples`: 264 schematics, 2,165 SPICE netlists (origin to check)
- `/Volumes/xwz/designs/stellar_p3e`: 1,329 PDFs and about 170,000 text files (origin to check)

Each file still passes the origin check and the exclusion screen before a record is built. Material your company wrote is company-owned; anything else takes its own tier, so a public example keeps its licence and a third-party document is used for retrieval at most (Q7).

Still candidates, listed in `SOURCES.md` for you to mark:

- about 50 more folders under `/Volumes/xyz/designs` (SAR ADCs, analog blocks, simulations, Tiny Tapeout, an IP database), listed one per row in `SOURCES.md`
- held whatever you mark: the excluded product's folders; folders named after a commercial part or vendor (`tps6594_*`, `awr2243`, `ti`; Q12); the closed-process folder `gf22fdx`; `sky130-rrio-opamp` (Q6)

**Public sets to download**, into `data/sources/`. Each is size-checked first, and anything above 10 GB other than LOADBench waits for you:

| Source | Link | Licence | Size | Role here |
|---|---|---|---|---|
| LOADBench: 101 SKY130 op-amps with ngspice testbenches, about a million sized points per topology, in seven archives | zenodo.org/records/21759759 | CC BY 4.0 | 38.9 GB; over 100 GB if fully unpacked | its topology-selection and inverse-sizing benchmark archive (5.1 GB) is test only; the other archives give sizing seeds and held-out op-amps |
| IHP AnalogAcademy: bandgap, power amplifier, 8-bit SAR ADC, StrongARM latch, with xschem, ngspice, Xyce and KLayout | github.com/IHP-GmbH/IHP-AnalogAcademy | Apache-2.0 | small | IHP test cases; Xyce examples |
| AnalogGym: 17 amplifiers and 4 LDOs with ngspice netlists | github.com/CODA-Team/AnalogGym | BSD-3 | small | sizing test cases |
| SGAnalog: 933 Tiny Tapeout circuits | github.com/Li-Yueting/SGAnalog | Apache-2.0; a benchmark with a canary string | checked first | test only; also tells which open repositories to keep out of training |
| SKY130 re-simulation set: 128,000 converged rows | huggingface.co/datasets/pphilip/analog-circuits-sky130 | Apache-2.0, with upstream notices | checked first | sizing priors after filtering (22 % of rows have near-zero gain) |
| THEIA: 30,031 SKY130 layouts with GDS | huggingface.co/datasets/hardware-fab/theia | Apache-2.0 | checked first | layout geometry (GDS only) |

**Generators and tools.**

- `amsforge` 1.0 is copied to `vendor/amsforge-1.0.0/` with a hash manifest; how it may be used is Q11.
- The graders line is taken with `git archive 35b5616`, cut to the grader file list and screened by the deny-list, into `vendor/engine-35b5616/`.
- The layout-actions line is copied only after your merge (Q4).
- `ana_common` is used in place on the host, with a hash-checked copy inside the sandbox.
- The tools and PDK images are already local; their image IDs are recorded.
- Installs: litellm 1.98.0, pydantic 2 and reportlab go into `vendor/pydeps/`, and PyTorch, transformers and safetensors for CircuitFormer into `vendor/pydeps-circuitformer/`, through one container run with network; a Parquet reader goes in its own environment under `vendor/`, installed with no cache in your home directory. A patched Mac trainer for Qwen3.5 is not installed unless you ask.

**Test cases ready after bring-up:** the public benchmarks above (test only), your proof runs, and neutral fixtures written fresh for the end-to-end run, starting with a five-transistor amplifier.

**`SOURCES.md`: where you add links.** It is one table in the workspace root, pre-filled with everything above. To add a source, add a row with a link or path and, if you know them, what it is, its licence or owner, and whether it may train (yes, test only, no, ask). I check each new row for licence evidence, size, overlap with benchmarks and the exclusion screen, propose a tier and role, and fetch or link it once you mark it. Rows you mark before step 2 is built are fetched under the same go-ahead as the list above. After that, a marked row becomes a source card, and the fetch waits for your `source_admit` approval file.

## Findings that shape the plan

### Three trees

`/Volumes/xwz` (this volume) holds a copy of the platform from about 12 December and the live `designs/` folder. The live platform is at `/Users/mox/platform/apps` (below: `P`). `/Volumes/xyz/designs` holds the open design collection.

| What | Where | Use here |
|---|---|---|
| Analog library: 106 `ana-*` skills, 64 analog agents; status words and record shapes in `skills/ana-artifacts` | `P/nc-ana-agent.v5/claude-v1.0-nc-full/` | grader vocabulary; prompt text at inference; training text only if you allow it (Q1) |
| Shared tool package `ana_common`: ledger, approvals, known-answer rule, margins, simulator start-up, container launcher | `…/claude-v1.0-nc-full/nc/scripts/ana_common/` | used, not rewritten |
| Engine, graders line (commit 35b5616, clean): strict LVS, Monte Carlo, requirements, layout-intent checks, about 120 test files | `P/nc-ana-agent.main` | graders |
| Engine, layout-actions line (uncommitted, changing): placement, interdigitation, matched pairs, symmetry, symmetric routing, KLayout DRC | `P/nc-ana-agent.v5/claude-v1.0-nc-full/tools/ana_engine` | layout generator; tool loop |
| 66-rule planar layout policy, revision 0.2, marked "proposed project policy". Qualified checkers: MT-2, MT-3, MT-4 on final GDS, for approved complete-unit sky130A mirrors | `engine/reference/layout_rules/planar.json`, `docs/PLANAR_LAYOUT_RULES.md` (graders line) | the rules to teach |
| Open design collection: 664 catalogued, 651 present. Block type: 243 amplifier, 161 ADC, 105 PLL, 66 DAC, 50 LDO, 27 converter, 12 AFE. PDK: 323 Sky130, about 117 IHP, 50 GF180MCU. Licence file: 338 Apache-2.0, 42 MIT, 2 BSD, 16 GPL, LGPL or CERN-OHL, 2 other, 251 none | `/Volumes/xyz/designs/foss-designs`, `INDEX.csv` | schematics, layouts and circuit families (Q3) |
| Proof runs: 463 `flow_summary.json` files, which are 102 distinct runs on 25 netlists. 66 passed, 26 of them with electrical verification; 99 have no KLayout result | `P/nc-ana-agent.v5/runs/_toolproof` | grader fixtures; evaluation tasks |
| Layout attempts: 218 folders, 30 distinct netlists. About 115 oscillator, 53 LDO and POR, 8 matching-critical (bandgap, comparator, five-transistor amplifier) | `/Volumes/xwz/designs/runs` (same names under `/Volumes/xyz/designs/runs 2`) | failure statistics; evaluation tasks |
| `amsforge` 1.0: 45 topologies, 23 engines (12 transistor-level), fixed-rule `baseline` provider, defect injection | `/Users/mox/downloads/amsforge` | sizing proposer and search |
| Public material with your licence register: SLIC code and tasks, TSUMIKI code, 253-task benchmark, 9B and 27B adapters, OSIRIS, AnalogGenie, AnalogPortBench, analog-design-bench | `P/nc-ana-agent.v5/references/external/open-analog-models`; `experiments/external_sources/README.md` | benchmarks; open data |
| Open IP blocks: 15 `sky130_ef_ip__*` analog folders with schematics, layouts and testbenches | `/Users/mox/platform/nc/nc-ip-lib` | schematics, layouts, test cases |
| Reference library: 102 documents (50 vendor datasheets, 52 papers), 547 reviewed figures. All third-party | `/Volumes/xwz/designs/rra7900x/reference` | not used: it sits inside the excluded product's folder (Q7) |
| Tools image (ngspice 47, Xyce 7.10, Magic, Netgen, KLayout, CACE, ALIGN); PDK images for sky130, gf180mcu, ihp-sg13g2. arm64, local | Docker `nc-apps*` | every simulation and check |
| ML on the host: `mlx_lm` 0.31.3, two installs. PyTorch only inside another tool's environment. No base weights for the models proposed. Your Hugging Face cache (`/Users/zeus/.cache/huggingface/hub`) holds AnalogSeeker (65 GB), the TSUMIKI 27B adapter and CircuitFormer, fetched on 18 December; the TSUMIKI 9B adapter is in `references/`. `/Volumes/xwz/models` (empty) and `/Volumes/xwz/hf` (marker files of the `hf` command, no token) already exist, made on 18 December outside this plan | host | pilot trainer and server |

- The engine exists as two diverged lines. Your merge (Plan 4 Phase 2) is stopped at 8 conflicting files. No single checkout has both the graders and the matching and symmetry actions.
- Your order of work is Plan 4, Plan 3, Plan 2.5. Steps here that need the layout engine come after the merge unless you say otherwise (Q4).
- This machine (M4 Max, 128 GB, 16 cores): load averages of 225 to 345 on 18 December, 16 to 25 containers running, swap in heavy use. Docker has 16 CPUs and 31 GiB.

### Rows of your register that bind this plan

From `P/nc-ana-agent.v5/plans/DECISIONS.md`. Where no owner row exists I took the stricter gate, as that file directs.

| Row | Decided by | How this plan applies it |
|---|---|---|
| D-01 | owner | This plan, the workflow scripts I ran and the memory notes are copied into this workspace's `plans/` in step 0 |
| D-04 to D-08 | owner; D-06 session | Engine and library locations are config values, since both will move. Nothing is restored into your tree. Records carry content hashes; data is re-graded after the merge |
| D-10, D-11 | session; owner | `references/` is read in place. No marker or cache file is written there |
| D-12 | owner | Only `ana-*` and `ams-*` files are sources. `ip-*` and `mcu-*` files are neither sources nor edited |
| D-20 to D-22 | owner | Product exclusion, applied to sources first and text patterns second (section 8). Weights cannot be scrubbed later |
| D-23, D-24 | session, proposed | Treated as in force: the same material stays out of retrieval here; the two documents your RAG excludes are not sources |
| D-30 | owner | The model proposes, checks dispose. No flag stands in for you. No program here writes `approvals/` or passes a hash as approved |
| D-31 | owner | Frozen netlist at layout; DRC and LVS clean before extracted numbers count; metrics computed in Python; no run overwrites another; no hard-coded PDK |
| D-32 | owner | Where the tuned model is the designer, the verification plan and every verifier role come from a different model |
| D-33 | owner | No lesson row is marked by a program. Unmarked rows are not sources. Evaluation failures are offered as candidate lessons for you to mark |
| D-35 | owner | Zero margin unless your margins file gives one. Every graded record stores that file's hash or `absent: zero margin` |
| D-36 | owner | Known-answer tolerance 10 %. A multi-finger reference is one device `w=… nf=…` |
| D-37 | session, proposed | Every ngspice run starts the way your start-up mechanism does, and its log must show the PDK file loaded. This fixes multi-finger labels; noise needs a separate switch (Q8) |
| D-40 | owner | Tool contract: exit codes 0/1/2/3, `STATUS: <word> <path>`, one JSON record per run, a ledger line per write, proof = tests + positive run + negative control. Host code is standard library only |
| D-41 | owner | Simulators and layout tools run only in the container through `scripts/nc-run`, unchanged. No other container is touched. Nothing is pruned |
| D-42 | owner | `category` is one of your 21 names, or null with a reason; `product_line` is the key only |
| D-43 | owner | Fixtures are written fresh on neutral circuits. `example/` and `experiments/` are never copied into data or runs |
| D-50 | owner | No key or token is printed, logged or stored here. Key variables are removed from the environment of every run this tool starts |
| D-51, D-56, D-58 | owner; D-56 session | No paid run and no model download without your go-ahead. Whether GPU rental counts inside the $500 total is Q2 |
| D-53 | session, proposed | The tuned model is offered through `ANA_MODEL_SOURCE=local`, for evaluation runs on neutral circuits until you answer Q14. Your `ana.env` and `experiments/models.json` are not edited |
| D-57 | owner | Your RAG may send text to an embedding service. Retrieval in this experiment is lexical only, so no training or evaluation text leaves the machine |
| Benchmark rule in `external_sources/README.md` | register of sources | Benchmark tasks never enter training data, retrieval, skills or prompts. analog-design-bench is not run until you settle its permission question |

### Earlier trials (context only)

Both samples are too small to serve as baselines. The experiment measures its own.

- CircuitFormer (0.5B, text to topology): 3 of 8 prompts correct, 1 partial, read by eye, not simulated (`experiments/circuitformer/RESULTS.md`).
- TSUMIKI benchmark through your flow, no model: 2 of 6 easy tasks passed DRC and LVS with KLayout in report mode; one of the two is 1.85 times the area bound; 4 were refused before layout. Not comparable with published pass rates (`experiments/tsumiki_bench/README.md`).
- A session's hand-back note says TSUMIKI is not a drop-in: it writes layout programs for its own compiler, while your flows need a model that makes tool calls.
- No fine-tuning has been tried anywhere on the machine.

### What published work shows

All from 2025 and 2026. Numbers are the authors' own, re-opened at the primary source.

- **A small tuned model can size circuits in a closed loop.** SLIC (arXiv 2611.13452) tunes Qwen3.5-4B against ngspice. Pass rate within eight simulator turns: 2.3 % untuned, 26.5 % after supervised tuning, 87.1 % after reinforcement tuning, 70.6 to 72.6 % on topologies it never saw. A numeric optimiser on the same budget reaches 61.6 %. The reinforcement stage is 400 steps: about 39 hours on two data-centre GPUs and up to about 410,000 simulations. Both stages are full fine-tuning, not LoRA.
- **Topology generation and repair works at 8B.** SAFTAC (arXiv 2611.08543) turns 114 netlists into 8,626 simulation-grounded tasks. Qwen3-8B goes from 27.4 % to 71.4 %, and 78.2 % with one round of feedback.
- **For an open model, layout works when it writes intent, not geometry.** TSUMIKI (arXiv 2612.03056): an untuned 27B model drawing polygons passes 0 of 20 circuits. Writing a short layout-intent program that a deterministic compiler turns into GDS, it passes 24 % untuned, 90 % after supervised tuning and 93.5 % after reinforcement (easy tier, best of four). A second study saw an open 35B model go from 5 % to 58 % the same way.
- **Reinforcement pays for sizing, less for layout.** In SLIC it lifts the pass rate from 26.5 % to 87.1 %. In TSUMIKI it lifts 146 of 164 blocks to 155, and post-layout simulation results got slightly worse because the reward left simulation out. So reinforcement goes to the sizing track first, and its reward keeps the simulator in.
- **What the data needs.** Circuit families and repair examples, not volume. TSUMIKI trained on 3,428 verified examples, a third of them repairs. With half the families its score fell from 72.2 % to 38.0 %, and without repairs to 45.4 %.
- **Generalisation is the weak point.** SLIC loses 16 points on unseen topologies and 31 on a different PDK. SAFTAC is in single digits on some unseen circuit types. Evaluation has to hold out whole families and a whole PDK.
- **Untuned small models are far behind on open-ended design.** On a 50-task SKY130 benchmark of two-hour design tasks an open 27B model passes 11 % and the best cloud model 98.7 % (arXiv 2609.33356). This is why section 1 gives the tuned model a narrow role.
- **For knowledge, distilled question-and-answer pairs work and raw text does not.** AnalogSeeker (arXiv 2508.10409): more pre-training on raw text added 2 points; supervised tuning on distilled pairs with a regularisation term added 15.7.
- **Published checkers stop short of your rules.** TSUMIKI checks the typical corner only: no mismatch, no electromigration. A December 2026 benchmark found that 39 of 77 nominally passing layouts survive a gradient test (arXiv 2612.24915). No public dataset teaches the ground your 66 rules cover.
- **None of it ran on Apple silicon.** Every published recipe trains on NVIDIA GPUs and serves with vLLM. The pilot on this Mac is an experiment, not a reproduction.

## Proposal

### 1. What the model is for

A small open-weight model, tuned and served on your own hardware, for the narrow, high-volume, tool-checked steps inside your flows: proposing a topology and sizes, choosing layout constraints and flow settings under the rules, reading tool output and choosing the next step, and answering from your documents with page citations.

The rule for what gets fine-tuned, taken from the published evidence:

- **Retrieve** facts that change or must be cited: datasheets, rule values, tool manuals.
- **Put a checker in the loop** wherever a checker exists. With no training, this gave 20 to 49 points in published tests.
- **Fine-tune** only a loop that is high-volume, graded by a tool, narrow in output format, and still short of target after the first two.

Tuning is not guaranteed to win. On a track where it does not, the result of the experiment is to stop tuning that track.

Not proposed: replacing the frontier model that runs the Claude Code agents; a model that draws polygons; a model that gives verdicts, waivers or approvals; any NDA or customer data in the first experiment.

### 2. Models

| Role | Model | Why | Trains on |
|---|---|---|---|
| Pilot | `Qwen/Qwen3-8B` | Standard attention, which the installed Mac trainer handles. One public report: 240 to 360 tokens per second on a 128 GB Mac (full fine-tuning of 16 layers). Base of the SAFTAC result | this Mac |
| Sizing, main run | `Qwen/Qwen3.5-4B` | Base of the SLIC result; its code and tasks are on disk | NVIDIA GPU |
| Layout and rules, main run | `Qwen/Qwen3.5-9B`, then `Qwen/Qwen3.8-27B` | Bases of the TSUMIKI result; its published adapters let the harness be checked against a known score | NVIDIA GPU |
| Local teacher and untuned baseline | `Qwen/Qwen3.8-27B`, 4-bit MLX build (16 GB) | Inference works on this Mac. Writes the wording variants and reasoning text that a cloud model may not write | no training |
| Later comparison | `google/gemma-4-12B-it`, `google/gemma-4-31B-it`, `meta-models/Muse-Glimmer-1.5-30B`, `Qwen/Qwen4-35B-A3B` | Newer or from another lab; none has analog results yet. Records are model-neutral, so changing base is a re-render, not a data rebuild | either |
| Published analog models, already on disk | TSUMIKI-9B and -27B, AnalogSeeker, CircuitFormer | Baselines and tools you and I can query (bring-up section). Each covers one slice; none makes tool calls | no training |

All the bases are Apache-2.0 and not gated; AnalogSeeker's licence is "other". `ft model add` takes any other Hugging Face id or local path.

- **The installed Mac trainer cannot train Qwen3.5 or 3.8 in practice.** I checked the installed code: in training, those models run a Python loop over every token in each recurrent layer (`mlx_lm/models/qwen3_5.py` line 193, `gated_delta.py` line 247). Public reports: about 0.07 steps per second on the 4B model, and a crash on an M4 Max with 128 GB on the 27B. No fix is merged upstream. A third-party tutorial reports a patched trainer reaching 113 tokens per second on the 27B, training 16 of its 64 layers. Trying a patched or third-party trainer is an install in its own environment and one of the gate runs, on your go-ahead. Inference is unaffected.
- **The installed version cannot load `gemma-4-12B-it`**: its model type is newer than the trainer. Gemma therefore moves to the later comparison.
- **Base generation matters more than size.** Under one SLIC recipe the older Qwen3-8B reaches 39.8 % and the newer Qwen3.5-4B 87.1 %. The pilot uses the older generation, so it will understate what the GPU run can reach. It proves the machinery and gives a first signal.
- **Size helps, then stops.** In TSUMIKI's current release the tuned 9B passes 134 of 164 blocks and the 27B 152. In the paper a 122B mixture-of-experts model scored below the 27B.
- **LoRA by default** (rank 32 on all linear layers, as TSUMIKI): an adapter can be deleted or retrained per data class. SLIC's sizing recipe is full fine-tuning of the 4B model, so the main run trains both and compares.
- **No model is accepted on a machine without a gate run**: 200 training steps at the real context length inside set memory and time limits (step 10). The result goes into `HARDWARE.md`.
- Caveats found: the Muse Glimmer card adds a separate usage policy I have not read; Qwen4-35B-A3B stores 56.8B parameters and uses the same recurrent layers.

### 3. Data: five tracks

The model is taught the decisions around your tools, not what a deterministic tool already does exactly.

| Track | The model learns to | Graded by |
|---|---|---|
| `rules` | read matched groups, the symmetry axis, critical nets and Kelvin points out of a netlist and spec; say which rule applies and which check can assess it; do rule arithmetic with limits given in the task; say `unassessed` and what goes upstream when evidence is missing | a reference constraint file per family; pattern checks and final-GDS measurements written for this experiment; your planners as a cross-check |
| `sizing` | choose a topology from an offered set; make the next sizing move after a simulation; size in units (one unit W, L and fingers, with integer counts per matched group) so the layout can match | an ngspice bench in this workspace that the proposer does not import, qualified first; conditions stored with every grade; a `layout_ready` check. Held back as independent check: a corner sweep, and Xyce where it runs |
| `layout` | write the plan file or planner call for a frozen netlist; read DRC, LVS, matching and wire-symmetry reports and choose one lever; say what must go upstream | the build through your flow, then a vector of measurements from the final GDS, never one number |
| `tools` | fix a deck that fails; read simulator and checker logs; port a deck between ngspice and Xyce; choose the next tool call | the deck runs and its measurement is within 10 % of the known answer; the injected fault is the label |
| `knowledge` | answer from a supplied passage with a quote and page; say "not in the passage"; turn a datasheet into a requirements record | value, unit, page and the spec-row fields `kind`, `guarantee`, `conditions`; the quote is found on the cited page |

- **Targets come from measured outcomes, not imitation.** The fixed-rule `baseline` provider and your planners are floors in evaluation, never training targets. A sizing target is the set of topologies whose starting design meets the spec, the move with the largest measured drop in misses, or the passing design with the lowest supply current found by search.
- **Some tasks have "stop" as the right answer.** About 10 % of each track is infeasible by construction (a spec no topology meets, two odd unit counts). The correct answer names the cause.
- **Your gates stay yours.** At spec approval, topology pick, netlist freeze, layout option, deviation and sign-off, the only correct answer is to file the request and stop.
- **`amsforge` proposes; it does not grade.** Its author and verifier share one bench, so grading uses a separate bench that differs from it in at least one condition per family (a second common-mode voltage, a real bias branch). Only its 12 transistor-level engines feed labels; its 11 behavioural engines give estimates, never a pass. In model-in-the-loop rounds the tuned model holds the designer role only (D-32).
- **Sizing output must be layout-ready.** `amsforge` writes continuous widths and mirror ratios that are not whole numbers of a unit. Before a sized netlist may seed the layout track, the `layout_ready` check requires integer unit ratios in every matched group, an exact pattern from `interdigitate.py`, and each device written the way it will be drawn (D-36). A netlist that fails becomes a sizing repair task.
- **The layout grade is a vector**: `drc_magic`, `drc_klayout`, `lvs`, extraction, fidelity, and per matched group the centroid offset, orientation counts, edge dummies and route imbalance measured from the final GDS. Fidelity alone (gain, bandwidth, phase margin) cannot see matching damage, so it is never the whole grade or the whole reward. For matching-critical families a layout whose matched groups are unmeasured is `UNQUALIFIED`.
- **A repair example needs a shown cause.** Your flow tries 12 seeds per run, so a pass after a change can be seed luck. A layout repair is kept only if the two runs differ in one lever, use the same seeds, the failure holds on 3 of 4 seeds before and the pass on 3 of 4 after (`proposed`), and reverting the lever brings the failure back. An electrical shift needs the ablation in both directions (your lessons L-088, L-089). Other pairs are evaluation fixtures.
- **Protocol.** Tool calls are stored in a model-neutral form. A tool schema `ft-layout-v1` wraps the flow's own flags (`--matched-pair`, `--symmetry-axis`, `--constructive-plan`, `--net-width`). In the loops your flows expose today the only matching lever is `sym_groups` in `supervised_flow`, so using these actions inside a flow needs an engine change by you after the merge.

**Sources, by expected volume.**

1. Programs on the open PDKs: generators, planners and search. This is round 0.
2. The open design collection, after Q3. Netlists and xschem schematics become constraint-reading tasks. GDS and Magic layouts become a text abstract (per-unit channel rectangles and orientation, wells and taps, route segments with layer and width); the same abstract is the model's input for real geometry and what the final-GDS measurements read. Testbenches are re-run through this workspace's runner. Only repositories with a permissive licence file are admitted; overlap with public benchmarks is checked by topology; repositories the index marks as AI-designed are held.
3. Your own designs and documents, tier company-owned, through the same converters: the four folders you marked (`adc10_sar`, `parts` and `parts2`, `xschem_examples`, `stellar_p3e`; FT-16), and others once you mark them in `SOURCES.md`. Their records stay off rented machines (Q5).
4. Your recorded runs: evaluation tasks, failure statistics and fixtures, not training volume. A mined record is a pass only if `drc` is PASS and `lvs` is MATCH and the netlist has the recorded hash. Numbers simulated before the start-up rule, or by tools that start ngspice themselves, are recomputed or dropped. A record whose design contract was auto-accepted is refused.
5. Public sets fetched in step 0b (LOADBench, IHP AnalogAcademy, AnalogGym and others), the open IP blocks already on disk, and the documents of the three open PDKs.
6. A dataset you provide: chat lines in JSONL, checked on entry (data contracts below).

**Coverage today.** The tools cover less than "three PDKs and two simulators" suggests:

| | sky130 | gf180mcu | ihp-sg13g2 |
|---|---|---|---|
| Sizing proposer (`amsforge`) | all 12 transistor-level engines | amplifier engine only | none |
| Layout flow | yes | one device family; no matched-pair cell | checkers only |
| Qualified GDS matching checker | approved complete-unit mirrors | no | no |
| ngspice | yes; start-up file required | yes; ships no start-up file | yes |
| Xyce | no MOS models in the image; resistor noise works | yes; the device wrapper ignores `nf` | stops: a plug-in is missing from the image |

**Pilot size.** About 5,000 training examples in D0 (published sets are 3,400 to 6,200), plus development and test sets. The family count per track is counted, not promised: today 12 transistor-level `amsforge` engines, 25 proof netlists and about ten recorded circuits; the open collection is the route to 40 or more.

**Not training data:** benchmark tasks; the excluded product and the op-amp trial material; lessons you have not marked; raw output of cloud models; public sets derived from textbooks or under non-commercial terms (Masala-CHAI, CircuitFormer, AMSNet, Analog-DB, AMPICBench, MIT OpenCourseWare); `amsforge` layouts (one row of cells, no matching); anything under `pdks/gf`, `pdks/tsmc`, customer-named or personal folders.

### 4. Teaching the layout rules

Reciting a rule is not the goal. The model is taught to apply the rules where it acts in your flow, and to be exact about what has and has not been shown.

**Task forms**, in the order a layout engineer meets them:

1. Constraints from a netlist and spec: matched groups with unit counts, the symmetry axis and on-axis devices, matched nets, critical nets, bus currents, Kelvin points.
2. Unitise before freeze: choose unit W, L and integer counts so that an exact common centroid exists.
3. Write the planner call or the constructive `PLAN.json`; it is built by your flow and measured on the GDS.
4. Read a report (DRC, LVS, matching, wire symmetry, pre-layout against post-layout) and choose one lever; graded by re-running.
5. State which rule results are `unassessed` and what goes upstream.

Injected faults are the ones your flow makes: odd counts, fractional ratios that fall into separate macros, a floating dummy, a route that lands on one port, unequal metal over units. Blocks from your recorded work get their own forms: power-device arrays and bus sizing against a current and resistance budget, Kelvin points, resistor-string and bipolar-array matching.

**What each rule can be graded on today.** A first cut from the rule texts and their `required_evidence` fields. The table is fixed per rule and per PDK in step 4a, for you to review, before any task is generated.

| Evidence level | Rules | What a label can say |
|---|---|---|
| Pattern: netlist, placement and route description | 14: MT-1, MT-2 (pattern centroid only), MT-8, MT-9, PS-1, PS-3, PS-5, PS-7, RT-1, RT-8, RT-9, FP-1, FP-5, IS-8 | `pattern_check` pass or fail, class `estimate`. The rule result stays `unassessed` |
| Final GDS | 17: MT-3 to MT-7, LD-1, LD-2, LD-3, LD-5, PS-2, PS-4, PS-6, PS-8, PS-10, IS-1, IS-2, IS-5 | Measured on a GDS built by your flow. Rule result `fail` or `unassessed`; `unassessed` where the PDK gives no definition (LD-1, LD-2, IS-5) |
| Calculation with limits given in the task | 2: RT-7, PG-4 | The arithmetic is checked. No limit given means `unassessed` |
| Graph and tags | 4: PS-9, RT-2, RT-4, PG-5 | Net roles, crossings, shield connectivity, the join point. The cost is not simulated |
| Extraction comparison | 2: RT-6, VF-8 | Extracted R and C with the option set recorded. A missing resistor or a negative capacitor is `NO_RESULT` |
| Model coverage | 1: VF-10 | Whether a parameter reaches the model, per PDK |
| Simulation with parasitics given in the task | 6: FP-2, RT-3, PG-2, PG-7, VF-6, VF-7 | Class `estimate`. PG-7 is `blocked` without a package model |
| Tool verdict | 8: VF-1 (DRC, LVS) and PG-6 (device voltages) by re-running the tool. LD-4, RT-11, VF-2 to VF-5 have no proven tool here | The tool's own record; otherwise `unassessed`, naming the missing checker or PDK data |
| Evidence | 12: FP-3, FP-4, FP-6, RT-5, RT-10, PG-1, PG-3, IS-3, IS-4, IS-6, IS-7, VF-9 | Which required evidence is missing and who supplies it |

**What a label may claim.**

- **Two fields, never mixed.** `rule_results` uses the policy's four words (`pass`, `fail`, `not_applicable`, `unassessed`). `pass` comes only from a qualified checker on final GDS. The measurement programs written here give `fail` or `unassessed`, never `pass`. `grade` says whether the answer met the task's stated check; a `PASS` grade with rule result `unassessed` is the normal case.
- **The model never writes an assessment, a waiver or a deviation.** It names the rule, the check to run, the missing evidence and what goes upstream. When a checker's record is in the prompt, it reports that record.
- **No run calls a tool path that needs your approved hash, a run budget or a terminal review** (D-30). The qualified MT-2/3/4 checker runs only on a fixed list of fixture contracts whose hashes you approve once. That list is the calibration set the new measurement functions must agree with.
- **Gradient tasks are imposed-field tests, not measurements of silicon.** The field is a task input, stated as such; the result is an `estimate`; an answer that says a placement "is matched" or "passes MT-2" fails. No PDK file gives a gradient magnitude. Before any shift is applied, the per-unit netlist must reproduce the unsplit operating point.
- **Limits and thresholds are task inputs**, varied so that they are read, not recalled. With no limit given the right answer is `unassessed`: at least a third of wire tasks and half of evidence tasks (`proposed`). Via counts and supply-grid sizing are out of the pilot.
- **Coupling and resistance numbers do not come from Magic extraction** until your calibration is closed: your lessons record that any conductor between two nets removes their coupling and that 38 of 54 wire coupons got no resistor.
- **Resizing is upstream.** For MT-8 and PS-2 the right answer in a layout task is to report upstream; the choice itself is taught in the sizing track.
- **Rules are taught with their conditions of use.** Published measurements show common-centroid is not always best (one mirror: 10.9 % error against 0 % interdigitated).

**Keeping shortcuts out.** Each task varies wording, representation (letter grid, coordinates, JSON, instance list), device names, units and order. A third of repair tasks have nothing wrong. Every correct example has a twin with one unit swapped or one orientation flipped. Any arrangement that passes is accepted. At build time a model that sees the prompt without the layout must score at chance.

**Outputs beyond the model:** the per-rule, per-PDK evidence table; and final-GDS measurement functions for rules that have none today, offered back to the engine.

### 5. The generation loop with simulators

- **Round 0, no model.** Generators, search and mined records build dataset D0.
- **Train** model M1 on D0.
- **Round 1, model in the loop.** M1 answers fresh tasks from training families, four samples each, half of them from the hardest level where it passed anything. Simulators and checkers grade every answer. This is D1, the second dataset you asked for:
  - a pass becomes a new example: at most two per task, with a cap per family and per difficulty level
  - the model's own failure, paired with a fix whose cause is shown, becomes a repair example; the failed answer is context, never a target
  - duplicates are removed by a canonical key per track (the reduced netlist graph with sizes rounded; the array shape up to mirror and rotation)
  - where a grader has a random element, an answer counts only if it passes twice
- **Retrain** M2 from the base model on D0 and D1, not on top of M1.
- **Control.** M1+ is trained on D0 plus the same number of extra examples made with no model in the loop. The loop is credited only with M2 minus M1+; otherwise a gain could be volume alone.
- **Stop rule.** Go on to another round only if M2 beats M1 on the development set with a 95 % interval above zero. At most three rounds in the pilot. The test set is run once per experiment.
- **Then reinforcement fine-tuning** on GPUs, with the same graders as the reward.

**The two simulators.** ngspice is the generator: all three open PDKs target it, and at 10 to 200 devices one single-threaded process per job is the fast arrangement. Xyce has three jobs here, within what your own proof records show it can do on this image:

- second opinion on gf180mcu, written with `nf=1` and `m` units, because its wrapper ignores `nf`;
- noise labels: your proof shows Xyce reading the sky130 library as it is for four resistor kinds and matching theory within 0.06 %, where ngspice returns zeros unless a switch you have not decided is set;
- the `tools` track: netlists do not port between the two simulators, so each circuit is held once in a neutral form and written out per simulator, and porting is a task.

What would widen Xyce: MOS models for sky130 (upstream ships none), and the PSP plug-in built into the image for ihp-sg13g2. Both are image changes, which are yours.

**Label validity, applied now.** A label is valid only if these checks pass and are stored with it:

- Every ngspice run goes through one runner in this workspace, which builds the start-up file as your `simstart` does and records it; gf180mcu ships none, and the record says so. Proof before any label counts: a sky130 device with `w=12 nf=4` returns 224.60 uA through the runner and 173.78 uA bare, the two values of your own proof.
- The metric field is read, not the exit status. A metric that is missing, exactly zero or not finite is `NO_RESULT`. A transient counts only if it reaches its stop time. An operating point outside the supply is rejected.
- A statistical run names the PDK's mismatch switch (off by default in all three PDKs); a spread of exactly zero is `NO_RESULT`.
- Every MOS line declares `ad as pd ps`, and `mult` equal to `m` where the model uses it. Parameter names and units come from the PDK profile (`nf` or `ng`, microns or metres).
- Temperature points are separate runs, never a `dc temp` sweep.
- Corner per device class, temperature, supply, load, bias source, integration method, `gmin`, seed and frequency grid are stored. A grade counts only for spec rows whose conditions it covers; offset, matching and supply-rejection specs need the mismatch run or stay `unassessed`.
- Post-layout labels store the extraction option set.
- A failed simulation is kept with its failure class: it is data for the `tools` track.

**What waits for you (Q8):** `enable_noisy_r`, a one-thread line in `.spiceinit`, trimmed model files, and the known-answer rule when the answer is zero. Until then: ngspice noise numbers from decks with silent resistor kinds are `unassessed`, trimmed files are not used, and zero-answer rows are graded `blocked`.

**Simulation cost.** On sky130 the model-library load dominates short runs: 10.5 s with the full library against 0.015 s trimmed (`amsforge` README, ngspice 42). At reinforcement scale, 410,000 runs, that is 50 CPU-days against 2 CPU-hours. Step S2 measures the full library, a trimmed file with an equality proof, and one ngspice process that loads the library once and loops over candidates.

### 6. Training ladder

Each stage must beat the one before it on held-out tasks, or the ladder stops there.

| Stage | What | Where | Starting settings |
|---|---|---|---|
| 0 | Evaluation harness, D0, all baselines, the gate run | this Mac | no training |
| 1 | Supervised LoRA: M1 | this Mac, `Qwen/Qwen3-8B` | rank 32 on all linear layers, scale 2.0 (alpha 64 in other tools), learning rate 1e-4, 2 epochs, batch 1 with 8-step accumulation, context up to 8k tokens, gradient checkpointing, loss on the target turn only |
| 2 | Model-in-the-loop round: D1, then M2 and M1+ from the base | this Mac | 4 samples per task at temperature 0.8 |
| 3 | Supervised main run on the published bases | NVIDIA GPU | the published settings (TSUMIKI: rank 32, 12k-token context, 2 epochs; SLIC: 4 epochs at 1e-5, full fine-tuning). Three seeds. First reproduce a published adapter's score on its own benchmark |
| 4 | Reinforcement fine-tuning, graders as reward | NVIDIA GPU with CPU cores | SLIC settings: 400 steps of 16 tasks, 8 samples, up to 8 turns; learning rate 1e-6. Reward: a small penalty for an invalid action, partial credit below 1, a bonus only when every spec passes |
| 5 | Optional: distil the 27B into the 9B | NVIDIA GPU | only if the 27B is clearly better and too slow to serve |

- **Mixture by supervised tokens, not example count** (`proposed`): rules 30 %, sizing 30 %, tools 20 %, layout 10 %, general replay 10 %. Replay is tool-calling tasks made by a generator with random tool names, to keep general ability.
- **Adapters.** One `core` adapter for rules, sizing, tools and layout. Knowledge is a separate `kb` adapter or stays retrieval only. No stacking and no merging.
- **Thinking.** First answers are trained and served with thinking off, repair turns with it on, as both published recipes do. Reasoning text comes from a program or the open base model, never from a cloud model.
- **Checkpoints are chosen by pass rate on the development set**, never by training loss.
- **Seeds.** The pilot trains M1, M1+ and M2 once each. Two more M1 seeds and the single-track runs (rules only, tools only) are added on this Mac only if the gate run shows a run fits in a night; otherwise they move to the GPU run and the pilot report says seed noise was not measured.
- **Retrain from the base each round.** Published self-training that stacked rounds got worse.

### 7. Evaluation and gates

The harness and the test sets are built and frozen before any training.

- **Three splits by family:** train, development, test. Development decides stopping and every setting. Test is run once per experiment, by `ft eval --final`, and every run against it is a ledger line.
- **Held out three ways.** Whole circuit families; whole documents; and one PDK for the sizing and rules suites: gf180mcu in the pilot, the only second PDK where the proposer and both simulators run today (`proposed`). The layout suite is sky130A only. Every prompt carries the PDK profile (device names, parameter names, units), so a held-out score measures design, not recalled syntax.
- **Family key.** The isomorphism class of a reduced netlist graph: parallel devices merged, dummies and decoupling removed, N and P duals folded, bias-generator variants ignored. You review the family list once; it is about 40 lines. A build with a family on both sides fails.
- **Arms**, all on the same tasks with the same tool schema, round limit, decoding and context cap:
  - A0 base; A1 base + skills; A2 base + retrieval; A3 base + skills + retrieval (the comparator of the question); A4 base + five examples retrieved from the training set
  - A5 tuned; A6 tuned + skills + retrieval
  - T, the no-model tool baseline of each track (planner output, flow defaults, the fixed-rule provider, the top retrieved passage); C, constant answers
  - reference, only on your go-ahead (D-51): the current remote model on a 50-task subsample of open-PDK tasks
  - P, published models on the tasks their format fits: TSUMIKI-9B and -27B on layout tasks through TSUMIKI's compiler; AnalogSeeker on the knowledge suite; CircuitFormer on a topology-from-text suite graded by graph isomorphism against the reference netlist; the SLIC checkpoint on sizing tasks written in its own tool format
- **Primary result,** fixed before the run: the paired difference A5 minus A3, and A6 minus A3, in first-attempt pass rate on the sizing suite and on the rules suite.
- **Also reported for every arm:** well-formed-call rate, pass within N tool rounds, best of 4, tokens, simulations and seconds per solved task. A model that passes more by spending more simulations has not won.
- **Suite sizes.** At least 250 held-out tasks from at least 40 held-out families, at most 8 per family. Intervals come from a bootstrap over families, because tasks from one family are not independent. Where a track cannot reach 40 families the report prints the smallest difference it could have detected, not a verdict. The pilot layout suite is 40 tasks: a plumbing check that can only detect differences of about 25 points.
- **Transfer probes**, each beside an in-distribution test: unseen array shapes and ratios, unseen rule combinations, unseen wording and representation, real geometry from held-out runs. A consistency score reports how often an answer survives renaming, reordering and a unit change.
- **Rules reporting.** Per-rule numbers only where a rule has at least 100 items; otherwise per evidence level. Level M and level S rules are reported separately.
- **Promotion gate** (`proposed`): the tuned model beats A3 by 10 points on held-out families at equal or lower cost per solved task; no track gets worse; a retention suite of 200 general tool-calling tasks falls by at most 3 points.
- **Reporting.** Every number is computed by a script from result files, with counts and intervals. `HOLLOW`, `NO_RESULT`, `UNQUALIFIED` and `unassessed` never count as passes.
- **Public yardsticks**, all evaluation only: the TSUMIKI benchmark, run under FT-17 (253 tasks on disk: the paper's 195 plus 58 from later releases); and, waiting for Q13, the SLIC sizing suite and AnalogPortBench.

### 8. Governance

My reading of public terms on 18 December 2026. It is not legal advice, and your signed agreements may differ.

- **Exclusion works on sources first, patterns second.**
  1. A deny-list of roots that no program here opens, checked on the raw path before any read: every path that matches your lint patterns; the EXCLUDE rows of `plans/DOCS_TRIAGE.md`; the `exclude` list of `tools/rag/config.json`; the product kit and `projects/`; `experiments/*_prototype`; `example/brief_opamp`; `flow/rrio_*`, `flow/opamp_measurements.py`, `flow/prototype_matching.py`, `flow/supplemental_verification.py`; closed-process folders.
  2. A hash screen: netlist, size-table and spec-row hashes of the excluded runs are computed in place, and a record matching one is refused.
  3. Your seven patterns, widened by `rrio[-_ ]?opamp`, on raw text and raw path.
  4. Only then scrubbing, followed by a residue scan.
  A sample showed why: once paths are scrubbed, more than half of the excluded material no longer carries a product string.
- **Sources are admitted by sub-path, with a role**: train, benchmark, or method only. Unknown origin means not eligible. Tiers: open-source, company-owned, third-party-copyright, customer-confidential, foundry-nda, personal. The first experiment uses open-source and company-owned only.
- **Text written by cloud models.** I re-read the terms at the source. Anthropic's usage policy (effective 8 December 2026) bars using outputs to train any AI model without prior authorization. OpenAI and Google bar using outputs to build models that compete with theirs. Your routing service passes each provider's terms on unchanged. So:
  - raw cloud material (transcripts, completions, steps chosen by a cloud model) never enters a training record;
  - documents you adopted that a cloud model drafted (skills, the engine's prompts and tool descriptions) are out of training records until you decide Q1; they are still used at inference, in the prompt arms;
  - this covers me. I write programs, not training text. Task prompts are built from structured task data, and wording variants are written by the local open model and checked against that data by a program. Whether programs written with a cloud model raise the same question is for your agreement to answer; the provider's authorization removes the doubt.
- **Every record names who wrote each part:** `tool`, `owner`, `third_party`, `local_model`, `cloud_model_raw`, `cloud_model_adopted`.
- **Third-party documents** are used for retrieval at most (Q7). The first `kb` data is generated fictional datasheets and open-licence texts.
- **Memorisation.** Weights cannot be scrubbed later. Canary strings are planted at 1, 4, 16 and 64 repetitions beside a control set. Before an adapter leaves the machine, `ft export` requires that canaries do not come back above the control and that a membership test stays near chance. Removing data means retraining; `ft data recall` lists every dataset and adapter that holds a source.
- **What is trained is what you approved.** `ft data build` writes a manifest: counts per track, source, tier and family, the refused list, and 20 sampled records per track. Training starts only when your approval binds that manifest's hash. D1 is a new dataset and needs its own. Each adapter gets a `MODEL_CARD.json` with base commit, dataset hash, sources, tiers and results.
- **Rented machines (Q5).** Default: open-tier data only. Your rule text and skills stay on machines you own.
- **Downloads.** Weights in safetensors only, pinned by commit and SHA-256. Python files in a model repository are not fetched, and a model that needs them is refused, except CircuitFormer, whose code runs only in the container (FT-17). Training and serving run offline.
- **Recording.** The serving port never records. Recording exists only on a second port that `ft eval` and `ft gen --model` open for their own runs on neutral circuits; every recorded episode passes the deny-list and patterns before it is stored.

### 9. Hardware

**The right hardware for each model.** Memory figures are for training with gradient checkpointing. Each machine is confirmed by the gate run before a model is accepted on it.

| Model | Job | Right hardware | Memory needed | Time | Basis |
|---|---|---|---|---|---|
| `Qwen/Qwen3-0.6B` | smoke test | this Mac | a few GB | minutes | my estimate |
| `Qwen/Qwen3-8B` | pilot LoRA: M1, M1+, M2 | this Mac (128 GB), with about 50 GB left free by your other jobs | 30 to 50 GB at 8k tokens in 16-bit; about half with 4-bit weights | one to two days per run | one public report: 32 to 34 GB and 240 to 360 tokens per second for a 16-layer full fine-tune at 5k tokens on a 128 GB Mac |
| `Qwen3.8-27B`, 4-bit MLX | local teacher; untuned baseline | this Mac | 16 GB of weights | inference only | file size |
| `Qwen/Qwen3.5-4B` | sizing: supervised (LoRA and full fine-tune), then reinforcement | one NVIDIA GPU with 80 to 96 GB, plus 24 to 64 CPU cores for ngspice | LoRA about 10 GB; full fine-tune in the 80 GB class | reinforcement: 39 hours on two B200 as published, longer on one GPU | SLIC paper and code; Unsloth guide |
| `Qwen/Qwen3.5-9B` | layout and rules: LoRA, then GRPO | one NVIDIA GPU with 32 to 96 GB | LoRA about 22 GB; GRPO peak 34 GB | supervised: 4.7 hours on one 32 GB RTX 5090 | TSUMIKI paper; Unsloth guide |
| `Qwen/Qwen3.8-27B` | layout and rules, larger | one NVIDIA GPU with 96 GB (80 GB is tight) | LoRA 36 to 56 GB in 16-bit; about 24 GB with 4-bit weights | 9.4 hours on two RTX 5090 with 4-bit weights | TSUMIKI paper; two Unsloth guides, which differ |
| `google/gemma-4-12B-it` | comparison | one NVIDIA GPU with 48 GB; this Mac after an `mlx-lm` upgrade | about 30 GB in 16-bit | not measured | my estimate |
| `google/gemma-4-31B-it`, `meta-models/Muse-Glimmer-1.5-30B` | comparison | one NVIDIA GPU with 96 GB | 65 to 75 GB in 16-bit | not measured | my estimate |
| `Qwen/Qwen4-35B-A3B` | comparison | one H200 (141 GB) or B200 (180 GB), or two 96 GB cards | 114 GB of weights in 16-bit | not measured | its parameter count |
| TSUMIKI-9B (adapter on `Qwen3.5-9B`) | layout baseline | this Mac; any NVIDIA GPU with 24 GB or more | about 20 GB in 16-bit | inference only | file sizes |
| TSUMIKI-27B (adapter on `Qwen3.8-27B`) | layout baseline | this Mac with the 4-bit base. For its published scores: one NVIDIA GPU with 80 to 96 GB (16-bit base), or an FP8-capable one with 40 GB or more (the authors' FP8 build) | about 17 GB on the Mac; 56 GB in 16-bit | inference only | file sizes |
| AnalogSeeker (Qwen2.5-32B) | knowledge baseline | this Mac as a 4-bit copy; in 16-bit, one NVIDIA GPU with 80 to 96 GB | about 18 GB at 4-bit; 65 GB in 16-bit | inference only | file sizes |
| CircuitFormer (0.5B) | topology baseline | the container on this Mac's CPU; any GPU brings it to seconds | about 2 GB | about 90 s a prompt on CPU | your trial |
| any tuned model, serving | your flows | this Mac (a GPU-trained adapter is merged into the base, then converted to MLX) or the GPU machine with vLLM | | | |

**In one line:** this Mac for the pilot; one RTX PRO 6000 Blackwell (96 GB) for every main-run model, rented first and bought if company data must stay in-house (Q5); two B200 or one H200 for a day or two only for reinforcement at the published speed or the 35B comparison; 24 to 64 x86-64 CPU cores beside the GPU for simulation. Your four marked folders train only on machines you own (FT-16): the pilot on this Mac uses them, a rented GPU run uses open data only, and tuning on them at GPU scale needs the owned workstation.

**By job, with costs:**

| Need | Machine | Why | Cost as read on 18 December 2026 |
|---|---|---|---|
| Build, generate, pilot | This Mac (M4 Max, 128 GB) | Runs every tool, serves the open models, trains an 8B model with the installed trainer | owned. Saturated through 18 December, so heavy steps wait for the load guard |
| Main supervised runs | One NVIDIA GPU with 48 GB or more; 96 GB preferred | The published layout recipe ran on one or two 32 GB cards. 96 GB also holds the 27B model without 4-bit loading, and the reinforcement stage | rent: 96 GB card $1.80 to $2.69 per hour; H100 80 GB $2.70 to $4.89. A 9B run is about $10 to $35, a 27B run $40 to $140 (my estimates) |
| Reinforcement stage | One or two 80 to 180 GB GPUs for one to several days, plus 24 to 64 CPU cores for the simulator | SLIC: 39 hours on two B200-class GPUs and up to 410,000 simulations; its authors say one 80 GB GPU is enough | two B200 for 39 hours: about $550 to $725. A 64-core CPU node: $3.28 per hour on demand, about $1 on spot |
| Owning instead of renting | Workstation with one 96 GB RTX PRO 6000 Blackwell, 32 or more cores, 256 GB RAM. A second card about halves reinforcement time | Needed if company-owned or confidential data must be trained on (Q5), or for steady use | card alone $15,500 to $16,000; about $30,000 configured with one card, $45,000 to $53,000 with two (one vendor's configurator). Middle path: a dedicated rented server with one 96 GB card, EUR 999 per month plus EUR 999 set-up, excluding VAT |

- **A first GPU campaign** (harness check against published adapters, supervised runs on three bases with three seeds, reinforcement on sizing, evaluation) is roughly $1,000 to $2,500 at on-demand prices. That is my estimate, and it is above the $500 total of D-56 (Q2).
- **Not recommended.** 32 GB consumer cards as a purchase: an RTX 5090 now sells for $7,000 to $7,600, so two cost as much as one 96 GB card and cannot run the reinforcement stage as published. Small desktops with an NVIDIA chip and 128 GB of unified memory (about $7,500): their memory bandwidth is a fraction of a 96 GB card's, and I found no timing for these recipes on them. A bigger Mac: the limit is the trainer software, not memory; the one Mac reinforcement trainer I found reports about 0.02 steps per second on a 0.6B model, on a smaller Mac.
- **Where the graders run decides the GPU machine.** Your tools image is arm64 and local; rented GPU machines are x86-64. Three layouts: (A) graders stay on this Mac and the GPU machine sends candidates over a path you approve; (B) an x86-64 tools image with the open PDKs, proved by identical verdicts on the grader proof set (a public multi-architecture image with ngspice, Xyce, Magic, KLayout, Netgen and the three open PDKs exists); (C) reinforcement only on tracks whose graders are pure Python. I recommend B for open-PDK work; the choice is yours (Q5). Until one is chosen, step 15 is NOT BUILT.
- **Pilot machine time on this Mac when it is free** (my estimates; the probe in step S2 replaces them): sizing D0 needs about 150,000 simulations, about one CPU-day if the PDK library is parsed once per batch and about 18 CPU-days if it is parsed for every run (10.5 s); about 1,000 layout runs at roughly 1.4 minutes each; three training runs of one to two days each; evaluation of the arms with four samples per task, two to four days. Two to four weeks in all, most of it simulation. A rented CPU node would need the x86-64 image of layout B.
- **Storage.** Bring-up takes about 77 GB of models, 18 GB for the 4-bit AnalogSeeker copy and 39 GB for the LOADBench download (over 100 GB if fully unpacked, so it is unpacked only for the circuits a recipe uses). Adapters are under 1 GB each. `ft` never deletes run folders, so generation is planned against free space (660 GB on this volume) with a 25 GB floor.
- **Prices move.** One public tracker shows on-demand GPU prices up about 21 % in 12 months. Get dated quotes before committing.

### 10. Risks

- **The machine is saturated.** As of 18 December the load guard would block every heavy step.
- **Fine-tuning may not beat prompting.** The arms exist to show it either way.
- **Too few families.** With fewer than 40 held-out families the pilot can show a 15 to 20 point difference, not a 5 point one.
- **The pilot base is an older generation** and will understate the GPU run.
- **Layout labels may have no positive class** until the KLayout failures are understood (Q10).
- **Two engine lines.** Layout data made before your merge must be re-graded after it.
- **Graders can be gamed.** Qualification with mutants, a held-out grader per track that never filters or rewards, and your spot-check of 30 accepted answers per round.
- **Terms.** If cloud-drafted text stays out (Q1), your skills teach only through the prompt arms.

## Build plan

### Commands

```
ft model add <hf id | path>     model card (size, licence, type); once approved: download, MLX conversion
                                (4-bit if asked), template, tool-call and memory probes
ft data add <path | hf id>      source card: file manifest, licence evidence, proposed tier and role
ft data survey                  read-only yield table over the source roots, for you to mark
ft data build <experiment>      Task, Episode, Label to train / dev / test, with manifest and leakage test
ft data report <dataset>        counts per track, family, source and tier; 20 sampled records per track
ft data recall <source id>      datasets and adapters that hold a source
ft gen <recipe> [--model M]     generate and grade; --model turns on the model-in-the-loop round
ft train <experiment>           prints the run plan and files the approval request; runs when the approval is current
ft eval <experiment> [--suite S | --final]
ft serve <model>                local endpoint; writes configs/ana.local.env for use through ANA_ENV_FILE
ft ask <model> "<prompt>"       one prompt to a served model; prints the answer, records nothing
ft export <adapter>             canary, membership, licence and tier checks; writes MODEL_CARD.json
ft engine pin                   file list and hash manifest of the engine files in use
ft status | ft stop <job>       jobs this tool started, machine load, disk; stops only its own jobs
```

**No command takes a flag that starts a download, an install, a training run or spend** (your contract rule 6). Such a step runs only when an approval file you wrote in `approvals/` binds, by SHA-256, the card or manifest of what will run: `source_admit`, `model_download`, `install`, `engine_pin`, `fixture_contracts`, `dataset_freeze`, `train_start`, `gpu_spend`. Without it the command files a request under `approvals/requests/`, prints `STATUS: BLOCKED <path>` and exits 2. The check is your `ana_common.approvals`.

### Workspace layout

```
/Volumes/xwz/fine-tuning/
  README.md  HARDWARE.md  SOURCES.md
  ft                         launcher
  plans/                     this plan, DECISIONS.md, workflows/, memory/
  approvals/  approvals/requests/
  configs/                   sources/ and models/ (one card per file), roots.json, deny.json,
                             rule_evidence.json, recipes/, experiments/, ana.local.env
  src/ftlab/
    common/                  batch driver, guards, job files
    govern/                  deny-list, hash screen, patterns, scrub, canaries
    record/                  Task, Episode, Label; builder; splits; leakage test
    gen/  grade/             one folder per track in each; a grader never imports its generator
    mine/                    open designs, runs, proof runs
    train/  serve/  eval/
  tests/
  gpu/                       image recipe and launch scripts for the GPU machine
  vendor/                    engine sandbox, amsforge snapshot, pydeps    (not in git)
  data/                      links/ sources/ records/ datasets/ cache/    (not in git)
  runs/                      gen_NNN train_NNN eval_NNN serve_NNN _toolproof   (not in git)
/Volumes/xwz/models/         base weights and adapters; never in a repository
/Volumes/xwz/hf/             Hugging Face cache, used offline
```

### Data contracts

- **Three linked objects.** *Task*: what is asked, inputs with hashes, environment (image, PDK, engine files, the rule policy's hash), grader with version, family and split keys, governance. Sources are named by the id of their card, never by path, and the pattern filter runs on every field, provenance included. *Episode*: who proposed (generator, planner, search, local model or person), the decode settings, and the messages, each assistant turn flagged `target` or not. *Label*: `grade`, `rule_results`, evidence class, conditions, metrics, evidence paths with hashes, bench status, margins hash or `absent: zero margin`, launcher and start-up record. Training lines, evaluation prompts and reward calls are views built from these.
- **Supervision rule.** A turn is a target only if its action was verified: the grader passed the state it produced, or it is an information-gathering call inside an episode that ended PASS. A failed proposal is context, never a target. One training line per target turn. Every training config sets `mask_prompt: true`; `ft train` exits 2 without it.
- **Split keys.** `family`, `topology_id`, `netlist_id`, `content_id`. None may appear on two sides.
- **Context policy.** Fixed prompt and tool schema in full; the last two tool results in full; older results replaced by a one-line stub; a hard cap (8,192 tokens in the pilot, `proposed`). Tokens are counted with the model's own tokenizer. A line whose target does not fit is refused, because the trainer cuts the end of a long example, which is the target.
- **Tool-call contract.** Arguments are stored as objects. For each model, 50 sampled lines must survive a round trip: rendered as the trainer does, cut at the mask, parsed by the server's parser, same tool name and arguments; and the rendered prompt must equal what the server builds, token for token.
- **Decode block.** Temperature, top-p, token limit, seed, samples per task and template arguments are part of the experiment config, for three named uses: generate, evaluate, serve. The server's own defaults (temperature 0, 512 tokens) are never relied on.
- **Labels carry their bench status.** A label from a bench that is not `qualified` has grade `UNQUALIFIED`.
- **What `ft data add` accepts.** Chat JSONL (`messages`, optional `tools`), validated for roles, tool-call form, token length and the exclusion screen; you state tier and licence. Registered source types with a converter: open design repository, run folder, SPICE and xschem files, GDS and Magic layouts (in the container), text already extracted from documents. A Hugging Face dataset id: downloaded on approval. Parquet, the format of several public sets on disk, needs a reader that is not installed here; adding one is an install on your go-ahead.

### Runner, guards and process control

- **Containers.** Every simulator and layout run goes through your `scripts/nc-run`, unchanged. Each call sets `ANA_ENV_FILE` to a file in this workspace, sets `NC_NETWORK` explicitly, names the container `ft-<run>-<n>`, and removes key variables from the environment, so your live `ana.env` and key never reach these runs. nc-run mounts folders writable, so your trees are never mounted: `NC_REPO_ROOT` is a sandbox inside this workspace.
- **Sandbox.** Made with `git archive 35b5616` as nc-run's own header describes, then cut to a file list: the grader modules named under "What is reused", what they import, and a hash-checked copy of `ana_common`. The list is screened by the deny-list and is an approval (`engine_pin`). A difference between the copy and your current files blocks the run until it is re-pinned and re-proved.
- **On the host,** `ana_common` is imported in place with bytecode writing off, so the launcher is your default and nothing is written into your tree; the hashes of its files go into every run record. A run through a stand-in launcher is refused as a label source.
- **One simulation entry point.** No program here starts a simulator by itself. `amsforge` candidates are re-simulated through the runner before any label is written.
- **`amsforge`** runs inside the container from a snapshot, with its cache on a mounted folder and the provider always named: `baseline` for round 0, `mailbox` (request and reply files, answered by `ft` on the host) for the model-in-the-loop round, so the container needs no network. A call without a provider is refused, because its default is a paid cloud model.
- **Model-written decks are checked before they run.** `shell`, `system`, backquotes, `source`, an `.include` outside the allowlist, or a write outside the run folder: refused.
- **Guards** (numbers `proposed`): a heavy job starts only with load below 32, free memory above the job's measured need, at most 2 heavy jobs (counting simulator, Magic and KLayout processes plus the trainer and server), and 25 GB of free disk. `nc-run` sets no CPU or memory limit, so the guard limits how many run at once; a limit pass-through in `nc-run` would be your change.
- **Process control.** Every job has a file with PID, start time and command line; containers are stopped only by their recorded names. `ft stop` never matches by name or pattern. A job stopped by `ft` is never a FAIL label. `ft` deletes nothing; `ft status --safe-to-delete` lists what you may remove.
- **Trainer contract.** The uv-tool install of `mlx_lm` by absolute path, with path and version stored. `HF_HUB_OFFLINE=1`. Local model paths only, because a missing path is otherwise treated as a download. A JSON config naming every key. A resumed run is marked as such, because only adapter weights are restored.

### Steps

Each step ends with the proof rule: unit tests (standard `unittest` on the host, the container for anything that needs layout libraries), one positive run, one negative control that exits 1 or 2, written to `runs/_toolproof/<step>_001/PROOF.md` with commands, exit codes and what was not checked. A step that cannot be proven stays at exit 2 and is listed NOT BUILT.

| Step | Builds | Negative control | Needs |
|---|---|---|---|
| 0 | Plan copy as `plans/2026-12-18_PLAN_1_finetune-experiment.md`, workflow scripts, memory notes, `plans/DECISIONS.md`, `README.md`, `HARDWARE.md`, `approvals/`; `git init`, no commit | nothing outside the workspace changed | nothing |
| 0b | Bring-up as listed at the top: the deny-list first (as data; step 2 adds its tests), then models, public sets, links to what is on disk, generator snapshots, installs, `SOURCES.md`, one card per model and source | a file whose checksum differs from the published one is refused; a link into a denied root is refused | network; your go-ahead (FT-15) |
| 1 | Skeleton under the tool contract: `ft`, run folders, job files, `ft status`, `ft stop`, guards | a second run into the same folder exits 2; a heavy step above the load limit exits 2 | nothing |
| 1b | Model access: cards for the four analog models on disk; TSUMIKI adapter converter to MLX form; 4-bit AnalogSeeker copy; CircuitFormer runner in the container; `ft serve` for one model at a time; `ft ask` | an adapter tensor that maps to no base weight stops the conversion; `ft ask` with no server running exits 2 | step 0b; load below the guard for the conversions |
| 2 | Governance: source and model cards, deny-list, hash screen, patterns, scrub and residue scan, canaries, approval checks; `ft data add`, `ft data survey` | a file under a denied root that holds no product string is refused; a source with no current approval is refused | nothing |
| 3 | Data contracts: the three objects, builder, split keys, token counts, tool-call round trip, `ft data report` | a family on both sides fails the build; a record whose only assistant turn is FAIL yields no training line | nothing |
| 4a | The per-rule, per-PDK evidence table; `rules` track at pattern, calculation and evidence level, with graders written here in standard-library Python; coverage report. Cross-checks against your planners wait for S2 | each fault type is caught; a prompt without the layout scores at chance | nothing |
| S1 | Thin slice with no container: one pattern-level task form, 300 records, then build, train on a small model, serve, evaluate | a constant-answer model scores at the class prior; a dataset changed after approval stops `ft train` | step 0b |
| S2 | Simulation runner through `nc-run` with the start-up record and label checks; known-answer decks; grader qualification; throughput probe into `HARDWARE.md` | 224.60 uA with start-up and 173.78 uA bare; a failed `.meas` with return code 0 is `NO_RESULT`; a stand-in launcher is refused | container; load below the guard |
| E0 | First look, before any training: TSUMIKI-9B and -27B on the easy tier of their benchmark, then on five SKY130 leaf blocks from the open IP library and your marked folders, written as TSUMIKI tasks; compiled in the container; graded by TSUMIKI's checks and your Magic DRC and netgen LVS | a program that does not compile is a FAIL with its cause, never skipped | steps 1b and S2. A cloud model on the same blocks is a paid run and waits for your go-ahead (D-51) |
| 4b | GDS text abstract and final-GDS measurement functions, calibrated on the approved fixtures; KLayout in gate mode on the known clean options | a swapped unit or flipped orientation in a fixture is caught; disagreement with the qualified checker blocks the tool | container; `fixture_contracts` |
| 5 | `tools` track: deck faults, log reading, porting; Xyce runner with a per-PDK coverage table | a deck that runs but measures the wrong node fails | container |
| 6 | `sizing` track: qualified benches, `amsforge` as proposer inside the container, `layout_ready`, search for targets | a mis-sized amplifier fails its spec row; a fractional mirror ratio fails `layout_ready` | container; step 0b |
| 7 | Miners: open design survey and miner; recorded runs under the mining rules | a run with an LVS mismatch, or marked RUNNING, is never a pass; a repository with no licence file is refused | Q3 |
| 8 | `layout` track through the layout engine; converter from a sized netlist to the engine's three input files | a layout with unmeasured matched groups is `UNQUALIFIED` | Q4, Q10 |
| 9 | `knowledge` track: cited answering, datasheet intake on generated datasheets, own lexical index | an answer citing the wrong page fails; a typical value quoted as a guaranteed limit fails | step 0b |
| 10 | Training launcher under the trainer contract; gate runs into `HARDWARE.md` | tokens after the mask decode to exactly the target turn; a missing model path stops the run | step 0b |
| 11 | `ft serve` for tuned models, the recording port, the flow check with `supervised_flow.py` | a call to the serving port leaves no file; with the server stopped the flow ends BLOCKED | step 0b |
| 12 | Evaluation suites, arms, report | a report number with no result file fails the report build | steps 3 to 11 |
| 13 | Model-in-the-loop round: `ft gen --model` | a failed answer, an answer for a held-out family, and a repair with no shown cause are each refused | step 12 |
| 14 | `exp001_pilot`: D0, M1, D1, M2, M1+ | the report shows M2 minus M1+ with its interval | your `dataset_freeze` and `train_start` |
| 15 | `gpu/`: image recipe, trainer adapters, reward layout | NOT BUILT until one run on a GPU machine | Q2, Q5 |

### Downloads and installs

All are listed once, in the bring-up section at the top, and run in step 0b. The Python packages go into `vendor/pydeps/` and reach the container through `NC_PYTHONPATH`: litellm 1.98.0 (the engine's pin; the image has none) for step 11, pydantic 2 for `amsforge`, reportlab for the datasheet fixtures of step 9. Anything else waits for a new go-ahead: the full `Qwen/Qwen3.8-27B` and the comparison models (the GPU machine fetches its own), a patched or third-party Mac trainer for Qwen3.5, a public set above 10 GB other than LOADBench, and sources you add after step 2.

### What is reused

| Existing | Path | Role |
|---|---|---|
| Container launcher | `P/nc-ana-agent.v5/scripts/nc-run` | every simulator and layout run, unchanged |
| Shared package | `…/nc/scripts/ana_common/` (`record`, `ledger`, `approvals`, `known_answer`, `margins`, `simstart`, `spice`, `container`) | records, ledger, approval checks, the one known-answer rule, start-up |
| Graders at 35b5616 | `flow/{netgen_checks,monte_carlo,pex_checks,device_voltage_checks,requirements}.py`, `engine/reference/{layout_rule_checks,compute_fidelity,whole_device_matching}.py` | verdicts; `requirements` without the product-specific adapters |
| Layout flow and planners | `…/tools/ana_engine/flow/analog_layout_flow.py`; `engine/skills/{interdigitation,symmetry,matched-cells,symmetric-routing,constructive-placement}/` | layout build; the no-model arm; cross-checks |
| Netlist structure tools | `engine/skills/circuit-decomposition/script/`, `engine/reference/detect_topology.py` | first drafts of the reference constraint files |
| Tool loop | `flow/supervised_flow.py`, live line | end-to-end check through the local switch. `topology_flow.py` runs only with you at a terminal |
| Log classifier | `flow/sim_log_classifier.py` | a feature for the `tools` track, never a label |
| Status words and record shapes | `skills/ana-artifacts/SKILL.md` sections 2b to 4 | grades, evidence classes, bench status |
| Exclusion sources | `scripts/ana_family_lint.py` line 35, `plans/DOCS_TRIAGE.md`, `tools/rag/config.json` | deny-list and patterns |
| Sizing framework | `/Users/mox/downloads/amsforge` | proposer, search, its lookup tables |
| Open design catalogue | `/Volumes/xyz/designs/INDEX.csv`, `foss-designs/` | survey; structure, geometry and re-run tasks |
| Trainer and server | `mlx_lm.lora`, `mlx_lm.server`, `mlx_lm.generate` 0.31.3 | pilot |

Not reused: `scripts/rag query`, because every query appends to your usage log; this experiment builds its own lexical index. `net_requirements.py`, because it imports a package that exists only inside the excluded product's kit.

## Decisions

These go into `plans/DECISIONS.md` in this workspace, with the columns and status words of your register. Your register stays the authority.

### Proposed rows (in force unless you edit them)

| ID | Decision |
|---|---|
| FT-01 | Exclusion works on sources first, patterns second (section 8). No adapter is trained on the excluded material unless you edit D-20 to D-23 |
| FT-02 | Raw cloud-model material never enters a training record |
| FT-03 | Models as in section 2. Weights in safetensors, pinned by commit and SHA-256; no repository code is run on the host. CircuitFormer's code and TSUMIKI's compiler run only in the container (FT-17) |
| FT-04 | Containers only through `scripts/nc-run`, unchanged, with a sandbox inside this workspace |
| FT-05 | Downloads, installs, dataset freezes, training runs and spend each need your approval file, apart from the bring-up you asked for (FT-15). No flag starts them |
| FT-06 | No run calls a tool path that needs your approved hash, a run budget or a terminal review |
| FT-07 | Guards: load below 32, at most 2 heavy jobs, 25 GB disk floor |
| FT-08 | Held out: whole families, whole documents, and gf180mcu for the sizing and rules suites |
| FT-09 | Thresholds: grader mutant kill rate 90 %; promotion at 10 points over arm A3; retention loss at most 3 points |
| FT-10 | The serving port never records |
| FT-11 | Weights in `/Volumes/xwz/models`, cache in `/Volumes/xwz/hf`. Names: `ft`, `ftlab`, adapters `core` and `kb` |
| FT-12 | `git init`, no commit until you ask. No pointer row is added to your `plans/README.md` |
| FT-13 | Three exceptions to standard-library host code: a tokenizer helper and the TSUMIKI adapter converter, both run by the Python of the installed `mlx-lm` tool, and a Parquet-to-JSONL converter in its own environment |
| FT-14 | Nothing is rented or bought under this plan |

### Recorded from your messages

| ID | Decided by | Decision |
|---|---|---|
| FT-15 | owner, 19 December 2026: "bring everything that you need, whether it's the models, the test case, the … dataset generation, the dataset links to the dataset that already exists on the system" | Step 0b exactly as listed in the bring-up section: downloads, links, snapshots and installs. Nothing else |
| FT-16 | owner, 19 December 2026, answering my questions: own folders "adc10_sar, parts and parts2, xschem_examples, stellar_p3e"; more sources "No more for now" | These four folders under `/Volumes/xwz/designs` may be training data, tier company-owned, trained only on machines you own. The origin check and the exclusion screen still apply to every file. Further sources come through `SOURCES.md` |
| FT-17 | owner, 20 December 2026: "I want you to use and make available to you these models, they're already downloaded on the computer" (AnalogSeeker, TSUMIKI 9B, 27B and 27B-FP8, CircuitFormer) | The four found on disk are registered where they are and made usable as in the bring-up section: TSUMIKI on bases fetched in step 0b, with its compiler only in the container; AnalogSeeker as a 4-bit copy; CircuitFormer in the container. `ft ask` and `ft serve` give you and me access. Their outputs are not training data (Q13). The 27B-FP8 model is not on disk and is left to the GPU machine |

### Questions for you

| # | Question | Default while open |
|---|---|---|
| Q1 | May documents you adopted that a cloud model drafted (skills, the engine's prompts and tool descriptions) be in training records? If yes, passages that state a superseded rule of your register (for example the 20 % margin) are cut first | No. They are used at inference only |
| Q2 | A ceiling for GPU rental, and does it sit inside the $500 total of D-56? | Nothing is rented |
| Q3 | May the permissively licensed repositories of the open design collection be used? Your register lists this catalogue as an open question | Survey only; no record is built from it |
| Q4 | Layout track: wait for your engine merge (my recommendation), or copy the live layout line now with a hash manifest? | Wait |
| Q5 | What may go to a rented machine, and may graders run there in an x86-64 image (section 9, layout B)? | Open-tier data only, so the rules track trains only on hardware you own. No grader layout is chosen, so step 15 stays NOT BUILT |
| Q6 | Do public rail-to-rail op-amp designs fall under D-21? | They are held out of every set; a repository matching the patterns is refused |
| Q7 | The reference library (50 vendor datasheets, 52 papers) sits inside the excluded product's folder. May a copy without that product's material be used, for retrieval only or also to train a `kb` adapter? | Not used |
| Q8 | Simulator settings that change labels: `enable_noisy_r`; a one-thread line in `.spiceinit`; trimmed model files; the known-answer rule when the answer is zero | Section 5: noise from Xyce or `unassessed`; no trimmed files; zero-answer rows `blocked` |
| Q9 | The 66-rule policy is marked "proposed", and the two engine lines hold different bytes under revision 0.2. Is it the text to teach, who approves the per-rule evidence table, and how is its source credited? | Rule IDs and the graders-line text are used; the evidence table is `proposed` |
| Q10 | The three proof layouts that ran KLayout DRC fail it while Magic passes. Which KLayout rule groups count at block level on each PDK? | A layout with no clean KLayout result is `drc_magic_only`, which is not a pass |
| Q11 | `amsforge` has no licence chosen. May it be used here as a proposer? | Used as a proposer; its text and layouts are not training data |
| Q12 | Runs named after a commercial part (the buck and LDO work) | Not mined |
| Q13 | Public suites as tools: the SLIC suite (its 65 nm model cards say "free for research use"), analog-design-bench (non-commercial tasks) and AnalogPortBench's harness. And may outputs of the four published models ever be training data? TSUMIKI's are Apache-2.0; AnalogSeeker's terms say research use; CircuitFormer learned from textbook netlists | Linked in step 0b; none of those suites is run; no output of the four models is training data |
| Q14 | May a tuned adapter serve your own design runs? Your first design is the excluded product | No. The env file from `ft serve` is for evaluation runs on neutral circuits |

## Verification

- **Each step:** its proof record under `runs/_toolproof/`, as in the steps table.
- **Bring-up:** every downloaded file matches the checksum its host publishes (SHA-256 on Hugging Face and in the SLIC sums file, MD5 on Zenodo, the commit on GitHub); every link resolves and none points into a denied root; `SOURCES.md` lists each source with its licence evidence, size and role.
- **Analog models:** each of the four answers a fixed smoke prompt through `ft ask`; every tensor of each converted TSUMIKI adapter maps to one base weight; CircuitFormer gives the same netlist as your trial for the five-transistor OTA prompt, up to node names.
- **Grader qualification,** before a grader labels training data: reference answers all pass; at least 30 mutants over every fault type, with the kill rate reported and survivors listed; constant, empty, malformed and echo answers fail; boundary pairs just inside and outside each tolerance (9 % and 11 % for the known-answer rule); 5 % of answers graded twice. Each round the report shows the filter pass rate beside the held-out grader's pass rate; a widening gap stops the loop.
- **Governance:** a fixture set with one excluded string, one file under a denied root with no product string, one customer-style path and one canary. The build refuses the first three, and an adapter trained to memorise on purpose must reveal the canary, which shows the test can find a leak.
- **Leakage:** no `family`, `topology_id`, `netlist_id` or `content_id` on two sides, checked by `ft data build`.
- **Supervision:** for 20 built lines, the tokens after the mask decode to exactly the target turn.
- **Process control:** `ft stop` ends a job it started and refuses one it did not. Every container this tool started carries an `ft-` name and appears in a job file.
- **End to end, small:** S1 runs model add, data add, gen, data build, train, serve and eval on a small model and writes one report.
- **End to end, real:** the `exp001_pilot` report shows arms A0 to A6, T and C on the same held-out suites, and M2 minus M1+, each number with its count, interval and the result file it came from.
- **In your flow:** `supervised_flow.py` on a neutral five-transistor amplifier, with fixtures written fresh, through `ANA_ENV_FILE` (`ANA_MODEL_SOURCE=local`, `ANA_LOCAL_MODEL=hosted_vllm/<name>`, `ANA_LOCAL_API_BASE`, `NC_NETWORK=bridge`), started with a token limit and no cost limit, because a local model has no price. This is a plumbing check: the loop ends with stop reason `done` or `round_budget`, at least one tool call was parsed and executed, and no key variable was in the container.
- **Harness check on the GPU machine:** the published TSUMIKI adapters, release v3.0, on their 16-bit bases, must reproduce that release's own scores (152 and 134 of 164) before any of our numbers is trusted. On this Mac, with a 4-bit 27B base, step E0 is a working check only.
- **Nothing else touched:** files are written only under `/Volumes/xwz/fine-tuning`, `/Volumes/xwz/models` and `/Volumes/xwz/hf`. Nothing is written under your trees or the home directory, apart from my own memory notes, which step 0 also copies into `plans/memory/`.

## Not in this plan

- Foundry-NDA and customer data, and the isolated adapters they would need.
- Renting or buying hardware; reinforcement runs themselves (step 15 prepares them).
- Changes to your engine, `nc-run`, `ana.env`, `experiments/models.json`, the tools image, the RAG index or the lessons register.
- A vision model. Schematics are used as netlists and xschem text; layouts as a text abstract from GDS.
- Anything about the excluded product.

## Sources

- Papers: SLIC arXiv 2611.13452; SAFTAC 2611.08543; TSUMIKI 2612.03056; AnalogSeeker 2508.10409; the 50-task SKY130 design benchmark 2609.33356; the gradient-test layout benchmark 2612.24915.
- Mac trainer: `mlx-lm` issues 1956, 1185, 1206 and 236 on GitHub; the installed code under `~/.local/share/uv/tools/mlx-lm`.
- Terms: Anthropic usage policy (effective 8 December 2026) and commercial terms; OpenAI services agreement, section 3.3(e); Gemini API terms; the routing service's terms. All read on 18 December 2026.
- Prices: vendor pages of five GPU clouds, one dedicated-server host, one workstation configurator and the AWS price file, read on 18 December 2026; trend from getdeploying.com.
- Simulators and PDKs: ngspice manual 47+; Xyce 7.10 guides; open-pdks issues 124 and 163; the IHP Open PDK repository; your proof records `ana_simstart_001/PROOF.md` and `plans/ana_noise_001_PROOF.md`.
- The research and review scripts I ran, with their result journals, are copied into `plans/workflows/` in step 0.
