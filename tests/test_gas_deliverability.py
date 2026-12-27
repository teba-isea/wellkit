"""Gas well deliverability against ERCB Directive 034 and closed forms."""
import json
from dataclasses import replace
from math import sqrt
from pathlib import Path

import pytest

from wellkit import WellkitError, from_dict, gas_deliverability as g, to_dict

CASES = json.loads((Path(__file__).resolve().parents[1]
                    / "specs/cases/gas-deliverability.json").read_text(encoding="utf-8"))
TOLERANCE = CASES["tolerances_relative"]
PUBLISHED = {case["name"]: case for case in CASES["published"]}


def flow(row):
    return None if row is None else g.FlowPoint(
        gas_rate_mscf_day=row[0], flowing_pressure_psia=row[1], shut_in_pressure_psia=row[2])


def pseudo(row):
    return None if row is None else g.PseudoPressurePoint(
        gas_rate_mscf_day=row[0], flowing_pseudo_pressure_psia2_cp=row[1],
        shut_in_pseudo_pressure_psia2_cp=row[2])


def lit(case):
    return g.fit_laminar_turbulent(tuple(map(pseudo, case["pseudo_points"])),
                                   stabilized_point=pseudo(case["pseudo_stabilized"]))


def back_pressure(case):
    return g.fit_back_pressure(tuple(map(flow, case["pressure_points"])),
                               stabilized_point=flow(case["pressure_stabilized"]))


@pytest.mark.parametrize("name", PUBLISHED)
def test_published_laminar_turbulent_analysis(name):
    case, fit = PUBLISHED[name], lit(PUBLISHED[name])
    printed = case["printed_lit"]
    for key in ("a", "b", "transient_a"):
        if printed[key] is not None:
            assert getattr(fit, key) == pytest.approx(printed[key], rel=TOLERANCE[key])
    assert fit.open_flow_mscf_day == pytest.approx(printed["open_flow_mscf_day"],
                                                   rel=TOLERANCE["open_flow_lit"])


@pytest.mark.parametrize("name", PUBLISHED)
def test_published_back_pressure_lines_were_drawn_by_eye(name):
    case, fit = PUBLISHED[name], back_pressure(PUBLISHED[name])
    printed = case["printed_back_pressure"]
    assert fit.exponent == pytest.approx(printed["exponent"], abs=TOLERANCE["exponent_absolute"])
    assert fit.open_flow_mscf_day == pytest.approx(
        printed["open_flow_mscf_day"], rel=TOLERANCE["open_flow_back_pressure"])


@pytest.mark.parametrize("name", ["3-1", "3-3"])
def test_printed_coefficients_follow_from_the_printed_rounded_sums(name):
    # The Directive's formulas with its rounded sums, in MMscf/d and MMpsia2/cP.
    case = PUBLISHED[name]
    s = case["printed_rounded_sums"]
    den = s["n"] * s["sum_q2"] - s["sum_q"] ** 2
    a = (s["sum_drawdown_over_q"] * s["sum_q2"] - s["sum_q"] * s["sum_drawdown"]) / den
    b = (s["n"] * s["sum_drawdown"] - s["sum_q"] * s["sum_drawdown_over_q"]) / den
    key = "a" if case["pseudo_stabilized"] is None else "transient_a"
    assert a * 1000 == pytest.approx(case["printed_lit"][key], rel=0.002)
    # b of Example 3-1 is a small difference of rounded sums.
    assert b == pytest.approx(case["printed_lit"]["b"], rel=0.05)


def test_exact_quadratic_data_return_their_coefficients():
    a, b, shut_in = 40.0, 0.01, 3000.0
    points = tuple(g.FlowPoint(gas_rate_mscf_day=q, shut_in_pressure_psia=shut_in,
                               flowing_pressure_psia=sqrt(shut_in**2 - a * q - b * q * q))
                   for q in (500.0, 1500.0, 4000.0))
    fit = g.fit_laminar_turbulent(points, stabilized_point=None)
    assert (fit.a, fit.b) == pytest.approx((a, b), rel=1e-9)
    open_flow = (-a + sqrt(a * a + 4 * b * shut_in**2)) / (2 * b)
    assert fit.open_flow_mscf_day == pytest.approx(open_flow, rel=1e-9)
    assert fit.rate_residuals_percent == pytest.approx((0, 0, 0), abs=1e-7)
    at = g.rate_at_pressure(fit, flowing_pressure_psia=sqrt(shut_in**2 - a * 1500 - b * 1500**2))
    assert at.gas_rate_mscf_day == pytest.approx(1500, rel=1e-9)
    assert at.rate_over_largest_tested == pytest.approx(1500 / 4000, rel=1e-9)
    assert g.rate_at_pressure(fit, flowing_pressure_psia=shut_in).gas_rate_mscf_day == 0


