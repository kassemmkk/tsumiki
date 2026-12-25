---
name: simkit-lives-in-nc-apps
description: SimKit (xschem analog cockpit) and its example now live in the nc-apps repo; SpiceSchem has a PDK-container mode
metadata:
  type: project
---

On 2026-12-24 the user asked for the integrated analog environment work to be "transferred into the apps nc apps repository and structured to work there". Since then the home of each piece is:

- **SimKit** (xschem panel + `simkit` command): `/Users/mox/platform/apps/nc-apps/apps/install/simkit/`, built by `apps/Dockerfile.simkit`, entry `simkit` in `apps/apps.yaml`, loaded for every xschem window by `apps/install/xschem/xschemrc.append` (`NC_SIMKIT=0` turns it off). Edit it there; the copy in the tsumiki repo (`xschem/simkit`) is the older origin.
- **Example**: `examples/tools/simkit/inverter-sky130` in nc-apps (`ncc examples run simkit/inverter-sky130`).
- **Extensions shipped in the image**: `apps/vscode/extensions/nativechips.spiceschem-<ver>.vsix` and `local.tsumiki-workbench-<ver>.vsix`; replace the file and rebuild `openvscode-server` and `vscode`.
- **SpiceSchem 0.8.1+**: "Open PDK Examples" can start one long-running container of a PDK's image through `ncc` and open the examples in place, read-only (`spiceschem-pdk://<tech>/<path in image>`); "Stop the PDK Container" ends it. This is how the PDK gets "mounted" when the user asks, with nothing copied. See [[spiceschem-is-the-schematic-and-simulation-tool]].

**Why:** the user wants one place (nc-apps) that builds and ships all of it.
**How to apply:** make SimKit and example changes in nc-apps, bump `revision` of `simkit` in `apps/apps.yaml`, rebuild with `./scripts/build-image simkit` then `--assemble`; never push images without asking ([[mac-mlx-inference-only]] still applies to models).
