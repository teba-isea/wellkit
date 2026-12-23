"""Independent hand-worked cases through the installed public API and JSON."""

import json
import warnings
from datetime import date
from math import exp, expm1, isclose

from wellkit import ExperimentalWarning

warnings.filterwarnings("error", category=ExperimentalWarning)

from wellkit import (
    call, decline, dumps, fluids, from_dict, loads, multiphase, production_clock, ratio_fit, reservoir,
    series, to_dict,
)


def check_route(operation, result, request):
    reply = json.loads(json.dumps(call(operation, request), allow_nan=False))
    assert reply["ok"], reply
    assert reply["operation"] == {"id": operation, "contract": 1}
    assert from_dict(reply["result"]) == loads(dumps(result)) == result


def check_gas_volume_factor():
    # Hand work: T = 140 + 459.67 = 599.67 degR and Tsc = 519.67 degR, so
    # Bg = 0.8*599.67*14.65/(519.67*2000) = 7028.1324/1039340 rcf/scf.
    # One barrel is 42*231/1728 = 539/96 ft3.
    request = {"pressure_psia": 2000, "temperature_f": 140, "z_factor": 0.8, "standard_z_factor": 1}
    state = fluids.gas_volume_factor_from_z(**request)
    assert isclose(state.formation_volume_factor_rcf_scf, 7028.1324 / 1039340, rel_tol=1e-14)
    assert isclose(state.formation_volume_factor_rb_scf, 7028.1324 / 1039340 * 96 / 539,
                   rel_tol=1e-14)
    check_route("fluids.gas_volume_factor_from_z", state, request)


def check_phases():
    month = date(2024, 2, 1)
    basis = multiphase.GasStandard(14.73, 60)
    oil = decline.MonthlyVolume(month, 290)
    gor, wor = multiphase.ConstantRatio("GOR", 600), multiphase.ConstantRatio("WOR", 0.5)

    # 145 bbl water / (290 STB oil + 145 bbl water) = 1/3.
    cut = multiphase.water_cut(oil_bbl=290, water_bbl=145)
    assert cut == 1 / 3
    assert multiphase.water_cut(oil_bbl=0, water_bbl=0) is None
    check_route("multiphase.water_cut", cut, {"oil_bbl": 290, "water_bbl": 145})

    # 290 STB × 600 scf/STB = 174,000 scf. Over 29 days that is 6,000 scf/day.
    # 290 STB × 0.5 bbl/STB = 145 bbl or 5 bbl/day.
    forecast = multiphase.forecast_oil([oil], gor=gor, wor=wor, gas_basis=basis)
    row, = forecast.rows
    assert (row.gas.volume, row.gas.average_rate, row.gas.cumulative) == (174_000, 6_000, 174_000)
    assert (row.water.volume, row.water.average_rate) == (145, 5)
    check_route("multiphase.forecast_oil", forecast, {
        "primary": [to_dict(oil)], "gor": to_dict(gor), "wor": to_dict(wor), "gas_basis": to_dict(basis),
    })

    # 58,000,000 scf = 58 MMscf. Multiply by 4 and 1 bbl/MMscf for 232 and
    # 58 bbl, respectively. Over 29 days those are 8 and 2 bbl/day.
    gas = multiphase.GasMonthlyVolume(month, 58_000_000)
    cgr, wgr = multiphase.ConstantRatio("CGR", 4), multiphase.ConstantRatio("WGR", 1)
    forecast = multiphase.forecast_gas([gas], cgr=cgr, wgr=wgr, gas_basis=basis)
    row, = forecast.rows
    assert (row.condensate.volume, row.condensate.average_rate) == (232, 8)
    assert (row.water.volume, row.water.average_rate) == (58, 2)
    check_route("multiphase.forecast_gas", forecast, {
        "primary": [to_dict(gas)], "cgr": to_dict(cgr), "wgr": to_dict(wgr), "gas_basis": to_dict(basis),
    })

    # 232 bbl / 58 MMscf = 4 bbl/MMscf. February is 29 days, so the calendar
    # midpoint is 14.5 days and the cumulative midpoint is 10 + 58/2 = 39 MMscf.
    condensate = decline.MonthlyVolume(month, 232)
    history = ratio_fit.derive_monthly_ratios(
        "CGR", [gas], [condensate], gas_basis=basis, prior_primary_volume=10_000_000,
    )
    observation, = history.observations
    assert (observation.value, observation.time_days, observation.cumulative_primary) == (4, 14.5, 39_000_000)
    assert history.closing_primary_volume == 68_000_000
    check_route("ratio_fit.derive_monthly_ratios", history, {
        "kind": "CGR", "primary": [to_dict(gas)], "associated": [to_dict(condensate)],
        "gas_basis": to_dict(basis), "prior_primary_volume": 10_000_000,
    })


