# Evaluation circuits: the `suites/` folder

Where the circuits you evaluate models on live, how to add more, and how they become a
run. The folder has no fixed size or list: any number of technologies, collections and
circuits can be added, and an evaluation picks any part of it.

Commands are run from the root of this checkout.

- [The idea](#the-idea)
- [The folder](#the-folder)
- [What is in it now](#what-is-in-it-now)
- [From folder to result](#from-folder-to-result)
- [Adding circuits](#adding-circuits)
- [After an import: constraints and the area bound](#after-an-import-constraints-and-the-area-bound)
- [Choosing what to run](#choosing-what-to-run)
- [Technologies](#technologies)
- [`suites/` and `benchmarks/`](#suites-and-benchmarks)
- [Command reference](#command-reference)

## The idea

```mermaid
flowchart LR
    subgraph sources["Where circuits come from"]
        cace["CACE projects<br/>netlist, benches, limits"]
        net["Plain SPICE netlists"]
        hand["Written by hand"]
    end
    subgraph suites["suites/"]
        tech["technology/"] --> coll["collection/"] --> circ["circuit/<br/>task.json<br/>pex_manifest.json<br/>tb/*.spice"]
    end
    cace -- "eval.suite import-cace" --> circ
    net -- "eval.suite import-netlist" --> circ
    hand --> circ
    circ -- "eval.suite check --sim" --> okay["benches pass on<br/>the schematic"]
    circ -- "eval.suite build" --> file["runs/suites/NAME.json<br/>a tasks file"]
    file --> base["tsumiki-baseline<br/>no model"]
    file --> evalrun["tsumiki-eval<br/>tsumiki-compare"]
    base --> runs["runs/..."]
    evalrun --> runs
```

A circuit is a folder. A tasks file is built from any set of those folders, and it is
the same kind of file as the shipped benchmark, so every eval command takes it as
`--tasks-json`. Nothing about a circuit is recorded anywhere but in its folder.

## The folder

```
suites/
└── sky130A/                          technology: the PDK variant name
    ├── nc-catalog/                   collection: any grouping you like
    │   ├── nc0210_five_transistor_ota/       circuit
    │   │   ├── task.json             what the model is given: devices, nets, constraints, area bound
    │   │   ├── netlist.spice         the task's netlist as a file
    │   │   ├── schematic.spice       the source netlist with every model parameter, for the pre-layout check
    │   │   ├── pex_manifest.json     the post-layout tests and their limits
    │   │   ├── tb/ac.spice           one ngspice testbench per test
    │   │   ├── tb/dc.spice
    │   │   └── circuit.json          technology, license, where it came from, which benches were left out
    │   └── ...
    └── examples/
        └── nmirror_1to2/             a circuit with no benches: physical signoff only
```

| level | what it is | rule |
|---|---|---|
| technology | the PDK variant, as `NC_PDK` and `$PDK` name it: `sky130A`, `gf180mcuD`, `ihp-sg13g2`, ... | the first folder under `suites/` |
| collection | a grouping: a source, a project, a circuit class, a tape-out | any name, any depth; nest collections freely |
| circuit | one folder with a `task.json` | the folder name and the task's `id` are the same, and unique within one tasks file |

Only `task.json` is required. `pex_manifest.json` and `tb/` are needed for the electrical
workflow; a circuit without them can still be used for physical signoff.
[TESTBENCHES.md](TESTBENCHES.md) describes those two.

## What is in it now

| collection | circuits | from | benches |
|---|---|---|---|
| `suites/sky130A/nc-catalog` | 52, of which 47 can be run today | the NativeChips analog catalog in nc-apps (`examples/analog-catalog`), through its CACE projects | 106 benches with 294 limits, from CACE (92 and 257 for the 47) |
| `suites/sky130A/examples` | 1 | a plain netlist | none |

The catalog has 250 cells. 52 of them use only devices the SKY130 compiler can place
(see [Technologies](#technologies)). The import left the other 198 out and said why for
each: 190 have a device the compiler cannot place, and 8 have no CACE project. Of the
190, 130 use the extra-high-resistance poly resistor (`res_xhigh_po`), and for 105 of
those it is the only thing missing; the rest have bipolar transistors, diodes or
behavioural elements. So one more resistor in the backend would roughly triple this
collection. The 52 range from one device to 70: single transistors, current mirrors,
loads, followers, cascode stages, capacitor arrays, comparators, OTAs, bias generators, a
ring oscillator and a phase-frequency detector.

Every one of the 294 limits is met by the circuit's own schematic netlist in the
verifier's simulation (`check --sim`, under five minutes for the whole collection with
four at a time), so each is a limit a layout can pass. Four circuits needed
`check --sim --prune` to get there: their schematics missed some imported limits here,
and those were removed and recorded under `pruned` in each `circuit.json`:

| circuit | removed |
|---|---|
| `nc0029_poly_resistor` | `tc.tcr`, `tc.drift`, and the `ac` bench |
| `nc0035_mos_pseudo_resistor` | the `hp` bench |
| `nc0067_split_capacitor_array` | `codes.inl_max`, `codes.dnl_max` |
| `nc0216_inverter_based_ota` | `dc.ocm_err` |

Why the catalog's own runs met those limits and this simulation did not has not been traced.
The setups differ in three ways: the SKY130 build (TSUMIKI pins one), one model per
finger, and the solver. `nc0216`'s limit is a window of 0.1 pV around zero, which is
numerical noise; the poly resistor's capacitance is five times off, which is not.

Five of the 52 are **held back**: they use 5 V thick-oxide transistors, which the
compiler draws and the verifier refuses (see [Technologies](#technologies)). They stay in
the folder, `check` marks them `held`, and `build` leaves them out and says so, so a
model is never scored on a circuit nothing can pass. They are `nc0005`, `nc0098`,
`nc0135`, `nc0162` and `nc0196`.

## From folder to result

```bash
# 1. See what is there
ncc -i tsumiki-run python3 -m eval.suite list

# 2. Check the circuits, and run every bench on its schematic netlist
#    (add --prune after an import, to drop limits the schematic itself misses)
ncc -i tsumiki-run python3 -m eval.suite check suites/sky130A/nc-catalog --sim

# 3. Build the tasks file
ncc -i tsumiki-run python3 -m eval.suite build suites/sky130A/nc-catalog \
    --out runs/suites/nc-catalog.json --name nc-catalog

# 4. Run the no-model baseline first: it shows the circuits compile and the benches run
ncc -i tsumiki-baseline --mode row_placer --functional-pex \
    --tasks-json runs/suites/nc-catalog.json --out-dir runs/nc_catalog/row_placer

# 5. Run the models
ncc -i tsumiki-compare --models tsumiki-9b-8bit,claude \
    --tasks-json runs/suites/nc-catalog.json --out-dir runs/nc_catalog \
    -- --functional-pex --thinking-mode repair_only
```

`build` takes any number of folders, so one tasks file can mix collections, or hold a
single circuit:

```bash
ncc -i tsumiki-run python3 -m eval.suite build \
    suites/sky130A/nc-catalog/nc0210_five_transistor_ota \
    suites/sky130A/examples \
    --out runs/suites/mine.json --name mine
```

The tasks file is derived, and `runs/` is git-ignored: rebuild it whenever a circuit
changes. `list`, `check` without `--sim` and `build` need only Python 3.11, so they also
run without the image as `python3 -m eval.suite ...`.

Step 4 has been run on the whole collection (2026-12-25, 8.5 minutes). The row placer
is a naive program with no model behind it, so its failures say little about a circuit;
its passes prove that the task, the compiler, the verifier and the imported benches work
together for that circuit. The run also covered the five held-back circuits, which
failed as [Technologies](#technologies) describes; the table leaves them out.

| outcome with the row placer | circuits of the 47 |
|---|---|
| passed every stage, the imported benches included | 15 |
| laid out and signed off, then missed a post-layout limit | 6 |
| passed DRC and LVS, then failed density, aspect ratio, guard rings or finger grouping | 5 |
| failed DRC or the layer check | 5 |
| grading ran out of time | 1 |
| the row placer produced no layout | 15 |

The six that missed a limit are the result this workflow exists to give. The cascode
mirror `nc0125` is one: every limit met but its output impedance at 1 MHz, 25.4 MΩ
against a minimum of 34.1 MΩ, pulled down by the placer's wiring capacitance.

Of the 15 with no layout, 11 hit the sandbox's 45-second limit. Run again with
`TSUMIKI_SANDBOX_CPU_LIMIT=600`, one of them (`nc0192`, 22 devices) passed every stage
and the other ten ended in the placer's router with no route found; two more
(`nc0195`, `nc0579`) ended there within the limit. The last two, `nc0002_pmos` and
`nc0029_poly_resistor`, have a port that only a substrate tap or guard ring can reach
(`check` prints a note for the first), which the row placer does not draw. So for 14
circuits, most of them the larger ones (11 to 70 devices), nothing has yet shown that a
layout exists that passes: a model's run is the first real test of those.

## Adding circuits

```mermaid
flowchart TD
    q1{"Is there a<br/>CACE project?"}
    q1 -- yes --> ic["import-cace<br/>circuit + benches + limits"]
    q1 -- no --> q2{"Is there a flat<br/>SPICE netlist?"}
    q2 -- yes --> inl["import-netlist<br/>circuit only"]
    q2 -- no --> copy["Copy a circuit folder<br/>and edit task.json"]
    inl --> tb["Add benches by hand<br/>TESTBENCHES.md"]
    copy --> tb
    ic --> edit["Add constraints,<br/>review the area bound"]
    tb --> edit
    edit --> check["check --sim"]
    check --> build["build"]
```

**From a CACE project.** The circuit, its benches and its limits come across in one
step. [TESTBENCHES.md](TESTBENCHES.md#importing-from-cace) has the details and what is
left out.

```bash
python3 -m eval.suite import-cace PROJECT [PROJECT ...] --to suites/sky130A/COLLECTION
```

**From a netlist.** Any flat schematic netlist with one `.subckt` of PDK devices:

```bash
python3 -m eval.suite import-netlist my_amp.spice --to suites/sky130A/mine \
    --description "Folded-cascode OTA from the 2026 test chip"
```

The import upper-cases net names, renames the subcircuit to `TOP`, turns each device
line into a task device and estimates an area bound. A FET line's `w` is the total width
over its `nf` fingers, as SKY130 schematics write it; the task stores the width of one
finger. `mult=` and `m=` both mean the number of copies.

**By hand.** Copy a circuit folder, rename it, and edit `task.json`. Keep `id` equal to
the folder name and `netlist` in step with `devices`.

Both imports refuse a netlist that is hierarchical, has an ideal element (`R1 a b 1k`),
or uses a device the technology's backend cannot place, and name the lines. They refuse
to overwrite a circuit folder unless `--force` is given, because the folder may hold
constraints written by hand.

Import needs PyYAML for CACE projects. The image has it, and so does any Python that has
CACE installed. A project outside this checkout is not visible in the container unless
it is mounted; `DESIGNS` does that:

```bash
DESIGNS=/path/to/analog-catalog ncc -i tsumiki-run python3 -m eval.suite import-cace \
    /nc/designs/lib/*/*/nc*/ --to suites/sky130A/nc-catalog
```

## After an import: constraints and the area bound

An import cannot know which devices must match. It writes a task with guard rings
required and no other constraint, which tests only whether the layout is clean and
connected. To test analog layout quality, add constraints to `constraints` in
`task.json`. The verifier checks each one in the geometry.

Devices are selected by what they are, not by name:

```json
"constraints": {
  "guard_rings": true,
  "symmetric_pairs": [
    {"a": {"kind": "nfet", "gate": "INP"}, "b": {"kind": "nfet", "gate": "INN"},
     "nets": [["INP", "INN"]], "route_mirror": false}
  ],
  "matching_groups": [
    {"id": "tail_mirror",
     "members": [{"kind": "nfet", "gate": "IB", "drain": "TAIL", "w_um": 4.0, "l_um": 2.0},
                 {"kind": "nfet", "gate": "IB", "drain": "IB",   "w_um": 4.0, "l_um": 2.0}],
     "common_centroid": true, "centroid_tolerance_um": 0.005,
     "same_orientation": true, "check_second_moment": false}
  ],
  "net_classes": {
    "VDD": {"power": true, "min_width_um": 0.6},
    "VSS": {"power": true, "min_width_um": 0.6}
  },
  "dummies": [],
  "differential_nets": [],
  "coupling_pairs": [],
  "max_aspect_ratio": 4.0
}
```

| constraint | what the verifier requires |
|---|---|
| `guard_rings` | every transistor and poly resistor is inside a closed guard ring, and each ring is tied to one named net |
| `symmetric_pairs` | devices `a` and `b` are mirror images about a vertical axis; `nets` lists net pairs that belong to the two sides |
| `matching_groups` | the members share a centroid within the tolerance (`common_centroid`) and an orientation |
| `net_classes` | a net's wires are at least `min_width_um` wide; `power: true` marks a supply |
| `dummies` | dummy devices at both ends of an array |
| `differential_nets`, `coupling_pairs` | net pairs whose extracted capacitances are reported and compared |

A selector takes `kind`, `gate`, `drain`, `w_um` (finger width) and `l_um`, and
`{"any_of": [selector, ...]}` for a device split into several. The shipped benchmark
files and `examples/amp_e1/make_amp_e1_task.py` are the worked examples.

`area_bound_um2` is the largest area a layout may have. The import sets it to 7.5 times
a footprint estimate of the devices, which is where the shipped benchmark's bounds sit
(3.2 to 12 times the same estimate). That is loose: the four baseline layouts above used
25 to 38 % of it. Tighten it once a baseline run shows what a plain layout needs, or
import with `--area-factor`. The density stage (`rho >= 0.10`) rejects sparse layouts
whatever the bound is.

Run `check` after every edit.

## Choosing what to run

There is no required size. What to weigh:

- **Variety beats volume.** The published figures are computed per circuit family, and
  the confidence intervals resample families, so twenty circuits of twenty families say
  more than sixty variants of five. Set `family` in `task.json` to the topology.
- **Run the baseline first.** A circuit the row placer cannot get through DRC and LVS is
  more often a problem with the circuit file than a hard circuit.
- **Benches cost time.** A physical-only trial is graded in seconds; each bench adds an
  extraction and a simulation.
- **Start with `--limit`.** `tsumiki-eval --limit 3` runs the first three tasks.

## Technologies

A technology is usable when TSUMIKI has a backend for it. Today that is one:

| technology | compile | grade | devices |
|---|---|---|---|
| `sky130A` | yes | yes | `nfet_01v8`, `nfet_01v8_lvt`, `pfet_01v8`, `pfet_01v8_lvt`, `pfet_01v8_hvt`, `cap_mim_m3_1`, `res_high_po_0p35`, `res_high_po_0p69` |
| `sky130A`, thick oxide | yes | **no** | `nfet_g5v0d10v5`, `pfet_g5v0d10v5`, `nfet_03v3_nvt`, `nfet_05v0_nvt` |
| any other | no | no | |

The second row is a gap between the two halves of TSUMIKI. The compiler has those four
transistors; the verifier's layer check (`verifier/gds.py`) rejects the thick-oxide
layers they are drawn on (75/20, 125/20, 81/60) before DRC runs, so a layout with one
fails whatever else is right. A one-transistor layout of each of the twelve devices was
graded to find this: the eight in the first row can pass, these four cannot. No upstream
benchmark task uses them. `eval/suite.py` lists them in `VERIFIER_REFUSES` and holds
such circuits back; approve the layers in the verifier and delete the entries to bring
them in. `build --include-held` writes them anyway.

`python3 -m eval.suite list` prints the technologies that have a backend. A circuit
folder for another technology can be kept under `suites/<technology>/`: `list` shows it
marked "no backend", `build` leaves it out and says so, and the imports refuse it,
because they read the device list from the backend.

What a new technology needs, in the order the pieces depend on each other:

```mermaid
flowchart TD
    pdk["PDK image mounted by ncc<br/>NC_PDK=gf180, NC_PDK=ihp, ...<br/>(nc-apps has these images)"] --> tech
    tech["tsumiki/backends/NAME_tech.json<br/>layers, routing rules, device bindings"] --> backend
    backend["tsumiki/backends/NAME_backend.py<br/>a PDKBackend: PCells, pins, vias, guard rings"] --> sandbox
    sandbox["tsumiki/api/sandbox_entry_v2.py<br/>choose the backend per task<br/>(today it always makes Sky130Backend)"] --> apidoc
    apidoc["tsumiki/docs/API_DOC.md<br/>regenerated for the technology's rules"] --> verifier
    verifier["verifier/<br/>pdk_config.py paths, Magic tech and netgen setup,<br/>device recognition in verify.py, density and MIM rules"] --> suite
    suite["suites/NAME/...<br/>import, build and run as for sky130A"]
```

The compiler side has an interface for this (`tsumiki/backends/base.py`). The verifier
side does not yet: its file names, device model names and several rule values are
SKY130's, in about twenty files under `verifier/`. Neither is done by adding circuit
folders, and a result for a second technology should not be expected before both are.

## `suites/` and `benchmarks/`

| | `benchmarks/` | `suites/` |
|---|---|---|
| What | the published 253-task SKY130 benchmark | your circuits |
| Changes | never: published results refer to it, and Blind-Elec-26 is frozen by checksum | whenever you like |
| Form | finished tasks files | circuit folders; tasks files are built from them |
| Use | comparing with published numbers | everything else |

Both produce the same kind of tasks file, so one run can be repeated on either.

## Command reference

```
python3 -m eval.suite list [DIR ...]
python3 -m eval.suite check [DIR ...] [--sim] [--prune] [--jobs N] [--work DIR]
python3 -m eval.suite build DIR ... --out FILE [--name NAME] [--technology T] [--no-pex] [--include-held]
python3 -m eval.suite import-netlist FILE --to DIR [--id ID] [--subckt NAME] [--family F]
                                     [--description TEXT] [--license L] [--area-factor X] [--force]
python3 -m eval.suite import-cace PROJECT ... --to DIR [--netlist FILE] [--benches DIR]
                                  [--id ID] [--family F] [--timeout S] [--area-factor X] [--force]
```

| command | what it does |
|---|---|
| `list` | every circuit under the folders (default `suites/`): technology, device count, bench count |
| `check` | validates each `task.json`, manifest and bench against the verifier's own rules. `--sim` also runs every bench on the schematic netlist and prints each measurement beside its limits; it needs the image. Exit code 1 if any circuit fails. |
| `build` | writes the tasks file. `--no-pex` leaves the benches out. Circuits that fail `check` or have no backend are left out and listed. |
| `import-netlist` | one circuit from a flat netlist |
| `import-cace` | one circuit per CACE project, with benches and limits |

`--to` names the collection folder. The technology is the first folder under `suites/`
in that path, or `--technology`.
