"""Transistor bias, saturation and voltage-stress reports from ngspice runs.

The netlist is flattened to find every MOSFET with its hierarchical name (x1.xm9)
and the nets on its terminals. An operating point saves each device's id, vth,
vdsat, gm and gds; an optional transient with `save all` gives the largest
terminal voltages over time for the stress check.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

MOS_MODEL_RE = re.compile(r"(nfet|pfet|nmos|pmos|nch|pch)", re.I)
DEVICE_PARAMS = ["id", "vth", "vdsat", "gm", "gds", "cgg"]

# Voltage ratings by model name (first match wins). Volts; gate = |Vgs| and |Vgd|,
# drain = |Vds|, bulk = |Vbs| and |Vbd|. From the SkyWater SKY130 device
# documentation's operating voltages; edit stress_limits.json beside this file to
# change them or add a PDK.
DEFAULT_LIMITS = [
    {"match": "g5v0d16v0", "gate": 5.5, "drain": 16.0, "bulk": 16.0},
    {"match": "g5v0d10v5", "gate": 5.5, "drain": 10.5, "bulk": 10.5},
    {"match": "05v0", "gate": 5.5, "drain": 5.5, "bulk": 5.5},
    {"match": "03v3", "gate": 3.6, "drain": 3.6, "bulk": 3.6},
    {"match": "01v8", "gate": 1.95, "drain": 1.95, "bulk": 1.95},
    {"match": "sg13_lv", "gate": 1.5, "drain": 1.5, "bulk": 1.5},
    {"match": "sg13_hv", "gate": 3.6, "drain": 3.6, "bulk": 3.6},
]
WARN_FRACTION = 0.9
SAT_MARGIN_WARN = 0.1  # V: Vds - Vdsat below this is "edge of saturation"


def limits_table() -> list[dict]:
    p = Path(__file__).with_name("stress_limits.json")
    if p.exists():
        return json.loads(p.read_text())
    return DEFAULT_LIMITS


def limits_for(model: str) -> dict | None:
    for row in limits_table():
        if row["match"].lower() in model.lower():
            return row
    return None


@dataclass
class Mos:
    path: str          # x1.xm9 (lower case, as ngspice names it)
    cell: str          # subcircuit it sits in ("" = top)
    name: str          # XM9
    model: str
    nets: list[str]    # flattened d g s b node names
    params: dict = field(default_factory=dict)  # W, L, nf, mult as written

    @property
    def ptype(self) -> bool:
        return bool(re.search(r"pfet|pmos|pch", self.model, re.I))

    def vector(self, p: str) -> str:
        if self.name.lower().startswith("x"):  # PDK subcircuit wrapping one MOSFET (sky130)
            return f"@m.{self.path}.m{self.model.lower()}[{p}]"
        if "." in self.path:
            return f"@m.{self.path}[{p}]"
        return f"@{self.path}[{p}]"


# ----------------------------------------------------------------------------
# Netlist flattening


def flatten(lines: list[str]) -> list[Mos]:
    subckts: dict[str, tuple[list[str], list[str]]] = {}
    top: list[str] = []
    globals_ = {"0", "gnd"}
    cur = None
    in_ctrl = False
    for line in lines:
        s = line.strip()
        low = s.lower()
        if low.startswith(".control"):
            in_ctrl = True
        if in_ctrl:
            if low.startswith(".endc"):
                in_ctrl = False
            continue
        if not s or s.startswith("*"):
            continue
        parts = s.split()
        if low.startswith(".subckt"):
            ports = [p for p in parts[2:] if "=" not in p]
            cur = parts[1].lower()
            subckts[cur] = ([p.lower() for p in ports], [])
        elif low.startswith(".ends"):
            cur = None
        elif low.startswith(".global"):
            globals_.update(p.lower() for p in parts[1:])
        elif cur is not None:
            subckts[cur][1].append(s)
        else:
            top.append(s)

    devices: list[Mos] = []

    def net(n: str, prefix: str, netmap: dict) -> str:
        n = n.lower()
        if n in netmap:
            return netmap[n]
        if n in globals_:
            return n
        return prefix + n

    def walk(body: list[str], cell: str, prefix: str, netmap: dict, depth: int) -> None:
        if depth > 50:
            return
        for s in body:
            parts = s.split()
            head = parts[0].lower()
            if head.startswith("x"):
                pos = [p for p in parts[1:] if "=" not in p]
                if not pos:
                    continue
                sub = pos[-1].lower()
                nodes = pos[:-1]
                kv = dict(p.split("=", 1) for p in parts[1:] if "=" in p)
                if sub in subckts:
                    ports, sbody = subckts[sub]
                    m = {p: net(n, prefix, netmap) for p, n in zip(ports, nodes)}
                    walk(sbody, sub, prefix + head + ".", m, depth + 1)
                elif MOS_MODEL_RE.search(sub) and len(nodes) >= 4:
                    devices.append(Mos(prefix + head, cell, parts[0], sub,
                                       [net(n, prefix, netmap) for n in nodes[:4]], kv))
            elif head.startswith("m") and len(parts) >= 6:
                kv = dict(p.split("=", 1) for p in parts[6:] if "=" in p)
                devices.append(Mos(prefix + head, cell, parts[0], parts[5],
                                   [net(n, prefix, netmap) for n in parts[1:5]], kv))

    walk(top, "", "", {}, 0)
    return devices


# ----------------------------------------------------------------------------
# ngspice ASCII raw files


def read_ascii_raw(path: Path) -> list[dict]:
    """Every plot in the file: {'name', 'vars': [names], 'data': {name: [values]}}."""
    plots = []
    text = path.read_text(errors="replace").splitlines()
    i = 0
    while i < len(text):
        if not text[i].startswith("Title:"):
            i += 1
            continue
        hdr = {}
        while i < len(text) and not text[i].startswith("Variables:"):
            k, _, v = text[i].partition(":")
            hdr[k.strip().lower()] = v.strip()
            i += 1
        nvar, npts = int(hdr.get("no. variables", 0)), int(hdr.get("no. points", 0))
        complex_ = "complex" in hdr.get("flags", "")
        i += 1
        names = []
        for _ in range(nvar):
            parts = text[i].split()
            names.append(_norm(parts[1]))
            i += 1
        while i < len(text) and not text[i].startswith("Values:"):
            i += 1
        i += 1
        vals: list[list[float]] = [[] for _ in names]
        for _ in range(npts):
            for k in range(nvar):
                tok = text[i].split()[-1]
                vals[k].append(float(tok.split(",")[0]) if complex_ else float(tok))
                i += 1
            while i < len(text) and not text[i].strip():
                i += 1
        plots.append({"name": hdr.get("plotname", ""), "vars": names, "data": dict(zip(names, vals))})
    return plots


def _norm(name: str) -> str:
    name = name.lower()
    m = re.match(r"^v\((.*)\)$", name) or re.match(r"^i\((@.*)\)$", name)
    return m.group(1) if m else name


# ----------------------------------------------------------------------------
# Netlist rewriting for the bias runs


def op_bias_netlist(lines: list[str], devices: list[Mos]) -> list[str]:
    from simkit import ANALYSIS_RE

    out, in_ctrl = [], False
    for line in lines:
        low = line.strip().lower()
        if low.startswith(".control"):
            in_ctrl = True
            continue
        if in_ctrl:
            in_ctrl = not low.startswith(".endc")
            continue
        if ANALYSIS_RE.match(line) or low.startswith(".save") or low == ".end":
            continue
        out.append(line)
    saves = []
    for d in devices:
        saves.append("save " + " ".join(d.vector(p) for p in DEVICE_PARAMS))
    out += [".option savecurrents", ".control", "save all", *saves, "op", "write op.raw",
            "set filetype=ascii", "write bias.raw", ".endc", ".end"]
    return out


def tran_stress_netlist(lines: list[str]) -> list[str]:
    """The testbench as it is, but every node saved and raw files written as ASCII."""
    out = []
    for line in lines:
        low = line.strip().lower()
        if low.startswith(".save"):
            continue
        out.append(line)
        if low.startswith(".control"):
            out += ["save all", "set filetype=ascii"]
    return out


# ----------------------------------------------------------------------------
# Analysis


def _v(data: dict, node: str, k: int | None = None) -> float:
    if node in ("0", "gnd"):
        return 0.0
    arr = data.get(node)
    if arr is None:
        raise KeyError(node)
    return arr[0] if k is None else arr[k]


def analyse(devices: list[Mos], op_plot: dict, tran_plots: list[dict]) -> list[dict]:
    rows = []
    data = op_plot["data"]
    for d in devices:
        r: dict = {"path": d.path, "cell": d.cell, "name": d.name, "model": d.model,
                   "type": "pmos" if d.ptype else "nmos", "nets": d.nets,
                   "w": d.params.get("W", d.params.get("w", "")), "l": d.params.get("L", d.params.get("l", "")),
                   "nf": d.params.get("nf", ""), "mult": d.params.get("mult", d.params.get("m", ""))}
        try:
            vd, vg, vs, vb = (_v(data, n) for n in d.nets)
        except KeyError as e:
            r["error"] = f"node {e} not in the OP results"
            rows.append(r)
            continue
        for p in DEVICE_PARAMS:
            val = data.get(d.vector(p).lower())
            r[p] = val[0] if val else None
        sign = -1.0 if d.ptype else 1.0
        vgs, vds, vbs = vg - vs, vd - vs, vb - vs
        r.update(vgs=vgs, vds=vds, vbs=vbs, vgd=vg - vd)
        # region, in NMOS terms (a PMOS is mirrored); a reversed device swaps D and S
        vgs_n, vds_n = sign * vgs, sign * vds
        if vds_n < 0:
            vgs_n, vds_n = sign * (vg - vd), -vds_n
            r["reversed"] = True
        vth = abs(r["vth"]) if r.get("vth") is not None else None
        vdsat = abs(r["vdsat"]) if r.get("vdsat") is not None else None
        if vth is None:
            r["region"] = "unknown"
        else:
            vov = vgs_n - vth
            r["vov"] = vov
            if vov < -0.1:
                r["region"] = "off"
            elif vov < 0:
                r["region"] = "subthreshold"
            elif vdsat is not None and vds_n >= vdsat:
                r["region"] = "saturation"
                r["sat_margin"] = vds_n - vdsat
            else:
                r["region"] = "triode"
                if vdsat is not None:
                    r["sat_margin"] = vds_n - vdsat
        if r.get("id") and r.get("gm"):
            r["gm_id"] = abs(r["gm"] / r["id"])
        if r.get("gm") and r.get("gds"):
            r["gain"] = abs(r["gm"] / r["gds"]) if r["gds"] else None
        r["stress"] = stress(d, [(vd, vg, vs, vb)], "op")
        for tp in tran_plots:
            try:
                n = len(tp["data"][tp["vars"][0]])
                samples = [tuple(_v(tp["data"], nn, k) for nn in d.nets) for k in range(n)]
            except KeyError:
                continue
            r["stress_tran"] = stress(d, samples, tp["name"])
            break
        rows.append(r)
    return rows


def stress(d: Mos, samples: list[tuple], source: str) -> dict:
    lim = limits_for(d.model)
    mx = {"vgs": 0.0, "vgd": 0.0, "vds": 0.0, "vbs": 0.0, "vbd": 0.0}
    for vd, vg, vs, vb in samples:
        mx["vgs"] = max(mx["vgs"], abs(vg - vs))
        mx["vgd"] = max(mx["vgd"], abs(vg - vd))
        mx["vds"] = max(mx["vds"], abs(vd - vs))
        mx["vbs"] = max(mx["vbs"], abs(vb - vs))
        mx["vbd"] = max(mx["vbd"], abs(vb - vd))
    out = {"source": source, "max": mx, "status": "no rating", "worst": None}
    if not lim:
        return out
    ratio = {
        "vgs": mx["vgs"] / lim["gate"], "vgd": mx["vgd"] / lim["gate"], "vds": mx["vds"] / lim["drain"],
        "vbs": mx["vbs"] / lim["bulk"], "vbd": mx["vbd"] / lim["bulk"],
    }
    worst = max(ratio, key=ratio.get)
    out.update(limits=lim, ratio=ratio, worst=worst,
               status="OVER" if ratio[worst] > 1 else ("warn" if ratio[worst] > WARN_FRACTION else "ok"))
    return out


# ----------------------------------------------------------------------------
# Reports


def eng(v, unit="") -> str:
    if v is None:
        return "-"
    a = abs(v)
    for f, p in [(1e9, "G"), (1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "u"), (1e-9, "n"), (1e-12, "p"), (1e-15, "f")]:
        if a >= f:
            return f"{v / f:.3g}{p}{unit}"
    return f"{v:.3g}{unit}" if a else f"0{unit}"


def write_reports(rows: list[dict], out: Path) -> None:
    (out / "bias.json").write_text(json.dumps(rows, indent=1, default=str))
    # Tcl: one array entry per device, a flat key/value list for `dict get`
    tcl = ["# written by simkit bias", "array unset ::simkit::bias", "array set ::simkit::bias {}"]
    for r in rows:
        flat = {k: v for k, v in r.items() if not isinstance(v, (dict, list))}
        flat["nets"] = " ".join(r.get("nets", []))
        for tag in ("stress", "stress_tran"):
            s = r.get(tag)
            if s:
                flat[f"{tag}_status"] = s["status"]
                flat[f"{tag}_worst"] = s["worst"] or ""
                flat[f"{tag}_source"] = s["source"]
                for k, v in s["max"].items():
                    flat[f"{tag}_{k}"] = v
                if s.get("limits"):
                    flat["lim_gate"], flat["lim_drain"], flat["lim_bulk"] = (s["limits"][k] for k in ("gate", "drain", "bulk"))
        items = " ".join(f"{k} {_tcl(v)}" for k, v in flat.items())
        tcl.append(f"set ::simkit::bias({r['path']}) {{{items}}}")
    (out / "bias.tcl").write_text("\n".join(tcl) + "\n")

    sat = ["SATURATION REPORT", "",
           f"{'device':<22}{'model':<32}{'region':<14}{'Vov':>9}{'Vds':>9}{'Vdsat':>9}{'margin':>9}{'Id':>10}{'gm/Id':>8}"]
    flagged = []
    for r in rows:
        if "error" in r:
            sat.append(f"{r['path']:<22}{r['model']:<32}{r['error']}")
            continue
        m = r.get("sat_margin")
        flag = ""
        if r["region"] != "saturation":
            flag = "  <- not saturated"
        elif m is not None and m < SAT_MARGIN_WARN:
            flag = "  <- edge"
        if flag:
            flagged.append(r["path"])
        sat.append(f"{r['path']:<22}{r['model'][-30:]:<32}{r['region']:<14}{_f(r.get('vov')):>9}{_f(abs(r['vds'])):>9}"
                   f"{_f(abs(r['vdsat']) if r.get('vdsat') is not None else None):>9}{_f(m):>9}"
                   f"{eng(abs(r['id']) if r.get('id') is not None else None, 'A'):>10}{_f(r.get('gm_id'), 1):>8}{flag}")
    sat += ["", f"{len(flagged)} of {len(rows)} device(s) not in saturation or within {SAT_MARGIN_WARN} V of its edge."]

    st = ["VOLTAGE STRESS REPORT", "",
          f"{'device':<22}{'model':<32}{'from':<10}{'|Vgs|':>8}{'|Vgd|':>8}{'|Vds|':>8}{'|Vbs|':>8}{'|Vbd|':>8}  {'rating g/d/b':<16}status"]
    bad = 0
    for r in rows:
        for tag in ("stress", "stress_tran"):
            s = r.get(tag)
            if not s:
                continue
            mx, lim = s["max"], s.get("limits")
            rating = f"{lim['gate']}/{lim['drain']}/{lim['bulk']}" if lim else "-"
            status = s["status"] + (f" ({s['worst']} {s['ratio'][s['worst']] * 100:.0f}%)" if s.get("worst") else "")
            if s["status"] in ("OVER", "warn"):
                bad += 1
            st.append(f"{r['path']:<22}{r['model'][-30:]:<32}{s['source'][:9]:<10}{mx['vgs']:>8.3f}{mx['vgd']:>8.3f}"
                      f"{mx['vds']:>8.3f}{mx['vbs']:>8.3f}{mx['vbd']:>8.3f}  {rating:<16}{status}")
    st += ["", f"{bad} finding(s) at or above {WARN_FRACTION * 100:.0f}% of a rating. Ratings: stress_limits.json "
               f"or DEFAULT_LIMITS in simkit_bias.py."]
    (out / "saturation.txt").write_text("\n".join(sat) + "\n")
    (out / "stress.txt").write_text("\n".join(st) + "\n")


def _f(v, nd=3) -> str:
    return "-" if v is None else f"{v:.{nd}f}"


def _tcl(v) -> str:
    if v is None:
        return "{}"
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, float):
        return f"{v:.6g}"
    s = str(v)
    return "{" + s.replace("{", "(").replace("}", ")") + "}" if (not s or re.search(r"[\s{}\[\]$\\\";]", s)) else s
