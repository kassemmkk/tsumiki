"""Circuit suites: folders of circuits to evaluate models on, and the tasks file built from them.

A suite is any folder under suites/. Every folder below it that holds a task.json is one
circuit:

    suites/<technology>/<collection>/<circuit>/
        task.json           the circuit as the model is given it (devices, nets, constraints, area)
        netlist.spice       the same netlist as a file
        schematic.spice     optional: the source netlist with all model parameters, for `check --sim`
        pex_manifest.json   optional: the post-layout tests and their limits
        tb/*.spice          optional: one ngspice testbench per test
        circuit.json        the technology, where the circuit came from, what was left out

    python3 -m eval.suite list [DIR ...]
    python3 -m eval.suite check DIR ... [--sim]
    python3 -m eval.suite build DIR ... --out runs/suites/NAME.json
    python3 -m eval.suite import-netlist FILE.spice --to suites/sky130A/mine [--id NAME]
    python3 -m eval.suite import-cace PROJECT ... --to suites/sky130A/mine

`build` writes the file the eval scripts take as --tasks-json. `check --sim` runs every
testbench on the schematic netlist, which shows that the limits can be met before any
layout exists; it needs ngspice and the PDK, so run it in the nc-apps image:

    ncc -i tsumiki-run python3 -m eval.suite check suites/sky130A/mine --sim

docs/EVALUATION.md and docs/TESTBENCHES.md describe the folder and the import in full.
"""
from __future__ import annotations

import argparse
import ast
import json
import operator
import re
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

SUITES_ROOT = REPO_ROOT / "suites"
BACKENDS_DIR = REPO_ROOT / "tsumiki" / "backends"

# The benchmark's own bounds are 3.2 to 12 times this footprint estimate (median 6.7 on
# Easy, 9.6 on Blind-Elec-26); 7.5 sits in the middle. --area-factor changes it.
AREA_FACTOR = 7.5
DEFAULT_CONSTRAINTS = {
    "guard_rings": True,
    "symmetric_pairs": [],
    "matching_groups": [],
    "dummies": [],
    "net_classes": {},
    "differential_nets": [],
    "coupling_pairs": [],
    "max_aspect_ratio": 4.0,
}
TASK_KEYS = ("id", "family", "tier", "subckt", "ports", "devices", "netlist", "constraints", "area_bound_um2", "area_ratio_limit")
# Left out of the prompt, as in the benchmark files.
PRIVATE_TASK_KEYS = ("variant", "seed", "generator_version", "split")

# Devices a backend draws and the verifier then refuses. Measured, per technology: a
# one-transistor layout of each was graded, and verifier/gds.py's layer precheck
# rejected the thick-oxide layers (75/20 hvi, 125/20 hvntm, 81/60). No layout holding
# one can pass until those layers are approved there, so such circuits are held back.
VERIFIER_REFUSES = {
    "sky130A": {
        "sky130_fd_pr__nfet_g5v0d10v5": "thick-oxide layers",
        "sky130_fd_pr__pfet_g5v0d10v5": "thick-oxide layers",
        "sky130_fd_pr__nfet_03v3_nvt": "thick-oxide layers",
        "sky130_fd_pr__nfet_05v0_nvt": "thick-oxide layers",
    },
}


def held_back(task: dict, tech_name: str) -> str | None:
    """Why no layout of this circuit can pass the verifier today, or None."""
    refused = VERIFIER_REFUSES.get(tech_name, {})
    models = sorted({d.get("model", "") for d in task.get("devices", [])} & set(refused))
    if not models:
        return None
    short = ", ".join(m.split("__")[-1] for m in models)
    return f"the verifier refuses the {refused[models[0]]} of {short}, so no layout can pass (see docs/EVALUATION.md)"
# A failed CACE measurement leaves its start value, about -1e30, in the result.
CACE_SENTINEL_FLOOR = -1e29
UNIT_PREFIX = {"f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "μ": 1e-6, "m": 1e-3, "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9}
UNIT_BASE = ("V", "A", "Hz", "F", "s", "Ω", "ohm", "Ohm", "H", "W", "S")


class SuiteError(Exception):
    pass


# ---------------------------------------------------------------- technologies

def technologies() -> dict[str, dict]:
    """Technologies TSUMIKI can compile: one tsumiki/backends/<name>_tech.json each."""
    out = {}
    for f in sorted(BACKENDS_DIR.glob("*_tech.json")):
        tech = json.loads(f.read_text())
        out[tech["name"]] = tech
    return out


def model_kinds(tech: dict) -> dict[str, str]:
    return {m: kind for kind, b in tech["device_bindings"].items() for m in b["qualified_models"]}


# ---------------------------------------------------------------- circuit folders

def find_circuits(paths: list[str]) -> list[Path]:
    found: list[Path] = []
    for raw in paths or [str(SUITES_ROOT)]:
        p = Path(raw)
        if not p.exists():
            raise SuiteError(f"no such folder: {p}")
        hits = [p] if (p / "task.json").is_file() else sorted(q.parent for q in p.rglob("task.json"))
        found += [h for h in hits if h not in found]
    return found


