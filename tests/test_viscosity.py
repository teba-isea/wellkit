import json
import runpy
from math import log10
from pathlib import Path
from statistics import linear_regression

import pytest

from wellkit import WellkitError, viscosity

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "specs/cases/viscosity.json").read_text(encoding="utf-8"))
EVALUATION = runpy.run_path(str(ROOT / "evaluation/evaluate_viscosity.py"))
UNIT = EVALUATION["UNIT_DENSITY"]  # cSt and cP are then the same number


def _fahrenheit(kelvin):
    return 1.8 * kelvin - 459.67


def _point(temperature_f, cp, density=UNIT):
    return viscosity.ViscosityPoint(temperature_f=temperature_f, viscosity_cp=cp,
                                    density_lbm_ft3=density)


def _line(*pairs):
    return viscosity.fit_temperature([_point(t, v) for t, v in pairs])


def _at(line, temperature_f, outside="extrapolate", density=UNIT):
    return viscosity.viscosity_at(line, temperature_f=temperature_f, density_lbm_ft3=density,
                                  outside=outside)


def _walther(kelvin, a=10.0, b=3.9):
    """cSt on a line written out by hand, not through Wellkit."""
    return 10 ** (10 ** (a - b * log10(kelvin))) - 0.7


@pytest.mark.parametrize("case", CASES["printed_lines"], ids=lambda c: c["oil"])
def test_the_lines_printed_in_the_2002_thesis(case):
    line = _line(*((_fahrenheit(k), v) for k, v in case["measured_k_cst"]))
    assert -line.slope == pytest.approx(case["slope"], abs=1e-8)
    # The intercept the thesis prints is the ordinate at 100 degF taken as 310.94 K.
    at_100f = line.intercept - line.slope * log10(310.94)
    assert at_100f == pytest.approx(case["intercept_at_100f"], abs=1e-8)
    # The table follows its degF column (the degC one is rounded). Its Celsius offset is near
    # 273.16 and not uniform in the printed digits, hence 0.2 % and not the printed 0.01 cSt.
    for temperature_f, expected in case["fahrenheit_cst"]:
        found = _at(line, temperature_f)
        assert found.kinematic_viscosity_cst == pytest.approx(expected, rel=0.002, abs=0.006)


def test_a_line_written_by_hand_is_recovered_and_read():
    cold, hot, between = 310.0, 370.0, 340.0
    line = _line((_fahrenheit(cold), _walther(cold)), (_fahrenheit(hot), _walther(hot)))
    assert (line.intercept, line.slope) == pytest.approx((10.0, 3.9), rel=1e-10)
    assert line.residuals_percent == pytest.approx((0, 0), abs=1e-9)
    found = _at(line, _fahrenheit(between), outside="refuse", density=55.0)
    assert found.kinematic_viscosity_cst == pytest.approx(_walther(between), rel=1e-10)
    assert found.viscosity_cp == pytest.approx(_walther(between) * 55.0 * 0.016018463, rel=1e-10)


def test_the_measured_points_come_back():
    points = [_point(122, 3180, 62.13), _point(302, 62, 58.4)]
    line = viscosity.fit_temperature(points)
    for point in points:
        found = _at(line, point.temperature_f, "refuse", point.density_lbm_ft3)
        assert found.viscosity_cp == pytest.approx(point.viscosity_cp, rel=1e-10)
        assert (found.position, found.distance_beyond_f) == ("between", 0)


def test_three_points_are_fitted_by_least_squares():
    rows = [(100.0, 900.0), (150.0, 170.0), (220.0, 33.0)]
    x = [log10((t + 459.67) / 1.8) for t, _ in rows]
    y = [log10(log10(v + 0.7)) for _, v in rows]
    slope, intercept = linear_regression(x, y)
    line = _line(*rows)
    assert (line.intercept, -line.slope) == pytest.approx((intercept, slope), rel=1e-9)
    for (_, v), at, residual in zip(rows, x, line.residuals_percent):
        fitted = 10 ** (10 ** (intercept + slope * at)) - 0.7
        assert residual == pytest.approx(100 * (fitted / v - 1), abs=1e-7)
    assert _at(line, 180).outside_evaluated == ("point_count",)


def test_the_errors_stated_are_those_of_the_published_oils():
    rows = list(EVALUATION["predictions"]())
    groups = dict(EVALUATION["groups"](rows))
    for name, *expected in CASES["measured_errors"]:
        assert EVALUATION["summary"](r["walther_percent"] for r in groups[name]) == tuple(expected)
    for name, chosen in groups.items():
        if name != "beyond":
            stated = chosen[0]["stated"]
            assert (stated.predictions, stated.median_percent, stated.p90_percent,
                    stated.worst_percent) == EVALUATION["summary"](
                        r["walther_percent"] for r in chosen)
        rival = EVALUATION["summary"](r["andrade_percent"] for r in chosen)
        assert rival[1] > 2 * EVALUATION["summary"](r["walther_percent"] for r in chosen)[1]
    assert len({r["oil"] for r in rows}) == groups["between"][0]["stated"].samples


