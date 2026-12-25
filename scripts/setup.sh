#!/usr/bin/env bash
# Set up model benchmarking on this machine, one step at a time.
#
#   scripts/setup.sh                  what is ready, what is missing, and the next command
#   scripts/setup.sh check --ping     the same, and send every model a one-word request
#   scripts/setup.sh models           name every built MLX model in models.toml
#   scripts/setup.sh add NAME ...     name one more model: any endpoint, local or hosted
#   scripts/setup.sh start [VARIANT]  start the MLX model server in the background
#   scripts/setup.sh stop             stop the server this script started
#   scripts/setup.sh try [NAME ...]   a first small comparison (default: every model that answers)
#
# add NAME, with a preset that fills in the address, the API style and the key variable:
#   scripts/setup.sh add claude  --preset anthropic  --model claude-opus-5-5
#   scripts/setup.sh add gpt     --preset openai     --model MODEL-ID
#   scripts/setup.sh add router  --preset openrouter --model VENDOR/MODEL-ID
#   scripts/setup.sh add llama   --preset ollama     --model MODEL-TAG
#   scripts/setup.sh add studio  --preset lmstudio   --model MODEL-ID
# or with every field given:
#   scripts/setup.sh add NAME --url URL --model ID [--key-env NAME_API_KEY] [--api anthropic]
#        [--local] [--concurrency N] [--timeout SECONDS] [--drop FIELD,FIELD] [--param KEY=VALUE]
#   --url      the API root, with or without /v1. The request goes to URL/v1/chat/completions,
#              or to URL/v1/messages with --api anthropic.
#   --key-env  the NAME of the environment variable that holds the key, never the key. It must
#              end in _API_KEY: only those variables are passed into the container.
#   --local    a Qwen-based TSUMIKI model on your own server: sends seeds and allows
#              --thinking-mode. Leave it out for every other model.
#   --drop     request fields this endpoint rejects, for example temperature,top_p
#   --param    an extra request field, for example max_tokens=16000 (repeatable)
#
# try options: --tasks FILE (default benchmarks/easy_108.json), --limit N (2), --rounds N (2),
#   --seeds N (1), --out DIR (default runs/try_DATE_TIME)
#
# Nothing here overwrites an entry that models.toml already has, prints a key, or stops a
# server it did not start.
#
# Settings (environment variables):
#   TSUMIKI_MODELS_FILE  the models file (default: models.toml at the repo root)
#   TSUMIKI_MODELS_DIR   where the built MLX models are (default: the serve script's)
#   TSUMIKI_MLX_PORT     the MLX server's port (default 8000)
#   NC_REPO              the nc-apps checkout, when `ncc` is not on PATH
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$SCRIPT_DIR/.." && pwd)"
MODELS_FILE="${TSUMIKI_MODELS_FILE:-$REPO/models.toml}"
MODELS_DIR="${TSUMIKI_MODELS_DIR:-/Volumes/xwz/experiments-llm/models}"
PORT="${TSUMIKI_MLX_PORT:-${TSUMIKI_9B_PORT:-8000}}"
SERVER_URL="http://127.0.0.1:$PORT/v1"
STATE_DIR="$REPO/runs/.setup"
PID_FILE="$STATE_DIR/mlx-server-$PORT.pid"
LOG_FILE="$STATE_DIR/mlx-server-$PORT.log"
VARIANTS="9b 9b-8bit 9b-4bit 27b 27b-8bit 27b-4bit base-9b base-27b"

die() { echo "setup: $*" >&2; exit 2; }
usage() { sed -n '2,/^set -euo/p' "${BASH_SOURCE[0]}" | sed '$d; s/^# \{0,1\}//'; }

# ---- small helpers -------------------------------------------------------------------

NCC=()
find_ncc() {
  if [[ -n "${NC_REPO:-}" && -x "$NC_REPO/bin/ncc" ]]; then NCC=("$NC_REPO/bin/ncc")
  elif command -v ncc >/dev/null 2>&1; then NCC=(ncc)
  else return 1; fi
}
# Run one command in the image, from the checkout, without a display.
in_image() { (cd "$REPO" && NC_RUN_NO_X11=1 "${NCC[@]}" -i "$@"); }

server_answers() { curl -s -m 4 -o /dev/null "$SERVER_URL/models" 2>/dev/null; }
port_pid() { lsof -nP -tiTCP:"$PORT" -sTCP:LISTEN 2>/dev/null | head -1 || true; }

