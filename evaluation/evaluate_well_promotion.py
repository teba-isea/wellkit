"""Acceptance cases of ``wellkit.well`` and ``tubing.inflow_corners`` through ``wellkit.call``.

Expectations are printed by a source, come from another equation of state, or are worked out here
with separate arithmetic. Run it against the installed package.
"""

import json
import warnings
from datetime import date
from math import isclose, log
from pathlib import Path

from scipy.integrate import solve_ivp

from wellkit import ExperimentalWarning

warnings.filterwarnings("error", category=ExperimentalWarning)

from wellkit import call, dumps, fluids, from_dict, loads, to_dict, tubing, well

ROOT = Path(__file__).resolve().parents[1]
GAS = json.loads((ROOT / "specs/cases/annulus-gas-column.json").read_text(encoding="utf-8"))
INFLOW = json.loads((ROOT / "specs/cases/well-inflow.json").read_text(encoding="utf-8"))
ATMOSPHERE = 14.7
DAY = date(2026, 1, 15)
# One psi of a gas of molar mass 28.9647 g per gravity unit: R = 8.314462618 J/(mol K),
# standard gravity 9.80665 m/s2, 0.3048 m per ft and 1.8 R per K.
WEIGHT = 0.0289647 * 9.80665 * 0.3048 * 1.8 / 8.314462618


def survives(record):
    assert loads(dumps(record)) == record == from_dict(json.loads(json.dumps(to_dict(record))))
    return record


def reply(operation, **request):
    wire = {key: to_dict(value) if not isinstance(value, (int, float)) else value
            for key, value in request.items()}
    return json.loads(json.dumps(call(operation, json.loads(json.dumps(wire))), allow_nan=False))


def run(operation, **request):
    answer = reply(operation, **request)
    assert answer["ok"], answer
    assert answer["operation"] == {"id": operation, "contract": 1}
    result = from_dict(answer["result"])
    return tuple(map(survives, result)) if type(result) is tuple else survives(result)


def refusal(operation, **request):
    answer = reply(operation, **request)
    assert not answer["ok"], answer
    return answer["error"]


def printed(value_and_tolerance, computed):
    value, tolerance = value_and_tolerance
    assert abs(computed - value) <= tolerance + 1e-9, (computed, value, tolerance)


def survey(casing_psi, level_ft, basis="gauge"):
    return survives(well.FluidLevel(
        date=DAY, level_tvd_ft=level_ft, depth_datum="wellhead", casing_pressure_psi=casing_psi,
        casing_pressure_basis=basis, atmospheric_pressure_psia=ATMOSPHERE))


def gas(gravity, surface_f=80, deep_f=230, deep_ft=10000):
    return survives(well.AnnulusGas(
        gas_specific_gravity=gravity, surface_temperature_f=surface_f, deep_temperature_f=deep_f,
        deep_temperature_tvd_ft=deep_ft))


def column(casing_psi, length_ft, annulus_gas, basis="gauge"):
    """The part of the answer that is gas, for a well with no liquid above ``length_ft``."""
    return run("well.annulus_pressure", level=survey(casing_psi, length_ft, basis),
               gas=annulus_gas, depth_tvd_ft=length_ft, intake_tvd_ft=length_ft,
               oil_gradient_psi_per_ft=0.35, effective_oil_fraction=1)


def check_published_columns():
    for case in GAS["published"]:
        result = column(case["wellhead_pressure_psia"], case["depth_ft"], gas(
            case["gas_specific_gravity"], case["surface_temperature_f"],
            case["deep_temperature_f"], case["depth_ft"]), "absolute")
        expected = case["pressure_psia"] - case["wellhead_pressure_psia"]
        printed((expected, expected * case["column_tolerance_fraction"]), result.gas_column_psi)
        assert isclose(result.pressure_psia,
                       case["wellhead_pressure_psia"] + result.gas_column_psi)


