"""Compatibility and interval edge cases for the instantaneous Python API."""

import subprocess
import sys
from datetime import date, timedelta
from math import exp, log
from pathlib import Path

import pytest

from wellkit import WellkitError, decline as d, multiphase as mp

FEB, MAR, APR = (date(2024, month, 1) for month in (2, 3, 4))
BASIS = mp.GasStandard(14.73, 60)
GOR = mp.ConstantRatio("GOR", 2)
WOR = mp.ConstantRatio("WOR", 0)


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
    result = forecast(curve, gor=gor, availability=0.35, minimum_rate_bbl_day=15)
    row, = result.rows
    # Until day 6.5 GOR=15; then GOR=2(1+t), and q=375/(t+12.5).
    before = 15 * 375 * log(19 / 12.5)
    after = 750 * (6 - 11.5 * log(25 / 19))
    assert result.elapsed_days == pytest.approx(12.5, abs=1e-9)
    assert row.gas.volume == pytest.approx(0.35 * (before + after), rel=3e-10)
    assert row.gas.average_rate == pytest.approx(row.gas.volume / 29)


@pytest.mark.parametrize("decline_per_day", [0, 0.01])
def test_growing_ratio_matches_its_analytic_integral(decline_per_day):
    from scipy.special import gamma, gammainc

    # q = 100 exp(-D t) STB/day and GOR = 600 (age / 45)**0.6 scf/STB, age from January 1.
    ratio = mp.PowerRatio("GOR", date(2024, 1, 1), 45, 600, 0.6, 0.6)
    result = forecast(d.Arps(FEB, 100, decline_per_day, 0), horizon=APR, gor=ratio)
    first, last, scale = 31, 31 + 60, 100 * 600 / 45**0.6
    if decline_per_day:
        span = gammainc(1.6, decline_per_day * last) - gammainc(1.6, decline_per_day * first)
        expected = scale * exp(decline_per_day * first) * gamma(1.6) / decline_per_day**1.6 * span
    else:
        expected = scale * (last**1.6 - first**1.6) / 1.6
    assert sum(row.gas.volume for row in result.rows) == pytest.approx(expected, rel=3e-10)


def test_reset_at_horizon_checks_the_right_rate():
    schedule = d.Schedule([d.Segment(FEB, MAR, 0, 0, "reset", 30),
                           d.Segment(MAR, APR, 0, 0, "reset", 10)])
    result = forecast(schedule, minimum_rate_bbl_day=15)
    assert result.causes == ("rate", "horizon")
    assert result.elapsed_days == 29
    row, = result.rows
    assert row.oil.volume == pytest.approx(870)


def test_typed_coverage_rejection_precedes_immediate_cutoff():
    schedule = d.Schedule([d.Segment(FEB, MAR, 0, 0, "reset", 30)])
    with pytest.raises(WellkitError) as exc:
        forecast(schedule, horizon=APR, minimum_rate_bbl_day=50)
    assert exc.value.code == "outside_schedule"


def test_duong_growth_cannot_reactivate_after_an_immediate_cut():
    curve = d.Duong(FEB - timedelta(days=1), FEB, 10, 4, 2)
    assert curve.rate(FEB + timedelta(days=1)) > 12
    result = forecast(curve, minimum_rate_bbl_day=12)
    assert result.causes == ("rate",)
    assert result.elapsed_days == 0
    assert result.rows == ()


@pytest.mark.parametrize("curve", [
    d.ArpsProfile(FEB, 100, 0.01, 0.5, segments=(
        d.ArpsSegment(10, q0_bbl_day=0),
        d.ArpsSegment(15, q0_bbl_day=80, decline_per_day=-0.001, b=0),
        d.ArpsSegment(20, decline_per_day=0.002, b=0.4))),
    d.ProductionCurve(FEB, 100, 0.01, 0.9, ramp=d.Ramp(initial_rate_bbl_day=0, duration_days=10),
                      plateau=d.Plateau(5), terminal_decline_per_day=0.005),
    d.SegmentedTHM(q0_bbl_day=100, decline_per_day=0.01, final_b=0.8, telf_days=8),
    d.SmoothTHM(q0_bbl_day=100, decline_per_day=0.01, final_b=0.8, telf_days=8),
])
def test_elapsed_day_curves_match_their_own_volume(curve):
    thm = isinstance(curve, (d.SegmentedTHM, d.SmoothTHM))
    primary = mp.PrimaryCurve(curve, "STB/day", anchor=FEB if thm else None)
    result = mp.forecast_oil_continuous(primary, start=FEB, horizon=APR, gor=GOR, wor=WOR,
                                        gas_basis=BASIS)
    volume = curve.volume if thm else curve.volume_between_days
    assert [row.oil.volume for row in result.rows] == pytest.approx(
        [volume(0, 29), volume(29, 60)], rel=1e-9)


@pytest.mark.parametrize("make,code,field", [
    (lambda: mp.PrimaryCurve(object(), "STB/day"), "invalid_primary", "curve"),
    (lambda: mp.PrimaryCurve(d.Arps(FEB, 10, 0, 0), "bbl/day"), "invalid_rate_unit", "rate_unit"),
    (lambda: mp.PrimaryCurve(d.Arps(FEB, 10, 0, 0), "STB/day", anchor=FEB), "invalid_primary", "anchor"),
    (lambda: mp.PrimaryCurve(d.SmoothTHM(q0_bbl_day=10, decline_per_day=0.01, final_b=1,
                                         telf_days=8), "STB/day"), "invalid_primary", "anchor"),
])
def test_curves_are_refused_when_the_primary_is_created(make, code, field):
    with pytest.raises(WellkitError) as exc:
        make()
    assert (exc.value.code, exc.value.field) == (code, field)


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
