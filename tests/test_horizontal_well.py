"""``reservoir.HorizontalWell``: printed wells, an exact numerical solution, limits and refusals."""

import json
import runpy
from dataclasses import replace
from math import log, pi, sqrt
from pathlib import Path

import pytest

from wellkit import WellkitError, call, dumps, from_dict, loads, reservoir, to_dict

ROOT = Path(__file__).resolve().parents[1]
PRINTED = {case["id"]: case for case in json.loads(
    (ROOT / "specs/cases/horizontal-well.json").read_text(encoding="utf-8"))["cases"]}
EVALUATION = runpy.run_path(str(ROOT / "evaluation/evaluate_horizontal_well.py"))
FT, MD, CP = 0.3048, 9.869233e-16, 1e-3
STB_PER_DAY_PSI = 0.158987294928 / 86400 / 6894.757293168
TANK = dict(initial_pressure_pa=3e7, bottomhole_pressure_pa=1e7)


def printed_well(case):
    values = PRINTED[case]["inputs"]
    return reservoir.HorizontalWell(
        **{f"permeability_{axis}_m2": values[f"permeability_{axis}"] * MD for axis in "xyz"},
        viscosity_pa_s=values["viscosity"] * CP,
        **{f"{name}_m": values[name] * FT for name in (
            "box_x", "box_y", "thickness", "well_length", "well_radius", "well_x", "well_y",
            "well_z")})


FIRST, SECOND = map(printed_well, PRINTED)


def resistance(well):
    result = reservoir.productivity(well)
    return result.terms["total_resistance"]


@pytest.mark.parametrize("case", PRINTED)
def test_printed_wells(case):
    printed = PRINTED[case]["printed"]
    reply = call("reservoir.productivity", {"well": to_dict(printed_well(case))})
    assert reply["ok"], reply
    result = from_dict(reply["result"])
    # Half a unit of the last printed digit.
    assert result.terms["restricted_entry_skin"] == pytest.approx(
        printed["restricted_entry_skin"], abs=0.05)
    if "productivity" in printed:
        surface = (result.productivity_m3_per_pa_s / STB_PER_DAY_PSI
                   / PRINTED[case]["inputs"]["formation_volume_factor"])
        assert surface == pytest.approx(printed["productivity"], abs=0.05)


# a, b, h, L, x, y, z, rw, kx, ky, kz in any one system of units, and the largest error.
BOXES = {
    "printed 1": ((4000, 2000, 100, 1000, 1000, 750, 50, 0.25, 200, 200, 50), 0.01),
    "printed 2": ((2000, 4000, 200, 1000, 1000, 1500, 50, 0.25, 100, 100, 20), 0.035),
    # With sqrt(kz/kx) in the Case 1 skin these two miss by 18 % and 10 %.
    "case 1, ky below kx": ((4000, 2000, 100, 1000, 1500, 1000, 50, 0.25, 200, 50, 50), 0.01),
    "case 1, ky above kx": ((4000, 1500, 100, 900, 1800, 700, 30, 0.25, 50, 200, 50), 0.01),
    "case 2, ky below kx": ((2000, 3000, 100, 2000, 900, 1400, 50, 0.25, 100, 60, 10), 0.02),
    "case 2, ky above kx": ((2000, 7000, 100, 5000, 1100, 3300, 80, 0.25, 50, 200, 5), 0.02),
    # Beside the worst boxes found inside the accepted range, as in the specification.
    "worst of case 1": ((135, 161, 1, 107, 67.5, 107.5, 0.5, 0.025, 1, 1, 1), 0.10),
    "worst of case 2": ((200, 267, 1, 100, 100, 133.5, 0.5, 0.03, 1, 1, 1), 0.11),
    "whole, off-centre": ((1000, 500, 50, 500, 200, 250, 10, 0.1, 100, 30, 10), 0.002),
    "whole, kz above kx": ((300, 500, 50, 500, 100, 250, 25, 0.1, 10, 10, 100), 0.002),
    "whole, near a wall": ((2000, 500, 50, 500, 40, 250, 25, 0.1, 10, 10, 10), 0.002),
}


