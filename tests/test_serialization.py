import importlib
"""Exercise the installed codec against all public stable record types."""

import inspect
import json
from dataclasses import MISSING, fields, is_dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from fractions import Fraction
from importlib import import_module
from pathlib import Path

import pytest

from wellkit import (fluids, 
    WellkitError, __version__, decline as d, dumps, from_dict, loads, production as p,
    multiphase as mp, production_clock as clock, ratio_fit as rf, reservoir, series as s,
    statistical_decline as sd, to_dict, typewell as t,
)
from wellkit import call, serialize as codec
from wellkit._registry import OPERATIONS
from wellkit.serialize import _export
from wellkit import (
    changes, diagnostics, diluent, patterns as pt, pcp, quality, rods, spatial as sp, survey, sweep as sw, tubing,
    viscosity, waterflood, well, diluent_plan, well_allocation as wa, gas_deliverability as gd, heavy_oil,
    pump_choice, relative_permeability, finite_aquifer, last_test, pumped_test, forecast_range,
)

from .test_call import CHANGE_ERRORS, REQUESTS, _wire

START = date(2024, 1, 1)
END = date(2024, 2, 1)
MARCH = date(2024, 3, 1)
TIME = datetime(2024, 1, 1, 1, 2, 3, 45)
VOLUME = d.MonthlyVolume(START, 310)
CURVE = d.Arps(START, 10, 0, 0)
FIT = d.MonthlyFit(CURVE, 0, 1, True, "zero_boundary")
PROJECTION = d.forecast(CURVE, as_of=date(2024, 1, 31), months=1)
MONTHLY = p.MonthlyForecast(FIT, (START,), (), PROJECTION)
SCENARIO = p.ScenarioVolume(date(2024, 1, 31), 310)
COMPARISON_ROW = p.MonthlyComparisonRow(date(2024, 2, 29), 290, 290, 290)
PERSIST_ROW = p.PersistenceRow(date(2024, 2, 29), 290)
LIMITED = d.forecast_to_limits(CURVE, start=START, horizon=END)
P50 = t.forecast_p50(
    [t.OffsetValue("a", 0, 310), t.OffsetValue("a", 1, 290), t.OffsetValue("a", 2, 310)],
    base_month=START, min_count=1, value_unit="bbl", fit_start=START,
    fit_stop=date(2024, 4, 1), as_of=date(2024, 3, 31), months=1,
)
PERIOD = s.Period(START, END)
FLOW = s.DiscountedFlow(0, 2, 2)
WEIGHTED = d.WeightedMonthlyFit(CURVE, 2, 0, True, "zero_boundary")
FREE = d.FreeBMonthlyFit(CURVE, 0, (0, 1), (0, 1), 5, 1, 0,
                         d.FreeBEvidence(10, 0.01, 0.5, (0.25, 0.75), 0.95, 2))
RAMP = d.Ramp(0, 2.5)
PLATEAU = d.Plateau(4)
STAGED = d.ProductionCurve(START, 10, .02, .5, ramp=RAMP, plateau=PLATEAU,
                           terminal_decline_per_day=.01)
SEGMENT = d.ArpsSegment(5, q0_bbl_day=0)
PROFILE = d.ArpsProfile(START, 10, .02, .5, segments=(SEGMENT,), end_days=90)
RATE_OPTIONS = d.RateTimeOptions(rate_bounds_bbl_day=(1, 20), decline_bounds_per_day=(0, 1))
WINDOW_FIT = d.WindowedRateTimeFit(
    d.Arps(START, 10, .1, .5), END, None, RATE_OPTIONS, (0, 1, 2), (0, 1, 2),
    (10., 8., 7.), (0., 0., 0.), 0., 1., 1, 5, (),
)
EUR_SCENARIO = d.EURScenario(.5, WINDOW_FIT, 0., 0., 100., None, None)
HISTORICAL_OPTIONS = d.RateTimeOptions(rate_bounds_bbl_day=(1, 20), decline_bounds_per_day=(0, 1))
HISTORICAL_OBSERVATION = d.HistoricalRateObservation(START, END, 15.5, 10., 10., 1.)
HISTORICAL_ATTEMPT = d.HistoricalRateAttempt(
    "trf", 500, (12., .1), 20., 0., True, 1, "converged", 5, (("decline_per_day", "lower"),),
)
TRANSFORMED_OPTIONS = d.TransformedRateOptions(
    rate_bounds_bbl_day=(1, 20), decline_bounds_per_day=(0, 1), method="ordinary")
TRANSFORMED_TRIAL = d.TransformedRateTrial(
    .5, CURVE, 0., 0., 0., 0., 0., 1e-9, 0., .01, (), ())
INTERVAL_OBSERVATION = d.IntervalRateObservation(s.Period(START, END), END, 15.5, 10., 10., 1.)
INTERVAL_FIT = d.IntervalRateFit(
    "solved", CURVE, "rate_residual_sse", 0., (), (), START, END, START, END, None,
    HISTORICAL_OPTIONS, ((s.Period(START, END), "closed"),), (INTERVAL_OBSERVATION,), 0.,
    (HISTORICAL_ATTEMPT,), None)
MONTHLY_RATE_FIT = d.MonthlyRateFit(
    "solved", CURVE, "transformed_residual_sse", 0., (), (), START, END, START, END, None,
    TRANSFORMED_OPTIONS, ((START, "closed"),), (HISTORICAL_OBSERVATION,), 0., (), 10.,
    (TRANSFORMED_TRIAL,), None)
WATER = fluids.water(temperature_f=220, pressure_psia=3500, salinity_weight_percent=10,
                     bubblepoint_pressure_psia=2500)
BLACK_OIL = fluids.BlackOil(temperature_f=150, stock_tank_api=35, gas_specific_gravity=0.75,
                            solution_gor_at_bubblepoint_scf_stb=600)
