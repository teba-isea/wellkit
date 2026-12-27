"""Corey and LET curves against closed forms, an independent fit and a published flood."""
import json
from pathlib import Path

import numpy as np
import pytest

from wellkit import WellkitError, call, from_dict, to_dict, waterflood
from wellkit import relative_permeability as rp

CASES = json.loads(Path(__file__).resolve().parents[1].joinpath(
    "specs/cases/relative-permeability.json").read_text(encoding="utf-8"))
ENDS = CASES["end_points"]
SATURATIONS = tuple(CASES["saturations"])
CURVES = CASES["tolerance"]["curves"]
FIT = CASES["tolerance"]["fit_relative"]


def _shapes():
    return {phase: rp.LetShape(**CASES["let"][phase]) for phase in ("water", "oil")}


def _points(rows):
    return tuple(waterflood.RelativePermeabilityPoint(*row) for row in rows)


def _check_rows(found, rows):
    assert len(found) == len(rows)
    for point, (saturation, water, oil) in zip(found, rows):
        assert point.water_saturation == saturation
        assert point.water == pytest.approx(water, abs=CURVES)
        assert point.oil == pytest.approx(oil, abs=CURVES)


def test_corey_closed_form():
    case = CASES["corey"]
    _check_rows(rp.corey(water_saturations=SATURATIONS, water_exponent=case["water_exponent"],
                         oil_exponent=case["oil_exponent"], **ENDS), case["rows"])


def test_let_closed_form():
    _check_rows(rp.let(water_saturations=SATURATIONS, **_shapes(), **ENDS), CASES["let"]["rows"])


def test_let_with_e_one_and_t_equal_l_is_symmetric_and_half_at_the_middle():
    shape = rp.LetShape(l=2.5, e=1, t=2.5)
    ends = dict(connate_water_saturation=0, residual_oil_saturation=0, water_end_point=1,
                oil_end_point=1)
    low, middle, high = rp.let(water_saturations=(0.2, 0.5, 0.8), water=shape, oil=shape, **ends)
    assert middle.water == pytest.approx(0.5, abs=CURVES)
    assert middle.oil == pytest.approx(0.5, abs=CURVES)
    assert low.water + high.water == pytest.approx(1, abs=CURVES)
    assert low.water == pytest.approx(high.oil, abs=CURVES)


def test_published_corey_waterflood():
    case = CASES["published_waterflood"]
    ends = case["end_points"]
    first = ends["connate_water_saturation"]
    last = 1 - ends["residual_oil_saturation"]
    steps = case["rows_in_table"] - 1
    rows = rp.corey(
        water_saturations=tuple(first + i * (last - first) / steps for i in range(steps)) + (last,),
        water_exponent=case["exponent"], oil_exponent=case["exponent"], **ends)
    for printed in case["cases"]:
        flood = waterflood.linear_waterflood(
            rows, relative_permeability_source="estimated", initial_water_saturation=first,
            free_gas_saturation=0, oil_viscosity_cp=printed["oil_cp"],
            water_viscosity_cp=case["water_cp"], oil_volume_factor_bbl_per_stb=1,
            water_volume_factor_bbl_per_stb=1, oil_viscosity_relative_error=0,
            water_viscosity_relative_error=0, relative_permeability_ratio_relative_error=0,
            pore_volumes_injected=(0.5,))
        # Half a unit of the last printed digit, and the interpolation of the table.
        assert flood.front_water_saturation.value == pytest.approx(
            printed["front_saturation"], abs=6e-4)
        assert flood.front_water_cut.value == pytest.approx(printed["front_water_cut"], abs=6e-4)
        assert flood.breakthrough_pore_volumes.value == pytest.approx(
            printed["pore_volumes"], abs=6e-4)


@pytest.mark.parametrize("model", ("corey", "let"))
def test_fit_recovers_exact_rows(model):
    saturations = (0.26, 0.32, 0.44, 0.56, 0.68, 0.74)
    if model == "corey":
        rows = rp.corey(water_saturations=saturations, water_exponent=3, oil_exponent=2, **ENDS)
        expected = {"water": (3,), "oil": (2,)}
    else:
        rows = rp.let(water_saturations=saturations, **_shapes(), **ENDS)
        expected = {phase: tuple(CASES["let"][phase].values()) for phase in ("water", "oil")}
    fit = rp.fit_curve(rows, model=model, **ENDS)
    for phase, values in expected.items():
        found = getattr(fit, phase)
        assert [p.value for p in found.parameters] == pytest.approx(values, rel=1e-6)
        assert max(map(abs, found.residuals)) < 1e-8
        assert found.degrees_of_freedom == len(saturations) - len(values)
    assert fit.measured_range == (0.26, 0.74)


def test_noisy_corey_fit_matches_the_independent_fit():
    case = CASES["noisy_corey"]
    fit = rp.fit_curve(_points(case["rows"]), model="corey", **ENDS)
    for phase in ("water", "oil"):
        found = getattr(fit, phase).parameters[0]
        for name, value in case[phase].items():
            assert getattr(found, name) == pytest.approx(value, rel=FIT), (phase, name)