@pytest.mark.parametrize("exponent", [0.5, 0.8, 1.0])
def test_exact_power_law_data_return_c_and_n(exponent):
    c, shut_in = 0.002, 2500.0
    points = tuple(g.FlowPoint(
        gas_rate_mscf_day=c * (shut_in**2 - p * p) ** exponent,
        flowing_pressure_psia=p, shut_in_pressure_psia=shut_in) for p in (2300.0, 1900.0, 1400.0))
    fit = g.fit_back_pressure(points, stabilized_point=None)
    assert (fit.coefficient, fit.exponent) == pytest.approx((c, exponent), rel=1e-9)
    assert fit.open_flow_mscf_day == pytest.approx(c * shut_in ** (2 * exponent), rel=1e-9)
    assert g.rate_at_pressure(fit, flowing_pressure_psia=1000).gas_rate_mscf_day == pytest.approx(
        c * (shut_in**2 - 1000**2) ** exponent, rel=1e-9)


def test_the_stabilized_point_sets_the_level_and_lies_on_the_line():
    case = PUBLISHED["3-2"]
    for fit in (lit(case), back_pressure(case)):
        anchor = fit.stabilized_point
        if type(anchor) is g.FlowPoint:
            rate = g.rate_at_pressure(fit, flowing_pressure_psia=anchor.flowing_pressure_psia)
        else:
            rate = g.rate_at_pseudo_pressure(
                fit, flowing_pseudo_pressure_psia2_cp=anchor.flowing_pseudo_pressure_psia2_cp)
        assert rate.gas_rate_mscf_day == pytest.approx(anchor.gas_rate_mscf_day, rel=1e-9)


@pytest.mark.parametrize("case", CASES["rejections"], ids=lambda case: case["id"])
def test_rejections(case):
    fit = {"back_pressure": g.fit_back_pressure,
           "laminar_turbulent": g.fit_laminar_turbulent}[case["function"]]
    with pytest.raises(WellkitError) as error:
        fit(tuple(map(flow, case["points"])), stabilized_point=None)
    assert error.value.code == case["code"]


def test_rejections_of_records_and_readings():
    case = PUBLISHED["3-2"]
    on_pressure, on_pseudo = back_pressure(case), lit(case)
    points = tuple(map(flow, case["pressure_points"]))
    for code, call in (
        ("invalid_rate", lambda: flow([0, 900, 1000])),
        ("invalid_pressure", lambda: flow([1000, -1, 1000])),
        ("invalid_pseudo_pressure", lambda: pseudo([1000, 1, float("nan")])),
        ("invalid_points", lambda: g.fit_back_pressure(
            tuple(map(pseudo, case["pseudo_points"])), stabilized_point=None)),
        ("invalid_points", lambda: g.fit_laminar_turbulent(
            points, stabilized_point=on_pseudo.stabilized_point)),
        ("invalid_points", lambda: g.fit_back_pressure(3, stabilized_point=None)),
        ("too_few_points", lambda: g.fit_back_pressure((), stabilized_point=None)),
        ("negative_laminar_coefficient", lambda: g.fit_laminar_turbulent(
            points, stabilized_point=flow([20000, 1900, 1952]))),
        ("invalid_fit", lambda: g.rate_at_pressure(None, flowing_pressure_psia=1)),
        ("inconsistent_fit", lambda: g.rate_at_pressure(
            replace(on_pressure, exponent=0.7), flowing_pressure_psia=1)),
        ("wrong_drawdown_basis", lambda: g.rate_at_pressure(on_pseudo, flowing_pressure_psia=1)),
        ("wrong_drawdown_basis", lambda: g.rate_at_pseudo_pressure(
            on_pressure, flowing_pseudo_pressure_psia2_cp=1)),
        ("flowing_not_below_shut_in", lambda: g.rate_at_pressure(
            on_pressure, flowing_pressure_psia=2000)),
    ):
        with pytest.raises(WellkitError) as error:
            call()
        assert error.value.code == code


def test_fits_survive_serialization():
    case = PUBLISHED["3-3"]
    for fit in (lit(case), back_pressure(case)):
        assert from_dict(to_dict(fit)) == fit
