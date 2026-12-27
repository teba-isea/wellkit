"""Independent hand-worked cases through the installed public API and JSON."""

import json
import warnings
from dataclasses import is_dataclass
from datetime import date
from fractions import Fraction
from math import exp, expm1, isclose, pi


warnings.filterwarnings("error", category=UserWarning)

from wellkit import (
    call, decline, dumps, fluids, from_dict, loads, multiphase, patterns, production_clock, ratio_fit,
    reservoir, series, spatial, sweep, to_dict,
)


# Contracts above 1 of the operations called here.
CONTRACTS = {"fluids.oil": 5, "reservoir.fit": 2, "well.annulus_pressure": 2}


def check_route(operation, result, request):
    reply = json.loads(json.dumps(call(operation, request), allow_nan=False))
    assert reply["ok"], reply
    assert reply["operation"] == {"id": operation, "contract": CONTRACTS.get(operation, 1)}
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


def check_continuous_and_fit():
    start, end = date(2024, 2, 1), date(2024, 3, 1)
    basis = multiphase.GasStandard(14.73, 60)
    # A flat 100 STB/day over 29 days is 2,900 STB; times 2 scf/STB is 5,800 scf.
    primary = multiphase.PrimaryCurve(decline.Arps(start, 100, 0, 0), "STB/day")
    gor, wor = multiphase.ConstantRatio("GOR", 2), multiphase.ConstantRatio("WOR", 0)
    oil = multiphase.forecast_oil_continuous(
        primary, start=start, horizon=end, gor=gor, wor=wor, gas_basis=basis)
    assert isclose(oil.rows[0].gas.volume, 5_800, rel_tol=1e-12)
    check_route("multiphase.forecast_oil_continuous", oil, {
        "primary": to_dict(primary), "start": "2024-02-01", "horizon": "2024-03-01",
        "gor": to_dict(gor), "wor": to_dict(wor), "gas_basis": to_dict(basis),
    })
    # A flat 2 MMscf/day over 29 days is 58 MMscf; times 4 bbl/MMscf is 232 bbl.
    primary = multiphase.PrimaryCurve(decline.Arps(start, 2_000_000, 0, 0), "scf/day")
    cgr, wgr = multiphase.ConstantRatio("CGR", 4), multiphase.ConstantRatio("WGR", 1)
    gas = multiphase.forecast_gas_continuous(
        primary, start=start, horizon=end, cgr=cgr, wgr=wgr, gas_basis=basis)
    assert isclose(gas.rows[0].condensate.volume, 232, rel_tol=1e-12)
    check_route("multiphase.forecast_gas_continuous", gas, {
        "primary": to_dict(primary), "start": "2024-02-01", "horizon": "2024-03-01",
        "cgr": to_dict(cgr), "wgr": to_dict(wgr), "gas_basis": to_dict(basis),
    })

    # Water ratios t/100 at calendar midpoints 15.5, 45 and 74.5 days; April is at 105.
    months = [date(2023, month, 1) for month in (1, 2, 3)]
    history = ratio_fit.derive_monthly_ratios(
        "WOR", [decline.MonthlyVolume(month, 200) for month in months],
        [decline.MonthlyVolume(month, volume) for month, volume in zip(months, (31, 90, 149))],
        gas_basis=basis)
    fit = ratio_fit.fit_monthly_ratio(history, domain="time", method="linear")
    check_route("ratio_fit.fit_monthly_ratio", fit, {
        "history": to_dict(history), "domain": "time", "method": "linear"})
    future = [decline.MonthlyVolume(date(2023, 4, 1), 200)]
    projected = ratio_fit.project_monthly_ratios(fit, future, gas_basis=basis, extrapolate=True)
    assert isclose(projected.values[0].value, 1.05, rel_tol=1e-12)
    check_route("ratio_fit.project_monthly_ratios", projected, {
        "fit": to_dict(fit), "primary": [to_dict(row) for row in future],
        "gas_basis": to_dict(basis), "extrapolate": True})


