#!/usr/bin/env python3
"""SimKit: parallel SPICE runs for xschem netlists.

Commands (all take the netlist xschem wrote, e.g. ~/.xschem/simulations/tb.spice):

  run    NETLIST            one simulation, the netlist as it is
  op     NETLIST            an operating point with device currents saved, for
                            xschem's "Annotate Operating Point"
  sweep  NETLIST            corners x temperatures x parameter values, in parallel
  mc     NETLIST --device CELL/INST ...
                            Monte Carlo mismatch on the named devices, in parallel

Every run gets its own folder under --out with the netlist it ran, its log, its
raw file and an operating-point raw file (op.raw) for back-annotation.
results.csv and summary.txt are written in --out; for several runs,
all_<name>.raw joins the runs' raw files so that xschem graphs with
dataset=-1 draw every run on top of each other.

Monte Carlo model: each selected MOSFET gets a threshold shift dVth, inserted as
a DC source in series with its gate, and a current-factor change dBeta, applied
as a W scale. Both are Gaussian with Pelgrom sigmas
    sigma(dVth)  = AVT   / sqrt(W*L*m)     AVT in mV*um
    sigma(dBeta) = ABETA / sqrt(W*L*m)     ABETA in %*um
A device inside a subcircuit gets one value per run, shared by every instance
of that subcircuit (the netlist has one copy of it).
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import itertools
import math
import os
import random
import re
import shutil
import statistics
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

CORNER_RE = re.compile(r"^(tt|ff|ss|sf|fs|ll|hh|hl|lh)(_(ll|hl|lh|hh))?(_mm)?$", re.I)
NUM_RE = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
MEAS_RE = re.compile(r"^\s*([A-Za-z_][\w.\[\]@:#()-]*)\s*=\s*(" + NUM_RE + r")(?:\s|$)")
ANALYSIS_RE = re.compile(r"^\s*\.(tran|ac|dc|op|noise|tf|sens|pz|disto|pss|sp|four|meas|measure|step|print|plot|probe)\b", re.I)
SCALE = {"t": 1e12, "g": 1e9, "meg": 1e6, "k": 1e3, "m": 1e-3, "u": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15, "mil": 25.4e-6}


def spice_number(text: str) -> float:
    m = re.match(r"^\s*(" + NUM_RE + r")(meg|mil|[tgkmunpf])?", text.strip(), re.I)
    if not m:
        raise ValueError(f"not a number: {text!r}")
    return float(m.group(1)) * SCALE.get((m.group(2) or "").lower(), 1.0)


# ----------------------------------------------------------------------------
# Netlist handling


@dataclass
class Netlist:
    path: Path
    lines: list[str]  # logical lines: continuation lines joined

    @classmethod
    def read(cls, path: Path) -> "Netlist":
        logical: list[str] = []
        for raw in path.read_text(errors="replace").splitlines():
            if raw.startswith("+") and logical and not logical[-1].lstrip().startswith(("*", ".control")):
                logical[-1] += " " + raw[1:].strip()
            else:
                logical.append(raw)
        return cls(path, logical)

    def copy(self) -> "Netlist":
        return Netlist(self.path, list(self.lines))

    def text(self) -> str:
        return "\n".join(self.lines) + "\n"

    # -- paths -------------------------------------------------------------
    def absolutize_includes(self) -> None:
        base = self.path.parent
        out = []
        for line in self.lines:
            m = re.match(r"^(\s*\.(?:include|inc|lib)\s+)(\"?)([^\s\"]+)(\"?)(.*)$", line, re.I)
            if m and not m.group(3).startswith(("/", "$")):
                p = (base / m.group(3)).resolve()
                line = f"{m.group(1)}{m.group(2)}{p}{m.group(4)}{m.group(5)}"
            out.append(line)
        self.lines = out

    # -- corners, temperature, parameters ------------------------------------
    def lib_corners(self) -> list[int]:
        """Indexes of `.lib FILE CORNER` lines whose section looks like a process corner."""
        idx = []
        for i, line in enumerate(self.lines):
            parts = line.split()
            if len(parts) >= 3 and parts[0].lower() == ".lib" and CORNER_RE.match(parts[-1]):
                idx.append(i)
        return idx

    def set_corner(self, corner: str) -> None:
        idx = self.lib_corners()
        if not idx:
            raise SystemExit("simkit: no '.lib <file> <corner>' line in the netlist to change the corner in")
        for i in idx:
            parts = self.lines[i].split()
            lib = parts[1]
            # sky130 reduced libraries (sky130.lib.spice.tt.red) hold one corner only.
            red = re.match(r"^(.*\.lib\.spice)\.(\w+)\.red$", lib)
            if red and red.group(2).lower() != corner.lower():
                alt = f"{red.group(1)}.{corner}.red"
                lib = alt if Path(os.path.expandvars(alt)).exists() else red.group(1)
            self.lines[i] = " ".join([parts[0], lib, corner])

    def set_temp(self, temp: float) -> None:
        self.lines = [l for l in self.lines if not re.match(r"^\s*\.temp\b", l, re.I)]
        self._insert_before_end([f".temp {temp:g}", f".option temp={temp:g}"])

    def set_param(self, name: str, value: str) -> None:
        pat = re.compile(r"^(\s*\.param\b.*?\b" + re.escape(name) + r"\s*=\s*)(\{[^}]*\}|'[^']*'|\S+)", re.I)
        done = False
        for i, line in enumerate(self.lines):
            if pat.match(line):
                self.lines[i] = pat.sub(lambda m: m.group(1) + value, line, count=1)
                done = True
        if not done:
            self._insert_before_end([f".param {name}={value}"])

    def _insert_before_end(self, new: list[str]) -> None:
        # top-level cards go before the first .control block or .end, outside subcircuits
        depth = 0
        for i, line in enumerate(self.lines):
            low = line.strip().lower()
            if low.startswith(".subckt"):
                depth += 1
            elif low.startswith(".ends"):
                depth -= 1
            elif depth == 0 and (low.startswith(".control") or low == ".end"):
                self.lines[i:i] = new
                return
        self.lines.extend(new)

    # -- operating point ----------------------------------------------------
    def to_op(self, raw_name: str = "op.raw") -> None:
        """Strip analyses and control blocks; run an OP that saves device currents."""
        out, in_ctrl = [], False
        for line in self.lines:
            low = line.strip().lower()
            if low.startswith(".control"):
                in_ctrl = True
                continue
            if in_ctrl:
                if low.startswith(".endc"):
                    in_ctrl = False
                continue
            if ANALYSIS_RE.match(line) or low.startswith(".save") or low == ".end":
                continue
            out.append(line)
        out += [".option savecurrents", ".control", "save all", "op", f"write {raw_name}", ".endc", ".end"]
        self.lines = out

    # -- Monte Carlo ----------------------------------------------------------
    def find_device(self, cell: str, inst: str) -> int:
        """Line index of instance INST inside .subckt CELL (top level when CELL is empty)."""
        want = {inst.lower(), ("x" + inst).lower()}
        scope = ""
        for i, line in enumerate(self.lines):
            parts = line.split()
            if not parts:
                continue
            low = parts[0].lower()
            if low == ".subckt" and len(parts) > 1:
                scope = parts[1].lower()
            elif low == ".ends":
                scope = ""
            elif scope == cell.lower() and low in want:
                return i
        where = f"subcircuit {cell}" if cell else "the top level"
        raise SystemExit(f"simkit: device {inst} not found in {where} of {self.path}")

    def perturb(self, cell: str, inst: str, dvth: float, dbeta: float) -> None:
        i = self.find_device(cell, inst)
        parts = self.lines[i].split()
        name = parts[0]
        if len(parts) < 6:
            raise SystemExit(f"simkit: {name} does not look like a MOSFET: {self.lines[i]}")
        gate = parts[2]
        inner = f"{gate}__mm_{name}"
        parts[2] = inner
        parts = [_scale_param(p, "w", 1.0 + dbeta) for p in parts]
        self.lines[i] = " ".join(parts)
        self.lines.insert(i, f"Vmm_{name} {inner} {gate} DC {dvth:.6e}")


def _scale_param(tok: str, key: str, factor: float) -> str:
    m = re.match(r"^(" + key + r")=(.+)$", tok, re.I)
    if not m:
        return tok
    try:
        return f"{m.group(1)}={spice_number(m.group(2)) * factor:.6g}"
    except ValueError:
        return f"{m.group(1)}={{({m.group(2).strip('{}')})*{factor:.6g}}}"


def device_area(line: str) -> float:
    """W*L*m in um^2 (sky130-style W and L in um; SI values are converted)."""
    vals = {}
    for tok in line.split():
        m = re.match(r"^(w|l|m|mult|nf)=(.+)$", tok, re.I)
        if m:
            try:
                vals[m.group(1).lower()] = spice_number(m.group(2))
            except ValueError:
                pass
    w, l = vals.get("w", 1.0), vals.get("l", 1.0)
    if w < 1e-3:  # given in metres
        w *= 1e6
    if l < 1e-3:
        l *= 1e6
    return max(w * l * vals.get("m", 1.0) * vals.get("mult", 1.0), 1e-6)


# ----------------------------------------------------------------------------
# Running


@dataclass
class Job:
    name: str
    netlist: Netlist
    labels: dict = field(default_factory=dict)
    op: bool = True


@dataclass
class Result:
    job: Job
    ok: bool
    seconds: float
    measures: dict
    rundir: Path
    error: str = ""


def spiceinit_text() -> str:
    pdk_root, pdk = os.environ.get("PDK_ROOT"), os.environ.get("PDK")
    text = ""
    for sub in ("combined", "ngspice"):
        if pdk_root and pdk:
            p = Path(pdk_root) / pdk / "libs.tech" / sub / "spinit"
            if p.exists():
                text = p.read_text()
                break
    # one thread per simulation: the parallelism is across runs
    text = re.sub(r"^\s*set\s+num_threads\s*=.*$", "set num_threads=1", text, flags=re.M)
    return text or "set ngbehavior=hsa\nset ng_nomodcheck\n"


def sim_command(sim: str, netlist: Path) -> list[str]:
    if sim == "xyce":
        return ["Xyce", "-quiet", netlist.name]
    return ["ngspice", "-b", netlist.name]


SIM_ENV = dict(os.environ, OMP_NUM_THREADS="1")  # parallel runs: one thread each


def run_job(job: Job, outdir: Path, sim: str, timeout: float) -> Result:
    rundir = outdir / job.name
    if rundir.exists():
        shutil.rmtree(rundir)
    rundir.mkdir(parents=True)
    if sim == "ngspice":
        (rundir / ".spiceinit").write_text(spiceinit_text())
    net = rundir / "netlist.spice"
    net.write_text(job.netlist.text())
    t0 = time.time()
    err = ""
    try:
        proc = subprocess.run(sim_command(sim, net), cwd=rundir, capture_output=True, text=True, timeout=timeout, env=SIM_ENV)
        log = proc.stdout + "\n" + proc.stderr
        ok = proc.returncode == 0
        if not ok:
            err = f"exit {proc.returncode}"
    except subprocess.TimeoutExpired as e:
        log = (e.stdout or "") if isinstance(e.stdout, str) else ""
        ok, err = False, f"timeout after {timeout:g}s"
    except FileNotFoundError as e:
        log, ok, err = str(e), False, str(e)
    (rundir / "sim.log").write_text(log)
    measures = parse_measures(log, rundir)
    if job.op and ok and sim == "ngspice":
        opnet = job.netlist.copy()
        opnet.to_op("op.raw")
        (rundir / "op.spice").write_text(opnet.text())
        p = subprocess.run(sim_command(sim, rundir / "op.spice"), cwd=rundir, capture_output=True, text=True, timeout=timeout, env=SIM_ENV)
        (rundir / "op.log").write_text(p.stdout + "\n" + p.stderr)
    if ok and re.search(r"simulation\(s\) aborted|Simulation interrupted|^\s*Error: .*(no such|not found|singular|timestep too small)", log, re.M | re.I):
        bad = [l.strip() for l in log.splitlines() if re.search(r"abort|interrupt|^\s*error", l, re.I)]
        if any("measure" not in l.lower() for l in bad):
            ok, err = False, next(l for l in bad if "measure" not in l.lower())
    warnings = [l.strip() for l in log.splitlines() if re.match(r"^\s*Error: measure", l)]
    if warnings:
        (rundir / "warnings.txt").write_text("\n".join(warnings) + "\n")
        err = err or f"{len(warnings)} measure(s) failed"
    return Result(job, ok, time.time() - t0, measures, rundir, err)


def parse_measures(log: str, rundir: Path) -> dict:
    out: dict[str, float] = {}
    skip = {"temp", "tnom", "time", "freq"}
    for line in log.splitlines():
        m = MEAS_RE.match(line)
        if m and m.group(1).lower() not in skip:
            out[m.group(1).lower()] = float(m.group(2))
    for mt in sorted(rundir.glob("*.mt[0-9]*")):  # Xyce .measure output
        for line in mt.read_text(errors="replace").splitlines():
            m = MEAS_RE.match(line)
            if m:
                out[m.group(1).lower()] = float(m.group(2))
    return out


def run_all(jobs: list[Job], outdir: Path, sim: str, workers: int, timeout: float) -> list[Result]:
    outdir.mkdir(parents=True, exist_ok=True)
    results: list[Result] = []
    total = len(jobs)
    print(f"simkit: {total} run(s), {workers} in parallel, {sim}, output {outdir}", flush=True)
    with cf.ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(run_job, j, outdir, sim, timeout): j for j in jobs}
        for n, fut in enumerate(cf.as_completed(futs), 1):
            r = fut.result()
            results.append(r)
            state = "ok" if r.ok else f"FAILED ({r.error})"
            meas = " ".join(f"{k}={v:.4g}" for k, v in sorted(r.measures.items()))
            print(f"[{n}/{total}] {r.job.name} {state} {r.seconds:.1f}s {meas}", flush=True)
    order = {j.name: i for i, j in enumerate(jobs)}
    results.sort(key=lambda r: order[r.job.name])
    write_reports(results, outdir)
    return results


# ----------------------------------------------------------------------------
# Reports


def write_reports(results: list[Result], outdir: Path) -> None:
    label_keys = sorted({k for r in results for k in r.job.labels})
    meas_keys = sorted({k for r in results for k in r.measures})
    with open(outdir / "results.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["run", "ok", *label_keys, *meas_keys, "seconds", "dir"])
        for r in results:
            w.writerow([r.job.name, int(r.ok), *[r.job.labels.get(k, "") for k in label_keys],
                        *[_fmt(r.measures.get(k)) for k in meas_keys], f"{r.seconds:.2f}", str(r.rundir)])

    lines = [f"SimKit results: {outdir}", f"runs: {len(results)}, failed: {sum(not r.ok for r in results)}", ""]
    for r in results:
        if not r.ok:
            lines.append(f"  FAILED {r.job.name}: {r.error}  (see {r.rundir / 'sim.log'})")
    if meas_keys:
        lines += ["", f"{'measure':<16}{'n':>5}{'mean':>13}{'sigma':>13}{'min':>13}{'max':>13}"]
        for k in meas_keys:
            vals = [r.measures[k] for r in results if r.ok and k in r.measures]
            if not vals:
                continue
            sd = statistics.stdev(vals) if len(vals) > 1 else 0.0
            lines.append(f"{k:<16}{len(vals):>5}{statistics.mean(vals):>13.5g}{sd:>13.5g}{min(vals):>13.5g}{max(vals):>13.5g}")
        if len(results) > 1 and label_keys:
            lines += ["", "per run:"]
            head = ["run", *label_keys, *meas_keys]
            table = [[r.job.name, *[str(r.job.labels.get(k, "")) for k in label_keys],
                      *[_fmt(r.measures.get(k)) for k in meas_keys]] for r in results]
            widths = [max(len(str(c)) for c in col) + 2 for col in zip(head, *table)]
            for row in [head, *table]:
                lines.append("  " + "".join(f"{c:>{wd}}" for c, wd in zip(row, widths)))
        if len(results) >= 10:
            for k in meas_keys:
                vals = [r.measures[k] for r in results if r.ok and k in r.measures]
                if len(vals) >= 10:
                    lines += ["", f"histogram of {k}:", *histogram(vals)]
    else:
        lines += ["No measurements found in the logs. Add .meas statements (or 'meas'/'print' in the",
                  ".control block) to the testbench to get a table and statistics."]
    (outdir / "summary.txt").write_text("\n".join(lines) + "\n")
    merge_raws(results, outdir)


def _fmt(v) -> str:
    return "" if v is None else f"{v:.6g}"


def histogram(vals: list[float], bins: int = 15, width: int = 40) -> list[str]:
    lo, hi = min(vals), max(vals)
    if hi == lo:
        return [f"  all {len(vals)} values = {lo:.5g}"]
    counts = [0] * bins
    for v in vals:
        counts[min(int((v - lo) / (hi - lo) * bins), bins - 1)] += 1
    top = max(counts)
    return [f"  {lo + (hi - lo) * i / bins:>12.5g} | {'#' * round(c / top * width)} {c}" for i, c in enumerate(counts)]


def merge_raws(results: list[Result], outdir: Path) -> None:
    """all_<name>.raw = the runs' <name>.raw files one after another (xschem datasets)."""
    ok = [r for r in results if r.ok]
    if len(ok) < 2:
        return
    names = {p.name for p in ok[0].rundir.glob("*.raw") if p.name != "op.raw"}
    for name in sorted(names):
        parts = [r.rundir / name for r in ok if (r.rundir / name).exists()]
        with open(outdir / f"all_{name}", "wb") as out:
            for p in parts:
                out.write(p.read_bytes())


