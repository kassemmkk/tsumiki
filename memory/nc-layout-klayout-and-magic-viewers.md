---
name: nc-layout-klayout-and-magic-viewers
description: "Where the KLayout Viewer and Magic Viewer VS Code extensions live, how they are built and tested, and what the user asked of layout viewing"
metadata:
  type: project
---

Layout viewing is two separate VS Code extensions, `nativechips.klayout-view` (GDS/OASIS) and `nativechips.magic-view` (`.mag`), in `/Users/mox/downloads/work/nc-layout` (created by Claude 2026-12-24, not a git repo). Claude installed both at 0.1.0; by 2026-12-25 01:41 someone else (not Claude, and the "Xschem Monte Carlo and back annotation" session says not it) had built and installed magic-view 0.1.1 (a `reloadTech` request in `common/session.js`, edits in `common/glue.js`, `magic/backend.js`, `scripts/dev.mjs`) and repacked klayout-view 0.1.0. So this tree is edited concurrently too: check `ls -lT release/`, both `package.json` versions and `codium --list-extensions --show-versions` before building, and bump from what is there.

**Why:** the user asked (2026-12-24) for "the layout editor to be very nice like KLayout using KLayout web interface in a VS Code extension … maybe create a VS Code extension for KLayout and another one for Magic … select the technology from a library list, layer names must match the technology", after saying to stop using the TSUMIKI Workbench ([[no-tsumiki-workbench-extension]]).

**How to apply:** layout features go into these two, not into the Workbench. They are viewers so far (no editing, no DRC); "editor" was the user's word, so editing is the open gap.

Facts:
- `common/` (shared: `ncc.js` launcher + technology list, `session.js`, `glue.js` custom-editor glue, `view.js`/`view.css` the panel), `klayout/` (`server.py` runs in the image: real `klayout.lay.LayoutView` off-screen, PNG per view box, layer table from the PDK `.lyp`; `backend.js` one container per folder+technology through `ncc -i -p`), `magic/` (`magtech.py` dumps the Magic tech file's types/styles/scale and PDK cells from the image; `mag.js` parser; drawn client-side).
- Build: `node scripts/pack.mjs` → `release/<name>-<version>.vsix`. Try in a browser with the real back ends: `node scripts/dev.mjs klayout|magic <file> --port 5310 --root <folder>`.
- Technology = `NC_PDK` key (sky130A, sky130B, gf180mcuD, gf180mcuC, ihp-sg13g2, asap7, ics55, gf22fdx); tested with sky130A, sky130B (Magic), gf180mcuD, ihp-sg13g2. GF180's `.lyp` has no layer names, so names come from the Magic tech `cifoutput` section.
- TSUMIKI Workbench and `allegromorphic.gds-preview` also claim `.gds`/`.mag`; the viewers ask once to become the default (`workbench.editorAssociations`), command "Make This the Default Editor…".
- The PDK is never copied to the host ([[spiceschem-is-the-schematic-and-simulation-tool]]).
