"""End-to-end checks of local runs and selective disclosure."""

import json
import os
import shutil
import subprocess
import sys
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
    runs = json.loads(raw)["records"]
    last = runs[-1]
    assert last["series"] == "step" and last["model"] == "hyp"
    assert last["fit"]["b"] == 0.5
    assert last["mae_bbl"] == pytest.approx(366.8141985311309, abs=1e-7)
    assert runs[-3]["mae_bbl"] == pytest.approx(272.636938711769, abs=1e-7)
    invoke(tmp_path, *args, code=2)
    assert record.read_bytes() == raw
    assert not (study / "runs").exists()


def test_csv_series_are_isolated_and_failed_fits_are_counted(tmp_path):
    path = tmp_path / "private.csv"
    lines = ["well,month,volume_bbl"]
    for i in range(24):
        month = f"{2022 + i // 12}-{1 + i % 12:02d}-01"
        lines.extend([f"A,{month},300", f"B,{month},0"])
    path.write_text("\n".join(lines))
    args = ("dca", PRIVATE, "field", "--input", str(path))
    summary = invoke(tmp_path, *args, code=1)
    assert summary == {"series": 2, "records": 8, "failed": 3}
    folder = tmp_path / PRIVATE / PRIVATE / "dca"
    data = json.loads((folder / "field.json").read_text())
    assert data["input_sha256"] and data["package_sha256"] and data["evaluator_sha256"]
    assert data["records"][0]["actual_bbl"] == [300] * 6
    assert data["records"][-1]["actual_bbl"] == [0] * 6
    assert data["records"][-1]["fit"] is None
    path.write_text("\n".join(lines + [lines[1]]))
    assert "series 1" in invoke(
        tmp_path, "dca", PRIVATE, "bad", "--input", str(path), code=2
    )
    assert not (folder / "bad.json").exists()
