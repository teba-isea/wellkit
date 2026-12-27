"""The unit of each numeric input and output field of the stable operations.

A field whose name ends in a unit states it (``rate_bbl_day``). Every other numeric field has an
entry below, keyed by its operation or record. ``tests/test_units.py`` fails on a field that has
neither, so a new operation cannot be registered without saying what its numbers are.

Besides a unit, an entry is one of:

- ``dimensionless``: a ratio, exponent, saturation, weight or other pure number;
- ``count``: a number of things, or an index;
- ``as supplied``: the unit of the caller's own data or unit label, or one set by the arguments;
- ``not stated``: the documentation states no unit. It is not guessed.
"""

_SUFFIXES = {
    "bbl_day_per_rpm": "bbl/d per rpm", "deg_per_100ft": "deg/100 ft", "lbf_per_ft": "lbf/ft", "bpd_per_rpm": "bbl/d per rpm",
    "stb_day_per_psi": "STB/d/psi", "bbl_day2": "(bbl/d)^2", "bbl2_day2": "(bbl/d)^2",
    "bbl_day": "bbl/d", "bpd": "bbl/d", "stb_day": "STB/d", "stb_d": "STB/d",
    "mscf_day": "Mscf/d", "mscfd": "Mscf/d", "scf_day": "scf/d",
    "scf_stb_per_psi": "scf/STB/psi", "scf_stb": "scf/STB", "scf_bbl": "scf/bbl",
    "rb_stb_per_psi": "RB/STB/psi", "rb_stb": "RB/STB", "rb_scf": "RB/scf", "rcf_scf": "rcf/scf",
    "rb_per_stb": "RB/STB", "bbl_per_stb_oil": "bbl/STB of oil", "bbl_per_stb": "bbl/STB",
    "m3_m3": "m3/m3", "psi_per_ft": "psi/ft", "psi_per_ft_of_level": "psi/ft",
    "lb_per_ft3": "lbm/ft3", "lbm_ft3": "lbm/ft3", "lbf_ft": "lbf.ft", "lbf": "lbf",
    "kg_m3": "kg/m3", "g_cm3": "g/cm3", "g_mol": "g/mol", "kg_per_mol": "kg/mol",
    "mg_l": "mg/L", "mol_m3": "mol/m3", "mol_kg": "mol/kg", "m3_per_mol": "m3/mol",
    "m3_mol": "m3/mol", "m3_s_pa": "m3/s/Pa", "m3_per_pa_s": "m3/(Pa.s)", "m3_per_s": "m3/s",
    "m3_s": "m3/s", "m3_per_pa": "m3/Pa", "pa_s_m3_per_mol": "Pa.s.m3/mol", "pa_s": "Pa.s",
    "per_psi": "1/psi", "per_kpa": "1/kPa", "per_pa": "1/Pa", "per_day": "1/d", "per_s": "1/s",
    "psi_days": "psi.d", "psia2_cp": "psia2/cP", "cm3": "cm3", "m3": "m3", "m2": "m2",
    "bbl2": "bbl^2", "bbl": "bbl", "stb": "STB", "scf": "scf", "psia": "psia", "psi": "psi",
    "kpa": "kPa", "mpa": "MPa", "pa": "Pa", "md_ft": "ft (measured depth)",
    "tvd_ft": "ft (true vertical depth)", "ft": "ft", "mm": "mm", "in": "in", "rpm": "rpm",
    "cst": "cSt", "cp": "cP", "api": "degAPI", "degf": "degF", "f": "degF", "c": "degC",
    "temperature_r": "degR", "adjustment_r": "degR", "k": "K", "m": "m", "days": "d",
    "months": "months", "hours": "h", "deg": "degrees", "s": "s", "percent": "percent",
    "weight_percent": "wt%", "molality": "mol/kg", "fraction": "fraction (0 to 1)",
    "water_cut": "fraction (0 to 1)", "specific_gravity": "specific gravity (dimensionless)",
    "efficiency": "fraction (0 to 1)",
}
_BY_LENGTH = sorted(_SUFFIXES, key=len, reverse=True)