# ----------------------------------------------------------------------------
# Commands


def load(args) -> Netlist:
    net = Netlist.read(Path(args.netlist).resolve())
    net.absolutize_includes()
    return net


def default_out(args, kind: str) -> Path:
    if args.out:
        return Path(args.out).resolve()
    stem = Path(args.netlist).stem
    return Path(args.netlist).resolve().parent / "simkit" / f"{stem}_{kind}"


def cmd_run(args) -> int:
    res = run_all([Job("nominal", load(args), {}, op=not args.no_op)], default_out(args, "run"), args.sim, 1, args.timeout)
    return finish(res, default_out(args, "run"))


def cmd_op(args) -> int:
    net = load(args)
    net.to_op("op.raw")
    out = default_out(args, "op")
    res = run_all([Job("op", net, {}, op=False)], out, "ngspice", 1, args.timeout)
    raw = res[0].rundir / "op.raw"
    if raw.exists():
        print(f"simkit: op raw {raw}", flush=True)
    return finish(res, out)


def cmd_sweep(args) -> int:
    base = load(args)
    corners = _split(args.corners) or [None]
    temps = [float(t) for t in _split(args.temps)] or [None]
    params = []
    for spec in args.param or []:
        name, _, values = spec.partition("=")
        params.append([(name.strip(), v) for v in _split(values)])
    jobs = []
    for combo in itertools.product(corners, temps, *params):
        corner, temp, *pv = combo
        net = base.copy()
        labels, tag = {}, []
        if corner:
            net.set_corner(corner)
            labels["corner"] = corner
            tag.append(corner)
        if temp is not None:
            net.set_temp(temp)
            labels["temp"] = f"{temp:g}"
            tag.append(f"{temp:g}C".replace("-", "m"))
        for name, v in pv:
            net.set_param(name, v)
            labels[name] = v
            tag.append(f"{name}{v}")
        jobs.append(Job("_".join(tag) or "nominal", net, labels, op=not args.no_op))
    out = default_out(args, "sweep")
    return finish(run_all(jobs, out, args.sim, args.jobs, args.timeout), out)


