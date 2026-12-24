"""One entry for each public operation: its tier, records, refused options and contract.

``wellkit.call``, the JSON codec, the stability marks, ``specs/catalog.toml`` and the tables of
``docs/stability.md`` all read this table. To add a trial operation, add a ``trial`` entry. To
promote it, change ``trial`` to ``stable``, declare the options that stay experimental in
``refuses`` and run ``python docs/render_stability.py``.

This module names functions and records as text and imports none of them, because every public
module reads its tiers from here.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from typing import Literal

Tier = Literal["stable", "experimental"]


@dataclass(frozen=True)
class Option:
    """An experimental option of a stable operation, which ``wellkit.call`` refuses.

    ``find`` takes the JSON request and returns the field and value that select the option, or
    None. ``scope`` is its row in docs/stability.md. ``records`` are the experimental records that
    only this option brings in. ``find=None`` leaves the refusal to the codec, which does not know
    those records and answers ``invalid_envelope``. ``decoded`` waits until every argument has been
    read, so an unreadable argument is reported first.
    """

    scope: str
    find: Callable[[dict], tuple[str, str] | None] | None
    records: tuple[str, ...] = ()
    message: str | None = None
    decoded: bool = False


@dataclass(frozen=True)
class Operation:
    """One public function. Records without a module name belong to the function's module."""

    tier: Tier
    records: tuple[str, ...]
    refuses: tuple[Option, ...] = ()
    # Raise it when the behaviour or the shape of the result changes.
    contract: int = 1


def stable(*records: str, refuses: tuple[Option, ...] = (), contract: int = 1) -> Operation:
    return Operation("stable", records, refuses, contract)


def trial(*records: str) -> Operation:
    return Operation("experimental", records)


def _data(value):
    """The fields of a record in its JSON form, or an empty dictionary."""
    data = value.get("data") if type(value) is dict else None
    return data if type(data) is dict else {}


def _kind(value):
    return value.get("type") if type(value) is dict else None


def _given(field, shown, scope):
    return Option(scope, lambda request: (field, shown) if request.get(field) is not None else None)


def _record(fields, *records, scope, also=(), decoded=False):
    """Refuse the named records in any of the fields. A dot enters the field of a record."""
    def find(request):
        for path in fields:
            first, *rest = path.split(".")
            value = request.get(first)
            for name in rest:
                value = _data(value).get(name)
            if _kind(value) in records:
                return path, _kind(value).rpartition(".")[2]
        return None

    return Option(scope, find, (*records, *also), decoded=decoded)


def _free_b(request):
    return ("b", "null") if "b" in request and request["b"] is None else None


def _method(field, *methods):
    def find(request):
        method = _data(request.get(field)).get("method")
        return (f"{field}.method", method) if method in methods else None

    return find


def _soft_free_b(field):
    def find(request):
        soft = _data(request.get(field)).get("method") == "soft_l1"
        return (f"{field}.method", "soft_l1 with b_bounds") if soft and request.get("b_bounds") is not None else None

    return find


def _soft_transformed(request):
    options = request.get("options")
    if _kind(options) == "decline.TransformedRateOptions" and _data(options).get("method") == "soft_l1":
        return "options.method", "soft_l1 transformed rates"
    return None


def _candidates(request):
    candidates = request.get("candidates")
    return enumerate(candidates if type(candidates) is list else ())


def _duong_candidate(request):
    return next(((f"candidates[{index}]", "DuongRateCandidate") for index, candidate in _candidates(request)
                 if _kind(candidate) == "decline.DuongRateCandidate"), None)


def _candidate_options(request):
    for index, candidate in _candidates(request):
        fields = _data(candidate)
        if fields.get("b_grid") is not None:
            return f"candidates[{index}].b_grid", "a grid of b"
        if found := _soft_transformed(fields) or _soft_free_b("options")(fields):
            return f"candidates[{index}].{found[0]}", found[1]
    return None


