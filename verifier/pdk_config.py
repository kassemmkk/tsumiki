"""Centralized SKY130 PDK & open-source EDA tool resolution via environment variables.

Environment variables (all optional if PDK_ROOT or PDKPATH is set):
- PDK_ROOT            : OpenLane / Volare PDK root directory (e.g. ~/.volare/volare/sky130/versions/<hash>)
- PDK                 : PDK variant name (default: 'sky130A')
- PDKPATH             : Direct path to sky130A directory (overrides $PDK_ROOT/$PDK)
- SKY130_MAGIC_TECH   : Path to sky130A.tech (default: $PDKPATH/libs.tech/magic/sky130A.tech)
- SKY130_MAGIC_RC     : Path to sky130A.magicrc (default: $PDKPATH/libs.tech/magic/sky130A.magicrc)
- SKY130_NETGEN_SETUP : Path to sky130A_setup.tcl (default: $PDKPATH/libs.tech/netgen/sky130A_setup.tcl)
- SKY130_SPICE_LIB    : Path to sky130.lib.spice (default: $PDKPATH/libs.tech/ngspice/sky130.lib.spice)
- SKY130_KLAYOUT_DRC  : Path to sky130A_mr.drc (default: $PDKPATH/libs.tech/klayout/drc/sky130A_mr.drc)
- MAGIC_BIN           : Magic executable (default: 'magic')
- NETGEN_BIN          : Netgen executable (default: 'netgen')
- NGSPICE_BIN         : ngspice executable (default: 'ngspice')
- KLAYOUT_BIN         : Optional KLayout executable (default: 'klayout')

Where the tools come from: the nc-apps image, and nowhere else by default. Magic, Netgen,
ngspice and KLayout differ between builds, and so do the results, so a run outside that
image is refused instead of using whatever this machine has on PATH. Run through `ncc`
(`ncc -i tsumiki-example ...`, `ncc -i tsumiki-run CMD`) or scripts/nc_tsumiki.sh.
- TSUMIKI_HOST_TOOLS=1 : use this machine's own tools and PDK anyway
"""
from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PDKConfig:
    pdk_path: Path | None
    magic_tech: Path | None
    magic_rc: Path | None
    netgen_setup: Path | None
    spice_lib: Path | None
    klayout_drc: Path | None
    magic_bin: str
    netgen_bin: str
    ngspice_bin: str
    klayout_bin: str | None


def resolve_pdk_path() -> Path | None:
    pdkpath = os.environ.get("PDKPATH", "").strip()
    if pdkpath:
        return Path(pdkpath)
    pdk_root = os.environ.get("PDK_ROOT", "").strip()
    if pdk_root:
        pdk = os.environ.get("PDK", "sky130A").strip() or "sky130A"
        cand = Path(pdk_root) / pdk
        if cand.is_dir():
            return cand
        return Path(pdk_root)
    return None


def _env_or_pdk(env_key: str, pdk: Path | None, rel: str) -> Path | None:
    val = os.environ.get(env_key, "").strip()
    if val:
        return Path(val)
    return (pdk / rel) if pdk is not None else None


def in_nc_apps_image() -> bool:
    """True inside the nc-apps image: it sets NC_APPS to its tool tree, /nc/apps."""
    root = os.environ.get("NC_APPS", "").strip() or "/nc/apps"
    return Path(root, "magic").is_dir()


def require_nc_apps_tools() -> None:
    """Refuse to resolve tools outside the nc-apps image, unless told otherwise."""
    if in_nc_apps_image() or os.environ.get("TSUMIKI_HOST_TOOLS", "").strip() == "1":
        return
    raise RuntimeError(
        "TSUMIKI takes Magic, Netgen, ngspice and KLayout from the nc-apps image, and this "
        "is not that image. Run it through ncc from this checkout, for example "
        "`ncc -i tsumiki-example --example ota_5t_diff --out-dir runs/x` or "
        "`ncc -i tsumiki-run python3 FILE.py` (scripts/nc_tsumiki.sh does the same). "
        "TSUMIKI_HOST_TOOLS=1 uses the tools and the PDK installed on this machine instead."
    )


def get_pdk_config() -> PDKConfig:
    require_nc_apps_tools()
    pdk = resolve_pdk_path()
    kl_env = os.environ.get("KLAYOUT_BIN", "").strip()
    kl_bin = kl_env or shutil.which("klayout")
    return PDKConfig(
        pdk_path=pdk,
        magic_tech=_env_or_pdk("SKY130_MAGIC_TECH", pdk, "libs.tech/magic/sky130A.tech"),
        magic_rc=_env_or_pdk("SKY130_MAGIC_RC", pdk, "libs.tech/magic/sky130A.magicrc"),
        netgen_setup=_env_or_pdk("SKY130_NETGEN_SETUP", pdk, "libs.tech/netgen/sky130A_setup.tcl"),
        spice_lib=_env_or_pdk("SKY130_SPICE_LIB", pdk, "libs.tech/ngspice/sky130.lib.spice"),
        klayout_drc=_env_or_pdk("SKY130_KLAYOUT_DRC", pdk, "libs.tech/klayout/drc/sky130A_mr.drc"),
        magic_bin=os.environ.get("MAGIC_BIN", "").strip() or shutil.which("magic") or "magic",
        netgen_bin=os.environ.get("NETGEN_BIN", "").strip() or shutil.which("netgen") or "netgen",
        ngspice_bin=os.environ.get("NGSPICE_BIN", "").strip() or shutil.which("ngspice") or "ngspice",
        klayout_bin=kl_bin,
    )