def cmd_mc(args) -> int:
    base = load(args)
    if not args.device:
        raise SystemExit("simkit: give at least one --device CELL/INST (CELL empty for the top level)")
    devs = []
    for spec in args.device:
        cell, _, inst = spec.rpartition("/")
        line = base.lines[base.find_device(cell, inst)]
        area = device_area(line)
        devs.append((cell, inst, args.avt * 1e-3 / math.sqrt(area), args.abeta * 1e-2 / math.sqrt(area)))
        print(f"simkit: {spec}: W*L*m={area:.4g} um^2, sigma(dVth)={devs[-1][2]*1e3:.3g} mV, "
              f"sigma(dBeta)={devs[-1][3]*100:.3g} %", flush=True)
    if args.corner:
        base.set_corner(args.corner)
    if args.temp is not None:
        base.set_temp(args.temp)
    rng = random.Random(args.seed)
    jobs = []
    width = len(str(args.runs))
    for k in range(1, args.runs + 1):
        net = base.copy()
        labels = {}
        for cell, inst, s_vt, s_b in devs:
            dvth, dbeta = (0.0, 0.0) if k == 1 and args.first_nominal else (rng.gauss(0, s_vt), rng.gauss(0, s_b))
            net.perturb(cell, inst, dvth, dbeta)
            key = f"{cell + '.' if cell else ''}{inst}"
            labels[f"dvth_{key}"] = f"{dvth * 1e3:.4g}mV"
            labels[f"dbeta_{key}"] = f"{dbeta * 100:.4g}%"
        jobs.append(Job(f"mc{k:0{width}d}", net, labels, op=not args.no_op))
    out = default_out(args, "mc")
    return finish(run_all(jobs, out, args.sim, args.jobs, args.timeout), out)


