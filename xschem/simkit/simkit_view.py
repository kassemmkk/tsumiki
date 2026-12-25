"""Data for SimKit's Layout and Waves tabs, written as Tcl files xschem sources.

layout: GDS/OASIS (or a Magic .mag, converted to GDS with Magic first) -> the top
cell flattened, polygons per layer with the PDK's KLayout layer colours.
waves: ngspice/Xyce raw files (binary or ASCII) -> vectors per plot, decimated
for drawing, one dataset per file (or per plot in a multi-plot file).
"""

from __future__ import annotations

import os
import re
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

# ----------------------------------------------------------------------------
# Layout


def lyp_layers(pdk_root: str, pdk: str) -> dict:
    """{(layer, datatype): (name, fill colour)} from the PDK's .lyp."""
    p = Path(pdk_root) / pdk / "libs.tech" / "klayout" / "tech" / f"{pdk}.lyp"
    out = {}
    if not p.exists():
        return out
    for props in ET.parse(p).getroot().iter("properties"):
        src = (props.findtext("source") or "").split("@")[0]
        m = re.match(r"^\s*(\d+)/(\d+)", src)
        if not m:
            continue
        name = (props.findtext("name") or "").strip() or src
        color = (props.findtext("fill-color") or props.findtext("frame-color") or "#808080").strip()
        visible = (props.findtext("visible") or "true").strip() == "true"
        out[(int(m.group(1)), int(m.group(2)))] = (name, color, visible)
    return out


def mag_to_gds(mag: Path, out: Path) -> Path:
    from simkit_checks import run_magic

    gds = out / f"{mag.stem}.gds"
    run_magic(f"addpath {mag.parent}\nload {mag.with_suffix('')}\ngds write {gds}\n", out, "mag2gds", out)
    if not gds.exists():
        raise SystemExit(f"simkit: Magic could not write a GDS for {mag}, see {out / 'mag2gds.log'}")
    return gds


def layout_dump(layout: Path, out_tcl: Path, max_shapes: int = 60000) -> None:
    import klayout.db as kdb

    work = out_tcl.parent
    work.mkdir(parents=True, exist_ok=True)
    src = mag_to_gds(layout, work) if layout.suffix == ".mag" else layout
    ly = kdb.Layout()
    ly.read(str(src))
    top = ly.top_cell()
    dbu = ly.dbu
    colors = lyp_layers(os.environ.get("PDK_ROOT", "/nc/pdks"), os.environ.get("PDK", "sky130A"))
    lines = ["# written by simkit_view", f"set ::simkit::lay(file) {{{layout}}}", f"set ::simkit::lay(cell) {{{top.name}}}",
             "set ::simkit::lay(layers) {}"]
    bbox = top.bbox()
    lines.append(f"set ::simkit::lay(bbox) {{{bbox.left * dbu:.4f} {bbox.bottom * dbu:.4f} {bbox.right * dbu:.4f} {bbox.top * dbu:.4f}}}")
    count = 0
    infos = sorted(ly.layer_indexes(), key=lambda i: (ly.get_info(i).layer, ly.get_info(i).datatype))
    for li in infos:
        info = ly.get_info(li)
        key = (info.layer, info.datatype)
        name, color, vis = colors.get(key, (f"{info.layer}/{info.datatype}", "#808080", True))
        polys, texts = [], []
        it = top.begin_shapes_rec(li)
        while not it.at_end() and count < max_shapes:
            sh = it.shape()
            tr = it.trans()
            if sh.is_text():
                t = sh.text.transformed(tr)
                texts.append(f"{{{t.x * dbu:.4f} {t.y * dbu:.4f} {{{t.string}}}}}")
            elif sh.is_box() or sh.is_polygon() or sh.is_path():
                poly = sh.polygon.transformed(tr)
                pts = " ".join(f"{p.x * dbu:.4f} {p.y * dbu:.4f}" for p in poly.each_point_hull())
                polys.append(f"{{{pts}}}")
                count += 1
            it.next()
        if not polys and not texts:
            continue
        tag = f"L{info.layer}_{info.datatype}"
        lines.append(f"lappend ::simkit::lay(layers) {{{tag} {{{name}}} {color} {int(vis)}}}")
        lines.append(f"set ::simkit::lay(poly,{tag}) {{{' '.join(polys)}}}")
        lines.append(f"set ::simkit::lay(text,{tag}) {{{' '.join(texts)}}}")
    if count >= max_shapes:
        lines.append(f"set ::simkit::lay(truncated) {max_shapes}")
    out_tcl.write_text("\n".join(lines) + "\n")
    print(f"simkit: layout {top.name}: {count} shapes on {len(infos)} layers -> {out_tcl}", flush=True)


# ----------------------------------------------------------------------------
# Raw files


