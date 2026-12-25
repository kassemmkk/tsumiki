# Testbenches

How a circuit's post-layout tests are written, where they live, how to bring them in
from a CACE project, and how to check them before any layout exists.

Testbenches belong to a circuit, so they live in the circuit's folder under `suites/`
([EVALUATION.md](EVALUATION.md)). They are used by the electrical workflow
([WORKFLOWS.md](WORKFLOWS.md#b-physical-and-electrical-signoff)).

- [What a circuit's tests are](#what-a-circuits-tests-are)
- [How the verifier runs a test](#how-the-verifier-runs-a-test)
- [The manifest](#the-manifest)
- [The bench file](#the-bench-file)
- [Importing from CACE](#importing-from-cace)
- [Writing a bench by hand](#writing-a-bench-by-hand)
- [Checking benches before layout](#checking-benches-before-layout)
- [Limits of the electrical tests](#limits-of-the-electrical-tests)

## What a circuit's tests are

Two things in the circuit's folder:

```
suites/sky130A/nc-catalog/nc0210_five_transistor_ota/
├── pex_manifest.json     the list of tests: which bench, which measurements, their limits
└── tb/
    ├── ac.spice          an ngspice deck: stimulus, analysis, measurements
    └── dc.spice
```

A test is one bench and the measurements it must produce. A measurement passes when its
value is within the manifest's limits. The circuit passes when every test does. There is
no limit on the number of tests or measurements.

## How the verifier runs a test

The bench never names a file on disk. It has two placeholders, and the verifier fills
them:

```mermaid
flowchart TD
    gds["output.gds<br/>passed DRC and LVS"] --> ext["Magic extraction<br/>R and C, no thresholds"]
    ext --> pex["Extracted netlist<br/>nets renamed to the task's port names"]
    pex --> dut["dut_pex.spice<br/>extracted netlist +<br/>.subckt DUT_WRAPPER in the task's port order"]
    tb["tb/NAME.spice"] --> render["bench.spice<br/>@@PDK_LIB@@ becomes .lib PDK/libs.tech/ngspice/sky130.lib.spice tt<br/>a solver option line is added"]
    dut --> run
    render --> run["ngspice -b bench.spice<br/>CPU, memory and file-size limits; the test's timeout"]
    run --> log["ngspice.log<br/>RESULT name = value"]
    man["pex_manifest.json<br/>min and max per measurement"] --> cmp
    log --> cmp{"every value<br/>within limits?"}
    cmp -- yes --> ok["test passes"]
    cmp -- no --> fb["failed measurements<br/>go into the model's feedback"]
```

`verifier/electrical.py` does this, in `runs/.../round_NN/grade/` for a trial. The files
it wrote (`bench.spice`, `dut_pex.spice`, `ngspice.log`) stay there, so a failed test can
be run again by hand.

## The manifest

```json
{
  "pex_mode": "RC",
  "credit_unit": "metric",
  "tests": [
    {
      "id": "ac",
      "tb": "tb/ac.spice",
      "corner": "tt",
      "temperature_C": 27,
      "timeout_seconds": 120,
      "measures": [
        {"name": "a0db", "unit": "dB", "min": 30.5},
        {"name": "ugf",  "unit": "Hz", "min": 16.5e6},
        {"name": "pm",   "unit": "deg", "min": 60, "max": 120}
      ]
    }
  ]
}
```

| field | rule |
|---|---|
| `pex_mode` | `"RC"` (resistance and capacitance) or `"C"` |
| `credit_unit` | `"metric"`: partial credit per measurement; `"test"`: per test. A pass needs every test either way. |
| `tests[].id` | letters, digits, `_` and `-`; unique in the manifest |
| `tests[].tb` | the bench file, relative to the circuit's folder, and inside it |
| `tests[].corner`, `temperature_C` | `"tt"` and `27`. Scored tests are typical only; see [the limits](#limits-of-the-electrical-tests). |
| `tests[].timeout_seconds` | more than 0, at most 600 |
| `measures[].name` | the name the bench prints; starts with a letter; letters, digits and `_` |
| `measures[].unit` | any text, not empty |
| `measures[].min`, `max` | at least one, finite |

A measurement can also be computed from other printed values:

```json
{"name": "tphl_worst", "unit": "s", "sources": ["tphl_a", "tphl_b"], "reduce": "max", "max": 2e-9}
```

`reduce` is `identity`, `max`, `min`, `mean` or `difference`, with optional `scale`,
`offset` and `absolute`. A measurement can also come from a waveform the verifier
exports and analyses itself, for settling time (`"kind": "settling"`) and oscillation
frequency (`"kind": "frequency"`); `benchmarks/pex_testbenches*/` has examples, and
`verifier/pex_support/waveform_manifest.py` lists the fields.

## The bench file

```spice
* Five-transistor OTA: open-loop AC response
@@PDK_LIB@@
.include dut_pex.spice
.temp 27
VVDD VDD 0 1.8
VVSS VSS 0 0
Ib VDD IB 10u
Cl OUT 0 1p
Vcm cm 0 0.9
Vdm dm 0 dc 0 ac 1
Einp INP cm dm 0 0.5
Einn INN cm dm 0 -0.5
XDUT VDD VSS INP INN OUT IB DUT_WRAPPER
.control
ac dec 20 10 1e9
let vm = abs(v(OUT))
meas ac a0 find vm at=10
let a0db = 20*log10(a0)
meas ac ugf when vm=1 fall=1
echo RESULT a0db = $&a0db
echo RESULT ugf = $&ugf
.endc
.end
```

The rules, all of which `eval.suite check` tests:

| rule | why |
|---|---|
| Exactly one line `@@PDK_LIB@@`, and no `.lib` line | the verifier supplies the PDK models and the corner |
| Exactly one `.include`, and it is `.include dut_pex.spice` | the bench can read nothing else |
| Exactly one `.temp`, and it is `.temp 27` | scored tests are at 27 °C |
| The circuit is instantiated as `DUT_WRAPPER`, with nets in the order of the task's `ports` | the wrapper hides the extracted netlist's own name and port order |
| Each measurement is printed once as `RESULT name = value` | `echo RESULT ugf = $&ugf`. A bare `name = value` line, as `meas` prints, is also read when there is no `RESULT` line for that name. |
| No `shell`, `cd`, `source`, `write`, `wrdata`, `load`, `codemodel`, `osdi`, `alias`, no `;`, no backquote | a bench cannot run commands or touch files |
| No `.option klu` or `sparse` | the verifier chooses the solver: KLU for `op`, `dc`, `tran`, `ac`; the default otherwise |
| Only port nets are probed | an extracted layout does not keep the schematic's internal net or device names |

## Importing from CACE

CACE describes a circuit's characterization in one YAML file: pins, conditions,
parameters with limits, and for each parameter an ngspice template. That is the same
information a TSUMIKI circuit needs, in a different form, so one command converts it:

```bash
python3 -m eval.suite import-cace PROJECT [PROJECT ...] --to suites/sky130A/COLLECTION
```

`PROJECT` is a folder with `cace/NAME.yaml`, or the YAML file itself. Any number can be
given, and a shell pattern is the way to import a library:

```bash
python3 -m eval.suite import-cace ~/nc-apps/examples/analog-catalog/lib/*/*/nc*/ \
    --to suites/sky130A/nc-catalog
```

Each project prints `ok` with its device and bench counts, or `skip` with the reason.
Benches that could not be converted are listed under their circuit, and recorded in
`circuit.json`.

What becomes what:

| in the CACE project | in the circuit folder |
|---|---|
| `name`, `description` | the circuit's `id` and description |
| `<netlist path>/schematic/NAME.spice` | `task.json` (devices, ports, netlist), `netlist.spice`, `schematic.spice` |
| each `parameters:` entry with `tool: ngspice` | one test in `pex_manifest.json` and one `tb/ENTRY.spice` |
| `spec:` `minimum` and `maximum` of each variable | `min` and `max` of the measurement; a variable with neither is not scored |
| a unit with a prefix (`uA`, `pF`, `mV`) | the value in the base unit, as CACE gives it to ngspice |
| `.lib CACE{PDK_ROOT}/... CACE{corner}` | `@@PDK_LIB@@` |
| `.include CACE{DUT_path}` | `.include dut_pex.spice` |
| `.temp CACE{temperature}` | `.temp 27` |
| `CACE{vdd}` and every other condition | its `typical` value |
| `CACE[expression]` | the number it evaluates to |
| `x1 ... NAME`, the circuit's instance | `XDUT ... DUT_WRAPPER` |
| `echo $&a $&b > CACE{simpath}/CACE{filename}_CACE{N}.data` | `echo RESULT a = $&a` and `echo RESULT b = $&b` |
| parameters run by Magic or Netgen (area, DRC, LVS) | nothing: the verifier's own stages cover them |

What is left out, and why:

- **Every corner but typical.** CACE sweeps process, supply and temperature. TSUMIKI
  scores one point: `tt`, 27 °C, each condition at its typical value. The CACE limits
  are kept as they are, and since they were set to hold over the whole sweep they are
  looser than a typical-only limit would be. Tighten them in `pex_manifest.json` if you
  want the typical point to discriminate more.
- **Benches that read inside the circuit.** A bench that measures `v(x1.n5)` or a
  device's operating point works on a schematic and not on an extracted layout. The
  import leaves the whole bench out and names the node. Rewrite the measurement in terms
  of port voltages and currents to get it back.
- **Benches that break a bench rule**, for example one that uses `cd` or `wrdata`.
- **xschem templates, unless you point at their netlists.** CACE's templates are usually
  schematics (`cace/templates/ac.sch`), and the import reads ngspice text. It looks for
  `ac.spice` in each `--benches DIR` first, then in the templates folder and in the
  project's `spice/` folder. For a project that has only `.sch` templates, run `cace`
  once. Its run folder then holds every bench netlisted, with one set of conditions
  filled in: `runs/RUN_.../parameters/PARAMETER/run_NN/ac.spice`. Give the run that used
  the typical conditions with `--benches`, once per parameter:

  ```bash
  python3 -m eval.suite import-cace my_ota --to suites/sky130A/mine \
      --benches my_ota/runs/RUN_2026-12-24_17-27-55/parameters/dc_params/run_04
  ```

  The import sets the temperature to 27 and replaces the model library, the include and
  the result line as for a template. Every other condition is the one that run used, so
  check the supply and bias values in the bench it writes. Without `--benches` such a
  project imports the circuit with no benches and names the files it wanted.
- **Circuits with devices the compiler cannot place**, hierarchical netlists, and
  projects with no schematic netlist. `--netlist FILE` names the netlist when it is
  not at `<netlist path>/schematic/NAME.spice`.

One thing is added. A CACE bench often starts a result at `-1e+30` so that a failed
measurement still writes a number. With a limit that has only a maximum, that number
would pass. The import gives such a measurement a minimum of `-1e+29`, so a failed
measurement fails.

For the NativeChips catalog this gave 106 benches over 50 of the 52 circuits. Nine
benches were left out: eight read a node inside the circuit, and one uses `cd`. Two
more were removed by `check --sim --prune`, described [below](#checking-benches-before-layout).

## Writing a bench by hand

For a circuit that has no CACE project:

1. Write `tb/NAME.spice` following [the rules](#the-bench-file). Start from a bench of a
   similar circuit: `benchmarks/pex_testbenches/` has 20, from OTAs to a capacitor DAC,
   and `suites/sky130A/nc-catalog/` has the imported ones.
2. Use the task's port names, in the task's port order, on the `XDUT` line. The ports
   are in `task.json`; net names are upper-case there, and ngspice does not mind case.
3. Print each measurement with `echo RESULT name = $&name`.
4. Write `pex_manifest.json` with one test per bench. To choose limits, leave them wide,
   run `check --sim`, read the schematic's values, and set limits from them with the
   margin you want a layout to keep.
5. Run `check --sim` again.

An xschem testbench becomes a bench the same way: netlist it (`xschem -n -s -q -x`),
then replace the model library line, the circuit's include and the temperature line with
the three lines the rules require, and turn the measurements into `RESULT` lines.

## Checking benches before layout

```bash
ncc -i tsumiki-run python3 -m eval.suite check suites/sky130A/nc-catalog --sim
```

`check` validates every manifest and bench against the rules above, using the
verifier's own code. `--sim` then runs each bench on the circuit's schematic netlist in
place of an extracted one, and prints every measurement beside its limits:

```
ok   suites/sky130A/nc-catalog/nc0210_five_transistor_ota
    ac.a0db = 40.1483 -  [30.498 .. ]  ok
    ac.ugf = 23424300.0 Hz  [16501000.0 .. ]  ok
    ac.pm = 85.6857 -  [76.862 .. ]  ok
    dc.iq = 2.83452e-05 A  [-1e+29 .. 3.1449e-05]  ok
    dc.vos = -0.00232036 V  [-0.0059549 .. 0.0010739]  ok
...
47 of 52 circuits ok, 5 held back (build leaves them out)
```

`held` marks a circuit with a device the verifier refuses to grade
([EVALUATION.md](EVALUATION.md#technologies)); its benches are still simulated.

A circuit that fails here cannot be passed by any layout, so fix the bench, the limits
or the netlist before spending model time on it. The simulation files are under
`runs/suite_check/<circuit>/<test>/`. `--jobs N` sets how many circuits are simulated at
once (4 by default); the 52 catalog circuits take under five minutes.

`--prune` is the quick fix for an import. It removes each limit the schematic misses,
and a whole bench when every limit in it is missed or the bench does not run, then
records what it removed under `pruned` in `circuit.json`:

```bash
ncc -i tsumiki-run python3 -m eval.suite check suites/sky130A/mine --sim --prune
```

It changes the package, so read what it lists. A limit removed this way is one no
layout is scored on any more; to keep it, widen it by hand in `pex_manifest.json`
instead.

Before simulating, each multi-finger transistor is rewritten as one model per finger
(`verifier/schematic_models.py`), which is how an extracted layout describes it. Two
things follow. The check compares like with like. And a netlist that simulates
elsewhere with `nf=4` on one model can give slightly different numbers here: in the
image's ngspice, some SKY130 model bins also fail outright with `nf` above 1 and work
per finger.

## Limits of the electrical tests

- One corner and one temperature are scored: `tt`, 27 °C. The manifest check refuses
  anything else.
- No Monte Carlo, so mismatch does not show up; matching is checked geometrically, by
  the task's constraints.
- Only ngspice, and only the analyses it runs in batch mode.
- The PDK models are SKY130's. A bench for another technology needs that technology's
  backend first ([EVALUATION.md](EVALUATION.md#technologies)).
- Internal nodes and device operating points cannot be measured.
- A bench's own timeout is at most 600 s, and grading one layout with its benches is
  cut off at 420 s unless `TSUMIKI_GRADE_TIMEOUT` raises it.
