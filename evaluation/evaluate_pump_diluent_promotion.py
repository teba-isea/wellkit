"""Printed and hand-worked cases of the pcp and diluent functions made stable after the first ones.

Every expectation is a value a source prints or arithmetic written out in the case file, and
every result comes from ``wellkit.call`` of the installed package and goes through JSON both ways.
"""

import json
import warnings
from itertools import product
from math import isclose, pi, sqrt
from pathlib import Path
from statistics import median

from wellkit import ExperimentalWarning

warnings.filterwarnings("error", category=ExperimentalWarning)

from wellkit import call, dumps, from_dict, loads, pcp, to_dict  # noqa: E402

CASES = Path(__file__).resolve().parents[1] / "specs" / "cases"


def case(name):
    return json.loads((CASES / f"{name}.json").read_text(encoding="utf-8"))


def survives(record):
    assert loads(dumps(record)) == record == from_dict(json.loads(json.dumps(to_dict(record))))
    return record


def run(operation, request):
    reply = json.loads(json.dumps(call(operation, request), allow_nan=False))
    assert reply["ok"], reply
    assert reply["operation"] == {"id": operation, "contract": 1}
    return survives(from_dict(reply["result"]))


def refused(operation, request):
    reply = call(operation, request)
    assert not reply["ok"], reply
    return reply["error"]


def near(computed, expected, tolerance):
    assert abs(computed - expected) <= tolerance, (computed, expected, tolerance)


def api(kg_m3):
    return 141.5 * 999.016 / kg_m3 - 131.5


def check_net_crude():
    cases = case("diluent")
    hand = cases["net_crude_by_hand"]
    for row in hand["cases"]:
        result = run("diluent.net_crude", {
            "gross_liquid_stb": row["gross_stb"], "water_sediment_fraction": row["water_fraction"],
            "water_sediment_basis": row["basis"], "diluent_stb": row["diluent_stb"],
            "interval_days": 1, "crude_api": None, "diluent_api": None, "volume_method": "ideal",
            **hand["errors"]})
        near(result.net_crude_stb, row["net_crude_stb"], 1e-9)
        near(result.water_sediment_stb, row["water_sediment_stb"], 1e-9)
        for part, expected in zip(result.error_parts, row["error_parts_stb"], strict=True):
            near(part.error_stb_d, expected, 1e-9)
        assert isclose(result.error_stb_d, sqrt(row["error_squared"]), rel_tol=1e-12)
        assert result.diagnostics == tuple(row["diagnostics"]), row

    # Two printed blends solved backwards: gross and diluent must return the printed crude.
    for blend in cases["shrinkage"]:
        crude, light, lost = (blend[key] for key in ("crude_m3", "diluent_m3", "shrinkage_m3"))
        result = run("diluent.net_crude", {
            "gross_liquid_stb": (crude + light - lost) / 0.6, "water_sediment_fraction": 0.4,
            "water_sediment_basis": "blend", "diluent_stb": light, "interval_days": 1,
            "crude_api": api(blend["crude_kg_m3"]), "diluent_api": api(blend["diluent_kg_m3"]),
            "volume_method": "api_12_3", **hand["errors"]})
        near(result.net_crude_stb, crude, 1.1 * blend["volume_tolerance_m3"])


def blend(rule, crude_cp, crude_kg_m3, diluent_cp, diluent_kg_m3, fraction, temperature_c):
    return run("diluent.blend_viscosity", {
        "temperature_f": 1.8 * temperature_c + 32, "crude_viscosity_cp": crude_cp,
        "diluent_viscosity_cp": diluent_cp, "crude_density_lbm_ft3": crude_kg_m3 / 16.018463,
        "diluent_density_lbm_ft3": diluent_kg_m3 / 16.018463, "diluent_mass_fraction": fraction,
        "rule": rule})


def check_double_log():
    # Equal densities, so that cP and cSt are proportional.
    printed = case("diluent")["double_log"]
    dose = run("diluent.diluent_for_viscosity", {
        "temperature_f": 212, "crude_viscosity_cp": printed["crude_cst"],
        "diluent_viscosity_cp": printed["diluent_cst"], "crude_density_lbm_ft3": 62.42796,
        "diluent_density_lbm_ft3": 62.42795, "target_viscosity_cp": printed["target_cst"],
        "rule": "refutas"})
    near(dose.diluent_mass_fraction, printed["diluent_mass_fraction"],
         printed["fraction_tolerance"])
    assert [item.rule for item in dose.by_rule] == ["refutas", "shu"]


