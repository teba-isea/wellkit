"""spatial.kriging_variance through the public API: published, closed-form and rejected cases."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from wellkit import WellkitError, call, spatial, to_dict

ROOT = Path(__file__).resolve().parents[1]
FRAME = {"crs": "LOCAL", "coordinate_unit": "m"}
CASES = json.loads((ROOT / "specs/cases/grid-kriging-variance.json").read_text(encoding="utf-8"))["cases"]
LINEAR = spatial.LinearVariogram(nugget=0, slope=1)


def _samples(points, value_unit="m"):
    return spatial.SampleSet(samples=tuple(spatial.Sample(x=x, y=y, value=v) for x, y, v in points),
                             value_unit=value_unit, **FRAME)


def _centers(x, y):
    return spatial.GridGeometry(x=tuple(x), y=tuple(y), **FRAME)


def _run(case, function):
    data = case["input"]
    model = dict(data["variogram"])
    record = {"linear": spatial.LinearVariogram, "spherical": spatial.SphericalVariogram}[model.pop("kind")]
    method = spatial.Kriging(variogram=record(**model), max_neighbors=data["max_neighbors"],
                             radius=data["radius"], min_neighbors=data["min_neighbors"])
    return function(_samples(data["samples"]), _centers(data["x"], data["y"]), method)


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["id"])
def test_specification_cases(case):
    expected = case["expected"]
    if "error" in expected:
        with pytest.raises(WellkitError) as caught:
            _run(case, spatial.kriging_variance)
        assert (caught.value.code, caught.value.field) == (expected["error"], expected["field"])
        return
    result = _run(case, spatial.kriging_variance)
    assert result.value_unit == "m²"
    estimate = _run(case, spatial.interpolate)
    assert [v is None for v in result.values] == [v is None for v in estimate.values]
    for value, wanted in zip(result.values, expected["values"], strict=True):
        assert value == (wanted if not wanted else pytest.approx(wanted, rel=1e-12))


def test_matches_kitanidis_example_3_2():
    """Kitanidis 1997, Example 3.2, as quoted in PyKrige tests/test_core.py: 0.4201, and 0 at a sample."""
    samples = _samples(((9.7, 47.6, 1.22), (43.8, 24.6, 2.822)))
    method = spatial.Kriging(variogram=spatial.LinearVariogram(nugget=0.1, slope=0.006), max_neighbors=2)
    value, = spatial.kriging_variance(samples, _centers((18.8,), (67.9,)), method).values
    assert value == pytest.approx(0.4201, abs=5e-5)
    assert spatial.kriging_variance(samples, _centers((43.8,), (24.6,)), method).values == (0,)


@pytest.mark.parametrize("nugget", [0, 2])
def test_matches_the_usgs_two_sample_solution(nugget):
    """USGS WRIR 98-4145, Example 3.3.1.1, eqs. 3-40 and 3-42, for any correlation function.

    The report writes them for an exponential variogram. Here the correlations are spherical.
    """
    sill, reach = nugget + 9, 60

    def rho(h):
        t = min(h / reach, 1)
        return 1 - (nugget + 9 * (1.5 * t - 0.5 * t**3)) / sill

    # Samples at (0, 0) and (30, 0), center at (0, 40): distances 40, 50 and 30.
    p10, p20, p12 = rho(40), rho(50), rho(30)
    w1 = 0.5 + 0.5 * (p10 - p20) / (1 - p12)
    expected = sill * (1.5 - w1 * p10 - (1 - w1) * p20 - 0.5 * (p10 + p20 - p12))
    method = spatial.Kriging(max_neighbors=2, variogram=spatial.SphericalVariogram(
        nugget=nugget, partial_sill=9, correlation_range=reach))
    value, = spatial.kriging_variance(_samples(((0, 0, 1), (30, 0, 2))), _centers((0,), (40,)), method).values
    assert value == pytest.approx(expected, rel=1e-12)


@pytest.mark.parametrize("nugget", [0, 1])
def test_beside_a_sample_only_the_nugget_remains(nugget):
    method = spatial.Kriging(variogram=spatial.LinearVariogram(nugget=nugget, slope=1), max_neighbors=2)
    beside, = spatial.kriging_variance(_samples(((0, 0, 0), (2, 0, 10))), _centers((1e-12,), (0,)), method).values
    # Two-sample form with a = nugget and b = G = nugget + 2.
    big = nugget + 2
    w2 = nugget / (2 * big)
    assert beside == pytest.approx((1 - w2) * nugget + w2 * big + nugget / 2, abs=1e-10)
    assert beside >= 0


def test_does_not_depend_on_the_sample_values():
    method = spatial.Kriging(variogram=LINEAR, max_neighbors=3)
    places = ((0, 0), (1, 0), (0, 1))
    # The estimate at (2, 2) overflows for the second set of values.
    calm, wild = (_samples([(x, y, v) for (x, y), v in zip(places, values)])
                  for values in ((1, 1, 1), (-1.7e308, 1.7e308, 1.7e308)))
    centers = _centers((2,), (2,))
    assert spatial.kriging_variance(calm, centers, method) == spatial.kriging_variance(wild, centers, method)
    with pytest.raises(WellkitError):
        spatial.interpolate(wild, centers, method)


@pytest.mark.parametrize(("unit", "squared"), [("m", "m²"), ("m/day", "(m/day)²"), ("%", "(%)²")])
def test_unit_is_the_squared_value_unit(unit, squared):
    method = spatial.Kriging(variogram=LINEAR, max_neighbors=2)
    result = spatial.kriging_variance(_samples(((0, 0, 1), (1, 0, 2)), unit), _centers((0.5,), (0,)), method)
    assert (result.value_unit, result.values) == (squared, (0.5,))


@pytest.mark.parametrize(("method", "code", "field"), [
    (spatial.IDW(power=2, max_neighbors=2), "invalid_method", "method"),
    (spatial.ThinPlate(max_neighbors=3), "invalid_method", "method"),
    (spatial.Kriging(variogram=LINEAR), "invalid_options", "max_neighbors"),
    (spatial.Kriging(variogram=None, max_neighbors=2), "invalid_model", "variogram"),
])
def test_rejections_name_the_field(method, code, field):
    with pytest.raises(WellkitError) as caught:
        spatial.kriging_variance(_samples(((0, 0, 1), (1, 0, 2))), _centers((0.5,), (0,)), method)
    assert (caught.value.code, caught.value.field) == (code, field)


def test_call_names_a_missing_number_of_neighbors():
    method = to_dict(spatial.Kriging(variogram=LINEAR))
    del method["data"]["max_neighbors"]
    error = call("spatial.kriging_variance", {
        "samples": to_dict(_samples(((0, 0, 1), (1, 0, 2)))), "method": method,
        "destination": to_dict(_centers((0.5,), (0,)))})["error"]
    assert (error["code"], error["field"]) == ("invalid_options", "max_neighbors")


def test_matches_a_60_digit_solution():
    subprocess.run([sys.executable, "-I", str(ROOT / "evaluation/evaluate_kriging_variance.py")], check=True)