def read_raw(path: Path) -> list[dict]:
    """All plots of an ngspice/Xyce raw file, binary or ASCII."""
    data = path.read_bytes()
    plots, pos = [], 0
    while pos < len(data):
        hdr, names, types = {}, [], []
        # header lines up to Binary:/Values:
        while pos < len(data):
            end = data.index(b"\n", pos)
            line = data[pos:end].decode("latin-1").rstrip("\r")
            pos = end + 1
            if line.startswith(("Binary:", "Values:")):
                hdr["_mode"] = line[:-1].lower()
                break
            if line.lower().startswith("variables:"):
                n = int(hdr.get("no. variables", 0))
                for _ in range(n):
                    end = data.index(b"\n", pos)
                    parts = data[pos:end].decode("latin-1").split()
                    pos = end + 1
                    names.append(parts[1])
                    types.append(parts[2] if len(parts) > 2 else "")
                continue
            k, _, v = line.partition(":")
            hdr[k.strip().lower()] = v.strip()
        else:
            break
        nvar, npts = len(names), int(hdr.get("no. points", 0))
        cplx = "complex" in hdr.get("flags", "").lower()
        cols = [[] for _ in names]
        if hdr.get("_mode") == "binary":
            width = 16 if cplx else 8
            block = data[pos:pos + npts * nvar * width]
            pos += npts * nvar * width
            fmt = "<" + "d" * (nvar * (2 if cplx else 1))
            step = nvar * width
            for k in range(npts):
                vals = struct.unpack_from(fmt, block, k * step)
                for j in range(nvar):
                    cols[j].append(abs(complex(vals[2 * j], vals[2 * j + 1])) if cplx else vals[j])
        else:
            text = data[pos:].decode("latin-1").split("\n")
            i = 0
            for _ in range(npts):
                for j in range(nvar):
                    while not text[i].strip():
                        i += 1
                    tok = text[i].split()[-1]
                    if cplx:
                        re_, im = (float(x) for x in tok.split(","))
                        cols[j].append(abs(complex(re_, im)))
                    else:
                        cols[j].append(float(tok))
                    i += 1
            pos = len(data)  # ASCII: assume the rest is this plot
        plots.append({"name": hdr.get("plotname", ""), "names": names, "types": types, "cols": cols,
                      "complex": cplx})
        while pos < len(data) and data[pos:pos + 1] in (b"\n", b"\r"):
            pos += 1
    return plots


def _decimate(x: list[float], ys: list[list[float]], n: int):
    if len(x) <= n:
        return x, ys
    step = len(x) / n
    idx = sorted({int(i * step) for i in range(n)} | {len(x) - 1})
    return [x[i] for i in idx], [[y[i] for i in idx] for y in ys]


def waves_dump(raws: list[tuple[str, Path]], out_tcl: Path, kind: str = "", max_points: int = 2500) -> None:
    """raws: (label, path). One dataset per (file, plot of the wanted kind)."""
    lines = ["# written by simkit_view", "array unset ::simkit::wv", "set ::simkit::wv(datasets) {}"]
    sigs: list[str] = []
    n = 0
    for label, path in raws:
        try:
            plots = read_raw(path)
        except Exception as e:  # noqa: BLE001
            print(f"simkit: cannot read {path}: {e}", flush=True)
            continue
        for p in plots:
            pname = p["name"].lower()
            if "operating" in pname or not p["cols"] or len(p["cols"][0]) < 2:
                continue
            if kind and kind not in pname:
                continue
            keep = [j for j in range(1, len(p["names"])) if not p["types"][j].startswith("notype")]  # .meas results
            x, ys = _decimate(p["cols"][0], [p["cols"][j] for j in keep], max_points)
            names = [_clean(p["names"][j]) for j in keep]
            ds = f"d{n}"
            n += 1
            tag = label if len([q for q in plots if "operating" not in q["name"].lower()]) == 1 else f"{label}:{p['name']}"
            lines.append(f"lappend ::simkit::wv(datasets) {{{ds} {{{tag}}} {{{p['name']}}} {{{_clean(p['names'][0])}}}}}")
            lines.append(f"set ::simkit::wv({ds},x) {{{' '.join(f'{v:.6g}' for v in x)}}}")
            for name, y in zip(names, ys):
                if name not in sigs:
                    sigs.append(name)
                lines.append(f"set ::simkit::wv({ds},{name}) {{{' '.join(f'{v:.6g}' for v in y)}}}")
    lines.append(f"set ::simkit::wv(signals) {{{' '.join(sigs)}}}")
    out_tcl.parent.mkdir(parents=True, exist_ok=True)
    out_tcl.write_text("\n".join(lines) + "\n")
    print(f"simkit: waves {n} dataset(s), {len(sigs)} signal(s) -> {out_tcl}", flush=True)


def _clean(name: str) -> str:
    name = name.lower()
    m = re.match(r"^v\((.*)\)$", name)
    s = m.group(1) if m else name
    return re.sub(r"[\s{}\[\]$\\\";]", "_", s)