def check_shu():
    """The six printed rows, each with the status that the rounding of its inputs gives it."""
    printed = case("diluent")["shu_calculated"]
    rounding, crude = printed["input_rounding"], (printed["crude_cp"], printed["crude_kg_m3"])
    for row in printed["rows"]:
        def reached(crude_moves):
            """The rule rises or falls with each input, so the corners hold its extremes."""
            values = [blend("shu", crude[0] + a * rounding["crude_cp"] * crude_moves,
                            crude[1] + b * rounding["crude_kg_m3"] * crude_moves,
                            row["diluent_cp"] + c * rounding["diluent_cp"],
                            row["diluent_kg_m3"] + d * rounding["diluent_kg_m3"],
                            printed["diluent_mass_fraction"], printed["temperature_c"]
                            ).viscosity_cp for a, b, c, d in product((-1, 1), repeat=4)]
            half = printed["blend_cp_rounding"]
            return min(values) - half <= row["blend_cp"] <= max(values) + half

        status = ("agrees" if reached(0) else
                  "agrees_only_with_bitumen_rounding" if reached(1) else "disagrees")
        assert status == row["status"], (row["diluent"], status)

        # Equal masses, by hand: this is what fixes the basis of the printed 1:1.
        densities = [2 / (1 / (crude[1] + 0.5 * a) + 1 / (row["diluent_kg_m3"] + 0.5 * a))
                     for a in (-1, 1)]
        half = printed["blend_kg_m3_rounding"]
        follows = densities[0] - half <= row["blend_kg_m3"] <= densities[1] + half
        assert follows == (row["status"] != "disagrees"), row["diluent"]


def check_removed_rule():
    error = refused("diluent.blend_viscosity", {
        "temperature_f": 122, "crude_viscosity_cp": 871, "diluent_viscosity_cp": 0.28,
        "crude_density_lbm_ft3": 60.84, "diluent_density_lbm_ft3": 42.01,
        "diluent_mass_fraction": 0.06, "rule": "wallace_henry"})
    assert (error["code"], error["field"]) == ("unknown_rule", "rule")


def hydraulic_torque(displacement, intake, discharge):
    load = run("pcp.pump_load", {
        "displacement_bbl_day_per_rpm": displacement, "intake_pressure_psia": intake,
        "discharge_pressure_psia": discharge})
    assert load.diagnostics == ("not_shaft_torque", "not_for_sizing_alone")
    return load


def check_pump_load():
    cases = case("pcp-performance")
    printed, exact = cases["hydraulic_torque"], 1000 / (1440 * 2 * pi)
    constant, share, design = (printed[key] for key in (
        "printed_constant", "friction_share", "at_design_pressure"))
    for row, other in zip(printed["cases"], design["cases"], strict=True):
        displacement, pressure = row["displacement_m3_per_d_per_rpm"], row["rated_pressure_kpa"]
        load = hydraulic_torque(displacement / 0.158987294928, 100, 100 + pressure / 6.894757293168)
        near(load.hydraulic_torque_not_shaft_lbf_ft * 1.3558179483314,
             row["friction_torque_nm"] / share,
             0.5 / share + (constant - exact) * displacement * pressure)
        # A second printed set, of which only one row follows from the source's own constant.
        by_source = constant * displacement * design["differential_pressure_kpa"]
        assert (abs(by_source - other["torque_nm"]) <= 0.5) == other[
            "follows_from_printed_constant"], other

    # Two sources print the total with a constant friction, which is taken off here.
    rows = [(case_["displacement_bbl_day_per_rpm"], case_["intake_pressure_psia"],
             case_["discharge_pressure_psia"],
             case_["total_torque_lbf_ft"][0] - case_["friction_torque_lbf_ft"], 0.0005)
            for case_ in cases["pump_torque"]]
    bench = cases["bench"]
    rows += [(bench["torque_displacement_bbl_day_per_rpm"], 0, row["differential_pressure_psi"],
              row["torque_lbf_ft"] - bench["friction_torque_lbf_ft"], 0.01)
             for row in bench["points"] if row["speed_rpm"] == 100]
    for displacement, intake, discharge, torque, half in rows:
        # Both use 0.0897, where the units give 0.0893576.
        load = hydraulic_torque(displacement, intake, discharge)
        near(load.hydraulic_torque_not_shaft_lbf_ft, torque,
             half + (0.0897 - 0.0893576) * displacement * (discharge - intake))

    for row in cases["bench_torque_rise"]["cases"]:
        load = hydraulic_torque(row["displacement_bbl_day_per_rpm"], 0, row["pressure_rise_psi"])
        ratio = row["torque_rise_lbf_ft"] / load.hydraulic_torque_not_shaft_lbf_ft
        assert round(ratio, 1) == row["ratio"], ratio


