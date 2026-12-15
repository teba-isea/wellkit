"""End-to-end checks of local runs and selective disclosure."""

import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
from calendar import monthrange
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "tools" / "lab.py"
PRIVATE = "private-field-17"


def invoke(tmp_path, *args, code=0, lab=LAB) -> Any:
    result = subprocess.run(
        [sys.executable, "-I", str(lab), *args],
        env={**os.environ, "WELLKIT_LAB_HOME": str(tmp_path / PRIVATE)},
        cwd=tmp_path,
        text=True,
        check=False,
        capture_output=True,
        timeout=30,
    )
    assert result.returncode == code, result.stderr
    return json.loads(result.stdout) if code != 2 else result.stderr


def test_selective_export_of_installed_package(tmp_path):
    args = ("run", PRIVATE, "base", "--python", sys.executable)
    base = invoke(tmp_path, *args)
    runs = tmp_path / PRIVATE / PRIVATE / "runs"
    assert base["report"]["passed"]
    assert base["wall_seconds"] >= 0
    assert "already recorded" in invoke(tmp_path, *args, code=2)
    invoke(tmp_path, "run", PRIVATE, "chosen", "--python", sys.executable)
    invoke(tmp_path, "run", PRIVATE, PRIVATE, "--python", sys.executable)
    chosen = runs / "chosen.json"
    local = json.loads(chosen.read_text())
    local["notes"] = PRIVATE
    local["report"]["checks"][0]["comments"] = PRIVATE
    chosen.write_text(json.dumps(local))
    (runs / "notes.txt").write_text(PRIVATE)
    pair = (PRIVATE, "base", "chosen")
    evidence = invoke(tmp_path, "compare", *pair)
    path = tmp_path / "public.json"
    invoke(tmp_path, "export", *pair, "--output", str(path))
    assert evidence == json.loads(path.read_text())
    assert evidence["completed_runs"] == 3
    assert evidence["other_records"] == 0
    assert evidence["baseline_sha256"] == evidence["candidate_sha256"]
    assert evidence["candidate_passed"]
    assert evidence["outcome"] == "both_pass"
    assert PRIVATE not in path.read_text()
    assert str(tmp_path) not in path.read_text()
    invoke(tmp_path, "export", *pair, "--output", str(path), code=2)
    assert evidence == json.loads(path.read_text())
    local["report"]["checks"][0]["inputs"] = {"changed": 1}
    chosen.write_text(json.dumps(local))
    assert "incompatible" in invoke(tmp_path, "compare", *pair, code=2)


def test_export_counts_failed_comparable_trials_and_identifies_other_records(tmp_path):
    base = invoke(tmp_path, "run", "study", "base", "--python", sys.executable)
    invoke(tmp_path, "run", "study", "candidate", "--python", sys.executable)
    runs = tmp_path / PRIVATE / "study/runs"
    (runs / "notes.json").write_text("{invalid", encoding="utf-8")
    (runs / "nested.json").write_text("[" * 10_000 + "]" * 10_000, encoding="utf-8")
    changed = dict(base, evaluator_sha256="f" * 64)
    (runs / "other-evaluator.json").write_text(json.dumps(changed), encoding="utf-8")
    failed = base["report"]
    failed["checks"][0].update(observed=None, passed=False)
    failed["passed"] = False
    (runs / "failed.json").write_text(json.dumps(base), encoding="utf-8")
    evidence = invoke(tmp_path, "compare", "study", "base", "candidate")
    assert evidence["completed_runs"] == 3
    assert evidence["other_records"] == 3
    invalid = invoke(tmp_path, "compare", "study", "base", "nested", code=2)
    assert "error:" in invalid
    assert "Traceback" not in invalid
    failed["checks"][0]["abs_tol"] = -1
    (runs / "failed.json").write_text(json.dumps(base), encoding="utf-8")
    assert "nonnegative" in invoke(
        tmp_path, "compare", "study", "base", "failed", code=2
    )


def test_save_failed_measurement_but_refuse_changed_protocol(tmp_path):
    root = tmp_path / "checkout"
    lab = root / "tools" / "lab.py"
    evaluator = root / "evaluation" / "evaluate.py"
    lab.parent.mkdir(parents=True)
    evaluator.parent.mkdir()
    shutil.copyfile(LAB, lab)
    source = (ROOT / "evaluation" / "evaluate.py").read_text()
    evaluator.write_text(source)
    invoke(tmp_path, "run", "study", "base", "--python", sys.executable, lab=lab)
    failed = json.loads((tmp_path / PRIVATE / "study/runs/base.json").read_text())[
        "report"
    ]
    failed["checks"][0].update(observed=None, passed=False)
    failed["passed"] = False
    evaluator.write_text(f"print({json.dumps(failed)!r})\nraise SystemExit(1)\n")
    record = invoke(
        tmp_path, "run", "study", "failed", "--python", sys.executable, code=1, lab=lab
    )
    assert record["report"]["passed"] is False
    assert "incompatible" in invoke(
        tmp_path, "compare", "study", "base", "failed", code=2, lab=lab
    )