BASIS = mp.GasStandard(14.73, 60)
GAS = mp.GasMonthlyVolume(START, 31_000_000)
GOR = mp.ConstantRatio("GOR", 1000)
MONTHLY_RATIO = mp.MonthlyRatio(START, 0.5)
WOR = mp.MonthlyRatios("WOR", [MONTHLY_RATIO])
PHASE_FORECAST = mp.forecast_oil([VOLUME], gor=GOR, wor=WOR, gas_basis=BASIS)
RATIO_HISTORY = rf.derive_monthly_ratios("GOR", [VOLUME], [], gas_basis=BASIS,
                                         allow_missing_associated=True)
PRIMARY_CURVE = mp.PrimaryCurve(d.Arps(START, 100, 0.01, 0), "STB/day")
CONTINUOUS = mp.forecast_oil_continuous(PRIMARY_CURVE, start=START, horizon=date(2024, 3, 1),
                                        gor=GOR, wor=mp.ConstantRatio("WOR", 1), gas_basis=BASIS)
FIT_HISTORY = rf.derive_monthly_ratios(
    "WOR", [d.MonthlyVolume(date(2023, m, 1), 300) for m in (10, 11, 12)],
    [d.MonthlyVolume(date(2023, m, 1), m) for m in (10, 11, 12)], gas_basis=BASIS,
)
RATIO_FIT = rf.fit_monthly_ratio(FIT_HISTORY, domain="cumulative", method="linear")
PROJECTED = rf.project_monthly_ratios(RATIO_FIT, [d.MonthlyVolume(date(2024, 1, 1), 300)],
                                      gas_basis=BASIS, extrapolate=True)
REPORT = clock.IntervalReport(START, END, END, 310, 10)
INTERVAL, = clock.prepare_interval_history(
    [REPORT], periods=[s.Period(START, END)], start=START, cutoff=END,
)
RECTANGLE = reservoir.VerticalRectangle(permeability_m2=1e-12, thickness_m=10,
                                         viscosity_pa_s=0.001, well_radius_m=0.1,
                                         side_x_m=1000, side_y_m=2000, skin=1)
STEP = reservoir.PressureInterval(0, 10, 1e7, 1e7)
TANK = reservoir.forecast(RECTANGLE, [1, 10], initial_pressure_pa=2e7,
                          bottomhole_pressure_pa=[STEP], storage_m3_per_pa=1e-6)
POINT = reservoir.ConstitutivePoint(5e6, 8e-4, 2e-9)
TABULATED = reservoir.forecast_tabulated(
    [10], table=[POINT, reservoir.ConstitutivePoint(3e7, 1e-3, 3e-9)], initial_pressure_pa=2e7,
    bottomhole_pressure_pa=1e7, inventory_reference_pressure_pa=5e6)
RATE_ROWS = [reservoir.RateObservation(100.0*i, 0.1/i) for i in range(1, 5)]
STORAGE = reservoir.FitStorage(storage_bounds_m3_per_pa=(1e-7, 1e-4))
FITTED = reservoir.fit(RATE_ROWS, well=RECTANGLE, parameters=STORAGE, initial_pressure_pa=2e7,
                       bottomhole_pressure_pa=1e7, fit_start_s=0, fit_stop_s=1000)
TANK_RECORDS = (
    reservoir.ConstantProductivity(productivity_m3_per_pa_s=1e-9), STEP, TANK, TANK.states[0],
    POINT, reservoir.TabulatedOptions(), TABULATED, TABULATED.states[0], RATE_ROWS[0],
    reservoir.PressureObservation(1, None), reservoir.CumulativeObservation(1, 2.0, False),
    STORAGE, reservoir.FitProductivityAndStorage(productivity_bounds_m3_per_pa_s=(1e-10, 1e-8),
                                                 storage_bounds_m3_per_pa=(1e-7, 1e-4)),
    FITTED, FITTED.modeled_states[0],
)

SCALES = reservoir.RadialScales(
    permeability_m2=1e-13, thickness_m=10, viscosity_pa_s=0.001, porosity=0.2,
    total_compressibility_per_pa=1e-9, well_radius_m=0.1, initial_pressure_pa=2e7,
    bottomhole_pressure_pa=1e7, formation_volume_factor_m3_m3=1.2)
SEALED = reservoir.aquifer_response([0.1, 1], inner_boundary="constant_rate",
                                    exterior=reservoir.SealedAquifer(radius_ratio=2))
INFLUX = reservoir.aquifer_influx(
    [0, 1e6], [2e7, 1.9e7], initial_pressure_pa=2e7, aquifer=reservoir.InfiniteRadialAquifer(
        permeability_m2=1e-13, porosity=0.2, viscosity_pa_s=0.001,
        total_compressibility_per_pa=1e-9, thickness_m=10, inner_radius_m=600, circle_fraction=1))
RADIAL_RECORDS = (
    SCALES, reservoir.radial_rate(2), reservoir.radial_surface_rate(3600, scales=SCALES),
    reservoir.radial_mean_rate(1, 20), SEALED, SEALED.exterior, SEALED.samples[0],
    reservoir.InfiniteAquifer(), INFLUX, INFLUX.aquifer, INFLUX.samples[1],
)
OIL_BALANCE = reservoir.oil_material_balance(**REQUESTS["reservoir.oil_material_balance"])
GAS_BALANCE = reservoir.gas_material_balance(**REQUESTS["reservoir.gas_material_balance"])
BALANCE_RECORDS = (
    REQUESTS["reservoir.oil_material_balance"]["points"][1], OIL_BALANCE, OIL_BALANCE.rows[0],
    REQUESTS["reservoir.oil_material_balance"]["influx"],
    reservoir.KnownInflux(cumulative_m3=(0, 5.0), relative_error=0.1),
    REQUESTS["reservoir.gas_material_balance"]["points"][1], GAS_BALANCE, GAS_BALANCE.rows[0],
)

DISK = reservoir.VerticalDisk(permeability_m2=1e-13, thickness_m=10, viscosity_pa_s=0.001,
                              well_radius_m=0.1, drainage_radius_m=500, skin=0)
