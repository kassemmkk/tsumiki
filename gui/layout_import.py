"""Open a layout that TSUMIKI did not generate: Magic .mag, GDSII or OASIS.

Whatever the source format, the result is one GDSII file with a single top cell, which is
what the viewer and the verifier read. GDSII and OASIS are read by KLayout's library; a
Magic .mag is written out to GDSII by Magic with the SKY130 technology, so it needs Magic
and the PDK (both are in the nc-apps image).

As a command, this converts a file:

    python3 -m gui.layout_import IN.(mag|gds|oas) OUT.gds [--top CELL]
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import klayout.db as k

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

GDS_EXTS = (".gds", ".gds2", ".gdsii", ".gz")
OAS_EXTS = (".oas", ".oasis")
MAG_EXTS = (".mag",)
LAYOUT_EXTS = GDS_EXTS + OAS_EXTS + MAG_EXTS

_SAFE_CELL = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,99}")


class LayoutImportError(ValueError):
    """The file could not be opened as a layout; the message is for the user."""


def layout_format(name: str) -> str:
    low = name.lower()
    if low.endswith(MAG_EXTS):
        return "mag"
    if low.endswith(OAS_EXTS):
        return "oas"
    if low.endswith(GDS_EXTS):
        return "gds"
    raise LayoutImportError(f"{name}: not a layout file (expected .mag, .gds or .oas)")


def safe_cell_name(name: str) -> str:
    """A cell name Magic, Netgen and the verifier all accept."""
    out = re.sub(r"[^A-Za-z0-9_]", "_", name or "")
    if not out or not out[0].isalpha():
        out = "c_" + out
    return out[:100]


def _mag_children(text: str) -> set[str]:
    return {m.group(1) for m in re.finditer(r"^use\s+(\S+)", text, flags=re.M)}


def pick_mag_top(mag_files: list[Path]) -> Path:
    """The .mag that no other given .mag instantiates; the first one given if that is not unique."""
    if len(mag_files) == 1:
        return mag_files[0]
    used: set[str] = set()
    for f in mag_files:
        used |= _mag_children(f.read_text(encoding="utf-8", errors="replace"))
    roots = [f for f in mag_files if f.stem not in used]
    return roots[0] if len(roots) == 1 else mag_files[0]


def mag_to_gds(mag_file: Path, out_gds: Path, work: Path) -> list[str]:
    """Write `mag_file` (and the cells it uses, found next to it or in the PDK) as GDSII.

    Returns the cells Magic could not find, if any.
    """
    from verifier.pdk_config import get_pdk_config

    cfg = get_pdk_config()
    if not shutil.which(cfg.magic_bin) or cfg.magic_rc is None or not cfg.magic_rc.is_file():
        raise LayoutImportError("Opening a .mag file needs Magic and the SKY130 PDK; neither GDS nor OASIS does")
    work.mkdir(parents=True, exist_ok=True)
    out_gds = out_gds.absolute()
    script = (
        f"addpath {{{mag_file.parent.absolute()}}}\n"
        f"load {{{mag_file.stem}}}\n"
        "select top cell\n"
        "expand\n"
        f"gds write {{{out_gds}}}\n"
        "quit -noprompt\n"
    )
    (work / "mag2gds.tcl").write_text(script, encoding="utf-8")
    try:
        proc = subprocess.run(
            [cfg.magic_bin, "-dnull", "-noconsole", "-rcfile", str(cfg.magic_rc), "mag2gds.tcl"],
            cwd=work, capture_output=True, timeout=180,
        )
    except subprocess.TimeoutExpired as exc:
        raise LayoutImportError("Magic did not finish writing the GDS within 3 minutes") from exc
    log = (proc.stdout + proc.stderr).decode(errors="replace")
    (work / "mag2gds.log").write_text(log, encoding="utf-8")
    if not out_gds.is_file() or out_gds.stat().st_size == 0:
        raise LayoutImportError("Magic wrote no GDS for " + mag_file.name + ":\n" + log[-1200:])
    missing = sorted(set(re.findall(r"Cell (\S+) (?:could not be found|couldn't be read)", log))
                     | set(re.findall(r"Couldn't find cell (\S+)", log))
                     | set(re.findall(r"Cannot open file \"?(\S+?)\.mag", log)))
    return missing


def normalize_to_gds(src: Path, out_gds: Path, top: str | None = None) -> dict[str, Any]:
    """Read a GDSII or OASIS file and write one top cell, with a tool-safe name, as GDSII."""
    ly = k.Layout()
    try:
        ly.read(str(src))
    except Exception as exc:
        raise LayoutImportError(f"{src.name} could not be read as a layout: {exc}") from exc
    tops = [c for c in ly.top_cells()]
    if not tops:
        raise LayoutImportError(f"{src.name} has no cells")
    chosen = None
    if top:
        chosen = next((c for c in ly.each_cell() if c.name == top), None)
        if chosen is None:
            raise LayoutImportError(f"{src.name} has no cell named {top}; top cells: {', '.join(c.name for c in tops)}")
    if chosen is None:
        # Several top cells: take the largest. The others are usually unused library cells.
        chosen = max(tops, key=lambda c: (0 if c.bbox().empty() else c.bbox().area()))
    if chosen.bbox().empty():
        raise LayoutImportError(f"cell {chosen.name} in {src.name} is empty")

    original = chosen.name
    name = original if _SAFE_CELL.fullmatch(original) else safe_cell_name(original)
    if name != original:
        taken = {c.name for c in ly.each_cell()}
        base, n = name, 1
        while name in taken:
            n += 1
            name = f"{base[:96]}_{n}"
        ly.rename_cell(chosen.cell_index(), name)

    opts = k.SaveLayoutOptions()
    opts.format = "GDS2"
    opts.select_cell(chosen.cell_index())
    out_gds.parent.mkdir(parents=True, exist_ok=True)
    ly.write(str(out_gds), opts)

    bb = chosen.bbox()
    layers = sorted({(ly.get_info(li).layer, ly.get_info(li).datatype) for li in ly.layer_indices()})
    return {
        "top": name,
        "top_original": original,
        "other_tops": [c.name for c in tops if c.cell_index() != chosen.cell_index()],
        "cells": len(list(chosen.called_cells())) + 1,
        "dbu_um": ly.dbu,
        "bbox_um": [round(v * ly.dbu, 4) for v in (bb.left, bb.bottom, bb.right, bb.top)],
        "layers": [list(ld) for ld in layers],
    }


def import_layout(files: list[Path], out_gds: Path, top: str | None = None) -> dict[str, Any]:
    """Turn the given file(s) into one GDSII at `out_gds`.

    `files` is one .gds / .oas, or one or more .mag (a cell and the cells it uses).
    """
    if not files:
        raise LayoutImportError("No layout file given")
    for f in files:
        if not f.is_file():
            raise LayoutImportError(f"{f} is not a file")
    fmts = {layout_format(f.name) for f in files}
    if len(fmts) > 1:
        raise LayoutImportError("Give one .gds or .oas file, or .mag files only")
    fmt = fmts.pop()
    notes: list[str] = []
    if fmt == "mag":
        want = next((f for f in files if f.stem == top), None) if top else None
        mag = want or pick_mag_top(files)
        with tempfile.TemporaryDirectory(prefix="tsumiki-mag-") as tmp:
            raw = Path(tmp) / "from_magic.gds"
            missing = mag_to_gds(mag, raw, Path(tmp))
            if missing:
                notes.append("Magic could not find these cells, so they are missing from the layout: " + ", ".join(missing))
            info = normalize_to_gds(raw, out_gds, top=None)
        source = mag
    else:
        if len(files) > 1:
            raise LayoutImportError("Give one .gds or .oas file at a time")
        source = files[0]
        info = normalize_to_gds(source, out_gds, top=top)
    if info["other_tops"]:
        notes.append(f"The file has {len(info['other_tops']) + 1} top cells; opened the largest, {info['top_original']}. "
                     "Others: " + ", ".join(info["other_tops"][:8]))
    if info["top"] != info["top_original"]:
        notes.append(f"Cell {info['top_original']} is written as {info['top']}: Magic and Netgen need plain names")
    info.update({"format": fmt, "source": source.name, "notes": notes})
    return info


def main() -> None:
    ap = argparse.ArgumentParser(description="Convert a Magic .mag, GDSII or OASIS layout to a single-top GDSII")
    ap.add_argument("src", nargs="+", help="one .gds or .oas, or one or more .mag files")
    ap.add_argument("out", help="the GDSII file to write")
    ap.add_argument("--top", help="the cell to write, when the file has several top cells")
    args = ap.parse_args()
    try:
        info = import_layout([Path(s) for s in args.src], Path(args.out), top=args.top)
    except LayoutImportError as exc:
        sys.exit(f"layout_import: {exc}")
    info.pop("layers", None)
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
