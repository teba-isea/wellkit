"""Printed and hand-worked cases of pcp, diluent, diagnostics and ForecastClock promotions.

Every expectation is a value a source prints or arithmetic written out here, and every result
comes from ``wellkit.call`` of the installed package and goes through JSON both ways.
"""

import json
import warnings
from datetime import date, timedelta
from math import exp, isclose, log, sqrt
from pathlib import Path

from wellkit import ExperimentalWarning

warnings.filterwarnings("error", category=ExperimentalWarning)

from wellkit import call, decline, diagnostics, diluent, dumps, from_dict, loads, multiphase, pcp
from wellkit import production_clock, series, to_dict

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


def printed(value_and_tolerance, computed):
    value, tolerance = value_and_tolerance
    assert abs(computed - value) <= tolerance, (computed, value, tolerance)


def check_pcp():
    cases = case("pcp-performance")
    for geometry in cases["geometry"]:
        pump = run("pcp.displacement_from_geometry", {key: geometry[key] for key in (
            "eccentricity_mm", "rotor_diameter_mm", "stator_pitch_mm", "radial_clearance_mm")})
        if "volume_per_revolution_cm3" in geometry:
            printed(geometry["volume_per_revolution_cm3"], pump.volume_per_revolution_cm3)
            # 42 US gallons of 231 cubic inches is 0.158987294928 m3.
            printed(geometry["displacement_m3_per_d_per_rpm"],
                    pump.displacement_bbl_day_per_rpm * 0.158987294928)
            continue
        # A measured rate over the displaced rate, as the paper reports efficiency.
        fluid = survives(pcp.IntakeFluid(1000, 1, 1, 0))
        efficiency = run("pcp.volumetric_efficiency", {
            "displacement_bbl_day_per_rpm": pump.displacement_bbl_day_per_rpm,
            "speed_rpm": geometry["speed_rpm"], "oil_rate_stb_day": geometry["rate_bbl_day"],
            "water_rate_stb_day": 0, "fluid": to_dict(fluid)})
        printed(geometry["efficiency_percent"], 100 * efficiency.surface_efficiency)

    intake = cases["intake_volumes"]
    fluid = survives(pcp.IntakeFluid(
        intake["intake_pressure_psia"], intake["oil_fvf_rb_per_stb"],
        intake["water_fvf_rb_per_stb"], intake["free_gas_bbl_day"] / intake["oil_rate_stb_day"]))
    result = run("pcp.volumetric_efficiency", {
        "displacement_bbl_day_per_rpm": 10, "speed_rpm": 400,
        "oil_rate_stb_day": intake["oil_rate_stb_day"],
        "water_rate_stb_day": intake["water_rate_stb_day"], "fluid": to_dict(fluid)})
    printed(intake["intake_oil_bbl_day"], result.intake_oil_bbl_day)
    printed(intake["intake_total_bbl_day"], result.intake_total_bbl_day)
    printed(intake["gas_percent"], 100 * result.intake_gas_fraction)
    assert isclose(result.surface_efficiency, 3500 / 4000)


def api(kg_m3):
    return 141.5 * 999.016 / kg_m3 - 131.5


def check_diluent():
    cases = case("diluent")
    for blend in cases["shrinkage"]:
        total = blend["crude_m3"] + blend["diluent_m3"]
        result = run("diluent.blend_density", {
            "crude_api": api(blend["crude_kg_m3"]), "diluent_api": api(blend["diluent_kg_m3"]),
            "diluent_fraction": blend["diluent_m3"] / total, "fraction_basis": "volume",
            "volume_method": "api_12_3"})
        printed((blend["shrinkage_percent"], blend["percent_tolerance"]),
                100 * result.shrinkage_fraction)
        printed((blend["shrinkage_m3"], blend["volume_tolerance_m3"]),
                result.shrinkage_fraction * total)
        if "blend_kg_m3" in blend:
            printed((blend["blend_kg_m3"], blend["density_tolerance_kg_m3"]),
                    result.blend_specific_gravity * 999.016)
    shared = cases["diluent_for_density"]
    for row in shared["cases"]:
        result = run("diluent.diluent_for_api", {
            "crude_api": api(row["crude_kg_m3"]), "diluent_api": api(row["diluent_kg_m3"]),
            "target_api": api(shared["target_kg_m3"]), "volume_method": "api_12_3"})
        printed((row["diluent_m3"], shared["tolerance_m3"]),
                result.diluent_per_crude * shared["crude_m3"])