SLABS = reservoir.FracturedSlabs(permeability_m2=1e-15, area_per_side_m2=4000,
                                 half_width_m=200, viscosity_pa_s=0.001)
FRACTURED = reservoir.FracturedRectangle(
    permeability_m2=1e-14, fracture_conductivity_m3=1e-12, half_width_m=100, half_length_m=80,
    thickness_m=10, viscosity_pa_s=0.001)
HORIZONTAL = reservoir.HorizontalWell(
    permeability_x_m2=1e-13, permeability_y_m2=2e-13, permeability_z_m2=1e-14, viscosity_pa_s=0.001,
    box_x_m=800, box_y_m=600, thickness_m=20, well_length_m=400, well_radius_m=0.1, well_x_m=350,
    well_y_m=280, well_z_m=8)
DUONG_OPTIONS = d.DuongFitOptions(
    anchor=END, rate_bounds_bbl_day=(1, 100), a_bounds=(0.1, 5), m_bounds=(1.1, 2),
)
SAMPLES = (
    DISK, SLABS, FRACTURED, HORIZONTAL,
    PRIMARY_CURVE, CONTINUOUS, RATIO_FIT, PROJECTED,
    DUONG_OPTIONS,
    d.SEPDFitOptions(rate_bounds_bbl_day=(1, 100), tau_bounds_days=(1, 100), n_bounds=(0.1, 1)),
    d.PLEFitOptions(
        rate_bounds_bbl_day=(1, 100), d_hat_bounds_per_day_n=(0, 0.2),
        d_infinity_bounds_per_day=(0, 0.01), n_bounds=(0.1, 1),
    ),
    d.DeclineRateCandidate(label="Duong", options=DUONG_OPTIONS),
    fluids.FreeGasVolumeFactor(formation_volume_factor_rb_scf=0.0012, pressure_psia=2000,
                               temperature_f=220),
    fluids.gas_pseudocritical_mccain(gas_specific_gravity=0.65),
    fluids.gas_from_gravity(gas_specific_gravity=0.75, pressure_psia=2000, temperature_f=180),
    fluids.sour_gas(gas_specific_gravity=0.75, co2_mole_fraction=.04, h2s_mole_fraction=.06,
                    n2_mole_fraction=.01, pressure_psia=2000, temperature_f=180),
    fluids.water_saturated_volumetrics_mccain(temperature_f=150, pressure_psia=2000,
                                              salinity_weight_percent=5),
    WATER, WATER.equilibrium,
    BLACK_OIL, fluids.oil(BLACK_OIL, pressure_psia=1000),
    BASIS, fluids.gas_volume_factor_from_z(pressure_psia=2000, temperature_f=140, z_factor=.8,
                                          standard_z_factor=1), GAS, GOR, MONTHLY_RATIO, WOR, PHASE_FORECAST, PHASE_FORECAST.rows[0],
    PHASE_FORECAST.rows[0].gas, RATIO_HISTORY, *RATIO_HISTORY.observations,
    *RATIO_HISTORY.exclusions, REPORT, INTERVAL, RECTANGLE, reservoir.productivity(RECTANGLE),
    *TANK_RECORDS,
    *RADIAL_RECORDS, *BALANCE_RECORDS,
    p.AvailabilityForecast(MONTHLY, (END,), 1, (SCENARIO,)),
    p.AvailabilityVolume(VOLUME, None),
    p.MonthlyComparison(MONTHLY, VOLUME, 310, 0, 1, (COMPARISON_ROW,)),
    COMPARISON_ROW, MONTHLY,
    p.MonthlyFallbackForecast(
        END, "lease_scaled", "fit", VOLUME, 0, (SCENARIO,), None, None, ("last_month_low",),
        (("q0_bbl_day", 10.0), ("final_b", 0.5)), (("final_b", "lower"),),
    ),
    p.PersistenceForecast(START, VOLUME, 1, (PERSIST_ROW,)),
    p.PersistenceOnly(START, VOLUME, 1, "insufficient_data", (PERSIST_ROW,)),
    PERSIST_ROW, SCENARIO, p.VolumeCalibration(310, 300, 10),
    p.VolumeInterval(280, 320, 0.9, 10, 1),
    d.PLE(START, 10, 0.1, 0, 0.5), d.SEPD(START, 10, 30, 0.5), CURVE,
    d.CumulativePoint(0, 10), d.CumulativeTimePoint(START, 5),
    d.CumulativeTimeFit(CURVE, 5, "surface", (0, 10), (0, 0), 0,
                        ("decline_lower",), "identified", "converged", 20),
    RAMP, PLATEAU, STAGED, SEGMENT, PROFILE, PROFILE.diagnostics_at_days(1),
    d.solve_target_eur(anchor=START, historical_bbl=100, target_total_bbl=200,
                       q0_bbl_day=10, b=0, minimum_rate_bbl_day=5,
                       decline_bounds_per_day=(0, 1)),
    d.Duong(START, END, 10, 1, 1.5),
    d.Exponential(), PROJECTION[0], d.FreeB(b_bounds=(0, 1), decline_bounds_per_day=(0, 1)),
    TRANSFORMED_OPTIONS, TRANSFORMED_TRIAL, INTERVAL_OBSERVATION, INTERVAL_FIT, MONTHLY_RATE_FIT,
    FREE, d.Hyperbolic(b=0.5),
    d.LateBDF(START, END, 10, 0.01, 0, "single_phase_constant_pwf"),
    d.LateFit("unsolved", "unidentified", None, None, (), ("weak",), None, None),
    d.LateFreeB(reference_rate_bbl_day=10, rate_bounds_bbl_day=(1, 100),
                decline_bounds_per_day=(0, 1), b_bounds=(0, 1)),
    LIMITED, LIMITED.rows[0], FIT, VOLUME,
    d.RateCumulativeBounds(q0_bounds_bbl_day=(10, 30), minimum_fitted_rate_bbl_day=1),
    d.fit_rate_cumulative([d.CumulativePoint(0, 10), d.CumulativePoint(10, 8)],
                          cumulative_origin_bbl=0, b=0),
    d.RatePoint(START, 10), d.RateTimeFit("solved", CURVE, "loss", 0, (), ()),
    d.RateTimeFixedB(b=0, reference_rate_bbl_day=10, rate_bounds_bbl_day=(1, 10),
                     decline_bounds_per_day=(0, 1)),
    d.RateTimeFreeB(reference_rate_bbl_day=10, rate_bounds_bbl_day=(1, 10),
                    decline_bounds_per_day=(0, 1), b_bounds=(0, 1)),
    d.RefinementControls(), RATE_OPTIONS, WINDOW_FIT, EUR_SCENARIO,
    d.fit_rate_time([d.RatePoint(date(2024, 1, t), 100.0 / t) for t in (1, 2, 3, 4)],
                    d.RateTimeOptions(rate_bounds_bbl_day=(1, 1000), decline_bounds_per_day=(0, 10)),
                    origin=date(2024, 1, 1), b=1,
                    weights=[(date(2024, 1, t), 1.0) for t in (1, 2, 3, 4)]),
    d.FreeBEvidence(10, 0.01, 0.5, (0.25, 0.75), 0.95, 5),
    d.FreeBRateTimeFit("converged", CURVE, "loss", 0, (), (),
                       d.FreeBEvidence(10, 0.01, 0.5, None, None, 0, "no_degrees_of_freedom")),
    d.FreeBLateFit("evaluation_limit", "not_evaluated", None, None, (), (), None, None, None),
    d.EURSensitivity(END, 100., 2., (EUR_SCENARIO,), 100., 100.),
    HISTORICAL_OBSERVATION, HISTORICAL_ATTEMPT,
    d.Schedule((d.Segment(START, END, 0, 0, "reset", 10),
                d.Segment(END, MARCH, 0.01, 0.5, "continuous"))),
    d.Segment(START, END, 0, 0, "reset", 10),
    d.WeightedExponential(half_life_months=2), WEIGHTED,
    t.AlignedObservation("a", START, START, 0, 310, 310, 1),
    t.empirical_cdf([2, 1]), t.EventMonth(months={"a": START}),
    t.EventValue("a", START, None), t.Exact(), t.FirstValid(), t.Linear(fallback="none"),
    t.MonthlyPercentiles(0, 1, 310, 310, 310), t.MonthlyValue("a", START, 310),
    t.Next(), t.NextThenPrevious(), t.fit_normal_cdf([1, 3]),
    t.NumericEvent("a", TIME, 0), t.OffsetValue("a", 0, 310),
    P50, P50.history[0], t.Peak(), t.Previous(),
    PERIOD, s.PeriodGroup(PERIOD, ((START, {"b": Fraction(1, 3), "a": Decimal("0.2000")}),)),
    s.CalendarDifference(1, 0), s.ElapsedTime(31, 1),
    s.AverageDailyRate(PERIOD, 310, "bbl", 31, 10, "bbl/day"),
    s.ScaledSeries((0, None, 1), "bbl"),
    s.UnitConversion(source_unit="x", target_unit="y", factor=1),
    s.Sum(), s.Mean(), s.Min(), s.Max(), s.First(), s.Last(),
    s.Variance(normalization="sample"), s.StandardDeviation(normalization="population"),
    s.AbsoluteDeviation(center="mean"), s.PeriodReduction(PERIOD, 1, 10),
    s.PearsonResult((START, "b", 1), 1, "ok"), s.Change(0, None, "zero_base"),
    s.Linear(), s.Hold(side="next"), s.AreaResult(0, False, (1,), (0,)),
    s.fit_polynomial([(0, 1), (1, 2)], degree=1, missing="raise"),
    s.R2Result(2, 0, None, "constant_observed"), s.CashFlow(0, 2), FLOW,
    s.DiscountedSeries((FLOW,), 0, "year", "usd"),
    clock.MonthlyReport(START, END, END, 310, 31),
    clock.prepare_monthly_history([clock.MonthlyReport(START, END, END, 310, 31)],
                               start=START, cutoff=END)[0],
    sd.Observation(0, 10, 1), sd.Noise(.5, .2, 1.5), sd.PowerLoss(2, "log"), sd.Weights(None, 0),
    sd.objective((1, 1, 0), [sd.Observation(0, 10, 1)], loss=sd.PowerLoss(2, "log"),
                 weights=sd.Weights(None, 0)),
    sp.Grid(x=(0, 1), y=(0,), values=(1, None), crs="L", coordinate_unit="m", value_unit="u"),
    sp.GridGeometry(x=(0,), y=(0,), crs="L", coordinate_unit="m"),
    sp.Sample(x=0, y=0, value=1),
    sp.SampleSet(samples=(sp.Sample(x=0, y=0, value=1),), crs="L", coordinate_unit="m", value_unit="u"),
    sp.Polygon(exterior=((0, 0), (4, 0), (0, 4), (0, 0)), holes=(((1, 1), (2, 1), (1, 2), (1, 1)),),
               crs="L", coordinate_unit="m"),
    sp.CoverageIntegral(covered_area=1., uncovered_area=0., integral=None, has_coverage=True,
                        crs="L", coordinate_unit="m", value_unit="u"),
    sp.ContourLine(level=1., points=((0., 0.), (1., 1.)), closed=False, crs="L",
                   coordinate_unit="m", value_unit="u"),
    sp.IDW(power=2, max_neighbors=3), sp.ThinPlate(max_neighbors=3),
    sp.LinearVariogram(nugget=0, slope=1),
    sp.SphericalVariogram(nugget=0, partial_sill=1, correlation_range=2),
    sp.Kriging(variogram=sp.LinearVariogram(nugget=0, slope=1), max_neighbors=3),
)


