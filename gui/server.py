"""HTTP server and REST API for TSUMIKI-GUI (Local GPU + Hugging Face Spaces)."""
from __future__ import annotations

import argparse
import base64
import concurrent.futures
import hashlib
import json
import mimetypes
import os
import shutil
import sys
import tempfile
import threading
import time
import traceback
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

GUI_DIR = Path(__file__).resolve().parent
REPO_ROOT = GUI_DIR.parent
STATIC_DIR = GUI_DIR / "static"
WORK_ROOT = Path(os.environ.get("TSUMIKI_GUI_WORK_ROOT", str(Path(tempfile.gettempdir()) / "tsumiki_gui_sessions")))

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from gui.code_editor import (  # noqa: E402
    add_layout_directive,
    move_placed_item,
    set_item_props,
    transform_placed_item,
)
from gui.grader_bridge import run_grade  # noqa: E402
from gui.layout_bridge import LAYER_DEFS, gds_to_viewer_json, run_layout_sandboxed  # noqa: E402
from gui.layout_import import LayoutImportError, import_layout, layout_format  # noqa: E402
from gui.llm_engine import (  # noqa: E402
    BASE_SEEDS,
    DEFAULT_HF_27B_ADAPTER,
    DEFAULT_HF_27B_BASE,
    DEFAULT_HF_9B_ADAPTER,
    DEFAULT_HF_9B_BASE,
    DEFAULT_TSUMIKI_27B_BASE_URL,
    DEFAULT_TSUMIKI_27B_MODEL,
    DEFAULT_TSUMIKI_9B_BASE_URL,
    DEFAULT_TSUMIKI_9B_MODEL,
    build_heuristic_layout,
    generate_k_candidates,
    generate_or_revise_layout,
    hf_gpu_status,
    probe_openai_endpoint,
)
from gui.replay_store import get_recorded_candidates  # noqa: E402
from gui.spice_parser import (  # noqa: E402
    build_schematic_graph,
    list_builtin_tasks,
    load_task_by_id,
    parse_spice_to_task,
)

_SESSION_LOCKS_GUARD = threading.Lock()
_SESSION_LOCKS: dict[str, threading.Lock] = {}


def _session_lock(task_id: str) -> threading.Lock:
    with _SESSION_LOCKS_GUARD:
        lk = _SESSION_LOCKS.get(task_id)
        if lk is None:
            lk = threading.Lock()
            _SESSION_LOCKS[task_id] = lk
        return lk


def _session_dir(task_id: str) -> Path:
    safe_id = "".join(c if c.isalnum() or c in "._-" else "_" for c in (task_id or "session"))[:48]
    WORK_ROOT.mkdir(parents=True, exist_ok=True)
    d = WORK_ROOT / safe_id
    d.mkdir(parents=True, exist_ok=True)
    return d


MAX_UPLOAD_BYTES = 96 * 1024 * 1024


def _import_roots() -> list[Path]:
    """Folders a layout may be opened from by path. Uploads are not limited by this."""
    if os.environ.get("SPACE_ID"):
        return []
    roots = [REPO_ROOT, Path.cwd()]
    roots += [Path(p) for p in os.environ.get("TSUMIKI_GUI_IMPORT_ROOTS", "").split(os.pathsep) if p]
    return list(dict.fromkeys(r.resolve() for r in roots))


def _pick_subckt(spice: str, prefer: list[str]) -> str:
    """The one .subckt block to compare against: named like the layout's top cell, else the last."""
    blocks: list[tuple[str, list[str]]] = []
    cur: list[str] | None = None
    for line in spice.splitlines():
        head = line.strip().split()
        if head and head[0].lower() == ".subckt" and len(head) > 1:
            cur = [line]
            blocks.append((head[1], cur))
        elif cur is not None:
            cur.append(line)
            if head and head[0].lower() == ".ends":
                cur = None
    if len(blocks) <= 1:
        return spice
    want = {p.lower() for p in prefer if p}
    for name, lines in blocks:
        if name.lower() in want:
            return "\n".join(lines) + "\n"
    return "\n".join(blocks[-1][1]) + "\n"