# The folder of a built variant, or nothing. The serve script owns the variant names.
variant_dir() {
  TSUMIKI_MODELS_DIR="$MODELS_DIR" "$SCRIPT_DIR/serve_tsumiki_mlx.sh" "$1" --print-model-dir 2>/dev/null || true
}
# Every built MLX model folder: a config.json and weights, and "mlx" in the folder's name.
built_dirs() {
  local d
  for d in "$MODELS_DIR"/*mlx*/; do
    [[ -f "${d}config.json" ]] || continue
    ls "$d"*.safetensors >/dev/null 2>&1 || continue
    echo "${d%/}"
  done
}

# Reads and writes the models file. Never prints a key.
#   toml list FILE                       NAME<TAB>API<TAB>URL<TAB>MODEL<TAB>LOCAL<TAB>KEYVAR<TAB>KEYSTATE
#   toml entry NAME k=v ...              one [models.NAME] table, as text
toml() {
  python3 - "$@" <<'PY'
import json, os, re, sys

def load(path):
    try:
        import tomllib
        with open(path, "rb") as f:
            return tomllib.load(f).get("models", {})
    except ModuleNotFoundError:  # Python before 3.11: plain `key = "value"` lines only
        out, cur = {}, None
        for line in open(path, encoding="utf-8"):
            m = re.match(r"\s*\[models\.([A-Za-z0-9_-]+)\]", line)
            if m:
                cur = out.setdefault(m.group(1), {})
                continue
            m = re.match(r'\s*([A-Za-z_]+)\s*=\s*(.+?)\s*(#.*)?$', line)
            if m and cur is not None and not line.lstrip().startswith("#"):
                v = m.group(2)
                cur[m.group(1)] = True if v == "true" else False if v == "false" else v.strip('"')
        return out

cmd = sys.argv[1]
if cmd == "list":
    try:
        models = load(sys.argv[2])
    except Exception as e:
        sys.exit(f"cannot read {sys.argv[2]}: {e}")
    for name, t in models.items():
        if not isinstance(t, dict):
            continue
        var = str(t.get("api_key_env", "") or "")
        hdrs = t.get("headers") if isinstance(t.get("headers"), dict) else {}
        if t.get("api_key"):
            state = "inline"
        elif var:
            state = "set" if os.environ.get(var) else "unset"
        elif any(k.lower() in ("authorization", "x-api-key", "api-key") for k in hdrs):
            state = "header"
        else:
            state = "none"
        row = [name, t.get("api", "openai"), t.get("base_url", ""), t.get("model", ""),
               "local" if t.get("local") else "hosted", var or "-", state]
        print("\t".join(str(x) for x in row))
elif cmd == "entry":
    name, fields = sys.argv[2], sys.argv[3:]
    q = lambda s: json.dumps(s, ensure_ascii=False)  # a JSON string is a TOML basic string
    lines, params = [f"[models.{name}]"], []
    for f in fields:
        k, _, v = f.partition("=")
        if k == "param":
            pk, _, pv = v.partition("=")
            try:
                val = json.loads(pv)
            except ValueError:
                val = pv
            if isinstance(val, (dict, list)) or val is None:
                sys.exit(f"--param {pk}: give a number, true/false or text (edit the file for nested values)")
            params.append(f"{pk} = " + ("true" if val is True else "false" if val is False else q(val) if isinstance(val, str) else repr(val)))
        elif k == "drop":
            lines.append("drop = [" + ", ".join(q(x) for x in v.split(",") if x) + "]")
        elif k in ("local",):
            lines.append(f"{k} = true")
        elif k in ("concurrency", "timeout"):
            lines.append(f"{k} = {int(v)}")
        else:
            lines.append(f"{k} = {q(v)}")
    if params:
        lines.append("params = { " + ", ".join(params) + " }")
    print("\n".join(lines))
PY
}

model_names() { [[ -f "$MODELS_FILE" ]] && toml list "$MODELS_FILE" | cut -f1 || true; }

append_entry() {  # NAME TEXT
  if [[ ! -f "$MODELS_FILE" ]]; then
    printf '%s\n' "# TSUMIKI model endpoints: one [models.NAME] table per model. Git-ignored: it may hold keys." \
      "# models.example.toml explains every field. scripts/setup.sh adds entries and checks them." > "$MODELS_FILE"
  fi
  printf '\n%s\n' "$2" >> "$MODELS_FILE"
}