@pytest.mark.parametrize("temperature_f,position,band", [
    (99, "below", (0, 45)), (55, "below", (0, 45)), (54, "below", (45, 90)),
    (345, "above", (90, 225)), (245, "above", (0, 45)), (150, "between", (0, 0))])
def test_the_error_stated_follows_side_and_distance(temperature_f, position, band):
    found = _at(_line((100, 2000), (200, 100)), temperature_f)
    error = found.measured_error
    assert (found.position, error.position) == (position, position)
    assert (error.distance_min_f, error.distance_max_f) == band


def test_what_was_not_evaluated_is_named():
    close = _line((100, 2000), (120, 800))
    assert _at(close, 110, "refuse").outside_evaluated == ("point_spread",)
    far = _at(_line((100, 100), (200, 12)), 360)
    assert far.outside_evaluated == ("temperature_f", "kinematic_viscosity_cst")


def _code(call):
    with pytest.raises(WellkitError) as caught:
        call()
    return caught.value.code


@pytest.mark.parametrize("code,pairs", [
    ("too_few_points", [(100, 2000)]),
    ("temperatures_too_close", [(100, 2000), (109, 1500)]),
    ("viscosity_not_falling", [(100, 2000), (200, 2000)]),
    ("viscosity_not_falling", [(100, 2000), (150, 90), (200, 100)]),
    ("outside_viscosity_form", [(100, 50), (200, 1.9)]),
    ("outside_viscosity_form", [(100, 3e7), (200, 100)]),
])
def test_points_that_make_no_line(code, pairs):
    assert _code(lambda: _line(*pairs)) == code


@pytest.mark.parametrize("code,temperature_f,outside", [
    ("outside_measured_temperatures", 99.9, "refuse"),
    ("outside_measured_temperatures", 200.1, "refuse"),
    ("outside_measured_error", 426, "extrapolate"),
    ("unknown_outside_choice", 150, "yes"),
    ("invalid_temperature", -460, "extrapolate"),
])
def test_targets_that_are_refused(code, temperature_f, outside):
    line = _line((100, 2000), (200, 100))
    assert _code(lambda: _at(line, temperature_f, outside)) == code


def test_extrapolations_without_a_measured_error_or_outside_the_form_are_refused():
    assert _code(lambda: _at(_line((100, 2000), (130, 500)), 90)) == "outside_measured_error"
    assert _code(lambda: _at(_line((100, 5), (200, 2.5)), 300)) == "outside_viscosity_form"
    # A line this steep passes the upper limit, where the double exponential would overflow.
    assert _code(lambda: _at(_line((300, 1e7), (336, 3)), 90)) == "outside_viscosity_form"


def test_records_that_are_not_what_they_say():
    line = _line((100, 2000), (200, 100))
    forged = viscosity.ViscosityLine(intercept=line.intercept, slope=line.slope * 1.01,
                                     points=line.points, residuals_percent=(0, 0))
    assert _code(lambda: _at(forged, 150)) == "inconsistent_line"
    assert _code(lambda: _at(object(), 150)) == "invalid_line"
    assert _code(lambda: viscosity.fit_temperature([(100, 2000), (200, 100)])) == "invalid_points"
    assert _code(lambda: viscosity.fit_temperature(3)) == "invalid_points"
    assert _code(lambda: _point(100, 0)) == "invalid_viscosity"
    assert _code(lambda: _point(100, 10, 990)) == "invalid_density"


_REVIEW = ((122, 5000, 61.0), (210, 200, 59.0))


@pytest.mark.parametrize("density,likely", [
    (0.983, "g/cm3"), (8.5, "API gravity"), (983.0, "kg/m3"), (39.9, "API gravity"),
    (75.1, None), (0.2, None)])
def test_a_density_that_cannot_be_an_oil_in_lbm_ft3_is_refused(density, likely):
    line = viscosity.fit_temperature([_point(*row) for row in _REVIEW])
    for call in (lambda: _point(122, 5000, density),
                 lambda: _at(line, 150, density=density)):
        with pytest.raises(WellkitError) as caught:
            call()
        assert caught.value.code == "invalid_density"
        assert caught.value.field == "density_lbm_ft3"
        message = str(caught.value)
        assert (f"looks like {likely}" in message) if likely else ("looks like" not in message)


def test_the_densities_at_the_limits_are_accepted():
    assert _point(122, 5000, 40).density_lbm_ft3 == 40
    assert _point(122, 5000, 75).density_lbm_ft3 == 75


def test_a_typo_among_three_points_is_named():
    line = _line((122, 5000), (150, 450), (210, 200))
    assert max(map(abs, line.residuals_percent)) > 100
    assert _at(line, 160).outside_evaluated == ("point_count", "residuals")