@pytest.mark.parametrize("study", ["../outside", ".", "/absolute"])
def test_reject_path_names(tmp_path, study):
    invoke(tmp_path, "run", study, "base", "--python", sys.executable, code=2)


def test_private_dca_reproduces_pilot_without_export(tmp_path):
    args = ("dca", PRIVATE, "pilot", "--pilot")
    assert invoke(tmp_path, *args) == {"series": 3, "records": 24, "failed": 0}
    study = tmp_path / PRIVATE / PRIVATE
    record = study / "dca/pilot.json"
    raw = record.read_bytes()
    data = json.loads(raw)
    assert data["wall_seconds"] >= 0
    assert data["process_cpu_seconds"] >= 0
    if os.name == "posix":
        assert stat.S_IMODE(record.stat().st_mode) & 0o077 == 0
    runs = data["records"]
    last = runs[-1]
    assert last["series"] == "step" and last["model"] == "hyp"
    assert last["fit"]["b"] == 0.5
    assert last["mae_bbl"] == pytest.approx(366.8141985311309, abs=1e-7)
    assert runs[-3]["mae_bbl"] == pytest.approx(272.636938711769, abs=1e-7)
    invoke(tmp_path, *args, code=2)
    assert record.read_bytes() == raw
    assert not (study / "runs").exists()


def test_private_dca_windows_reproduces_pilot(tmp_path):
    summary = invoke(tmp_path, "dca", PRIVATE, "windows", "--pilot", "--windows")
    assert summary == {"series": 3, "records": 45, "failed": 0}
    study = tmp_path / PRIVATE / PRIVATE
    data = json.loads((study / "dca/windows.json").read_text())
    assert data["protocol"] == "wellkit-dca-windows-v1"
    assert data["source"] == "pilot" and data["input_sha256"] is None
    assert data["summary"] == summary
    assert Counter(
        (row["series"], row["as_of"], row["policy"]) for row in data["records"]
    ) == {
        (series, cutoff, policy): 1
        for series in ("constant", "step", "exp")
        for cutoff in ("2023-06-30", "2023-12-31", "2024-06-30")
        for policy in ("naive", "exp", "exp6", "exp12", "select_window")
    }
    assert not (study / "runs").exists()


def test_dca_windows_requires_twelve_inner_training_months(tmp_path):
    args = ("dca", PRIVATE, "short", "--pilot", "--windows", "--first", "17")
    error = invoke(tmp_path, *args, code=2)
    assert "series 1: inner window comparison requires twelve months" in error
    assert not (tmp_path / PRIVATE / PRIVATE / "dca/short.json").exists()


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("--windows", "--operations"),
        ("--windows", "--uptime"),
        ("--operations", "--uptime"),
        ("--windows", "--selection"),
        ("--operations", "--selection"),
        ("--uptime", "--selection"),
    ],
)
def test_dca_policies_are_mutually_exclusive(tmp_path, first, second):
    args = ("dca", PRIVATE, "mixed", "--pilot", first, second)
    assert f"not allowed with argument {first}" in invoke(tmp_path, *args, code=2)
    assert not (tmp_path / PRIVATE / PRIVATE / "dca/mixed.json").exists()


