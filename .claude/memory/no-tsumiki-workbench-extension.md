---
name: no-tsumiki-workbench-extension
description: "The user told Claude to stop using the TSUMIKI Workbench VS Code extension; build editor features as separate extensions (SpiceSchem, KLayout, Magic)"
metadata:
  node_type: memory
  type: feedback
  originSessionId: ed346fc1-c12e-4a0c-98c8-463450629038
  modified: 2026-12-25T03:37:43.323Z
---

Do not put features into, build, install or rely on the TSUMIKI Workbench extension (`local.tsumiki-workbench`, source `~/Downloads/tsumiki-vscode`).

**Why (user, 2026-12-24, 19:35):** "i actually want you to stop using the whole thing about tsumiki extension". Said right after asking for SpiceSchem annotation features; minutes later they asked for the layout viewer as "a vs code extension for klayout and another one for magic".

**How to apply:** schematic and simulation work goes in SpiceSchem ([[spiceschem-is-the-schematic-and-simulation-tool]]); layout viewing goes in its own extensions, one for KLayout and one for Magic, with the technology picked from a list and layer names matching the technology. Claude's interpretation: this is about where Claude builds things; the user did not ask to uninstall the Workbench (another session, "Tsumiki updated extensions and examples", maintains it), so leave the installed copy alone unless asked.

Related: [[tsumiki-vscode-extension-and-nc-apps-locations]]
