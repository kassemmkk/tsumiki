#!/usr/bin/env bash
# Run TSUMIKI with the tools of the nc-apps image, through `ncc`.
#
#   scripts/nc_tsumiki.sh [--builtin] COMMAND [ARGS...]
#
# Magic, Netgen, ngspice, KLayout, bubblewrap and the Python that runs TSUMIKI all come from
# the nc-apps image. Nothing is taken from this machine's PATH, and this repository has no
# tool settings of its own: `ncc`, nc-apps' launcher, names the image, mounts the SKY130 PDK
# and gives the tsumiki-* commands what the sandbox needs ("runs" in nc-apps'
# scripts/nc-run.json). This script is a short way to type `ncc -i COMMAND`; the same
# commands work with ncc directly, from anywhere inside this checkout:
#   ncc -i tsumiki-example --example ota_5t_diff --out-dir runs/ota_5t
#
# COMMAND is one of the TSUMIKI commands, or any program in the image:
#   tsumiki-example    examples/run_example.py   (compile + DRC + LVS + RC-PEX of a shipped example)
#   tsumiki-grade      verifier/grade_one.py
#   tsumiki-eval       eval/eval_vllm.py         (needs a model endpoint, see below)
#   tsumiki-eval-hier  eval/eval_hier_vllm.py
#   tsumiki-baseline   eval/eval_non_llm.py
#   tsumiki-compare    eval/compare_models.py    (several models from models.toml, side by side)
#   tsumiki-models     eval/models.py            (list models.toml; --ping checks each answers)
#   tsumiki-gui        gui.server, published on http://127.0.0.1:${TSUMIKI_GUI_PORT:-7860}
#   tsumiki-run CMD    any program in TSUMIKI's environment: its Python, this checkout
#                      importable, the sandbox working
#                      (tsumiki-run python3 -m unittest discover tests)
#   tsumiki-code [DIR] VS Code in a web browser, served by the image's openvscode-server on
#                      http://127.0.0.1:${TSUMIKI_CODE_PORT:-3000}, with the TSUMIKI Workbench
#                      extension. Opens DIR (default: the current directory). Compile, DRC,
#                      LVS and RC-PEX all run inside this one container; see "Web VS Code" below.
#   tsumiki-code stop  stop that server, from any terminal
#   bash, magic, ngspice, python3, ...  anything else is `ncc -i` as in any repository
#
# The TSUMIKI code comes from THIS checkout: ncc mounts it at its host path, so paths are
# the same inside and outside the container and your edits apply without rebuilding the
# image. The Python that runs it is the image's TSUMIKI venv (/nc/apps/tsumiki), which has
# the pinned dependencies (gdsfactory<9, gdstk, ...).
# --builtin runs the copy baked into the image instead (/nc/apps/tsumiki/src).
#
# Running the Python files directly on this machine (python3 eval/eval_vllm.py ...) is
# refused: the verifier takes its tools from the image only. TSUMIKI_HOST_TOOLS=1 lifts
# that, for a Linux machine that has the tools and the PDK installed.
#
# Settings (environment variables):
#   NC_APPS_IMAGE       the nc-apps image, instead of the one nc-apps' apps/apps.yaml names
#   NC_PDK_TAG          the build of the sky130 PDK image. Default: the commit TSUMIKI pins
#                       (0fe599b2...). The newer :latest PDK gives an rpm.1 DRC error on the
#                       Miller OTA example.
#   NC_REPO             the nc-apps checkout, when `ncc` is not on PATH
#   TSUMIKI_GUI_PORT    host port for tsumiki-gui               (default 7860)
#   *_API_KEY, TSUMIKI_*  passed into the container if they are set
#   TSUMIKI_PDK_IMAGE, TSUMIKI_DOCKER_ARGS  for tsumiki-code only
#
# Models are named in models.toml at the repo root (see models.example.toml), e.g.
#   scripts/nc_tsumiki.sh tsumiki-eval --model tsumiki-9b --tasks-json benchmarks/easy_108.json --out-dir runs/e
# A server on this machine (scripts/serve_tsumiki_mlx.sh) is http://host.docker.internal:PORT
# from the container; the eval scripts rewrite 127.0.0.1 in models.toml to that.
#
# Web VS Code (tsumiki-code):
#   The editor, the extension and every tool run in the nc-apps container; the browser is
#   only the screen. A .vsix is installed at each start if there is one: TSUMIKI_VSIX, or
#   the newest tsumiki-workbench-*.vsix next to this script, or the newest one in
#   ~/Downloads/tsumiki-vscode. With none, the extension the image ships is used. It uses
#   the image's TSUMIKI Python (/nc/apps/tsumiki) and the tools on the image's PATH.
#   It is one long-running container with ports of its own, so this script starts it with
#   `docker run` itself, on the image `ncc image` names and the same sky130 build.
#   (The image carries this launcher on its own, with no checkout: the `tsumiki-code` command
#   that /nc/apps/tsumiki/host/install.sh installs.)
#   Stop it with Ctrl-C, or from another terminal with `tsumiki-code stop` (use the same
#   TSUMIKI_CODE_PORT if you changed it). A model server this command started stops with it.
#   The model is a separate service with an OpenAI-style API: the MLX server on this machine
#   (scripts/serve_tsumiki_mlx.sh, port ${TSUMIKI_MLX_PORT:-8000}), which the container reaches
#   as host.docker.internal. If nothing answers there, this command starts that server
#   (TSUMIKI_MODEL_VARIANT picks the model, default the serve script's own) and stops it
#   again on exit; a server that was already running is left alone. TSUMIKI_NO_MODEL=1
#   starts no server. TSUMIKI_MODEL_URL uses a server somewhere else instead.
#   The workbench's "Local TSUMIKI-9B / 27B" entries then use that address. They ask for the
#   model by the name the server lists at /v1/models (TSUMIKI_MODEL_NAME overrides); a name
#   with "27b" in it goes to the 27B entry, any other to the 9B entry.
#   TSUMIKI_CODE_PORT sets the port, TSUMIKI_NO_BROWSER=1 only prints the address.
#   The app screen: the container also runs an X display, and KLayout, Magic, xschem and the
#   other GUI programs of the image draw on it. A VNC viewer page (noVNC) shows that display.
#   In the editor, "TSUMIKI: Open App Screen" opens the page in a tab of the web browser,
#   "TSUMIKI: Run App on Screen..." starts a program, and right-clicking a .gds, .oas, .mag or
#   .sch file gives "Open in KLayout, Magic or xschem". A program started in the editor's
#   terminal (`klayout`, `magic -d XR`, `xschem`) appears there too. The page is on
#   127.0.0.1:${TSUMIKI_SCREEN_PORT} (default TSUMIKI_CODE_PORT + 3081, so 6081), behind a
#   password that is made at each start and is part of the address this command prints.
#   TSUMIKI_SCREEN_SIZE is the size before a viewer connects (default 1600x900); the viewer
#   then sets it to its own size. TSUMIKI_NO_SCREEN=1 starts no display.
#   Editor state lives in the container and is gone when it stops; files in DIR stay.
#
# Examples:
#   scripts/nc_tsumiki.sh tsumiki-example --example ota_2stage_miller --out-dir runs/ota_miller
#   scripts/nc_tsumiki.sh tsumiki-example --example ota_5t_diff --out-dir runs/ota_5t
#   scripts/nc_tsumiki.sh tsumiki-run python3 -m unittest discover tests
#   scripts/nc_tsumiki.sh tsumiki-code
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