def circuit_technology(cdir: Path) -> str:
    meta = cdir / "circuit.json"
    if meta.is_file():
        tech = json.loads(meta.read_text()).get("technology")
        if tech:
            return str(tech)
    try:  # suites/<technology>/...
        return cdir.resolve().relative_to(SUITES_ROOT.resolve()).parts[0]
    except (ValueError, IndexError):
        return "sky130A"


def origin_path(p: Path) -> str:
    """A source path as it is known outside this machine: from its repository's root down."""
    p = p.resolve()
    for top in [p, *p.parents]:
        if (top / ".git").exists():
            return str(Path(top.name) / p.relative_to(top))
    return str(Path(*p.parts[-2:]))


def repo_path(p: Path) -> str:
    """Relative to the checkout when inside it, as the benchmark files write their paths."""
    try:
        return str(p.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(p.resolve())


# ---------------------------------------------------------------- netlists

def join_continuations(text: str) -> list[str]:
    lines: list[str] = []
    for raw in text.splitlines():
        s = raw.strip()
        if s.startswith("+") and lines:
            lines[-1] += " " + s[1:].strip()
        else:
            lines.append(s)
    return lines


def read_subckt(text: str, name: str | None = None) -> tuple[str, list[str], list[str]]:
    """The one subcircuit of a flat netlist: its name, its ports and its device lines."""
    lines = join_continuations(text)
    heads = [(i, l.split()) for i, l in enumerate(lines) if l.lower().startswith(".subckt")]
    if name:
        heads = [h for h in heads if h[1][1].lower() == name.lower()] or heads
    if len(heads) != 1:
        names = ", ".join(h[1][1] for h in heads) or "none"
        raise SuiteError(f"need a flat netlist with one .subckt (found: {names}); flatten it, or name one with --subckt")
    start, head = heads[0]
    body = []
    for l in lines[start + 1:]:
        if l.lower().startswith(".ends"):
            break
        if l and not l.startswith("*"):
            body.append(l)
    return head[1], [t for t in head[2:] if "=" not in t], body


def clean_net(n: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", n).upper()


def _num(props: dict, *keys: str, default: float | None = None) -> float:
    for k in keys:
        if k in props:
            try:
                return float(props[k])
            except ValueError:
                raise SuiteError(f"{k}={props[k]} is not a plain number (resolve parameters first)") from None
    if default is None:
        raise SuiteError(f"missing {'/'.join(keys)}")
    return default


def parse_devices(body: list[str], tech: dict) -> tuple[list[dict], list[str]]:
    """Device lines of a schematic netlist -> task devices and normalized netlist lines.

    Widths follow the SKY130 schematic convention: W on a FET line is the total over its
    nf fingers, and the task stores the width of one finger.
    """
    kinds = model_kinds(tech)
    devices, lines, bad = [], [], []
    for l in body:
        tok = l.split()
        if tok[0].startswith("."):
            continue
        first_prop = next((i for i, t in enumerate(tok) if "=" in t), len(tok))
        model = tok[first_prop - 1] if first_prop >= 3 else ""
        if tok[0][0].upper() != "X" or model not in kinds:
            bad.append(f"{tok[0]} ({model or 'not a PDK device'})")
            continue
        nets = [clean_net(n) for n in tok[1:first_prop - 1]]
        props = {t.split("=", 1)[0].lower(): t.split("=", 1)[1] for t in tok[first_prop:] if "=" in t}
        name = re.sub(r"[^A-Za-z0-9_]", "_", tok[0])
        kind = kinds[model]
        try:
            m = int(round(_num(props, "m", "mult", "mf", default=1)))
            if kind in ("nfet", "pfet"):
                nf = int(round(_num(props, "nf", default=1)))
                total, length = _num(props, "w"), _num(props, "l")
                dev = {"w": round(total / nf, 6), "l": length, "nf": nf, "m": m}
                line = f"{name} {' '.join(nets)} {model} w={total:g} l={length:g} nf={nf} m={m}"
                want = 4
            elif kind == "mim":
                w, length = _num(props, "w"), _num(props, "l")
                dev = {"w": w, "l": length, "nf": 1, "m": m}
                line = f"{name} {' '.join(nets)} {model} w={w:g} l={length:g} m={m}"
                want = 2
            else:  # res: the width is part of the model name (..._0p35)
                wm = re.search(r"_(\d+)p(\d+)$", model)
                w = float(f"{wm.group(1)}.{wm.group(2)}") if wm else _num(props, "w")
                length = _num(props, "l")
                dev = {"w": w, "l": length, "nf": 1, "m": m}
                line = f"{name} {' '.join(nets)} {model} l={length:g}" + (f" m={m}" if m > 1 else "")
                want = 3
        except SuiteError as e:
            raise SuiteError(f"{tok[0]}: {e}") from None
        if len(nets) != want:
            raise SuiteError(f"{tok[0]}: a {kind} has {want} terminals, this line has {len(nets)}")
        devices.append({"name": name, "kind": kind, "model": model, "nets": nets, **dev})
        lines.append(line)
    if bad:
        raise SuiteError(
            f"devices the {tech['name']} backend cannot lay out: {', '.join(bad[:8])}"
            + (f" and {len(bad) - 8} more" if len(bad) > 8 else "")
        )
    if not devices:
        raise SuiteError("no devices in the subcircuit")
    return devices, lines


def footprint_um2(d: dict) -> float:
    """Rough drawn footprint of one device with contacts; only the area bound uses it."""
    if d["kind"] in ("nfet", "pfet"):
        return (d["nf"] * (d["l"] + 0.9) + 1.2) * (d["w"] + 1.6) * d["m"]
    if d["kind"] == "res":
        return (d["w"] + 1.4) * (d["l"] + 2.0) * d["m"]
    return (d["w"] + 3.0) * (d["l"] + 3.0) * d["m"]


def make_task(cid: str, text: str, tech: dict, *, subckt: str | None, family: str | None,
              description: str, area_factor: float) -> tuple[dict, str]:
    """A schematic netlist -> (task, schematic netlist renamed to TOP for the pre-layout check)."""
    src_name, src_ports, body = read_subckt(text, subckt)
    ports = [clean_net(p) for p in src_ports]
    if len(set(ports)) != len(ports):
        raise SuiteError("two ports have the same name once upper-cased")
    devices, lines = parse_devices(body, tech)
    netlist = "\n".join([f".subckt TOP {' '.join(ports)}", *lines, ".ends TOP"]) + "\n"
    task = {
        "id": cid,
        "tier": "custom",
        "family": family or cid,
        "variant": 0,
        "seed": 0,
        "generator_version": "eval.suite.1",
        "subckt": "TOP",
        "ports": ports,
        "devices": devices,
        "netlist": netlist,
        "constraints": json.loads(json.dumps(DEFAULT_CONSTRAINTS)),
        "area_bound_um2": round(sum(footprint_um2(d) for d in devices) * area_factor, 1),
        "area_ratio_limit": 1.5,
        "description": description,
    }
    # The source netlist, with every model parameter it had, under the task's name and ports.
    schematic = []
    seen = False
    for l in join_continuations(text):
        low = l.lower()
        if low.startswith(".subckt") and l.split()[1].lower() == src_name.lower():
            schematic.append(f".subckt TOP {' '.join(ports)}")
            seen = True
        elif low.startswith(".ends") and seen:
            schematic.append(".ends TOP")
            seen = False
        elif low != ".end":
            schematic.append(l)
    return task, "\n".join(schematic) + "\n"


def write_circuit(cdir: Path, task: dict, schematic: str, meta: dict, force: bool) -> None:
    if cdir.exists():
        if not force:
            raise SuiteError(f"{cdir} exists (it may hold hand-written constraints); --force replaces it")
        shutil.rmtree(cdir)
    cdir.mkdir(parents=True)
    (cdir / "task.json").write_text(json.dumps(task, indent=2) + "\n")
    (cdir / "netlist.spice").write_text(task["netlist"])
    (cdir / "schematic.spice").write_text(schematic)
    (cdir / "circuit.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- CACE

def si_value(value, unit) -> float:
    """A CACE number with its unit (10 with uA) as a plain SI number, as CACE itself gives ngspice."""
    v = float(value)
    u = str(unit or "")
    if len(u) > 1 and u[0] in UNIT_PREFIX and u[1:] in UNIT_BASE:
        return v * UNIT_PREFIX[u[0]]
    return v


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}


def _arith(node):
    if isinstance(node, ast.Expression):
        return _arith(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_arith(node.left), _arith(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_arith(node.operand))
    raise ValueError("not plain arithmetic")


def typical_conditions(doc: dict, param: dict) -> dict[str, str]:
    """Every condition at its typical value: the one point TSUMIKI scores (tt, 27 C)."""
    out: dict[str, str] = {}
    for src in (doc.get("default_conditions") or {}, param.get("conditions") or {}):
        for name, c in src.items():
            c = c or {}
            if "typical" in c:
                v = c["typical"]
            elif "enumerate" in c:
                v = c["enumerate"][0]
            elif "maximum" in c:
                v = c["maximum"]
            elif "minimum" in c:
                v = c["minimum"]
            else:
                continue
            unit = c.get("unit") or (doc.get("default_conditions") or {}).get(name, {}).get("unit")
            out[name] = f"{si_value(v, unit):.12g}" if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)
    out.update({"corner": "tt", "temperature": "27"})
    return out


def convert_bench(text: str, conds: dict[str, str], variables: list[str], cell: str, fmt: float) -> str:
    """A CACE ngspice template -> a TSUMIKI testbench, at the typical conditions.

    The PDK library line becomes @@PDK_LIB@@, the DUT include becomes dut_pex.spice, the
    DUT instance becomes DUT_WRAPPER, and the line that wrote the results to a file prints
    them as RESULT lines instead.
    """
    brace = r"CACE\{([^}]+)\}"
    brack = r"CACE\[([^\]]+)\]"
    if fmt <= 5.0:  # older projects wrote {name} and [expression]
        text = re.sub(r"(?<![A-Za-z$&])\{([^}]+)\}", r"CACE{\1}", text)
    out, results, missing, dut = [], 0, set(), None

    def sub(m):
        name = m.group(1).split("=")[0].split("|")[0].strip()
        if name in conds:
            return conds[name]
        if name in ("N", "jobs", "random"):
            return "1"
        missing.add(name)
        return m.group(0)

    def expr(m):
        try:
            return f"{_arith(ast.parse(m.group(1).strip(), mode='eval')):g}"
        except (ValueError, SyntaxError):
            missing.add(f"[{m.group(1)}]")
            return m.group(0)

    for i, raw in enumerate(join_continuations(text)):
        low = raw.lower()
        if i == 0:  # the first line of a deck is its title, whatever it says
            out.append("* " + raw.lstrip("* "))
            continue
        if not raw or raw.startswith("**"):  # xschem's markers
            continue
        if low.startswith(".lib"):  # the PDK models; a second .lib line fails the bench check
            out.append("@@PDK_LIB@@")
            continue
        if low.startswith(".include") and ("dut_path" in low or Path(raw.split()[-1].strip('"')).stem.lower() == cell.lower()):
            out.append(".include dut_pex.spice")
            continue
        if low.startswith(".temp"):
            out.append(".temp 27")
            continue
        echo = re.match(r"echo\s+(.*?)\s*>\s*\S+$", raw)
        if echo and "$&" in echo.group(1):
            vecs = re.findall(r"\$&([A-Za-z][A-Za-z0-9_]*)", echo.group(1))
            if len(vecs) != len(variables):
                raise SuiteError(f"the result line writes {vecs}, the CACE file lists {variables}")
            # CACE reads the values by position; the names are the CACE file's.
            out += [f"echo RESULT {name} = $&{vec}" for name, vec in zip(variables, vecs)]
            results += 1
            continue
        line = re.sub(brack, expr, re.sub(brace, sub, raw))
        tok = line.split()
        if tok[0][0].lower() == "x" and tok[-1].lower() == cell.lower():
            dut = tok[0]
            line = " ".join(["XDUT", *tok[1:-1], "DUT_WRAPPER"])
        out.append(line)
    if missing:
        raise SuiteError("no value for " + ", ".join(sorted(missing)))
    if results != 1:
        raise SuiteError("no line that writes the results (echo ... > CACE{simpath}/...)")
    if dut is None:
        raise SuiteError(f"no instance of {cell} in the testbench")
    inside = re.search(rf"(?i)[(.:\s]({re.escape(dut)}\.[A-Za-z0-9_.#]+)", "\n".join(out))
    if inside:
        raise SuiteError(f"it reads {inside.group(1)}, a node inside the circuit; an extracted layout keeps only the port names")
    return "\n".join(out) + "\n"


def cace_measures(spec: dict, variables: list[str], bench: str) -> tuple[list[dict], list[str]]:
    rules, skipped = [], []
    for var in variables:
        s = spec.get(var) or {}
        rule = {"name": var, "unit": str(s.get("unit") or "-")}
        for key, word in (("min", "minimum"), ("max", "maximum")):
            v = s.get(word, "any")
            v = v.get("value", "any") if isinstance(v, dict) else v[0] if isinstance(v, list) and v else v
            if v not in ("any", None):
                rule[key] = si_value(v, s.get("unit"))
        if "min" not in rule and "max" not in rule:
            skipped.append(var)
            continue
        if "min" not in rule and re.search(rf"(?im)^\s*let\s+{re.escape(var)}\s*=\s*-1e\+?30", bench):
            rule["min"] = CACE_SENTINEL_FLOOR  # a measurement that failed must not pass a max-only limit
        rules.append(rule)
    return rules, skipped


def find_cace_yaml(project: Path) -> Path:
    if project.is_file():
        return project
    hits = sorted(project.glob("cace/*.yaml")) or sorted(project.glob("*.yaml"))
    if len(hits) != 1:
        raise SuiteError(f"{project}: expected one CACE yaml in cace/ (found {len(hits)})")
    return hits[0]


def import_cace(project: Path, dest: Path, tech: dict, args) -> tuple[str, list[str]]:
    import yaml  # PyYAML; in the nc-apps image, and wherever CACE is installed

    yml = find_cace_yaml(project)
    doc = yaml.safe_load(yml.read_text())
    cell = doc["name"]
    fmt = float(doc.get("cace_format", 5.2))
    root = (yml.parent / (doc.get("paths") or {}).get("root", "..")).resolve()
    paths = doc.get("paths") or {}
    netlist = Path(args.netlist) if args.netlist else root / paths.get("netlist", "netlist") / "schematic" / f"{cell}.spice"
    if not netlist.is_file():
        raise SuiteError(f"no schematic netlist at {netlist}: run `cace` once in the project (it writes it), or give --netlist")
    cid = re.sub(r"[^A-Za-z0-9_]", "_", args.id or cell)
    task, schematic = make_task(
        cid, netlist.read_text(), tech, subckt=cell, family=args.family,
        description=f"{doc.get('description', cell)}. Imported from the CACE project {yml.name}.",
        area_factor=args.area_factor,
    )
    notes: list[str] = []
    tests, benches, status = [], {}, {}
    search = [Path(b) for b in args.benches or []]
    search += [root / paths.get("templates", "cace/templates"), yml.parent / "templates", root / "spice"]
    for pname, param in (doc.get("parameters") or {}).items():
        tool = (param.get("tool") or {}).get("ngspice") if isinstance(param.get("tool"), dict) else None
        if not tool:
            status[pname] = "not a testbench (a layout or tool check of CACE's own)"
            continue
        stem = Path(tool["template"]).stem
        src = next((d / f"{stem}.spice" for d in search if (d / f"{stem}.spice").is_file()), None)
        if src is None:
            status[pname] = f"skipped: no {stem}.spice for the template {tool['template']} (give the folder that has it with --benches)"
            continue
        variables = [str(v) for v in tool.get("variables") or []]
        try:
            bench = convert_bench(src.read_text(), typical_conditions(doc, param), variables, cell, fmt)
            rules, no_limit = cace_measures(param.get("spec") or {}, variables, bench)
            if not rules:
                raise SuiteError("no measurement has a limit")
            test = {"id": pname, "tb": f"tb/{pname}.spice", "corner": "tt", "temperature_C": 27,
                    "timeout_seconds": args.timeout, "measures": rules}
            _validate_test(test, bench)
        except (SuiteError, ValueError) as e:
            status[pname] = f"skipped: {e}"
            continue
        tests.append(test)
        benches[pname] = bench
        status[pname] = "imported" + (f" (no limit, not scored: {', '.join(no_limit)})" if no_limit else "")
    meta = {
        "technology": tech["name"],
        "license": (doc.get("authorship") or {}).get("license", "unknown"),
        "source": {"kind": "cace", "project": origin_path(root), "yaml": yml.name, "cace_format": fmt, "netlist": origin_path(netlist)},
        "benches": status,
        "limits": "CACE limits hold over every corner, supply and temperature of the project; "
                  "TSUMIKI scores the typical point only (tt, 27 C, typical conditions).",
    }
    cdir = dest / cid
    write_circuit(cdir, task, schematic, meta, args.force)
    if tests:
        (cdir / "tb").mkdir()
        for pname, bench in benches.items():
            (cdir / "tb" / f"{pname}.spice").write_text(bench)
        manifest = {"pex_mode": "RC", "credit_unit": "metric", "tests": tests}
        (cdir / "pex_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    notes += [f"{p}: {s}" for p, s in status.items() if s.startswith("skipped")]
    n_benches = sum(1 for s in status.values() if not s.startswith("not a testbench"))
    return f"{cid}: {len(task['devices'])} devices, {len(tests)} of {n_benches} benches", notes


# ---------------------------------------------------------------- checks

def _validate_test(test: dict, bench: str) -> None:
    from verifier.pex_support.bench import validate as validate_bench
    from verifier.pex_support.manifest import validate as validate_manifest

    validate_manifest({"pex_mode": "RC", "credit_unit": "metric", "tests": [test]})
    validate_bench(bench)
    temps = re.findall(r"(?im)^\s*\.temp\s+([^\n]+)", bench)
    if len(temps) != 1 or temps[0].strip() not in ("27", "27.0"):
        raise ValueError("the bench needs exactly one .temp line, .temp 27")
    if re.search(r"(?im)^\s*(?:\.options?|option)\b[^\n]*\b(?:klu|sparse)\b", bench):
        raise ValueError("the bench selects a solver; the verifier does that")
    if "DUT_WRAPPER" not in bench:
        raise ValueError("the bench has no DUT_WRAPPER instance")
    for rule in test["measures"]:
        names = rule.get("sources") or [rule["name"]]
        if "waveform" not in rule and any(not re.search(rf"\b{re.escape(n)}\b", bench) for n in names):
            raise ValueError(f"the bench never produces {rule['name']}")


def check_circuit(cdir: Path, techs: dict[str, dict]) -> tuple[list[str], list[str], dict | None, dict | None]:
    errors, warnings = [], []
    try:
        task = json.loads((cdir / "task.json").read_text())
    except (OSError, ValueError) as e:
        return [f"task.json: {e}"], [], None, None
    errors += [f"task.json has no {k}" for k in TASK_KEYS if k not in task]
    tech = techs.get(circuit_technology(cdir))
    if tech is None:
        warnings.append(f"technology {circuit_technology(cdir)}: no backend in tsumiki/backends, so it cannot be compiled or graded yet")
    else:
        kinds = model_kinds(tech)
        for d in task.get("devices", []):
            if kinds.get(d.get("model")) != d.get("kind"):
                errors.append(f"device {d.get('name')}: {d.get('kind')} {d.get('model')} is not a {tech['name']} backend device")
    used = {n for d in task.get("devices", []) for n in d.get("nets", [])}
    for port in task.get("ports", []):
        if port not in used:
            warnings.append(f"port {port} touches no device: a layout needs a tap or guard ring on that net for the port to exist")
    nl = cdir / "netlist.spice"
    if nl.is_file() and nl.read_text().strip() != str(task.get("netlist", "")).strip():
        warnings.append("netlist.spice differs from the netlist in task.json (task.json is what is used)")
    manifest = None
    mpath = cdir / "pex_manifest.json"
    if mpath.is_file():
        try:
            manifest = json.loads(mpath.read_text())
            if manifest.get("pex_mode") not in ("C", "RC"):
                raise ValueError("pex_mode must be C or RC")
            for test in manifest.get("tests") or []:
                tb = cdir / str(test.get("tb", ""))
                if not tb.is_file():
                    raise ValueError(f"test {test.get('id')}: no file {test.get('tb')}")
                try:
                    _validate_test(test, tb.read_text())
                except ValueError as e:
                    raise ValueError(f"test {test.get('id')}: {e}") from None
        except ValueError as e:
            errors.append(f"pex_manifest.json: {e}")
            manifest = None
    return errors, warnings, task, manifest


def simulate(cdir: Path, task: dict, manifest: dict, work: Path) -> tuple[bool, list[str], dict]:
    """Run the benches on the schematic netlist: can the limits be met before layout?"""
    from verifier.electrical import evaluate
    from verifier.schematic_models import canonicalize

    src = cdir / "schematic.spice"
    src = src if src.is_file() else cdir / "netlist.spice"
    # One model per finger, as in an extracted layout: the verifier's electrical convention.
    per_finger, _ = canonicalize("\n".join(join_continuations(src.read_text())) + "\n")
    work.mkdir(parents=True, exist_ok=True)
    (work / "schematic_per_finger.spice").write_text(per_finger)
    res = evaluate(task, work / "schematic_per_finger.spice", manifest, cdir, work, source_kind="schematic")
    lines = []
    for item in res["items"]:
        if item.get("error"):
            lines.append(f"    {item['id']}: ERROR {item['error']}")
        for name, m in item["measures"].items():
            lim = m["limits"]
            span = f"[{lim.get('min', '')} .. {lim.get('max', '')}]"
            lines.append(f"    {item['id']}.{name} = {m['value']} {m['unit']}  {span}  {'ok' if m['pass'] else 'FAIL'}")
    return bool(res["pass"]), lines, res


def prune(cdir: Path, manifest: dict, res: dict) -> list[str]:
    """Take out of the package every limit the schematic netlist itself misses.

    What is removed is recorded in circuit.json, so nothing disappears silently.
    """
    failed: dict[str, list[str] | None] = {}
    for item in res["items"]:
        bad = [n for n, m in item["measures"].items() if not m["pass"]]
        if item.get("error") or (bad and len(bad) == len(item["measures"])):
            failed[item["id"]] = None  # the whole bench
        elif bad:
            failed[item["id"]] = bad
    if not failed:
        return []
    removed, tests = [], []
    for test in manifest["tests"]:
        bad = failed.get(test["id"], [])
        if bad is None:
            removed.append(f"{test['id']} (whole bench)")
            (cdir / test["tb"]).unlink(missing_ok=True)
            continue
        removed += [f"{test['id']}.{n}" for n in bad]
        test["measures"] = [m for m in test["measures"] if m["name"] not in bad]
        tests.append(test)
    manifest["tests"] = tests
    mpath = cdir / "pex_manifest.json"
    if tests:
        mpath.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    else:
        mpath.unlink()
    cpath = cdir / "circuit.json"
    meta = json.loads(cpath.read_text()) if cpath.is_file() else {}
    meta["pruned"] = {
        "limits": sorted(set(meta.get("pruned", {}).get("limits", []) + removed)),
        "why": "the schematic netlist misses these limits in TSUMIKI's simulation, so no layout could pass them",
    }
    cpath.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    return removed


# ---------------------------------------------------------------- commands

def cmd_list(args) -> int:
    techs = technologies()
    rows = []
    for c in find_circuits(args.paths):
        task = json.loads((c / "task.json").read_text())
        mpath = c / "pex_manifest.json"
        n_tests = len(json.loads(mpath.read_text()).get("tests", [])) if mpath.is_file() else 0
        tech = circuit_technology(c)
        rows.append((tech + ("" if tech in techs else " (no backend)"), repo_path(c), len(task.get("devices", [])), n_tests))
    print(f"{len(rows)} circuits; technologies with a backend: {', '.join(techs) or 'none'}")
    for tech, path, ndev, ntb in rows:
        print(f"  {tech:<22} {ndev:>3} devices  {ntb} benches  {path}")
    return 0


def cmd_check(args) -> int:
    from concurrent.futures import ThreadPoolExecutor

    techs = technologies()

    def one(c: Path) -> tuple[str, list[str]]:
        errors, warnings, task, manifest = check_circuit(c, techs)
        held = held_back(task, circuit_technology(c)) if task else None
        sim_lines: list[str] = []
        if args.sim and not errors and manifest and manifest.get("tests"):
            ok, sim_lines, res = simulate(c, task, manifest, Path(args.work) / task["id"])
            if not ok and args.prune:
                removed = prune(c, manifest, res)
                warnings.append("removed, because the schematic netlist misses them: " + ", ".join(removed))
            elif not ok:
                errors.append("a bench fails on the schematic netlist, so no layout can pass it (--prune removes the failing limits)")
        state = "FAIL" if errors else "held" if held else "ok  "
        lines = [f"{state} {repo_path(c)}"] + [f"    error: {e}" for e in errors]
        lines += [f"    held back: {held}"] if held else []
        return state, lines + [f"    note: {w}" for w in warnings] + sim_lines

    circuits = find_circuits(args.paths)
    count = {"ok  ": 0, "held": 0, "FAIL": 0}
    with ThreadPoolExecutor(max_workers=max(1, args.jobs if args.sim else 1)) as pool:
        for state, lines in pool.map(one, circuits):  # in order, as each finishes
            count[state] += 1
            print("\n".join(lines), flush=True)
    held = f", {count['held']} held back (build leaves them out)" if count["held"] else ""
    print(f"{count['ok  ']} of {len(circuits)} circuits ok{held}", flush=True)
    return 1 if count["FAIL"] else 0


def cmd_build(args) -> int:
    techs = technologies()
    entries, skipped, ids = [], [], set()
    for c in find_circuits(args.paths):
        tech = circuit_technology(c)
        errors, _, task, manifest = check_circuit(c, techs)
        if tech not in techs:
            skipped.append(f"{repo_path(c)}: no {tech} backend")
            continue
        if args.technology and tech != args.technology:
            continue
        if errors:
            skipped.append(f"{repo_path(c)}: {errors[0]}")
            continue
        if held_back(task, tech) and not args.include_held:
            skipped.append(f"{repo_path(c)}: {held_back(task, tech)}")
            continue
        if task["id"] in ids:
            raise SuiteError(f"two circuits are called {task['id']}; ids must be unique in one tasks file")
        ids.add(task["id"])
        public = {k: v for k, v in task.items() if k not in PRIVATE_TASK_KEYS}
        label = "SKY130" if tech.startswith("sky130") else tech
        prompt = (
            f"Implement this fixed {label} task. Keep every device and connection exact, meet all constraints and area limits.\n"
            "TASK_JSON=" + json.dumps(public, separators=(",", ":"), ensure_ascii=False)
        )
        meta = json.loads((c / "circuit.json").read_text()) if (c / "circuit.json").is_file() else {}
        entry = {
            "task_id": task["id"], "family": task["family"], "tier": task["tier"], "split": args.name,
            "technology": tech, "license": meta.get("license", "unknown"),
            "task": task, "messages": [{"role": "user", "content": prompt}],
        }
        if manifest and manifest.get("tests") and not args.no_pex:
            entry.update({"pex": True, "package_dir": repo_path(c), "manifest_path": repo_path(c / "pex_manifest.json")})
        entries.append(entry)
    if not entries:
        raise SuiteError("nothing to build" + ("".join("\n  " + s for s in skipped)))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"version": "eval.suite.1", "split": args.name, "num_tasks": len(entries), "tasks": entries}, indent=1) + "\n")
    n_pex = sum(1 for e in entries if e.get("pex"))
    print(f"wrote {out}: {len(entries)} tasks, {n_pex} with post-layout benches (use --functional-pex to score them)")
    for s in skipped:
        print(f"  left out  {s}")
    return 0