def finish(results: list[Result], out: Path) -> int:
    print((out / "summary.txt").read_text(), flush=True)
    print(f"simkit: done {out}", flush=True)
    return 0 if all(r.ok for r in results) else 1


def cmd_bias(args) -> int:
    import simkit_bias as sb

    base = load(args)
    devices = sb.flatten(base.lines)
    if not devices:
        raise SystemExit("simkit: no MOSFETs found in the netlist")
    print(f"simkit: {len(devices)} MOSFET(s): " + " ".join(d.path for d in devices), flush=True)
    out = default_out(args, "bias")
    jobs = [Job("op", Netlist(base.path, sb.op_bias_netlist(base.lines, devices)), {"kind": "op"}, op=False)]
    if args.tran:
        jobs.append(Job("tran", Netlist(base.path, sb.tran_stress_netlist(base.lines)), {"kind": "tran"}, op=False))
    results = run_all(jobs, out, "ngspice", len(jobs), args.timeout)
    opraw = out / "op" / "bias.raw"
    if not opraw.exists():
        print(f"simkit: the operating point failed, see {out / 'op' / 'sim.log'}", flush=True)
        return 1
    op_plot = next(p for p in sb.read_ascii_raw(opraw) if "operating" in p["name"].lower())
    tran_plots = []
    if args.tran:
        for raw in sorted((out / "tran").glob("*.raw")):
            try:
                tran_plots += [p for p in sb.read_ascii_raw(raw) if "transient" in p["name"].lower()]
            except (ValueError, IndexError) as e:
                print(f"simkit: could not read {raw}: {e}", flush=True)
        if not tran_plots:
            print("simkit: no transient results to check stress over time (needs a tran analysis and write)", flush=True)
    rows = sb.analyse(devices, op_plot, tran_plots)
    sb.write_reports(rows, out)
    print((out / "saturation.txt").read_text(), flush=True)
    print((out / "stress.txt").read_text(), flush=True)
    print(f"simkit: op raw {out / 'op' / 'op.raw'}", flush=True)
    print(f"simkit: bias {out / 'bias.tcl'}", flush=True)
    print(f"simkit: done {out}", flush=True)
    return 0