def pump_curve(viscosity, readings):
    return to_dict(pcp.PumpCurve(viscosity, tuple(
        survives(pcp.CurvePoint(*(reading[key] for key in (
            "speed_rpm", "differential_pressure_psi", "rate_bbl_day")))) for reading in readings)))


def curve_request(curves, displacement, speed, pressure, viscosity):
    return {"curves": curves, "displacement_bbl_day_per_rpm": displacement, "speed_rpm": speed,
            "differential_pressure_psi": pressure, "viscosity_cp": viscosity}


def check_curve_rate():
    cases = case("pcp-performance")
    bench = cases["bench"]
    pump, liquid = bench["displacement_bbl_day_per_rpm"], bench["test_viscosity_cp"]
    curve = pump_curve(liquid, bench["points"])
    for row in bench["points"]:
        read = run("pcp.curve_rate", curve_request(
            [curve], pump, row["speed_rpm"], row["differential_pressure_psi"], liquid))
        assert read.rate_low_bbl_day == read.rate_high_bbl_day == row["rate_bbl_day"]
        near(read.slip_low_bbl_day, row["slip_bbl_day"], 0.005)
    for row in cases["interpolation"]["cases"]:
        read = run("pcp.curve_rate", curve_request(
            [curve], pump, row["speed_rpm"], row["differential_pressure_psi"], liquid))
        near(read.rate_low_bbl_day, row["rate_bbl_day"], 1e-9)

    # One step outside the tested speeds, pressures and viscosities is refused.
    for speed, pressure, viscosity, code, limit in (
            (99, 500, liquid, "speed_outside_curve", 100),
            (301, 500, liquid, "speed_outside_curve", 300),
            (100, 2001, liquid, "pressure_outside_curve", 2000),
            (100, 500, liquid + 1, "viscosity_outside_curve", liquid)):
        error = refused("pcp.curve_rate", curve_request([curve], pump, speed, pressure, viscosity))
        assert (error["code"], error["context"]["limit"]) == (code, limit), error


def check_curve_error():
    """The published error: each inner pressure of the water test, read without its reading."""
    measured = case("pcp-performance")["measured_bench"]
    water = next(c for c in measured["curves"] if c["viscosity_cp"] == 0.5)["readings"]
    errors = []
    for left_out in water:
        same_speed = [r["differential_pressure_psi"] for r in water
                      if r["speed_rpm"] == left_out["speed_rpm"]]
        pressure = left_out["differential_pressure_psi"]
        if pressure in (min(same_speed), max(same_speed)):
            continue
        read = run("pcp.curve_rate", curve_request(
            [pump_curve(0.5, [r for r in water if r is not left_out])],
            measured["displacement_bbl_day_per_rpm"], left_out["speed_rpm"], pressure, 0.5))
        errors.append(100 * abs(read.rate_low_bbl_day / left_out["rate_bbl_day"] - 1))
    published = measured["one_pressure_left_out"]
    assert (len(errors), round(max(errors), 1), round(median(errors), 1)) == (
        published["readings"], published["largest_error_percent"],
        published["median_error_percent"]), (len(errors), max(errors), median(errors))


def main():
    check_net_crude()
    check_double_log()
    check_shu()
    check_removed_rule()
    check_pump_load()
    check_curve_rate()
    check_curve_error()


if __name__ == "__main__":
    main()
