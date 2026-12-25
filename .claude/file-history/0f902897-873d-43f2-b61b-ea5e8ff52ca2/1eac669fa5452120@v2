# Run the README example (2-stage Miller OTA) using nc-apps tools

## Context
The README's Quickstart example is `python examples/run_example.py --example ota_2stage_miller`
(compile → GDS → Magic DRC → Netgen LVS → R+C extraction → ngspice). It needs Linux, bwrap,
Magic/Netgen/ngspice and the SKY130A PDK. Install none of these on the Mac. Use the nc-apps Docker image instead.

What I found:
- The local image `nc-apps:latest` (5e4a9aaf, built 2026-12-19) already contains TSUMIKI at
  `/nc/apps/tsumiki`, pinned to commit **208901a**, which is this repo's HEAD. It also has the
  wrappers `tsumiki-example`, `tsumiki-grade` and the others, plus magic, netgen, ngspice and bwrap.
  See `/Users/mox/platform/apps/nc-apps/apps/Dockerfile.tsumiki`.
- `nc` (`~/.local/bin/nc` → `/Users/mox/platform/apps/nc-apps/scripts/nc-run`) defaults to
  `ghcr.io/nativechips/nc-apps:latest` (1cffc82, older, **no tsumiki**). Override it with
  `NC_APPS_IMAGE=nc-apps:latest`.
- The sky130 PDK image is mounted at `/nc/pdks` with `PDK_ROOT=/nc/pdks`, `PDK=sky130A`. The
  `tsumiki-env` wrapper sets `SKY130_KLAYOUT_PYMACROS` automatically.
- Caveat: the TSUMIKI sandbox fails closed unless the container gets
  `--security-opt seccomp=unconfined --security-opt systempaths=unconfined --cap-add SYS_ADMIN`.
  `nc-run` has no way to add these flags for each tool. A plain `nc -i` run will probably stop at the
  exec stage with a SandboxUnavailable/bwrap error.

## Steps
1. **Try the nc way first.** It is quick and confirms the image and PDK wiring. Run from the repo root,
   which nc mounts at `/work`:
   ```bash
   NC_APPS_IMAGE=nc-apps:latest nc -i tsumiki-example --example ota_2stage_miller \
       --out-dir /work/runs/example_ota_2stage_miller
   ```
   (`--out-dir` is required: the default path is inside the read-only prefix.)
2. **If bwrap fails closed** (expected), rerun with plain `docker run`. Keep the same nc-apps image,
   the same sky130 PDK mount and the same env that nc-run sets (copied from the argv in
   `.nc_runs/*/meta.json`), and add the 3 security flags:
   ```bash
   docker run --rm -i \
     --security-opt seccomp=unconfined --security-opt systempaths=unconfined --cap-add SYS_ADMIN \
     -u 501:20 -e HOME=/home/user -v "$PWD":/work -w /work \
     --mount type=image,source=ghcr.io/nativechips/nc-apps-pdk-sky130:latest,target=/nc/pdks,readonly \
     -e PDK_ROOT=/nc/pdks -e PDK=sky130A \
     nc-apps:latest --skip tsumiki-example --example ota_2stage_miller \
     --out-dir /work/runs/example_ota_2stage_miller
   ```
   If the unprivileged user still can't mount /proc, retry once as root (drop `-u`).
3. If a second check is wanted, also run `--example ota_5t_diff` (to `runs/example_ota_5t_diff`).

## Verification
- The summary printed by `run_example.py` should show Exec/GDS, Magic DRC (count=0), Netgen LVS,
  Structure, Constraints, Area, RC-PEX ngspice metrics and `FULL PASS : True`.
- Outputs (GDS, DRC/LVS logs, PEX netlist, ngspice results) are in
  `runs/example_ota_2stage_miller/`, which is untracked. Nothing in the repo is modified.
- Report back to you: the pass/fail of each stage, the PEX metrics, and which launch path worked (nc vs.
  docker with the security flags).