def _pattern_samples():
    """One instance of each pattern and sweep record, taken from the JSON call requests."""
    found = {}

    def walk(value):
        if is_dataclass(value):
            if type(value).__module__.startswith(("wellkit.patterns", "wellkit.sweep",
                                                  "wellkit._kernels.patterns")):
                found.setdefault(type(value), value)
            for field in fields(value):
                walk(getattr(value, field.name))
        elif type(value) is tuple:
            for item in value:
                walk(item)

    walk((pt.Sum(), pt.InverseGeodesic(1., 90.), sw.ExplicitWeights(weights=(sw.SeedWeight("I", 0, 1, 2),))))
    for name, arguments in REQUESTS.items():
        if name.startswith(("patterns.", "sweep.")):
            walk(tuple(arguments.values()))
            walk(_export(name)(**arguments))
    return tuple(found.values())


SAMPLES += _pattern_samples()
_PUMP = REQUESTS["pcp.volumetric_efficiency"]
_HALL_PLOT = REQUESTS["diagnostics.hall_slope"]["plot"]
_CHAN = diagnostics.chan_diagnostic(**REQUESTS["diagnostics.chan_diagnostic"])
_BLEND = diluent.diluent_for_api(**REQUESTS["diluent.diluent_for_api"])
_PIPE = tubing.tubing_pressure(**REQUESTS["tubing.tubing_pressure"])
_CROSSING_REQUEST = REQUESTS["tubing.operating_points"]
_CROSSING = tubing.operating_points(**_CROSSING_REQUEST)
_NET_CRUDE = diluent.net_crude(**REQUESTS["diluent.net_crude"])
_BLEND_VISCOSITY = diluent.blend_viscosity(**REQUESTS["diluent.blend_viscosity"])
_VISCOSITY_DOSE = diluent.diluent_for_viscosity(**REQUESTS["diluent.diluent_for_viscosity"])
_FLOOD = waterflood.linear_waterflood(**REQUESTS["waterflood.linear_waterflood"])
_HEAVY_OIL = heavy_oil.state(**REQUESTS["heavy_oil.state"])
_SOLUBILITY = heavy_oil.solubility(**REQUESTS["heavy_oil.solubility"])
_PERMEABILITY_FIT = relative_permeability.fit_curve(**REQUESTS["relative_permeability.fit_curve"])
_VISCOSITY_AT = viscosity.viscosity_at(**REQUESTS["viscosity.viscosity_at"])
_FETKOVICH = finite_aquifer.fetkovich_influx(**REQUESTS["finite_aquifer.fetkovich_influx"])
_CARTER_TRACY = finite_aquifer.carter_tracy_influx(**REQUESTS["finite_aquifer.carter_tracy_influx"])
_AVAILABILITY = clock.MonthlyAvailability(START, 0.5)
_OUTAGE = clock.Interruption(START, END)
_ROD_TORQUE = rods.rod_torque(**REQUESTS["rods.rod_torque"])
_GAS_C = gd.fit_back_pressure(**REQUESTS["gas_deliverability.fit_back_pressure"])
_GAS_PSI = REQUESTS["gas_deliverability.rate_at_pseudo_pressure"]["fit"]
SAMPLES += (_GAS_C, _GAS_PSI, _GAS_C.points[0], _GAS_PSI.points[0],
            gd.rate_at_pressure(**REQUESTS["gas_deliverability.rate_at_pressure"]))
