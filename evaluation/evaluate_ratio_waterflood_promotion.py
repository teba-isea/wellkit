"""Hand-worked cases of PowerRatio and printed cases of linear_waterflood, through JSON.

Every expectation is arithmetic written out in specs/cases/power-ratio.json or a value that a
source prints in specs/cases/linear-waterflood.json. Every result comes from ``wellkit.call`` of
the installed package. Run ``python evaluation/evaluate_ratio_waterflood_promotion.py``.
"""

import json
import warnings
from datetime import date
from math import isclose, log
from pathlib import Path

from wellkit import ExperimentalWarning

warnings.filterwarnings("error", category=ExperimentalWarning)

from wellkit import (  # noqa: E402
    call, decline, dumps, from_dict, loads, multiphase, production_clock, to_dict, waterflood,
)

CASES = Path(__file__).resolve().parents[1] / "specs" / "cases"
BASIS = multiphase.GasStandard(14.73, 60)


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


def check_power_ratio():
    hand = case("power-ratio")
    window, tolerance = hand["window"], hand["relative_tolerance"]
    start = date.fromisoformat(window["start"])
    origin = date.fromisoformat(window["ratio_origin"])
    assert (start - origin).days == window["start_age_days"]
    assert (date.fromisoformat(window["horizon"]) - origin).days == window["end_age_days"]

    def near(computed, expected, what):
        assert isclose(computed, expected, rel_tol=tolerance), (what, computed, expected)

    def ratio(kind, anchor_days, value, early_slope, late_slope, minimum=0, maximum=None):
        return to_dict(survives(multiphase.PowerRatio(
            kind, origin, anchor_days, value, early_slope, late_slope, minimum, maximum)))

    def shape(row):
        return [row[key] for key in ("anchor_days", "value", "early_slope", "late_slope")]

    def row_of(phase, rate, decline_per_day, ratios, **options):
        curve = decline.Arps(start, rate, decline_per_day, 0)
        result = run(f"multiphase.forecast_{phase}_continuous", {
            "primary": to_dict(multiphase.PrimaryCurve(
                curve, "STB/day" if phase == "oil" else "scf/day")),
            "start": window["start"], "horizon": window["horizon"], "gas_basis": to_dict(BASIS),
            **ratios, **options})
        return result.rows[0]

    flat = hand["constant_rate"]
    for row in flat["cases"]:
        expected = row.get("volume") or row["volume_over_ln_16_9"] * log(16 / 9)
        limits = row["minimum"], row["maximum"]
        month = row_of("oil", flat["primary_rate"], 0, {
            "gor": ratio("GOR", *shape(row), *limits), "wor": ratio("WOR", *shape(row), *limits)})
        near(month.gas.volume, expected, row["name"])
        near(month.water.volume, expected, row["name"])

    halving = hand["halving_rate"]
    time = 28 / log(2)
    line = ratio("GOR", halving["anchor_days"], halving["value"], halving["slope"],
                 halving["slope"])
    dry = to_dict(multiphase.ConstantRatio("WOR", 0))
    month = row_of("oil", halving["primary_rate"], 1 / time, {"gor": line, "wor": dry})
    near(month.gas.volume, 900 * time * (4 + time / 2), "halving rate")

    gas = hand["gas_primary"]
    month = row_of("gas", gas["primary_rate_scf_day"], 0, {
        kind: ratio(kind.upper(), *shape(gas[kind])) for kind in ("cgr", "wgr")})
    near(month.condensate.volume, gas["condensate_over_ln_16_9"] * log(16 / 9), "CGR")
    near(month.water.volume, gas["water"], "WGR")

    timed = hand["clock"]
    line = ratio("GOR", timed["anchor_days"], timed["value"], timed["slope"], timed["slope"])
    outage = (production_clock.Interruption(date.fromisoformat(timed["off_from"]),
                                            date.fromisoformat(timed["off_until"])),)
    for clock in (
            production_clock.ForecastClock("calendar", interruptions=outage),
            production_clock.ForecastClock(
                "productive", interruptions=outage, primary_active_days=0,
                hydrocarbon_active_days=timed["active_age_at_start_days"])):
        month = row_of("oil", timed["primary_rate"], 0, {"gor": line, "wor": dry},
                       clock=to_dict(clock))
        near(month.gas.volume, timed[f"{clock.mode}_volume"], clock.mode)


def flood_request(table, initial, oil_cp, water_cp, volumes, oil_factor=1.0, water_factor=1.0):
    return {
        "relative_permeability": [
            to_dict(survives(waterflood.RelativePermeabilityPoint(*row))) for row in table],
        "relative_permeability_source": "measured", "initial_water_saturation": initial,
        "free_gas_saturation": 0, "oil_viscosity_cp": oil_cp, "water_viscosity_cp": water_cp,
        "oil_volume_factor_bbl_per_stb": oil_factor,
        "water_volume_factor_bbl_per_stb": water_factor, "oil_viscosity_relative_error": 0,
        "water_viscosity_relative_error": 0, "relative_permeability_ratio_relative_error": 0,
        "pore_volumes_injected": volumes}


def check_linear_waterflood():
    """The printed example has one stable, one disputed and one unstable front."""
    cases = case("linear-waterflood")
    printed = cases["perm_example_4_3"]
    tolerance = printed["tolerance"]["value"]
    readings = {}
    for row in printed["cases"]:
        result = run("waterflood.linear_waterflood", flood_request(
            printed["table"], printed["initial_water_saturation"], row["oil_cp"], row["water_cp"],
            [0.1, 1.0], printed["oil_volume_factor"], printed["water_volume_factor"]))
        assert abs(result.breakthrough_pore_volumes.value - row["oil_at_breakthrough"]) <= tolerance
        assert abs(result.front_mobility_ratio.value - row["front_mobility_ratio"]) <= row[
            "front_mobility_tolerance"]
        assert isclose(result.end_point_mobility_ratio.value, row["end_point_mobility_ratio"],
                       rel_tol=1e-12)
        # The two criteria, applied here to the printed ratios.
        stable = row["front_mobility_ratio"] <= 1 and row["end_point_mobility_ratio"] <= 1
        reading = "estimate" if stable else "upper_bound"
        assert {result.recovery_reading, *(p.recovery_reading for p in result.points)} == {
            reading}, (row, result.recovery_reading)
        assert result.stability == row["stability"]
        readings[result.stability] = result.recovery_reading
    assert readings == {"stable": "estimate", "disputed": "upper_bound", "unstable": "upper_bound"}

    green = cases["perm_example_4_2"]
    result = run("waterflood.linear_waterflood", flood_request(
        green["table"], green["initial_water_saturation"], green["oil_cp"], green["water_cp"],
        [volume for volume, _ in green["after_breakthrough"]]))
    for point, (_, oil) in zip(result.points, green["after_breakthrough"], strict=True):
        assert abs(point.oil_recovered_pore_volumes.value - oil) <= green["tolerance_oil"]


def main():
    check_power_ratio()
    check_linear_waterflood()


if __name__ == "__main__":
    main()
