"""Acceptance cases of ``wellkit.well`` and ``tubing.inflow_corners`` through ``wellkit.call``.

Expectations are printed by a source, come from another equation of state, or are worked out here
with separate arithmetic. Run it against the installed package.
"""

import json
import warnings
from datetime import date
from math import exp, isclose, log
from pathlib import Path

from scipy.integrate import solve_ivp

from wellkit import ExperimentalWarning

warnings.filterwarnings("error", category=ExperimentalWarning)

from wellkit import call, dumps, fluids, from_dict, loads, to_dict, tubing, well

ROOT = Path(__file__).resolve().parents[1]
GAS = json.loads((ROOT / "specs/cases/annulus-gas-column.json").read_text(encoding="utf-8"))
INFLOW = json.loads((ROOT / "specs/cases/well-inflow.json").read_text(encoding="utf-8"))
ATMOSPHERE = 14.7
GRADIENT_LIMIT = 0.010  # psi/ft, for any gas
LEAN = {"gravity": 0.62, "impurities": 0.02, "coldest_f": 65}  # held to a reduced pressure of 15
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
    assert answer["operation"] == {"id": operation, "contract": 2 if operation == "well.annulus_pressure" else 1}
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


def gas(gravity, surface_f=80, deep_f=230, deep_ft=10000, impurities=None):
    return survives(well.AnnulusGas(
        gas_specific_gravity=gravity, surface_temperature_f=surface_f, deep_temperature_f=deep_f,
        deep_temperature_tvd_ft=deep_ft, co2_h2s_n2_mole_fraction=impurities))


def column(casing_psi, length_ft, annulus_gas, basis="gauge", refused=False):
    """The answer for a well with no liquid above ``length_ft``, or its refusal."""
    return (refusal if refused else run)(
        "well.annulus_pressure", level=survey(casing_psi, length_ft, basis),
        gas=annulus_gas, depth_tvd_ft=length_ft, intake_tvd_ft=length_ft,
        oil_gradient_psi_per_ft=0.35, effective_oil_fraction=1)


def interface(case):
    return column(case["casing_psig"], case["level_ft"], gas(
        case["gas_specific_gravity"], case["surface_temperature_f"], case["deep_temperature_f"],
        case["deep_temperature_tvd_ft"])).pressure_psia - ATMOSPHERE


def check_pumping_wells():
    """Printed gas and liquid interfaces of wells whose gas gravity is printed too."""
    matched, not_matched = (GAS["pumping_wells"][key] for key in ("matched", "not_matched"))
    printed(matched["interface_psig"], interface(matched))
    # The other print is recorded as a disagreement. The independent integration agrees with Wellkit.
    printed((not_matched["wellkit_interface_psig"], 0.01), interface(not_matched))
    casing = not_matched["casing_psig"]
    printed((not_matched["wellkit_interface_psig"], 0.01), casing + integrated(
        casing + ATMOSPHERE, not_matched["level_ft"], *(not_matched[key] for key in (
            "gas_specific_gravity", "surface_temperature_f", "deep_temperature_f",
            "deep_temperature_tvd_ft"))))
    assert abs(not_matched["printed_interface_psig"] - interface(not_matched)) > 5


def check_deep_gas_wells():
    """One is a lean gas. The other is outside both ranges and holds only the equation and Z."""
    for case in GAS["deep_gas_wells"]["cases"]:
        top, depth = case["wellhead_pressure_psia"], case["depth_ft"]
        described = (case["gas_specific_gravity"], case["surface_temperature_f"],
                     case["deep_temperature_f"], depth)
        expected = case["pressure_psia"] - top
        printed((expected, expected * case["column_tolerance_fraction"]),
                integrated(top, depth, *described))
        # The source gives no composition: the fraction of zero is an assumption of this check.
        for impurities in (None, 0):
            answer = (top, depth, gas(*described, impurities=impurities), "absolute")
            if case["accepted"] and impurities == 0:
                printed((expected, expected * case["column_tolerance_fraction"]),
                        column(*answer).gas_column_psi)
            else:
                refused = column(*answer, refused=True)
                assert refused["code"] == "gas_outside_range"
                assert refused["context"]["tier"] == "any_gas"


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