def check_water_and_gas():
    # Printed values: Blasingame, Texas A&M PVT notes (1988), examples A-3 and A-10.
    request = {"gas_specific_gravity": 0.605}
    critical = fluids.gas_pseudocritical_mccain(**request)
    assert abs(critical.pseudocritical_pressure_psia - 676.23) < 0.005
    assert abs(critical.pseudocritical_temperature_r - 353.56) < 0.005
    check_route("fluids.gas_pseudocritical_mccain", critical, request)

    request = {"temperature_f": 200, "pressure_psia": 2000, "salinity_weight_percent": 20}
    volume = fluids.water_saturated_volumetrics_mccain(**request)
    assert abs(volume.formation_volume_factor_rb_stb - 1.0361) < 5e-5
    check_route("fluids.water_saturated_volumetrics_mccain", volume, request)
    request["bubblepoint_pressure_psia"] = 2620
    ratio = fluids.water_solution_gas_mccain(**request)
    assert abs(ratio - 4.754) < 5e-4
    check_route("fluids.water_solution_gas_mccain", ratio, request)

    # Kareem et al. (2016), Fig. 10 reading.
    request = {"pressure_reduced": 3.0153, "temperature_reduced": 1.6155}
    z = fluids.gas_z_kareem(**request)
    assert isclose(z, 0.83, rel_tol=0.01)
    check_route("fluids.gas_z_kareem", z, request)

    # Gas law and real-gas density written out: T = 180 + 459.67 = 639.67 degR.
    request = {"gas_specific_gravity": 0.75, "pressure_psia": 2000, "temperature_f": 180}
    gas = fluids.gas_from_gravity(**request)
    bg = gas.z_factor * 639.67 * 14.65 / (519.67 * 2000)
    assert isclose(gas.formation_volume_factor_rcf_scf, bg, rel_tol=1e-13)
    density = 2000 * 0.75 * 28.9647 / (gas.z_factor * 10.732 * 639.67)
    assert isclose(gas.density_lbm_ft3, density, rel_tol=1e-13)
    check_route("fluids.gas_from_gravity", gas, request)

    # Fresh water at Pb: McCain (1991) eq. 52 gives 62.368 lbm/ft3 at standard conditions,
    # and eq. 59 (Osif) gives liquid compressibility with S = 0.
    request = {"temperature_f": 220, "pressure_psia": 3000, "salinity_weight_percent": 0,
               "bubblepoint_pressure_psia": 3000}
    water = fluids.water(**request)
    bw = water.equilibrium.formation_volume_factor_rb_stb
    assert isclose(water.equilibrium.density_lbm_ft3, 62.368 / bw, rel_tol=1e-13)
    assert isclose(water.compressibility_per_psi,
                   1 / (7.033 * 3000 - 537 * 220 + 403300), rel_tol=1e-13)
    check_route("fluids.water", water, request)


def check_oil():
    # SPE Handbook Example 6.1: Standing Pb 2,316 psia.
    handbook = fluids.BlackOil(temperature_f=120, stock_tank_api=37.9, gas_specific_gravity=0.804,
                               solution_gor_at_bubblepoint_scf_stb=769)
    request = {"fluid": to_dict(handbook)}
    bubblepoint = fluids.oil_bubblepoint(handbook)
    assert abs(bubblepoint - 2316) < 0.5
    check_route("fluids.oil_bubblepoint", bubblepoint, request)

    # Blasingame (1988), example A-9: co = 14.134e-6 1/psi at 4000 psia; Bo from the
    # definition co = -dln(Bo)/dp with co = K/p, so Bo/Bob = (Pb/p)^K.
    a9 = fluids.BlackOil(temperature_f=220, stock_tank_api=40.7, gas_specific_gravity=0.786,
                         solution_gor_at_bubblepoint_scf_stb=743.37)
    state = fluids.oil(a9, pressure_psia=4000)
    assert abs(state.compressibility_per_psi - 14.134e-6) < 5e-10
    pb = state.bubblepoint_pressure_psia
    bob = fluids.oil(a9, pressure_psia=pb).formation_volume_factor_rb_stb
    assert isclose(state.formation_volume_factor_rb_stb,
                   bob * (pb / 4000) ** (state.compressibility_per_psi * 4000), rel_tol=1e-13)
    check_route("fluids.oil", state, {"fluid": to_dict(a9), "pressure_psia": 4000})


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


