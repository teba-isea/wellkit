"""Dependency-free checks for DCA-007 storage and exponential diagnostics."""

from math import log
from pathlib import Path
from runpy import run_path

import pytest

engine = run_path(
    str(Path(__file__).resolve().parents[1] / "evaluation/dca_boundary.py")
)
Mode = engine["Mode"]
state = engine["state"]


def test_single_mode_recovers_exact_exponential():
    row = state((Mode(1, 2),), 2, log(2))
    assert row.rate == pytest.approx(1)
    assert row.cumulative == pytest.approx(1)
    assert row.rate_residual == row.slope_residual == 0


def test_negligible_rate_term_can_still_distort_the_decline():
    # At t=ln(2), q=1 + 1/128, but -q' = 1 + 8/128.
    row = state((Mode(1, 2), Mode(8, 2)), 2.25, log(2))
    assert row.rate == pytest.approx(129 / 128)
    assert row.cumulative == pytest.approx(2.25 - 1 - 1 / 1024)
    assert row.rate_residual == pytest.approx(1 / 129)
    assert row.slope_residual == pytest.approx(7 / 129)
    assert row.rate_residual < 0.01 < row.slope_residual


def test_inconsistent_capacity_fails_closed():
    with pytest.raises(ArithmeticError, match="storage"):
        state((Mode(1, 2),), 0.5, log(2))