SAMPLES += (REQUESTS["rods.rod_torque"]["sections"][0], _ROD_TORQUE, _ROD_TORQUE.sections[0],
            rods.rod_stress(**REQUESTS["rods.rod_stress"]),
            rods.torque_margin(**REQUESTS["rods.torque_margin"]))
_POSITIONS = survey.positions(**REQUESTS["survey.positions"])
_DOGLEGS = survey.doglegs(**REQUESTS["survey.doglegs"])
_CONTACT = survey.rod_contact(**REQUESTS["survey.rod_contact"])
_WELL_SURVEY = REQUESTS["survey.doglegs"]["survey"]
_STEM_DAY = date(2024, 2, 1)
_TYPE_CURVE = d.FetkovichReservoir(
    thickness_ft=100, porosity=.2, viscosity_cp=1, total_compressibility_per_psi=2e-5,
    formation_volume_factor_rb_stb=1.5, initial_pressure_psia=4000, bottomhole_pressure_psia=1000,
    wellbore_radius_ft=.25, water_saturation=.2)
SAMPLES += (_TYPE_CURVE, d.FetkovichStem(100, .5), d.Estimate(None, 1.0, 5.0), d.fit_fetkovich(
    [d.RatePoint(_STEM_DAY + timedelta(t), 100.0 / t) for t in range(1, 9)], origin=_STEM_DAY))
SAMPLES += (_WELL_SURVEY, _WELL_SURVEY.stations[0], _POSITIONS, _POSITIONS.points[0], _DOGLEGS,
            _DOGLEGS.highest, survey.pump_seat(**REQUESTS["survey.pump_seat"]), _CONTACT,
            _CONTACT.elements[0], REQUESTS["survey.rod_contact"]["string"][0])
_PLAN = diluent_plan.diluent_balance(**REQUESTS["diluent_plan.diluent_balance"])
_SHARE = diluent_plan.share_diluent(**REQUESTS["diluent_plan.share_diluent"])
SAMPLES += (REQUESTS["diluent_plan.share_diluent"]["wells"][0], _PLAN, _PLAN.wells[0], _SHARE,
            _SHARE.wells[0])