def _cell_and_layout(args):
    import simkit_checks as sc

    sch = Path(args.schematic).resolve()
    layout = Path(args.layout).resolve() if args.layout else sc.find_layout(sch, args.cell)
    if not layout:
        raise SystemExit(f"simkit: no layout for {args.cell or sch.stem} next to {sch} "
                         f"(looked for .mag/.gds/.oas in ., mag/, layout/, gds/ and ../ of those)")
    out = Path(args.out).resolve() if args.out else sch.parent / "simkit" / f"{args.cell or sch.stem}_checks"
    return sc, sch, layout, out


def cmd_drc(args) -> int:
    sc, sch, layout, out = _cell_and_layout(args)
    print(f"simkit: DRC {layout}", flush=True)
    r = sc.drc(layout, out)
    print(r["text"], flush=True)
    print(f"simkit: done {out}", flush=True)
    return 0 if r["ok"] else 1


def cmd_lvs(args) -> int:
    sc, sch, layout, out = _cell_and_layout(args)
    print(f"simkit: LVS {sch.name} against {layout}", flush=True)
    r = sc.lvs(sch, layout, out, args.cell)
    print(r["text"], flush=True)
    print(f"simkit: done {out}", flush=True)
    return 0 if r["ok"] else 1


def read_subckts(lines: list[str]) -> dict[str, list[str]]:
    """{name: [.subckt line, body..., .ends]} for every subcircuit in LINES."""
    out, cur = {}, None
    for line in lines:
        low = line.strip().lower()
        if low.startswith(".subckt"):
            cur = line.split()[1].lower()
            out[cur] = [line]
        elif cur is not None:
            out[cur].append(line)
            if low.startswith(".ends"):
                cur = None
    return out


