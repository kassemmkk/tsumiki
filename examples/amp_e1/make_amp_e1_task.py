"""Port amp_e1.spice (gf180mcuD, 6 V devices) to a SKY130 TSUMIKI task (DRC/LVS only, no PEX).

Usage:  python examples/amp_e1/make_amp_e1_task.py [path/to/amp_e1.spice]
Writes: examples/amp_e1/amp_e1_sky130.spice and examples/amp_e1/amp_e1_task.json

Porting rules (deterministic; electrical equivalence is NOT preserved or checked):
  * nfet_06v0 / pfet_06v0 -> sky130_fd_pr__{n,p}fet_g5v0d10v5, W/L kept as drawn (all L >= 0.5 um min).
  * Total width per instance is preserved (W_total = w * m). Fingers are capped at WF_MAX um and the
    resulting finger count is split into m copies x nf fingers so that a row stays <= ROW_MAX um long.
    (TSUMIKI makes the model place every m copy separately, so the original m=32 etc. are folded into nf.)
  * Ideal 1 uA reference `ib` is removed; VBN becomes a top-level port (bias input).
  * Ideal Rz (28k) -> sky130_fd_pr__res_high_po_0p35 (~320 ohm/sq) with body on VSS.
  * Ideal Cc (4.5p) -> 4 x sky130_fd_pr__cap_mim_m3_1 23.5x23.5 um (~1.12 pF each).
  * Net and device names are upper-cased; the non-standard `par=` parameter is dropped.
"""
from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]

WF_MAX = 10.0      # max finger width (um)
ROW_MAX = 60.0     # target max row length (um)
SD_PITCH = 0.9     # approx. per-finger S/D overhead for 5 V devices (um), footprint estimate only
GRID = 0.005

MODEL_MAP = {
    "nfet_06v0": ("nfet", "sky130_fd_pr__nfet_g5v0d10v5"),
    "pfet_06v0": ("pfet", "sky130_fd_pr__pfet_g5v0d10v5"),
}
RES_MODEL, RES_W, RES_RSH = "sky130_fd_pr__res_high_po_0p35", 0.35, 319.8
MIM_MODEL, MIM_SIDE, MIM_M = "sky130_fd_pr__cap_mim_m3_1", 23.5, 4
TOP_PORTS = ["VDD", "VSS", "INP", "INN", "OUT", "VBN"]


def fmt(v: float) -> str:
    return f"{v:.3f}".rstrip("0").rstrip(".")


def snap(v: float) -> float:
    return round(round(v / GRID) * GRID, 3)


def split_fingers(w: float, l: float, m: int) -> tuple[float, int, int]:
    """Return (finger_w, nf, m_new) preserving W_total = w*m."""
    n_w = max(1, math.ceil(w / WF_MAX - 1e-9))
    wf = snap(w / n_w)
    if abs(wf * n_w - w) > 1e-6:
        raise ValueError(f"finger width {w}/{n_w} is off-grid")
    fingers = n_w * m
    for m_new in sorted(d for d in range(1, fingers + 1) if fingers % d == 0):
        nf = fingers // m_new
        if nf * (l + SD_PITCH) <= ROW_MAX:
            return wf, nf, m_new
    return wf, 1, fingers


def parse_val(tok: str) -> float:
    mult = {"u": 1.0, "p": 1.0, "k": 1e3}
    t = tok.lower()
    return float(t[:-1]) * mult[t[-1]] if t[-1] in mult else float(t)