def open_layout(body: dict[str, Any]) -> dict[str, Any]:
    """Open a .mag / .gds / .oas given as uploaded files or as a path, as a session of its own."""
    uploads = body.get("files") or []
    path_txt = (body.get("path") or "").strip()
    if not uploads and not path_txt:
        raise LayoutImportError("Choose a layout file, or give its path")

    first_name = Path(uploads[0].get("name") or "layout").name if uploads else Path(path_txt).name
    layout_format(first_name)
    stem = first_name.split(".")[0] or "layout"
    task_id = "".join(c if c.isalnum() or c in "_-" else "_" for c in (body.get("task_id") or f"open_{stem}"))[:48]

    with _session_lock(task_id):
        sdir = _session_dir(task_id)
        if uploads:
            updir = sdir / "upload"
            shutil.rmtree(updir, ignore_errors=True)
            updir.mkdir(parents=True)
            sources: list[Path] = []
            total = 0
            for item in uploads:
                name = Path(str(item.get("name") or "")).name
                if not name or name in (".", "..") or "\x00" in name:
                    raise LayoutImportError("A file has no usable name")
                data = base64.b64decode(item.get("data_b64") or "")
                total += len(data)
                if total > MAX_UPLOAD_BYTES:
                    raise LayoutImportError("The files are larger than 96 MB together; open the layout by path instead")
                (updir / name).write_bytes(data)
                sources.append(updir / name)
        else:
            roots = _import_roots()
            if not roots:
                raise LayoutImportError("Opening by path is turned off on this server; upload the file instead")
            src = Path(path_txt).expanduser()
            src = (src if src.is_absolute() else Path.cwd() / src).resolve()
            if not any(src.is_relative_to(r) for r in roots):
                raise LayoutImportError(
                    f"{src} is outside the folders this server opens layouts from ({', '.join(map(str, roots))}). "
                    "Upload the file instead, or add its folder to TSUMIKI_GUI_IMPORT_ROOTS."
                )
            if not src.is_file():
                raise LayoutImportError(f"No file at {src}")
            sources = [src]

        imported_gds = sdir / "imported.gds"
        info = import_layout(sources, imported_gds, top=(body.get("top") or "").strip() or None)
        shutil.copyfile(imported_gds, sdir / "output.gds")
        (sdir / "layout_meta.json").unlink(missing_ok=True)
        viewer = gds_to_viewer_json(imported_gds)

    drawn = {tuple(d["ld"]) for d in LAYER_DEFS}
    notes = list(info.get("notes") or [])
    if not any(l["rects"] or l["polys"] for l in viewer["layers"]):
        notes.append("None of the layers in this file are SKY130 drawing layers, so nothing is drawn.")
    info["layers_not_drawn"] = len([ld for ld in info.pop("layers", []) if tuple(ld) not in drawn])

    spice = (body.get("spice") or "").strip()
    task: dict[str, Any] | None = None
    if spice:
        try:
            task = parse_spice_to_task(_pick_subckt(spice, [info["top"], info["top_original"]]), task_id=task_id)
        except Exception as exc:
            notes.append(f"The netlist could not be used ({exc}), so this layout is open for viewing and DRC only.")
    if task is None:
        task = {
            "id": task_id, "subckt": info["top"], "ports": [], "devices": [], "netlist": "",
            "constraints": {}, "api_level": "L1-typed", "no_netlist": True,
        }
        schem = {
            "task_id": task_id, "subckt": info["top"], "curated": False, "width": 640, "height": 360,
            "top_rail_y": 40, "bot_rail_y": 320, "ports": [], "devices": [], "nets": [], "constraints": {},
        }
    else:
        task["constraints"]["guard_rings"] = False
        schem = build_schematic_graph(task)
    task.update({
        "id": task_id, "tier": "opened", "family": "opened", "has_pex": False,
        "label_en": info["source"], "label_ja": info["source"],
    })
    info["notes"] = notes
    return {"ok": True, "task": task, "schematic": schem, "viewer": viewer, "imported": info}


