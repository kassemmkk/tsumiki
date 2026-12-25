---
name: tsumiki-vscode-extension-and-nc-apps-locations
description: Where the TSUMIKI Workbench VS Code extension source and the nc-apps image build repo live (both outside this repo)
metadata:
  node_type: memory
  type: reference
  originSessionId: 118f2054-231a-4538-85c0-b17d2ae66983
  modified: 2026-12-24T23:32:35.168Z
---

- **TSUMIKI Workbench extension source:** `~/Downloads/tsumiki-vscode` (`~/Downloads` is a symlink to `/Users/mox/downloads`, so `find`/Spotlight from `~` miss it). TypeScript in `src/`, `npm run check && npm test && npm run package`. Not a git repo; `tsumiki-workbench-source*.zip` beside it are older snapshots. Installed copies are in `~/.vscode-oss/extensions/local.tsumiki-workbench-*` (VSCodium).
- **nc-apps image build repo:** `/Users/mox/platform/apps/nc-apps` (git). `apps/apps.yaml` lists the apps, `apps/Dockerfile.<app>` builds one component image each (`ghcr.io/nativechips/nc-apps-<app>`), all merged into `nc-apps:latest` under `/nc/apps/<app>`. VS Code extensions are baked in from `apps/vscode/extensions/*.vsix` and `apps/vscode/settings.json`. The host launcher is `~/.local/bin/ncc` (renamed from `nc` on 2026-12-24).
- In this repo, `scripts/nc_tsumiki.sh` runs TSUMIKI commands in `nc-apps`; `tsumiki-code` starts the image's openvscode-server with the extension.
- **Host kit (added 2026-12-24):** `apps/tsumiki/host/` in the nc-apps repo (`install.sh`, `tsumiki-code`, `tsumiki-model`, `merge_lora.py`) is copied into the image at `/nc/apps/tsumiki/host`. Install on a host with `docker run --rm --entrypoint cat IMAGE /nc/apps/tsumiki/host/install.sh | TSUMIKI_NC_IMAGE=IMAGE bash`; it writes `~/.local/bin/tsumiki-code` and `tsumiki-model` and the kit into `~/.local/share/tsumiki/kit`. Rebuild with `./scripts/build-image openvscode-server tsumiki vscode` then `./scripts/build-image --assemble` (local only; pushing is `scripts/push-images`, ask first).
- The user's MLX models are in `/Volumes/xwz/experiments-llm/models` (`TSUMIKI_MODELS_DIR`).
- **Pushing images from this Mac is slow:** measured upload 0.32 MB/s on 2026-12-24 (download 8 MB/s). A full `nc-apps` push is about 17 GB compressed, roughly 15 hours; all per-tool images about a day more. Measure the uplink before starting a push, push `nc-apps` before `--tools`, and run it detached (`nohup caffeinate -i`, log in `~/Library/Logs/nc-apps-push.log`). On 2026-12-24 the registry's `nc-apps:latest` was still the 10 Dec build until that push finishes.

Related: [[mac-mlx-inference-only]]
