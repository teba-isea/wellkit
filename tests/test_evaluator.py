"""Use the installed wheel, with the evaluator outside the candidate package."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

EVALUATOR = Path(__file__).resolve().parents[1] / "evaluation" / "evaluate.py"


def run_evaluator(tmp_path, *args):
    return subprocess.run(
        [sys.executable, "-I", *args, str(EVALUATOR)],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_installed_public_contracts(tmp_path):
    result = run_evaluator(tmp_path)
    assert result.returncode == 0, result.stderr or result.stdout
    report = json.loads(result.stdout)
    assert report["passed"]
    checks = {case["id"]: case for case in report["checks"]}
    assert len(checks) == len(report["checks"])
    assert {key.split(".")[0] for key in checks} >= {
        "decline",
        "production",
        "typewell",
        "series",
        "spatial",
        "patterns",
        "sweep",
        "fluids",
        "reservoir",
    }
    assert all(case["passed"] for case in checks.values())
    assert checks["reservoir.cumulative_m3.2"]["observed"] == pytest.approx(75)
    assert checks["spatial.idw.2.3"]["expected"] == 1
    assert checks["production.fit_wape"]["observed"] == pytest.approx(160 / 1380)
    assert checks["production.persistence_wape"]["observed"] == pytest.approx(450 / 1380)
    assert checks["production.rejection_rate"]["observed"] == 0.5


# Perturb the public argument before the real interpolation, irrespective of how
# the wheel implements IDW. Each mutation preserves the preceding coarser cases.
MUTANT = """
import runpy, sys
from dataclasses import replace
from wellkit import spatial

original = spatial.interpolate
def interpolate(samples, target, method):
    if isinstance(method, spatial.IDW):
        mode = sys.argv[1]
        if mode == "exception":
            raise ValueError("private diagnostic")
        power = method.power
        if mode == "truncate":
            power = int(power)
        else:
            resolution = int(mode)
            power = round(power * resolution) / resolution
        method = replace(method, power=power)
    return original(samples, target, method)

spatial.interpolate = interpolate
runpy.run_path(sys.argv[2], run_name="__main__")
"""


@pytest.mark.parametrize(
    ("mode", "first_failure"),
    [
        ("truncate", "spatial.idw.2.3"),
        ("2", "spatial.idw.4.5"),
        ("4", "spatial.idw.8.9"),
        ("exception", "spatial.idw.1.1"),
    ],
)
def test_rejects_defective_candidate(tmp_path, mode, first_failure):
    result = run_evaluator(tmp_path, "-c", MUTANT, mode)
    assert result.returncode == 1, result.stderr
    report = json.loads(result.stdout)
    assert not report["passed"]
    failed = [case for case in report["checks"] if not case["passed"]]
    assert failed[0]["id"] == first_failure
    assert all(case["id"].startswith("spatial.idw.") for case in failed)
    if mode == "exception":
        assert failed[0]["observed"] is None
        assert "private diagnostic" not in result.stdout
    else:
        assert failed[0]["observed"] is not None
        assert failed[0]["observed"] != pytest.approx(failed[0]["expected"])
