# Markers out, references rescanned, simple categories, local models

Plan mode is still on, so nothing below has been done yet — including deleting the markers.

## Context

Four requests from the owner:

1. The `_scanned` marker files cost time on every update: delete them and stop writing them.
2. Rescan `references/` for learning. A read-only check shows **25,434 files newer than the last
   scan**: `external/open-analog-models/github` (23,627), `.../huggingface` (1,385),
   `models/tsumiki*` (~410), three papers, `datasheets/PRODUCT_LINES.md`, and the note
   `models/Open models and approaches for analog circuit design.md`.
3. Categories for measurements: simple, singular, lowercase circuit kinds, **plus an alternate
   set built from the owner's eight product lines** (`references/datasheets/PRODUCT_LINES.md`).
4. Local models as one of the choices when running models, using the Hugging Face material
   now under `references/`.

## 1. Remove the markers

- Delete every `references/**/_scanned` (22 remain). No program reads them.
- Nothing recreates them: they were written by a one-off command, not by `scripts/learn`.
- Side effect to expect: `references/engine/_scanned` had joined row RF-0010; the rescan drops it.

## 2. Rescan and propose

- Run `scripts/learn refs`, then report every new `RF-` row.
- Set kind and target with `scripts/learn set` as last time; **no approval marks** (owner only).
- Recommendations I expect to make, to be confirmed against the actual rows:
  - `models/Open models ... .md`, the three papers, the TSUMIKI docs → `rag`
  - `models/tsumiki` code (verifier, benchmarks, eval) → `tool`, only if we decide to run it
  - `external/open-analog-models/github` (23.6k vendored third-party files) → reject as a
    whole or `rag` for the READMEs only; not a tool of ours
  - datasets under `.../huggingface` → not proposed (data, not documents)