_CHOICE = pump_choice.check_pumps(**REQUESTS["pump_choice.check_pumps"])
SAMPLES += (REQUESTS["pump_choice.check_pumps"]["options"][0], _CHOICE, _CHOICE.pumps[0])
SAMPLES += (
    pcp.displacement_from_geometry(**REQUESTS["pcp.displacement_from_geometry"]),
    _PUMP["fluid"], pcp.volumetric_efficiency(**_PUMP),
    pcp.pump_load(**REQUESTS["pcp.pump_load"]),
    pcp.surface_efficiency(**REQUESTS["pcp.surface_efficiency"]),
    REQUESTS["pcp.curve_rate"]["curves"][0], REQUESTS["pcp.curve_rate"]["curves"][0].points[0],
    pcp.curve_rate(**REQUESTS["pcp.curve_rate"]),
    *REQUESTS["tubing.tubing_pressure"]["stations"][:1],
    *REQUESTS["tubing.tubing_pressure"]["sections"], *REQUESTS["tubing.tubing_pressure"]["fluid"][:1],
    _PIPE, _PIPE.profile[0], *_CROSSING_REQUEST["outflow"][1:], *_CROSSING_REQUEST["pump"][:1],
    _CROSSING, _CROSSING.crossings[0], _CROSSING.declared_range,
    _BLEND, _BLEND.blend, _NET_CRUDE, _NET_CRUDE.error_parts[0],
    _BLEND_VISCOSITY, _BLEND_VISCOSITY.by_rule[0], _VISCOSITY_DOSE, _VISCOSITY_DOSE.by_rule[0],
    REQUESTS["viscosity.viscosity_at"]["line"], REQUESTS["viscosity.fit_temperature"]["points"][0],
    _VISCOSITY_AT, _VISCOSITY_AT.measured_error, _HEAVY_OIL, _HEAVY_OIL.viscosity_error, _SOLUBILITY, _FETKOVICH,
    _FETKOVICH.aquifer, _FETKOVICH.samples[1], _CARTER_TRACY, _CARTER_TRACY.samples[1],
    REQUESTS["waterflood.linear_waterflood"]["relative_permeability"][0],
    _FLOOD, _FLOOD.points[0], _FLOOD.breakthrough_pore_volumes,
    REQUESTS["relative_permeability.let"]["water"], _PERMEABILITY_FIT, _PERMEABILITY_FIT.water,
    _PERMEABILITY_FIT.water.parameters[0], _PERMEABILITY_FIT.curve[0],
    mp.PowerRatio("GOR", START, 45, 600, -0.3, 0.7, 500, 900),
    _CHAN, _CHAN.points[0], diagnostics.ExcludedPeriod(31, "closed"),
    _HALL_PLOT, _HALL_PLOT.points[0],
    diagnostics.hall_slope(**REQUESTS["diagnostics.hall_slope"]),
    _AVAILABILITY, _OUTAGE,
    clock.ForecastClock("productive", monthly=[_AVAILABILITY], interruptions=(_OUTAGE,),
                        primary_active_days=0),
)
_NOW = last_test.rate_now(**REQUESTS["last_test.rate_now"])
_PLAN = last_test.next_test_due(**REQUESTS["last_test.next_test_due"])
SAMPLES += (
    REQUESTS["last_test.rate_now"]["misses"],
    REQUESTS["last_test.rate_now"]["misses"].misses[0], _NOW, _PLAN, _PLAN.ranges[0],
    last_test.compare_new_test(**REQUESTS["last_test.compare_new_test"]),
)
_RANGES = forecast_range.monthly_forecast_ranges(**REQUESTS["forecast_range.monthly_forecast_ranges"])
SAMPLES += (_RANGES, _RANGES.wells[0])
_REVIEW = quality.review_series(**REQUESTS["quality.review_series"])
_OUTLIERS = quality.find_outliers(**REQUESTS["quality.find_outliers"])
_TEST_FLAGS = quality.check_tests(**REQUESTS["quality.check_tests"])
SAMPLES += (
    REQUESTS["quality.check_tests"]["tests"][0], _TEST_FLAGS, _TEST_FLAGS.flags[0], _OUTLIERS,
    _REVIEW, _REVIEW.rows[0], _REVIEW.events[0],
    quality.find_stops(**REQUESTS["quality.find_stops"]),
    quality.check_tests([pumped_test.PumpedWellTest(liquid_without_diluent_stb_day=10,
        diluent_rate_stb_day=5, liquid_with_diluent_stb_day=10)] * 2,
                        balance_tolerance=0.02, mismatch_share=0.5, mismatch_min_rows=2).mismatches[0],
    quality.fit_line(**REQUESTS["quality.fit_line"]),
)
_EXPLAIN = changes.explain_change(**REQUESTS["changes.explain_change"])
SAMPLES += (REQUESTS["changes.explain_change"]["before"], _EXPLAIN, _EXPLAIN.effects[0])
_LEVEL_CASE, _INFLOW_CASE = REQUESTS["well.annulus_pressure"], REQUESTS["well.inflow_rate"]
SAMPLES += (
    _LEVEL_CASE["level"], _LEVEL_CASE["gas"], well.annulus_pressure(**_LEVEL_CASE),
    well.annulus_pressure_two_levels(**REQUESTS["well.annulus_pressure_two_levels"]),
    REQUESTS["well.calibrate_inflow"]["tests"][0],
    _INFLOW_CASE["inflow"], _INFLOW_CASE["inflow"].tests[0], well.inflow_rate(**_INFLOW_CASE),
)


_PR_INPUTS = dict(
    components=(
        fluids.PRComponent("C1", "hydrocarbon", 0.9, 190.56, 4599.0, 0.011, "synthetic"),
        fluids.PRComponent("CO2", "CO2", 0.1, 304.13, 7377.0, 0.224, "synthetic"),
    ),
    interactions=(fluids.PRInteraction("C1", "CO2", 0.1, "synthetic"),),
    molar_masses=(fluids.ComponentMolarMass("C1", 16.043, "synthetic"),
                  fluids.ComponentMolarMass("CO2", 44.01, "synthetic")),
)
_PR_STATE = fluids.gas_from_composition(
    **_PR_INPUTS, pressure_kpa=10000, temperature_k=350,
    standard_pressure_kpa=101.325, standard_temperature_k=288.15)
_BINARY = (fluids.DiluteComponent("A", 0.25, 0.02, 1e-5),
           fluids.DiluteComponent("B", 0.75, 0.04, 2e-5))
