"""Run several models from the models file on the same benchmark and compare them.

    python3 eval/compare_models.py --models tsumiki-9b,claude \
        --tasks-json benchmarks/easy_108.json --out-dir runs/cmp_easy [--hier] [-- EXTRA EVAL ARGS]

Each model runs in turn, with the same tasks, seeds and rounds, into OUT_DIR/<model>,
through eval/eval_vllm.py (or eval/eval_hier_vllm.py with --hier). A rerun resumes:
finished trials are kept. Then OUT_DIR/COMPARISON.md and COMPARISON.json put the
models side by side. --report-only rebuilds the table from runs already on disk.

Arguments after `--` go to every eval run, e.g. `-- --functional-pex --thinking-mode repair_only`.
--thinking-mode only affects local models (local = true); hosted models ignore it.
"""
from __future__ import annotations

import argparse
import datetime
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from eval.models import load_models, models_file_path  # noqa: E402

FLAT_COLUMNS = [
    ("final_passk_pct", "pass@k final %"),
    ("final_pass1_pct", "pass@1 final %"),
    ("oneshot_passk_pct", "pass@k round-1 %"),
    ("oneshot_pass1_pct", "pass@1 round-1 %"),
    ("final_strict_passk_pct", "strict pass@k %"),
]
HIER_COLUMNS = [
    ("full_pass", "FULL"),
    ("leaves", "leaves"),
    ("assembly_ok", "assembled"),
    ("drc_pass", "DRC"),
    ("lvs_pass", "LVS"),
    ("total_llm_calls", "LLM calls"),
]


def run_one(name: str, args: argparse.Namespace, extra: list[str]) -> int:
    script = "eval/eval_hier_vllm.py" if args.hier else "eval/eval_vllm.py"
    cmd = [
        sys.executable, "-B", str(REPO_ROOT / script),
        "--model", name,
        "--tasks-json", args.tasks_json,
        "--out-dir", str(Path(args.out_dir) / name),
        "--rounds", str(args.rounds),
        "--seeds", str(args.seeds),
    ]
    if args.models_file:
        cmd += ["--models-file", args.models_file]
    if args.limit:
        cmd += ["--limit", str(args.limit)]
    cmd += extra
    print(f"\n===== {name}: {' '.join(cmd[2:])}", flush=True)
    # In the folder the command was run from: --tasks-json, --out-dir and models.toml are
    # the user's paths, and the code may be a read-only copy.
    return subprocess.run(cmd).returncode


def flat_row(name: str, d: Path) -> dict:
    p = d / "EVAL_SUMMARY.json"
    if not p.exists():
        return {"model": name, "missing": True}
    s = json.loads(p.read_text())
    o = s.get("overall", {})
    row = {"model": name, "endpoint": (s.get("model") or {}).get("model", s.get("model_name"))}
    for k, _ in FLAT_COLUMNS:
        row[k] = o.get(k)
    row["final_passk_ci95"] = o.get("final_passk_ci95")
    row["trials"] = f"{o.get('complete_trials', 0)}/{o.get('trials', 0)}"
    row["infra_trials"] = o.get("infra_trials", 0)
    row["minutes"] = round((s.get("elapsed_seconds") or 0) / 60, 1)
    row["stage_r1_pct"] = o.get("stage_r1_pct")
    return row


def hier_row(name: str, d: Path) -> dict:
    p = d / "SUMMARY_HIER.json"
    if not p.exists():
        return {"model": name, "missing": True}
    s = json.loads(p.read_text())
    n = s.get("tasks_total", 0)
    row = {"model": name, "endpoint": (s.get("model") or {}).get("model", s.get("model_name"))}
    for k in ("full_pass", "assembly_ok", "drc_pass", "lvs_pass"):
        row[k] = f"{s.get(k, 0)}/{n}"
    row["leaves"] = f"{s.get('leaves_passed', 0)}/{s.get('leaves_total', 0)}"
    row["total_llm_calls"] = s.get("total_llm_calls")
    row["minutes"] = round((s.get("elapsed_seconds") or 0) / 60, 1)
    return row


def write_report(names: list[str], args: argparse.Namespace, rc: dict[str, int]) -> None:
    out = Path(args.out_dir)
    rows = [(hier_row if args.hier else flat_row)(n, out / n) for n in names]
    cols = HIER_COLUMNS if args.hier else FLAT_COLUMNS + [("trials", "trials done"), ("infra_trials", "infra errors")]
    cols = cols + [("minutes", "minutes")]

    lines = [
        f"# Model comparison: {Path(args.tasks_json).name}" + (" (hierarchical)" if args.hier else ""),
        "",
        f"{datetime.datetime.now().strftime('%Y-%m-%d %H:%M')} · rounds {args.rounds} · seeds {args.seeds}"
        + (f" · first {args.limit} tasks" if args.limit else ""),
        "",
        "| model | " + " | ".join(h for _, h in cols) + " |",
        "|---|" + "---:|" * len(cols),
    ]
    for r in rows:
        if r.get("missing"):
            lines.append(f"| {r['model']} | " + " | ".join("—" for _ in cols) + " |  (no results)")
            continue
        cells = ["—" if r.get(k) is None else str(r.get(k)) for k, _ in cols]
        lines.append(f"| {r['model']} | " + " | ".join(cells) + " |")
    failed = [n for n, c in rc.items() if c != 0]
    if failed:
        lines += ["", f"Eval exited with an error for: {', '.join(failed)} (see the run output)."]
    if not args.hier:
        lines += [
            "",
            "pass@k: share of tasks passed by at least one seed; pass@1: mean over seeds.",
            "'final' allows repair rounds; 'round-1' is the first answer only. Full pass = DRC + LVS + constraints + ALW (+ PEX if on).",
        ]
    md = "\n".join(lines) + "\n"
    (out / "COMPARISON.md").write_text(md)
    (out / "COMPARISON.json").write_text(json.dumps(
        {"tasks_json": args.tasks_json, "hier": args.hier, "rounds": args.rounds, "seeds": args.seeds,
         "limit": args.limit, "rows": rows}, indent=2) + "\n")
    print("\n" + md)
    print(f"wrote {out / 'COMPARISON.md'}")


def main() -> None:
    argv = sys.argv[1:]
    extra: list[str] = []
    if "--" in argv:
        i = argv.index("--")
        argv, extra = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(description="Compare models from the models file on one benchmark.")
    ap.add_argument("--models", default="", help="Comma-separated model names (default: every model in the file).")
    ap.add_argument("--models-file", default=None)
    ap.add_argument("--tasks-json", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--rounds", type=int, default=5)
    ap.add_argument("--seeds", type=int, default=4)
    ap.add_argument("--limit", type=int, default=0, help="Only the first N tasks (0 = all).")
    ap.add_argument("--hier", action="store_true", help="Use the hierarchical eval (Hard-16 style tasks).")
    ap.add_argument("--report-only", action="store_true", help="Only rebuild COMPARISON.md from existing runs.")
    args = ap.parse_args(argv)

    models = load_models(args.models_file)
    names = [n.strip() for n in args.models.split(",") if n.strip()] or list(models)
    unknown = [n for n in names if n not in models]
    if unknown:
        sys.exit(f"not in {models_file_path(args.models_file)}: {', '.join(unknown)}; have: {', '.join(models)}")
    Path(args.out_dir).mkdir(parents=True, exist_ok=True)

    rc: dict[str, int] = {}
    if not args.report_only:
        for n in names:
            rc[n] = run_one(n, args, extra)
    write_report(names, args, rc)
    sys.exit(1 if any(rc.values()) else 0)


if __name__ == "__main__":
    main()