def _tech_or_die(name: str) -> dict:
    techs = technologies()
    if name not in techs:
        raise SuiteError(f"no {name} backend (have: {', '.join(techs)}); a circuit can only be imported for a technology TSUMIKI can compile")
    return techs[name]


def _dest_technology(dest: Path, given: str | None) -> str:
    if given:
        return given
    try:
        return dest.resolve().relative_to(SUITES_ROOT.resolve()).parts[0]
    except (ValueError, IndexError):
        return "sky130A"


def cmd_import_netlist(args) -> int:
    dest = Path(args.to)
    tech = _tech_or_die(_dest_technology(dest, args.technology))
    src = Path(args.netlist_file)
    name, _, _ = read_subckt(src.read_text(), args.subckt)
    cid = re.sub(r"[^A-Za-z0-9_]", "_", args.id or name)
    task, schematic = make_task(cid, src.read_text(), tech, subckt=args.subckt, family=args.family,
                                description=args.description or f"{name}, from {src.name}.", area_factor=args.area_factor)
    meta = {"technology": tech["name"], "license": args.license, "source": {"kind": "netlist", "file": origin_path(src)}}
    write_circuit(dest / cid, task, schematic, meta, args.force)
    print(f"{cid}: {len(task['devices'])} devices -> {repo_path(dest / cid)}")
    print("  no benches: add pex_manifest.json and tb/ by hand (docs/TESTBENCHES.md), and constraints in task.json")
    return 0