_BINARY_MODELS = (
    fluids.DiluteLimit(),
    fluids.FirstDensity(
        contact_diameters_m=(2e-10, 3e-10), pure_co_volumes_m3_per_mol=(4e-5, 6e-5),
        cross_co_volume_m3_per_mol=5e-5, molar_density_mol_m3=100.0),
)
SAMPLES += (
    *(records[0] for records in _PR_INPUTS.values()), _PR_STATE, _PR_STATE.standard,
    _BINARY[0], *_BINARY_MODELS,
    *(fluids.binary_gas_viscosity(_BINARY, interaction_viscosity_pa_s=1.5e-5,
                                  cross_section_ratio=1.0, temperature_k=350, model=model)
      for model in _BINARY_MODELS),
)


_COMPARISON = rf.compare_monthly_ratio_fits(**REQUESTS["ratio_fit.compare_monthly_ratio_fits"])
_FAILED = rf.compare_monthly_ratio_fits(**REQUESTS["ratio_fit.compare_monthly_ratio_fits"] | {
    "candidates": (rf.RatioCandidate(label="one", domain="time", method="linear"),),
    "history_start": date(2024, 2, 1)})
_OUTCOME = _COMPARISON.outcomes[0]
SAMPLES += (
    _COMPARISON, _OUTCOME, _COMPARISON.history_rows[0], _OUTCOME.predictions[0], _OUTCOME.errors[0],
    REQUESTS["ratio_fit.compare_monthly_ratio_fits"]["candidates"][0], _FAILED.outcomes[0].failure,
)


_GAS_LIQUID = tubing.gas_liquid_pressure(
    [tubing.Station(0, 0, 100), tubing.Station(3000, 2500, 100)],
    [tubing.TubingSection(3000, 2.992, 0.0018)],
    [tubing.GasLiquidPoint(100, p, 50, 1.05, 55, 5, 30, 0.9, 0.015) for p in (20, 5200)],
    liquid_rate_stb_day=500, gas_liquid_ratio_scf_stb=300, gas_specific_gravity=0.7,
    wellhead_pressure_psia=200, step_tolerance_psi=1.0)
SAMPLES += (tubing.GasLiquidPoint(100, 20, 50, 1.05, 55, 5, 30, 0.9, 0.015),
            _GAS_LIQUID, _GAS_LIQUID.profile[0])
_FLUID = tubing.gas_liquid_fluid(**REQUESTS["tubing.gas_liquid_fluid"])
SAMPLES += (_FLUID, _FLUID.spread[0])
_VOLUME = reservoir.volumetric_oil_in_place(**REQUESTS["reservoir.volumetric_oil_in_place"])
_BY_POINT = reservoir.oil_material_balance_by_point(
    **REQUESTS["reservoir.oil_material_balance_by_point"])
SAMPLES += (_VOLUME, _VOLUME.sensitivity[0], _BY_POINT, _BY_POINT.points[0],
            well.static_gas_column(**REQUESTS["well.static_gas_column"]))
_CHOKE = tubing.critical_flow_choke(**REQUESTS["tubing.critical_flow_choke"])
SAMPLES += (_CHOKE, _CHOKE.alternatives[0],
            tubing.minimum_unloading_rate(**REQUESTS["tubing.minimum_unloading_rate"]))

_CURVES = d.compare_monthly_rate_curves(**REQUESTS["decline.compare_monthly_rate_curves"])
SAMPLES += (
    _CURVES, _CURVES.outcomes[0], _CURVES.test_rows[0], _CURVES.outcomes[0].predictions[0],
    REQUESTS["decline.compare_monthly_rate_curves"]["candidates"][0],
)


_THM_ENDS = (d.THMHyperbolicTerminal(at_days=400, b=.3), d.THMExponentialTerminal(annual_tangent=.08))
_DAILY = p.monthly_volumes_from_daily([(START, 10), (date(2024, 1, 2), None)], through=START)
SAMPLES += (_DAILY, _DAILY.months[0])
_ACTIVITY = p.forecast_monthly_with_activity(**REQUESTS["production.forecast_monthly_with_activity"])
_PAST = REQUESTS["production.tune_activity_weight"]
SAMPLES += (_ACTIVITY, _PAST["past"][0], p.tune_activity_weight(**_PAST), p.BackForecast((_PAST["past"][0],), 1))
SAMPLES += (*_THM_ENDS, d.SegmentedTHM(q0_bbl_day=500, decline_per_day=.013, final_b=.75, telf_days=25.125,
                                       terminal=_THM_ENDS[0]))
_TOTAL = wa.allocate_total(**REQUESTS["well_allocation.allocate_total"])
_IMPLIED = wa.theoretical_volumes(**REQUESTS["well_allocation.theoretical_volumes"])
SAMPLES += (_TOTAL, _TOTAL.shares[0], _IMPLIED[0],
            *wa.compare_with_reported(**REQUESTS["well_allocation.compare_with_reported"]),
            *REQUESTS["well_allocation.theoretical_volumes"]["tests"],
            *REQUESTS["well_allocation.theoretical_volumes"]["times"],
            *REQUESTS["well_allocation.compare_with_reported"]["reported"])


def _one(name):
    return call_python(name)


def call_python(name):
    module, _, function = name.partition(".")
    return getattr(importlib.import_module(f"wellkit.{module}"), function)(**REQUESTS[name])


_DIFFERING = changes.explain_change(*(changes.RateState(
    date=date(2026, month, 1), displacement_bbl_day_per_rpm=2, speed_rpm=speed,
    liquid_with_diluent_stb_day=160, water_fraction=0.125, diluent_rate_stb_day=40,
    diluent_injection=None, uptime_fraction=None) for month, speed in ((1, 100), (2, 120))),
    relative_errors=CHANGE_ERRORS)
