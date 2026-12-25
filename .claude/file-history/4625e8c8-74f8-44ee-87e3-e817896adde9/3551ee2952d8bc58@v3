"""DRC and LVS for an xschem cell and its layout (Magic + netgen, open PDKs)."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

LAYOUT_EXT = (".mag", ".gds", ".gds.gz", ".oas")


def pdk_paths() -> dict:
    root, pdk = os.environ.get("PDK_ROOT", "/nc/pdks"), os.environ.get("PDK", "sky130A")
    tech = Path(root) / pdk / "libs.tech"
    return {
        "pdk": pdk,
        "magicrc": tech / "magic" / f"{pdk}.magicrc",
        "netgen": next((p for p in [tech / "netgen" / f"{pdk}_setup.tcl", tech / "netgen" / "setup.tcl"] if p.exists()),
                       tech / "netgen" / "setup.tcl"),
        "lyt": tech / "magic" / f"{pdk}.lyt",
        "lyp": tech / "magic" / f"{pdk}.lyp",
    }


def find_layout(sch: Path, cell: str | None = None) -> Path | None:
    cell = cell or sch.stem
    d = sch.parent
    for base in [d, d / "mag", d / "layout", d / "gds", d.parent / "mag", d.parent / "layout", d.parent / "gds"]:
        for ext in LAYOUT_EXT:
            p = base / f"{cell}{ext}"
            if p.exists():
                return p
    return None


def _magic_load(layout: Path) -> str:
    if layout.suffix == ".mag":
        return f"load {layout.with_suffix('')}\n"
    if layout.suffix == ".oas":
        raise SystemExit("simkit: Magic cannot read OASIS; convert to GDS (klayout -b -zz -rd ...) first")
    return f"gds read {layout}\nload {layout.name.split('.')[0]}\n"


def run_magic(script: str, out: Path, log_name: str, cwd: Path) -> str:
    out.mkdir(parents=True, exist_ok=True)
    tcl = out / f"{log_name}.tcl"
    tcl.write_text(script + "\nquit -noprompt\n")
    rc = pdk_paths()["magicrc"]
    p = subprocess.run(["magic", "-dnull", "-noconsole", "-rcfile", str(rc), str(tcl)],
                       cwd=cwd, capture_output=True, text=True, timeout=1800)
    log = p.stdout + "\n" + p.stderr
    (out / f"{log_name}.log").write_text(log)
    return log


def drc(layout: Path, out: Path) -> dict:
    res = out / "drc_result.txt"
    script = _magic_load(layout) + f"""
select top cell
expand
drc euclidean on
drc style drc(full)
drc check
drc catchup
set fh [open {res} w]
set count [drc listall count total]
puts $fh "count $count"
foreach {{why boxes}} [drc listall why] {{
  puts $fh "rule [llength $boxes] $why"
  foreach b [lrange $boxes 0 4] {{ puts $fh "box $b" }}
}}
close $fh
"""
    run_magic(script, out, "drc", layout.parent)
    errors, rules = 0, []
    if res.exists():
        for line in res.read_text().splitlines():
            if line.startswith("rule "):
                n, why = line[5:].split(" ", 1)
                rules.append((int(n), why))
        errors = sum(n for n, _ in rules)
    lines = [f"DRC {layout.name} (Magic, drc(full)): {errors} error(s)" if res.exists()
             else f"DRC {layout.name}: Magic did not finish, see {out / 'drc.log'}"]
    for n, why in sorted(rules, reverse=True):
        lines.append(f"  {n:5d}  {why}")
    (out / "drc.txt").write_text("\n".join(lines) + "\n")
    return {"ok": res.exists() and errors == 0, "errors": errors, "report": out / "drc.txt", "text": "\n".join(lines)}


def lvs(sch: Path, layout: Path, out: Path, cell: str | None = None) -> dict:
    cell = cell or sch.stem
    out.mkdir(parents=True, exist_ok=True)
    # schematic side: xschem LVS netlist, top as .subckt, no X prefix on devices
    subprocess.run(["xschem", "-n", "-s", "-q", "-x", "--tcl",
                    "set lvs_netlist 1; set top_is_subckt 1; set spiceprefix 0",
                    "-o", str(out), str(sch)], cwd=sch.parent, capture_output=True, text=True, timeout=300)
    sch_net = out / f"{sch.stem}.spice"
    sch_lvs = out / f"{cell}_sch.spice"
    if not sch_net.exists():
        raise SystemExit(f"simkit: xschem wrote no netlist for {sch}")
    sch_net.rename(sch_lvs)
    # layout side: Magic extraction
    lay = out / f"{cell}_lay.spice"
    ext = out / "ext"
    ext.mkdir(exist_ok=True)
    script = _magic_load(layout) + f"""
select top cell
extract path {ext}
extract do local
extract all
ext2spice lvs
ext2spice -p {ext} -o {lay}
"""
    run_magic(script, out, "extract", layout.parent)
    if not lay.exists():
        raise SystemExit(f"simkit: Magic extraction failed, see {out / 'extract.log'}")
    report = out / "lvs_report.txt"
    p = subprocess.run(["netgen", "-batch", "lvs", f"{lay} {cell}", f"{sch_lvs} {cell}",
                        str(pdk_paths()["netgen"]), str(report)],
                       cwd=out, capture_output=True, text=True, timeout=1800)
    log = p.stdout + "\n" + p.stderr
    (out / "netgen.log").write_text(log)
    rep = report.read_text(errors="replace") if report.exists() else ""
    match = bool(re.search(r"Circuits match uniquely", log + rep)) and not re.search(r"do not match|Netlists do not match", log + rep)
    pins_bad = "pin matching" in (log + rep).lower() and "mismatch" in (log + rep).lower()
    lines = [f"LVS {cell}: {'MATCH' if match else 'MISMATCH'}{' (pin mismatch)' if pins_bad else ''}",
             f"  layout netlist    {lay}", f"  schematic netlist {sch_lvs}", f"  report            {report}"]
    summary = [l for l in rep.splitlines() if re.search(r"(Number of (devices|nets)|match|Mismatch|differ)", l, re.I)]
    lines += ["", *summary[-25:]]
    (out / "lvs.txt").write_text("\n".join(lines) + "\n")
    return {"ok": match, "report": out / "lvs.txt", "text": "\n".join(lines)}


def pex(layout: Path, out: Path, cell: str, mode: str = "c") -> Path:
    """Magic parasitic extraction of CELL: mode 'c' (coupling and ground caps) or
    'rc' (also resistance, via extresist). Returns the extracted SPICE file."""
    out.mkdir(parents=True, exist_ok=True)
    spice = out / f"{cell}_pex_{mode}.spice"
    if spice.exists():
        spice.unlink()
    script = f"addpath {layout.parent}\n" + _magic_load(layout) + "select top cell\nextract path .\nextract do local\n"
    if mode == "rc":
        script += """extract do resistance
extract all
ext2sim labels on
ext2sim
extresist tolerance 10
extresist
ext2spice lvs
ext2spice cthresh 0
ext2spice extresist on
"""
    else:
        script += """extract all
ext2spice lvs
ext2spice cthresh 0
"""
    script += f"ext2spice -o {spice}\n"
    run_magic(script, out, f"pex_{mode}", out)
    if not spice.exists():
        raise SystemExit(f"simkit: parasitic extraction failed, see {out / f'pex_{mode}.log'}")
    return spice