def check_equation_by_hand():
    """The manual's own Z values in dp/p = G dD / (53.34 T Z): trapezoids, then Simpson's rule."""
    case = GAS["hand_worked"]
    half = case["gas_specific_gravity"] * case["depth_ft"] / 53.34  # twice that of half a string
    pressures = [case["wellhead_pressure_psia"], *case["pressures_psia"]]
    tz_over_p = [t * z / p for t, z, p in zip(case["temperatures_r"], case["z_factors"], pressures)]
    middle = pressures[0] + half / (tz_over_p[0] + tz_over_p[1])
    bottom = pressures[1] + half / (tz_over_p[1] + tz_over_p[2])
    simpson = pressures[0] + 6 * half / (tz_over_p[0] + 4 * tz_over_p[1] + tz_over_p[2])
    for value, computed in zip((*case["pressures_psia"], case["simpson_pressure_psia"]),
                               (middle, bottom, simpson)):
        printed((value, case["tolerance_psi"]), computed)


def check_equation_of_state():
    limits = GAS["equation_of_state"]["largest_relative_error_by_casing_psig"]
    for mixture in GAS["equation_of_state"]["gases"]:
        if not mixture["inside_scope"]:
            continue
        for casing, length, expected in mixture["columns"]:
            limit = next(error for most, error in limits if casing <= most)
            found = column(casing, length, gas(
                mixture["gas_specific_gravity"], 80, 80 + 0.015 * length, length)).gas_column_psi
            assert isclose(found, expected, rel_tol=limit), (mixture["id"], casing, length, found)


def integrated(casing_psia, length, gravity, surface_f, deep_f, deep_ft):
    """ln p by an adaptive eighth-order method, with Z of the stable functions."""
    critical = fluids.gas_pseudocritical_mccain(gas_specific_gravity=gravity)

    def slope(depth, state):
        temperature = surface_f + (deep_f - surface_f) * depth / deep_ft + 459.67
        reduced = 2.718281828459045 ** state[0] / critical.pseudocritical_pressure_psia
        edge = min(max(reduced, 0.2), 15)  # a trial stage may pass 15; no answer does
        z = fluids.gas_z_kareem(
            pressure_reduced=edge,
            temperature_reduced=min(max(
                temperature / critical.pseudocritical_temperature_r, 1.15), 3))
        # Below the correlation Z is linear in pressure and is 1 at zero pressure.
        z = 1 + (z - 1) * min(reduced / 0.2, 1)
        return [WEIGHT * gravity / (z * temperature)]

    answer = solve_ivp(slope, (0, length), [log(casing_psia)], method="DOP853", rtol=1e-11,
                       atol=1e-13, max_step=length / 40)
    assert answer.success
    return 2.718281828459045 ** answer.y[0][-1] - casing_psia


def check_integration():
    """Within 1e-5 of the column, or 1e-6 psi, over the accepted range."""
    for gravity, surface, deep in ((0.57, 40, 300), (0.7, 80, 230), (1.0, 80, 230),
                                   (1.3, 130, 280), (1.68, 180, 330)):
        for casing in (0, 20, 100, 112, 300, 800, 1500, 4000):
            for length in (100, 3000, 10000, 15000):
                expected = integrated(casing + ATMOSPHERE, length, gravity, surface, deep, 15000)
                found = column(casing, length, gas(gravity, surface, deep, 15000)).gas_column_psi
                assert isclose(found, expected, rel_tol=1e-5, abs_tol=1e-6), (
                    gravity, casing, length, found, expected)


def check_integration_at_the_limits():
    """Within 1e-5 of the column at both ends of temperature, up to the highest pressure with a Z."""
    for gravity in (0.57, 1.0, 1.68):
        critical = fluids.gas_pseudocritical_mccain(gas_specific_gravity=gravity)
        cold, hot = (reduced * critical.pseudocritical_temperature_r - 459.67
                     for reduced in (1.15 + 1e-9, 3 - 1e-9))
        highest = 15 * critical.pseudocritical_pressure_psia
        for surface, deep in ((cold, cold), (cold, hot), (hot, hot), (hot, cold)):
            for length in (3000, 15000):
                # Bisect the casing pressure whose column ends just below the highest pressure.
                low, high = ATMOSPHERE, highest
                for _ in range(12):
                    middle = (low + high) / 2
                    bottom = middle + integrated(middle, length, gravity, surface, deep, length)
                    low, high = (middle, high) if bottom < 0.999 * highest else (low, middle)
                for casing in (ATMOSPHERE, 600, low):
                    expected = integrated(casing, length, gravity, surface, deep, length)
                    if casing + expected >= highest:
                        continue
                    found = column(casing, length, gas(gravity, surface, deep, length),
                                   "absolute").gas_column_psi
                    assert isclose(found, expected, rel_tol=1e-5), (
                        gravity, surface, deep, length, casing, found, expected)