def check_lean_gas():
    """At the corner of the lean range every error is the published one and within 5 percent."""
    reference = GAS["lean_gas"]
    tolerance = GAS["equation_of_state"]["error_tolerance_points"]

    def compare(expected, error, *request):
        if error is None:
            answer = column(*request, refused=True)
            assert answer["code"] == "gas_outside_range" and answer["context"]["tier"] == "lean_gas"
            return
        answer = column(*request)
        found = 100 * (answer.gas_column_psi / expected - 1)
        assert abs(found - error) <= tolerance, (request, found, error)
        assert abs(found) <= reference["largest_error_percent"], (request, found)
        assert answer.diagnostics == ()  # all of these gases are single phase at 65 F and above

    for mixture in reference["gases"]:
        gravity, impurities = mixture["gas_specific_gravity"], mixture["co2_h2s_n2_mole_fraction"]
        for surface, rise, casing, length, expected, error in mixture["columns"]:
            compare(expected, error, casing, length, gas(
                gravity, surface, surface + rise * length / 100, length, impurities))
        for temperature, pressure, expected, error in mixture["states"]:
            compare(expected, error, pressure, 1,
                    gas(gravity, temperature, temperature, 1, impurities), "absolute")


def check_lean_limits():
    """Each condition alone sends the gas back to the limit for any gas."""
    edge = (LEAN["gravity"], LEAN["coldest_f"], 215, 10000, LEAN["impurities"])
    assert column(1500, 10000, gas(*edge)).gas_column_psi > 0
    for changed in ((0.621, *edge[1:]), (edge[0], 64.9, *edge[2:]), (*edge[:4], 0.021),
                    (*edge[:4], None), (edge[0], 215, 64.9, *edge[3:])):
        answer = column(1500, 10000, gas(*changed), refused=True)
        assert answer["code"] == "gas_outside_range" and answer["context"]["tier"] == "any_gas"
        assert answer["context"]["limit"] == GRADIENT_LIMIT
        assert "lean gas range" in answer["message"]


def check_equation_of_state():
    """Every published error is reproduced to 0.1 point, and the rest is refused."""
    reference = GAS["equation_of_state"]
    tolerance = reference["error_tolerance_points"]

    def compare(expected, error, *request):
        if error is None:
            answer = column(*request, refused=True)
            assert answer["code"] == "gas_outside_range", answer
            assert answer["context"]["value"] > answer["context"]["limit"] == GRADIENT_LIMIT
            assert answer["context"]["tier"] == "any_gas"
            return None
        answer = column(*request)
        found = 100 * (answer.gas_column_psi / expected - 1)
        assert abs(found - error) <= tolerance, (request, found, error)
        return answer

    for mixture in reference["gases"]:
        gravity = mixture["gas_specific_gravity"]
        for surface, casing, length, expected, error in mixture["columns"]:
            answer = compare(expected, error, casing, length, gas(
                gravity, surface, surface + 0.015 * length, length))
            if [surface, casing, length] in mixture["condensing"]:
                assert "gas_may_condense" in answer.diagnostics, (mixture["id"], surface, casing)
        # One foot of gas is the gradient at one state.
        for temperature, pressure, expected, error in mixture["states"]:
            compare(expected, error, pressure, 1, gas(gravity, temperature, temperature, 1),
                    "absolute")


def check_condensation():
    """5 F below each dew point the gas carries the code or is refused; 60 F above it does not."""
    named = 0
    for ratio, gravity, pressure, dew in GAS["dew_points"]["rows"]:
        for step in (-5, 60):
            temperature = dew + step
            answer = reply(
                "well.annulus_pressure", level=survey(pressure, 1, "absolute"),
                gas=gas(gravity, temperature, temperature, 1), depth_tvd_ft=1, intake_tvd_ft=1,
                oil_gradient_psi_per_ft=0.35, effective_oil_fraction=1)
            if not answer["ok"]:  # too cold for the range of Z, or too dense
                assert answer["error"]["code"] == "gas_outside_range"
                continue
            found = "gas_may_condense" in from_dict(answer["result"]).diagnostics
            assert found is (step < 0), (ratio, pressure, step)
            named += found
    assert named >= 10


def pseudocriticals(gravity):
    """psia and R, from the equations printed by McCain (SPE 18571, Eqs. 24 and 25)."""
    return (756.8 - 131.0 * gravity - 3.6 * gravity**2,
            169.2 + 349.5 * gravity - 74.0 * gravity**2)


def traced(casing_psia, length, gravity, surface_f, deep_f, deep_ft, points=1):
    """Pressures and gradients at equal depths: ln p by an adaptive eighth-order method, with the Z
    of the stable function."""
    critical_psia, critical_r = pseudocriticals(gravity)

    def slope(depth, state):
        temperature = surface_f + (deep_f - surface_f) * depth / deep_ft + 459.67
        reduced = exp(state[0]) / critical_psia
        edge = min(max(reduced, 0.2), 15)  # a trial stage may pass 15; no answer does
        z = fluids.gas_z_kareem(
            pressure_reduced=edge,
            temperature_reduced=min(max(temperature / critical_r, 1.15), 3))
        # Below the correlation Z is linear in pressure and is 1 at zero pressure.
        z = 1 + (z - 1) * min(reduced / 0.2, 1)
        return [WEIGHT * gravity / (z * temperature)]

    depths = [length * index / points for index in range(points + 1)]
    answer = solve_ivp(slope, (0, length), [log(casing_psia)], method="DOP853", rtol=1e-11,
                       atol=1e-13, max_step=length / 20, t_eval=depths)
    assert answer.success
    pressures = [exp(value) for value in answer.y[0]]
    return pressures, [pressure * slope(depth, [log(pressure)])[0]
                       for depth, pressure in zip(depths, pressures)]


