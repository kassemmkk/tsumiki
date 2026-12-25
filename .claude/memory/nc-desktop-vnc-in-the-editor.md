---
name: nc-desktop-vnc-in-the-editor
description: "How the user views nc-apps GUI tools from VSCodium — `ncc desktop vnc` plus the Remote VNC extension; the nc-apps launcher is `ncc` (renamed from `nc` on 2026-12-24)"
metadata:
  node_type: memory
  type: reference
  originSessionId: ed346fc1-c12e-4a0c-98c8-463450629038
  modified: 2026-12-25T00:09:20.380Z
---

- GUI apps from the nc-apps image (KLayout, Magic, xschem, XFCE) are viewed with `ncc desktop vnc`: VNC on `127.0.0.1:5901` (no password), the same desktop as a noVNC page on `http://localhost:6080/vnc.html`. `ncc desktop stop` ends it. The directory it is run from is `/nc/designs` in the desktop.
- In VSCodium the viewer is the **Remote VNC** extension (`OlehPlotnikov.remote-vnc`, from Open VSX, installed 2026-12-24 after reading its code). Command: "Remote VNC: Connect to Saved Server…" → "ncc desktop"; leave the password prompt empty. The saved connection is in this repo's `.vscode/settings.json`.
- The nc-apps launcher command is `ncc` (`~/.local/bin/ncc`). The user renamed it from `nc` on 2026-12-24 ("command changed into ncc"); `nc` is netcat. Write `ncc desktop`, `ncc -i TOOL`, and so on in commands, docs and comments. Older notes and files that say `nc TOOL` mean `ncc`.
- TSUMIKI Workbench 0.6.0 (built 2026-12-24, source in `~/Downloads/tsumiki-vscode`) has the same thing built in: "TSUMIKI: Open App Screen" (viewer in the integrated browser), "Open in KLayout, Magic or xschem" and "Run App on Screen…" (started in the `ncc desktop` container with `docker exec`, found by the port in `tsumiki.screen.url`), and "Run Tool in Background…" (ngspice, Xyce or any command as a VS Code task; through `ncc -i` on the Mac).
- Measured 2026-12-24: only one viewer may be attached with `resize=remote`; each viewer sets the desktop to its own size. In desktop VSCodium 1.143 the integrated browser follows resizes exactly. In VS Code served to a web browser (openvscode-server, `tsumiki-code`), Chrome 160 blocks the Simple Browser from loading loopback pages (`ERR_BLOCKED_BY_LOCAL_NETWORK_ACCESS_CHECKS`), so there the viewer has to be a separate browser tab.
- The user asked (2026-12-24) for: the extension to support VNC, to run any tool in the background "like spice or Xyce", import/export with xschem and Magic, and per-technology support for the three open PDKs (SKY130, GF180MCU, IHP SG13G2) with a reloadable layer table. The last two are not built; Claude proposed one extension with layer files loaded from each PDK's KLayout `.lyp`, pending the user's answer. Later the same day the user said simulation and annotation belong in SpiceSchem instead: see [[spiceschem-is-the-schematic-and-simulation-tool]].

**Why (user, 2026-12-24):** asked to "run the vnc viewer … in the integrated browser"; Claude started building an X/VNC screen into `tsumiki-code` instead, and the user corrected: "you should be able to run nc desktop vnc and use a vnc extension to access it."

**How to apply:** when asked to run or show GUI tools, use the existing `ncc desktop` modes and this extension first. Claude's reading: build new launcher or extension features only when asked for them.

Related: [[tsumiki-vscode-extension-and-nc-apps-locations]]
