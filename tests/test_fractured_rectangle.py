"""``reservoir.FracturedRectangle``: the published optimum, its limits, JSON and refusals."""

import json
import runpy
from dataclasses import replace
from math import log, pi
from pathlib import Path
from typing import get_args

import pytest

from wellkit import WellkitError, call, dumps, from_dict, loads, reservoir, to_dict
from wellkit._registry import OPERATIONS
from wellkit._warnings import _export_stability

ROOT = Path(__file__).resolve().parents[1]
EVALUATION = runpy.run_path(str(ROOT / "evaluation/evaluate_fractured_rectangle.py"))
CASES = {case["ye_over_xe"]: case for case in EVALUATION["CASES"]["optimum"]}
WELL = reservoir.FracturedRectangle(
    permeability_m2=1e-14, fracture_conductivity_m3=1e-12, half_width_m=100, half_length_m=80,
    thickness_m=10, viscosity_pa_s=0.001)


def dimensionless_j(aspect, conductivity):
    """J on the mean pressure, for fields that do not cancel by chance."""
    k, half_length, h, mu = 3e-15, 150.0, 12.0, 0.0007
    well = reservoir.FracturedRectangle(
        permeability_m2=k, fracture_conductivity_m3=conductivity * k * half_length,
        half_width_m=aspect * half_length, half_length_m=half_length, thickness_m=h,
        viscosity_pa_s=mu)
    return reservoir.productivity(well).productivity_m3_per_pa_s * mu / (2 * pi * k * h)


def rounding(case, proppant):
    """Relative change of the printed J_D when every printed constant moves half its last digit."""
    largest, span = EVALUATION["published"](case, proppant)
    u = log(proppant * case["ye_over_xe"] / span ** 2)
    half = {name: 0.5 * 10.0 ** -len(repr(case[name]).partition(".")[2]) for name in "abcd"}
    f = sum(half[name] * u ** power for power, name in enumerate("abcd"))
    return largest * (0.005 + f / (10 + 36 * u + 33 * u ** 2))


# The printed optimum spans nearly the whole rectangle here, so the two wells are nearly the same.
@pytest.mark.parametrize(("aspect", "proppant"), [
    (1.0, 10), (1.0, 20), (1.0, 50), (1.0, 100), (0.7, 20), (0.7, 50), (0.7, 100),
    (0.5, 20), (0.5, 50), (0.5, 100), (0.25, 50), (0.25, 100)])
def test_published_optimum(aspect, proppant):
    largest, span = EVALUATION["published"](CASES[aspect], proppant)
    assert span > 0.93
    difference = dimensionless_j(aspect, proppant * aspect) / largest - 1
    assert abs(difference) < rounding(CASES[aspect], proppant) < 0.06
    if aspect == 1:
        assert abs(difference) < 0.009


@pytest.mark.parametrize("aspect", [0.25, 0.7, 1, 4])
def test_a_very_conductive_fracture_is_the_two_slabs(aspect):
    # 2*pi*b = pi*r/6 without pressure loss in the fracture: 6/pi in a square, and the loss
    # adds less than 1/(6c) to b.
    limit = 6 / (pi * aspect)
    value = dimensionless_j(aspect, 1e6)
    assert limit / (1 + 2 / (aspect * 1e6)) < value < limit
    slabs = reservoir.FracturedSlabs(permeability_m2=3e-15, area_per_side_m2=2 * 150 * 12,
                                     half_width_m=aspect * 150, viscosity_pa_s=0.0007)
    expected = reservoir.productivity(slabs).productivity_m3_per_pa_s * 0.0007 / (2 * pi * 3e-15 * 12)
    assert value == pytest.approx(expected, rel=2 / (aspect * 1e6))


@pytest.mark.parametrize(("aspect", "conductivity"), [(0.25, 0.01), (0.5, 3), (1, 1), (4, 30)])
def test_against_the_numerical_solution(aspect, conductivity):
    (coarse, _), (fine, decline) = (EVALUATION["solve"](aspect, conductivity, n) for n in (30, 60))
    j = 2 * pi * dimensionless_j(aspect, conductivity)
    assert j == pytest.approx(fine + (fine - coarse) / 3, rel=1e-4)
    # The documented bias of the constant-J tank.
    assert 1.0 < j / (4 * aspect) / decline < 1.22