def check_patterns():
    jan = date(2024, 1, 1)
    # 100 m3 shared 0.75 and 0.25 gives 75 and 25; 200 m3 with 10 % loss gives 135 and 45.
    memberships = [patterns.Membership("C", name, jan, None, factor, 0.1)
                   for name, factor in (("A", 0.75), ("B", 0.25))]
    volumes = [patterns.CompletionVolume(jan, "C", 100, 200)]
    wire = {"volumes": [to_dict(v) for v in volumes], "memberships": [to_dict(m) for m in memberships],
            "volume_unit": "m3"}
    rows = patterns.allocate_monthly(volumes, memberships, volume_unit="m3")
    assert [(r.production, r.injection) for r in rows] == [(75, 135), (25, 45)]
    check_route("patterns.allocate_monthly", rows, wire)
    balance = patterns.reconcile_monthly(volumes, memberships, volume_unit="m3")
    assert (balance[0].production_residual, balance[0].injection_residual) == (0, 0)
    check_route("patterns.reconcile_monthly", balance, wire)
    assigned = patterns.assign_monthly([jan], memberships)
    assert [(r.pattern_id, r.factor) for r in assigned] == [("A", 0.75), ("B", 0.25)]
    check_route("patterns.assign_monthly", assigned,
                {"months": ["2024-01-01"], "memberships": wire["memberships"]})

    key = patterns.PatternKey("S", "A")
    selection = patterns.Selection.of_pattern(key, ["C"])
    contributions = [patterns.MonthlyContribution(jan, key, "C", "r", 5)]
    total = patterns.aggregate_monthly(contributions, selection, patterns.Sum(), unit="m3")
    assert total[0].value == 5
    check_route("patterns.aggregate_monthly", total, {
        "contributions": [to_dict(c) for c in contributions], "selection": to_dict(selection),
        "reducer": to_dict(patterns.Sum()), "unit": "m3"})

    # A 3-4-5 triangle has area 3 x 4 / 2 = 6 m2.
    members = [patterns.ProjectedMember(n, r, x, y) for n, r, x, y in (
        ("I", "injector", 0, 0), ("P", "producer", 3, 0), ("Q", "producer", 3, 4))]
    planar = patterns.planar_geometry(members, coordinate_space="projected", length_unit="m",
                                      center_role="injector")
    assert planar.area == 6 and [d.distance for d in planar.distances] == [0, 3, 5]
    check_route("patterns.planar_geometry", planar, {
        "members": [to_dict(m) for m in members], "coordinate_space": "projected", "length_unit": "m",
        "center_role": "injector"})

    # On the WGS84 equator one degree of longitude is a pi / 180 = 111319.49079 m.
    geographic = [patterns.GeographicMember("I", "injector", 0, 0),
                  patterns.GeographicMember("P", "producer", 0, 1)]
    geodesic = patterns.geodesic_geometry(geographic, center_role="injector", datum="WGS84",
                                          angular_unit="degree")
    assert isclose(geodesic.distances[1].distance_m, 111319.49079327358, abs_tol=1e-6)
    check_route("patterns.geodesic_geometry", geodesic, {
        "members": [to_dict(m) for m in geographic], "center_role": "injector", "datum": "WGS84",
        "angular_unit": "degree"})


