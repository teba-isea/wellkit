"""Run the repository's scientific evaluator and selectively export a comparison."""

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVALUATOR = ROOT / "evaluation" / "evaluate.py"


def label(value):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", value):
        raise argparse.ArgumentTypeError("use a simple study or run name")
    return value


def digest(data):
    return hashlib.sha256(data).hexdigest()


def save(path, data):
    """Publish complete records only. A concurrent writer cannot replace a run."""
    payload = json.dumps(data, indent=2, allow_nan=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        staged = Path(temp) / "record"
        staged.write_text(payload, encoding="utf-8")
        staged.chmod(0o600)
        os.link(staged, path)


def installed_package(python, timeout):
    # Hash what this interpreter imports, including editable changes between runs.
    probe = (
        "import sys, wellkit; print(sys.version.split()[0]); print(wellkit.__file__)"
    )
    version, module = subprocess.check_output(
        [python, "-I", "-c", probe], text=True, timeout=timeout
    ).splitlines()
    directory = Path(module).resolve().parent
    files = {
        path.relative_to(directory).as_posix(): digest(path.read_bytes())
        for path in sorted(directory.rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts
    }
    return version, digest(json.dumps(files, sort_keys=True).encode())


def validate(report):
    """Check the public protocol at the process and saved-record boundaries."""
    if report["protocol"] != "wellkit-public-v1" or not report["checks"]:
        raise ValueError("unknown or empty protocol")
    results = {}
    for case in report["checks"]:
        name = case["id"]
        if name in results or not re.fullmatch(r"[a-z][a-z0-9_.-]+", name):
            raise ValueError("invalid or duplicate check")
        observed = case["observed"]
        for key in ("expected", "observed", "rel_tol", "abs_tol"):
            value = case[key]
            if value is None and key == "observed":
                continue
            if (
                value is None
                or type(value) not in (float, int)
                or not math.isfinite(value)
            ):
                raise ValueError("invalid measurement")
            if key in ("rel_tol", "abs_tol") and value < 0:
                raise ValueError("tolerances must be nonnegative")
        results[name] = observed is not None and math.isclose(
            observed, case["expected"], rel_tol=case["rel_tol"], abs_tol=case["abs_tol"]
        )
        if not isinstance(case["inputs"], dict):
            raise TypeError("invalid case inputs")
        if results[name] is not case["passed"]:
            raise ValueError("inconsistent check outcome")
    if report["passed"] is not all(results.values()):
        raise ValueError("inconsistent evaluation outcome")


def run(args, directory):
    if args.timeout <= 0:
        raise ValueError("timeout must be positive")
    path = directory / (args.run + ".json")
    if path.exists():
        raise ValueError("run already recorded, choose another name")
    evaluator_hash = digest(EVALUATOR.read_bytes())
    started = time.monotonic()
    deadline = started + args.timeout
    version, package_hash = installed_package(args.python, args.timeout)
    result = subprocess.run(
        [args.python, "-I", str(EVALUATOR)],
        check=False,
        capture_output=True,
        text=True,
        timeout=deadline - time.monotonic(),
    )
    report = json.loads(result.stdout)
    validate(report)
    if result.returncode != int(not report["passed"]):
        raise ValueError("unexpected evaluator exit status")
    if installed_package(args.python, deadline - time.monotonic()) != (
        version,
        package_hash,
    ):
        raise ValueError("installed package changed during run")
    if digest(EVALUATOR.read_bytes()) != evaluator_hash:
        raise ValueError("evaluator changed during run")
    record = {
        "python": version,
        "package_sha256": package_hash,
        "evaluator_sha256": evaluator_hash,
        "timeout_seconds": args.timeout,
        "wall_seconds": time.monotonic() - started,
        "report": report,
    }
    save(path, record)
    print(json.dumps(record, allow_nan=False))
    return result.returncode


def _load_run(path):
    record = json.loads(path.read_text(encoding="utf-8"))
    validate(record["report"])
    for key in ("package_sha256", "evaluator_sha256"):
        if not re.fullmatch(r"[a-f0-9]{64}", record[key]):
            raise ValueError("invalid fingerprint")
    if not re.fullmatch(r"\d+\.\d+\.\d+", record["python"]):
        raise ValueError("invalid Python version")
    return record


def _definitions(record):
    keys = ("id", "inputs", "expected", "rel_tol", "abs_tol")
    return [tuple(case[key] for key in keys) for case in record["report"]["checks"]]


def _count_runs(directory, base):
    """Count successes and failures evaluated with the selected protocol."""
    definitions = _definitions(base)
    comparable = other = 0
    for path in directory.glob("*.json"):
        if not path.is_file():
            continue
        try:
            record = _load_run(path)
            matches = (
                record["evaluator_sha256"] == base["evaluator_sha256"]
                and record["python"] == base["python"]
                and _definitions(record) == definitions
            )
        except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
            matches = False
        if matches:
            comparable += 1
        else:
            other += 1
    return comparable, other


def compare(args, directory):
    if args.command == "export" and args.output.resolve().is_relative_to(directory):
        raise ValueError("keep exports outside the run history")
    if args.baseline == args.candidate:
        raise ValueError("select two different runs")
    base, candidate = [
        _load_run(directory / (name + ".json"))
        for name in (args.baseline, args.candidate)
    ]
    if any(base[k] != candidate[k] for k in ("evaluator_sha256", "python")):
        raise ValueError("incompatible evaluator or Python version")
    if _definitions(base) != _definitions(candidate):
        raise ValueError("incompatible check definitions")

    # Only numeric observations leave the lab. Check indices refer to the pinned
    # evaluator in execution order, regardless of any local names or annotations.
    checks = []
    for a, b in zip(
        base["report"]["checks"], candidate["report"]["checks"], strict=True
    ):
        checks.append(
            {
                "expected": a["expected"],
                "rel_tol": a["rel_tol"],
                "abs_tol": a["abs_tol"],
                "baseline": a["observed"],
                "candidate": b["observed"],
            }
        )
    if candidate["report"]["passed"]:
        outcome = (
            "both_pass" if base["report"]["passed"] else "candidate_restores_checks"
        )
    else:
        outcome = "candidate_failed"
    completed, other = _count_runs(directory, base)
    evidence = {
        "outcome": outcome,
        "protocol": base["report"]["protocol"],
        "evaluator_sha256": base["evaluator_sha256"],
        "python": base["python"],
        "selection": "manual",
        "completed_runs": completed,
        "other_records": other,
        "baseline_sha256": base["package_sha256"],
        "candidate_sha256": candidate["package_sha256"],
        "baseline_passed": base["report"]["passed"],
        "candidate_passed": candidate["report"]["passed"],
        "checks": checks,
    }
    if args.command == "export":
        save(args.output, evidence)
    print(json.dumps(evidence, allow_nan=False))


def dca_study(args, directory):
    """Keep per-series measurements out of the public protocol and export path."""
    import runpy
    import sys

    started = time.monotonic()
    cpu_started = time.process_time()
    engine = ROOT / "evaluation" / "dca.py"
    comparison = args.compare_at is not None
    if comparison or args.operations or args.uptime or args.selection:
        if comparison:
            mode = "comparison"
        elif args.operations:
            mode = "operations"
        elif args.uptime:
            mode = "uptime"
        else:
            mode = "selection"
        engine = engine.with_name(f"dca_{mode}.py")
        sources = [engine.with_name("dca.py"), engine]
        if args.operations:
            sources.append(engine.with_name("dca_weighted.py"))
        files = {path.name: digest(path.read_bytes()) for path in sources}
        evaluator_hash = digest(json.dumps(files, sort_keys=True).encode())
        protocol = f"wellkit-dca-{mode}-v1"
    else:
        evaluator_hash = digest(engine.read_bytes())
        protocol = "wellkit-dca-windows-v1" if args.windows else "wellkit-dca-v1"
    python, package = installed_package(sys.executable, 60)
    methods = runpy.run_path(str(engine))
    raw = None if args.pilot else args.input.read_bytes()
    pilot = methods["window_pilot" if args.windows else "pilot"]
    backtest = methods["backtest_windows" if args.windows else "backtest"]
    series = pilot() if raw is None else methods["read_csv"](raw)
    if comparison:
        split = {
            "issued_on": args.compare_at,
            "lag_months": args.lag_months,
            "horizon": args.horizon,
        }
    else:
        split = {"first": args.first, "horizon": args.horizon, "step": args.step}
    records = []
    for index, (key, history) in enumerate(series.items(), 1):
        try:
            runs = backtest(history, **split)
        except ValueError as exc:
            raise ValueError(f"series {index}: {exc}") from exc
        records.extend(dict(row, series=key) for row in runs)
    failed_or_unscored = sum(row["status"] != "ok" for row in records)
    unscored = 0
    if comparison:
        unscored = sum(row["status"] == "incomplete_target" for row in records)
    summary = {
        "series": len(series),
        "records": len(records),
        "failed": failed_or_unscored - unscored,
    }
    if comparison:
        summary["unscored"] = unscored
    report = {
        "protocol": protocol,
        "python": python,
        "package_sha256": package,
        "evaluator_sha256": evaluator_hash,
        "input_sha256": None if raw is None else digest(raw),
        "source": "pilot" if raw is None else "csv",
        "split": split,
        "wall_seconds": time.monotonic() - started,
        "process_cpu_seconds": time.process_time() - cpu_started,
        "summary": summary,
        "records": records,
    }
    save(directory / (args.run + ".json"), report)
    print(json.dumps(summary))
    return int(failed_or_unscored > 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True, dest="command")
    start = sub.add_parser("run", help="evaluate one installation and save its report")
    start.add_argument("study", type=label)
    start.add_argument("run", type=label)
    start.add_argument("--python", required=True, help="Python with Wellkit installed")
    start.add_argument("--timeout", type=int, default=60, help="seconds per run")
    for action in ("compare", "export"):
        command = sub.add_parser(action)
        command.add_argument("study", type=label)
        command.add_argument("baseline", type=label)
        command.add_argument("candidate", type=label)
        if action == "export":
            command.add_argument("--output", required=True, type=Path)
    dca = sub.add_parser("dca", help="backtest monthly oil volumes with this Python")
    dca.add_argument("study", type=label)
    dca.add_argument("run", type=label)
    source = dca.add_mutually_exclusive_group(required=True)
    source.add_argument("--pilot", action="store_true", help="synthetic DCA controls")
    source.add_argument(
        "--input",
        type=Path,
        help="CSV with well,month,volume_bbl. With --uptime, use "
        "well,month,volume_bbl,on_stream_hours. With --compare-at, "
        "available_on is an optional fourth column.",
    )
    policy = dca.add_mutually_exclusive_group()
    policy.add_argument(
        "--windows", action="store_true", help="compare exponential fit windows"
    )
    policy.add_argument(
        "--operations", action="store_true", help="compare operations-aware policies"
    )
    policy.add_argument(
        "--uptime", action="store_true", help="compare policies using on-stream hours"
    )
    policy.add_argument(
        "--selection", action="store_true", help="compare selective forecast policies"
    )
    policy.add_argument(
        "--compare-at",
        action="append",
        metavar="YYYY-MM-DD",
        help="compare forecasts at this issue month-end (repeatable)",
    )
    dca.add_argument(
        "--lag-months",
        type=int,
        help="nonnegative reporting lag in months (required with --compare-at)",
    )
    dca.add_argument(
        "--first",
        type=int,
        help="initial months (selection: 12 + twice the horizon, otherwise 18)",
    )
    dca.add_argument("--horizon", type=int, default=6, help="forecast length in months")
    dca.add_argument("--step", type=int, help="months between cutoffs (default: 6)")
    args = parser.parse_args()
    if args.command == "dca":
        if args.compare_at is not None:
            if args.lag_months is None or args.lag_months < 0:
                dca.error(
                    "--compare-at requires --lag-months with a nonnegative integer"
                )
            if args.first is not None or args.step is not None:
                dca.error("--compare-at cannot be used with --first or --step")
        else:
            if args.lag_months is not None:
                dca.error("--lag-months requires --compare-at")
            if args.first is None:
                args.first = 12 + 2 * args.horizon if args.selection else 18
            if args.step is None:
                args.step = 6
    home = Path(os.environ.get("WELLKIT_LAB_HOME", "~/.wellkit/lab")).expanduser()
    folder = "dca" if args.command == "dca" else "runs"
    directory = (home / args.study / folder).resolve()
    if directory.is_relative_to(ROOT):
        parser.error("keep local studies outside the repository")
    try:
        if args.command == "dca":
            return dca_study(args, directory)
        if args.command == "run":
            return run(args, directory)
        compare(args, directory)
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        OverflowError,
        RecursionError,
        subprocess.SubprocessError,
    ) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