_SCORE = _one("production.score_back_forecast")
_JOB = REQUESTS["outcome.job_outcome"]
SAMPLES += (_JOB["rates"][0], _JOB["events"][0], _one("outcome.job_outcome"))
SAMPLES += (
    REQUESTS["pumped_test.by_well"]["tests"][0].rates(),
    REQUESTS["pumped_test.with_pump_displacement"]["installations"][0],
    _DIFFERING.readings[0], _DIFFERING.reading_differences[0],
    _one("quality.repeatability")[0],
    _one("diluent.implied_crude_api"),
    _one("well_allocation.test_rates")[0],
    _SCORE, _SCORE.methods[0], _SCORE.forecasts[0])


def public_records():
    modules = [import_module(f"wellkit.{name}") for name in
               dict.fromkeys(operation.partition(".")[0] for operation in OPERATIONS)]
    return {
        f"{module.__name__.removeprefix('wellkit.')}.{name}": record
        for module in modules
        for name in module.__all__
        if inspect.isclass(record := vars(module)[name]) and is_dataclass(record)
        and (module.__stability__ == "stable" or getattr(record, "__stability__", None) == "stable")
    }


def codec_records():
    return public_records()


def test_samples_cover_all_public_types():
    assert {type(value) for value in SAMPLES} == set(codec_records().values())
    assert len(SAMPLES) == len(codec_records())


@pytest.mark.parametrize("name,record", sorted(codec_records().items()))
def test_public_record_round_trip(name, record):
    value = next(value for value in SAMPLES if type(value) is record)
    envelope = to_dict(value)
    assert envelope["type"] == name
    assert envelope["wellkit"] == __version__
    assert from_dict(json.loads(json.dumps(envelope, allow_nan=False))) == value
    assert loads(dumps(value)) == value
    assert dumps(value) == dumps(value)


@pytest.mark.parametrize("fit", [FIT, WEIGHTED, FREE])
def test_forecast_union_retains_the_exact_fit_type(fit):
    forecast = p.MonthlyForecast(fit, (START,), (), PROJECTION)
    assert type(loads(dumps(forecast)).fit) is type(fit)


@pytest.mark.parametrize("value", [
    Decimal("-0.000"), Decimal("99000990099009900990099E-60"), Fraction(2, 7),
    [START, TIME, Fraction(3, 2)], {"a": (1, 2), "b": [1, 2]},
    {"type": "plain", "data": 50, "wellkit": None},
    t.EventMonth(months={"type": START, "data": END, "wellkit": MARCH}),
    d.FreeB(b_bounds=[0, 1], decline_bounds_per_day=(0, 1)),
    t.NumericEvent("a", TIME.replace(tzinfo=timezone(timedelta(hours=-4))), 0),
    d.RatePoint(START, Fraction(5, 3)), d.RatePoint(START, Decimal("2.10")),
])
def test_non_record_values_and_opaque_fields(value):
    restored = loads(dumps(value))
    assert type(restored) is type(value)
    assert restored == value
    assert dumps(restored) == dumps(value)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf"), Decimal("sNaN")])
def test_nonfinite_rejection(value):
    with pytest.raises(WellkitError) as caught:
        to_dict([value])
    assert caught.value.code == "non_finite_value"


def test_p50_fit_is_rebuilt_with_public_storage_fields():
    assert set(to_dict(P50)["data"]) == {
        "fit_start", "fit_observations", "fit_result", "history", "projection",
    }
    reconstructed = loads(dumps(P50))
    assert reconstructed.fit_data == P50.fit_data
    assert reconstructed.fit_data is not P50.fit_data


def test_error_wire_shape_and_round_trip():
    error = WellkitError("sample", code="invalid_date", field="start",
                         context={"months": [1, 2]})
    assert error.to_dict() == {
        "code": "invalid_date", "message": "sample", "field": "start",
        "context": {"months": [1, 2]},
    }
    assert loads(dumps(error)).to_dict() == error.to_dict()


@pytest.mark.parametrize(("module", "value"), [
    ("production", p.PersistenceOnly(START, VOLUME, 1, "insufficient_data", (PERSIST_ROW,))),
    ("decline", FIT),
    ("typewell", t.NumericEvent("a", TIME, 0)),
    ("series", s.PeriodGroup(PERIOD, ((START, Fraction(1, 3)),))),
])
def test_golden_json(module, value):
    path = Path(__file__).with_name("fixtures") / f"serialization-{module}.json"
    expected = path.read_text(encoding="utf-8").strip().replace("<version>", __version__)
    assert dumps(value) == expected
    assert loads(expected) == value


def _read_in_a_request(envelope):
    reading = codec._REQUEST.set(True)
    try:
        return "read", repr(from_dict(envelope))
    except WellkitError as error:
        return "refused", error.code
    finally:
        codec._REQUEST.reset(reading)


@pytest.mark.parametrize("name,record", sorted(codec_records().items()))
def test_a_request_may_leave_out_any_defaulted_field(name, record):
    sample = next(value for value in SAMPLES if type(value) is record)
    hints = codec._record_fields(record)
    for field in fields(record):
        if not field.init or field.name not in hints:
            continue
        if field.default is not MISSING:
            default = field.default
        elif field.default_factory is not MISSING:
            default = field.default_factory()
        else:
            continue
        written = to_dict(sample)
        written["data"][field.name] = codec._encode(default, hints[field.name])
        omitted = {**written, "data": {k: v for k, v in written["data"].items() if k != field.name}}
        # Any other exception fails the test.
        outcome = _read_in_a_request(omitted)
        assert outcome[0] == "refused" or outcome == _read_in_a_request(written), field.name


def test_a_request_without_the_method_of_rate_time_options_takes_the_default():
    arguments = _wire(REQUESTS["decline.eur_sensitivity"])
    options = to_dict(d.RateTimeOptions(rate_bounds_bbl_day=(1, 1000), decline_bounds_per_day=(0, .1)))
    written = call("decline.eur_sensitivity", arguments | {"options": options})
    del options["data"]["method"]
    omitted = call("decline.eur_sensitivity", arguments | {"options": options})
    assert omitted == written and written["ok"], written
    options["data"]["method"] = "ransac"
    assert call("decline.eur_sensitivity", arguments | {"options": options})["error"]["code"] == "removed_api"