def check_sweep():
    # t = pi h phi (r2^2 - r1^2) / q = pi x 10 x 0.25 x 8 / (10 pi) = 2 days.
    model = sweep.RadialInjector(reservoir_rate=10 * pi, thickness=10, porosity=0.25, length_unit="m",
                                 time_unit="day", rate_unit="m3/day", rate_basis="reservoir")
    travel = sweep.radial_travel_time(model, start_radius=1, end_radius=3)
    assert isclose(travel.elapsed_time, 2)
    check_route("sweep.radial_travel_time", travel,
                {"model": to_dict(model), "start_radius": 1, "end_radius": 3})

    # One seed on the axis between equal wells 10 m apart.
    # t(x) = 2 pi h phi (L x^2/2 - x^3/3) / (q L), with q = 10 pi, h = 10, phi = 0.25.
    field = sweep.WellField(
        wells=[sweep.RadialWell("I", 0, 0, 10 * pi), sweep.RadialWell("P", 10, 0, -10 * pi)],
        coordinate_space="projected", length_unit="m", rate_unit="m3/day", rate_basis="reservoir")
    controls = sweep.TraceControls(metric_bounds=(-5, -5, 15, 5), seed_count=1, metric_seed_radius=1,
                                   metric_step=2, metric_stop_radius=0.5, max_steps=20,
                                   cancellation_tolerance=1e-12)
    timing = sweep.TimingControls(max_panel_length=0.1, max_panels=1000, exclusion_radius=0.25,
                                  minimum_speed=0, stagnation_tolerance=1e-12, minimum_forward_cosine=0.9)
    wire = {"well_field": to_dict(field), "permeability": to_dict(sweep.Isotropic()),
            "controls": to_dict(controls)}
    traced = sweep.trace(field, permeability=sweep.Isotropic(), controls=controls)
    assert traced.physical_lines[0].termination == "producer_reached"
    check_route("sweep.trace", traced, wire)
    result = sweep.fronts(field, [0, 4], permeability=sweep.Isotropic(), thickness=10, porosity=0.25,
                          time_unit="day", controls=controls, timing_controls=timing)
    end = traced.physical_lines[0].points[-1][0]

    def clock(x):
        return (5 * x**2 - x**3 / 3) / 20

    assert isclose(result.timed_lines[0].metric_timing.elapsed_time, clock(end) - clock(1), rel_tol=1e-9)
    check_route("sweep.fronts", result, wire | {
        "times": [0, 4], "thickness": 10, "porosity": 0.25, "time_unit": "day",
        "timing_controls": to_dict(timing)})

    injectors, producers = [sweep.Injector("I", 90, 2)], [sweep.Producer("P", -90)]
    outcomes = [*traced.physical_lines, sweep.SeedTermination("I", 1, "terminated")]
    allocation = sweep.allocate(injectors, producers, outcomes, weighting=sweep.EqualSeeds(),
                                rate_unit="m3/day", rate_basis="reservoir")
    assert (allocation.pairs[0].assigned_rate, allocation.injectors[0].balance.unassigned_rate) == (45, 45)
    check_route("sweep.allocate", allocation, {
        "injectors": [to_dict(i) for i in injectors], "producers": [to_dict(p) for p in producers],
        "outcomes": [to_dict(o) for o in outcomes], "weighting": to_dict(sweep.EqualSeeds()),
        "rate_unit": "m3/day", "rate_basis": "reservoir"})

    partition = sweep.isolated_radial_partition(injectors[0], (0, Fraction(1, 4), 1),
                                                rate_unit="m3/day", rate_basis="reservoir")
    assert partition.arc_rates == (22.5, 67.5)
    check_route("sweep.isolated_radial_partition", partition, {
        "injector": to_dict(injectors[0]), "boundaries_in_turns": [0, "1/4", 1],
        "rate_unit": "m3/day", "rate_basis": "reservoir"})