def main(src: Path) -> None:
    lines = src.read_text().splitlines()
    devices: list[dict] = []
    net_lines: list[str] = []
    for raw in lines:
        s = raw.strip()
        if not s or s.startswith("*") or s.lower().startswith((".subckt", ".ends")):
            continue
        p = s.split()
        name = p[0].upper()
        if name.startswith("XM"):
            nets = [n.upper() for n in p[1:5]]
            kind, model = MODEL_MAP[p[5]]
            props = {k.lower(): v for k, v in (q.split("=", 1) for q in p[6:] if "=" in q)}
            w, l, m = parse_val(props["w"]), parse_val(props["l"]), int(props.get("m", 1))
            if int(props.get("nf", 1)) != 1:
                raise ValueError(f"{name}: nf>1 in source not handled")
            wf, nf, m_new = split_fingers(w, l, m)
            devices.append({"name": name[1:], "kind": kind, "model": model, "nets": nets,
                            "w": wf, "l": l, "nf": nf, "m": m_new,
                            "src": {"w": w, "l": l, "m": m}})
            net_lines.append(f"{name} {' '.join(nets)} {model} w={fmt(wf * nf)} l={fmt(l)} nf={nf} m={m_new}")
        elif name.startswith("R"):
            a, b, val = p[1].upper(), p[2].upper(), parse_val(p[3])
            l = snap(val * RES_W / RES_RSH)
            iname = "X" + name
            devices.append({"name": name, "kind": "res", "model": RES_MODEL, "nets": [a, b, "VSS"],
                            "w": RES_W, "l": l, "nf": 1, "m": 1, "src": {"ohm": val}})
            net_lines.append(f"{iname} {a} {b} VSS {RES_MODEL} l={fmt(l)}")
        elif name.startswith("C"):
            a, b = p[1].upper(), p[2].upper()
            iname = "X" + name
            devices.append({"name": name, "kind": "mim", "model": MIM_MODEL, "nets": [a, b],
                            "w": MIM_SIDE, "l": MIM_SIDE, "nf": 1, "m": MIM_M, "src": {"F": p[3]}})
            net_lines.append(f"{iname} {a} {b} {MIM_MODEL} w={fmt(MIM_SIDE)} l={fmt(MIM_SIDE)} m={MIM_M}")
        elif name.startswith("I"):
            continue  # ideal reference removed; VBN exported as a port
        else:
            raise ValueError(f"unhandled line: {s}")

    netlist = "\n".join([f".subckt TOP {' '.join(TOP_PORTS)}", *net_lines, ".ends TOP"])

    # ---- footprint-based area estimate (unit copies), used for the area bound
    def fp(d: dict) -> float:
        if d["kind"] in ("nfet", "pfet"):
            return (d["nf"] * (d["l"] + SD_PITCH) + 1.2) * (d["w"] + 1.6) * d["m"]
        if d["kind"] == "res":
            return (d["w"] + 1.4) * (d["l"] + 2.0)
        return (d["w"] + 3.0) * (d["l"] + 3.0) * d["m"]

    raw_area = sum(fp(d) for d in devices)
    # 2.2x overhead for guard rings, separate PFET wells (6 bulk nets), routing channels; then 1.5x slack.
    area_bound = round(raw_area * 2.2 * 1.5, 1)

    def fet(name: str) -> dict:
        return next(d for d in devices if d["name"] == name)

    def sel(name: str) -> dict:
        d = fet(name)
        return {"kind": d["kind"], "gate": d["nets"][1], "drain": d["nets"][0], "w_um": d["w"], "l_um": d["l"]}

    def sym(a: str | list[str], b: str | list[str], nets=None) -> dict:
        def one(x):
            return sel(x) if isinstance(x, str) else {"any_of": [sel(n) for n in x]}
        out = {"a": one(a), "b": one(b), "route_mirror": False}
        if nets:
            out["nets"] = nets
        return out

    constraints = {
        "guard_rings": True,
        "symmetric_pairs": [
            sym("MP1", ["MP2A", "MP2B"]),          # PMOS input pair (INN side 6 vs INP side 3+3)
            sym("MN1", ["MN2A", "MN2B"]),          # NMOS input pair
            sym("MP6A", "MP6B"),                    # folded-cascode PMOS sources (T2A/T2B)
            sym("MN6A", "MN6B"),                    # folded-cascode NMOS sinks (F2A/F2B)
            sym("MC1", "MC2"),                      # class-AB control pair
        ],
        "matching_groups": [
            {"id": "nmirror_tail", "members": [sel("MNM1"), sel("MNM2")], "common_centroid": True,
             "centroid_tolerance_um": 0.005, "same_orientation": True, "check_second_moment": False},
        ],
        "dummies": [],
        "net_classes": {"VDD": {"power": True, "min_width_um": 0.6},
                        "VSS": {"power": True, "min_width_um": 0.6},
                        "OUT": {"power": False, "min_width_um": 0.6}},
        "differential_nets": [],
        "coupling_pairs": [],
        "max_aspect_ratio": 4.0,
    }

    task = {
        "id": "amp_e1_sky130",
        "tier": "T5",
        "family": "custom_amp_e1_class_ab",
        "variant": 0,
        "seed": 0,
        "generator_version": "amp_e1_port_v1",
        "subckt": "TOP",
        "ports": TOP_PORTS,
        "devices": [{k: v for k, v in d.items() if k != "src"} for d in devices],
        "netlist": netlist,
        "constraints": constraints,
        "area_bound_um2": area_bound,
        "area_ratio_limit": 1.5,
        "description": (
            "Rail-to-rail complementary-input folded-cascode op-amp with class-AB (Monticelli-style) output, "
            "floating class-AB control, slew-boost, Miller compensation (2x Rz+Cc) and self-contained bias "
            "network fed by external VBN reference current. Ported from gf180mcuD 6 V to SKY130 g5v0d10v5; "
            "physical signoff only (DRC/LVS/constraints/area/density), no electrical specs."
        ),
    }
    # Same prompt format as the benchmark splits (eval_vllm.py reads entry["messages"]).
    public_task = {k: v for k, v in task.items() if k not in ("variant", "seed", "generator_version", "split")}
    prompt = (
        "Implement this fixed SKY130 task. Keep every device and connection exact, meet all constraints and area limits.\n"
        "TASK_JSON=" + json.dumps(public_task, separators=(",", ":"), ensure_ascii=False)
    )
    entry = {"task_id": task["id"], "family": task["family"], "tier": task["tier"], "split": "custom",
             "license": "proprietary-input", "task": task,
             "messages": [{"role": "user", "content": prompt}]}

    (HERE / "amp_e1_sky130.spice").write_text(
        "* amp_e1 ported to SKY130 (g5v0d10v5) by make_amp_e1_task.py — layout-only, not re-sized electrically\n"
        + netlist + "\n")
    bench = {"version": "tsumiki_v3.0", "split": "custom_amp_e1", "num_tasks": 1, "tasks": [entry]}
    (HERE / "amp_e1_task.json").write_text(json.dumps(bench, indent=1) + "\n")

    n_place = sum(d["m"] for d in devices)
    print(f"devices={len(devices)}  placements(sum m)={n_place}  "
          f"unmerged units={sum(d['nf'] * d['m'] for d in devices)}")
    print(f"raw footprint={raw_area:.0f} um^2  area_bound={area_bound} um^2 (~{math.sqrt(area_bound):.0f} um square)")
    for d in devices:
        s = d["src"]
        print(f"  {d['name']:7s} {d['kind']:4s} {json.dumps(s):38s} -> w/f={d['w']:<6g} l={d['l']:<6g} nf={d['nf']:<3d} m={d['m']}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "amp_e1.spice")
