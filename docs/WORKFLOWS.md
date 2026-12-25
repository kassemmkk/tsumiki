# The workflows under test

What exactly a model is asked to do in each kind of evaluation, what decides a pass, and
the command that runs it. An evaluation is always three choices: a workflow (this
document), a set of circuits ([EVALUATION.md](EVALUATION.md)) and one or more models
([MODELS.md](MODELS.md)).

Commands are run from the root of this checkout, through `ncc`.

- [The workflows](#the-workflows)
- [One trial, step by step](#one-trial-step-by-step)
- [The verifier's stages](#the-verifiers-stages)
- [A: physical signoff](#a-physical-signoff)
- [B: physical and electrical signoff](#b-physical-and-electrical-signoff)
- [C: hierarchical assembly](#c-hierarchical-assembly)
- [D: baselines with no model](#d-baselines-with-no-model)
- [E: raw GDS, without the TSUMIKI API](#e-raw-gds-without-the-tsumiki-api)
- [F: one program, graded once](#f-one-program-graded-once)
- [What a run records](#what-a-run-records)
- [Budgets and limits](#budgets-and-limits)

## The workflows

| | workflow | the model writes | a pass needs | command |
|---|---|---|---|---|
| A | Physical signoff | a `build(c)` layout program | DRC, LVS, structure, constraints, area, density | `tsumiki-eval` |
| B | Physical and electrical signoff | the same | all of A, and every post-layout test within its limits | `tsumiki-eval --functional-pex` |
| C | Hierarchical assembly | one program per leaf block | every leaf passes, and the assembled chip passes A | `tsumiki-eval-hier` |
| D | Baselines with no model | nothing: a placer writes the program | the same as A or B | `tsumiki-baseline` |
| E | Raw GDS | Python that draws polygons with `gdstk` | the same as A or B | `eval/eval_raw_gds.py` |
| F | One program, graded once | nothing: you supply the program | the same as A or B | `tsumiki-example`, `tsumiki-grade` |

A and B are the workflows the published results are about. C is how circuits of 58 to
110 devices are handled. D and E are controls: D shows how far the compiler gets with no
model, and E shows what the model can do without the compiler. F checks the toolchain
itself.

## One trial, step by step

A trial is one circuit with one seed. Workflows A and B run it like this:

```mermaid
flowchart TD
    task["Task entry<br/>devices, nets, constraints, area bound"] --> prompt
    sysp["System prompt<br/>eval/prompts.py: rules + tsumiki/docs/API_DOC.md"] --> prompt
    prompt["Request<br/>round 1: the task<br/>later rounds: task + last program + verifier feedback"] --> model["Model<br/>local or hosted, eval/models.py"]
    model --> prog["program.py<br/>def build(c): ..."]
    prog --> sandbox["Sandbox<br/>tsumiki/api/sandbox_v2.py<br/>bubblewrap + seccomp, no network"]
    sandbox --> compile["Compiler<br/>layout_api_v2.py + sky130_backend.py<br/>foundry PCells, placement, routing"]
    compile --> gds["output.gds"]
    gds --> verifier["Verifier<br/>verifier/grade_one.py<br/>reads the GDS only"]
    verifier --> pass{"full pass?"}
    pass -- yes --> done["Trial passes<br/>at this round"]
    pass -- "no, rounds left" --> fb["FEEDBACK.json<br/>DRC errors, LVS detail, constraint and<br/>density results, failed measurements"]
    fb --> prompt
    pass -- "no, last round" --> fail["Trial fails"]
```

Three properties of this loop are what make the result mean something:

- **The model never draws geometry.** It names devices, rows, guard rings, symmetry and
  power rails. The compiler places unmodified foundry PCells and routes them.
- **The verifier never sees the program.** It grades `output.gds` and nothing else, so a
  program cannot claim something the mask does not have.
- **The feedback is deterministic.** The same GDS always produces the same feedback.

## The verifier's stages

`verifier/grade_one.py` runs these in order and records each one in `stages`:

```mermaid
flowchart LR
    exec["exec<br/>the program ran,<br/>a GDS exists"] --> drc["DRC<br/>Magic, 0 errors"]
    drc --> lvs["LVS<br/>Netgen: circuits<br/>match uniquely"]
    lvs --> st["structure<br/>every device's W, L,<br/>fingers, copies"]
    st --> cons["constraints<br/>symmetry, matching,<br/>guard rings, net widths"]
    cons --> area["area<br/>within the task's<br/>bound"]
    area --> alw["density<br/>rho >= 0.10,<br/>aspect <= 4"]
    alw --> kl["KLayout<br/>independent DRC<br/>cross-check"]
    kl --> pex["PEX<br/>R+C extraction,<br/>ngspice tests"]
    pex --> full["full_pass"]
```

| stage | passes when | tool |
|---|---|---|
| `exec` | the program ran in the sandbox and wrote `output.gds` | bubblewrap |
| `DRC` | Magic reports no errors | Magic |
| `LVS` | Netgen reports that the extracted and the task netlists match uniquely | Magic, Netgen |
| `structure` | the extracted devices have the task's models, widths, lengths, finger counts and copy counts, unmerged | `verifier/verify.py` |
| `constraints` | the task's symmetric pairs, matching groups, guard rings and net classes hold in the geometry | `verifier/verify.py` |
| `area` | the layout's area is at most `area_bound_um2` | `verifier/gds.py` |
| `ALW_eligibility` | active-area density `rho` is at least 0.10, the aspect ratio is at most 4, and the layout's morphology checks pass | `verifier/alw.py` |
| `KLayout` | the PDK's KLayout DRC deck agrees; run only when the earlier stages passed | KLayout |
| `PEX` | every test in the circuit's manifest is within its limits; counted only with `--functional-pex` | Magic, ngspice |

`strict_pass` is DRC, LVS, structure, constraints and area together. `full_pass` is
`strict_pass`, density, the KLayout check and, in workflow B, the electrical tests.
`TSUMIKI_RUN_KLAYOUT=0` turns the KLayout check off.

## A: physical signoff

The question: can the model produce a layout that is clean and matches the schematic?

```bash
ncc -i tsumiki-eval --model tsumiki-9b-8bit \
    --tasks-json benchmarks/easy_108.json \
    --out-dir runs/a_easy/tsumiki-9b-8bit \
    --rounds 5 --seeds 4 --thinking-mode repair_only
```

Circuits: `benchmarks/easy_108.json`, `medium_45.json`, `hard_v2_macro_20.json`, or a
file built from `suites/`. Benches a circuit has are ignored in this workflow.

## B: physical and electrical signoff

The question: does the layout still meet the circuit's specification once its parasitics
are included?

After the physical stages pass, Magic extracts resistance and capacitance from the GDS
with no thresholds, and ngspice runs each of the circuit's testbenches on the extracted
netlist. Every measurement has to be within its limits, at the typical corner and 27 °C.

```mermaid
sequenceDiagram
    participant V as Verifier
    participant M as Magic
    participant N as ngspice
    participant P as Circuit package (pex_manifest.json, tb/)

    V->>M: extract R and C from output.gds
    M-->>V: extracted netlist
    V->>P: read the tests and their limits
    loop each test
        V->>N: testbench + extracted netlist + PDK models (tt, 27 °C)
        N-->>V: RESULT name = value
        V->>V: compare with min and max
    end
    V-->>V: PEX passes when every test passes
```

```bash
ncc -i tsumiki-eval --model tsumiki-9b-8bit \
    --tasks-json benchmarks/rc_pex_20.json \
    --out-dir runs/b_pex/tsumiki-9b-8bit \
    --rounds 5 --seeds 4 --thinking-mode repair_only --functional-pex
```

Circuits: `benchmarks/rc_pex_20.json`, `blind_elec_26.json`, `hard_v2_rcpex_12.json`,
or a file built from `suites/` whose circuits have benches.
[TESTBENCHES.md](TESTBENCHES.md) describes the benches. Without `--functional-pex` the
same files run as workflow A.

## C: hierarchical assembly

The question: can the model handle a subsystem too large to lay out in one program?

```mermaid
flowchart TD
    chip["Subsystem task<br/>58 to 110 devices"] --> part["Partition<br/>experimental/hier/partition_subcircuits.py<br/>3 to 6 leaves, no symmetric pair or<br/>matching group split"]
    part --> leaf["Each leaf<br/>runs the trial loop of workflow A"]
    leaf --> ok{"every leaf<br/>passed?"}
    ok -- no --> failed["Chip fails"]
    ok -- yes --> asm["Assemble<br/>experimental/hier/hier_compiler_v2.py<br/>place leaves, route between them on M3 to M5"]
    asm --> flat["One flat GDS"]
    flat --> ver["The same flat verifier as workflow A<br/>rho >= 0.09"]
```

```bash
ncc -i tsumiki-eval-hier --model tsumiki-9b-8bit \
    --tasks-json benchmarks/hard_16.json \
    --out-dir runs/c_hier/tsumiki-9b-8bit \
    --rounds 5 --seeds 4 --thinking-mode repair_only
```

Circuits: `benchmarks/hard_16.json`, `hard_frozen_6.json`. The summary file is
`SUMMARY_HIER.json`, and `tsumiki-compare --hier` builds the comparison from it. The
partitioner and the assembler are under `tsumiki/experimental/`.

## D: baselines with no model

The question: how much of a pass rate is the compiler's doing?

A placer writes the `build(c)` program, and it is graded once: there are no repair
rounds. `row_placer` puts the devices in rows by type, the same way every time, so it
runs each circuit once. `random_legal` shuffles the order and the spacing, and runs each
circuit once per seed.

```bash
ncc -i tsumiki-baseline --mode row_placer \
    --tasks-json benchmarks/easy_108.json --out-dir runs/d_row_placer
ncc -i tsumiki-baseline --mode random_legal --seeds 4 \
    --tasks-json benchmarks/easy_108.json --out-dir runs/d_random_legal
```

`--functional-pex` adds the electrical tests. This is also the quickest end-to-end check
of a new circuit file: it needs no model, so a failure is the circuit's or the tools'.

## E: raw GDS, without the TSUMIKI API

The question: what does the intent API buy?

The model gets the SKY130 layer numbers and writes Python that draws polygons with
`gdstk`. The same verifier grades the result. There is no short command for this one:

```bash
ncc -i tsumiki-run python3 eval/eval_raw_gds.py --model claude \
    --tasks-json benchmarks/easy_108.json \
    --out-dir runs/e_raw_gds/claude --rounds 5 --seeds 4
```

## F: one program, graded once

The question: do the tools and the verifier work on this machine?

```bash
ncc -i tsumiki-example --example ota_5t_diff --out-dir runs/f_ota_5t
ncc -i tsumiki-example --example ota_2stage_miller --out-dir runs/f_miller
```

`tsumiki-example` compiles a program shipped in `examples/`, runs every stage including
the electrical tests, and prints each stage's result. `--skip-pex` leaves the electrical
tests out. `tsumiki-grade REQUEST.json` grades any program: the request file names the
program, the task, an output folder and, for the electrical tests, the circuit's package.
Every trial writes such a file as `round_NN/GRADE_REQ.json`, so any round of any run can
be graded again. The result goes to the folder the request names, which replaces that
round's earlier `grade/`:

```bash
ncc -i tsumiki-grade runs/a_easy/tsumiki-9b-8bit/trials/2026112701/TASK/round_01/GRADE_REQ.json
```

## What a run records

A run's folder states which workflow it was, so a result can be read without the command
that made it:

| file | what it records |
|---|---|
| `EVAL_SUMMARY.json` | the model, the tasks file, rounds, seeds, whether the electrical tests were on, the pass rates, and the share of trials passing each stage |
| `PROGRESS.json` | the same counts while the run is going |
| `trials/<seed>/<task>/STATE.json` | each round's stages, the round the trial passed at, why it stopped |
| `trials/<seed>/<task>/round_NN/` | `program.py`, `RAW.json` (the model's reply), `FEEDBACK.json`, `GRADE_REQ.json`, and `grade/` with the GDS and every tool's log |

Name the output folder after the workflow and the circuits, as the commands above do,
and keep one folder per model inside it. That is the layout `tsumiki-compare` reads.

## Budgets and limits

| | default | set with |
|---|---|---|
| Rounds per trial | 5 | `--rounds` |
| Seeds per task | 4, the most there are | `--seeds` |
| Tokens per answer | 4096 | `--max-tokens` |
| Thinking tokens, local models | 6144 | `--thinking-budget` |
| Wall time per trial | 2400 s | `TSUMIKI_TRIAL_WALL_BUDGET` |
| Time to grade one layout | 180 s, or 420 s with the electrical tests | `TSUMIKI_GRADE_TIMEOUT` |
| Time per electrical test | the test's own `timeout_seconds`, at most 600 s | the circuit's manifest |
| Layouts graded in parallel | 8 | `--grade-workers` |

The largest number of model calls in a run is tasks × seeds × rounds. A trial stops at
the first round that passes, so a good model uses far fewer.

What these workflows do not cover: only SKY130 can be compiled and graded today, the
electrical tests are scored at one process corner and one temperature, and no workflow
runs Monte Carlo mismatch.