def check_cases_printed_with_the_old_rule():
    case = GAS["printed_with_the_old_rule"]
    ends = [gas(gravity) for gravity in case["gas_specific_gravities"]]
    for one in case["wells"]:
        low, high = (column(one["casing_psig"], one["depth_ft"], end).pressure_psia - ATMOSPHERE
                     for end in ends)
        assert low < one["pressure_psig"] < high, (one, low, high)
    pair = case["two_levels"]
    for first, second in ((0, 1), (0, 2), (1, 2)):
        low, high = (run("well.annulus_pressure_two_levels", first=survey(*pair["surveys"][first]),
                         second=survey(*pair["surveys"][second]), gas=end,
                         depth_tvd_ft=pair["depth_ft"], intake_tvd_ft=pair["depth_ft"]
                         ).pressure_psia - ATMOSPHERE for end in ends)
        assert low < pair["pressure_psig"] < high, (low, high)
    # The liquid part does not depend on the gas and is held to the printed value.
    for one in INFLOW["gaseous_column"]:
        result = run("well.annulus_pressure", gas=ends[0],
                     level=survey(one["casing_pressure_psig"], one["level_tvd_ft"]),
                     **{key: one[key] for key in ("depth_tvd_ft", "intake_tvd_ft",
                                                  "oil_gradient_psi_per_ft",
                                                  "effective_oil_fraction")})
        printed(one["oil_column_psi"], result.oil_column_psi)


def check_two_levels_by_hand():
    """A straight line through two interfaces whose gas columns are integrated above."""
    levels = ((100, 2000), (400, 5000))
    interfaces = [casing + ATMOSPHERE + integrated(casing + ATMOSPHERE, depth, 0.8, 80, 170, 6000)
                  for casing, depth in levels]
    gradient = (interfaces[1] - interfaces[0]) / 3000
    result = run("well.annulus_pressure_two_levels", first=survey(*levels[0]),
                 second=survey(*levels[1]), gas=gas(0.8, 80, 170, 6000), depth_tvd_ft=6200,
                 intake_tvd_ft=6000, gradient_below_intake_psi_per_ft=0.4)
    assert isclose(result.gradient_psi_per_ft, gradient, rel_tol=1e-5)
    assert isclose(result.pressure_psia, interfaces[1] + 1000 * gradient + 80, rel_tol=1e-5)


def test_of(rate, pressure, water_cut=0, day=DAY):
    return survives(well.WellTest(date=day, liquid_rate_stb_day=rate, water_cut=water_cut,
                                  bottomhole_pressure_psia=pressure))


def errors(reservoir=0, bottomhole=0, rate=0):
    return {"reservoir_pressure_uncertainty_psi": reservoir,
            "bottomhole_pressure_uncertainty_psi": bottomhole, "rate_uncertainty_fraction": rate}


def calibrate(tests, reservoir_psia, bubblepoint_psia, operation="well.calibrate_inflow",
              **declared):
    return run(operation, tests=tests, reservoir_pressure_psia=reservoir_psia,
               bubblepoint_pressure_psia=bubblepoint_psia, **errors(**declared))


def check_inflow():
    paper = GAS["vogel_1968"]
    curve = calibrate((test_of(paper["test_rate"], paper["test_pressure_psi"]),),
                      paper["reservoir_psi"], paper["reservoir_psi"])
    printed(paper["max_rate"], curve.max_liquid_rate_stb_day)
    printed(paper["rate_at_500_psi"], run(
        "well.inflow_rate", inflow=curve, bottomhole_pressure_psia=500).liquid_rate_stb_day)
    # Straight line to the bubblepoint and Vogel below it: the printed composite cases.
    for case in INFLOW["inflow"]:
        curve = calibrate((test_of(case["test_rate"], case["test_pressure"], case["water_cut"]),),
                          case["reservoir"], case["bubblepoint"])
        if "index" in case:
            printed(case["index"], curve.productivity_index_stb_day_per_psi)
        for pressure, rate, tolerance in case["rates"]:
            result = run("well.inflow_rate", inflow=curve, bottomhole_pressure_psia=pressure)
            printed((rate, tolerance), result.liquid_rate_stb_day)
            assert isclose(result.water_rate_stb_day, case["water_cut"] * result.liquid_rate_stb_day)