def cmd_import_cace(args) -> int:
    dest = Path(args.to)
    tech = _tech_or_die(_dest_technology(dest, args.technology))
    if len(args.projects) > 1 and (args.id or args.netlist or args.benches):
        raise SuiteError("--id, --netlist and --benches name one project's files; import that project on its own")
    done = failed = 0
    for p in args.projects:
        try:
            line, notes = import_cace(Path(p), dest, tech, args)
        except (SuiteError, OSError, KeyError, ValueError) as e:
            failed += 1
            print(f"skip  {p}: {e}")
            continue
        done += 1
        print(f"ok    {line}")
        for n in notes:
            print(f"        {n}")
    print(f"imported {done}, skipped {failed}, into {repo_path(dest)}")
    return 0 if done else 1


def main() -> None:
    ap = argparse.ArgumentParser(description="Circuit suites for the TSUMIKI eval scripts.", epilog="See docs/EVALUATION.md.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("list", help="the circuits under a folder (default: suites/)")
    p.add_argument("paths", nargs="*")
    p.set_defaults(fn=cmd_list)

    p = sub.add_parser("check", help="validate circuits; --sim also runs the benches on the schematic")
    p.add_argument("paths", nargs="*")
    p.add_argument("--sim", action="store_true", help="run each bench on the schematic netlist (needs the nc-apps image)")
    p.add_argument("--work", default="runs/suite_check", help="folder for the simulation files")
    p.add_argument("--jobs", type=int, default=4, help="circuits simulated in parallel with --sim (default 4)")
    p.add_argument("--prune", action="store_true",
                   help="with --sim: remove the limits the schematic netlist misses, and record them in circuit.json")
    p.set_defaults(fn=cmd_check)

    p = sub.add_parser("build", help="write the tasks file the eval scripts take as --tasks-json")
    p.add_argument("paths", nargs="+")
    p.add_argument("--out", required=True)
    p.add_argument("--name", default="custom", help="the split name recorded in the file")
    p.add_argument("--technology", default=None, help="only circuits of this technology")
    p.add_argument("--no-pex", action="store_true", help="leave the benches out: physical signoff only")
    p.add_argument("--include-held", action="store_true",
                   help="also write the circuits check reports as held back (no layout of them can pass today)")
    p.set_defaults(fn=cmd_build)

    def common(p):
        p.add_argument("--to", required=True, help="the collection folder, e.g. suites/sky130A/mine")
        p.add_argument("--technology", default=None, help="default: the folder name under suites/, else sky130A")
        p.add_argument("--id", default=None, help="circuit id (default: the subcircuit's name)")
        p.add_argument("--family", default=None, help="topology family (default: the id)")
        p.add_argument("--area-factor", type=float, default=AREA_FACTOR, help=f"area bound = footprint estimate x this (default {AREA_FACTOR})")
        p.add_argument("--force", action="store_true", help="replace a circuit folder that exists")

    p = sub.add_parser("import-netlist", help="make a circuit from a flat schematic netlist")
    p.add_argument("netlist_file")
    p.add_argument("--subckt", default=None)
    p.add_argument("--description", default=None)
    p.add_argument("--license", default="unknown")
    common(p)
    p.set_defaults(fn=cmd_import_netlist)

    p = sub.add_parser("import-cace", help="make circuits, with their benches and limits, from CACE projects")
    p.add_argument("projects", nargs="+", help="project folders (each with cace/NAME.yaml), or the yaml files")
    p.add_argument("--netlist", default=None, help="the schematic netlist, if not at <netlist path>/schematic/NAME.spice")
    p.add_argument("--benches", action="append", metavar="DIR",
                   help="a folder of ngspice benches, searched before the project's own; repeat for more")
    p.add_argument("--timeout", type=int, default=120, help="seconds per bench (default 120, at most 600)")
    common(p)
    p.set_defaults(fn=cmd_import_cace)

    args = ap.parse_args()
    try:
        sys.exit(args.fn(args))
    except SuiteError as e:
        sys.exit(f"suite: {e}")


if __name__ == "__main__":
    main()
