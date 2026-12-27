"""One entry for each public operation: its records and contract.

``wellkit.call``, the JSON codec, the NumPy number boundary and ``specs/catalog.toml`` all read this
table. To add an operation, add a ``stable`` entry and run ``python docs/render_stability.py``.

This module names functions and records as text and imports none of them, because every public
module reads it while it is imported.
"""

import re
from dataclasses import dataclass
from functools import cache

@dataclass(frozen=True)
class Operation:
    """One public function. Records without a module name belong to the function's module."""

    records: tuple[str, ...]
    # Raise it when the behaviour or the shape of the result changes.
    contract: int = 1


def stable(*records: str, contract: int = 1) -> Operation:
    return Operation(records, contract)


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
_WELLS = ("reservoir.VerticalRectangle", "reservoir.VerticalDisk", "reservoir.HorizontalWell",
    "reservoir.FracturedSlabs", "reservoir.FracturedRectangle", "reservoir.ConstantProductivity")
_HISTORY_ROWS = ("production_clock.MonthlyHistoryRow", "production_clock.IntervalHistoryRow",
    "series.Period")

OPERATIONS: dict[str, Operation] = {
    "production.back_forecast_activity": stable("BackForecast", "PastActivityForecast", "decline.MonthlyVolume"),
    "production.back_forecast_horizons": stable("BackForecast", "PastActivityForecast",
        "decline.MonthlyVolume"),
    "production.score_back_forecast": stable("BackForecastScore", "MethodScore", "ScoredForecast",
        "PastActivityForecast"),
    "production.compare_monthly": stable(*_MONTHLY_MODELS, *_MONTHLY_FITS, "MonthlyComparison",
        "MonthlyComparisonRow", "MonthlyForecast", "decline.ForecastRow", contract=2),
    "production.compare_monthly_or_persistence": stable(*_MONTHLY_MODELS, *_MONTHLY_FITS,
        "MonthlyComparison", "MonthlyComparisonRow", "MonthlyForecast", "PersistenceOnly",
        "PersistenceRow", "decline.ForecastRow", contract=2),
    "production.forecast_monthly": stable(*_MONTHLY_MODELS, *_MONTHLY_FITS, "MonthlyForecast",
        "decline.ForecastRow", contract=2),
    "production.forecast_monthly_with_activity": stable("ActivityForecast", "ScenarioVolume",
        "decline.MonthlyVolume"),
    "production.forecast_monthly_with_availability": stable(*_MONTHLY_FITS, "AvailabilityForecast",
        "AvailabilityVolume", "MonthlyForecast", "ScenarioVolume", "decline.ForecastRow", contract=2),
    # Another method behind "recommended" raises this contract.
    "production.forecast_monthly_with_fallback": stable("MonthlyFallbackForecast", "ScenarioVolume",
        "decline.MonthlyVolume", contract=2),
    "production.monthly_volumes_from_daily": stable("MonthlyTotal", "MonthlyTotals"),
    "production.persist_monthly": stable("PersistenceForecast", "PersistenceRow",
        "decline.MonthlyVolume"),
    "production.project_monthly_from_recent_rates": stable("ScenarioVolume",
        "decline.MonthlyVolume"),
    "production.tune_activity_weight": stable("PastActivityForecast", "ActivityWeight"),
    "production.volume_prediction_interval": stable("VolumeCalibration", "VolumeInterval"),
    "decline.compare_monthly_rate_curves": stable("Arps", "ArpsRateCandidate", "ComparisonFailure",
        "DeclineRateCandidate", "Duong", "DuongFitOptions", "SEPD", "SEPDFitOptions", "PLE", "PLEFitOptions",
        "ErrorMeasures", "FreeBEvidence", "HistoricalRateAttempt",
        "HistoricalRateObservation", "MonthlyRateFit", "RateCurveComparison", "RateCurveOutcome",
        "RateEvaluationMonth", "RatePrediction", "RateTimeOptions", "TransformedRateOptions",
        "TransformedRateTrial", "production_clock.MonthlyReport", contract=3),
    "decline.convert_decline": stable(),
    "decline.effective_to_nominal": stable(),
    "decline.eur_sensitivity": stable("Arps", "EURScenario", "EURSensitivity", "RatePoint",
        "RateTimeOptions", "WindowedRateTimeFit", contract=2),
    "decline.fit_cumulative_time": stable("Arps", "CumulativeTimeFit", "CumulativeTimePoint",
        contract=2),
    "decline.fit_fetkovich": stable("Estimate", "FetkovichFit", "FetkovichReservoir",
        "FetkovichStem", "RatePoint"),
    "decline.fit_interval_rate": stable("Arps", "FreeBEvidence", "HistoricalRateAttempt",
        "IntervalRateFit", "IntervalRateObservation", "RateTimeOptions",
        "production_clock.IntervalReport", "series.Period", contract=2),
    "decline.fit_late": stable("FreeBEvidence", "FreeBLateFit", "LateBDF", "LateFit", "LateFreeB",
        "RatePoint", "RateTimeFixedB", "RefinementControls"),
    "decline.fit_monthly": stable(*_MONTHLY_MODELS, *_MONTHLY_FITS, contract=2),

    "decline.fit_monthly_rate_window": stable("Arps", "FreeBEvidence", "HistoricalRateAttempt",
        "Duong", "DuongFitOptions", "SEPD", "SEPDFitOptions", "PLE", "PLEFitOptions",
        "HistoricalRateObservation", "MonthlyRateFit", "RateTimeOptions", "TransformedRateOptions",
        "TransformedRateTrial", "production_clock.MonthlyReport", contract=3),
    "decline.fit_rate_cumulative": stable("CumulativePoint", "RateCumulativeBounds",
        "RateCumulativeFit"),
    "decline.fit_rate_time": stable("Arps", "FreeBEvidence", "FreeBRateTimeFit", "RatePoint",
        "Duong", "DuongFitOptions", "SEPD", "SEPDFitOptions", "PLE", "PLEFitOptions",
        "RateTimeFit", "RateTimeFixedB", "RateTimeFreeB", "RateTimeOptions", "RateTimeResidualFit",
        "RefinementControls", contract=3),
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
        "decline.ForecastRow", "decline.MonthlyFit", "decline.MonthlyVolume", contract=2),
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
    "fluids.oil": stable(*_GAS_FACTORS, "BlackOil", "OilState", contract=5),
    "fluids.oil_bubblepoint": stable("BlackOil"),
    "fluids.oil_dead_viscosity": stable(),
    "fluids.sour_gas": stable("SourGasState", contract=2),
    "fluids.water": stable(*_GAS_FACTORS, "WaterEquilibrium", "WaterState"),
    "fluids.water_saturated_volumetrics_mccain": stable("WaterVolumetrics"),
    "fluids.water_solution_gas_mccain": stable(),
    "fluids.water_viscosity_kestin": stable(),
    "reservoir.aquifer_influx": stable("AquiferInflux", "AquiferInfluxSample",
        "InfiniteRadialAquifer"),
    "reservoir.aquifer_response": stable("AquiferResponse", "AquiferSample", "InfiniteAquifer",
        "SealedAquifer"),
    "reservoir.fit": stable(*_WELLS, "CumulativeObservation", "FitProductivityAndStorage",
        "FitStorage", "PSSState", "PhysicalFit", "PressureObservation", "RateObservation", contract=2),
    "reservoir.forecast": stable(*_WELLS, "Forecast", "ForecastState", "PressureInterval",
        "Productivity"),
    "reservoir.forecast_tabulated": stable("ConstitutivePoint", "TabulatedOptions",
        "VariablePSSResult", "VariablePSSState"),
    "reservoir.gas_material_balance": stable("GasMaterialBalance", "GasMaterialBalancePoint",
        "GasMaterialBalanceRow"),
    "reservoir.volumetric_oil_in_place": stable("VolumetricInPlace", "InPlaceSensitivity"),
    "reservoir.volumetric_gas_in_place": stable("VolumetricInPlace", "InPlaceSensitivity"),
    "reservoir.oil_material_balance_by_point": stable("MaterialBalancePoint",
        "PointMaterialBalance", "PointOilInPlace"),
    "reservoir.oil_material_balance": stable("KnownInflux", "MaterialBalancePoint",
        "MaterialBalanceRow", "OilMaterialBalance", "ScaledInflux"),
    "reservoir.productivity": stable(*_WELLS, "Productivity"),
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
        "TraceControls", "WellField"),
    "sweep.isolated_radial_partition": stable("Injector", "IsolatedRadialPartition", "SeedWeight"),
    "sweep.radial_travel_time": stable("RadialInjector", "RadialTravel"),
    "sweep.trace": stable("Isotropic", "PermeabilityTensor", "RadialWell", "Streamline",
        "StreamlineResult", "StreamlineTrace", "TraceControls", "WellField"),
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
        "GasStandard", "PhaseForecastRow", "PhaseVolume", "PowerRatio", "PrimaryCurve",
        "decline.SegmentedTHM", "decline.THMExponentialTerminal", "decline.THMHyperbolicTerminal",
        "production_clock.ForecastClock", "production_clock.Interruption",
        "production_clock.MonthlyAvailability"),
    "multiphase.forecast_oil": stable(*_MONTHLY_FITS, "ConstantRatio", "GasStandard",
        "MonthlyRatio", "MonthlyRatios", "PhaseForecast", "PhaseForecastRow", "PhaseVolume",
        "decline.ForecastRow", "production.AvailabilityForecast", "production.MonthlyFallbackForecast",
        "production.MonthlyForecast", "production.ScenarioVolume"),
    "multiphase.forecast_oil_continuous": stable(*_CURVES, "ConstantRatio", "ContinuousForecast",
        "GasStandard", "PhaseForecastRow", "PhaseVolume", "PowerRatio", "PrimaryCurve",
        "decline.SegmentedTHM", "decline.THMExponentialTerminal", "decline.THMHyperbolicTerminal",
        "production_clock.ForecastClock", "production_clock.Interruption",
        "production_clock.MonthlyAvailability"),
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
        "production.MonthlyFallbackForecast", "production.MonthlyForecast", "production.ScenarioVolume"),

    "production_clock.prepare_interval_history": stable("IntervalHistoryRow", "IntervalReport",
        "series.Period"),
    "production_clock.prepare_monthly_history": stable("MonthlyHistoryRow", "MonthlyReport"),
    "statistical_decline.objective": stable("Loss", "Noise", "Observation", "PowerLoss", "Weights"),
    "well.static_gas_column": stable("StaticGasColumn"),
    "well.annulus_pressure": stable("AnnulusGas", "AnnulusPressure", "FluidLevel", contract=2),
    "well.annulus_pressure_two_levels": stable("AnnulusGas", "FluidLevel", "TwoLevelPressure"),
    "well.calibrate_inflow": stable("FittedTest", "Inflow", "WellTest"),
    "well.inflow_rate": stable("FittedTest", "Inflow", "InflowRate"),

    "tubing.inflow_corners": stable("well.FittedTest", "well.Inflow", "well.WellTest"),
    "tubing.operating_points": stable("Crossing", "OperatingPoints", "OperatingRange",
        "OutflowPoint", "PumpPoint", "well.FittedTest", "well.Inflow"),
    "tubing.gas_liquid_fluid": stable("GasLiquidFluid", "GasLiquidPoint", "CorrelationSpread"),
    "tubing.critical_flow_choke": stable("ChokeFlow", "ChokeAlternative"),
    "tubing.minimum_unloading_rate": stable("UnloadingRate"),
    "tubing.gas_liquid_pressure": stable("GasLiquidPoint", "GasLiquidPressure",
        "GasLiquidProfilePoint", "Station", "TubingSection"),
    "tubing.tubing_pressure": stable("FluidPoint", "ProfilePoint", "Station", "TubingPressure",
        "TubingSection"),
    "diagnostics.chan_diagnostic": stable(*_HISTORY_ROWS, "ChanDiagnostic", "ChanPoint",
        "ExcludedPeriod"),
    "diagnostics.hall_plot": stable(*_HISTORY_ROWS, "ExcludedPeriod", "HallPlot", "HallPoint"),
    "diagnostics.hall_slope": stable("ExcludedPeriod", "HallPlot", "HallPoint", "HallSlope"),
    "pcp.curve_rate": stable("CurvePoint", "CurveRate", "PumpCurve"),
    "pcp.displacement_from_geometry": stable("PumpDisplacement"),

    "pcp.pump_load": stable("PumpLoad"),
    "pcp.surface_efficiency": stable("SurfaceEfficiency"),
    "pcp.volumetric_efficiency": stable("IntakeFluid", "VolumetricEfficiency"),
    "pump_choice.check_pumps": stable("PumpComparison", "PumpFit", "PumpOption",
        "rods.RodSection"),
    "rods.rod_torque": stable("RodSection", "RodSectionTorque", "RodTorque"),
    "rods.rod_stress": stable("RodStress"),
    "rods.torque_margin": stable("TorqueMargin"),
    "diluent_plan.diluent_balance": stable("WellDiluent", "WellDiluentBalance", "DiluentBalance"),
    "diluent_plan.share_diluent": stable("WellDiluent", "WellDiluentShare", "DiluentShare"),
    "diluent.blend_density": stable("BlendDensity"),
    "diluent.blend_viscosity": stable("BlendViscosity", "RuleViscosity"),
    "diluent.diluent_for_api": stable("BlendDensity", "DiluentForApi"),
    "diluent.diluent_for_viscosity": stable("DiluentForViscosity", "RuleFraction"),
    "diluent.implied_crude_api": stable("ImpliedCrude"),
    "diluent.net_crude": stable("ErrorPart", "NetCrude"),
    "heavy_oil.solubility": stable("HeavyOilSolubility", "HeavyOilAccuracy"),
    "heavy_oil.state": stable("HeavyOilState", "HeavyOilAccuracy"),
    "finite_aquifer.carter_tracy_influx": stable("CarterTracyInflux", "CarterTracySample",
        "FiniteRadialAquifer"),
    "finite_aquifer.fetkovich_influx": stable("FetkovichInflux", "FetkovichSample",
        "FiniteRadialAquifer"),
    "viscosity.fit_temperature": stable("ViscosityLine", "ViscosityPoint"),
    "viscosity.viscosity_at": stable("MeasuredAccuracy", "ViscosityAtTemperature", "ViscosityLine",
        "ViscosityPoint"),

    "gas_deliverability.fit_back_pressure": stable("BackPressureFit", "FlowPoint"),
    "gas_deliverability.fit_laminar_turbulent": stable("FlowPoint", "LaminarTurbulentFit",
        "PseudoPressurePoint"),
    "gas_deliverability.rate_at_pressure": stable("BackPressureFit", "DeliverabilityRate",
        "FlowPoint", "LaminarTurbulentFit", "PseudoPressurePoint"),
    "gas_deliverability.rate_at_pseudo_pressure": stable("DeliverabilityRate", "FlowPoint",
        "LaminarTurbulentFit", "PseudoPressurePoint"),

    "changes.rate_state": stable("RateState", "pumped_test.PumpedWellTest"),
    "changes.explain_change": stable("Effect", "InjectionReading", "ReadingDifference", "RateChange",
        "RateState"),
    "changes.relative_errors": stable("quality.Repeatability"),

    "forecast_range.monthly_forecast_ranges": stable("WellRange", "ForecastRanges",
        "production.ActivityForecast", "production.PastActivityForecast", "production.ScenarioVolume"),
    "last_test.suggest_age_limits": stable("pumped_test.PumpedWellTest"),
    "last_test.learn_misses": stable("pumped_test.PumpedWellTest", "PastMiss", "PastMisses"),
    "last_test.rate_now": stable("pumped_test.PumpedWellTest", "PastMiss", "PastMisses", "RateNow"),
    "last_test.next_test_due": stable("pumped_test.PumpedWellTest", "PastMiss", "PastMisses", "AgeRange",
        "NextTest"),
    "last_test.compare_new_test": stable("pumped_test.PumpedWellTest", "PastMiss", "PastMisses", "RateNow",
        "NewTest"),
    "pumped_test.displacement_in_force": stable("PumpInstallation"),
    "pumped_test.with_pump_displacement": stable("PumpInstallation", "PumpedWellTest"),
    "pumped_test.by_well": stable("PumpedWellTest", "Rates"),

    "outcome.job_outcome": stable("JobRate", "JobEvent", "JobOutcome"),
    "outcome.monthly_rate": stable("JobRate"),

    "quality.check_series": stable("DefinitionMismatch", "Flag", "FlagReport"),
    "quality.check_tests": stable("DefinitionMismatch", "Flag", "FlagReport",
        "pumped_test.PumpedWellTest"),
    "quality.find_level_shifts": stable("Event", "EventReport"),
    "quality.find_outliers": stable("Flag", "OutlierReport"),
    "quality.find_stops": stable("Event", "EventReport"),
    "quality.fit_line": stable("LineFit"),
    "quality.repeatability": stable("Repeatability", "pumped_test.PumpedWellTest"),
    "quality.review_series": stable("Event", "Flag", "ReviewedRow", "SeriesReview"),

    "relative_permeability.corey": stable("waterflood.RelativePermeabilityPoint"),
    "relative_permeability.let": stable("LetShape", "waterflood.RelativePermeabilityPoint"),
    "relative_permeability.fit_curve": stable("FittedParameter", "PhaseFit", "CurveInterval",
        "RelativePermeabilityFit", "waterflood.RelativePermeabilityPoint"),
    "survey.positions": stable("Survey", "SurveyPoint", "SurveyPositions", "SurveyStation"),
    "survey.doglegs": stable("DoglegInterval", "DoglegProfile", "Survey", "SurveyStation"),
    "survey.pump_seat": stable("PumpSeat", "Survey", "SurveyStation"),
    "survey.rod_contact": stable("ContactElement", "RodContact", "RodOnTubing", "Survey",
        "SurveyStation", "rods.RodSection"),

    "waterflood.linear_waterflood": stable("FloodEstimate", "FloodPoint", "LinearWaterflood",
        "RelativePermeabilityPoint"),
    "well_allocation.test_rates": stable("TestRate", "TestRateRow", "pumped_test.PumpedWellTest"),
    "well_allocation.theoretical_volumes": stable("TestRate", "ProducingTime", "TheoreticalVolume"),
    "well_allocation.allocate_total": stable("TheoreticalVolume", "Allocation", "AllocatedShare"),
    "well_allocation.compare_with_reported": stable("TheoreticalVolume", "ReportedVolume",
        "VolumeComparison"),
}

# Public functions that take tables. They are not operations: `call` refuses them by name. Each
# module keeps its own tuple.
_TABLES_FUNCTIONS: tuple[str, ...] = tuple(f"tables.{name}" for name in (
    "read_raw", "match_columns", "clean", "match_wells", "join_nearest", "regular_steps"))

# wellkit.field
_FIELD_FUNCTIONS: tuple[str, ...] = tuple(f"field.{name}" for name in (
    "rates_now", "rate_changes", "forecast", "diluent_need", "suspect_tests", "job_outcomes"))

TABLE_FUNCTIONS = _TABLES_FUNCTIONS + _FIELD_FUNCTIONS


def _full(name, records):
    module = name.partition(".")[0]
    return {record if "." in record else f"{module}.{record}" for record in records}


@cache
def records() -> frozenset[str]:
    """Full names of the records that the operations accept or return: those with a JSON form."""
    return frozenset().union(*(_full(name, operation.records) for name, operation in OPERATIONS.items()))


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