def check_water_cut_code():
    code = "water_cut_above_97_percent"
    for water_cut, bubblepoint, expected in ((0.97, 2000, False), (0.98, 2000, True),
                                             (0.98, 1000, True), (0.98, 0, False)):
        curve = calibrate((test_of(200, 1500, water_cut),), 2000, bubblepoint)
        assert (code in curve.diagnostics) is expected, (water_cut, bubblepoint, curve.diagnostics)
    old, new = date(2025, 1, 15), DAY
    curve = calibrate((test_of(200, 1500, 0.98, old), test_of(200, 1500, 0.5, new)), 2000, 2000)
    assert code in curve.diagnostics


def check_corners():
    """Straight line: the index of a corner is rate / drawdown at that corner."""
    corners = calibrate((test_of(100, 500),), 1000, 0, "tubing.inflow_corners",
                        reservoir=50, bottomhole=20, rate=0.1)
    expected = sorted(100 * (1 + r / 10) / (1000 + 50 * p - 500 - 20 * w)
                      for p in (-1, 1) for w in (-1, 1) for r in (-1, 1))
    assert len(corners) == 8
    for corner, index in zip(sorted(c.productivity_index_stb_day_per_psi for c in corners), expected):
        assert isclose(corner, index)
    # The corners come from declared errors, so they must not say that none was declared.
    assert all(corner.diagnostics == ("single_test",) for corner in corners)
    declared = calibrate((test_of(100, 500),), 1000, 0, reservoir=50, bottomhole=20, rate=0.1)
    maxima = [corner.max_liquid_rate_stb_day for corner in corners]
    assert isclose(min(maxima), declared.max_liquid_rate_low_stb_day)
    assert isclose(max(maxima), declared.max_liquid_rate_high_stb_day)


def check_refusals():
    common = {"depth_tvd_ft": 3000, "intake_tvd_ft": 3000, "oil_gradient_psi_per_ft": 0.35,
              "effective_oil_fraction": 1}
    missing = refusal("well.annulus_pressure", level=survey(50, 2000), **common)
    assert missing["code"] == "invalid_request" and "gas" in missing["message"]
    # Gravity 1.2 needs 1.15 times a pseudocritical temperature of 482.04 R: 94.7 F.
    cold = refusal("well.annulus_pressure", level=survey(50, 2000), gas=gas(1.2), **common)
    assert cold["code"] == "gas_outside_range" and cold["field"] == "surface_temperature_f"
    assert cold["context"]["value"] == 80 and isclose(cold["context"]["limit"], 94.676, abs_tol=1e-3)
    shallow = refusal("well.annulus_pressure", level=survey(50, 2000), gas=gas(0.7, deep_ft=1500),
                      **common)
    assert shallow["code"] == "gas_temperature_not_covered"
    dense = refusal("well.annulus_pressure", level=survey(12000, 2000), gas=gas(0.7), **common)
    assert dense["code"] == "gas_outside_range" and dense["field"] == "casing_pressure_psi"


def check_damaged_inflow():
    """An Inflow read from JSON is not one that calibrate_inflow returned."""
    good = to_dict(calibrate((test_of(100, 1000, 0.5),), 2000, 2000))
    for field, value in (("water_cut", 1.5), ("productivity_index_stb_day_per_psi", -1),
                         ("bubblepoint_pressure_psia", -5), ("reservoir_pressure_psia", -5)):
        damaged = {**good, "data": {**good["data"], field: value}}
        answer = call("well.inflow_rate", {"inflow": damaged, "bottomhole_pressure_psia": 0})
        assert not answer["ok"] and answer["error"]["code"] == "invalid_inflow", (field, answer)
        assert answer["error"]["field"] == field


def main():
    assert well.__stability__ == "stable"
    assert tubing.inflow_corners.__stability__ == "stable"
    check_published_columns()
    check_equation_by_hand()
    check_equation_of_state()
    check_integration()
    check_integration_at_the_limits()
    check_cases_printed_with_the_old_rule()
    check_two_levels_by_hand()
    check_inflow()
    check_water_cut_code()
    check_corners()
    check_refusals()
    check_damaged_inflow()
    print("well and inflow_corners reproduce their cases through wellkit.call")


if __name__ == "__main__":
    main()
