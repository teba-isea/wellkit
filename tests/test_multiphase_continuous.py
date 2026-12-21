"""Compatibility and interval edge cases for the instantaneous Python API."""

import subprocess
import sys
from datetime import date, timedelta
from math import log
from pathlib import Path

import pytest

from wellkit import WellkitError, decline as d, multiphase as mp

FEB, MAR, APR = (date(2024, month, 1) for month in (2, 3, 4))
BASIS = mp.GasStandard(14.73, 60)
GOR = mp.InstantaneousConstant("GOR", 2)
WOR = mp.InstantaneousConstant("WOR", 0)


def forecast(curve, *, start=FEB, horizon=MAR, gor=GOR, **options):
    return mp.forecast_oil_continuous(
        mp.PrimaryCurve(curve, "STB/day"), start=start, horizon=horizon,
        gas_basis=BASIS, gor=gor, wor=WOR, **options,
    )


@pytest.mark.parametrize("curve", [
    d.Arps(FEB, 10, 0.012, 0),
    d.Arps(FEB, 10, 0.012, 0.6),
    d.Schedule([d.Segment(FEB, date(2024, 2, 4), 0.012, 0.6, "reset", 10),
                d.Segment(date(2024, 2, 4), MAR, 0.02, 0, "continuous")]),
    d.Duong(date(2023, 12, 1), FEB, 10, 0.8, 1.3),
    d.SEPD(FEB, 10, 40, 0.4),
    d.PLE(FEB, 10, 0.012, 0.005, 0.4),
    d.LateBDF(date(2024, 1, 1), FEB, 10, 0.012, 0.6, "empirical_arps_bdf"),
])
def test_calendar_curve_compatibility(curve):
    row, = forecast(curve).rows
    expected = curve.volume(FEB, MAR)
    assert row.oil.volume == pytest.approx(expected, rel=3e-10)
    assert row.gas.volume == pytest.approx(2 * expected, rel=3e-10)
    assert row.water.volume == 0


def test_ratio_product_stops_at_the_fractional_crossing():
    curve = d.Arps(FEB, 30, 0.08, 1)
    gor = mp.PowerRatio("GOR", FEB - timedelta(days=1), 7.5, 15, 0, 1)
    result = forecast(curve, gor=gor, availability=0.35, minimum_primary_rate=15)
    row, = result.rows
    # Until day 6.5 GOR=15; then GOR=2(1+t), and q=375/(t+12.5).
    before = 15 * 375 * log(19 / 12.5)
    after = 750 * (6 - 11.5 * log(25 / 19))
    assert result.elapsed_days == pytest.approx(12.5, abs=1e-9)
    assert row.gas.volume == pytest.approx(0.35 * (before + after), rel=3e-10)
    assert row.gas.average_rate == pytest.approx(row.gas.volume / 29)


def test_reset_at_horizon_checks_the_right_rate():
    schedule = d.Schedule([d.Segment(FEB, MAR, 0, 0, "reset", 30),
                           d.Segment(MAR, APR, 0, 0, "reset", 10)])
    result = forecast(schedule, minimum_primary_rate=15)
    assert result.causes == ("rate", "horizon")
    assert result.elapsed_days == 29
    row, = result.rows
    assert row.oil.volume == pytest.approx(870)


def test_typed_coverage_rejection_precedes_immediate_cutoff():
    schedule = d.Schedule([d.Segment(FEB, MAR, 0, 0, "reset", 30)])
    with pytest.raises(WellkitError) as exc:
        forecast(schedule, horizon=APR, minimum_primary_rate=50)
    assert exc.value.code == "outside_schedule"


def test_duong_growth_cannot_reactivate_after_an_immediate_cut():
    curve = d.Duong(FEB - timedelta(days=1), FEB, 10, 4, 2)
    assert curve.rate(FEB + timedelta(days=1)) > 12
    result = forecast(curve, minimum_primary_rate=12)
    assert result.causes == ("rate",)
    assert result.elapsed_days == 0
    assert result.rows == ()


def test_evaluator_through_public_api_without_importing_numerical_dependencies(tmp_path):
    evaluator = Path(__file__).resolve().parents[1] / "evaluation/evaluate_multiphase_continuous.py"
    runner = """
import runpy
import sys
runpy.run_path(sys.argv[1], run_name="__main__")
assert "numpy" not in sys.modules
assert "scipy" not in sys.modules
"""
    result = subprocess.run([sys.executable, "-I", "-c", runner, str(evaluator)],
                            cwd=tmp_path, capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