def swap_in_extracted(tb: Netlist, cell: str, pex_file: Path) -> Netlist:
    """TB with .subckt CELL replaced by the extracted one, ports in the schematic's order."""
    ext = read_subckts(Netlist.read(pex_file).lines)
    if cell.lower() not in ext:
        raise SystemExit(f"simkit: no .subckt {cell} in {pex_file}")
    mine = read_subckts(tb.lines)
    if cell.lower() not in mine:
        raise SystemExit(f"simkit: the testbench netlist has no .subckt {cell} to replace")
    sch_ports = [p for p in mine[cell.lower()][0].split()[2:] if "=" not in p]
    ext_hdr = ext[cell.lower()][0].split()
    ext_ports = [p for p in ext_hdr[2:] if "=" not in p]
    by_name = {p.lower(): p for p in ext_ports}
    missing = [p for p in sch_ports if p.lower() not in by_name]
    if missing:
        raise SystemExit(f"simkit: the layout of {cell} has no port(s) {', '.join(missing)} (labels missing?)")
    extra = [p for p in ext_ports if p.lower() not in {q.lower() for q in sch_ports}]
    if extra:
        print(f"simkit: layout ports not in the schematic, left floating: {' '.join(extra)}", flush=True)
    new_block = [f".subckt {cell} " + " ".join([by_name[p.lower()] for p in sch_ports] + extra)]
    new_block += ext[cell.lower()][1:]
    helpers = [l for name, blk in ext.items() if name != cell.lower() and name not in mine for l in blk]
    out, skip = [], False
    for line in tb.lines:
        parts = line.split()
        low = line.strip().lower()
        if low.startswith(".subckt") and len(parts) > 1 and parts[1].lower() == cell.lower():
            out += [f"* {cell}: extracted view from {pex_file}", *helpers, *new_block]
            skip = True
            continue
        if skip:
            skip = not low.startswith(".ends")
            continue
        out.append(line)
    if extra:  # extra layout ports become floating nodes in every instance: not supported positionally
        raise SystemExit("simkit: extra layout ports would shift the instance pins; add them to the schematic or remove the labels")
    return Netlist(tb.path, out)


