"""Exercise the frozen independent 5AC checks through the public API."""

from pathlib import Path
from runpy import run_path

import pytest


CHECKS = run_path(str(Path(__file__).resolve().parents[1] / "evaluation" /
                      "evaluate_historical_rate_window.py"))


@pytest.mark.parametrize("check", [
    "check_window", "check_leakage", "check_objective", "check_rejections_and_attempts",
    "check_late_windows", "check_plateau_and_controls",
    "check_bounded_optima", "check_bound_reporting", "check_gap", "check_sparse_weights", "check_dogbox_stalls",
])
def test_historical_rate_window(check):
    CHECKS[check]()