def check_ideal_mixing():
    # James's volumes with ideal mixing, by hand: 10000 m3 of 845 and 1500 m3 of 645 kg/m3 weigh
    # 9417500 kg in 11500 m3, and the diluent is 967500 kg of them.
    for basis, fraction in (("volume", 1500 / 11500), ("mass", 967_500 / 9_417_500)):
        result = run("diluent.blend_density", {
            "crude_api": api(845), "diluent_api": api(645), "diluent_fraction": fraction,
            "fraction_basis": basis, "volume_method": "ideal"})
        assert isclose(result.blend_specific_gravity * 999.016, 9_417_500 / 11_500)
        assert isclose(result.diluent_volume_fraction, 1500 / 11500)
        assert isclose(result.diluent_mass_fraction, 967_500 / 9_417_500)
        assert result.shrinkage_fraction == 0
    dose = run("diluent.diluent_for_api", {
        "crude_api": api(845), "diluent_api": api(645), "target_api": api(9_417_500 / 11_500),
        "volume_method": "ideal"})
    assert isclose(dose.diluent_per_crude, 0.15, rel_tol=1e-9)


def history(volumes, active):
    """Ten day periods, prepared through JSON."""
    start = date(2020, 1, 1)
    periods = [series.Period(start + timedelta(10 * k), start + timedelta(10 * k + 10))
               for k in range(len(volumes))]
    reports = [production_clock.IntervalReport(p.start, p.stop, p.stop, v, a)
               for p, v, a in zip(periods, volumes, active) if v is not None]
    rows = run("production_clock.prepare_interval_history", {
        "reports": [to_dict(report) for report in reports],
        "periods": [to_dict(period) for period in periods],
        "start": start.isoformat(), "cutoff": periods[-1].stop.isoformat()})
    return [to_dict(row) for row in rows]


def check_chan():
    worked = case("chan-water-oil-ratio")["hand_worked"]
    oil = history(worked["oil"], worked["active_days"])
    water = history(worked["water"], worked["active_days"])
    for clock in ("calendar", "productive"):
        result = run("diagnostics.chan_diagnostic", {
            "oil_history": oil, "water_history": water, "clock": clock, "gaps": "bridge",
            "smoothing_decades": 0})
        assert [[p.elapsed_days, p.age_days, p.water_oil_ratio] for p in result.points] \
            == worked["points"][clock]
        assert [[e.elapsed_days, e.reason] for e in result.excluded] == worked["excluded"][clock]
        # Ages 5, 15, 25 with ratios 0, 1, 3: one sided at the first, Bourdet weights at the next.
        left, right = log(3), log(25 / 15)
        assert isclose(result.points[0].water_oil_ratio_derivative_per_day, 1 / left / 5)
        assert isclose(result.points[1].water_oil_ratio_derivative_per_day,
                       (1 / left * right + 2 / right * left) / (left + right) / 15)


def check_hall():
    cases = case("hall-plot")
    worked = cases["hand_worked"]
    request = {"injection_history": history(worked["volume"], worked["injecting_days"]),
               "pressures_psi": worked["pressure_psi"],
               "reservoir_pressure_psi": worked["reservoir_pressure_psi"], "prior_volume": 0,
               "smoothing_decades": 0}
    plot = run("diagnostics.hall_plot", request)
    assert [[p.elapsed_days, p.cumulative_volume, p.pressure_integral_psi_days]
            for p in plot.points] == worked["points"]
    assert [[e.elapsed_days, e.reason] for e in plot.excluded] == worked["excluded"]
    # Integral 1000, 4000, 7000 against ln of volume 1000, 3000, 6000.
    left, right = log(3), log(2)
    expected = (3000 / left, (3000 / left * right + 3000 / right * left) / (left + right),
                3000 / right)
    for point, value in zip(plot.points, expected):
        assert isclose(point.derivative_psi_days, value)
    omitted = run("diagnostics.hall_plot", request | {"reservoir_pressure_psi": "omitted"})
    assert [p.pressure_integral_psi_days for p in omitted.points] \
        == worked["omitted_reference_integral"]

    window = cases["three_point_window"]
    fit = run("diagnostics.hall_slope", {"plot": to_dict(plot), **{
        key: window[key] for key in ("start_volume", "stop_volume")}})
    assert isclose(fit.slope_psi_days_per_volume, window["slope"][0] / window["slope"][1])
    assert isclose(fit.intercept_psi_days, window["intercept"][0] / window["intercept"][1])
    numerator, denominator = window["rms_residual_squared"]
    assert isclose(fit.rms_residual_psi_days, sqrt(numerator / denominator))
    assert fit.point_count == 3