def cmd_postlayout(args) -> int:
    sc, sch, layout, out = _cell_and_layout(args)
    cell = args.cell or sch.stem
    if not args.skip_lvs:
        print(f"simkit: LVS {cell}", flush=True)
        r = sc.lvs(sch, layout, out / "lvs", cell)
        print(r["text"], flush=True)
        if not r["ok"] and not args.force:
            print("simkit: LVS does not match, so the extracted view would not be the schematic's circuit. "
                  "Fix it, or run with --force.", flush=True)
            return 1
    print(f"simkit: parasitic extraction ({args.mode.upper()}) of {layout.name}", flush=True)
    pex_file = sc.pex(layout, out / f"pex_{args.mode}", cell, args.mode)
    text = pex_file.read_text(errors="replace")
    ncap = len(re.findall(r"^C\S*\s", text, re.M | re.I))
    nres = len(re.findall(r"^R\S*\s", text, re.M | re.I))
    print(f"simkit: extracted {pex_file} ({ncap} capacitors, {nres} resistors)", flush=True)
    tb = Netlist.read(Path(args.tb).resolve())
    tb.absolutize_includes()
    ext_tb = swap_in_extracted(tb, cell, pex_file)
    jobs = [Job("schematic", tb, {"view": "schematic"}, op=not args.no_op),
            Job(f"extracted_{args.mode}", ext_tb, {"view": f"extracted {args.mode.upper()}"}, op=not args.no_op)]
    sim_out = out / f"sim_{args.mode}"
    results = run_all(jobs, sim_out, args.sim, 2, args.timeout)
    write_comparison(results, sim_out)
    print((sim_out / "compare.txt").read_text(), flush=True)
    print(f"simkit: done {sim_out}", flush=True)
    return 0 if all(r.ok for r in results) else 1


def write_comparison(results: list[Result], out: Path) -> None:
    a, b = results[0], results[1]
    keys = sorted(set(a.measures) | set(b.measures))
    lines = ["SCHEMATIC vs EXTRACTED", "",
             f"{'measure':<16}{'schematic':>14}{b.job.labels['view']:>16}{'delta':>14}{'delta %':>10}"]
    for k in keys:
        x, y = a.measures.get(k), b.measures.get(k)
        if x is None or y is None:
            lines.append(f"{k:<16}{_fmt(x):>14}{_fmt(y):>16}")
            continue
        pct = (y - x) / abs(x) * 100 if x else float("nan")
        lines.append(f"{k:<16}{x:>14.5g}{y:>16.5g}{y - x:>14.4g}{pct:>9.1f}%")
    if not keys:
        lines.append("No measurements in the testbench: add .meas (or meas in .control) to compare numbers.")
    lines += ["", f"Waves: all_<name>.raw in {out} holds both runs (dataset 0 schematic, 1 extracted)."]
    if not (a.ok and b.ok):
        lines.append("A run failed: see sim.log in " + ", ".join(str(r.rundir) for r in results if not r.ok))
    (out / "compare.txt").write_text("\n".join(lines) + "\n")


def cmd_view_layout(args) -> int:
    import simkit_view as sv

    _, sch, layout, out = _cell_and_layout(args)
    tcl = Path(args.tcl).resolve() if args.tcl else out / "view" / "layout.tcl"
    sv.layout_dump(layout, tcl)
    print(f"simkit: view {tcl}", flush=True)
    return 0


SKIP_RAW = {"op.raw", "bias.raw"}


def collect_raws(paths: list[str]) -> list[tuple[str, Path]]:
    out = []
    for p in map(Path, paths):
        if p.is_file():
            out.append((p.stem, p))
            continue
        subs = sorted(d for d in p.iterdir() if d.is_dir())
        found = False
        for d in subs:
            for r in sorted(d.glob("*.raw")):
                if r.name not in SKIP_RAW:
                    out.append((d.name if len([x for x in d.glob("*.raw") if x.name not in SKIP_RAW]) == 1
                                else f"{d.name}/{r.stem}", r))
                    found = True
        if not found:
            out += [(r.stem, r) for r in sorted(p.glob("*.raw")) if r.name not in SKIP_RAW and not r.name.startswith("all_")]
    return out


def cmd_view_waves(args) -> int:
    import simkit_view as sv

    raws = collect_raws(args.paths)
    if not raws:
        raise SystemExit("simkit: no raw files in " + " ".join(args.paths))
    sv.waves_dump(raws, Path(args.tcl).resolve(), args.kind, args.points)
    print(f"simkit: view {Path(args.tcl).resolve()}", flush=True)
    return 0