# One line per operation or record: "owner | kind: field field; kind: field".
# Kinds: 1 dimensionless, n count, u as supplied, ? not stated, anything else is the unit itself.
_KINDS = {"1": "dimensionless", "n": "count", "u": "as supplied", "?": "not stated"}
_TABLE = """
survey.rod_contact | 1: friction_coefficient
decline.Arps | 1: b
decline.Hyperbolic | 1: b
decline.FreeB | 1: b_bounds
decline.ArpsProfile | 1: b
decline.ArpsSegment | 1: b
decline.Segment | 1: b
decline.ProductionCurve | 1: b
decline.LateBDF | 1: b
decline.Estimate | u: value low high
decline.FetkovichStem | 1: re_over_rw b
decline.FetkovichReservoir | 1: porosity water_saturation
decline.FetkovichFit | 1: log_rmse
decline.fit_fetkovich | 1: rate_noise_fraction; u: cumulative
decline.Duong | ?: a; 1: m
decline.SEPD | 1: n
decline.PLE | 1: n; ?: d_hat_per_day_n
decline.FreeBMonthlyFit | 1: b_bounds normalized_sse; n: observations
decline.FreeBEvidence | 1: b_interval candidate_b level; n: degrees_of_freedom
decline.ArpsRateCandidate | 1: b b_bounds
decline.DuongFitOptions | 1: a_bounds m_bounds; n: max_nfev
decline.SEPDFitOptions | 1: n_bounds; n: max_nfev
decline.PLEFitOptions | 1: n_bounds; 1/day^n: d_hat_bounds_per_day_n; n: max_nfev
decline.RateTimeOptions | n: max_nfev
decline.TransformedRateOptions | ?: transform_scale
decline.compare_monthly_rate_curves | 1: test_weights weights
decline.RateCurveComparison | 1: test_weights
decline.ErrorMeasures | u: mae mean_error rmse
decline.HistoricalRateAttempt | n: evaluations max_nfev status; ?: initial
decline.MonthlyRateFit | 1: b_bounds; ?: loss
decline.HistoricalRateObservation | 1: effective_weight
decline.TransformedRateTrial | 1: b; ?: gap_tolerance optimality_gap transformed_objective unconstrained_alpha
decline.convert_decline | u: value return; 1: b
decline.effective_to_nominal | u: interval return; 1: effective b
decline.nominal_to_effective | u: interval nominal; 1: b return
decline.eur_sensitivity | 1: b_scenarios
decline.EURScenario | 1: b
decline.WindowedRateTimeFit | 1: b_bounds r_squared; n: fit_indices nfev selected_indices solver_status
decline.fit_cumulative_time | 1: b; n: max_iterations
decline.CumulativeTimeFit | n: evaluations
decline.fit_interval_rate | 1: b b_bounds weights
decline.IntervalRateFit | 1: b_bounds; ?: loss
decline.IntervalRateObservation | 1: effective_weight
decline.LateFit | ?: b_sensitivity_rms sensitivity_determinant
decline.fit_monthly_rate_window | 1: b b_bounds weights
decline.fit_rate_cumulative | 1: b
decline.RateCumulativeFit | 1: b; ?: transform_sse
decline.fit_rate_time | 1: weights b b_bounds
decline.RateTimeFit | ?: loss
decline.RateTimeResidualFit | 1: b_bounds r_squared weights; n: fit_indices nfev selected_indices solver_status; ?: loss
decline.solve_target_eur | 1: b
decline.SegmentedTHM | 1: final_b initial_b
decline.THMHyperbolicTerminal | 1: b
decline.THMExponentialTerminal | fraction per year: annual_tangent
forecast_range.ForecastRanges | 1: dependence nominal_coverage past_coverage past_coverage_by_phase; n: cases counted_cases cutoffs past_coverage_cases past_wells periods
production.compare_monthly | 1:
production.MonthlyComparison | 1: scale_factor
production.PersistenceOnly | months: months_since_last_observation
production.forecast_monthly_with_activity | 1: weight
production.ActivityForecast | 1: applied_weight producing_share restart_probability stop_probability weight
production.MonthlyFallbackForecast | ?: curve_parameters; months: months_since_last_observation
production.MonthlyTotal | u: reported_volume
production.PersistenceForecast | months: months_since_last_observation
production.project_monthly_from_recent_rates | ?: coefficients
production.ActivityWeight | 1: best_unshrunk weight; n: cases wells
production.volume_prediction_interval | 1: coverage
production.VolumeInterval | 1: nominal_coverage; n: observations tail_rank
production_clock.MonthlyReport | u: volume
production_clock.IntervalReport | u: volume
production_clock.IntervalHistoryRow | u: active_rate calendar_rate volume; 1: availability
production_clock.MonthlyHistoryRow | u: active_rate calendar_rate volume; 1: availability
tubing.GasLiquidPoint | 1: gas_z_factor; dyn/cm: surface_tension_dyn_cm
tubing.GasLiquidProfilePoint | 1: liquid_holdup
tubing.gas_liquid_fluid | 1: gas_specific_gravity water_fraction; dyn/cm: surface_tension_dyn_cm
tubing.GasLiquidFluid | 1: gas_specific_gravity
tubing.CorrelationSpread | 1: relative_difference
tubing.critical_flow_choke | 64ths of an inch: choke_size_64ths
tubing.ChokeFlow | 64ths of an inch: choke_size_64ths; 1: mean_absolute_error_fraction median_error_fraction nine_in_ten_error_fraction
tubing.minimum_unloading_rate | 1: gas_specific_gravity; dyn/cm: surface_tension_dyn_cm
tubing.UnloadingRate | 1: z_factor
well.static_gas_column | 1: gas_specific_gravity
well.StaticGasColumn | 1: gas_specific_gravity
reservoir.volumetric_oil_in_place | 1: porosity water_saturation; acres: area_acres
reservoir.volumetric_gas_in_place | 1: porosity water_saturation; acres: area_acres
reservoir.VolumetricInPlace | u: high_volume low_volume volume
reservoir.InPlaceSensitivity | u: high_input_volume low_input_volume
reservoir.oil_material_balance_by_point | 1: connate_water_saturation gas_cap_ratio
reservoir.PointMaterialBalance | 1: gas_cap_ratio
reservoir.PointOilInPlace | 1: expansion_m3_m3
typewell.MonthlyValue | u: value
typewell.AlignedObservation | u: normalized_value value; 1: factor
typewell.OffsetValue | u: value
typewell.empirical_cdf | u: values
typewell.EmpiricalCDF | u: sample
typewell.NumericEvent | u: value
typewell.EventValue | u: value
typewell.fit_normal_cdf | u: values
typewell.NormalCDF | n: count; u: mean sigma
typewell.forecast_p50 | n: min_count
typewell.P50History | n: count
typewell.monthly_percentiles | n: min_count
typewell.MonthlyPercentiles | n: count; u: p10 p50 p90
series.average_daily_rate | u: volume
series.AverageDailyRate | u: average_rate volume
series.bourdet_derivative | u: times values return; 1: smoothing_decades
series.combine_columns | n: min_points; u: return rows
series.convert_series | u: values
series.UnitConversion | 1: factor
series.ScaledSeries | u: values
series.scale_series | u: values; 1: factor
series.cumulative_reduce | u: values return; n: reset_before min_points
series.CashFlow | u: amount time
series.discount_flows | u: effective_rate
series.DiscountedSeries | u: effective_rate
series.DiscountedFlow | u: amount present_value time
series.fit_polynomial | u: points; n: degree
series.PolynomialFit | u: center coefficients residual_sum_squares scale; n: count excluded omitted
series.integrate | u: points start stop
series.AreaResult | u: area; n: missing_segments supported_segments
series.interpolate | u: points queries return
series.log_time_grid | u: start stop return; n: count
series.moving_reduce | u: values return; n: windows min_points
series.pearson | u: left right
series.observation_change.return | u: value
series.group_observations.return | u: value
series.select_dates.return | u: value
series.select_positions.return | u: value
typewell.align | 1: factors
series.R2Result | n: count omitted; 1: score
series.PearsonResult | 1: coefficient
series.Change | u: absolute; percent: percentage
changes.explain_change | 1: relative_errors
outcome.JobOutcome | 1: field_ratio uptime_after uptime_before; n: field_wells records_after records_before records_without_hours_after records_without_hours_before
quality.check_tests | u: limits
decline.ArpsDiagnostics | 1: b beta
reservoir.Productivity | ?: terms
production.BackForecast | n: dropped
decline.FreeBLateFit | ?: b_sensitivity_rms sensitivity_determinant
decline.RefinementControls | ?: ambiguity_distance loss_atol loss_rtol parameter_atol profile_atol profile_rtol; n: b_steps decline_steps max_evaluations max_iter starts
decline.RateTimeFixedB | 1: b
decline.RateTimeFreeB | 1: b_bounds
decline.FreeBRateTimeFit | ?: loss
decline.LateFreeB | 1: b_bounds; ?: b_sensitivity_floor sensitivity_det_floor
fluids.OilState | ?: data_ranges
series.reduce_periods | u: observations; n: min_points
series.PeriodReduction | n: count; u: value
series.reduce_values | u: values return; n: min_points
series.select_dates | u: observations
series.select_positions | u: observations
fluids.binary_gas_viscosity | 1: cross_section_ratio
fluids.DiluteViscosity | 1: cross_section_ratio
fluids.FirstDensityViscosity | 1: cross_section_ratio
fluids.PRComponent | 1: acentric_factor
fluids.PRInteraction | 1: kij
fluids.PRGasVolume | 1: a_reduced b_reduced z_factor
fluids.gas_from_gravity | 1: standard_z_factor
fluids.GravityGasState | 1: pressure_reduced standard_z_factor temperature_reduced z_factor
fluids.gas_volume_factor_from_z | 1: z_factor standard_z_factor
fluids.GasFormationVolumeFactor | 1: standard_z_factor z_factor
fluids.gas_z_kareem | 1: pressure_reduced temperature_reduced return
fluids.oil_bubblepoint | psia: return
fluids.oil_dead_viscosity | cP: return
fluids.SourGasState | 1: pressure_reduced temperature_reduced z_factor
fluids.water_solution_gas_mccain | scf/STB: return
fluids.water_viscosity_kestin | cP: return
reservoir.InfiniteRadialAquifer | 1: porosity
reservoir.AquiferInfluxSample | 1: time_d
reservoir.aquifer_response | 1: times_d
reservoir.InfiniteAquifer | n: max_cells; 1: relative_tolerance
reservoir.SealedAquifer | 1: absolute_tolerance radius_ratio relative_tolerance; n: max_cells max_modes
reservoir.AquiferResponse | 1: mesh_change_d
reservoir.AquiferSample | 1: response_d time_d
reservoir.VerticalDisk | 1: skin
reservoir.VerticalRectangle | 1: skin
reservoir.PhysicalFit | n: evaluations excluded_count; 1: relative_sensitivity_max relative_sensitivity_min; u: residuals rmse sse
reservoir.TabulatedOptions | n: max_depth max_evaluations max_iter; 1: pressure_rtol time_rtol
reservoir.VariablePSSResult | n: evaluations iterations
reservoir.GasMaterialBalancePoint | 1: z_factor
reservoir.gas_material_balance | 1: production_relative_error z_relative_error
reservoir.GasMaterialBalance | n: degrees_of_freedom; 1: error_probability r_squared trend_probability
reservoir.oil_material_balance | 1: connate_water_saturation gas_cap_ratio production_relative_error
reservoir.KnownInflux | 1: relative_error
reservoir.ScaledInflux | u: cumulative_shape
reservoir.OilMaterialBalance | n: degrees_of_freedom; 1: error_probability gas_cap_ratio gas_cap_ratio_interval influx_multiplier influx_multiplier_interval r_squared trend_probability
reservoir.MaterialBalanceRow | 1: gas_cap_share influx_share oil_share rock_water_share
reservoir.radial_mean_rate | 1: start_time_d stop_time_d relative_tolerance; n: max_evaluations
reservoir.RadialMeanRate | n: evaluations; 1: mean_rate_d quadrature_error_estimate start_time_d stop_time_d
reservoir.radial_rate | 1: time_d relative_tolerance; n: max_evaluations
reservoir.RadialRate | n: evaluations; 1: quadrature_error_estimate rate_d time_d
reservoir.RadialScales | 1: porosity
reservoir.radial_surface_rate | 1: relative_tolerance; n: max_evaluations
spatial.Grid | u: values x y
spatial.contours | u: levels
spatial.ContourLine | u: level points
spatial.Sample | u: value x y
spatial.Polygon | u: exterior holes
spatial.coverage_integral | u: x_edges y_edges
spatial.CoverageIntegral | u: covered_area integral uncovered_area
spatial.GridGeometry | u: x y
spatial.IDW | n: max_neighbors min_neighbors; 1: power; u: radius
spatial.ThinPlate | n: max_neighbors; u: radius
spatial.Kriging | n: max_neighbors min_neighbors; u: radius
spatial.LinearVariogram | u: nugget slope
spatial.SphericalVariogram | u: correlation_range nugget partial_sill
spatial.polygon_area | u: return
sweep.Injector | u: net_rate; n: seed_count
sweep.Producer | u: net_rate
sweep.Streamline | u: points; n: seed_index steps
sweep.SeedTermination | n: seed_index
sweep.SeedWeight | 1: denominator numerator; n: seed_index
sweep.InjectorBalance | n: arrived_seeds incomplete_seeds missing_seeds reported_seeds seed_count terminated_seeds; u: assigned_rate net_rate unassigned_rate
sweep.WeightedInjectorBalance | n: unweighted_seeds weighted_seeds
sweep.WeightedPair | n: arrivals; u: assigned_rate; 1: producer_factor
sweep.ProducerBalance | u: assigned_rate net_rate; 1: producer_factor
sweep.RadialWell | u: rate x y
sweep.fronts | u: times thickness; 1: porosity
sweep.TraceControls | ?: cancellation_tolerance; n: max_steps seed_count; u: metric_bounds metric_seed_radius metric_step metric_stop_radius
sweep.TimingControls | u: exclusion_radius max_panel_length minimum_speed; n: max_panels; 1: minimum_forward_cosine; ?: stagnation_tolerance
sweep.FrontPosition | u: point
sweep.Front | u: time
sweep.MultiwellModel | 1: porosity; u: thickness
sweep.PathTiming | u: distance elapsed_time; n: panels
sweep.TimedPoint | u: time x y
sweep.TimedLine | n: seed_index
sweep.StreamlineTrace | u: origin
sweep.PermeabilityTensor | ?: xx xy yy
sweep.isolated_radial_partition | turns: boundaries_in_turns
sweep.IsolatedRadialPartition | u: arc_rates; turns: boundaries_in_turns
sweep.RadialInjector | 1: porosity; u: reservoir_rate thickness
sweep.radial_travel_time | u: start_radius end_radius
sweep.RadialTravel | u: distance elapsed_time end_pore_speed end_radius start_pore_speed start_radius
patterns.MonthlyContribution | u: value
patterns.MonthlyAggregate | n: missing_contributions valid_contributions zero_contributions; u: value
patterns.CompletionVolume | u: injection production
patterns.Membership | 1: factor injection_loss
patterns.AllocatedVolume | 1: factor injection_loss; u: injection production
patterns.Assignment | 1: factor injection_loss
patterns.GeographicMember | degrees: latitude longitude
patterns.GeodesicGeometry | degrees: contour unwrap_start
patterns.ProjectedMember | u: x y
patterns.PlanarGeometry | u: area contour
patterns.MemberDistance | u: distance
patterns.AllocationBalance | 1: factor_sum; u: injection_loss injection_residual production_residual
multiphase.ConstantRatio | u: value
multiphase.MonthlyRatio | u: value
multiphase.PhaseVolume | u: average_rate cumulative volume
multiphase.PowerRatio | 1: early_slope late_slope; u: maximum minimum value
multiphase.forecast_gas_continuous | 1: availability
multiphase.forecast_oil_continuous | 1: availability
multiphase.water_cut | fraction (0 to 1): return
ratio_fit.compare_monthly_ratio_fits | 1: test_weights; u: prior_primary_volume
ratio_fit.RatioEvaluationMonth | u: associated_volume observed_ratio primary_volume
ratio_fit.RatioFit | ?: condition_number intercept slope; u: coordinate_max coordinate_min reference residuals rmse; n: rank
ratio_fit.RatioPrediction | u: associated_volume ratio
ratio_fit.RatioComparison | 1: test_weights
ratio_fit.derive_monthly_ratios | u: prior_primary_volume
ratio_fit.RatioObservation | u: cumulative_primary value
ratio_fit.RatioHistory | u: prior_primary_volume
ratio_fit.ProjectedMonthlyRatios | u: primary_volumes
statistical_decline.objective | ?: theta previous_residual
statistical_decline.Observation | u: age rate; 1: availability
statistical_decline.Noise | n: p; ?: phi sigma
statistical_decline.PowerLoss | 1: power
statistical_decline.Weights | 1: availability_power; u: half_life
statistical_decline.Loss | ?: data gradient penalty total weights
well.TwoLevelPressure | psi/ft: psi_per_ft_of_first_level psi_per_ft_of_second_level
tubing.OperatingRange | n: cases cases_without_stable_crossing
tubing.ProfilePoint | 1: reynolds
diagnostics.chan_diagnostic | 1: smoothing_decades
diagnostics.ChanPoint | 1: water_oil_ratio
diagnostics.ChanDiagnostic | 1: smoothing_decades
diagnostics.hall_plot | u: prior_volume; 1: smoothing_decades
diagnostics.HallPoint | u: cumulative_volume
diagnostics.HallPlot | u: prior_volume; 1: smoothing_decades
diagnostics.hall_slope | u: start_volume stop_volume
diagnostics.HallSlope | u: first_volume last_volume slope_psi_days_per_volume; n: point_count
pump_choice.check_pumps | fraction (0 to 1): efficiency_range; 1: friction_share_of_rated_torque
rods.RodSectionTorque | 1: taylor_number
rods.RodStress | 1: yield_share
rods.TorqueMargin | 1: share_of_limit
diluent_plan.WellDiluentBalance | 1: needed_diluent_per_crude
diluent_plan.DiluentShare | 1: share_of_need
diluent.DiluentForApi | 1: diluent_per_crude
diluent.net_crude | 1: gross_liquid_relative_error water_sediment_error diluent_relative_error
diluent.NetCrude | 1: crude_share_of_gross
heavy_oil.HeavyOilAccuracy | n: held_out_oils oils points
heavy_oil.HeavyOilState | 1: viscosity_ratio
finite_aquifer.FiniteRadialAquifer | 1: porosity
finite_aquifer.CarterTracySample | 1: pressure_response_d pressure_slope_d time_d time_over_outer_time
finite_aquifer.FetkovichSample | 1: time_d time_over_outer_time
viscosity.ViscosityLine | 1: intercept slope
viscosity.MeasuredAccuracy | n: predictions samples
gas_deliverability.BackPressureFit | ?: coefficient transient_coefficient; 1: exponent open_flow_over_largest_rate
gas_deliverability.LaminarTurbulentFit | ?: a b transient_a; 1: open_flow_over_largest_rate
gas_deliverability.DeliverabilityRate | 1: rate_over_largest_tested
changes.RateChange | 1: efficiency_after efficiency_before
quality.check_series | u: observations lowest highest; n: stale_count min_neighbors; 1: slip_tolerance_decades
quality.Flag | n: index rank; u: limit value
quality.DefinitionMismatch | n: indices rows_checked; 1: median_ratio
quality.FlagReport | n: efficiency_not_judged rows
quality.check_tests | 1: balance_tolerance efficiency_tolerance low_efficiency_share mismatch_share; n: mismatch_min_rows
quality.find_level_shifts | u: observations min_scale; 1: false_alarm_rate; n: min_segment
quality.Event | u: after before
quality.EventReport | n: rows
quality.find_outliers | u: observations min_scale; 1: false_alarm_rate; n: min_neighbors
quality.OutlierReport | n: latest_unjudged rows unjudged
quality.find_stops | u: observations stopped_at_or_below
quality.fit_line | u: x y inlier_threshold; n: trials seed
quality.LineFit | u: inlier_threshold intercept residual_scale slope; n: inliers
quality.review_series | u: observations stopped_at_or_below lowest; 1: false_alarm_rate slip_tolerance_decades; n: stale_count
quality.ReviewedRow | n: index; u: value
relative_permeability.corey | 1: water_saturations connate_water_saturation residual_oil_saturation water_end_point oil_end_point water_exponent oil_exponent
waterflood.RelativePermeabilityPoint | 1: oil water water_saturation
relative_permeability.let | 1: water_saturations connate_water_saturation residual_oil_saturation water_end_point oil_end_point
relative_permeability.LetShape | 1: e l t
relative_permeability.fit_curve | 1: connate_water_saturation residual_oil_saturation water_end_point oil_end_point
relative_permeability.CurveInterval | 1: oil oil_high oil_low water water_high water_low water_saturation
relative_permeability.RelativePermeabilityFit | 1: measured_range
relative_permeability.PhaseFit | n: degrees_of_freedom; 1: largest_correlation residual_standard_error residuals water_saturations
relative_permeability.FittedParameter | 1: high low standard_error value
waterflood.linear_waterflood | 1: initial_water_saturation free_gas_saturation oil_viscosity_relative_error water_viscosity_relative_error relative_permeability_ratio_relative_error pore_volumes_injected
waterflood.FloodEstimate | ?: high low value
waterflood.LinearWaterflood | n: front_between_rows later_fronts; 1: viscosity_ratio
waterflood.FloodPoint | 1: pore_volumes_injected
well_allocation.TestRate | 1: relative_error
well_allocation.TheoreticalVolume | n: tests_used
well_allocation.Allocation | 1: factor
well_allocation.AllocatedShare | 1: share
well_allocation.compare_with_reported | 1: coverage_factor
well_allocation.VolumeComparison | 1: ratio
last_test.rate_now | 1: level
last_test.next_test_due | 1: max_relative_width level
last_test.compare_new_test | 1: level
last_test.RateNow | u: high last_test_expected_high last_test_expected_low low test_value value; 1: level; n: own_well_misses past_misses past_wells
last_test.AgeRange | n: past_misses past_wells; 1: relative_width
last_test.NewTest | u: observed; 1: p_value
last_test.PastMiss | 1: log_miss
last_test.NextTest | 1: level max_relative_width
changes.InjectionReading | 1: efficiency_after efficiency_before
changes.rate_state | 1: balance_tolerance
changes.relative_errors | 1: displacement speed return
diluent.ImpliedCrude | 1: diluent_per_crude per_blend_api per_diluent_api; degAPI: per_percent_diluent_ratio
last_test.PastMisses | n: dates_conflicting tests_skipped_computable values_not_positive
last_test.suggest_age_limits | n: most_classes; d: return
production.BackForecastScore | n: cases wells zero_observed
production.MethodScore | 1: bias median_error total_error
production.ScoredForecast | 1: weight
production.back_forecast_horizons | months: horizons
pumped_test.displacement_in_force | bbl/d per rpm: return
quality.Repeatability | n: pairs wells; 1: relative_error
well_allocation.test_rates | 1: relative_error
"""


def _parse(table):
    entries = {}
    for line in table.strip().splitlines():
        owner, _, groups = line.partition(" | ")
        for group in groups.split("; "):
            kind, _, names = group.partition(":")
            for name in names.split():
                entries[owner, name] = _KINDS.get(kind, kind)
    return entries


_ENTRIES = _parse(_TABLE)


def unit_of(owner, field):
    """The unit of ``field`` of an operation or record, or ``None`` when nothing states or lists it.

    A result without field names is asked as ``unit_of(operation, "return")``.
    """
    if (entry := _ENTRIES.get((owner, field))) is not None:
        return entry
    if field == "months":
        return "months"
    for suffix in _BY_LENGTH:
        if field.endswith("_" + suffix) or field == suffix and len(suffix) > 3:
            return _SUFFIXES[suffix]
    return None