- Known gap to report, not fix silently: the scanner's exclusion pattern contains the company
  word `renesas`, so `PRODUCT_LINES.md` (which cites two of that company's datasheets) will be
  **skipped as "names an excluded product"**. If the owner wants it scanned, the pattern must
  be narrowed to the product names (`rra79`, `rrio-oa1`); that is a one-line change in
  `tools/learn/learn.py` (`EXCLUDED`) which I will make only if told to.

## 3. Categories

Already built this session (untracked, tests green): `nc/config/ana_measurements/` and
`nc/scripts/ana_common/measurements.py` with two required keys. Reshape it as follows
(all paths under `claude-v1.0-nc-full/`).

### Standard set — `nc/config/ana_measurements/category/<name>.csv`

One file per kind, format unchanged (`measurement,required,note`). A category exists when its
file exists. All 21:

`amplifier`, `comparator`, `ldo`, `dcdc`, `reference`, `oscillator`, `pll`, `adc`, `dac`, `por`,
`pmic`, `level_shifter`, `charger`, `fuel_gauge`, `gate_driver`, `efuse`, `power_stage`,
`filter`, `sensor`, `io`, `rf`

- `dcdc` is today's `buck` list (buck, boost, buck-boost, switched-capacitor all inside it).
- No sub-types anywhere (no "general-purpose amplifier"). A design that lacks a required
  measurement writes a `waive` row with the reason.
- `catalog.csv` grows by the measurements these lists need (offset, gain-bandwidth, slew rate,
  CMRR, dropout, lock time, phase noise, jitter, INL/DNL, ENOB, threshold, hysteresis,
  propagation delay, ...). Each defined once.
- These lists come from general analog practice, not from a datasheet. Each file's header will
  say so, and that the owner confirms or edits it.

### Alternate set — `nc/config/ana_measurements/product_line/<name>.csv`

The eight product lines of `PRODUCT_LINES.md`, same keys as the datasheet folders:
`fg_afe`, `pmic_charging`, `high_density_power`, `performance_core`, `system_attach_pmic`,
`attach_pol`, `controller_driver`, `efuse`.

- `product_lines.csv` (renamed from `categories.csv`): key, datasheet folder, description.
- Each product-line file holds condition rows (today's `system_attach_pmic.csv` format, column
  `block_class` renamed `category`). Only `system_attach_pmic` has rows so far, read from one
  datasheet; the other seven start with a header and no rows.
- The set is named `product_line`, not after the company: the family lint rejects that company
  word in `ana-*` files because of the standing RRA7900x exclusion. Rename on request.

### What a design writes

```
class,category,dcdc                      # required: gives the measurement list
class,product_line,system_attach_pmic    # optional: adds conditions and the comparison datasheets
```

`resolve` returns `category`, `product_line` (or null), `datasheets`, the list, `unbound`,
`identity`. Unknown category or product line blocks and lists the known ones.

### Files

- `nc/config/ana_measurements/`: `catalog.csv`, `category/*.csv` (21), `product_lines.csv`,
  `product_line/*.csv` (8), `examples/tps6594_buck.measurements.csv` (keys renamed);
  remove `block_class/`, `product_category/`, `categories.csv`
- `nc/scripts/ana_common/measurements.py`: keys, loaders, `resolve`, CLI text
- `nc/scripts/ana_common/tests/test_measurements.py`: renamed keys; design without a product
  line; every shipped category and product line loads; every datasheet folder exists

## 4. Local models as a run choice

What exists: `flow/llm_loop.py` already calls LiteLLM and accepts `api_base`; the three flows
take `--api-base`. What is missing is the *choice*: `experiments/models.json`,
`scripts/ana_multi_model.py` and `scripts/nc-run` only know OpenRouter.

On this machine: `ollama`, `mlx_lm.server` and LM Studio are installed; **no local model is
pulled**. The downloaded TSUMIKI files are LoRA adapters (9B, 27B) without their base weights.

Changes:

- `experiments/models.json`: new object `local_endpoints` (model → URL) and local entries in
  `models`, all `false` by default, e.g. `ollama/<name>` → `http://host.docker.internal:11434`.
  Local models need no price ceiling.
- `scripts/nc-run`: pass `ANA_API_BASE` into the container by name when set; with
  `NC_NETWORK=bridge` make the host reachable as `host.docker.internal`.
- `scripts/ana_multi_model.py`: a model whose name does not start with `openrouter/` is local:
  no key required, `ANA_API_BASE` set from `local_endpoints`, left out of the dollar campaign
  ledger (cost zero), a missing endpoint is an error before anything starts. Dry run stays the
  default. Tests added in `scripts/tests/test_ana_multi_model.py`.
- `tools/ana_engine/flow/{supervised_flow,topology_flow,rnm_flow}.py`: `--api-base` defaults
  to env `ANA_API_BASE`.
- Single-run convention, added to `docs/LLM_EXPERIMENTS.md` and to memory:
  `export ANA_MODEL=ollama/<name>; export ANA_API_BASE=http://host.docker.internal:11434`

Not done by this plan, and said plainly in the hand-back:

- **No model download.** A usable local model is a multi-GB pull; I will name the command and
  wait for the owner's go-ahead.
- **TSUMIKI is not a drop-in.** It writes layout-intent Python for its own compiler and
  verifier; our flows need a model that makes tool calls. Wiring TSUMIKI in is a separate
  piece of work (it would enter as a tool, see section 2).

## Verification

1. `find references -name _scanned` → nothing.
2. `scripts/learn refs` output and the new rows of `lessons/LESSONS_CONTROL.md` reported;
   a second run says "nothing new".
3. `measurements.py resolve .../examples/tps6594_buck.measurements.csv` → `category dcdc,
   product_line system_attach_pmic`, exit 0. A scratch file with only `class,category,amplifier`
   → exit 1 listing the required amplifier measurements as unbound.
4. Container tests, repository mounted read-only (host has no pytest):
   `docker run --rm -v $R:$R:ro -w $R/claude-v1.0-nc-full/nc/scripts/ana_common nc-apps:latest --skip sh -c 'python3 -m pytest tests -q -p no:cacheprovider'`
   and the same for `scripts/tests/test_ana_multi_model.py`.
5. Local routing without any model: start a small stand-in OpenAI-compatible server on the
   host, run one `llm_loop` round through `scripts/nc-run` with `ANA_MODEL`/`ANA_API_BASE`
   pointing at it, and confirm the request arrives and no OpenRouter key is asked for.
6. `python3 scripts/ana_multi_model.py run -- 'true'` (dry run) with one local model enabled:
   the plan shows `ANA_API_BASE` and no key requirement; nothing is started.