@pytest.mark.parametrize("name", BOXES)
def test_against_the_exact_line_of_uniform_inflow(name):
    box, limit = BOXES[name]
    box = tuple(map(float, box))
    ours = EVALUATION["resistance"](box)
    assert ours == pytest.approx(EVALUATION["exact"](box, 700), rel=limit)


@pytest.mark.parametrize("ratio", [1, 4, 100])
@pytest.mark.parametrize("aspect", [5, 20, 250])
def test_centred_whole_well_is_the_closed_form(ratio, aspect):
    # Eqs. 3 and 4 at the centre: ln(h/rw) + ln(R)/4 + 6.28 u/12 - 1.838.
    h, rw = 10.0, 0.01
    a = aspect * h * sqrt(ratio)
    well = reservoir.HorizontalWell(
        permeability_x_m2=1e-14 * ratio, permeability_y_m2=3e-15, permeability_z_m2=1e-14,
        viscosity_pa_s=2e-3, box_x_m=a, box_y_m=500, thickness_m=h, well_length_m=500,
        well_radius_m=rw, well_x_m=a / 2, well_y_m=250, well_z_m=h / 2)
    expected = log(h / rw) + log(ratio) / 4 + 6.28 * aspect / 12 - 1.838
    result = reservoir.productivity(well)
    assert result.terms["total_resistance"] == pytest.approx(expected, rel=1e-13)
    assert result.terms["restricted_entry_skin"] == 0
    assert result.productivity_m3_per_pa_s == pytest.approx(
        2 * pi * 1e-14 * sqrt(ratio) * 500 / (2e-3 * expected), rel=1e-13)


@pytest.mark.parametrize("well", [
    FIRST, replace(SECOND, well_length_m=SECOND.box_y_m / 1.01)], ids=["case 1", "case 2"])
def test_the_skin_vanishes_as_the_well_reaches_the_ends(well):
    whole = replace(well, well_length_m=well.box_y_m, well_y_m=well.box_y_m / 2)
    skins = []
    for gap in (1e-2, 1e-4, 1e-6):
        near = replace(whole, well_length_m=well.box_y_m * (1 - gap))
        skins.append(reservoir.productivity(near).terms["restricted_entry_skin"])
    assert skins[0] > skins[1] > skins[2] > 0
    assert skins[2] < 1e-4
    assert resistance(near) == pytest.approx(resistance(whole), rel=1e-5)


# Example 1 sits where the published F jumps, 4*well_y_m + well_length_m = 2*box_y_m, and there the
# two mirrored wells differ by 1 %. Beside that point they are equal.
@pytest.mark.parametrize("well", [replace(FIRST, well_y_m=700 * FT), SECOND],
                         ids=["case 1", "case 2"])
def test_symmetries(well):
    expected = resistance(well)
    for axis, side in (("x", "box_x_m"), ("y", "box_y_m"), ("z", "thickness_m")):
        name = f"well_{axis}_m"
        mirrored = replace(well, **{name: getattr(well, side) - getattr(well, name)})
        assert resistance(mirrored) == pytest.approx(expected, rel=1e-12), axis
    lengths = {name: 3 * getattr(well, name) for name in (
        "box_x_m", "box_y_m", "thickness_m", "well_length_m", "well_radius_m", "well_x_m",
        "well_y_m", "well_z_m")}
    assert resistance(replace(well, **lengths)) == pytest.approx(expected, rel=1e-12)
    # Stretching y with sqrt(ky) changes nothing but the length of the well.
    stretched = replace(well, permeability_y_m2=4 * well.permeability_y_m2, **{
        name: 2 * getattr(well, name) for name in ("box_y_m", "well_length_m", "well_y_m")})
    assert resistance(stretched) == pytest.approx(expected, rel=1e-12)


def test_rounding_of_the_inputs_does_not_choose_a_side_of_the_jump():
    expected = resistance(FIRST)
    for shift in (1 - 2e-15, 1 + 2e-15):
        assert resistance(replace(FIRST, well_y_m=FIRST.well_y_m * shift)) == pytest.approx(
            expected, rel=1e-12)