def test_the_three_operations_through_call_and_json():
    j = reservoir.productivity(WELL)
    assert set(j.terms) == {"aspect_ratio", "dimensionless_conductivity",
                            "dimensionless_resistance", "resistance_pa_s_per_m3"}
    tank = dict(initial_pressure_pa=3e7, bottomhole_pressure_pa=1e7)
    storage = 1e-3
    times = [0.0, storage / j.productivity_m3_per_pa_s]
    forecast = reservoir.forecast(WELL, times, storage_m3_per_pa=storage, **tank)
    observations = [reservoir.RateObservation(state.time_s, state.rate_m3_per_s)
                    for state in reservoir.forecast(
                        WELL, [times[1] * part for part in (0.5, 1, 1.5, 2)],
                        storage_m3_per_pa=storage, **tank).states]
    start = replace(WELL, permeability_m2=2e-14, fracture_conductivity_m3=2e-12)
    value = j.productivity_m3_per_pa_s
    parameters = reservoir.FitProductivityAndStorage(
        productivity_bounds_m3_per_pa_s=(value / 5, value * 5),
        storage_bounds_m3_per_pa=(storage / 5, storage * 5))
    window = dict(fit_start_s=0, fit_stop_s=3 * times[1])
    fit = reservoir.fit(observations, well=start, parameters=parameters, **tank, **window)
    # The fit scales permeability and conductivity together, so it returns to the true well.
    assert fit.well.permeability_m2 == pytest.approx(WELL.permeability_m2, rel=1e-6)
    assert fit.well.fracture_conductivity_m3 == pytest.approx(1e-12, rel=1e-6)
    requests = (
        ("reservoir.productivity", j, {"well": to_dict(WELL)}),
        ("reservoir.forecast", forecast, {"well": to_dict(WELL), "times_s": times,
                                          "storage_m3_per_pa": storage, **tank}),
        ("reservoir.fit", fit, {"observations": [to_dict(row) for row in observations],
                                "well": to_dict(start), "parameters": to_dict(parameters),
                                **tank, **window}),
    )
    for operation, result, request in requests:
        reply = json.loads(json.dumps(call(operation, request), allow_nan=False))
        assert reply["ok"], reply
        assert from_dict(reply["result"]) == loads(dumps(result)) == result


@pytest.mark.parametrize("conductivity", [0.01, 1e6])
def test_rounding_does_not_refuse_a_well_on_a_limit(conductivity):
    for index in range(1, 40):
        k, half_length = 1.37e-15 * index, 80 + index / 7
        reservoir.productivity(replace(
            WELL, permeability_m2=k, half_length_m=half_length, half_width_m=half_length,
            fracture_conductivity_m3=conductivity * k * half_length))
    far = conductivity * (0.999999999 if conductivity < 1 else 1.000000001)
    with pytest.raises(WellkitError, match="conductivity_domain"):
        dimensionless_j(1, far)


@pytest.mark.parametrize(("changes", "code", "field", "context"), [
    ({"permeability_m2": 0}, "invalid_permeability_m2", "permeability_m2",
     {"value": 0.0, "unit": "m2", "limit": 0.0}),
    ({"fracture_conductivity_m3": -1}, "invalid_fracture_conductivity_m3",
     "fracture_conductivity_m3", {"value": -1.0, "unit": "m3", "limit": 0.0}),
    ({"half_length_m": "80"}, "invalid_half_length_m", "half_length_m",
     {"unit": "m", "limit": 0.0}),
    ({"half_width_m": 400}, "aspect_domain", "half_width_m",
     {"value": 5.0, "unit": "dimensionless", "limit": [0.25, 4]}),
    ({"half_width_m": 10}, "aspect_domain", "half_width_m",
     {"value": 0.125, "unit": "dimensionless", "limit": [0.25, 4]}),
    ({"fracture_conductivity_m3": 1.0}, "conductivity_domain", "fracture_conductivity_m3",
     {"unit": "dimensionless", "limit": [0.01, 10**6]}),
    ({"thickness_m": 1e-308, "viscosity_pa_s": 1e308}, "resistance_range",
     "resistance_pa_s_per_m3", {"unit": "Pa*s/m3"}),
])
def test_refusals_name_field_value_unit_and_limit(changes, code, field, context):
    well = replace(WELL, **changes)
    with pytest.raises(WellkitError) as caught:
        reservoir.productivity(well)
    error = caught.value
    assert (error.code, error.field) == (code, field)
    assert context.items() <= error.context.items()
    if code.endswith("_domain"):
        assert "value" in error.context
    json.dumps(error.to_dict(), allow_nan=False)


def test_nothing_experimental_is_left_in_reservoir():
    assert reservoir.__stability__ == "stable"
    for name in reservoir.__all__:
        assert _export_stability(reservoir, name) == "stable", name
    # The union ``Well`` holds exactly the records that the stable operations accept.
    wells = {f"reservoir.{well.__name__}" for well in get_args(reservoir.Well)}
    for name in ("productivity", "forecast", "fit"):
        assert wells <= set(OPERATIONS[f"reservoir.{name}"].records)
        assert not OPERATIONS[f"reservoir.{name}"].refuses