def test_private_dca_operations_backtests_csv(tmp_path):
    path = tmp_path / "private.csv"
    lines = ["well,month,volume_bbl"]
    for i in range(36):
        month = f"{2022 + i // 12}-{1 + i % 12:02d}-01"
        lines.append(f"private-well,{month},{1000 * 0.98**i:.6f}")
    path.write_text("\n".join(lines), encoding="utf-8")
    summary = invoke(
        tmp_path,
        "dca",
        PRIVATE,
        "operations",
        "--input",
        str(path),
        "--operations",
        "--first",
        "24",
        "--horizon",
        "6",
        "--step",
        "6",
    )
    assert summary == {"series": 1, "records": 12, "failed": 0}
    study = tmp_path / PRIVATE / PRIVATE
    data = json.loads((study / "dca/operations.json").read_text())
    assert data["protocol"] == "wellkit-dca-operations-v1"
    assert data["source"] == "csv" and data["summary"] == summary
    assert data["split"] == {"first": 24, "horizon": 6, "step": 6}
    assert data["input_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    files = {
        name: hashlib.sha256((ROOT / "evaluation" / name).read_bytes()).hexdigest()
        for name in ("dca.py", "dca_operations.py", "dca_weighted.py")
    }
    assert data["evaluator_sha256"] == hashlib.sha256(
        json.dumps(files, sort_keys=True).encode()
    ).hexdigest()
    assert Counter(
        (row["series"], row["as_of"], row["policy"]) for row in data["records"]
    ) == {
        ("private-well", cutoff, policy): 1
        for cutoff in ("2023-12-31", "2024-06-30")
        for policy in ("naive", "exp", "restart", "segment", "weighted", "blend")
    }
    assert not (study / "runs").exists()


def test_private_dca_uptime_backtests_csv(tmp_path):
    path = tmp_path / "private.csv"
    lines = ["well,month,volume_bbl,on_stream_hours"]
    for i in range(36):
        month = f"{2022 + i // 12}-{1 + i % 12:02d}-01"
        hours = 360 + 120 * (i % 2)
        lines.append(f"private-well,{month},{2 * hours},{hours}")
    path.write_text("\n".join(lines), encoding="utf-8")
    summary = invoke(
        tmp_path,
        "dca",
        PRIVATE,
        "uptime",
        "--input",
        str(path),
        "--uptime",
        "--first",
        "24",
        "--step",
        "6",
        "--horizon",
        "6",
    )
    assert summary == {"series": 1, "records": 8, "failed": 0}
    study = tmp_path / PRIVATE / PRIVATE
    data = json.loads((study / "dca/uptime.json").read_text())
    assert data["protocol"] == "wellkit-dca-uptime-v1"
    assert data["source"] == "csv" and data["summary"] == summary
    assert data["split"] == {"first": 24, "horizon": 6, "step": 6}
    assert data["input_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    files = {
        name: hashlib.sha256((ROOT / "evaluation" / name).read_bytes()).hexdigest()
        for name in ("dca.py", "dca_uptime.py")
    }
    assert data["evaluator_sha256"] == hashlib.sha256(
        json.dumps(files, sort_keys=True).encode()
    ).hexdigest()
    assert Counter(
        (row["series"], row["as_of"], row["policy"]) for row in data["records"]
    ) == {
        ("private-well", cutoff, policy): 1
        for cutoff in ("2023-12-31", "2024-06-30")
        for policy in ("naive", "exp", "matched", "uptime")
    }
    assert not (study / "runs").exists()


def test_dca_uptime_rejects_negative_hours(tmp_path):
    path = tmp_path / "invalid.csv"
    path.write_text(
        "well,month,volume_bbl,on_stream_hours\nprivate-well,2022-01-01,720,-1\n",
        encoding="utf-8",
    )
    error = invoke(
        tmp_path, "dca", PRIVATE, "bad", "--input", str(path), "--uptime", code=2
    )
    assert "hours" in error.lower()
    assert "private-well" not in error
    assert not (tmp_path / PRIVATE / PRIVATE / "dca/bad.json").exists()


def test_private_dca_selection_backtests_csv(tmp_path):
    path = tmp_path / "private.csv"
    lines = ["well,month,volume_bbl"]
    for year in range(2022, 2025):
        for month in range(1, 13):
            volume = 100 * monthrange(year, month)[1]
            lines.append(f"private-well,{year}-{month:02d}-01,{volume}")
    path.write_text("\n".join(lines), encoding="utf-8")
    args = ("dca", PRIVATE, "selection", "--input", str(path), "--selection")
    summary = invoke(
        tmp_path, *args, "--first", "24", "--horizon", "6", "--step", "6", code=1
    )
    assert summary == {"series": 1, "records": 12, "failed": 2}
    study = tmp_path / PRIVATE / PRIVATE
    data = json.loads((study / "dca/selection.json").read_text())
    assert data["protocol"] == "wellkit-dca-selection-v1"
    assert data["source"] == "csv" and data["summary"] == summary
    assert data["split"] == {"first": 24, "horizon": 6, "step": 6}
    assert data["input_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    files = {
        name: hashlib.sha256((ROOT / "evaluation" / name).read_bytes()).hexdigest()
        for name in ("dca.py", "dca_selection.py")
    }
    assert (
        data["evaluator_sha256"]
        == hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    )
    records = data["records"]
    cutoffs = ("2023-12-31", "2024-06-30")
    assert Counter((row["series"], row["as_of"], row["policy"]) for row in records) == {
        ("private-well", cutoff, policy): 1
        for cutoff in cutoffs
        for policy in ("naive", "exp", "hyp", "select", "selective", "fallback")
    }
    for cutoff in cutoffs:
        policies = {row["policy"]: row for row in records if row["as_of"] == cutoff}
        assert policies["selective"]["status"] == "abstained"
        assert policies["selective"]["predicted_bbl"] is None
        fallback = policies["fallback"]
        assert fallback["status"] == "ok"
        assert fallback["model"] == "naive"
        assert fallback["predicted_bbl"] == policies["naive"]["predicted_bbl"]
    assert not (study / "runs").exists()


