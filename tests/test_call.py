"""Exercise every stable JSON route through its installed entry point."""

import json
from dataclasses import is_dataclass, replace
from datetime import date, timedelta
from fractions import Fraction

import pytest

from wellkit import (
    changes, gas_deliverability as gd, WellkitError, __version__, call, decline as d, fluids, from_dict, production as p,
    multiphase as mp, production_clock as clock, ratio_fit as rf, reservoir, series as s,
    diagnostics, pcp, quality, rods, survey, tubing, viscosity, waterflood, well, diluent_plan, heavy_oil, pump_choice, pumped_test,
    relative_permeability, finite_aquifer, last_test, forecast_range, outcome,
    statistical_decline as sd, patterns as pt, spatial, sweep as sw, to_dict, typewell as t,
    well_allocation as wa,
)
from wellkit._registry import OPERATIONS
from wellkit.serialize import _export


JAN = date(2024, 1, 1)
FEB = date(2024, 2, 1)
MAR = date(2024, 3, 1)
CUTOFF = date(2024, 3, 31)
CURVE = d.Arps(JAN, 10, 0, 0)
DAILY = tuple(clock.prepare_interval_history(
    [clock.IntervalReport(start, stop, stop, 100, 29) for start, stop in ((JAN, FEB), (FEB, MAR))],
    periods=(s.Period(JAN, FEB), s.Period(FEB, MAR)), start=JAN, cutoff=MAR))
LEVEL = well.FluidLevel(JAN, 2000, "wellhead", 100, "gauge", 14.7)
ANNULUS_GAS = well.AnnulusGas(0.8, 80, 155, 5000)
INFLOW = {"tests": (well.WellTest(JAN, 200, 0.5, 1500),), "reservoir_pressure_psia": 2000,
          "bubblepoint_pressure_psia": 1800, "reservoir_pressure_uncertainty_psi": 50,
          "bottomhole_pressure_uncertainty_psi": 20, "rate_uncertainty_fraction": 0.05}