def integrated(casing_psia, length, *described):
    return traced(casing_psia, length, *described)[0][-1] - casing_psia


def heaviest_gradient(casing_psia, length, *described):
    """psi/ft, over 11 depths."""
    return max(traced(casing_psia, length, *described, points=10)[1])


def check_integration():
    """Within 1e-5 of the column over the accepted range, and refused just past the limit."""
    for gravity in (0.55, 0.8, 1.04, 1.68):
        _, critical = pseudocriticals(gravity)
        cold, hot = (reduced * critical - 459.67 for reduced in (1.15 + 1e-9, 3 - 1e-9))
        for surface, deep in ((cold, cold), (cold, hot), (hot, hot), (hot, cold)):
            for length in (3000, 30000):
                described = (gravity, surface, deep, length)
                low, high = ATMOSPHERE, 2000
                if heaviest_gradient(low, length, *described) > GRADIENT_LIMIT:
                    assert column(low, length, gas(*described), "absolute", refused=True)
                    continue
                for _ in range(8):
                    middle = (low + high) / 2
                    low, high = (middle, high) if heaviest_gradient(
                        middle, length, *described) < GRADIENT_LIMIT else (low, middle)
                for casing in (ATMOSPHERE, (ATMOSPHERE + low) / 2, 0.98 * low):
                    expected = integrated(casing, length, *described)
                    found = column(casing, length, gas(*described), "absolute").gas_column_psi
                    assert isclose(found, expected, rel_tol=1e-5), (described, casing, found, expected)
                past = column(1.1 * high, length, gas(*described), "absolute", refused=True)
                assert past["code"] == "gas_outside_range" and past["field"] == "casing_pressure_psi"
                assert past["context"]["unit"] == "psi/ft"


def check_lean_integration():
    """The same agreement for lean gas, up to the highest pressure that has a Z."""
    for gravity in (0.55, LEAN["gravity"]):
        critical_psia, critical_r = pseudocriticals(gravity)
        highest, hot = 15 * critical_psia, 3 * critical_r - 459.67 - 1e-6
        for surface, deep in ((65, 65), (65, hot), (hot, hot), (hot, 65)):
            for length in (3000, 30000):
                described = (gravity, surface, deep, length)
                low, high = ATMOSPHERE, highest
                for _ in range(12):
                    middle = (low + high) / 2
                    low, high = (middle, high) if traced(
                        middle, length, *described)[0][-1] < highest else (low, middle)
                lean = gas(*described, impurities=0)
                for casing in (1515, 0.98 * low):
                    expected = integrated(casing, length, *described)
                    found = column(casing, length, lean, "absolute").gas_column_psi
                    assert isclose(found, expected, rel_tol=1e-5), (described, casing, found, expected)
                past = column(1.02 * high, length, lean, "absolute", refused=True)
                assert past["code"] == "gas_outside_range" and past["field"] == "casing_pressure_psi"
                assert past["context"]["tier"] == "lean_gas" and past["context"]["unit"] == "psia"
                assert isclose(past["context"]["limit"], highest)


def check_printed_liquid_columns():
    """These papers print no gas gravity, so only the liquid part is held to the print."""
    for one in INFLOW["gaseous_column"]:
        result = run("well.annulus_pressure", gas=gas(0.8),
                     level=survey(one["casing_pressure_psig"], one["level_tvd_ft"]),
                     **{key: one[key] for key in ("depth_tvd_ft", "intake_tvd_ft",
                                                  "oil_gradient_psi_per_ft",
                                                  "effective_oil_fraction")})
        printed(one["oil_column_psi"], result.oil_column_psi)


def check_two_levels_by_hand():
    """A straight line through two interfaces whose gas columns are integrated above."""
    levels = ((100, 2000), (300, 5000))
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
    assert tubing.__stability__ == "stable"
    check_pumping_wells()
    check_deep_gas_wells()
    check_equation_by_hand()
    check_equation_of_state()
    check_lean_gas()
    check_lean_limits()
    check_condensation()
    check_integration()
    check_lean_integration()
    check_printed_liquid_columns()
    check_two_levels_by_hand()
    check_inflow()
    check_water_cut_code()
    check_corners()
    check_refusals()
    check_damaged_inflow()
    print("well and inflow_corners reproduce their cases through wellkit.call")


if __name__ == "__main__":
    main()
