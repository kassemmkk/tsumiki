# SimKit for xschem

An xschem add-on that adds simulation, corner sweeps, Monte Carlo, per-transistor bias cards, saturation and voltage-stress reports, DRC, LVS, parasitic extraction and layout viewing. It appears as a panel on the right of the schematic and as a **SimKit** menu. It runs in the nc-apps image (xschem, ngspice, Xyce, Magic, netgen, KLayout, open PDKs).

## Examples

The xschem and PDK examples are not copied into this repo. They come from the PDK image that `ncc` mounts:

- **In the editor (SpiceSchem):** set `spiceschem.technology` (`sky130`, `gf180` or `ihp`), then run **SpiceSchem: Open PDK Examples**. Tools run through `ncc` with that PDK image (NC_PDK), which supplies the symbols, the models and the examples.
- **In xschem:** `NC_PDK=<pdk> ncc xschem /nc/pdks/<PDK>/libs.tech/xschem/<folder>/<file>.sch`; xschem's own examples are in `/nc/apps/xschem/share/doc/xschem`.

`examples/xschem_sky130_inv` is the one example kept in this repo: the sky130 inverter, with the layout used for DRC, LVS and post-layout.

## Start

Start xschem from a folder whose `xschemrc` loads SimKit, with `ncc xschem FILE.sch` or in an `ncc desktop` session:

```
cd /nc/designs/examples/xschem_sky130_inv && xschem tb_inv.sch      # sky130 inverter, with layout
```

To use SimKit in another folder, add these lines to its `xschemrc`, after the PDK setup:

```tcl
set SIMKIT_DIR /nc/designs/xschem/simkit
lappend tcl_files $SIMKIT_DIR/simkit.tcl
```

## Tabs

The centre of the xschem window has three tabs, with the SimKit panel on the right:

- **Schematic.** xschem itself, with annotations and graphs.
- **Layout.** The layout of the selected cell instance (or of the cell shown), drawn from its `.mag` (converted with Magic), `.gds` or `.oas`. It uses the PDK's KLayout layer colours and has per-layer visibility, labels, wheel zoom, drag to pan and `f` to fit. The bar shows the cursor position in µm and the layer under it. **Edit in Magic** and **KLayout** open the full editors.
- **Waves.** The raw files of the last job: one dataset per run (corners, Monte Carlo, schematic vs extracted), stacked or overlaid. Drag to zoom in x, double-click to fit, and move the cursor to read every trace. **Open raw...** loads any raw file.

Simulate, Corners, Monte Carlo and Post-layout switch to the Waves tab when they finish.

## Panel

| Button | What it does |
|---|---|
| Simulate | Netlists the testbench, runs it and loads the waves into the graphs. Measurements (`.meas`, or `meas` in `.control`) go to Reports. |
| Bias | Runs an operating point (and a transient when "Stress over transient" is on), annotates voltages and currents into the schematic, and fills the Devices tab. |
| Annotate / Clear annot. | Runs an operating point and annotates it into the schematic, or removes the annotation. |
| Corners | Runs process corners × temperatures × `.param` values, in parallel. |
| Monte Carlo | Applies mismatch to the transistors added with **Add to MC**, over N parallel runs. |
| DRC / LVS | Magic DRC, and Magic extraction + netgen LVS, on the selected cell instance (or the cell being shown). |
| Post-layout | LVS, then C or RC extraction, then the testbench simulated with the schematic and with the extracted view. Measurements are compared side by side and both waves overlaid. |
| Layout (Magic / KLayout) | Opens the cell's layout (`.mag`, `.gds`, `.oas` next to the schematic, or in `mag/`, `layout/` or `gds/`). |

**Devices tab.** Select a transistor to see its card: region (saturation, triode, subthreshold or off), Vds−Vdsat margin, Id, gm, gds, gm/Id, gm/gds, Vgs, Vth, Vov, Vds, Vdsat and voltage stress against the device's ratings. Selecting a subcircuit instance shows every transistor inside it. Inside a subcircuit (descend with `e`), its own transistors are selectable. With nothing selected, the tab summarises all transistors: counts per region, devices not in saturation, and stress findings.

**Runs tab.** Lists every run of a sweep, Monte Carlo or post-layout job. **Annotate run** (or a double-click) back-annotates that run's operating point. **Waves of run** loads that run's waves. **Overlay all** loads every run as datasets of one file (graphs with `dataset=-1`).

## Command line

The panel calls `simkit.py`, which can also be run directly on a netlist:

```
simkit.py run   tb.spice
simkit.py bias  tb.spice --tran
simkit.py sweep tb.spice --corners=tt,ff,ss --temps=-40,27,125 --param=vdd=1.6,1.8 -j 8
simkit.py mc    tb.spice --device=inv/XM9 --device=inv/XM10 -n 200 -j 12 --avt 5 --abeta 1
simkit.py drc   inv.sch
simkit.py lvs   inv.sch
simkit.py postlayout inv.sch --tb tb.spice --mode rc
```

Each run's output folder holds its netlist, log, raw file and `op.raw`, plus `results.csv` and `summary.txt` (and `bias.json`, `saturation.txt`, `stress.txt` or `compare.txt` where they apply).

## Models and limits

- **Monte Carlo.** Each selected MOSFET gets a Gaussian ΔVth, as a DC source in series with its gate, and a Δβ, as a scale on W. The sigmas follow Pelgrom: `AVT/√(W·L·m)` and `Aβ/√(W·L·m)`, with defaults of 5 mV·µm and 1 %·µm. A device inside a subcircuit varies identically in every instance of that subcircuit. To vary devices globally instead, use the PDK's own statistical models (sky130: `mc_mm_switch=1`).
- **Stress ratings** come from `DEFAULT_LIMITS` in `simkit_bias.py`. A `stress_limits.json` next to it replaces them. Check the values against your PDK's documentation. A finding is flagged at 90% of a rating.
- **Parallel runs** use one ngspice thread each. Each sky130 run loads the full model library, so the number of jobs that pays off depends on the cores and memory Docker has.
- **Post-layout** reorders the extracted subcircuit's ports to the schematic's order by name. A layout port missing from the schematic stops the run.