def check_times():
    # January 21 to February 1 is 11 days. 220 bbl / 11 days = 20 bbl/day.
    # 220 bbl / 5.5 active days = 40 bbl/day, 5.5/11 = 0.5 availability.
    start, cutoff = date(2024, 1, 21), date(2024, 2, 1)
    period = series.Period(start, cutoff)
    report = production_clock.IntervalReport(start, cutoff, cutoff, 220, 5.5)
    history = production_clock.prepare_interval_history([report], periods=[period], start=start, cutoff=cutoff)
    row, = history
    assert (row.calendar_rate, row.active_rate, row.availability) == (20, 40, 0.5)
    assert (row.calendar_age_days, row.productive_age_days) == (5.5, 2.75)
    check_route("production_clock.prepare_interval_history", history, {
        "reports": [to_dict(report)], "periods": [to_dict(period)],
        "start": start.isoformat(), "cutoff": cutoff.isoformat(),
    })

    # Three points from 1 to 16 days have two log intervals with ratio √(16/1) = 4.
    grid = series.log_time_grid(1, 16, count=3)
    assert grid == (1, 4, 16)
    check_route("series.log_time_grid", grid, {"start": 1, "stop": 16, "count": 3})


def check_rectangle():
    # Ahmed and McKinney, Table 1.4, p. 1/34. These are shape factors, not J.
    for aspect, shape_factor in ((1, 30.8828), (2, 21.8369), (4, 5.3790)):
        well = reservoir.VerticalRectangle(
            permeability_m2=1e-12, thickness_m=10, viscosity_pa_s=0.001, well_radius_m=0.1,
            side_x_m=1000, side_y_m=1000 * aspect, skin=1,
        )
        result = reservoir.productivity(well)
        assert isclose(result.terms["dietz_shape_factor"], shape_factor, rel_tol=0.00017)
        if aspect == 1:
            # F = ½ ln[4 × 10⁶ m²/(1.781072418 × 30.8828 × 0.01 m²)] = 7.899780.
            # J = 2π × 10⁻¹² m² × 10 m / [0.001 Pa·s × (7.899780 + 1)]
            #   = 7.05993327 × 10⁻⁹ m³/(Pa·s). Tolerance allows the tabulated C_A difference.
            assert isclose(result.productivity_m3_per_pa_s, 7.05993327e-9, rel_tol=1e-5)
        check_route("reservoir.productivity", result, {"well": to_dict(well)})


def check_forecast():
    # Fetkovich finite aquifer, University of Mosul reservoir engineering tutorial
    # (Lec. 9, images 8-11 and 26-29), a teaching reprint of the method and not the 1971 paper.
    # We_max 211.9e6 bbl, p_i 2740 psi, J 62.2 bbl/(day psi), 365-day steps.
    barrel, psi, year = 0.158987294928, 6894.757293168, 365 * 86400.0
    encroachable, initial = 211.9e6, 2740
    storage = encroachable * barrel / (initial * psi)
    well = reservoir.ConstantProductivity(
        productivity_m3_per_pa_s=62.2 * barrel / 86400 / psi)

    def barrels(times, **arguments):
        arguments = dict(well=well, times_s=times, storage_m3_per_pa=storage, **arguments)
        result = reservoir.forecast(**arguments)
        check_route("reservoir.forecast", result, {
            key: to_dict(value) if key == "well" else [
                to_dict(item) for item in value] if key == "bottomhole_pressure_pa"
            and type(value) is tuple else list(value) if type(value) is tuple else value
            for key, value in arguments.items()})
        return [state.cumulative_m3 / barrel for state in result.states]

    # One step: the printed pressures and volume of each step. The tutorial prints its
    # factor 1 - exp(-J p_i dt / We_max) as 0.25439 (exact 0.254399, 3.5e-5 relative).
    # Step 4 multiplies its own factors to 9,659,654 and prints 9,660,727 (1.1e-4).
    for aquifer, pressure, printed, tolerance in (
            (2740, 2620, 2_360_811, 5e-5), (2709, 2395, 6_177_456, 5e-5),
            (2629.6, 2199, 8_471_378.4, 5e-5), (2520, 2029, 9_660_727, 1.5e-4)):
        volume, = barrels((year,), initial_pressure_pa=aquifer * psi,
                          bottomhole_pressure_pa=pressure * psi)
        assert isclose(volume, printed, rel_tol=tolerance), (volume, printed)

    # Four steps in one call. The tutorial restarts each step from an aquifer pressure
    # rounded to 1 psi or better, which can move each later increment by 0.5 psi.
    steps = tuple(reservoir.PressureInterval(k * year, (k + 1) * year, p * psi, p * psi)
                  for k, p in enumerate((2620, 2395, 2199, 2029)))
    volumes = barrels((year, 2 * year, 3 * year, 4 * year), initial_pressure_pa=initial * psi,
                      bottomhole_pressure_pa=steps)
    factor = -expm1(-62.2 * initial * 365 / encroachable)
    rounding = 0.5 * encroachable / initial * factor
    total = 0.0
    for index, (volume, printed, pressure) in enumerate(zip(
            volumes, (2_360_811, 8_538_267, 17_009_645, 26_670_372), (2620, 2395, 2199, 2029))):
        assert abs(volume - printed) <= 1.5e-4 * printed + index * rounding
        # Exact solution of the same steps in the tutorial's units.
        total += encroachable / initial * (initial * (1 - total / encroachable) - pressure) * factor
        assert isclose(volume, total, rel_tol=1e-12)