class TsumikiHandler(BaseHTTPRequestHandler):
    server_version = "TSUMIKI-GUI/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        sys.stderr.write(f"[tsumiki-gui] {self.address_string()} - {format % args}\n")

    def _send_json(self, payload: Any, status: int = 200) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/health":
            gpu = hf_gpu_status()
            has_magic = bool(shutil.which("magic") and shutil.which("netgen") and os.environ.get("PDKPATH"))
            default_provider = os.environ.get(
                "TSUMIKI_LLM_PROVIDER",
                "hf_local" if gpu["available"] else "hf_local",
            )
            self._send_json({
                "ok": True,
                "pdk": os.environ.get("PDK", "sky130A"),
                "pdkpath": bool(os.environ.get("PDKPATH")),
                "magic_available": has_magic,
                "hf_gpu": gpu,
                "defaults": {
                    "provider": default_provider,
                    "model": DEFAULT_HF_9B_ADAPTER,
                    "base_model": DEFAULT_HF_9B_BASE,
                    "base_url": DEFAULT_TSUMIKI_9B_BASE_URL,
                    "hf_9b": {"provider": "hf_local", "model": DEFAULT_HF_9B_ADAPTER, "base_model": DEFAULT_HF_9B_BASE},
                    "hf_27b": {"provider": "hf_local", "model": DEFAULT_HF_27B_ADAPTER, "base_model": DEFAULT_HF_27B_BASE},
                    "vllm_27b": {"provider": "tsumiki_27b", "model": DEFAULT_TSUMIKI_27B_MODEL, "base_model": DEFAULT_HF_27B_BASE, "base_url": DEFAULT_TSUMIKI_27B_BASE_URL},
                    "vllm_9b": {"provider": "tsumiki_9b", "model": DEFAULT_TSUMIKI_9B_MODEL, "base_model": DEFAULT_HF_9B_BASE, "base_url": DEFAULT_TSUMIKI_9B_BASE_URL},
                },
            })
            return

        if path == "/api/tasks":
            self._send_json({"ok": True, "tasks": list_builtin_tasks()})
            return

        if path.startswith("/api/task/"):
            task_id = path[len("/api/task/") :]
            try:
                task = load_task_by_id(task_id)
                schem = build_schematic_graph(task)
                self._send_json({"ok": True, "task": task, "schematic": schem})
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=404)
            return

        if path.startswith("/api/download_gds/"):
            task_id = path[len("/api/download_gds/") :]
            with _session_lock(task_id):
                gds = _session_dir(task_id) / "output.gds"
                if not gds.is_file():
                    self._send_json({"ok": False, "error": "No GDS generated yet"}, status=404)
                    return
                data = gds.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", f'attachment; filename="{task_id}.gds"')
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        rel = "index.html" if path in ("/", "") else path.lstrip("/")
        fpath = (STATIC_DIR / rel).resolve()
        if not fpath.is_relative_to(STATIC_DIR.resolve()) or not fpath.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")
            return
        ctype, _ = mimetypes.guess_type(str(fpath))
        data = fpath.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", f"{ctype or 'application/octet-stream'}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            body = self._read_json()
        except Exception as exc:
            self._send_json({"ok": False, "error": f"Invalid JSON: {exc}"}, status=400)
            return

        try:
            if path == "/api/llm/status":
                provider = body.get("provider", "hf_local")
                if provider == "heuristic":
                    self._send_json({"ok": True, "reachable": True, "provider": "heuristic", "models": ["heuristic"]})
                    return
                if provider == "hf_local":
                    gpu = hf_gpu_status()
                    self._send_json({
                        "ok": True,
                        "provider": "hf_local",
                        "reachable": gpu["available"],
                        "mode": "zerogpu" if gpu["zero_gpu"] else ("cuda" if gpu["cuda"] else "cpu_showcase"),
                        "gpu_name": gpu["gpu_name"],
                        "models": [DEFAULT_HF_9B_ADAPTER, DEFAULT_HF_27B_ADAPTER],
                    })
                    return
                if provider in ("tsumiki_27b", "tsumiki_9b", "openai_compat"):
                    default_url = DEFAULT_TSUMIKI_27B_BASE_URL if provider == "tsumiki_27b" else DEFAULT_TSUMIKI_9B_BASE_URL
                    base_url = body.get("base_url") or default_url
                    api_key = body.get("api_key", "")
                    st = probe_openai_endpoint(base_url, api_key)
                    self._send_json({"ok": True, "provider": provider, **st})
                    return
                self._send_json({"ok": True, "reachable": bool(body.get("api_key")), "provider": provider, "models": []})
                return

            if path == "/api/parse_spice":
                spice_text = body.get("spice", "")
                task_id = body.get("task_id", "custom_circuit")
                task = parse_spice_to_task(spice_text, task_id=task_id)
                schem = build_schematic_graph(task)
                self._send_json({"ok": True, "task": task, "schematic": schem})
                return

            if path == "/api/open_layout":
                try:
                    self._send_json(open_layout(body))
                except LayoutImportError as exc:
                    self._send_json({"ok": False, "error": str(exc)})
                return

            if path == "/api/run":
                task = body["task"]
                code = body["code"]
                level = body.get("level", "L1")
                tid = task.get("id", "session")
                with _session_lock(tid):
                    sdir = _session_dir(tid)
                    res = run_layout_sandboxed(code, task, sdir, level=level)
                    viewer = gds_to_viewer_json(res["gds_path"]) if res.get("exec") and res.get("gds_path") else None
                self._send_json({"ok": True, "execution": res, "viewer": viewer})
                return

            if path == "/api/grade":
                task = body["task"]
                code = body.get("code")
                level = body.get("level", "L1")
                tid = task.get("id", "session")
                exec_res = None
                viewer = None
                # A layout opened from a file has no build(c): its GDS is checked as it is.
                opened = bool(body.get("imported"))
                task = {**task, "imported": opened}
                if opened:
                    code = None
                with _session_lock(tid):
                    sdir = _session_dir(tid)
                    if code is not None:
                        exec_res = run_layout_sandboxed(code, task, sdir, level=level)
                        if not exec_res.get("exec"):
                            self._send_json({"ok": False, "error": exec_res.get("error") or "Execution failed", "execution": exec_res})
                            return
                        viewer = gds_to_viewer_json(exec_res["gds_path"])
                    gds_path = sdir / ("imported.gds" if opened else "output.gds")
                    if not gds_path.is_file():
                        self._send_json({"ok": False, "error": "The opened layout is gone; open the file again." if opened else "No output.gds to verify. Run layout first."})
                        return
                    gds_hash = hashlib.sha256(gds_path.read_bytes()).hexdigest()[:12]
                    grade_dir = sdir / f"grade_{gds_hash}"
                    grade_dir.mkdir(parents=True, exist_ok=True)
                    snap_gds = grade_dir / "input_snapshot.gds"
                    shutil.copyfile(gds_path, snap_gds)
                run_pex = bool(body.get("run_pex", True))
                grade_res = run_grade(snap_gds, task, grade_dir, run_pex=run_pex)
                self._send_json({"ok": bool(grade_res.get("ok", True)), "execution": exec_res, "viewer": viewer, "grade": grade_res})
                return

            if path == "/api/edit/move":
                out = move_placed_item(body["code"], body["units"], float(body.get("dx", 0.0)), float(body.get("dy", 0.0)), kind=body.get("kind", "device"))
                if out.get("ok") and body.get("run", True):
                    task = body["task"]
                    tid = task.get("id", "session")
                    with _session_lock(tid):
                        res = run_layout_sandboxed(out["code"], task, _session_dir(tid), level=body.get("level", "L1"))
                        viewer = gds_to_viewer_json(res["gds_path"]) if res.get("exec") and res.get("gds_path") else None
                    out["execution"] = res
                    out["viewer"] = viewer
                self._send_json(out)
                return

            if path == "/api/edit/transform":
                out = transform_placed_item(body["code"], body["units"], body["op"])
                if out.get("ok") and body.get("run", True):
                    task = body["task"]
                    tid = task.get("id", "session")
                    with _session_lock(tid):
                        res = run_layout_sandboxed(out["code"], task, _session_dir(tid), level=body.get("level", "L1"))
                        viewer = gds_to_viewer_json(res["gds_path"]) if res.get("exec") and res.get("gds_path") else None
                    out["execution"] = res
                    out["viewer"] = viewer
                self._send_json(out)
                return

            if path == "/api/edit/props":
                out = set_item_props(body["code"], body["units"], body.get("props") or {})
                if out.get("ok") and body.get("run", True):
                    task = body["task"]
                    tid = task.get("id", "session")
                    with _session_lock(tid):
                        res = run_layout_sandboxed(out["code"], task, _session_dir(tid), level=body.get("level", "L1"))
                        viewer = gds_to_viewer_json(res["gds_path"]) if res.get("exec") and res.get("gds_path") else None
                    out["execution"] = res
                    out["viewer"] = viewer
                self._send_json(out)
                return

            if path == "/api/edit/directive":
                out = add_layout_directive(body["code"], body.get("kind", ""), body.get("params") or {})
                if out.get("ok") and body.get("run", True):
                    task = body["task"]
                    tid = task.get("id", "session")
                    with _session_lock(tid):
                        res = run_layout_sandboxed(out["code"], task, _session_dir(tid), level=body.get("level", "L1"))
                        viewer = gds_to_viewer_json(res["gds_path"]) if res.get("exec") and res.get("gds_path") else None
                    out["execution"] = res
                    out["viewer"] = viewer
                self._send_json(out)
                return

            if path == "/api/llm":
                task = body["task"]
                llm_res = generate_or_revise_layout(
                    task=task,
                    mode=body.get("mode", "generate"),
                    current_code=body.get("code", ""),
                    feedback=body.get("feedback", ""),
                    chat_history=body.get("chat_history"),
                    selection=body.get("selection"),
                    grade_result=body.get("grade"),
                    exec_error=body.get("exec_error"),
                    llm_cfg=body.get("llm_cfg"),
                    lang=body.get("lang", "en"),
                )
                if llm_res.get("ok") and llm_res.get("code") and body.get("auto_run", True):
                    tid = task.get("id", "session")
                    with _session_lock(tid):
                        res = run_layout_sandboxed(llm_res["code"], task, _session_dir(tid), level=body.get("level", "L1"))
                        viewer = gds_to_viewer_json(res["gds_path"]) if res.get("exec") and res.get("gds_path") else None
                    llm_res["execution"] = res
                    llm_res["viewer"] = viewer
                self._send_json(llm_res)
                return

            if path in ("/api/llm/best_of_k", "/api/llm/best_of_k_stream"):
                is_stream = path.endswith("_stream")
                task = body["task"]
                k = max(1, min(8, int(body.get("k", 4))))
                run_pex = bool(body.get("run_pex", True))
                llm_cfg = dict(body.get("llm_cfg") or {})
                lang = body.get("lang", "en")
                level = body.get("level", "L1")
                tid = task.get("id", "session")
                model_lbl = llm_cfg.get("model") or DEFAULT_HF_9B_ADAPTER

                write_lock = threading.Lock()
                t0 = time.monotonic()

                if is_stream:
                    self.send_response(200)
                    self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Accel-Buffering", "no")
                    self.end_headers()

                def emit(obj: dict[str, Any]) -> None:
                    if not is_stream:
                        return
                    obj["elapsed_s"] = round(time.monotonic() - t0, 1)
                    raw = (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
                    with write_lock:
                        self.wfile.write(raw)
                        self.wfile.flush()

                emit({"event": "progress", "pct": 10, "eta_s": 8, "stage": "Step 1/3 · Synthesis", "detail": f"Preparing {k} candidate(s) via {model_lbl}..."})
                raw_cands = generate_k_candidates(task=task, k=k, llm_cfg=llm_cfg, lang=lang)
                emit({"event": "progress", "pct": 50, "eta_s": 4, "stage": "Step 2/3 · SKY130 Compile", "detail": f"Compiling {len(raw_cands)} candidate(s) into SKY130 GDS..."})

                base_sdir = _session_dir(tid)

                def _eval_cand(cand: dict[str, Any]) -> dict[str, Any]:
                    idx = cand.get("idx", 1)
                    if not cand.get("ok") or not cand.get("code"):
                        return {**cand, "score": -100, "execution": None, "viewer": None, "grade": None}
                    cdir = base_sdir / f"cand_{idx}"
                    ex = run_layout_sandboxed(cand["code"], task, cdir, level=level)
                    if not ex.get("exec"):
                        return {**cand, "score": -10, "execution": ex, "viewer": None, "grade": None}
                    viewer = gds_to_viewer_json(ex["gds_path"])
                    gds_path = Path(ex["gds_path"])
                    gds_hash = hashlib.sha256(gds_path.read_bytes()).hexdigest()[:10]
                    gdir = cdir / f"grade_{gds_hash}"
                    gdir.mkdir(parents=True, exist_ok=True)
                    snap = gdir / "input_snapshot.gds"
                    shutil.copyfile(gds_path, snap)
                    gr = run_grade(snap, task, gdir, run_pex=False)
                    st = (gr.get("stages") or {}) if gr.get("ok") else {}
                    score = 10
                    if st.get("DRC"): score += 30
                    if st.get("LVS"): score += 30
                    if st.get("structure"): score += 10
                    if st.get("constraints"): score += 15
                    if st.get("area"): score += 5
                    if st.get("KLayout"): score += 10
                    if st.get("power_wide_ok"): score += 5
                    score -= min(20, int(gr.get("drc_count") or 0))
                    return {**cand, "score": score, "execution": ex, "viewer": viewer, "grade": gr, "_gds": str(gds_path)}

                with concurrent.futures.ThreadPoolExecutor(max_workers=len(raw_cands) or 1) as pool:
                    evaluated = list(pool.map(_eval_cand, raw_cands))

                evaluated.sort(key=lambda x: (-x["score"], x.get("idx", 99)))
                best = evaluated[0]

                if best.get("_gds") and Path(best["_gds"]).is_file():
                    with _session_lock(tid):
                        shutil.copyfile(best["_gds"], base_sdir / "output.gds")
                    if run_pex and task.get("has_pex") and (best.get("grade") or {}).get("stages", {}).get("DRC") and (best.get("grade") or {}).get("stages", {}).get("LVS"):
                        emit({"event": "progress", "pct": 88, "eta_s": 5, "stage": "Step 3/3 · RC-PEX", "detail": "Running ngspice RC-PEX on winning layout..."})
                        gds_hash = hashlib.sha256(Path(best["_gds"]).read_bytes()).hexdigest()[:12]
                        gdir = base_sdir / f"grade_pex_{gds_hash}"
                        gdir.mkdir(parents=True, exist_ok=True)
                        snap = gdir / "input_snapshot.gds"
                        shutil.copyfile(best["_gds"], snap)
                        best["grade"] = run_grade(snap, task, gdir, run_pex=True)

                for c_item in evaluated:
                    c_item.pop("_gds", None)
                best_idx = best.get("idx", 1)
                evaluated.sort(key=lambda x: x.get("idx", 99))
                payload = {"ok": True, "best_idx": best_idx, "candidates": evaluated}
                if is_stream:
                    emit({"event": "done", **payload})
                else:
                    self._send_json(payload)
                return

            if path == "/api/llm/autorepair":
                task = body["task"]
                max_rounds = max(1, min(5, int(body.get("max_rounds", 5))))
                run_pex = bool(body.get("run_pex", True))
                code = body.get("code", "")
                feedback = body.get("feedback", "")
                llm_cfg = body.get("llm_cfg")
                lang = body.get("lang", "en")
                level = body.get("level", "L1")
                tid = task.get("id", "session")

                rounds_log = []
                last_exec = None
                last_viewer = None
                last_grade = body.get("grade")
                last_err = body.get("exec_error")

                for rno in range(1, max_rounds + 1):
                    mode = "generate" if (rno == 1 and not code.strip()) else "feedback"
                    llm_res = generate_or_revise_layout(
                        task=task, mode=mode, current_code=code, feedback=feedback if rno == 1 else "",
                        grade_result=last_grade, exec_error=last_err, llm_cfg=llm_cfg, lang=lang,
                    )
                    if not llm_res.get("ok"):
                        self._send_json({"ok": False, "error": llm_res.get("error"), "rounds": rounds_log})
                        return
                    code = llm_res["code"]
                    with _session_lock(tid):
                        sdir = _session_dir(tid)
                        last_exec = run_layout_sandboxed(code, task, sdir, level=level)
                        last_viewer = gds_to_viewer_json(last_exec["gds_path"]) if last_exec.get("exec") and last_exec.get("gds_path") else None
                        snap_gds = None
                        grade_dir = None
                        if last_exec.get("exec"):
                            gds_path = Path(last_exec["gds_path"])
                            gds_hash = hashlib.sha256(gds_path.read_bytes()).hexdigest()[:12]
                            grade_dir = sdir / f"grade_{gds_hash}"
                            grade_dir.mkdir(parents=True, exist_ok=True)
                            snap_gds = grade_dir / "input_snapshot.gds"
                            shutil.copyfile(gds_path, snap_gds)

                    if not last_exec.get("exec"):
                        last_err = last_exec.get("error")
                        last_grade = None
                        rounds_log.append({"round": rno, "exec": False, "error": last_err, "provider": llm_res.get("provider")})
                        if llm_res.get("fallback"):
                            break
                        continue

                    last_err = None
                    last_grade = run_grade(snap_gds, task, grade_dir, run_pex=run_pex)
                    st = last_grade.get("stages", {})
                    rounds_log.append({
                        "round": rno, "exec": True, "drc_count": last_grade.get("drc_count"),
                        "lvs_match": last_grade.get("lvs_match"), "pex_pass": st.get("PEX"),
                        "strict_pass": st.get("strict_pass"), "full_pass": st.get("full_pass"),
                        "provider": llm_res.get("provider"),
                    })
                    if st.get("full_pass") or (st.get("strict_pass") and (st.get("PEX") in (True, None))) or llm_res.get("fallback") or last_grade.get("lightweight_mode"):
                        break

                self._send_json({"ok": True, "code": code, "execution": last_exec, "viewer": last_viewer, "grade": last_grade, "rounds": rounds_log})
                return

            self._send_json({"ok": False, "error": f"Unknown endpoint: {path}"}, status=404)
        except Exception as exc:
            self._send_json({"ok": False, "error": f"{type(exc).__name__}: {exc}", "traceback": traceback.format_exc()}, status=500)


def main() -> None:
    parser = argparse.ArgumentParser(description="TSUMIKI-GUI — Analog IC Layout Workbench (Local GPU & HF Spaces)")
    parser.add_argument("--host", default=os.environ.get("TSUMIKI_GUI_HOST", "0.0.0.0" if os.environ.get("SPACE_ID") else "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", os.environ.get("TSUMIKI_GUI_PORT", "7860"))))
    parser.add_argument("--hf-model", default=None, help="Override HF LoRA adapter ID (e.g. keio-csg/tsumiki-9b-lora)")
    args = parser.parse_args()
    if args.hf_model:
        os.environ["TSUMIKI_9B_ADAPTER"] = args.hf_model
    httpd = ThreadingHTTPServer((args.host, args.port), TsumikiHandler)
    print(f"TSUMIKI-GUI listening on http://{args.host}:{args.port}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