PAST_WELLS = {f"w{i}": tuple(pumped_test.PumpedWellTest(
    well=f"w{i}", date=date(2024, 1, 1 + 10 * k // 2), speed_rpm=100,
    liquid_without_diluent_stb_day=100 + (i + k) % 5) for k in range(5)) for i in range(12)}
PAST_MISSES = last_test.learn_misses(PAST_WELLS, quantity="liquid_without_diluent",
                                     age_limits_days=(90,))
TEST_TABLE = tuple(pumped_test.PumpedWellTest(
    well="a", date=day, oil_rate_stb_day=oil, water_rate_stb_day=20, diluent_rate_stb_day=40,
    liquid_without_diluent_stb_day=oil + 20, liquid_with_diluent_stb_day=oil + 60, diluent_injection="above_pump", speed_rpm=100,
    displacement_bbl_day_per_rpm=2, volumetric_efficiency=0.6, intake_pressure_psi=300,
    pressure_basis="gauge") for day, oil in ((FEB, 100), (MAR, 90)))
TABLE_WELLS = {"a": TEST_TABLE}
PUMPS_IN = (pumped_test.PumpInstallation(well="a", installed_on=JAN,
                                         displacement_bbl_day_per_rpm=2),)
CHANGE_ERRORS = {"displacement_bbl_day_per_rpm": 0.02, "speed_rpm": 0.01,
                 "liquid_with_diluent_stb_day": 0.03, "water_fraction": 0.05,
                 "diluent_rate_stb_day": 0.02}
RANGE_PAST = tuple(p.PastActivityForecast(f"w{i % 10}", 1000, 1000, 800 + 10 * i, issued, last)
    for i, issued, last in ((i, (date(2022, 12, 31), date(2023, 6, 30), date(2023, 12, 31))[i % 3],
                             (date(2023, 6, 1), date(2023, 12, 1), date(2024, 6, 1))[i % 3])
                            for i in range(30)))
RANGE_NOW = {"w0": p.ActivityForecast(date(2024, 6, 30), *(3 * (tuple(
    p.ScenarioVolume(date(2024, month, 31 if month in (7, 8, 10, 12) else 30), 100)
    for month in range(7, 13)),)), (1.0,) * 6, 3.0, 0.03, 0.15, 0.25, 0.25, ())}
DAILY_VALUES = tuple((date(2024, 1, 1 + day), value) for day, value in enumerate(
    (100, 101, 99, 0, 100, 102, 160, 158, 161, 159, 162, 160)))
HALL = {"injection_history": DAILY, "pressures_psi": (2000, 2100), "reservoir_pressure_psi": 1500,
        "prior_volume": 0, "smoothing_decades": 0}
VOLUMES = (d.MonthlyVolume(JAN, 310), d.MonthlyVolume(FEB, 290), d.MonthlyVolume(MAR, 310))
MONTHLY = {"history": VOLUMES, "model": d.Exponential(), "as_of": CUTOFF, "months": 1}
RATES = (d.RatePoint(FEB, 10), d.RatePoint(MAR, 9), d.RatePoint(CUTOFF, 8))
FIXED = d.RateTimeFixedB(b=0, reference_rate_bbl_day=10, rate_bounds_bbl_day=(1, 100),
                        decline_bounds_per_day=(0, 1))
FRACTION = {"interval": 1, "b": 0, "convention": "secant", "effective_unit": "fraction"}
WELLS = (t.MonthlyValue("a", JAN, 310), t.MonthlyValue("a", FEB, 290), t.MonthlyValue("a", MAR, 310))
OFFSETS = tuple(t.OffsetValue("a", offset, row.value) for offset, row in enumerate(WELLS))
OBS = ((JAN, 1), (FEB, 3))
PERIOD = s.Period(JAN, MAR)
NULL_POLICY = {"min_points": 1, "null_policy": "omit"}
METHOD = {"missing": "raise"}
BASIS = mp.GasStandard(14.73, 60)
WELL = reservoir.VerticalRectangle(permeability_m2=1e-12, thickness_m=10, viscosity_pa_s=0.001,
                                   well_radius_m=0.1, side_x_m=1000, side_y_m=1000, skin=1)
AQUIFER = reservoir.InfiniteRadialAquifer(
    permeability_m2=1e-13, porosity=0.2, viscosity_pa_s=0.001, total_compressibility_per_pa=1e-9,
    thickness_m=10, inner_radius_m=600, circle_fraction=1)
MEMBERSHIPS = (pt.Membership("C", "A", JAN, None, .75, .1),)
COMPLETION_VOLUMES = (pt.CompletionVolume(JAN, "C", 100, 200),)
KEY = pt.PatternKey("S", "A")
UNITS = {"length_unit": "m", "rate_unit": "m3/day", "rate_basis": "reservoir"}
FIELD = sw.WellField(wells=(sw.RadialWell("I", 0, 0, 100), sw.RadialWell("P", 10, 0, -100)),
                     coordinate_space="projected", **UNITS)
CONTROLS = sw.TraceControls(metric_bounds=(-5, -5, 15, 5), seed_count=2, metric_seed_radius=1,
                            metric_step=1, metric_stop_radius=.5, max_steps=50,
                            cancellation_tolerance=1e-12)
TIMING = sw.TimingControls(max_panel_length=.5, max_panels=1000, exclusion_radius=.25,
                           minimum_speed=0, stagnation_tolerance=1e-12, minimum_forward_cosine=.9)

GRID = spatial.Grid(x=(0.0, 1.0), y=(0.0, 1.0), values=(0.0, 1.0, None, 3.0), crs="LOCAL",
                    coordinate_unit="m", value_unit="u")
CENTERS = spatial.GridGeometry(x=(0.5,), y=(0.5,), crs="LOCAL", coordinate_unit="m")
SCATTER = spatial.SampleSet(samples=tuple(spatial.Sample(x=x, y=y, value=v) for x, y, v in (
    (0.0, 0.0, 1.0), (1.0, 0.0, 2.0), (0.0, 1.0, 3.0))), crs="LOCAL", coordinate_unit="m", value_unit="u")


def _square(low, high):
    return spatial.Polygon(exterior=((low, low), (high, low), (high, high), (low, high), (low, low)),
                           crs="LOCAL", coordinate_unit="m")

BLACK_OIL = fluids.BlackOil(temperature_f=150, stock_tank_api=35, gas_specific_gravity=.75,
                            solution_gor_at_bubblepoint_scf_stb=600)

HEAVY_OIL_AND_CONDENSATE = {
    "temperature_f": 122, "crude_viscosity_cp": 871, "diluent_viscosity_cp": 0.28,
    "crude_density_lbm_ft3": 60.84, "diluent_density_lbm_ft3": 42.01, "rule": "shu"}
PUMP_CURVES = tuple(pcp.PumpCurve(viscosity, tuple(
    pcp.CurvePoint(speed, pressure, 4 * speed - slip * pressure)
    for speed in (100, 300) for pressure in (0, 2000))) for viscosity, slip in ((1, 0.1), (100, 0.05)))

PIPE = {"stations": (tubing.Station(0, 0, 100), tubing.Station(3000, 2500, 100)),
        "sections": (tubing.TubingSection(3000, 2.992, 0.0018),),
        "fluid": tuple(tubing.FluidPoint(100, pressure, 1, 60, 800) for pressure in (50, 6000)),
        "liquid_rate_stb_day": 300, "wellhead_pressure_psia": 100, "step_tolerance_psi": 0.1}
CROSSING = {"inflow": well.calibrate_inflow(**INFLOW),
            "outflow": (tubing.OutflowPoint(0, 2000), tubing.OutflowPoint(1000, 2600, 2500, 2700)),
            "inflow_to_node_psi": 100, "pressure_tolerance_psi": 0.1,
            "pump": (tubing.PumpPoint(0, 300, 280, 310), tubing.PumpPoint(2000, 100)),
            "inflow_alternatives": tubing.inflow_corners(**INFLOW)}

_VISCOSITY_POINTS = (viscosity.ViscosityPoint(temperature_f=122, viscosity_cp=3180, density_lbm_ft3=62.13),
                     viscosity.ViscosityPoint(temperature_f=302, viscosity_cp=62, density_lbm_ft3=58.4))
_GAS_POINTS = tuple(gd.FlowPoint(gas_rate_mscf_day=q, flowing_pressure_psia=p,
                                 shut_in_pressure_psia=2000) for q, p in ((1000, 1800), (2000, 1500)))
_GAS_PSEUDO = tuple(gd.PseudoPressurePoint(
    gas_rate_mscf_day=q, flowing_pseudo_pressure_psia2_cp=p, shut_in_pseudo_pressure_psia2_cp=3e8)
    for q, p in ((1000, 2.6e8), (2000, 2.0e8)))

_PERMEABILITY_ENDS = {"connate_water_saturation": 0.2, "residual_oil_saturation": 0.2,
                      "water_end_point": 0.4, "oil_end_point": 0.9}

_SURVEY = survey.Survey((survey.SurveyStation(0, 0, 0), survey.SurveyStation(1500, 30, 45),
                         survey.SurveyStation(3000, 60, 45)), max_spacing_ft=2000)
REQUESTS = {
    "gas_deliverability.fit_back_pressure": {"points": _GAS_POINTS, "stabilized_point": None},
    "gas_deliverability.fit_laminar_turbulent": {"points": _GAS_POINTS,
                                                 "stabilized_point": _GAS_POINTS[1]},
    "gas_deliverability.rate_at_pressure": {
        "fit": gd.fit_back_pressure(_GAS_POINTS, stabilized_point=None), "flowing_pressure_psia": 500},
    "gas_deliverability.rate_at_pseudo_pressure": {
        "fit": gd.fit_laminar_turbulent(_GAS_PSEUDO, stabilized_point=None),
        "flowing_pseudo_pressure_psia2_cp": 1e8},
    "heavy_oil.solubility": {"stock_tank_api": 9.0, "temperature_f": 160,
                             "gas_specific_gravity": 0.8, "solution_gor_scf_stb": 80,
                             "correlation": "valko_mccain_2003"},
    "heavy_oil.state": {"stock_tank_api": 8.5, "temperature_f": 120, "dead_oil_viscosity_cp": 20000,
                        "solution_gor_scf_stb": 80, "gas_specific_gravity": 0.6,
                        "pressure_psia": 900, "bubblepoint_pressure_psia": 600},
    "viscosity.fit_temperature": {"points": _VISCOSITY_POINTS},
    **{f"finite_aquifer.{name}_influx": {
        "times_s": (0, 3e7, 6e7), "boundary_pressures_pa": (2e7, 1.9e7, 1.85e7),
        "initial_pressure_pa": 2e7, "aquifer": finite_aquifer.FiniteRadialAquifer(
            permeability_m2=1e-13, porosity=0.2, viscosity_pa_s=0.001,
            total_compressibility_per_pa=1e-9, thickness_m=10, inner_radius_m=1000,
            outer_radius_m=5000, circle_fraction=1)} for name in ("fetkovich", "carter_tracy")},
    "viscosity.viscosity_at": {"line": viscosity.fit_temperature(_VISCOSITY_POINTS),
                               "temperature_f": 180, "density_lbm_ft3": 61, "outside": "refuse"},
    "tubing.operating_points": CROSSING,
    "tubing.tubing_pressure": PIPE,
    "tubing.gas_liquid_fluid": {
        "oil_model": "black_oil", "stock_tank_api": 32, "gas_specific_gravity": 0.75,
        "gas_oil_ratio_scf_stb": 400, "water_fraction": 0, "temperatures_degf": (100, 175),
        "pressures_psia": (150, 1000), "surface_tension_dyn_cm": 25,
        "volume_factor_correlation": "standing_1947",
        "dead_oil_correlation": "ng_egbogah_1983"},
    "tubing.critical_flow_choke": {
        "correlation": "gilbert_1954", "choke_size_64ths": 32, "gas_liquid_ratio_scf_stb": 500,
        "wellhead_pressure_psia": 800},
    "tubing.minimum_unloading_rate": {
        "model": "turner_1969", "pressure_psia": 500, "temperature_degf": 100,
        "gas_specific_gravity": 0.65, "inner_diameter_in": 2.441,
        "liquid_density_lb_per_ft3": 67, "surface_tension_dyn_cm": 60},
    "well.static_gas_column": {
        "surface_pressure_psia": 2000, "gas_specific_gravity": 0.65,
        "surface_temperature_degf": 80, "bottom_temperature_degf": 180, "depth_tvd_ft": 8000},
    "reservoir.volumetric_oil_in_place": {
        "area_acres": (320, 400, 520), "net_thickness_ft": 40, "porosity": 0.25,
        "water_saturation": 0.25, "oil_volume_factor_rb_stb": 1.2},
    "reservoir.volumetric_gas_in_place": {
        "area_acres": 400, "net_thickness_ft": 40, "porosity": (0.2, 0.25, 0.3),
        "water_saturation": 0.25, "gas_volume_factor_rcf_scf": 0.005},
    "reservoir.oil_material_balance_by_point": {
        "points": tuple(reservoir.MaterialBalancePoint(
            pressure_pa=p, cumulative_oil_m3=n, cumulative_net_gas_m3=None,
            cumulative_net_water_m3=0, oil_volume_factor_m3_m3=bo, solution_gas_ratio_m3_m3=None,
            gas_volume_factor_m3_m3=None) for p, n, bo in ((3e7, 0, 1.30), (2.5e7, 1e4, 1.31))),
        "water_volume_factor_m3_m3": 1, "connate_water_saturation": 0.2,
        "water_compressibility_per_pa": 4e-10, "rock_compressibility_per_pa": 6e-10,
        "gas_cap_ratio": 0, "influx_m3": None},
    "tubing.gas_liquid_pressure": {
        "stations": PIPE["stations"], "sections": PIPE["sections"],
        "fluid": tuple(tubing.GasLiquidPoint(100, p, 50, 1.05, 55, 5, 30, 0.9, 0.015)
                       for p in (20, 5200)),
        "liquid_rate_stb_day": 500, "gas_liquid_ratio_scf_stb": 300,
        "gas_specific_gravity": 0.7, "wellhead_pressure_psia": 200, "step_tolerance_psi": 1.0},
    "tubing.inflow_corners": INFLOW,
    "well.annulus_pressure": {
        "level": LEVEL, "gas": ANNULUS_GAS, "depth_tvd_ft": 5200, "intake_tvd_ft": 5000,
        "oil_gradient_psi_per_ft": 0.35, "effective_oil_fraction": 0.6,
        "gradient_below_intake_psi_per_ft": 0.42},
    "well.annulus_pressure_two_levels": {
        "first": LEVEL, "second": replace(LEVEL, level_tvd_ft=4000, casing_pressure_psi=320),
        "gas": ANNULUS_GAS, "depth_tvd_ft": 5000, "intake_tvd_ft": 5000},
    "well.calibrate_inflow": INFLOW,
    "well.inflow_rate": {"inflow": well.calibrate_inflow(**INFLOW),
                         "bottomhole_pressure_psia": 500},
    "diagnostics.chan_diagnostic": {
        "oil_history": DAILY, "water_history": DAILY, "clock": "productive", "gaps": "split",
        "smoothing_decades": 0},
    "diagnostics.hall_plot": HALL,
    "diagnostics.hall_slope": {"plot": diagnostics.hall_plot(**HALL), "start_volume": 0,
                               "stop_volume": 1000},
    "forecast_range.monthly_forecast_ranges": {"past": RANGE_PAST, "forecasts": RANGE_NOW},
    "last_test.learn_misses": {"wells": PAST_WELLS, "quantity": "liquid_without_diluent",
                              "age_limits_days": (30,)},
    "last_test.rate_now": {"tests": PAST_WELLS["w0"], "misses": PAST_MISSES, "well": "w0",
                           "as_of": date(2024, 3, 1), "speed_rpm": 120, "level": 0.8},
    "last_test.next_test_due": {"tests": PAST_WELLS["w0"], "misses": PAST_MISSES, "well": "w0",
                                "as_of": date(2024, 3, 1), "max_relative_width": 0.5,
                                "level": 0.8},
    "last_test.compare_new_test": {
        "tests": PAST_WELLS["w0"], "misses": PAST_MISSES, "well": "w0", "level": 0.8,
        "new_test": pumped_test.PumpedWellTest(date=date(2024, 3, 1), speed_rpm=100,
                                                   liquid_without_diluent_stb_day=90)},
    "quality.check_series": {"observations": DAILY_VALUES, "stale_count": 2},
    "quality.check_tests": {"tests": (pumped_test.PumpedWellTest(
        oil_rate_stb_day=60, water_rate_stb_day=40, liquid_without_diluent_stb_day=90),),
                            "balance_tolerance": 0.02},
    "quality.find_level_shifts": {"observations": DAILY_VALUES, "trend": "level", "scale": "linear",
                                  "false_alarm_rate": 0.05,
                                  "declared": ((date(2024, 1, 7), "speed change"),)},
    "quality.find_outliers": {"observations": DAILY_VALUES, "half_window_days": 10, "trend": "line",
                              "scale": "log", "false_alarm_rate": 0.05,
                              "breaks": (date(2024, 1, 7),)},
    "quality.find_stops": {"observations": DAILY_VALUES, "stopped_at_or_below": 0},
    "quality.fit_line": {"x": (1, 2, 3, 4), "y": (2, 4, 6, 30), "method": "ransac"},
    "quality.review_series": {"observations": DAILY_VALUES, "stopped_at_or_below": 0,
                              "half_window_days": 10, "trend": "level", "scale": "linear",
                              "false_alarm_rate": 0.05,
                              "declared": ((date(2024, 1, 7), "speed change"),)},
    "pumped_test.by_well": {"tests": TEST_TABLE},
    "pumped_test.displacement_in_force": {"installations": PUMPS_IN, "well": "a",
                                          "on": CUTOFF},
    "pumped_test.with_pump_displacement": {"tests": TEST_TABLE, "installations": PUMPS_IN},
    "diluent.implied_crude_api": {"blend_api": 16, "diluent_api": 47, "crude_stb_d": 100,
                                  "diluent_stb_d": 40},
    "quality.repeatability": {"wells": TABLE_WELLS, "max_days": 40,
                              "max_speed_change_fraction": 0.2},
    "outcome.monthly_rate": {"month": date(2025, 4, 1), "oil_stb": 300, "water_stb": 100,
                             "producing_days": 20},
    "outcome.job_outcome": {
        "rates": tuple(outcome.JobRate(date=date(2025, 6, 1) + timedelta(days=k), oil_rate_stb_day=100 + (30 if k > 0 else 0) - k % 3,
                                       liquid_rate_stb_day=200, uptime_fraction=1)
                       for k in (*range(-60, 0), *range(1, 15))),
        "job_date": date(2025, 6, 1), "as_of": date(2025, 6, 20), "review_days": 14,
        "cohort": {name: tuple(outcome.JobRate(date=date(2025, 6, 1) + timedelta(days=k), oil_rate_stb_day=80)
                              for k in (*range(-60, 0), *range(1, 15))) for name in "abcde"},
        "events": (outcome.JobEvent(date=date(2025, 6, 5), kind="stop"),)},
    "changes.rate_state": {"test": TEST_TABLE[0], "balance_tolerance": 0.02},
    "changes.relative_errors": {"repeatability": tuple(
        quality.Repeatability(name, 0.05, 20, 5)
        for name in ("liquid_with_diluent", "water_fraction", "diluent")),
        "speed": 0.01, "displacement": 0.03},
    "well_allocation.test_rates": {"tests": TEST_TABLE, "quantity": "oil",
                                   "relative_error": 0.05},
    "last_test.suggest_age_limits": {"wells": PAST_WELLS, "quantity": "liquid_without_diluent",
                                     "most_classes": 2},
    "production.back_forecast_horizons": {"histories": {"a": VOLUMES}, "as_of": CUTOFF,
                                          "horizons": (1,)},
    "production.score_back_forecast": {"past": tuple(
        p.PastActivityForecast(well_, 100, 120, 110, date(2023, 6, 30), date(2023, 7, 1), 90, 95)
        for well_ in "ab"), "as_of": CUTOFF},
    "changes.explain_change": {
        "before": changes.RateState(date=date(2026, 1, 1), displacement_bbl_day_per_rpm=2,
            speed_rpm=100, liquid_with_diluent_stb_day=160, water_fraction=0.2, diluent_rate_stb_day=20,
            diluent_injection="below_pump", uptime_fraction=0.9),
        "after": changes.RateState(date=date(2026, 2, 1), displacement_bbl_day_per_rpm=2,
            speed_rpm=110, liquid_with_diluent_stb_day=170, water_fraction=0.25, diluent_rate_stb_day=20,
            diluent_injection="below_pump", uptime_fraction=0.8),
        "relative_errors": {"displacement_bbl_day_per_rpm": 0.02, "speed_rpm": 0.01,
            "liquid_with_diluent_stb_day": 0.03, "water_fraction": 0.05, "diluent_rate_stb_day": 0.02,
            "uptime_fraction": 0.02}},
    "diluent.blend_density": {"crude_api": 14, "diluent_api": 60, "diluent_fraction": 0.2,
                              "fraction_basis": "volume", "volume_method": "api_12_3"},
    "diluent.diluent_for_api": {"crude_api": 14, "diluent_api": 60, "target_api": 20,
                                "volume_method": "ideal"},
    "diluent.blend_viscosity": {**HEAVY_OIL_AND_CONDENSATE, "diluent_mass_fraction": 0.06},
    "diluent.diluent_for_viscosity": {**HEAVY_OIL_AND_CONDENSATE, "target_viscosity_cp": 250},
    "relative_permeability.corey": {**_PERMEABILITY_ENDS, "water_saturations": (0.2, 0.5, 0.8),
                                    "water_exponent": 3, "oil_exponent": 2},
    "relative_permeability.let": {**_PERMEABILITY_ENDS, "water_saturations": (0.2, 0.5, 0.8),
                                  "water": relative_permeability.LetShape(l=2, e=3, t=1.5),
                                  "oil": relative_permeability.LetShape(l=3, e=2, t=1.2)},
    "relative_permeability.fit_curve": {**_PERMEABILITY_ENDS, "model": "corey",
        "rows": tuple(waterflood.RelativePermeabilityPoint(*row) for row in (
            (0.26, 0.001, 0.73), (0.44, 0.027, 0.33), (0.68, 0.21, 0.02)))},
    "waterflood.linear_waterflood": {
        "relative_permeability": tuple(waterflood.RelativePermeabilityPoint(*row) for row in (
            (0.2, 0, 0.8), (0.4, 0.03, 0.3), (0.6, 0.13, 0.08), (0.8, 0.3, 0))),
        "relative_permeability_source": "measured", "initial_water_saturation": 0.2,
        "free_gas_saturation": 0, "oil_viscosity_cp": 5, "water_viscosity_cp": 0.5,
        "oil_volume_factor_bbl_per_stb": 1.1, "water_volume_factor_bbl_per_stb": 1,
        "oil_viscosity_relative_error": 0.1, "water_viscosity_relative_error": 0,
        "relative_permeability_ratio_relative_error": 0.2, "pore_volumes_injected": (0.2, 1)},
    "diluent.net_crude": {
        "gross_liquid_stb": 1000, "water_sediment_fraction": 0.3, "water_sediment_basis": "blend",
        "diluent_stb": 650, "interval_days": 1, "crude_api": 14, "diluent_api": 60,
        "volume_method": "api_12_3", "gross_liquid_relative_error": 0.02,
        "water_sediment_error": 0.02, "diluent_relative_error": 0.02},
    "pcp.displacement_from_geometry": {"eccentricity_mm": 10, "rotor_diameter_mm": 40,
                                       "stator_pitch_mm": 300, "radial_clearance_mm": 0},
    "pcp.curve_rate": {
        "curves": PUMP_CURVES, "displacement_bbl_day_per_rpm": 4, "speed_rpm": 200,
        "differential_pressure_psi": 1500, "viscosity_cp": 40},
    "pump_choice.check_pumps": {
        "options": (pump_choice.PumpOption("medium", 3.5, 1800, 300, None),),
        "intake_rate_with_diluent_bbl_day": 500, "intake_pressure_psia": 300, "discharge_pressure_psia": 1700,
        "efficiency_range": (0.6, 0.85), "friction_share_of_rated_torque": 0.2,
        "rod_sections": (rods.RodSection(3000, 1.25, 3.958, 1200, 0.97),),
        "surface_torque_limit_lbf_ft": 1500},
    "rods.rod_torque": {
        "sections": (rods.RodSection(3000, 1.25, 3.958, 1200, 0.97),),
        "hydraulic_torque_lbf_ft": 500, "pump_friction_torque_lbf_ft": 100, "speed_rpm": 150},
    "rods.rod_stress": {"rod_diameter_in": 1.25, "torque_lbf_ft": 900, "axial_load_lbf": 15000,
                        "yield_strength_psi": 85000},
    "rods.torque_margin": {"torque_lbf_ft": 900, "torque_limit_lbf_ft": 1500},
    "survey.positions": {"survey": _SURVEY, "depths_md_ft": (500, 2000)},
    "survey.doglegs": {"survey": _SURVEY},
    "survey.pump_seat": {"survey": _SURVEY, "top_md_ft": 2900, "bottom_md_ft": 3000,
                         "max_dogleg_deg_per_100ft": 2},
    "survey.rod_contact": {
        "survey": _SURVEY,
        "string": (survey.RodOnTubing(rods.RodSection(3000, 1.0, 2.992, 1200, 0.97), 2.4, 2.0, 25),),
        "friction_coefficient": 0.2, "axial_load_at_pump_lbf": 5000, "motion": "rotating"},
    "diluent_plan.diluent_balance": {
        "wells": (diluent_plan.WellDiluent(well="A", crude_stb_d=120, crude_api=8.5,
                                           diluent_api=47, diluent_stb_d=60),),
        "target_api": 16, "volume_method": "ideal"},
    "diluent_plan.share_diluent": {
        "wells": (diluent_plan.WellDiluent(well="A", crude_stb_d=120, crude_api=8.5,
                                           diluent_api=47, diluent_stb_d=None),),
        "total_diluent_stb_d": 40, "target_api": 16, "volume_method": "ideal"},
    "pcp.pump_load": {"displacement_bbl_day_per_rpm": 4, "intake_pressure_psia": 100,
                      "discharge_pressure_psia": 1600},
    "pcp.surface_efficiency": {
        "displacement_bbl_day_per_rpm": 4, "speed_rpm": 150, "liquid_with_diluent_stb_day": 390,
        "diluent_rate_stb_day": 90, "diluent_injection": "above_pump"},
    "pcp.volumetric_efficiency": {
        "displacement_bbl_day_per_rpm": 4, "speed_rpm": 100, "oil_rate_stb_day": 100,
        "water_rate_stb_day": 200, "fluid": pcp.IntakeFluid(500, 1.1, 1.0, 0.2)},
    "spatial.subtract": {"left": GRID, "right": GRID},
    "spatial.resample_bilinear": {"source": GRID, "destination": CENTERS},
    "spatial.interpolate": {"samples": SCATTER, "destination": CENTERS, "method": spatial.Kriging(
        variogram=spatial.LinearVariogram(nugget=0.0, slope=1.0), max_neighbors=3)},
    "spatial.kriging_variance": {"samples": SCATTER, "destination": CENTERS, "method": spatial.Kriging(
        variogram=spatial.LinearVariogram(nugget=0.0, slope=1.0), max_neighbors=3)},
    "spatial.convex_hull": {"samples": SCATTER},
    "spatial.mask_centers": {"grid": GRID, "polygon": _square(0.0, 1.0)},
    "spatial.polygon_area": {"polygon": _square(0.0, 1.0)},
    "spatial.coverage_integral": {"grid": GRID, "polygon": _square(-1.0, 1.0),
                                  "x_edges": (-0.5, 0.5, 1.5), "y_edges": (-0.5, 0.5, 1.5)},
    "spatial.overlay": {"left": _square(0.0, 2.0), "right": _square(1.0, 3.0), "operation": "union"},
    "spatial.contours": {"grid": GRID, "levels": (0.5,), "saddle": "high"},
    "patterns.aggregate_monthly": {
        "contributions": (pt.MonthlyContribution(JAN, KEY, "C", "r", 5),),
        "selection": pt.Selection.of_pattern(KEY, ("C",)), "reducer": pt.Mean(zero_policy="include"),
        "unit": "m3"},
    "patterns.allocate_monthly": {"volumes": COMPLETION_VOLUMES, "memberships": MEMBERSHIPS,
                                  "volume_unit": "m3"},
    "patterns.assign_monthly": {"months": (JAN, FEB), "memberships": MEMBERSHIPS},
    "patterns.geodesic_geometry": {
        "members": (pt.GeographicMember("I", "injector", 10, 20),
                    pt.GeographicMember("P", "producer", 10, 20.01)),
        "center_role": "injector", "datum": "WGS84", "angular_unit": "degree"},
    "patterns.planar_geometry": {
        "members": (pt.ProjectedMember("I", "injector", 0, 0), pt.ProjectedMember("P", "producer", 3, 4)),
        "coordinate_space": "projected", "length_unit": "m", "center_role": "injector"},
    "patterns.reconcile_monthly": {"volumes": COMPLETION_VOLUMES, "memberships": MEMBERSHIPS,
                                   "volume_unit": "m3"},
    "sweep.allocate": {
        "injectors": (sw.Injector("I", 100, 2),), "producers": (sw.Producer("P", -100),),
        "outcomes": (sw.Streamline("I", 0, ((1, 0), (10, 0)), "producer_reached", "P", 9),
                     sw.SeedTermination("I", 1, "terminated")),
        "weighting": sw.EqualSeeds(), "rate_unit": "m3/day", "rate_basis": "reservoir"},
    "sweep.fronts": {"well_field": FIELD, "times": (0, 1), "permeability": sw.Isotropic(),
                     "thickness": 10, "porosity": .25, "time_unit": "day", "controls": CONTROLS,
                     "timing_controls": TIMING},
    "sweep.isolated_radial_partition": {
        "injector": sw.Injector("I", 90, 2), "boundaries_in_turns": (0, Fraction(1, 4), 1),
        "rate_unit": "m3/day", "rate_basis": "reservoir"},
    "sweep.radial_travel_time": {
        "model": sw.RadialInjector(reservoir_rate=100, thickness=10, porosity=.2, time_unit="day",
                                   **UNITS | {"rate_unit": "m3/day"}),
        "start_radius": 1, "end_radius": 3},
    "sweep.trace": {"well_field": FIELD, "permeability": sw.Isotropic(), "controls": CONTROLS},
    "decline.convert_decline": {"value": .5, "from_period_days": 30, "to_period_days": 1,
                                "from_convention": "secant", "to_convention": "nominal", "b": .5,
                                "from_unit": "fraction", "to_unit": "percent"},
    "decline.eur_sensitivity": {
        "points": tuple(d.RatePoint(date(2024, month, 1), 100 * .9**month) for month in range(1, 7)),
        "start": JAN, "stop": date(2024, 7, 1), "b_scenarios": (0, 1), "as_of": date(2024, 7, 1),
        "historical_bbl": 1000, "minimum_rate_bbl_day": 5,
        "options": d.RateTimeOptions(rate_bounds_bbl_day=(1, 1000),
                                     decline_bounds_per_day=(0, .1))},
    "decline.solve_target_eur": {"anchor": JAN, "historical_bbl": 0, "target_total_bbl": 9000,
                                 "q0_bbl_day": 80, "b": .5, "minimum_rate_bbl_day": 20,
                                 "decline_bounds_per_day": (.001, .03)},
    "multiphase.forecast_gas": {
        "primary": (mp.GasMonthlyVolume(FEB, 58_000_000),),
        "cgr": mp.ConstantRatio("CGR", 4), "wgr": mp.ConstantRatio("WGR", 1), "gas_basis": BASIS,
    },
    "multiphase.forecast_oil": {
        "primary": VOLUMES, "gor": mp.ConstantRatio("GOR", 10), "gas_basis": BASIS,
        "wor": mp.MonthlyRatios("WOR", [mp.MonthlyRatio(volume.month, 0.5) for volume in VOLUMES]),
    },
    "multiphase.water_cut": {"oil_bbl": 3, "water_bbl": 1},
    "multiphase.forecast_gas_continuous": {
        "primary": mp.PrimaryCurve(d.Arps(FEB, 2_000_000, 0.01, 0), "scf/day"),
        "start": FEB, "horizon": date(2024, 4, 1), "cgr": mp.ConstantRatio("CGR", 4),
        "wgr": mp.ConstantRatio("WGR", 1), "gas_basis": BASIS, "minimum_rate_scf_day": 1_000_000,
    },
    "multiphase.forecast_oil_continuous": {
        "primary": mp.PrimaryCurve(d.ArpsProfile(FEB, 100, 0.01, 0.5), "STB/day"),
        "start": FEB, "horizon": date(2024, 4, 1), "gor": mp.ConstantRatio("GOR", 10),
        "wor": mp.ConstantRatio("WOR", 1), "gas_basis": BASIS, "availability": 0.9,
    },
    "ratio_fit.fit_monthly_ratio": {
        "history": rf.derive_monthly_ratios(
            "WOR", VOLUMES, [d.MonthlyVolume(volume.month, 10) for volume in VOLUMES], gas_basis=BASIS),
        "domain": "time", "method": "power",
    },
    "ratio_fit.project_monthly_ratios": {
        "fit": rf.fit_monthly_ratio(rf.derive_monthly_ratios(
            "WOR", VOLUMES, [d.MonthlyVolume(volume.month, 10) for volume in VOLUMES], gas_basis=BASIS),
            domain="time", method="linear"),
        "primary": (d.MonthlyVolume(date(2024, 4, 1), 100),), "gas_basis": BASIS, "extrapolate": True,
    },
    "production_clock.prepare_interval_history": {
        "reports": (clock.IntervalReport(JAN, MAR, MAR, 600, 30),),
        "periods": (PERIOD,), "start": JAN, "cutoff": MAR,
    },
    "ratio_fit.compare_monthly_ratio_fits": {
        "kind": "WOR",
        "primary": tuple(clock.MonthlyReport(date(2024, m, 1), date(2024, m + 1, 1), date(2024, m + 1, 1),
                                             300, None) for m in range(1, 6)),
        "associated": tuple(clock.MonthlyReport(date(2024, m, 1), date(2024, m + 1, 1), date(2024, m + 1, 1),
                                                30 + m, None) for m in range(1, 6)),
        "gas_basis": BASIS, "history_start": date(2024, 1, 1), "test_start": date(2024, 4, 1),
        "test_stop": date(2024, 6, 1),
        "candidates": (rf.RatioCandidate(label="time", domain="time", method="linear"),),
        "test_weights": ((date(2024, 4, 1), 1.0), (date(2024, 5, 1), 2.0)),
    },
    "decline.compare_monthly_rate_curves": {
        "reports": tuple(clock.MonthlyReport(date(2024, m, 1), date(2024, m + 1, 1), date(2024, m + 1, 1),
                                             3000 - 100 * m, 25) for m in range(1, 9)),
        "history_start": date(2024, 1, 1), "test_start": date(2024, 7, 1), "test_stop": date(2024, 9, 1),
        "candidates": (d.ArpsRateCandidate(label="exponential", b=0, options=d.RateTimeOptions(
            rate_bounds_bbl_day=(1, 1000), decline_bounds_per_day=(0, 0.03))),),
        "test_weights": ((date(2024, 7, 1), 1.0), (date(2024, 8, 1), 2.0)),
    },
    "ratio_fit.derive_monthly_ratios": {
        "kind": "WGR", "primary": (mp.GasMonthlyVolume(FEB, 58_000_000),),
        "associated": (d.MonthlyVolume(FEB, 29),), "gas_basis": BASIS,
    },
    "reservoir.fit": {
        "observations": tuple(reservoir.RateObservation(100.0*i, 0.1/i) for i in range(1, 6)),
        "well": WELL, "parameters": reservoir.FitStorage(storage_bounds_m3_per_pa=(1e-7, 1e-4)),
        "initial_pressure_pa": 2e7, "bottomhole_pressure_pa": 1e7,
        "fit_start_s": 0, "fit_stop_s": 1000,
    },
    "reservoir.forecast": {
        "well": reservoir.ConstantProductivity(productivity_m3_per_pa_s=1e-9),
        "times_s": (0.0, 500.0, 1500.0), "initial_pressure_pa": 2e7,
        "bottomhole_pressure_pa": (reservoir.PressureInterval(0, 1000, 1e7, 1e7),
                                   reservoir.PressureInterval(1000, 2000, 1e7, 5e6)),
        "storage_m3_per_pa": 1e-6,
    },
    "reservoir.forecast_tabulated": {
        "times_s": (86400.0,),
        "table": (reservoir.ConstitutivePoint(5e6, 8e-4, 2e-9),
                  reservoir.ConstitutivePoint(3e7, 1.2e-3, 4e-9)),
        "initial_pressure_pa": 2.5e7, "bottomhole_pressure_pa": 1e7,
        "inventory_reference_pressure_pa": 5e6,
        "options": reservoir.TabulatedOptions(max_evaluations=5000),
    },
    "reservoir.productivity": {"well": WELL},
    "reservoir.oil_material_balance": {
        "points": tuple(reservoir.MaterialBalancePoint(
            pressure_pa=2.5e7 - 1e6 * i, cumulative_oil_m3=1e4 * i, cumulative_net_gas_m3=1.2e6 * i,
            cumulative_net_water_m3=0, oil_volume_factor_m3_m3=1.3 - 0.01 * i,
            solution_gas_ratio_m3_m3=110 - 5 * i, gas_volume_factor_m3_m3=0.0045 + 2e-4 * i)
            for i in range(7)),
        "water_volume_factor_m3_m3": 1.0, "connate_water_saturation": 0.2,
        "water_compressibility_per_pa": 4e-10, "rock_compressibility_per_pa": 6e-10,
        "gas_cap_ratio": 0, "pressure_error_pa": 5e4, "initial_pressure_error_pa": 5e4,
        "production_relative_error": 0.01, "influx": reservoir.ScaledInflux(
            cumulative_shape=(0, 10, 30, 70, 130, 200, 290))},
    "reservoir.gas_material_balance": {
        "points": tuple(reservoir.GasMaterialBalancePoint(
            pressure_pa=pressure, z_factor=z, cumulative_gas_m3=gas)
            for pressure, z, gas in ((2.5e7, 0.91, 0), (2.2e7, 0.89, 3e7), (1.9e7, 0.88, 6.2e7))),
        "pressure_error_pa": 1e5, "initial_pressure_error_pa": 1e5,
        "production_relative_error": 0.01, "z_relative_error": 0.005},
    "reservoir.aquifer_influx": {
        "times_s": (0.0, 2.6e6, 5.2e6), "boundary_pressures_pa": (2e7, 1.99e7, 1.97e7),
        "initial_pressure_pa": 2e7, "aquifer": AQUIFER},
    "reservoir.aquifer_response": {
        "times_d": (0.0, 0.1, 1.0), "inner_boundary": "pressure_step",
        "exterior": reservoir.SealedAquifer(radius_ratio=2)},
    "reservoir.radial_rate": {"time_d": 0.5},
    "reservoir.radial_mean_rate": {"start_time_d": 1.0, "stop_time_d": 20.0},
    "reservoir.radial_surface_rate": {"elapsed_s": 3600.0, "scales": reservoir.RadialScales(
        permeability_m2=1e-13, thickness_m=10, viscosity_pa_s=0.001, porosity=0.2,
        total_compressibility_per_pa=1e-9, well_radius_m=0.1, initial_pressure_pa=2e7,
        bottomhole_pressure_pa=1e7, formation_volume_factor_m3_m3=1.2)},
    "series.log_time_grid": {"start": 1, "stop": 16, "count": 3},
    "decline.effective_to_nominal": {"effective": 0.2, **FRACTION},
    "decline.fit_cumulative_time": {
        "points": tuple(d.CumulativeTimePoint(date(2024, 1, 1 + t), 100.0 * t / (1 + 0.1 * t))
                        for t in (0, 3, 7, 12, 20)),
        "origin": JAN, "cumulative_origin_bbl": 0, "basis": "surface", "b": 0.5,
        "decline_bounds_per_day": (0, 1),
    },
    "decline.fit_fetkovich": {
        "points": tuple(d.RatePoint(date(2024, 2, t), 100.0 / t) for t in range(1, 9)),
        "origin": JAN},
    "decline.fit_late": {"points": RATES, "spec": FIXED, "origin": JAN, "bdf_since": FEB,
                         "bdf_until": CUTOFF, "basis": "single_phase_constant_pwf"},
    "decline.fit_monthly": {"history": VOLUMES, "spec": d.Exponential()},
    "decline.fit_interval_rate": {
        "reports": tuple(clock.IntervalReport(date(2024, m, 1), date(2024, m + 1, 1),
                                              date(2024, m + 1, 1), 300 - 20 * m, 25)
                         for m in range(1, 6)),
        "periods": tuple(s.Period(date(2024, m, 1), date(2024, m + 1, 1)) for m in range(1, 6)),
        "history_start": JAN, "cutoff": date(2024, 6, 1), "b": 0.5,
        "options": d.RateTimeOptions(rate_bounds_bbl_day=(1, 100), decline_bounds_per_day=(0, 1)),
    },
    "decline.fit_monthly_rate_window": {
        "reports": tuple(clock.MonthlyReport(date(2024, m, 1), date(2024, m + 1, 1),
                                             date(2024, m + 1, 1), 300 - 20 * m, 25)
                         for m in range(1, 6)),
        "history_start": JAN, "cutoff": date(2024, 6, 1), "b": 0.5,
        "options": d.RateTimeOptions(rate_bounds_bbl_day=(1, 100), decline_bounds_per_day=(0, 1)),
    },
    "decline.fit_rate_cumulative": {
        "points": (d.CumulativePoint(0, 10), d.CumulativePoint(10, 8)),
        "cumulative_origin_bbl": 0, "b": 0,
    },
    "decline.fit_rate_time": {"points": RATES, "spec": FIXED, "origin": JAN},
    "decline.forecast": {"curve": CURVE, "as_of": CUTOFF, "months": 1},
    "decline.forecast_to_limits": {"curve": CURVE, "start": JAN, "horizon": MAR},
    "decline.late_from_match": {"origin": JAN, "bdf_since": FEB, "at": MAR, "rate_bbl_day": 10,
                                "t_dd": 0.5, "q_dd": 0.6065306597126334, "b": 0,
                                "basis": "single_phase_constant_pwf"},
    "decline.nominal_to_effective": {"nominal": 0.2, **FRACTION},
    "decline.reanchor": {"curve": CURVE, "at": FEB},
    "decline.scale_to_monthly_volume": {"curve": CURVE, "observation": d.MonthlyVolume(FEB, 580)},
    "decline.scale_to_rate": {"curve": CURVE, "at": FEB, "rate_bbl_day": 20},
    "fluids.gas_from_gravity": {
        "gas_specific_gravity": .75, "pressure_psia": 2000, "temperature_f": 180,
    },
    "fluids.gas_pseudocritical_mccain": {"gas_specific_gravity": .65},
    "fluids.gas_z_kareem": {"pressure_reduced": 3, "temperature_reduced": 1.6},
    "fluids.oil": {"fluid": BLACK_OIL, "pressure_psia": 4000},
    "fluids.oil_bubblepoint": {"fluid": BLACK_OIL},
    "fluids.oil_dead_viscosity": {
        "stock_tank_api": 22, "temperature_f": 137, "correlation": "beggs_robinson_1975",
    },
    "fluids.sour_gas": {
        "gas_specific_gravity": .75, "co2_mole_fraction": .04, "h2s_mole_fraction": .06,
        "n2_mole_fraction": .01, "pressure_psia": 2000, "temperature_f": 180,
    },
    "fluids.water": {
        "temperature_f": 220, "pressure_psia": 3500, "salinity_weight_percent": 10,
        "bubblepoint_pressure_psia": 2500,
    },
    "fluids.water_saturated_volumetrics_mccain": {
        "temperature_f": 150, "pressure_psia": 2000, "salinity_weight_percent": 5,
    },
    "fluids.water_solution_gas_mccain": {
        "temperature_f": 150, "pressure_psia": 2000, "salinity_weight_percent": 5,
        "bubblepoint_pressure_psia": 2500,
    },
    "fluids.gas_volume_factor_from_z": {
        "pressure_psia": 2000, "temperature_f": 140, "z_factor": .8, "standard_z_factor": 1,
    },
    "fluids.water_viscosity_kestin": {
        "temperature_c": 75, "pressure_mpa": 20, "nacl_molality": 2.5,
    },
    "fluids.binary_gas_viscosity": {
        "components": (fluids.DiluteComponent("A", 0.25, 0.02, 1e-5),
                       fluids.DiluteComponent("B", 0.75, 0.04, 2e-5)),
        "interaction_viscosity_pa_s": 1.5e-5, "cross_section_ratio": 1.0, "temperature_k": 350,
        "model": fluids.DiluteLimit(),
    },
    "fluids.gas_from_composition": {
        "components": (fluids.PRComponent("C1", "hydrocarbon", 1.0, 190.564, 4599.2, 0.01142, "s"),),
        "interactions": (), "molar_masses": (fluids.ComponentMolarMass("C1", 16.0428, "s"),),
        "pressure_kpa": 5000, "temperature_k": 320, "standard_pressure_kpa": 101.325,
        "standard_temperature_k": 288.15,
    },
    "production.back_forecast_activity": {"histories": {"a": VOLUMES}, "as_of": CUTOFF, "months": 1},
    "production.compare_monthly": MONTHLY,
    "production.compare_monthly_or_persistence": MONTHLY,
    "production.forecast_monthly": MONTHLY,
    "production.forecast_monthly_with_activity": {"history": VOLUMES, "as_of": CUTOFF, "months": 1},
    "production.forecast_monthly_with_availability": {
        "history": tuple(p.AvailabilityVolume(row, hours) for row, hours in zip(VOLUMES, (744, 696, 744))),
        "as_of": CUTOFF, "months": 1, "future_fraction": 1,
    },
    "production.forecast_monthly_with_fallback": {"history": VOLUMES, "as_of": CUTOFF, "months": 1},
    "production.monthly_volumes_from_daily": {"days": OBS, "through": MAR},
    "production.persist_monthly": {"history": VOLUMES, "as_of": CUTOFF, "months": 1},
    "production.project_monthly_from_recent_rates": {
        "previous": VOLUMES[0], "latest": VOLUMES[1], "last_on_stream_fraction": 1,
        "coefficients": ((1, 0, 0),),
    },
    "production.tune_activity_weight": {
        "past": (p.PastActivityForecast("a", 10, 12, 11, JAN - timedelta(days=1), JAN),), "as_of": CUTOFF},
    "production.volume_prediction_interval": {
        "calibration": (p.VolumeCalibration(12, 10, 1), p.VolumeCalibration(12, 13, 1),
                        p.VolumeCalibration(12, 12, 1)),
        "forecast_bbl": 12, "scale_bbl": 1, "coverage": 0.5,
    },
    "series.average_daily_rate": {"volume": 600, "period": PERIOD, "volume_unit": "bbl"},
    "series.combine_columns": {"rows": ({"x": 2, "y": 3},), "reduction": s.Sum(),
                               "columns": ("x", "y"), **NULL_POLICY},
    "series.convert_series": {"values": (10, None), "source_unit": "x",
                              "conversion": s.UnitConversion(source_unit="x", target_unit="y", factor=2)},
    "series.cumulative_reduce": {"values": (1, 2), "reduction": s.Sum(), "reset_before": (),
                                 **NULL_POLICY},
    "series.difference_dates": {"start": JAN, "stop": MAR, "month_end": "clip"},
    "series.discount_flows": {"flows": (s.CashFlow(1, 10),), "effective_rate": 0.1,
                              "period_unit": "year", "value_unit": "USD"},
    "series.elapsed_time": {"start": JAN, "stop": MAR},
    "series.fit_polynomial": {"points": ((0, 1), (1, 2)), "degree": 1, **METHOD},
    "series.group_observations": {"observations": OBS, "periods": (PERIOD,)},
    "series.integrate": {"points": ((0, 1), (1, 2)), "method": s.Linear(), "start": 0, "stop": 1,
                         **METHOD},
    "series.interpolate": {"points": ((0, 1), (1, 2)), "method": s.Linear(), "queries": (0.5,),
                           "outside": "raise", **METHOD},
    "series.moving_reduce": {"values": (1, 2), "reduction": s.Sum(), "windows": ((0, 1),),
                             **NULL_POLICY},
    "series.observation_change": {"base": 0, "current": 5},
    "series.pearson": {"left": OBS, "right": OBS, "min_pairs": 2},
    "series.r_squared": {"pairs": ((1, 1), (2, 2)), "min_pairs": 2, **METHOD},
    "series.reduce_periods": {"observations": OBS, "periods": (PERIOD,), "reduction": s.Sum(),
                              **NULL_POLICY},
    "series.reduce_values": {"values": (1, 2), "reduction": s.Sum(), **NULL_POLICY},
    "series.scale_series": {"values": (1, 2), "factor": 3, "unit": "bbl"},
    "series.select_dates": {"observations": OBS, "dates": (JAN, FEB), "duplicates": "all",
                            **METHOD},
    "series.select_positions": {"observations": OBS, "positions": (0, 1, 3), "missing": "null"},
    "series.bourdet_derivative": {"times": (1, 2, 4), "values": (0, 1, 3), "smoothing_decades": 0},
    "series.shift_date": {"at": date(2024, 1, 31), "months": 1, "month_end": "clip"},
    "production_clock.prepare_monthly_history": {
        "reports": (clock.MonthlyReport(JAN, FEB, FEB, 310, 31),), "start": JAN, "cutoff": MAR},
    "statistical_decline.objective": {
        "theta": (1, 1, 0), "observations": (sd.Observation(0, 10, 1),), "loss": sd.PowerLoss(2, "log"),
        "weights": sd.Weights(None, 0)},
    "well_allocation.theoretical_volumes": {
        "tests": (wa.TestRate("a", JAN, 10, 0.1),), "times": (wa.ProducingTime("a", JAN, 30),),
        "between_tests": "previous", "maximum_test_age_days": 31},
    "well_allocation.allocate_total": {
        "volumes": (wa.TheoreticalVolume("a", JAN, 30, 300, 30, 1, 30),), "total_stb": 320,
        "method": "proportional"},
    "well_allocation.compare_with_reported": {
        "volumes": (wa.TheoreticalVolume("a", JAN, 30, 300, 30, 1, 30),),
        "reported": (wa.ReportedVolume("a", JAN, 320),), "coverage_factor": 2},
    "typewell.align": {"observations": WELLS, "anchor": t.EventMonth(months={"a": JAN}), "factors": None},
    "typewell.cohort_volumes": {"observations": WELLS, "anchor": t.FirstValid(), "base_month": JAN,
                                "preserve": "volume"},
    "typewell.empirical_cdf": {"values": (1, 2, 3)},
    "typewell.fill_events": {"events": (), "method": t.Exact(), "queries": (JAN,),
                             "completion_ids": ("a",)},
    "typewell.fit_normal_cdf": {"values": (1, 2, 3)},
    "typewell.forecast_p50": {"observations": OFFSETS, "value_unit": "bbl", "base_month": JAN,
                              "min_count": 1, "fit_start": JAN, "fit_stop": date(2024, 4, 1),
                              "as_of": CUTOFF, "months": 1},
    "typewell.monthly_percentiles": {"observations": OFFSETS, "min_count": 1},
}


def _wire(value, *, tagged_dates=False):
    if type(value) is Fraction:
        return to_dict(value)
    if type(value) is date:
        return to_dict(value) if tagged_dates else value.isoformat()
    if is_dataclass(value):
        return to_dict(value)
    if type(value) is tuple:
        return [_wire(item, tagged_dates=tagged_dates) for item in value]
    if type(value) is dict:
        return {key: _wire(item, tagged_dates=tagged_dates) for key, item in value.items()}
    return value


def test_every_stable_operation_has_a_request():
    assert set(REQUESTS) == set(OPERATIONS)


MOVED_PERMEABILITY = {"type": "sweep.Anisotropic", "wellkit": "0.7.0", "data": {}}


@pytest.mark.parametrize("name", sorted(REQUESTS))
def test_json_call_matches_python_and_carries_contract(name):
    arguments = REQUESTS[name]
    request = _wire(arguments, tagged_dates=name == "series.pearson")
    contract = OPERATIONS[name].contract
    expected = _export(name)(**arguments)
    reply = call(name, request)
    assert reply["ok"], reply
    assert reply["operation"] == {"id": name, "contract": contract}
    assert reply["wellkit"] == __version__
    assert from_dict(reply["result"]) == expected
    assert json.dumps(reply, allow_nan=False) == json.dumps(call(name, request), allow_nan=False)


@pytest.mark.parametrize(("name", "request_changes", "code", "field", "details"), [
    ("reservoir.productivity", {"well": replace(WELL, side_x_m=1e200, side_y_m=1e200)},
     "area_range", "area_m2", ("through", "e+400")),
    ("reservoir.productivity", {"well": replace(WELL, permeability_m2=1e-308, thickness_m=1e-308)},
     "productivity_range", "productivity_m3_per_pa_s", ("through", "e-614")),
    ("reservoir.forecast", {"storage_m3_per_pa": -1},
     "invalid_storage", "storage_m3_per_pa", ("> 0", "m3/Pa", "-1.0")),
    ("reservoir.forecast_tabulated", {"options": reservoir.TabulatedOptions(max_evaluations=2)},
     "evaluation_limit", "options.max_evaluations", ("all 2", "raise")),
    ("reservoir.fit", {"fit_stop_s": 150},
     "insufficient_observations", "observations", ("3 to 1024", "got 1")),
    ("production_clock.prepare_interval_history",
     {"reports": REQUESTS["production_clock.prepare_interval_history"]["reports"] * 2},
     "conflicting_history", "available_on", ("2024-03-01", "At most one")),
    ("reservoir.radial_rate", {"time_d": 0.001},
     "invalid_domain", "time_d", ("0.001 dimensionless", "0.01 to 1e6")),
    ("reservoir.radial_surface_rate", {"elapsed_s": 1e-5},
     "invalid_domain", "elapsed_s", ("1e-05 s", "t_D from 0.01")),
    ("reservoir.radial_mean_rate", {"start_time_d": 0.5},
     "invalid_domain", "start_time_d", ("0.5", "1 to 1e6")),
    ("reservoir.aquifer_influx", {"times_s": [0, 2.6e6, 5.2e15]},
     "invalid_domain", "times_s[2]", ("5200000000000000.0 s", "at most 1e6", "for this aquifer")),
    ("reservoir.aquifer_response", {"times_d": [200]},
     "invalid_domain", "times_d", ("200", "0.001 to 100")),
    ("ratio_fit.derive_monthly_ratios", {"allow_missing_associated": 1},
     "invalid_exclusion", "allow_missing_associated", ("True or False", "got 1")),
])
def test_promoted_domain_errors_show_value_and_limit(name, request_changes, code, field, details):
    reply = call(name, _wire(REQUESTS[name] | request_changes))
    assert not reply["ok"], reply
    error = reply["error"]
    assert (error["code"], error["field"]) == (code, field)
    assert all(detail in error["message"] for detail in details), error


@pytest.mark.parametrize(("name", "request_value", "expected_code", "contract"), [
    ("statistical_decline.fit_monthly", {}, "removed_api", None),
    (["series.shift_date"], {}, "unknown_operation", None),
    ("series.shift_date", [], "invalid_request", 1),
    ("series.shift_date", {"at": JAN}, "invalid_request", 1),
    ("series.shift_date", {"at": "not-a-date", "month_end": "clip"}, "invalid_envelope", 1),
    ("series.shift_date", {"at": JAN.isoformat(), "month_end": "clip", "typo": 0}, "invalid_request", 1),
    ("series.shift_date", {"at": JAN.isoformat(), "months": 0.5, "month_end": "clip"},
     "integer_offset_required", 1),
    ("series.observation_change", {"base": float("nan"), "current": 0}, "non_finite_value", 1),
    ("decline.fit_monthly", {"history": _wire(VOLUMES), "diagnostics": True, "spec": to_dict(
        d.FreeB(b_bounds=(0.1, 0.9), decline_bounds_per_day=(0, 1)))}, "invalid_request", 1),
    ("sweep.trace", {"well_field": to_dict(FIELD), "controls": to_dict(CONTROLS),
                     "permeability": MOVED_PERMEABILITY}, "removed_api", 1),
    ("sweep.trace", {"well_field": to_dict(FIELD), "controls": to_dict(CONTROLS),
                     "permeability": to_dict(sw.Isotropic()), "cancel": "stop"}, "invalid_cancel", 1),
    ("patterns.geodesic_geometry", {"members": [], "center_role": "injector", "datum": "WGS84",
                                    "angular_unit": "degree", "backend": "other"}, "invalid_backend", 1),
])
def test_error_response_preserves_an_operation_contract(name, request_value, expected_code, contract):
    reply = call(name, request_value)
    assert not reply["ok"]
    assert reply["error"]["code"] == expected_code
    assert reply["wellkit"] == __version__
    assert reply["operation"] == {"id": name if type(name) is str else None, "contract": contract}
    json.dumps(reply, allow_nan=False)


def test_a_moved_option_names_the_field_and_the_package():
    reply = call("sweep.trace", {"well_field": to_dict(FIELD), "controls": to_dict(CONTROLS),
                                 "permeability": MOVED_PERMEABILITY})
    assert (reply["error"]["code"], reply["error"]["field"]) == ("removed_api", "permeability")
    assert "wellkit_preview.sweep.Anisotropic" in reply["error"]["message"]


def test_rejection_raises_in_python_but_fallback_is_still_a_successful_call():
    short = MONTHLY | {"history": VOLUMES[-1:]}
    with pytest.raises(WellkitError) as caught:
        p.forecast_monthly(**short)
    reply = call("production.forecast_monthly", _wire(short))
    assert reply["error"] == caught.value.to_dict()
    fallback = call("production.compare_monthly_or_persistence", _wire(short))
    assert fallback["ok"]
    result = from_dict(fallback["result"])
    assert type(result) is p.PersistenceOnly
    assert result.fit_error_code == caught.value.code


def test_missing_series_values_and_diagnostics_are_successes():
    missing = call("series.reduce_values", {"values": [None], "reduction": to_dict(s.Sum()),
                                           **NULL_POLICY})
    assert missing["ok"] and from_dict(missing["result"]) is None
    change = call("series.observation_change", {"base": 0, "current": 5})
    assert change["ok"]
    assert from_dict(change["result"]) == s.Change(5, None, "zero_base")