def check_forecast_tabulated():
    # OpenStax Calculus Volume 2, section 4.4: deer population, K 1,072,764,
    # P0 900,000, r 0.2311. With x = K - P, S = 1 and J(x) = r (K - x) / K the
    # tank obeys the same logistic equation, and cumulative volume is P - P0.
    capacity, start, growth, floor = 1_072_764.0, 900_000.0, 0.2311, 1e6
    head = capacity - start
    table = tuple(reservoir.ConstitutivePoint(floor + x, 1.0, growth / capacity * (capacity - x))
                  for x in (0.0, head))
    model = dict(table=table, initial_pressure_pa=floor + head, bottomhole_pressure_pa=floor,
                 inventory_reference_pressure_pa=floor)
    result = reservoir.forecast_tabulated((3.0, 33.0), **model)
    population = [start + state.cumulative_m3 for state in result.states]
    # The book prints P(3) as about 978,830 deer, a whole ten.
    assert abs(population[0] - 978_830) <= 5
    for time, value in zip((3.0, 33.0), population):
        exact = capacity * exp(growth * time) / (head / start + exp(growth * time))
        assert isclose(value, exact, rel_tol=1e-10)
    check_route("reservoir.forecast_tabulated", result, {
        "times_s": [3.0, 33.0], **model, "table": [to_dict(row) for row in table]})


def check_fit():
    # NIST StRD Misra1a, y = b1 (1 - exp(-b2 x)). These are dental adsorption data,
    # not well data; x is read as seconds and y as cumulative m3.
    rows = ((77.6, 10.07), (114.9, 14.73), (141.1, 17.94), (190.8, 23.93), (239.9, 29.61),
            (289.0, 35.18), (332.8, 40.02), (378.4, 44.82), (434.8, 50.76), (477.3, 55.05),
            (536.8, 61.01), (593.1, 66.40), (689.1, 75.47), (760.0, 81.78))
    drawdown = 1e7
    arguments = dict(
        observations=tuple(reservoir.CumulativeObservation(x, y) for x, y in rows),
        well=reservoir.ConstantProductivity(productivity_m3_per_pa_s=1e-8),
        parameters=reservoir.FitProductivityAndStorage(
            productivity_bounds_m3_per_pa_s=(1e-9, 1e-7), storage_bounds_m3_per_pa=(1e-6, 1e-3)),
        initial_pressure_pa=2e7, bottomhole_pressure_pa=1e7, fit_start_s=0, fit_stop_s=1e4)
    result = reservoir.fit(**arguments)
    # Certified b1, b2 and residual sum of squares.
    assert isclose(result.storage_m3_per_pa * drawdown, 238.94212918, rel_tol=1e-8)
    assert isclose(result.decay_per_s, 5.5015643181e-4, rel_tol=1e-8)
    assert isclose(result.sse, 0.12455138894, rel_tol=1e-9)
    check_route("reservoir.fit", result, {
        key: [to_dict(row) for row in value] if key == "observations"
        else to_dict(value) if key in ("well", "parameters") else value
        for key, value in arguments.items()})


if __name__ == "__main__":
    check_gas_volume_factor()
    check_phases()
    check_times()
    check_rectangle()
    check_forecast()
    check_forecast_tabulated()
    check_fit()