def check_forecast_clock():
    # q = 1000 exp(-0.01 x) STB/day over February 2024, 29 days, so the volume between two ages
    # is 100000 (exp(-0.01 a) - exp(-0.01 b)).
    start, end = date(2024, 2, 1), date(2024, 3, 1)
    basis = multiphase.GasStandard(14.73, 60)
    primary = multiphase.PrimaryCurve(decline.Arps(start, 1000, 0.01, 0), "STB/day")
    request = {"primary": to_dict(primary), "start": start.isoformat(),
               "horizon": end.isoformat(),
               "gor": to_dict(multiphase.ConstantRatio("GOR", 2)),
               "wor": to_dict(multiphase.ConstantRatio("WOR", 0)), "gas_basis": to_dict(basis)}

    def volume(a, b):
        return 100_000 * (exp(-0.01 * a) - exp(-0.01 * b))

    outage = [production_clock.Interruption(start, date(2024, 2, 11))]
    half = [production_clock.MonthlyAvailability(start, 0.5)]
    for clock, expected in (
        # Off for ten days: calendar age runs on, productive age starts when the well does.
        (production_clock.ForecastClock("calendar", interruptions=outage), volume(10, 29)),
        (production_clock.ForecastClock("productive", interruptions=outage,
                                        primary_active_days=0), volume(0, 19)),
        # Half of every day: half the calendar volume, or half as much age.
        (production_clock.ForecastClock("calendar", monthly=half), 0.5 * volume(0, 29)),
        (production_clock.ForecastClock("productive", monthly=half, primary_active_days=0),
         volume(0, 14.5)),
    ):
        survives(clock)
        for item in (*(clock.monthly or ()), *(clock.interruptions or ())):
            survives(item)
        result = run("multiphase.forecast_oil_continuous", request | {"clock": to_dict(clock)})
        assert isclose(result.rows[0].oil.volume, expected, rel_tol=1e-11), (clock, expected)
        assert isclose(result.rows[0].gas.volume, 2 * expected, rel_tol=1e-11)

    # A flat 2 MMscf/day off for ten of 29 days is 38 MMscf; times 4 bbl/MMscf is 152 bbl.
    gas = run("multiphase.forecast_gas_continuous", {
        "primary": to_dict(multiphase.PrimaryCurve(
            decline.Arps(start, 2_000_000, 0, 0), "scf/day")),
        "start": start.isoformat(), "horizon": end.isoformat(),
        "cgr": to_dict(multiphase.ConstantRatio("CGR", 4)),
        "wgr": to_dict(multiphase.ConstantRatio("WGR", 0)), "gas_basis": to_dict(basis),
        "clock": to_dict(production_clock.ForecastClock("calendar", interruptions=outage))})
    assert isclose(gas.rows[0].condensate.volume, 152, rel_tol=1e-12)

    # A power ratio stays experimental, with a clock too.
    power = {"wellkit": "0", "type": "multiphase.PowerRatio", "data": {}}
    refused = call("multiphase.forecast_oil_continuous", request | {
        "gor": power, "clock": to_dict(production_clock.ForecastClock("calendar"))})
    assert refused["error"]["code"] == "experimental_operation"


def main():
    check_pcp()
    check_diluent()
    check_ideal_mixing()
    check_chan()
    check_hall()
    check_forecast_clock()


if __name__ == "__main__":
    main()