@pytest.mark.parametrize("horizon", [5, 6])
def test_dca_selection_requires_twelve_training_months_before_two_horizons(
    tmp_path, horizon
):
    args = ("dca", PRIVATE, "short", "--pilot", "--selection")
    split = ("--first", str(11 + 2 * horizon), "--horizon", str(horizon))
    error = invoke(tmp_path, *args, *split, code=2)
    assert "series 1" in error
    assert not (tmp_path / PRIVATE / PRIVATE / "dca/short.json").exists()


@pytest.mark.parametrize(
    "policy", ["--windows", "--operations", "--uptime", "--selection"]
)
def test_dca_comparison_is_mutually_exclusive(tmp_path, policy):
    args = ("dca", PRIVATE, "mixed", "--pilot", policy)
    error = invoke(
        tmp_path, *args, "--compare-at", "2024-04-30", "--lag-months", "0", code=2
    )
    assert f"not allowed with argument {policy}" in error
    assert not (tmp_path / PRIVATE / PRIVATE / "dca/mixed.json").exists()


@pytest.mark.parametrize(
    ("flags", "message"),
    [
        (("--compare-at", "2024-04-30"), "requires --lag-months"),
        (("--compare-at", "2024-04-30", "--lag-months", "-1"), "nonnegative integer"),
        (("--compare-at", "2024-04-30", "--lag-months", "1.5"), "invalid int value"),
        (("--compare-at", "2024-04-30", "--lag-months", "0", "--first=18"), "--first"),
        (("--compare-at", "2024-04-30", "--lag-months", "0", "--step=6"), "--step"),
        (("--lag-months", "0"), "--lag-months requires --compare-at"),
    ],
)
def test_dca_comparison_rejects_invalid_options(tmp_path, flags, message):
    error = invoke(tmp_path, "dca", PRIVATE, "bad", "--pilot", *flags, code=2)
    assert message in error.splitlines()[-1]
    assert not (tmp_path / PRIVATE / PRIVATE / "dca/bad.json").exists()


def test_private_dca_comparison_backtests_csv(tmp_path):
    path = tmp_path / "private.csv"
    path.write_text(
        "well,month,volume_bbl\n"
        "private-well,2024-01-01,310\n"
        "private-well,2024-02-01,290\n"
        "private-well,2024-03-01,310\n"
        "private-well,2024-04-01,300\n"
        "private-well,2024-05-01,310\n"
        "private-well,2024-06-01,300\n",
        encoding="utf-8",
    )
    april, may = "2024-04-30", "2024-05-31"
    summary = invoke(
        tmp_path,
        "dca",
        PRIVATE,
        "comparison",
        "--input",
        str(path),
        "--compare-at",
        april,
        "--compare-at",
        may,
        "--lag-months",
        "1",
        "--horizon",
        "2",
        code=1,
    )
    assert summary == {"series": 1, "records": 6, "failed": 0, "unscored": 3}
    study = tmp_path / PRIVATE / PRIVATE
    data = json.loads((study / "dca/comparison.json").read_text())
    assert data["protocol"] == "wellkit-dca-comparison-v1"
    assert data["source"] == "csv" and data["summary"] == summary
    assert data["split"] == {"issued_on": [april, may], "lag_months": 1, "horizon": 2}
    assert data["input_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    files = {
        name: hashlib.sha256((ROOT / "evaluation" / name).read_bytes()).hexdigest()
        for name in ("dca.py", "dca_comparison.py")
    }
    assert (
        data["evaluator_sha256"]
        == hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    )
    records = data["records"]
    assert [row["issued_on"] for row in records] == [april] * 3 + [may] * 3
    assert Counter(
        (row["series"], row["issued_on"], row["policy"]) for row in records
    ) == {
        ("private-well", issued_on, policy): 1
        for issued_on in (april, may)
        for policy in ("exp", "rescaled", "naive")
    }
    for row in records[:3]:
        assert row["status"] == "ok" and row["as_of"] == "2024-03-31"
        assert row["target_months"] == [may, "2024-06-30"]
        assert row["actual_bbl"] == [310, 300]
        assert row["predicted_bbl"] == pytest.approx([310, 300])
    for row in records[3:]:
        assert row["status"] == "incomplete_target" and row["as_of"] == april
        assert row["target_months"] == ["2024-06-30", "2024-07-31"]
        assert row["actual_bbl"] == [300, None]
        assert row["predicted_bbl"] == pytest.approx([300, 310])
    assert not (study / "runs").exists()


