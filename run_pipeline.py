"""Run the whole FinOpsFlow pipeline, step by step, from one command.

    python run_pipeline.py                 everything, from the raw CSVs to the alerts
    python run_pipeline.py --list          show the steps and exit
    python run_pipeline.py --fast          skip the slow 10M-row steps (reuse what is already loaded)
    python run_pipeline.py --from dbt      start at a step (for example after a failure)
    python run_pipeline.py --only detect alert
    python run_pipeline.py --skip export
    python run_pipeline.py --dry-run       the alert step shows messages instead of sending them

Any other option (for example --max-messages 3) is passed on to the alert step.
The run stops at the first step that fails and says how to continue from there.
Run it from the project root with the virtual environment active.
"""
import argparse
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW_FILES = ["finopsflow_cloud_billing_large_raw.csv", "focus_sample_10000.csv"]
SLOW_STEPS = ["scale", "load-large", "normalize", "load-focus"]


@dataclass
class Step:
    name: str
    title: str
    command: list
    cwd: Path
    needs_dbt: bool = False


def find_dbt():
    """The dbt program next to this Python (the virtual environment), or on the PATH."""
    exe = "dbt.exe" if os.name == "nt" else "dbt"
    beside = Path(sys.executable).parent / exe
    return str(beside) if beside.exists() else shutil.which("dbt")


def build_steps(python=None, dbt=None, alert_args=(), root=ROOT):
    """All steps in pipeline order."""
    python = python or sys.executable
    dbt = dbt or find_dbt() or "dbt"
    dbt_dir = root / "dbt_project"
    steps = [
        Step("clean", "Clean the raw billing data", [python, "ingestion/clean_raw.py"], root),
        Step("load", "Load the cleaned data and the FOCUS sample into DuckDB", [python, "db/load_data.py"], root),
        Step("scale", "Generate the 10M-row dataset", [python, "ingestion/generate_scaled_data.py"], root),
        Step("load-large", "Load the 10M rows", [python, "db/load_large.py"], root),
        Step("normalize", "Normalize the 10M rows to FOCUS",
             [python, "focus/normalizer.py", "--source", "data/processed/billing_10m",
              "--out", "data/processed/focus_billing_10m.parquet"], root),
        Step("load-focus", "Load the FOCUS table and reconcile it", [python, "db/load_focus.py"], root),
        Step("dau", "Generate the Daily Active Users data", [python, "ingestion/generate_dau.py"], root),
        Step("dbt-base", "Build the dbt models the anomaly step needs",
             [dbt, "run", "--select", "+daily_cost_by_account_service"], dbt_dir, needs_dbt=True),
        Step("inject", "Inject known anomalies into a copy of the data", [python, "anomaly/inject_anomalies.py"], root),
        Step("dbt", "Build all dbt models and run the tests", [dbt, "build"], dbt_dir, needs_dbt=True),
        Step("detect", "Detect anomalies with the Isolation Forest", [python, "anomaly/detect.py"], root),
        Step("alert", "Group alerts into incidents and notify", [python, "anomaly/alert.py", *alert_args], root),
    ]
    if (root / "dashboard" / "export_data.py").exists():
        steps.append(Step("export", "Export the dashboard data", [python, "dashboard/export_data.py"], root))
    return steps


def select_steps(steps, only=None, start=None, skip=(), fast=False):
    """Choose which steps to run, always in pipeline order."""
    names = [s.name for s in steps]
    for group in (only or [], [start] if start else [], skip):
        for name in group:
            if name not in names:
                raise ValueError(f"unknown step {name!r}. Steps: {', '.join(names)}")
    chosen = list(steps)
    if only:
        chosen = [s for s in chosen if s.name in only]
    elif start:
        chosen = chosen[names.index(start):]
    removed = set(skip) | (set(SLOW_STEPS) if fast else set())
    return [s for s in chosen if s.name not in removed]


def preflight(steps, root=ROOT):
    """Problems that would make the run fail, found before anything starts."""
    problems = []
    if steps and steps[0].name == "clean":
        missing = [f for f in RAW_FILES if not (root / "data" / "raw" / f).exists()]
        if missing:
            problems.append(f"missing in data/raw/: {', '.join(missing)}")
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--list", action="store_true", help="show the steps and exit")
    parser.add_argument("--fast", action="store_true", help=f"skip {', '.join(SLOW_STEPS)}")
    parser.add_argument("--from", dest="start", help="start at this step")
    parser.add_argument("--only", nargs="+", help="run only these steps")
    parser.add_argument("--skip", nargs="+", default=[], help="leave these steps out")
    parser.add_argument("--dry-run", action="store_true", help="alert step: show messages, send nothing")
    args, alert_args = parser.parse_known_args(argv)
    if args.dry_run:
        alert_args.append("--dry-run")

    all_steps = build_steps(alert_args=alert_args)
    try:
        steps = select_steps(all_steps, args.only, args.start, args.skip, args.fast)
    except ValueError as error:
        raise SystemExit(f"Error: {error}")

    if args.list:
        for number, step in enumerate(all_steps, start=1):
            print(f"{number:>2}. {step.name:<11} {step.title}")
        return 0
    if not steps:
        raise SystemExit("Nothing to run.")

    problems = preflight(steps)
    if problems:
        raise SystemExit("Cannot start:\n  " + "\n  ".join(problems))
    if any(s.needs_dbt for s in steps) and find_dbt() is None:
        raise SystemExit("dbt was not found. Activate the virtual environment and run: pip install -r requirements.txt")

    results, started = [], time.time()
    for number, step in enumerate(steps, start=1):
        print(f"\n[{number}/{len(steps)}] {step.name}: {step.title}", flush=True)
        began = time.time()
        code = subprocess.run(step.command, cwd=step.cwd).returncode
        results.append((step.name, time.time() - began, code == 0))
        if code != 0:
            print(f"\nStep '{step.name}' failed (exit code {code}). Fix it, then continue with:\n"
                  f"    python run_pipeline.py --from {step.name}")
            break

    print("\nSummary")
    for name, seconds, ok in results:
        print(f"  {'ok    ' if ok else 'FAILED'} {name:<11} {seconds:>6.1f}s")
    done = all(ok for _, _, ok in results) and len(results) == len(steps)
    print(f"\n{'Pipeline finished' if done else 'Pipeline stopped'} in {time.time() - started:.0f}s")
    return 0 if done else 1


if __name__ == "__main__":
    sys.exit(main())