def test_the_three_operations_through_call_and_json():
    j = reservoir.productivity(SECOND)
    storage, tau = 1e-3, 1e-3 / j.productivity_m3_per_pa_s
    forecast = reservoir.forecast(SECOND, [0.0, tau], storage_m3_per_pa=storage, **TANK)
    assert forecast.states[0].rate_m3_per_s == pytest.approx(
        j.productivity_m3_per_pa_s * 2e7, rel=1e-14)
    rows = [reservoir.RateObservation(state.time_s, 1.3 * state.rate_m3_per_s)
            for state in reservoir.forecast(SECOND, [tau * i / 1.3 for i in (1, 2, 3, 4)],
                                            storage_m3_per_pa=storage / 1.3, **TANK).states]
    fitting = dict(parameters=reservoir.FitProductivityAndStorage(
        productivity_bounds_m3_per_pa_s=tuple(j.productivity_m3_per_pa_s * f for f in (0.1, 9)),
        storage_bounds_m3_per_pa=(storage / 9, storage * 9)),
        fit_start_s=0, fit_stop_s=9 * tau, **TANK)
    fit = reservoir.fit(rows, well=SECOND, **fitting)
    for axis in "xyz":  # A fit scales the three permeabilities together.
        name = f"permeability_{axis}_m2"
        assert getattr(fit.well, name) / getattr(SECOND, name) == pytest.approx(1.3, rel=1e-6)
    assert replace(fit.well, **{f"permeability_{axis}_m2": 1.0 for axis in "xyz"}) == replace(
        SECOND, **{f"permeability_{axis}_m2": 1.0 for axis in "xyz"})
    wire = {name: to_dict(value) if name == "parameters" else value
            for name, value in fitting.items()}
    requests = (
        ("reservoir.productivity", j, {}),
        ("reservoir.forecast", forecast,
         {"times_s": [0.0, tau], "storage_m3_per_pa": storage, **TANK}),
        ("reservoir.fit", fit, {"observations": [to_dict(row) for row in rows], **wire}))
    assert loads(dumps(SECOND)) == SECOND
    for operation, result, request in requests:
        reply = json.loads(json.dumps(call(operation, {"well": to_dict(SECOND), **request}),
                                      allow_nan=False))
        assert reply["ok"], reply
        assert from_dict(reply["result"]) == loads(dumps(result)) == result


def test_a_fit_keeps_a_well_that_sits_on_a_limit():
    # L = h sqrt(ky/kz): scaling the permeabilities moves that limit by a rounding error.
    well = replace(UNIT, box_x_m=600, well_x_m=300, box_y_m=100, well_y_m=50, well_length_m=30,
                   permeability_x_m2=1e-14, permeability_y_m2=9e-14, permeability_z_m2=1e-14)
    with pytest.raises(WellkitError, match="length_domain"):
        reservoir.productivity(replace(well, permeability_y_m2=9.0001e-14))
    for factor in (1.0, 1.1, 1.37, 2.9, 0.3, 0.7, 1.7):
        reservoir.productivity(replace(well, **{
            f"permeability_{axis}_m2": factor * getattr(well, f"permeability_{axis}_m2")
            for axis in "xyz"}))


UNIT = reservoir.HorizontalWell(
    permeability_x_m2=1e-13, permeability_y_m2=1e-13, permeability_z_m2=1e-13,
    viscosity_pa_s=1e-3, box_x_m=1000, box_y_m=1000, thickness_m=10, well_length_m=500,
    well_radius_m=0.1, well_x_m=500, well_y_m=500, well_z_m=5)
NARROW = replace(UNIT, box_x_m=400, well_x_m=200)  # Case 2