def cmd_layout(args) -> int:
    _, sch, layout, _ = _cell_and_layout(args)
    print(layout)
    return 0


def _split(s: str | None) -> list[str]:
    return [x for x in re.split(r"[,\s]+", s or "") if x]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="simkit", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, parallel=True):
        p.add_argument("netlist")
        p.add_argument("--out", help="output folder (default: <netlist dir>/simkit/<stem>_<command>)")
        p.add_argument("--sim", choices=["ngspice", "xyce"], default="ngspice")
        p.add_argument("--timeout", type=float, default=600, help="seconds per run")
        p.add_argument("--no-op", action="store_true", help="skip the per-run operating point (op.raw)")
        if parallel:
            p.add_argument("-j", "--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1))

    p = sub.add_parser("run", help="one simulation")
    common(p, parallel=False)
    p.set_defaults(fn=cmd_run)

    p = sub.add_parser("op", help="operating point with device currents, for back-annotation")
    common(p, parallel=False)
    p.set_defaults(fn=cmd_op)

    p = sub.add_parser("sweep", help="corners x temperatures x parameters, in parallel")
    common(p)
    p.add_argument("--corners", default="", help="e.g. tt,ff,ss,sf,fs")
    p.add_argument("--temps", default="", help="e.g. -40,27,125")
    p.add_argument("--param", action="append", help="NAME=v1,v2,... (repeatable); replaces .param NAME")
    p.set_defaults(fn=cmd_sweep)

    p = sub.add_parser("mc", help="Monte Carlo mismatch on selected devices, in parallel")
    common(p)
    p.add_argument("--device", action="append", help="CELL/INST, e.g. inv/M9; /M1 or M1 for the top level")
    p.add_argument("-n", "--runs", type=int, default=100)
    p.add_argument("--avt", type=float, default=5.0, help="Pelgrom AVT in mV*um (default 5)")
    p.add_argument("--abeta", type=float, default=1.0, help="Pelgrom Abeta in %%*um (default 1)")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--corner", help="process corner for every run")
    p.add_argument("--temp", type=float, help="temperature for every run")
    p.add_argument("--first-nominal", action="store_true", help="run 1 has no mismatch (reference)")
    p.set_defaults(fn=cmd_mc)

    p = sub.add_parser("bias", help="bias, saturation and voltage-stress report for every MOSFET")
    common(p, parallel=False)
    p.add_argument("--tran", action="store_true", help="also check stress over the testbench's transient")
    p.set_defaults(fn=cmd_bias)

    for name, fn, hlp in [("drc", cmd_drc, "Magic DRC of the cell's layout"),
                          ("lvs", cmd_lvs, "Magic extraction + netgen LVS against the schematic"),
                          ("layout", cmd_layout, "print the layout file found for a schematic")]:
        p = sub.add_parser(name, help=hlp)
        p.add_argument("schematic", help="the cell's .sch")
        p.add_argument("--cell", help="cell name (default: schematic file name)")
        p.add_argument("--layout", help="layout file (default: found next to the schematic)")
        p.add_argument("--out")
        p.set_defaults(fn=fn)

    p = sub.add_parser("postlayout", help="LVS, parasitic extraction, then schematic vs extracted simulation")
    p.add_argument("schematic", help="the cell's .sch")
    p.add_argument("--tb", required=True, help="testbench netlist that instantiates the cell")
    p.add_argument("--cell")
    p.add_argument("--layout")
    p.add_argument("--out")
    p.add_argument("--mode", choices=["c", "rc"], default="c", help="c: capacitances; rc: also resistances")
    p.add_argument("--sim", choices=["ngspice", "xyce"], default="ngspice")
    p.add_argument("--timeout", type=float, default=600)
    p.add_argument("--no-op", action="store_true")
    p.add_argument("--skip-lvs", action="store_true")
    p.add_argument("--force", action="store_true", help="simulate even if LVS does not match")
    p.set_defaults(fn=cmd_postlayout)

    p = sub.add_parser("view-layout", help="layout polygons for the Layout tab")
    p.add_argument("schematic")
    p.add_argument("--cell")
    p.add_argument("--layout")
    p.add_argument("--out")
    p.add_argument("--tcl", help="output Tcl file")
    p.set_defaults(fn=cmd_view_layout)

    p = sub.add_parser("view-waves", help="waveforms for the Waves tab")
    p.add_argument("paths", nargs="+", help="raw files, or run folders (each subfolder is a dataset)")
    p.add_argument("--tcl", required=True)
    p.add_argument("--kind", default="", help="only plots whose name contains this (e.g. transient)")
    p.add_argument("--points", type=int, default=2500)
    p.set_defaults(fn=cmd_view_waves)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