# ---- check ---------------------------------------------------------------------------

missing=0; next=""
ok()   { printf '  ok       %s\n' "$1"; }
note() { printf '  --       %s\n' "$1"; }
miss() { printf '  MISSING  %s\n' "$1"; [[ -z "${2:-}" ]] || printf '           fix: %s\n' "$2"; missing=$((missing + 1)); [[ -n "$next" ]] || next="${2:-}"; }

cmd_check() {
  local ping=0; [[ "${1:-}" == "--ping" ]] && ping=1
  echo "Tools (the nc-apps image, through ncc)"
  local image_ok=0
  if ! command -v docker >/dev/null 2>&1; then miss "docker is not installed" "install Docker Desktop or OrbStack, then start it"
  elif ! docker info >/dev/null 2>&1; then miss "Docker is installed but not running" "start Docker, then run scripts/setup.sh again"
  else ok "Docker is running"; fi
  if ! find_ncc; then
    miss "the ncc launcher is not on PATH" "run ./install.sh in the nc-apps checkout, or set NC_REPO to that checkout"
  else
    ok "ncc launcher: $(command -v "${NCC[0]}" 2>/dev/null || echo "${NCC[0]}")"
    local probe
    if probe="$(in_image tsumiki-run python3 -c '
import os, shutil, sys
import tsumiki
miss = [t for t in ("magic", "netgen", "ngspice", "klayout", "bwrap") if not shutil.which(t)]
pdk = os.path.join(os.environ.get("PDK_ROOT", ""), os.environ.get("PDK", "sky130A"))
if not os.path.isdir(pdk): miss.append("PDK " + pdk)
print("PROBE", "missing: " + ", ".join(miss) if miss else "all tools and the " + os.path.basename(pdk) + " PDK")
sys.exit(1 if miss else 0)' 2>&1)"; then
      ok "image $("${NCC[@]}" image 2>/dev/null || echo '?'): $(sed -n 's/^PROBE //p' <<<"$probe")"; image_ok=1
    else
      miss "the image did not run TSUMIKI: $(tail -1 <<<"$probe")" "ncc -i tsumiki-run python3 -c 'import tsumiki'   # shows the full error"
    fi
  fi

  echo "Local models (MLX, on this Mac)"
  local built; built="$(built_dirs)"
  command -v mlx_lm.server >/dev/null 2>&1 && ok "mlx_lm.server is installed" || note "mlx_lm.server is not installed (only needed for local models): brew install mlx-lm"
  if [[ -n "$built" ]]; then ok "built in $MODELS_DIR: $(sed 's|.*/||' <<<"$built" | paste -sd' ' -)"
  else note "no built MLX model in $MODELS_DIR (only needed for local models): scripts/build_tsumiki_mlx.sh --list"; fi
  local serving=0
  if server_answers; then ok "a model server answers on $SERVER_URL"; serving=1
  else note "no model server on $SERVER_URL"; fi

  echo "Models to benchmark ($MODELS_FILE)"
  local rows="" n=0
  if [[ ! -f "$MODELS_FILE" ]]; then
    if [[ -n "$built" ]]; then miss "no models file yet" "scripts/setup.sh models"
    else miss "no models file yet" "scripts/setup.sh add NAME --preset anthropic --model MODEL-ID   # or any endpoint: scripts/setup.sh --help"; fi
  else
    rows="$(toml list "$MODELS_FILE")" || die "fix $MODELS_FILE first"
    local name api url model kind var state
    while IFS=$'\t' read -r name api url model kind var state; do
      [[ -n "$name" ]] || continue
      n=$((n + 1))
      local where; where="$(printf '%-18s %-9s %s' "$name" "$api" "$model")"
      local loopback=0; [[ "$url" =~ ^https?://(127\.0\.0\.1|localhost)([:/]|$) ]] && loopback=1
      if [[ "$state" == unset ]]; then
        miss "$where: \$$var is not set in this shell" "export $var=...   # in the shell that runs ncc; then scripts/setup.sh check --ping"
      elif [[ "$kind" == local && "$model" == /* && ! -f "$model/config.json" ]]; then
        miss "$where: no such model folder" "scripts/build_tsumiki_mlx.sh --list   # then build the variant, or remove the entry"
      elif [[ $loopback == 1 ]] && ! curl -s -m 4 -o /dev/null "$url" 2>/dev/null; then
        if [[ "$url" == *":$PORT"* ]]; then miss "$where: its server is not running" "scripts/setup.sh start"
        else miss "$where: nothing answers on $url" "start that server, or remove the entry from the models file"; fi
      elif [[ $loopback == 1 ]]; then ok "$where  (on this Mac)"
      elif [[ "$state" == none ]]; then ok "$where  (hosted, no key named)"
      else ok "$where  (hosted)"; fi
    done <<<"$rows"
    [[ $n -gt 0 ]] || miss "the models file names no model" "scripts/setup.sh models   # or: scripts/setup.sh add NAME ..."
    # Built models the file does not name yet.
    local d unnamed=""
    while IFS= read -r d; do
      [[ -n "$d" ]] || continue
      cut -f4 <<<"$rows" | grep -qxF "$d" || unnamed="$unnamed ${d##*/}"
    done <<<"$built"
    [[ -z "$unnamed" ]] || note "built but not named in the file:$unnamed  (scripts/setup.sh models adds them)"
  fi

  if [[ $ping == 1 && $image_ok == 1 && $n -gt 0 ]]; then
    echo "Ping (one-word request to every model)"
    in_image tsumiki-models --ping | sed -n 's/^  /  /p' || { missing=$((missing + 1)); [[ -n "$next" ]] || next="see docs/MODELS.md, Traps, for the usual causes of a failed ping"; }
  fi

  echo
  if [[ $missing -gt 0 ]]; then
    echo "Not ready: $missing thing(s) missing. Next: $next"
    return 1
  fi
  if [[ $ping == 1 ]]; then echo "Ready. A first small comparison: scripts/setup.sh try"
  else echo "Ready. Check that every model answers: scripts/setup.sh check --ping"; fi
}

# ---- models: name every built MLX model ----------------------------------------------

cmd_models() {
  local built; built="$(built_dirs)"
  [[ -n "$built" ]] || die "no built MLX model in $MODELS_DIR. Build one first: scripts/build_tsumiki_mlx.sh --list"
  local rows=""; [[ -f "$MODELS_FILE" ]] && { rows="$(toml list "$MODELS_FILE")" || die "fix $MODELS_FILE first"; }
  local d name added=0
  while IFS= read -r d; do
    name="$(sed 's/-mlx//; s/[^A-Za-z0-9_-]/-/g' <<<"${d##*/}")"
    if cut -f4 <<<"$rows" | grep -qxF "$d"; then
      echo "  kept    $(awk -F'\t' -v m="$d" '$4 == m { print $1; exit }' <<<"$rows")  (already names $d)"; continue
    fi
    if cut -f1 <<<"$rows" | grep -qxF "$name"; then
      echo "  kept    $name  (the name is taken by another entry; not changed)"; continue
    fi
    append_entry "$name" "$(toml entry "$name" "base_url=$SERVER_URL" "model=$d" local concurrency=2 timeout=1800)"
    echo "  added   $name  ->  $d"; added=$((added + 1))
  done <<<"$built"
  echo "$added added to $MODELS_FILE. Next: scripts/setup.sh start   (then: scripts/setup.sh check --ping)"
}

# ---- add: one more model -------------------------------------------------------------

cmd_add() {
  local name="${1:-}"; [[ -n "$name" && "$name" != -* ]] || die "add needs a NAME first, e.g. scripts/setup.sh add claude --preset anthropic --model claude-opus-5-5"
  shift
  [[ "$name" =~ ^[A-Za-z0-9_-]+$ ]] || die "NAME may use letters, digits, - and _ only"
  local url="" model="" keyenv="" api="" local_=0 conc="" tmo="" drop="" preset="" params=()
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --preset) preset="${2:?}"; shift 2 ;;
      --url) url="${2:?}"; shift 2 ;;
      --model) model="${2:?}"; shift 2 ;;
      --key-env) keyenv="${2:?}"; shift 2 ;;
      --api) api="${2:?}"; shift 2 ;;
      --local) local_=1; shift ;;
      --concurrency) conc="${2:?}"; shift 2 ;;
      --timeout) tmo="${2:?}"; shift 2 ;;
      --drop) drop="${2:?}"; shift 2 ;;
      --param) params+=("param=${2:?}"); shift 2 ;;
      *) die "unknown option for add: $1 (scripts/setup.sh --help)" ;;
    esac
  done
  # A preset fills in only what was not given.
  case "$preset" in
    "") ;;
    anthropic)
      # Current Claude models reject sampling settings and always think, and thinking counts
      # against max_tokens: drop the first, give room for the second.
      : "${url:=https://api.anthropic.com}" "${api:=anthropic}" "${keyenv:=ANTHROPIC_API_KEY}" "${conc:=8}" "${drop:=temperature,top_p}"
      [[ ${#params[@]} -gt 0 ]] || params=("param=max_tokens=16000") ;;
    openai)     : "${url:=https://api.openai.com/v1}" "${keyenv:=OPENAI_API_KEY}" "${conc:=8}" ;;
    openrouter) : "${url:=https://openrouter.ai/api/v1}" "${keyenv:=OPENROUTER_API_KEY}" "${conc:=8}" ;;
    mlx)        : "${url:=$SERVER_URL}" "${conc:=2}" "${tmo:=1800}"; local_=1 ;;
    ollama)     : "${url:=http://127.0.0.1:11434/v1}" "${conc:=1}" "${tmo:=1800}" ;;
    lmstudio)   : "${url:=http://127.0.0.1:1234/v1}" "${conc:=1}" "${tmo:=1800}" ;;
    *) die "unknown preset '$preset': anthropic, openai, openrouter, mlx, ollama or lmstudio" ;;
  esac
  [[ -n "$url" ]] || die "give --url URL or --preset NAME"
  [[ -n "$model" ]] || die "give --model ID (the model id the endpoint expects)"
  [[ "$url" =~ ^https?:// ]] || die "--url must start with http:// or https://"
  [[ -z "$api" || "$api" == openai || "$api" == anthropic ]] || die "--api is openai or anthropic"
  [[ -z "$keyenv" || "$keyenv" =~ ^[A-Za-z_][A-Za-z0-9_]*_API_KEY$ ]] || die "--key-env takes the NAME of a variable ending in _API_KEY (only those reach the container), not the key"
  [[ -z "$conc" || "$conc" =~ ^[0-9]+$ ]] || die "--concurrency is a number"
  [[ -z "$tmo" || "$tmo" =~ ^[0-9]+$ ]] || die "--timeout is a number of seconds"
  if model_names | grep -qxF "$name"; then die "$MODELS_FILE already has a model named $name; pick another name or edit the file"; fi

  local fields=()
  [[ -z "$api" ]] || fields+=("api=$api")
  fields+=("base_url=$url" "model=$model")
  [[ -z "$keyenv" ]] || fields+=("api_key_env=$keyenv")
  [[ $local_ == 0 ]] || fields+=(local)
  [[ -z "$drop" ]] || fields+=("drop=$drop")
  [[ -z "$conc" ]] || fields+=("concurrency=$conc")
  [[ -z "$tmo" ]] || fields+=("timeout=$tmo")
  local text; text="$(toml entry "$name" "${fields[@]}" ${params[@]+"${params[@]}"})" || exit 2
  append_entry "$name" "$text"
  echo "added to $MODELS_FILE:"; sed 's/^/    /' <<<"$text"
  if [[ -n "$keyenv" && -z "${!keyenv:-}" ]]; then
    echo "Next: export $keyenv=...   (in the shell that runs ncc), then: scripts/setup.sh check --ping"
  else
    echo "Next: scripts/setup.sh check --ping"
  fi
}

# ---- start / stop the MLX server -----------------------------------------------------

cmd_start() {
  local variant="${1:-${TSUMIKI_MODEL_VARIANT:-}}"
  if server_answers; then
    local p; p="$(port_pid)"
    echo "a model server already answers on $SERVER_URL${p:+ (pid $p)}; left as it is"; return 0
  fi
  command -v mlx_lm.server >/dev/null 2>&1 || die "mlx_lm.server not found: brew install mlx-lm"
  if [[ -z "$variant" ]]; then
    local v; for v in $VARIANTS; do [[ -n "$(variant_dir "$v")" ]] && { variant="$v"; break; }; done
    [[ -n "$variant" ]] || die "no built MLX model in $MODELS_DIR. Build one first: scripts/build_tsumiki_mlx.sh --list"
  fi
  [[ -n "$(variant_dir "$variant")" ]] || die "variant '$variant' is not built: scripts/build_tsumiki_mlx.sh $variant"
  mkdir -p "$STATE_DIR"
  TSUMIKI_MODELS_DIR="$MODELS_DIR" TSUMIKI_MLX_PORT="$PORT" nohup "$SCRIPT_DIR/serve_tsumiki_mlx.sh" "$variant" >"$LOG_FILE" 2>&1 &
  local pid=$!
  echo "$pid" > "$PID_FILE"
  printf 'starting the MLX server with %s (pid %s) ' "$variant" "$pid"
  local i
  for i in $(seq 1 90); do
    if server_answers; then echo; echo "serving on $SERVER_URL. Log: $LOG_FILE. Stop it with: scripts/setup.sh stop"; return 0; fi
    kill -0 "$pid" 2>/dev/null || { echo; rm -f "$PID_FILE"; echo "the server stopped while starting:" >&2; tail -15 "$LOG_FILE" >&2; exit 1; }
    printf '.'; sleep 2
  done
  echo; die "no answer on $SERVER_URL after 3 minutes; it is still loading or stuck. Log: $LOG_FILE"
}

cmd_stop() {
  if [[ ! -f "$PID_FILE" ]]; then
    local p; p="$(port_pid)"
    [[ -z "$p" ]] && echo "no model server is running on port $PORT" \
                  || echo "this script did not start the server on port $PORT (pid $p); left running"
    return 0
  fi
  local pid; pid="$(cat "$PID_FILE")"
  # The pid may have been reused by another program since: stop it only if it is still the server.
  if kill -0 "$pid" 2>/dev/null && ps -p "$pid" -o command= | grep -q 'mlx_lm'; then
    kill "$pid"
    local i; for i in $(seq 1 20); do kill -0 "$pid" 2>/dev/null || break; sleep 0.5; done
    kill -0 "$pid" 2>/dev/null && echo "pid $pid did not stop; stop it yourself: kill -9 $pid" >&2 || echo "stopped the MLX server (pid $pid)"
  else
    echo "the server this script started (pid $pid) is no longer running"
  fi
  rm -f "$PID_FILE"
}

# ---- try: a first small comparison ---------------------------------------------------

cmd_try() {
  local tasks="benchmarks/easy_108.json" limit=2 rounds=2 seeds=1 out="" names=()
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --tasks) tasks="${2:?}"; shift 2 ;;
      --limit) limit="${2:?}"; shift 2 ;;
      --rounds) rounds="${2:?}"; shift 2 ;;
      --seeds) seeds="${2:?}"; shift 2 ;;
      --out) out="${2:?}"; shift 2 ;;
      -*) die "unknown option for try: $1 (scripts/setup.sh --help)" ;;
      *) names+=("$1"); shift ;;
    esac
  done
  find_ncc || die "ncc not found; run scripts/setup.sh to see what is missing"
  [[ -f "$MODELS_FILE" ]] || die "no models file yet; run scripts/setup.sh to see the next step"
  [[ -f "$REPO/$tasks" || -f "$tasks" ]] || die "no task file $tasks"
  out="${out:-runs/try_$(date +%m%d_%H%M)}"
  echo "Asking each model for one word first:"
  local pings; pings="$(in_image tsumiki-models --ping ${names[@]+"${names[@]}"} 2>&1 || true)"
  sed -n '/^  /p' <<<"$pings"
  local good; good="$(awk '/^  / && /-> / && !/FAILED/ && !/not in the file/ { print $1 }' <<<"$pings" | paste -sd, -)"
  [[ -n "$good" ]] || die "no model answered. scripts/setup.sh shows what is missing"
  echo
  echo "Comparing $good on the first $limit task(s) of $tasks: $rounds round(s), $seeds seed(s)."
  echo "A local 9B model takes a few minutes per task; a rerun into the same folder continues."
  in_image tsumiki-compare --models "$good" --tasks-json "$tasks" --out-dir "$out" \
    --limit "$limit" --rounds "$rounds" --seeds "$seeds"
  echo
  echo "Table: $out/COMPARISON.md   Per model: $out/MODEL/EVAL_SUMMARY.json and trials/"
}

# ---- main ----------------------------------------------------------------------------

cmd="${1:-check}"; [[ $# -gt 0 ]] && shift
case "$cmd" in
  -h|--help|help) usage ;;
  check|--ping) [[ "$cmd" == --ping ]] && set -- --ping; cmd_check "$@" ;;
  models) cmd_models ;;
  add)    cmd_add "$@" ;;
  start)  cmd_start "$@" ;;
  stop)   cmd_stop ;;
  try)    cmd_try "$@" ;;
  *) die "unknown command '$cmd' (scripts/setup.sh --help)" ;;
esac