die() { echo "nc_tsumiki: $*" >&2; exit 2; }

builtin=0
if [[ "${1:-}" == "--builtin" ]]; then builtin=1; shift; fi
case "${1:-}" in
  ""|-h|--help) sed -n '2,/^set -euo/p' "${BASH_SOURCE[0]}" | sed '$d; s/^# \{0,1\}//'; exit 0 ;;
esac

# ncc is the one way to the image. On PATH after nc-apps' install.sh; NC_REPO names a checkout.
if [[ -n "${NC_REPO:-}" ]]; then
  [[ -x "$NC_REPO/bin/ncc" ]] || die "NC_REPO=$NC_REPO has no bin/ncc"
  NCC=("$NC_REPO/bin/ncc")
elif command -v ncc >/dev/null; then
  NCC=(ncc)
else
  die "ncc not found. TSUMIKI takes its tools from the nc-apps image: run ./install.sh in the nc-apps checkout, or set NC_REPO to it"
fi
# The name this script used for the image before ncc named it.
[[ -n "${TSUMIKI_NC_IMAGE:-}" && -z "${NC_APPS_IMAGE:-}" ]] && export NC_APPS_IMAGE="$TSUMIKI_NC_IMAGE"

# Work in the current directory if it is inside the checkout, else at its root.
case "$PWD/" in
  "$REPO_ROOT"/*) WORKDIR="$PWD" ;;
  *)              WORKDIR="$REPO_ROOT" ;;
esac

cmd="$1"; shift

if [[ "$cmd" != "tsumiki-code" ]]; then
  for old in TSUMIKI_PDK_IMAGE TSUMIKI_DOCKER_ARGS; do
    [[ -z "${!old:-}" ]] || die "$old applies to tsumiki-code only; ncc runs $cmd (NC_PDK_TAG picks the PDK build, NC_APPS_IMAGE the image)"
  done
  cd "$WORKDIR"
  # ncc finds the checkout from the directory; --builtin asks for the image's copy.
  [[ $builtin == 1 ]] && export TSUMIKI_SRC=builtin
  case "$cmd" in
    tsumiki-gui)
      GUI_PORT="${TSUMIKI_GUI_PORT:-7860}"
      echo "nc_tsumiki: GUI on http://127.0.0.1:${GUI_PORT}" >&2
      exec "${NCC[@]}" -p "127.0.0.1:${GUI_PORT}:7860" -i "$cmd" "$@" ;;
    *)
      exec "${NCC[@]}" -i "$cmd" "$@" ;;
  esac
fi

# ---- tsumiki-code: one long-running container with ports of its own ----
command -v docker >/dev/null || die "docker not found"
docker info >/dev/null 2>&1 || die "Docker is not running"
IMAGE="$("${NCC[@]}" image)" || die "ncc could not name the nc-apps image"
PDK_IMAGE="${TSUMIKI_PDK_IMAGE:-ghcr.io/nativechips/nc-apps-pdk-sky130:${NC_PDK_TAG:-0fe599b2afb6708d281543108caf8310912f54af}}"
CODE_PORT="${TSUMIKI_CODE_PORT:-3000}"
MODEL_URL="${TSUMIKI_MODEL_URL:-http://host.docker.internal:${TSUMIKI_MLX_PORT:-8000}/v1}"
OVS=/nc/apps/openvscode-server
for img in "$IMAGE" "$PDK_IMAGE"; do
  docker image inspect "$img" >/dev/null 2>&1 || die "image $img is not present locally (docker pull it, or set NC_APPS_IMAGE / TSUMIKI_PDK_IMAGE)"
done

publish=()
mounts=()
model_pid=""
code_name="tsumiki-code-${CODE_PORT}"
code_running() { [[ -n "$(docker ps -q --filter "name=^${code_name}$")" ]]; }
if [[ "${1:-}" == "stop" ]]; then
  code_running || { echo "nc_tsumiki: no VS Code server is running on port ${CODE_PORT}" >&2; exit 0; }
  docker stop -t 5 "$code_name" >/dev/null
  echo "nc_tsumiki: stopped the VS Code server on port ${CODE_PORT}" >&2
  exit 0
fi
code_running && die "a VS Code server is already running on port ${CODE_PORT}; stop it with: scripts/nc_tsumiki.sh tsumiki-code stop"
# The folder to open, mounted at its host path so paths are the same on both sides.
open_dir="$WORKDIR"
if [[ $# -gt 0 ]]; then
  [[ -d "$1" ]] || die "not a directory: $1"
  open_dir="$(cd "$1" && pwd)"; shift
  case "$open_dir/" in "$REPO_ROOT"/*) ;; *) mounts+=(-v "$open_dir:$open_dir") ;; esac
fi
# `|| true`: no match is not an error here; the check below reports it.
vsix="${TSUMIKI_VSIX:-$(ls -t "$SCRIPT_DIR"/tsumiki-workbench-*.vsix 2>/dev/null | head -1 || true)}"
vsix="${vsix:-$(ls -t "$HOME"/Downloads/tsumiki-vscode/tsumiki-workbench-*.vsix 2>/dev/null | head -1 || true)}"
[[ -z "$vsix" || -f "$vsix" ]] || die "TSUMIKI_VSIX is not a file: $vsix"
token="$(od -An -N16 -tx1 /dev/urandom | tr -d ' \n')"
url="http://127.0.0.1:${CODE_PORT}/?tkn=${token}&folder=${open_dir}"
publish=(-p "127.0.0.1:${CODE_PORT}:3000")
# Ctrl-C has to reach the server itself: it runs under a wrapper script, and as process 1 that
# wrapper would ignore the signal. --init puts a small init first, which passes it to both.
mounts+=(--init -e TINI_KILL_PROCESS_GROUP=1 --name "$code_name")
[[ -n "$vsix" ]] && mounts+=(-v "$vsix:/tmp/tsumiki-workbench.vsix:ro")
mounts+=(-e "TSUMIKI_CODE_TOKEN=$token" -e "TSUMIKI_9B_BASE_URL=$MODEL_URL" -e "TSUMIKI_27B_BASE_URL=$MODEL_URL")
# The app screen: an X display in the container and the noVNC page that shows it. The page
# is on a loopback port, and any web page in a browser on this machine can reach those, so
# the display has a password. It goes in the address after "#", which a browser keeps to itself.
screen_url=""
if [[ -z "${TSUMIKI_NO_SCREEN:-}" ]]; then
  SCREEN_PORT="${TSUMIKI_SCREEN_PORT:-$((CODE_PORT + 3081))}"
  # VNC reads 8 characters of a password. `|| true`: head closing the pipe is not an error.
  screen_pw="$(LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 8 || true)"
  [[ ${#screen_pw} -eq 8 ]] || die "could not make a password for the app screen"
  screen_url="http://127.0.0.1:${SCREEN_PORT}/vnc.html#autoconnect=1&reconnect=1&resize=remote&password=${screen_pw}"
  publish+=(-p "127.0.0.1:${SCREEN_PORT}:6080")
  mounts+=(-e "TSUMIKI_SCREEN_PASSWORD=$screen_pw" -e "TSUMIKI_SCREEN_URL=$screen_url" -e "TSUMIKI_SCREEN_DISPLAY=:1"
           -e "TSUMIKI_SCREEN_SIZE=${TSUMIKI_SCREEN_SIZE:-1600x900}")
fi
# The model service. From this side the container's host name is this machine.
local_url="${MODEL_URL/host.docker.internal/127.0.0.1}"
if [[ -z "${TSUMIKI_MODEL_URL:-}" && -z "${TSUMIKI_NO_MODEL:-}" ]] && ! curl -fsS -m 3 -o /dev/null "$local_url/models" 2>/dev/null; then
  model_log="${TMPDIR:-/tmp}/tsumiki_mlx_server.log"
  echo "nc_tsumiki: no model server on $local_url; starting scripts/serve_tsumiki_mlx.sh ${TSUMIKI_MODEL_VARIANT:-} (log: $model_log)" >&2
  "$SCRIPT_DIR/serve_tsumiki_mlx.sh" ${TSUMIKI_MODEL_VARIANT:+"$TSUMIKI_MODEL_VARIANT"} >"$model_log" 2>&1 &
  model_pid=$!
  trap 'kill "$model_pid" 2>/dev/null || true' EXIT
  for _ in $(seq 360); do
    curl -fsS -m 3 -o /dev/null "$local_url/models" 2>/dev/null && break
    kill -0 "$model_pid" 2>/dev/null || die "the model server did not start: $(tail -1 "$model_log")"
    sleep 0.5
  done
fi
# The name the model server knows its model by.
model_name="${TSUMIKI_MODEL_NAME:-$(curl -fsS -m 3 "$local_url/models" 2>/dev/null |
  python3 -I -c 'import json,sys; d=json.load(sys.stdin)["data"]; print(d[0]["id"] if len(d)==1 else "")' 2>/dev/null || true)}"
if [[ -n "$model_name" ]]; then
  shopt -s nocasematch
  if [[ "$model_name" == *27b* ]]; then mounts+=(-e "TSUMIKI_27B_MODEL=$model_name"); else mounts+=(-e "TSUMIKI_9B_MODEL=$model_name"); fi
  shopt -u nocasematch
fi
# Machine settings: the backend is the image's own TSUMIKI environment, started with the extension.
inner=(bash -c '
  set -e
  ovs="$1"; folder="$2"
  if [ -f /tmp/tsumiki-workbench.vsix ]; then
    "$ovs/bin/openvscode-server" --install-extension /tmp/tsumiki-workbench.vsix --force --extensions-dir "$ovs/extensions-3p" >/dev/null
  fi
  ls -d "$ovs"/extensions-3p/*.tsumiki-workbench-* >/dev/null 2>&1 || {
    echo "nc_tsumiki: this image has no TSUMIKI Workbench extension and no .vsix was found: put one next to this script, or set TSUMIKI_VSIX" >&2; exit 3; }
  # The app screen. TigerVNC is the X server and the VNC server; xfwm4 gives windows their
  # frames; websockify serves the noVNC page and carries VNC to it. Only that page is
  # published, so VNC itself listens on the container loopback only.
  if [ -n "${TSUMIKI_SCREEN_URL:-}" ]; then
    s=/tmp/tsumiki-screen; d="$TSUMIKI_SCREEN_DISPLAY"; mkdir -p "$s"
    (umask 077; printf "%s\n" "$TSUMIKI_SCREEN_PASSWORD" | vncpasswd -f > "$s/passwd")
    Xtigervnc "$d" -geometry "$TSUMIKI_SCREEN_SIZE" -depth 24 -rfbport 5901 -localhost=1 \
      -SecurityTypes VncAuth -PasswordFile "$s/passwd" -AlwaysShared=1 -AcceptSetDesktopSize=1 \
      -nolisten tcp >"$s/x.log" 2>&1 &
    for _ in $(seq 40); do DISPLAY="$d" xset -q >/dev/null 2>&1 && break; sleep 0.25; done
    if DISPLAY="$d" xset -q >/dev/null 2>&1; then
      ( export DISPLAY="$d"
        xsetroot -solid "#1e1e1e" || true
        eval "$(dbus-launch --sh-syntax 2>/dev/null)" || true
        setsid xfwm4 --compositor=off </dev/null >"$s/wm.log" 2>&1 & )
      # websockify is written for the system Python; the PYTHONPATH of the image is for another one.
      PYTHONPATH= setsid /usr/bin/python3 /usr/local/bin/websockify --web=/usr/share/novnc 0.0.0.0:6080 localhost:5901 \
        </dev/null >"$s/web.log" 2>&1 &
    else
      echo "nc_tsumiki: the X display did not start, so there is no app screen: $(tail -1 "$s/x.log")" >&2
      unset TSUMIKI_SCREEN_URL TSUMIKI_SCREEN_DISPLAY
    fi
    unset TSUMIKI_SCREEN_PASSWORD
  fi
  python3 -I - "$ovs/data/Machine/settings.json" <<"PY"
import json, os, sys
path = sys.argv[1]
try:
    with open(path) as f: settings = json.load(f)
except (OSError, ValueError):
    settings = {}
settings.update({"tsumiki.backend.type": "python", "tsumiki.python.environment": "/nc/apps/tsumiki", "tsumiki.backend.autoStart": True})
# Programs started in the editor terminal draw on the app screen. Only terminals get DISPLAY:
# the batch runs of Magic and KLayout behind Verify stay as they were.
display = os.environ.get("TSUMIKI_SCREEN_DISPLAY")
if display:
    settings["terminal.integrated.env.linux"] = {**settings.get("terminal.integrated.env.linux", {}), "DISPLAY": display}
with open(path, "w") as f: json.dump(settings, f, indent=4)
PY
  (umask 077; printf %s "$TSUMIKI_CODE_TOKEN" > /tmp/code-token); unset TSUMIKI_CODE_TOKEN
  exec "$ovs/bin/openvscode-server" --host 0.0.0.0 --port 3000 --connection-token-file /tmp/code-token \
    --accept-server-license-terms --telemetry-level off \
    --server-data-dir "$ovs" --extensions-dir "$ovs/extensions-3p" --default-folder "$folder"
' _ "$OVS" "$open_dir")
echo "nc_tsumiki: VS Code on $url" >&2
echo "nc_tsumiki: model endpoint $MODEL_URL, model ${model_name:-not answering now; the workbench will use its stock names}" >&2
[[ -n "$screen_url" ]] && echo "nc_tsumiki: app screen (KLayout, Magic, xschem) on $screen_url" >&2
echo "nc_tsumiki: stop with Ctrl-C, or: scripts/nc_tsumiki.sh tsumiki-code stop" >&2
if [[ -z "${TSUMIKI_NO_BROWSER:-}" ]]; then
  opener="$(command -v open || command -v xdg-open || true)"
  if [[ -n "$opener" ]]; then
    # Open the page once the server answers. Runs beside docker, which this script becomes.
    ( for _ in $(seq 120); do
        curl -fsS -o /dev/null "http://127.0.0.1:${CODE_PORT}/version" 2>/dev/null && { "$opener" "$url"; exit 0; }
        sleep 0.5
      done ) >/dev/null 2>&1 &
  fi
fi

tty=(); [[ -t 0 && -t 1 ]] && tty=(-t)
pass_env=()
for v in $(compgen -e | grep -E '_API_KEY$|^TSUMIKI_MODELS_FILE$' || true); do [[ -n "${!v:-}" ]] && pass_env+=(-e "$v"); done
# shellcheck disable=SC2206
extra=(${TSUMIKI_DOCKER_ARGS:-})

# Normally this script becomes docker. If it started the model server, it stays to stop it afterwards.
launch=exec; [[ -n "$model_pid" ]] && launch=""
$launch docker run --rm -i ${tty[@]+"${tty[@]}"} \
  --security-opt seccomp=unconfined \
  --security-opt systempaths=unconfined \
  --cap-add SYS_ADMIN \
  --add-host host.docker.internal:host-gateway \
  -u "$(id -u):$(id -g)" \
  -e HOME=/home/user -e USER=user -e IIC_OSIC_TOOLS_QUIET=1 \
  -v "$REPO_ROOT:$REPO_ROOT" -w "$WORKDIR" \
  --mount "type=image,source=$PDK_IMAGE,target=/nc/pdks,readonly" \
  -e PDK_ROOT=/nc/pdks -e PDK=sky130A -e NC_PDK=sky130 \
  ${pass_env[@]+"${pass_env[@]}"} ${publish[@]+"${publish[@]}"} ${mounts[@]+"${mounts[@]}"} ${extra[@]+"${extra[@]}"} \
  "$IMAGE" --skip "${inner[@]}"