def check_spatial():
    frame = {"crs": "LOCAL", "coordinate_unit": "m"}
    grid = spatial.Grid(x=(0.0, 1.0), y=(0.0, 1.0), values=(0.0, 1.0, 0.0, 1.0),
                        value_unit="m", **frame)
    centers = spatial.GridGeometry(x=(0.25,), y=(0.5,), **frame)
    samples = spatial.SampleSet(samples=tuple(spatial.Sample(x=x, y=y, value=x) for x, y in
                                              ((0.0, 0.0), (1.0, 0.0), (0.0, 1.0))),
                                value_unit="m", **frame)

    def square(low, high):
        ring = ((low, low), (high, low), (high, high), (low, high), (low, low))
        return spatial.Polygon(exterior=ring, **frame)

    def check(name, **arguments):
        result = getattr(spatial, name)(**arguments)
        request = {key: to_dict(value) if is_dataclass(value) else value
                   for key, value in arguments.items()}
        check_route(f"spatial.{name}", result, request)
        return result

    # v = x: 1 - 1 = 0 everywhere, 0.25 at x = 0.25, and the isoline of 0.25 is x = 0.25.
    assert check("subtract", left=grid, right=grid).values == (0, 0, 0, 0)
    assert check("resample_bilinear", source=grid, destination=centers).values == (0.25,)
    # The thin plate through three points of a plane is that plane.
    estimate = check("interpolate", samples=samples, destination=centers,
                     method=spatial.ThinPlate(max_neighbors=3))
    assert isclose(estimate.values[0], 0.25, rel_tol=1e-12)
    # Two samples 1 m apart at their midpoint: weights 1/2, variance 1/2 + 1/2 - 1/2.
    pair = spatial.SampleSet(samples=samples.samples[:2], value_unit="m", **frame)
    variance = check("kriging_variance", samples=pair,
                     destination=spatial.GridGeometry(x=(0.5,), y=(0.0,), **frame),
                     method=spatial.Kriging(variogram=spatial.LinearVariogram(nugget=0.0, slope=1.0),
                                            max_neighbors=2))
    assert variance.values == (0.5,) and variance.value_unit == "m²"
    assert check("convex_hull", samples=samples).exterior == ((0, 0), (1, 0), (0, 1), (0, 0))
    assert check("mask_centers", grid=grid, polygon=square(0.5, 2.0)).values == (None, None, None, 1)
    assert check("polygon_area", polygon=square(0.0, 2.0)) == 4
    # Cells of 1 m2: values 1 and 1 lie in x = 0.5 to 1.5, over a polygon of 4 m2.
    covered = check("coverage_integral", grid=grid, polygon=square(0.0, 2.0),
                    x_edges=[-0.5, 0.5, 1.5], y_edges=[-0.5, 0.5, 1.5])
    assert (covered.covered_area, covered.uncovered_area, covered.integral) == (2.25, 1.75, 1.5)
    pieces = check("overlay", left=square(0.0, 2.0), right=square(1.0, 3.0), operation="intersection")
    assert [spatial.polygon_area(piece) for piece in pieces] == [1]
    line, = check("contours", grid=grid, levels=[0.25], saddle="high")
    assert line.points == ((0.25, 0.0), (0.25, 1.0))


def check_aquifer_influx():
    # University of Mosul tutorial 8A: 100 md, 0.2, 0.8 cP, 1e-6 1/psi, 25 ft, 2000 ft. Its
    # W_eD readings are 0.24 to 0.30 % high and it rounds B = 22.38 to 22.4 bbl/psi.
    barrel, psi, half_year = 0.158987294928, 6894.757293168, 182.5 * 86400
    arguments = dict(
        times_s=[half_year * i for i in range(5)],
        boundary_pressures_pa=[p * psi for p in (2500, 2490, 2472, 2444, 2408)],
        initial_pressure_pa=2500 * psi, aquifer=reservoir.InfiniteRadialAquifer(
            permeability_m2=9.869233e-14, porosity=0.2, viscosity_pa_s=8e-4,
            total_compressibility_per_pa=1e-6 / psi, thickness_m=7.62, inner_radius_m=609.6,
            circle_fraction=1))
    result = reservoir.aquifer_influx(**arguments)
    check_route("reservoir.aquifer_influx", result,
                arguments | {"aquifer": to_dict(arguments["aquifer"])})
    for sample, printed in zip(result.samples[1:], (7798.56, 35691.75, 94154.677, 193088.47)):
        assert -0.0037 < sample.cumulative_influx_m3 / barrel / printed - 1 < -0.0030


if __name__ == "__main__":
    check_spatial()
    check_gas_volume_factor()
    check_water_and_gas()
    check_oil()
    check_phases()
    check_continuous_and_fit()
    check_times()
    check_rectangle()
    check_forecast()
    check_forecast_tabulated()
    check_aquifer_influx()
    check_fit()
    check_patterns()
    check_sweep()