def test_comparison_pilot_counts_forecasts_without_complete_follow_up(tmp_path):
    args = (
        "dca",
        PRIVATE,
        "delayed",
        "--pilot",
        "--compare-at",
        "2023-12-31",
        "--compare-at",
        "2024-06-30",
        "--lag-months",
        "2",
    )
    assert invoke(tmp_path, *args, code=1) == {
        "series": 4,
        "records": 24,
        "failed": 0,
        "unscored": 3,
    }
    report = tmp_path / PRIVATE / PRIVATE / "dca/delayed.json"
    raw = report.read_bytes()
    records = json.loads(raw)["records"]
    incomplete = [r for r in records if r["status"] == "incomplete_target"]
    assert len(incomplete) == 3
    for r in incomplete:
        assert r["series"] == "incomplete" and r["issued_on"] == "2024-06-30"
        assert r["actual_bbl"] == [None, None, 3000, None, None, None]
        assert r["mae_bbl"] is r["bias_bbl"] is None
    # Persistence is exact after the synthetic step to a constant 60 bbl/d.
    stable = [r for r in records if r["series"] == "step" and r["policy"] == "naive"]
    assert len(stable) == 2 and all(r["mae_bbl"] < 1e-10 for r in stable)
    invoke(tmp_path, *args, code=2)
    assert report.read_bytes() == raw


@pytest.mark.parametrize(
    ("flags", "protocol", "records", "failed", "selection"),
    [
        ((), "wellkit-dca-v1", 8, 3, "select"),
        (("--windows",), "wellkit-dca-windows-v1", 10, 4, "select_window"),
    ],
)
def test_csv_series_are_isolated_and_failed_fits_are_counted(
    tmp_path, flags, protocol, records, failed, selection
):
    path = tmp_path / "private.csv"
    lines = ["well,month,volume_bbl"]
    for i in range(24):
        month = f"{2022 + i // 12}-{1 + i % 12:02d}-01"
        lines.extend([f"A,{month},300", f"B,{month},0"])
    path.write_text("\n".join(lines))
    args = ("dca", PRIVATE, "field", "--input", str(path))
    summary = invoke(tmp_path, *args, *flags, code=1)
    assert summary == {"series": 2, "records": records, "failed": failed}
    folder = tmp_path / PRIVATE / PRIVATE / "dca"
    data = json.loads((folder / "field.json").read_text())
    assert data["protocol"] == protocol and data["source"] == "csv"
    assert data["input_sha256"] and data["package_sha256"]
    assert data["evaluator_sha256"] == hashlib.sha256(
        (ROOT / "evaluation" / "dca.py").read_bytes()
    ).hexdigest()
    assert data["records"][0]["actual_bbl"] == [300] * 6
    last = data["records"][-1]
    assert last["series"] == "B" and last["actual_bbl"] == [0] * 6
    assert last["policy"] == selection and last["status"] == "selection_failed"
    assert last["fit"] is None and last["predicted_bbl"] is None
    names = ("exp", "exp12", "exp6") if flags else ("exp", "hyp")
    failures = {
        row["policy"]: row for row in data["records"] if row["status"] == "fit_failed"
    }
    assert set(failures) == set(names)
    for row in failures.values():
        assert row["series"] == "B" and row["error_code"] == "measured_zero"
        assert row["mae_bbl"] is None and row["bias_bbl"] is None
    assert last.get("error_code") is None
    assert last["validation_error_codes"] == dict.fromkeys(names, "measured_zero")
    path.write_text("\n".join(lines + [lines[1]]))
    assert "series 1" in invoke(
        tmp_path, "dca", PRIVATE, "bad", "--input", str(path), *flags, code=2
    )
    assert not (folder / "bad.json").exists()