REFUSED = {
    "text": (UNIT, {"well_x_m": "5"}, "invalid_well_x_m", "well_x_m", None, "m", 0.0),
    "zero": (UNIT, {"permeability_y_m2": 0}, "invalid_permeability_y_m2", "permeability_y_m2",
             0.0, "m2", 0.0),
    "too long": (UNIT, {"well_length_m": 1001.0}, "well_outside_box", "well_length_m",
                 1001.0, "m", 1000.0),
    "x outside": (UNIT, {"well_x_m": 1000.0}, "well_outside_box", "well_x_m",
                  1000.0, "m", [0.0, 1000.0]),
    "z outside": (UNIT, {"well_z_m": 11.0}, "well_outside_box", "well_z_m",
                  11.0, "m", [0.0, 10.0]),
    "end outside": (UNIT, {"well_y_m": 249.0}, "well_outside_box", "well_y_m",
                    249.0, "m", [250.0, 750.0]),
    "anisotropy": (UNIT, {"permeability_z_m2": 0.25 * 2.0 ** -53}, "anisotropy_domain",
                   "permeability_x_m2", pytest.approx(3602.88, rel=1e-5), "dimensionless",
                   [0.01, 1000.0]),
    "wide": (UNIT, {"box_x_m": 2600.0, "well_x_m": 1300.0}, "aspect_domain", "box_x_m",
             260.0, "dimensionless", 250.0),
    "thin well": (UNIT, {"well_radius_m": 1e-7}, "radius_domain", "well_radius_m",
                  pytest.approx(1e-8), "dimensionless", [1e-7, 0.03]),
    "fat well": (UNIT, {"well_radius_m": 0.4}, "radius_domain", "well_radius_m",
                 pytest.approx(0.04), "dimensionless", [1e-7, 0.03]),
    "near the base": (UNIT, {"well_z_m": 0.45}, "radius_domain", "well_radius_m",
                      0.1, "m", pytest.approx(0.09)),
    "near the side": (UNIT, {"well_x_m": 7.0, "well_length_m": 1000}, "side_wall_domain",
                      "well_x_m", 7.0, "m", pytest.approx(7.5)),
    "short in thicknesses": (UNIT, {"permeability_y_m2": 3e-10}, "length_domain",
                             "well_length_m", 500.0, "m", pytest.approx(10 * sqrt(3000))),
    "short in the box": (UNIT, {"well_length_m": 190.0}, "penetration_domain", "well_length_m",
                         0.19, "dimensionless", 0.2),
    "case 1 wall": (UNIT, {"well_x_m": 240.0}, "side_wall_domain", "well_x_m",
                    240.0, "m", pytest.approx(312.5)),
    "case 2 short": (NARROW, {"well_x_m": 80.0}, "length_domain", "well_length_m",
                     500.0, "m", pytest.approx(560)),
    "case 2 long": (NARROW, {"box_x_m": 240.0, "well_x_m": 120.0}, "length_domain",
                    "well_length_m", 500.0, "m", pytest.approx(480)),
}


@pytest.mark.parametrize("name", REFUSED)
def test_refusals_name_field_value_unit_and_limit(name):
    well, changes, code, field, value, unit, limit = REFUSED[name]
    reservoir.productivity(well)
    with pytest.raises(WellkitError) as caught:
        reservoir.productivity(replace(well, **changes))
    error = caught.value
    expected = {"unit": unit, "limit": limit} | ({} if value is None else {"value": value})
    assert (error.code, error.field, error.context) == (code, field, expected)
    assert str(error).startswith(f"{code}: ")
    json.dumps(error.to_dict(), allow_nan=False)


def test_extreme_numbers_are_refused_and_stay_json():
    for changes in ({"permeability_z_m2": 5e-324}, {"thickness_m": 1e-320, "well_z_m": 5e-321},
                    {"viscosity_pa_s": 1e308, "permeability_x_m2": 1e-300,
                     "permeability_y_m2": 1e-300, "permeability_z_m2": 1e-300},
                    {"box_y_m": 1e308, "well_y_m": 1e307}):
        with pytest.raises(WellkitError) as caught:
            reservoir.productivity(replace(UNIT, **changes))
        json.dumps(caught.value.to_dict(), allow_nan=False)