_START_RULE = _given("start_rule", "latest_peak", 'With `start_rule="latest_peak"`')
_B_GRID = _given("b_grid", "a grid of b", "With `b_grid`")
_DEAD_OIL_VISCOSITY = _given("dead_oil_viscosity_cp", "a supplied value", "With `dead_oil_viscosity_cp`")
_SOFT_TRANSFORMED = Option('With transformed rates and `method="soft_l1"`', _soft_transformed)
_SOFT_FREE_B = Option('With `method="soft_l1"` and `b_bounds`', _soft_free_b("options"))
_SPEC_SOFT_FREE_B = Option('With `method="soft_l1"` and `b_bounds`', _soft_free_b("spec"))
_RANSAC = Option('With `method="ransac"`', _method("spec", "ransac"), ("decline.RansacControls",))
_EUR_METHOD = Option(
    'With `method="soft_l1"` or `"ransac"`', _method("options", "soft_l1", "ransac"),
    ("decline.RansacControls",), "only method='ordinary' has a stable call contract", decoded=True)
_FREE_B = Option(
    "With a free b (`b=None`)", _free_b,
    message="experimental_operation: b = null (free b) has no stable call contract. "
            "Declare b, or fit rates with decline.fit_rate_time")
_DUONG_CANDIDATE = Option("With `DuongRateCandidate`", _duong_candidate, (
    "decline.DuongRateCandidate", "decline.DuongRateFit", "decline.DuongRateOptions"))
_CANDIDATE_OPTIONS = Option(
    "With a candidate that uses `b_grid`, transformed `\"soft_l1\"` or `\"soft_l1\"` with `b_bounds`",
    _candidate_options, decoded=True)
_THM_CURVE = _record(
    ("primary.curve",), "decline.SegmentedTHM", "decline.SmoothTHM",
    scope="With `SegmentedTHM` or `SmoothTHM`",
    also=("decline.THMExponentialTerminal", "decline.THMHyperbolicTerminal"))
_PRIOR = _record(("prior",), "statistical_decline.Prior", scope="With `Prior`")
_ANISOTROPIC = _record(("permeability",), "sweep.Anisotropic", scope="With `Anisotropic`",
                       decoded=True)
_TRIAL_WELLS = Option(
    "With `FracturedRectangle`, `HorizontalIsotropic`, `HorizontalAnisotropic` or `HorizontalPartial`",
    None, ("reservoir.FracturedRectangle", "reservoir.HorizontalIsotropic",
           "reservoir.HorizontalAnisotropic", "reservoir.HorizontalPartial"))


_FALLBACK_METHOD = Option(
    'With `method="average"`, `"auto"` or `"fixed"`',
    lambda request: ("method", request["method"]) if request.get("method") in ("average", "auto", "fixed") else None,
    ("production.AverageParts",))
_STARTING_RATE_RANGE = _given("starting_rate_range", "a supplied value", "With `starting_rate_range`")


def _power_ratio(*fields):
    return _record(fields, "multiphase.PowerRatio", scope="With `PowerRatio`")


# Experimental records that have a JSON form. A minor release may stop loading their files.
SAVED_TRIALS = ("decline.RansacControls", "sweep.Anisotropic")

_MONTHLY_MODELS = ("decline.Exponential", "decline.WeightedExponential", "decline.Hyperbolic",
    "decline.FreeB")
_MONTHLY_FITS = ("decline.MonthlyVolume", "decline.Arps", "decline.MonthlyFit",
    "decline.WeightedMonthlyFit", "decline.FreeBMonthlyFit", "decline.FreeBEvidence")
_CURVES = ("decline.Arps", "decline.ArpsProfile", "decline.ArpsSegment", "decline.Schedule",
    "decline.Segment", "decline.ProductionCurve", "decline.Ramp", "decline.Plateau", "decline.PLE",
    "decline.SEPD", "decline.Duong", "decline.LateBDF")