def test_fit_curve_band_holds_its_centre_and_feeds_the_waterflood():
    fit = rp.fit_curve(_points(CASES["noisy_corey"]["rows"]), model="corey", **ENDS)
    assert len(fit.curve) == len(fit.points) == 21
    for row in fit.curve:
        assert 0 <= row.water_low <= row.water <= row.water_high <= ENDS["water_end_point"]
        assert 0 <= row.oil_low <= row.oil <= row.oil_high <= ENDS["oil_end_point"]
    assert fit.curve[0].water_high == 0 and fit.curve[-1].oil_high == 0
    middle = fit.curve[10]
    assert middle.water_high > middle.water_low
    waterflood.linear_waterflood(
        fit.points, relative_permeability_source="measured", initial_water_saturation=0.2,
        free_gas_saturation=0, oil_viscosity_cp=50, water_viscosity_cp=0.5,
        oil_volume_factor_bbl_per_stb=1, water_volume_factor_bbl_per_stb=1,
        oil_viscosity_relative_error=0, water_viscosity_relative_error=0,
        relative_permeability_ratio_relative_error=0, pore_volumes_injected=(0.5,))


def test_end_rows_that_agree_with_the_end_points_are_accepted_and_not_counted():
    rows = _points([[0.2, 0, 0.9], *CASES["noisy_corey"]["rows"], [0.8, 0.4, 0]])
    assert rp.fit_curve(rows, model="corey", **ENDS).water.degrees_of_freedom == 5


def test_results_pass_through_call_and_serialization():
    rows = _points(CASES["noisy_corey"]["rows"])
    fit = rp.fit_curve(rows, model="corey", **ENDS)
    assert from_dict(to_dict(fit)) == fit
    answer = call("relative_permeability.fit_curve",
                  {"rows": [to_dict(row) for row in rows], "model": "corey", **ENDS})
    assert answer["result"] == to_dict(fit)


def _refused(code, function, *args, **kwargs):
    with pytest.raises(WellkitError) as error:
        function(*args, **kwargs)
    assert error.value.code == code
    return error.value


def test_too_few_points_counts_distinct_saturations():
    rows = _points(CASES["noisy_corey"]["rows"])
    error = _refused("too_few_points", rp.fit_curve, rows[:2], model="corey", **ENDS)
    assert error.context["limit"] == 3
    _refused("too_few_points", rp.fit_curve, rows[:2] * 3, model="corey", **ENDS)
    error = _refused("too_few_points", rp.fit_curve, rows[:4], model="let", **ENDS)
    assert error.context["limit"] == 5


def test_fit_refusals():
    rows = _points(CASES["noisy_corey"]["rows"])
    _refused("unknown_model", rp.fit_curve, rows, model="chierici", **ENDS)
    _refused("invalid_relative_permeability", rp.fit_curve, ((0.3, 0.1, 0.5),), model="corey",
             **ENDS)
    _refused("saturation_outside_curve", rp.fit_curve,
             rows + _points([[0.9, 0.4, 0]]), model="corey", **ENDS)
    _refused("end_point_mismatch", rp.fit_curve,
             rows + _points([[0.8, 0.3, 0]]), model="corey", **ENDS)
    # Water that does not move until late: the best exponent is past the limit.
    still = _points([[s, 0, o] for s, _, o in CASES["noisy_corey"]["rows"]])
    _refused("fit_at_limit", rp.fit_curve, still, model="corey", **ENDS)
    # Scatter around a flat line leaves LET's parameters free.
    flat = _points([[s, 0.2 + e, 0.45 - e] for s, e in zip(
        (0.26, 0.35, 0.44, 0.56, 0.68, 0.74), (0.05, -0.05, 0.05, -0.05, 0.05, -0.05))])
    with pytest.raises(WellkitError) as error:
        rp.fit_curve(flat, model="let", **ENDS)
    assert error.value.code in ("fit_at_limit", "parameters_not_determined")


def test_curve_refusals():
    base = dict(water_saturations=SATURATIONS, water_exponent=3, oil_exponent=2, **ENDS)
    for code, change in (
            ("invalid_saturations", {"water_saturations": ()}),
            ("invalid_saturations", {"water_saturations": (0.5, 0.4)}),
            ("saturation_outside_curve", {"water_saturations": (0.1, 0.5)}),
            ("saturation_outside_curve", {"water_saturations": (0.5, 0.81)}),
            ("invalid_end_point", {"residual_oil_saturation": 0.8}),
            ("invalid_end_point", {"water_end_point": 0}),
            ("invalid_shape_parameter", {"water_exponent": 0}),
            ("invalid_shape_parameter", {"oil_exponent": float("nan")})):
        _refused(code, rp.corey, **{**base, **change})
    for limits in ({"l": 0.99}, {"e": 0}, {"t": 0.49}):
        _refused("invalid_shape_parameter", rp.LetShape, **{"l": 2, "e": 1, "t": 2, **limits})
    _refused("invalid_shape_parameter", rp.let, water_saturations=SATURATIONS, water=None,
             oil=_shapes()["oil"], **ENDS)


def test_numpy_saturations_are_read():
    rows = rp.corey(water_saturations=tuple(np.array(SATURATIONS)), water_exponent=3,
                    oil_exponent=2, **ENDS)
    _check_rows(rows, CASES["corey"]["rows"])


def test_swapped_end_points_are_refused():
    rows = rp.corey(water_saturations=(0.26, 0.32, 0.44, 0.56, 0.68, 0.74), water_exponent=3,
                    oil_exponent=2, **ENDS)
    swapped = {**ENDS, "water_end_point": ENDS["oil_end_point"],
               "oil_end_point": ENDS["water_end_point"]}
    error = _refused("end_point_mismatch", rp.fit_curve, rows, model="corey", **swapped)
    assert error.field == "rows.oil"