_REDUCTIONS = ("series.Sum", "series.Mean", "series.Min", "series.Max", "series.First",
    "series.Last", "series.Variance", "series.StandardDeviation", "series.AbsoluteDeviation")
_GAS_FACTORS = ("fluids.FreeGasVolumeFactor", "fluids.GasFormationVolumeFactor",
    "fluids.GravityGasState")
_WELLS = ("reservoir.VerticalRectangle", "reservoir.VerticalDisk", "reservoir.FracturedSlabs",
    "reservoir.ConstantProductivity")
_HISTORY_ROWS = ("production_clock.MonthlyHistoryRow", "production_clock.IntervalHistoryRow",
    "series.Period")

OPERATIONS: dict[str, Operation] = {
    "production.compare_monthly": stable(*_MONTHLY_MODELS, *_MONTHLY_FITS, "MonthlyComparison",
        "MonthlyComparisonRow", "MonthlyForecast", "decline.ForecastRow"),
    "production.compare_monthly_or_persistence": stable(*_MONTHLY_MODELS, *_MONTHLY_FITS,
        "MonthlyComparison", "MonthlyComparisonRow", "MonthlyForecast", "PersistenceOnly",
        "PersistenceRow", "decline.ForecastRow"),
    "production.forecast_monthly": stable(*_MONTHLY_MODELS, *_MONTHLY_FITS, "MonthlyForecast",
        "decline.ForecastRow"),
    "production.forecast_monthly_assumed_decline": trial("AssumedDeclineForecast", "ScenarioVolume",
        "decline.MonthlyVolume"),
    "production.forecast_monthly_modular": trial("ModularMonthlyForecast", "MonthlyExponential",
        "MonthlyFitDiagnostics", "MonthlyObjective", "MonthlyTHM", "MonthlyWindow", "THMRecipeP",
        "decline.ForecastRow", "decline.MonthlyVolume"),
    "production.forecast_monthly_with_availability": stable(*_MONTHLY_FITS, "AvailabilityForecast",
        "AvailabilityVolume", "MonthlyForecast", "ScenarioVolume", "decline.ForecastRow"),
    # Another method behind "recommended" raises this contract.
    "production.forecast_monthly_with_fallback": stable("MonthlyFallbackForecast", "ScenarioVolume",
        "decline.MonthlyVolume", refuses=(_FALLBACK_METHOD, _STARTING_RATE_RANGE)),
    "production.persist_monthly": stable("PersistenceForecast", "PersistenceRow",
        "decline.MonthlyVolume"),
    "production.project_monthly_from_recent_rates": stable("ScenarioVolume",
        "decline.MonthlyVolume"),
    "production.volume_prediction_interval": stable("VolumeCalibration", "VolumeInterval"),
    "decline.compare_monthly_rate_curves": stable("Arps", "ArpsRateCandidate", "ComparisonFailure",
        "Duong", "ErrorMeasures", "FreeBEvidence", "HistoricalRateAttempt",
        "HistoricalRateObservation", "MonthlyRateFit", "RateCurveComparison", "RateCurveOutcome",
        "RateEvaluationMonth", "RatePrediction", "RateTimeOptions", "TransformedRateOptions",
        "TransformedRateTrial", "production_clock.MonthlyReport", refuses=(_START_RULE,
        _DUONG_CANDIDATE, _CANDIDATE_OPTIONS)),
    "decline.convert_decline": stable(),
    "decline.effective_to_nominal": stable(),
    "decline.eur_sensitivity": stable("Arps", "EURScenario", "EURSensitivity", "RatePoint",
        "RateTimeOptions", "WindowedRateTimeFit", refuses=(_EUR_METHOD,)),
    "decline.fit_cumulative_time": stable("Arps", "CumulativeTimeFit", "CumulativeTimePoint",
        "FreeBEvidence", refuses=(_FREE_B,)),
    "decline.fit_interval_rate": stable("Arps", "FreeBEvidence", "HistoricalRateAttempt",
        "IntervalRateFit", "IntervalRateObservation", "RateTimeOptions",
        "production_clock.IntervalReport", "series.Period", refuses=(_SOFT_TRANSFORMED,
        _SOFT_FREE_B)),
    "decline.fit_late": stable("FreeBEvidence", "FreeBLateFit", "LateBDF", "LateFit", "LateFreeB",
        "RatePoint", "RateTimeFixedB", "RefinementControls"),
    "decline.fit_monthly": stable(*_MONTHLY_MODELS, *_MONTHLY_FITS),
    "decline.fit_monthly_rate_duong": trial("Duong", "DuongRateFit", "DuongRateOptions",
        "HistoricalRateAttempt", "HistoricalRateObservation"),
    "decline.fit_monthly_rate_window": stable("Arps", "FreeBEvidence", "HistoricalRateAttempt",
        "HistoricalRateObservation", "MonthlyRateFit", "RateTimeOptions", "TransformedRateOptions",
        "TransformedRateTrial", "production_clock.MonthlyReport", refuses=(_START_RULE, _B_GRID,
        _SOFT_TRANSFORMED, _SOFT_FREE_B)),
    "decline.fit_rate_cumulative": stable("CumulativePoint", "RateCumulativeBounds",
        "RateCumulativeFit"),
    "decline.fit_rate_time": stable("Arps", "FreeBEvidence", "FreeBRateTimeFit", "RatePoint",
        "RateTimeFit", "RateTimeFixedB", "RateTimeFreeB", "RateTimeOptions", "RateTimeResidualFit",
        "RefinementControls", refuses=(_RANSAC, _SPEC_SOFT_FREE_B)),
    "decline.forecast": stable(*_CURVES, "ArpsDiagnostics", "ForecastRow"),
    "decline.forecast_to_limits": stable("Arps", "LimitedForecast", "LimitedRow", "Schedule",
        "Segment"),
    "decline.late_from_match": stable("LateBDF"),
    "decline.nominal_to_effective": stable(),
    "decline.reanchor": stable("Arps"),
    "decline.scale_to_monthly_volume": stable("Arps", "MonthlyVolume"),
    "decline.scale_to_rate": stable("Arps"),
    "decline.solve_target_eur": stable("Arps", "TargetEUR"),
    "typewell.align": stable("AlignedObservation", "EventMonth", "FirstValid", "MonthlyValue",
        "Peak"),
    "typewell.cohort_volumes": stable("EventMonth", "FirstValid", "MonthlyValue", "OffsetValue",
        "Peak"),
    "typewell.empirical_cdf": stable("EmpiricalCDF"),
    "typewell.fill_events": stable("EventValue", "Exact", "Linear", "Next", "NextThenPrevious",
        "NumericEvent", "Previous"),
    "typewell.fit_normal_cdf": stable("NormalCDF"),
    "typewell.forecast_p50": stable("OffsetValue", "P50Forecast", "P50History", "decline.Arps",
        "decline.ForecastRow", "decline.MonthlyFit", "decline.MonthlyVolume"),
    "typewell.monthly_percentiles": stable("MonthlyPercentiles", "OffsetValue"),
    "series.average_daily_rate": stable("AverageDailyRate", "Period"),
    "series.bourdet_derivative": stable(),
    "series.combine_columns": stable("Mean", "Sum"),
    "series.convert_series": stable("ScaledSeries", "UnitConversion"),
    "series.cumulative_reduce": stable(*_REDUCTIONS),
    "series.difference_dates": stable("CalendarDifference"),
    "series.discount_flows": stable("CashFlow", "DiscountedFlow", "DiscountedSeries"),
    "series.elapsed_time": stable("ElapsedTime"),
    "series.fit_polynomial": stable("PolynomialFit"),
    "series.group_observations": stable("Period", "PeriodGroup"),
    "series.integrate": stable("AreaResult", "Hold", "Linear"),
    "series.interpolate": stable("Hold", "Linear"),
    "series.log_time_grid": stable(),
    "series.moving_reduce": stable("Mean", "Sum"),
    "series.observation_change": stable("Change"),
    "series.pearson": stable("PearsonResult"),
    "series.r_squared": stable("R2Result"),
    "series.reduce_periods": stable(*_REDUCTIONS, "Period", "PeriodReduction"),
    "series.reduce_values": stable(*_REDUCTIONS),
    "series.scale_series": stable("ScaledSeries"),
    "series.select_dates": stable(),
    "series.select_positions": stable(),
    "series.shift_date": stable(),
    "fluids.binary_gas_viscosity": stable("DiluteComponent", "DiluteLimit", "DiluteViscosity",
        "FirstDensity", "FirstDensityViscosity"),
    "fluids.gas_from_composition": stable("ComponentMolarMass", "CompositionGasState",
        "PRComponent", "PRGasVolume", "PRInteraction"),
    "fluids.gas_from_gravity": stable("GravityGasState"),
    "fluids.gas_pseudocritical_mccain": stable("PseudocriticalProperties"),
    "fluids.gas_volume_factor_from_z": stable("GasFormationVolumeFactor"),
    "fluids.gas_z_kareem": stable(),
    "fluids.heavy_oil": trial("BlackOil", "HeavyOilState"),
    "fluids.oil": stable(*_GAS_FACTORS, "BlackOil", "OilState", refuses=(_DEAD_OIL_VISCOSITY,)),
    "fluids.oil_bubblepoint": stable("BlackOil"),
    "fluids.oil_dead_viscosity": trial(),
    "fluids.sour_gas": trial("SourGasState"),
    "fluids.water": stable(*_GAS_FACTORS, "WaterEquilibrium", "WaterState"),
    "fluids.water_saturated_volumetrics_mccain": stable("WaterVolumetrics"),
    "fluids.water_solution_gas_mccain": stable(),
    "fluids.water_viscosity_kestin": stable(),
    "reservoir.aquifer_influx": stable("AquiferInflux", "AquiferInfluxSample",
        "InfiniteRadialAquifer"),
    "reservoir.aquifer_response": stable("AquiferResponse", "AquiferSample", "InfiniteAquifer",
        "SealedAquifer"),
    "reservoir.fit": stable(*_WELLS, "CumulativeObservation", "FitProductivityAndStorage",
        "FitStorage", "PSSState", "PhysicalFit", "PressureObservation", "RateObservation",
        refuses=(_TRIAL_WELLS,)),
    "reservoir.forecast": stable(*_WELLS, "Forecast", "ForecastState", "PressureInterval",
        "Productivity", refuses=(_TRIAL_WELLS,)),
    "reservoir.forecast_tabulated": stable("ConstitutivePoint", "TabulatedOptions",
        "VariablePSSResult", "VariablePSSState"),
    "reservoir.gas_material_balance": stable("GasMaterialBalance", "GasMaterialBalancePoint",
        "GasMaterialBalanceRow"),
    "reservoir.oil_material_balance": stable("KnownInflux", "MaterialBalancePoint",
        "MaterialBalanceRow", "OilMaterialBalance", "ScaledInflux"),
    "reservoir.productivity": stable(*_WELLS, "Productivity", refuses=(_TRIAL_WELLS,)),
    "reservoir.radial_mean_rate": stable("RadialMeanRate"),
    "reservoir.radial_rate": stable("RadialRate"),
    "reservoir.radial_surface_rate": stable("RadialRate", "RadialScales", "RadialSurfaceRate"),
    "spatial.contours": stable("ContourLine", "Grid"),
    "spatial.convex_hull": stable("Polygon", "Sample", "SampleSet"),
    "spatial.coverage_integral": stable("CoverageIntegral", "Grid", "Polygon"),
    "spatial.interpolate": stable("Grid", "GridGeometry", "IDW", "Kriging", "LinearVariogram",
        "Sample", "SampleSet", "SphericalVariogram", "ThinPlate"),
    "spatial.kriging_variance": stable("Grid", "GridGeometry", "Kriging", "LinearVariogram",
        "Sample", "SampleSet", "SphericalVariogram"),
    "spatial.mask_centers": stable("Grid", "Polygon"),
    "spatial.overlay": stable("Polygon"),
    "spatial.polygon_area": stable("Polygon"),
    "spatial.resample_bilinear": stable("Grid", "GridGeometry"),
    "spatial.subtract": stable("Grid"),
    "sweep.allocate": stable("EqualSeeds", "ExactInjectorShares", "ExplicitWeights", "Injector",
        "InjectorBalance", "Producer", "ProducerBalance", "SeedTermination", "SeedWeight",
        "Streamline", "WeightedAllocation", "WeightedInjectorBalance", "WeightedPair"),
    "sweep.fronts": stable("Front", "FrontPosition", "FrontResult", "Isotropic", "MultiwellModel",
        "PathTiming", "PermeabilityTensor", "RadialWell", "Streamline", "StreamlineResult",
        "StreamlineTrace", "SweepFronts", "TimedLine", "TimedPath", "TimedPoint", "TimingControls",
        "TraceControls", "WellField", refuses=(_ANISOTROPIC,)),
    "sweep.isolated_radial_partition": stable("Injector", "IsolatedRadialPartition", "SeedWeight"),
    "sweep.radial_travel_time": stable("RadialInjector", "RadialTravel"),
    "sweep.trace": stable("Isotropic", "PermeabilityTensor", "RadialWell", "Streamline",
        "StreamlineResult", "StreamlineTrace", "TraceControls", "WellField",
        refuses=(_ANISOTROPIC,)),
    "patterns.aggregate_monthly": stable("Mean", "MonthlyAggregate", "MonthlyContribution",
        "PatternKey", "Selection", "Sum"),
    "patterns.allocate_monthly": stable("AllocatedVolume", "CompletionVolume", "Membership"),
    "patterns.assign_monthly": stable("Assignment", "Membership"),
    "patterns.geodesic_geometry": stable("GeodesicDistance", "GeodesicGeometry", "GeographicMember",
        "InverseGeodesic"),
    "patterns.planar_geometry": stable("MemberDistance", "PlanarGeometry", "ProjectedMember"),
    "patterns.reconcile_monthly": stable("AllocatedVolume", "AllocationBalance", "CompletionVolume",
        "Membership"),
    "multiphase.forecast_gas": stable("ConstantRatio", "GasMonthlyVolume", "GasStandard",
        "MonthlyRatio", "MonthlyRatios", "PhaseForecast", "PhaseForecastRow", "PhaseVolume"),
    "multiphase.forecast_gas_continuous": stable(*_CURVES, "ConstantRatio", "ContinuousForecast",
        "GasStandard", "PhaseForecastRow", "PhaseVolume", "PrimaryCurve",
        "production_clock.ForecastClock", "production_clock.Interruption",
        "production_clock.MonthlyAvailability", refuses=(_power_ratio("cgr", "wgr"), _THM_CURVE)),
    "multiphase.forecast_oil": stable(*_MONTHLY_FITS, "ConstantRatio", "GasStandard",
        "MonthlyRatio", "MonthlyRatios", "PhaseForecast", "PhaseForecastRow", "PhaseVolume",
        "decline.ForecastRow", "production.AvailabilityForecast", "production.MonthlyForecast",
        "production.ScenarioVolume"),
    "multiphase.forecast_oil_continuous": stable(*_CURVES, "ConstantRatio", "ContinuousForecast",
        "GasStandard", "PhaseForecastRow", "PhaseVolume", "PrimaryCurve",
        "production_clock.ForecastClock", "production_clock.Interruption",
        "production_clock.MonthlyAvailability", refuses=(_power_ratio("gor", "wor"), _THM_CURVE)),
    "multiphase.water_cut": stable(),
    "ratio_fit.compare_monthly_ratio_fits": stable("RatioCandidate", "RatioComparison",
        "RatioCurveOutcome", "RatioEvaluationMonth", "RatioExclusion", "RatioFit",
        "RatioPrediction", "decline.ComparisonFailure", "decline.ErrorMeasures",
        "multiphase.GasStandard", "production_clock.MonthlyReport"),
    "ratio_fit.derive_monthly_ratios": stable("RatioExclusion", "RatioHistory", "RatioObservation",
        "decline.MonthlyVolume", "multiphase.GasMonthlyVolume", "multiphase.GasStandard"),
    "ratio_fit.fit_monthly_ratio": stable("RatioExclusion", "RatioFit", "RatioHistory",
        "RatioObservation", "multiphase.GasStandard"),
    "ratio_fit.project_monthly_ratios": stable(*_MONTHLY_FITS, "ProjectedMonthlyRatios",
        "RatioExclusion", "RatioFit", "decline.ForecastRow", "multiphase.GasMonthlyVolume",
        "multiphase.GasStandard", "multiphase.MonthlyRatio", "production.AvailabilityForecast",
        "production.MonthlyForecast", "production.ScenarioVolume"),
    "production_clock.interpolate_monthly_history": trial("HistoryEstimate", "HistoryInterpolation",
        "InterpolatedHistoryRow", "MonthlyHistoryRow"),
    "production_clock.prepare_interval_history": stable("IntervalHistoryRow", "IntervalReport",
        "series.Period"),
    "production_clock.prepare_monthly_history": stable("MonthlyHistoryRow", "MonthlyReport"),
    "statistical_decline.fit_monthly": trial("Curve", "Fit", "FitOptions", "Prior",
        "production_clock.MonthlyReport"),
    "statistical_decline.forecast_paths": trial("Curve", "Fit", "FitOptions", "Loss", "Noise",
        "Observation", "PathForecast", "PathMonth", "Prior", "VolumeSummary", "Weights",
        "production_clock.MonthlyHistoryRow"),
    "statistical_decline.objective": stable("Loss", "Noise", "Observation", "PowerLoss", "Weights",
        refuses=(_PRIOR,)),
    "statistical_batch.forecast_batch": trial("BatchResult", "Group", "GroupMonth", "GroupResult",
        "MedianPrior", "WellInput", "WellResult", "production_clock.Interruption",
        "production_clock.MonthlyAvailability", "production_clock.MonthlyHistoryRow",
        "production_clock.MonthlyReport", "statistical_decline.Curve", "statistical_decline.Fit",
        "statistical_decline.FitOptions", "statistical_decline.Loss", "statistical_decline.Noise",
        "statistical_decline.Observation", "statistical_decline.Prior",
        "statistical_decline.VolumeSummary", "statistical_decline.Weights"),
    "well.annulus_pressure": stable("AnnulusGas", "AnnulusPressure", "FluidLevel"),
    "well.annulus_pressure_two_levels": stable("AnnulusGas", "FluidLevel", "TwoLevelPressure"),
    "well.calibrate_inflow": stable("FittedTest", "Inflow", "WellTest"),
    "well.inflow_rate": stable("FittedTest", "Inflow", "InflowRate"),
    "tubing.inflow_corners": stable("well.FittedTest", "well.Inflow", "well.WellTest"),
    "tubing.operating_points": trial("Crossing", "OperatingPoints", "OperatingRange",
        "OutflowPoint", "PumpPoint", "well.FittedTest", "well.Inflow"),
    "tubing.tubing_pressure": trial("FluidPoint", "ProfilePoint", "Station", "TubingPressure",
        "TubingSection"),
    "diagnostics.chan_diagnostic": stable(*_HISTORY_ROWS, "ChanDiagnostic", "ChanPoint",
        "ExcludedPeriod"),
    "diagnostics.hall_plot": stable(*_HISTORY_ROWS, "ExcludedPeriod", "HallPlot", "HallPoint"),
    "diagnostics.hall_slope": stable("ExcludedPeriod", "HallPlot", "HallPoint", "HallSlope"),
    "pcp.curve_rate": stable("CurvePoint", "CurveRate", "PumpCurve"),
    "pcp.displacement_from_geometry": stable("PumpDisplacement"),
    "pcp.operating_check": trial("CurveBalance", "CurvePoint", "CurveRate", "IntakeFluid",
        "OperatingCheck", "PumpCurve", "ReadingEffect", "VolumetricEfficiency"),
    "pcp.pump_load": stable("PumpLoad"),
    "pcp.volumetric_efficiency": stable("IntakeFluid", "VolumetricEfficiency"),
    "diluent.blend_density": stable("BlendDensity"),
    "diluent.blend_viscosity": stable("BlendViscosity", "RuleViscosity"),
    "diluent.diluent_for_api": stable("BlendDensity", "DiluentForApi"),
    "diluent.diluent_for_viscosity": stable("DiluentForViscosity", "RuleFraction"),
    "diluent.net_crude": stable("ErrorPart", "NetCrude"),
    "connectivity.fit_connectivity": trial("ConnectivityFit", "HoldoutError", "Injector",
        "PairConnectivity", "Producer", "ProducerFit"),
    "waterflood.linear_waterflood": trial("FloodEstimate", "FloodPoint", "LinearWaterflood",
        "RelativePermeabilityPoint"),
}

def _full(name, records):
    module = name.partition(".")[0]
    return {record if "." in record else f"{module}.{record}" for record in records}


@cache
def records_of(tier: Tier) -> frozenset[str]:
    """Full names of the records that operations of one tier accept or return."""
    return frozenset().union(*(_full(name, operation.records) for name, operation in OPERATIONS.items()
                               if operation.tier == tier))


@cache
def tier_of(name: str) -> Tier | None:
    """Tier of a public function or record, or None when no entry names it."""
    if name in OPERATIONS:
        return OPERATIONS[name].tier
    if name in records_of("stable"):
        return "stable"
    refused = (option.records for operation in OPERATIONS.values() for option in operation.refuses)
    return "experimental" if name in records_of("experimental").union(*refused) else None


def saved_records() -> frozenset[str]:
    """Full names of the records with a JSON form."""
    return records_of("stable").union(SAVED_TRIALS)


# Key of the field metadata that added_later returns.
ADDED_LATER = "wellkit_added_later"


_VERSION = re.compile(r"([0-9]{1,9}(?:\.[0-9]{1,9}){0,9})"
                      r"(?:(?:a|b|rc)[0-9]+)?(?:\.post[0-9]+)?(?:\.dev[0-9]+)?(?:\+[a-z0-9.]+)?")


def release_number(version):
    """The release a version belongs to, to compare: (0, 10) for "0.10", "0.10.0" and "0.10.0rc1".

    A development or pre-release version counts as its release, because it may already write the
    fields that release adds. None is text without a known release, such as "0+unknown", the
    version of a Wellkit that is not installed.
    """
    match = _VERSION.fullmatch(version)
    if match is None or version == "0+unknown":
        return None
    parts = [int(part) for part in match[1].split(".")]
    while parts and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def added_later(version, *, old_files_mean):
    """Metadata of a record field that files written before ``version`` do not have.

    Use it as ``field(default=..., metadata=added_later("0.8.0", old_files_mean=None))``. The
    reader then takes ``old_files_mean`` for a file from an earlier version. State what the old
    calculation did, which can differ from the default for new records. The constructor computes a
    field with ``init=False``, whatever ``old_files_mean`` says.
    """
    return {ADDED_LATER: (release_number(version), old_files_mean)}
