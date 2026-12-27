# Stable error codes

The `code` on a `wellkit.WellkitError` identifies a rejected request or an
unrepresentable result. Use the message to diagnose a particular request.
When supplied, `field` identifies the offending input and `context` carries
structured details. `error.to_dict()` includes the code, message and any
supplied details. See [serialization](serialization.md).

The module column points to argument, unit and range requirements in the
API reference. The list also reserves codes used by shared validation
helpers in these modules. Individual operations
raise the subset relevant to their inputs.

The method contracts also describe domain errors for the
[monthly phase operations](../../specs/multiphase-monthly.md#python-contract),
[continuous phase forecasts](../../specs/multiphase-continuous.md#results-and-numerical-domain),
[ratio derivation, fit and projection](../../specs/monthly-ratio-fit.md),
[declared interval history](production-clock.md#declared-interval-history),
[rectangular-well productivity](../../specs/pvt-vertical-rectangle.md#inputs),
the [disk](../../specs/pvt-vertical-pss.md#public-contract-verticaldisk),
[two-slab](../../specs/pvt-fractured-linear-pss.md#public-contract-fracturedslabs) and
[fractured rectangle](../../specs/pvt-fractured-rectangle-pss.md#public-contract) wells and the [closed tank](reservoir.md#rejections).

| Code | Module or codec |
| --- | --- |
| `ambiguous_center` | [patterns](patterns.md) |
| `ambiguous_rate` | [Arps profiles](decline.md#arps-profiles-with-segments) |
| `ambiguous_role` | [sweep](sweep.md) |
| `ambiguous_root` | [fluids](fluids.md) |
| `ambiguous_target` | [decline](decline.md#classic-production-scenarios) |
| `ambiguous_unwrap` | [patterns](patterns.md) |
| `ambiguous_water_cut` | [well](well.md#rejections) |
| `anisotropy_domain` | [horizontal well](../../specs/pvt-horizontal-well.md#accepted-range) |
| `annulus_not_laminar` | [tubing](tubing.md#rejections) |
| `area_range` | [Rectangular-well productivity](../../specs/pvt-vertical-rectangle.md#inputs) |
| `aspect_domain` | [horizontal well](../../specs/pvt-horizontal-well.md#accepted-range), [fractured rectangle](../../specs/pvt-fractured-rectangle-pss.md#public-contract) |
| `asymptotic_target` | [decline](decline.md#classic-production-scenarios) |
| `axis_not_strictly_increasing` | [series](series.md) |
| `backend_failure` | [patterns](patterns.md) |
| `bdf_before_origin` | [decline](decline.md) |
| `before_anchor` | [decline](decline.md), [Continuous phase forecasts](../../specs/multiphase-continuous.md#results-and-numerical-domain) |
| `beyond_reservoir_volume` | [type curves](decline.md#fit_fetkovich) |
| `eigenvalue_count_failed` | [type curves](decline.md#fit_fetkovich) |
| `bessel_not_converged` | [radial transient](reservoir.md#radial-transient) |
| `binary_required` | [fluids](fluids.md) |
| `boundary` | [decline](decline.md) |
| `budget_exceeded` | [sweep](sweep.md) |
| `calendar_domain` | [decline](decline.md), [typewell](typewell.md), [monthly history](production-clock.md), [daily to monthly](production.md#daily-volumes-to-months) |
| `collapsed_rate_bounds` | [decline](decline.md) |
| `collinear_samples` | [spatial](spatial.md) |
| `column_exists` | [tables](tables.md#refusals) |
| `column_type` | [tables](tables.md#refusals) |
| `conductivity_domain` | [fractured rectangle](../../specs/pvt-fractured-rectangle-pss.md#public-contract) |
| `conflicting_history` | [Declared interval history](production-clock.md#declared-interval-history), [monthly history](production-clock.md#monthly-history), [diagnostics](diagnostics.md#rejections) |
| `conflicting_rows` | [tables](tables.md#refusals) |
| `conflicting_tests` | [pumped_test](pumped_test.md#two-records-of-one-date) |
| `constitutive_point_required` | [closed tank](reservoir.md#rejections) |
| `controls_not_used` | [aquifer response](reservoir.md#aquifer_response) |
| `coordinate_resolution` | [spatial](spatial.md) |
| `coordinate_unit_mismatch` | [spatial](spatial.md) |
| `correlation_undefined` | [fluids](fluids.md) |
| `crs_mismatch` | [spatial](spatial.md) |
| `date_absent` | [series](series.md) |
| `date_out_of_range` | [series](series.md) |
| `date_required` | [decline](decline.md), [series](series.md), [daily to monthly](production.md#daily-volumes-to-months), [activity forecast](production.md#wells-that-stop-and-restart), [well allocation](well_allocation.md) |
| `dates_out_of_order` | [changes](changes.md#rejections) |
| `day_unavailable` | [series](series.md) |
| `days_above_calendar` | [well allocation](well_allocation.md) |
| `degenerate_fit` | [decline](decline.md), [Monthly ratio fit and projection](../../specs/monthly-ratio-fit.md) |
| `degenerate_segment` | [sweep](sweep.md) |
| `dependent_terms` | [oil in place](reservoir.md#oil_material_balance) |
| `depth_above_level` | [well](well.md#rejections) |
| `derivative_model_mismatch` | [fluids](fluids.md) |
| `diluent_not_lighter` | [diluent](diluent.md), [diluent_plan](diluent_plan.md) |
| `dispersion_convention_required` | [series](series.md) |
| `domain_boundary_ambiguous` | [closed tank](reservoir.md#rejections) |
| `drawdowns_not_distinct` | [gas_deliverability](gas_deliverability.md) |
| `duplicate_completion` | [typewell](typewell.md) |
| `duplicate_component` | [fluids](fluids.md) |
| `duplicate_contribution` | [patterns](patterns.md) |
| `duplicate_date` | [decline](decline.md), [series](series.md), [daily to monthly](production.md#daily-volumes-to-months) |
| `duplicate_event` | [typewell](typewell.md) |
| `duplicate_key` | [series](series.md) |
| `duplicate_level` | [spatial](spatial.md) |
| `duplicate_member` | [patterns](patterns.md) |
| `duplicate_molar_mass` | [fluids](fluids.md) |
| `duplicate_month` | [decline](decline.md), [typewell](typewell.md), [patterns](patterns.md), [well allocation](well_allocation.md) |
| `duplicate_name` | [fluids](fluids.md) |
| `duplicate_observation` | [patterns](patterns.md) |
| `duplicate_pair` | [fluids](fluids.md) |
| `duplicate_path` | [sweep](sweep.md) |
| `duplicate_query` | [typewell](typewell.md) |
| `duplicate_sample` | [spatial](spatial.md) |
| `duplicate_seed` | [sweep](sweep.md) |
| `duplicate_time` | [closed tank](reservoir.md#rejections) |
| `duplicate_weight` | [sweep](sweep.md) |
| `duplicate_well` | [sweep](sweep.md), [diluent_plan](diluent_plan.md) |
| `eigensystem_not_converged` | [aquifer response](reservoir.md#aquifer_response) |
| `empty_completions` | [typewell](typewell.md) |
| `empty_field` | [sweep](sweep.md) |
| `empty_input` | [typewell](typewell.md) |
| `empty_path` | [sweep](sweep.md) |
| `empty_points` | [series](series.md) |
| `empty_sample` | [typewell](typewell.md) |
| `end_point_mismatch` | [relative_permeability](relative_permeability.md#rejections) |
| `evaluation_limit` | [closed tank](reservoir.md#rejections) |
| `event_keys` | [typewell](typewell.md) |
| `exclusion_crossing` | [sweep](sweep.md) |
| `exponent_outside_range` | [gas_deliverability](gas_deliverability.md) |
| `extrapolation_required` | [fluids](fluids.md#water-correlations), [Monthly ratio fit and projection](../../specs/monthly-ratio-fit.md) |
| `factor_keys` | [typewell](typewell.md) |
| `file_not_found` | [tables](tables.md#refusals) |
| `file_not_settled` | [tables](tables.md#refusals) |
| `fit_at_limit` | [relative_permeability](relative_permeability.md#rejections) |
| `fit_domain` | [typewell](typewell.md) |
| `fit_failed` | [EUR sensitivity](decline.md#windowed-rate-time-fits-and-eur-sensitivity), [monthly forecast with fallback](production.md#monthly-forecast-with-fallback), [historical monthly rate windows](decline.md#historical-monthly-rate-windows), [Duong, SEPD and PLE fits](decline.md#duong-sepd-and-ple-fits), [comparison on reserved months](decline.md#comparison-on-reserved-months), [Monthly ratio fit and projection](../../specs/monthly-ratio-fit.md) |
| `fit_not_converged` | [decline](decline.md#classic-production-scenarios), [relative_permeability](relative_permeability.md#rejections) |
| `flat_rate` | [Arps profiles](decline.md#arps-profiles-with-segments) |
| `flowing_not_below_shut_in` | [gas_deliverability](gas_deliverability.md) |
| `fluid_outside_grid` | [tubing](tubing.md#rejections) |
| `forecast_boundary` | [Monthly ratio fit and projection](../../specs/monthly-ratio-fit.md) |
| `free_b_requires_empirical_bdf` | [decline](decline.md) |
| `function_evaluation_failed` | [series](series.md) |
| `function_required` | [series](series.md) |
| `gas_assumption_required` | [fluids](fluids.md) |
| `gas_basis_mismatch` | [Ratio delivery checks](ratio-fit.md#delivery-checks) |
| `gas_outside_range` | [well](well.md#rejections) |
| `gas_root_not_stable` | [fluids](fluids.md) |
| `gas_state_mismatch` | [fluids](fluids.md) |
| `gas_temperature_not_covered` | [well](well.md#rejections) |
| `gradient_below_intake_required` | [well](well.md#rejections) |
| `grid_budget_exceeded` | [decline](decline.md) |
| `history_limit` | [closed tank](reservoir.md#rejections), [oil in place](reservoir.md#oil_material_balance), [gas in place](reservoir.md#gas_material_balance) |
| `ill_conditioned_root` | [fluids](fluids.md) |
| `incompatible_pipeline_units` | [sweep](sweep.md) |
| `incompatible_ratio` | [Monthly phase forecasts](multiphase.md#effective-monthly-ratios), [Continuous phase forecasts](../../specs/multiphase-continuous.md#results-and-numerical-domain) |
| `incompatible_units` | [sweep](sweep.md) |
| `incomplete_fluid_grid` | [tubing](tubing.md#rejections) |
| `incomplete_pair` | [decline](decline.md), [series](series.md) |
| `incomplete_surface_torque_inputs` | [pump_choice](pump_choice.md#rejections) |
| `incomplete_volumes` | [well_allocation](well_allocation.md) |
| `inconsistent_blend` | [diluent](diluent.md) |
| `inconsistent_fit` | [gas_deliverability](gas_deliverability.md) |
| `inconsistent_levels` | [well](well.md#rejections) |
| `inconsistent_line` | [viscosity](viscosity.md) |
| `inconsistent_match` | [decline](decline.md) |
| `index_not_a_column` | [tables](tables.md#refusals) |
| `infeasible_constraints` | [decline](decline.md) |
| `infeasible_target` | [decline](decline.md#classic-production-scenarios) |
| `insufficient_data` | [decline](decline.md), [production](production.md), [Duong, SEPD and PLE fits](decline.md#duong-sepd-and-ple-fits), [comparison on reserved months](decline.md#comparison-on-reserved-months), [well allocation](well_allocation.md) |
| `insufficient_history` | [Monthly ratio fit and projection](../../specs/monthly-ratio-fit.md) |
| `insufficient_observations` | [closed tank](reservoir.md#rejections), [oil in place](reservoir.md#oil_material_balance), [gas in place](reservoir.md#gas_material_balance) |
| `insufficient_points` | [decline](decline.md), [series](series.md), [spatial](spatial.md), [diagnostics](diagnostics.md#rejections) |
| `insufficient_table` | [closed tank](reservoir.md#rejections) |
| `integer_offset_required` | [series](series.md) |
| `integration_limit` | [decline](decline.md), [Continuous phase forecasts](../../specs/multiphase-continuous.md#results-and-numerical-domain) |
| `interpolation_domain` | [typewell](typewell.md) |
| `interval_outside_domain` | [series](series.md) |
| `invalid_amount` | [series](series.md) |
| `invalid_aquifer` | [aquifer influx](reservoir.md#aquifer_influx), [finite_aquifer](finite_aquifer.md) |
| `invalid_area_per_side_m2` | [two-slab fracture](../../specs/pvt-fractured-linear-pss.md#public-contract-fracturedslabs) |
| `invalid_as_of` | [typewell](typewell.md) |
| `invalid_associated` | [Monthly ratio derivation](../../specs/monthly-ratio-fit.md#derive) |
| `invalid_atmosphere` | [well](well.md#rejections) |
| `invalid_availability` | [production](production.md) |
| `invalid_axial_load` | [rods](rods.md) |
| `invalid_axis` | [spatial](spatial.md) |
| `invalid_b` | [decline](decline.md), [production](production.md), [comparison on reserved months](decline.md#comparison-on-reserved-months) |
| `invalid_b_bounds` | [decline](decline.md) |
| `invalid_backend` | [patterns](patterns.md) |
| `invalid_backend_result` | [patterns](patterns.md) |
| `invalid_basis` | [decline](decline.md), [typewell](typewell.md) |
| `invalid_bdf_window` | [decline](decline.md) |
| `invalid_bounds` | [decline](decline.md), [production](production.md), [closed tank](reservoir.md#rejections), [sweep](sweep.md) |
| `invalid_box_x_m` | [horizontal well](../../specs/pvt-horizontal-well.md#accepted-range) |
| `invalid_box_y_m` | [horizontal well](../../specs/pvt-horizontal-well.md#accepted-range) |
| `invalid_bracket` | [series](series.md) |
| `invalid_budget` | [decline](decline.md), [closed tank](reservoir.md#rejections), [radial transient](reservoir.md#radial-transient), [aquifer response](reservoir.md#aquifer_response) |
| `invalid_cancel` | [sweep](sweep.md) |
| `invalid_casing_pressure` | [well](well.md#rejections) |
| `invalid_clock` | [Continuous phase forecasts](../../specs/multiphase-continuous.md#results-and-numerical-domain), [diagnostics](diagnostics.md#rejections) |
| `invalid_clock_age` | [Continuous phase forecasts](../../specs/multiphase-continuous.md#results-and-numerical-domain) |
| `invalid_coefficients` | [production](production.md) |
| `invalid_collection` | [fluids](fluids.md) |
| `invalid_columns` | [series](series.md) |
| `invalid_completion` | [typewell](typewell.md) |
| `invalid_component` | [fluids](fluids.md) |
| `invalid_constitutive_point` | [closed tank](reservoir.md#rejections) |
| `invalid_constraints` | [decline](decline.md) |
| `invalid_controls` | [decline](decline.md), [sweep](sweep.md) |
| `invalid_convention` | [decline](decline.md) |
| `invalid_conversion` | [series](series.md) |
| `invalid_conversion_factor` | [series](series.md) |
| `invalid_coordinate` | [patterns](patterns.md), [sweep](sweep.md) |
| `invalid_coordinate_space` | [patterns](patterns.md), [sweep](sweep.md) |
| `invalid_count` | [log-time diagnostics](series.md#log-time-diagnostics) |
| `invalid_coverage` | [production](production.md) |
| `invalid_cumulative` | [decline](decline.md#classic-production-scenarios) |
| `invalid_cumulative_order` | [decline](decline.md) |
| `invalid_curve` | [pcp](pcp.md) |
| `invalid_date` | [decline](decline.md), [patterns](patterns.md), [well](well.md#rejections), [activity forecast](production.md#wells-that-stop-and-restart), [changes](changes.md#rejections) |
| `invalid_datum` | [well](well.md#rejections) |
| `invalid_decline_limit` | [typewell](typewell.md) |
| `invalid_density` | [diluent](diluent.md), [viscosity](viscosity.md) |
| `invalid_depth` | [well](well.md#rejections) |
| `invalid_displacement` | [pcp](pcp.md), [changes](changes.md#rejections), [pump_choice](pump_choice.md#rejections) |
| `invalid_domain` | [decline](decline.md), [fluids](fluids.md), [Monthly ratio fit and projection](../../specs/monthly-ratio-fit.md), [radial transient](reservoir.md#radial-transient), [aquifer response](reservoir.md#aquifer_response), [aquifer influx](reservoir.md#aquifer_influx), [finite_aquifer](finite_aquifer.md) |
| `invalid_drainage_radius_m` | [disk well](../../specs/pvt-vertical-pss.md#public-contract-verticaldisk) |
| `invalid_duplicates_policy` | [series](series.md) |
| `invalid_edges` | [spatial](spatial.md) |
| `invalid_effective` | [decline](decline.md), [production](production.md) |
| `invalid_efficiency_range` | [pump_choice](pump_choice.md#rejections) |
| `invalid_end_point` | [relative_permeability](relative_permeability.md#rejections) |
| `invalid_envelope` | [serialization](serialization.md) |
| `invalid_error` | [diluent](diluent.md), [oil in place](reservoir.md#oil_material_balance), [gas in place](reservoir.md#gas_material_balance), [changes](changes.md#rejections) |
| `invalid_eur` | [EUR sensitivity](decline.md#windowed-rate-time-fits-and-eur-sensitivity) |
| `invalid_event` | [typewell](typewell.md) |
| `invalid_exclusion` | [Monthly ratio derivation](../../specs/monthly-ratio-fit.md#derive) |
| `invalid_extrapolation` | [Monthly ratio fit and projection](../../specs/monthly-ratio-fit.md) |
| `invalid_factor` | [typewell](typewell.md) |
| `invalid_fallback` | [typewell](typewell.md) |
| `invalid_field` | [sweep](sweep.md) |
| `invalid_file` | [tables](tables.md#refusals) |
| `invalid_fit` | [Monthly ratio fit and projection](../../specs/monthly-ratio-fit.md), [gas_deliverability](gas_deliverability.md) |
| `invalid_flow` | [series](series.md) |
| `invalid_fluid` | [fluids](fluids.md), [pcp](pcp.md), [tubing](tubing.md#rejections), [heavy oil](heavy_oil.md) |
| `invalid_forecast_calendar` | [monthly forecast with fallback](production.md#monthly-forecast-with-fallback) |
| `invalid_fraction` | [diluent](diluent.md), [well](well.md#rejections), [changes](changes.md#rejections) |
| `invalid_fracture_conductivity_m3` | [fractured rectangle](../../specs/pvt-fractured-rectangle-pss.md#public-contract) |
| `invalid_friction_share` | [pump_choice](pump_choice.md#rejections) |
| `invalid_function_value` | [series](series.md) |
| `invalid_gap_policy` | [diagnostics](diagnostics.md#rejections) |
| `invalid_gas` | [well](well.md#rejections) |
| `invalid_gas_basis` | [Monthly phase forecasts](multiphase.md#effective-monthly-ratios) |
| `invalid_gas_cap` | [oil in place](reservoir.md#oil_material_balance) |
| `invalid_gas_gravity` | [well](well.md#rejections), [heavy oil](heavy_oil.md) |
| `invalid_gas_volume_factor` | [fluids](fluids.md) |
| `invalid_geometry` | [pcp](pcp.md) |
| `invalid_gradient` | [well](well.md#rejections) |
| `invalid_gravity` | [diluent](diluent.md), [diluent_plan](diluent_plan.md), [heavy oil](heavy_oil.md) |
| `invalid_grid` | [spatial](spatial.md) |
| `invalid_grid_steps` | [decline](decline.md) |
| `invalid_half_length_m` | [fractured rectangle](../../specs/pvt-fractured-rectangle-pss.md#public-contract) |
| `invalid_half_width_m` | [two-slab fracture](../../specs/pvt-fractured-linear-pss.md#public-contract-fracturedslabs), [fractured rectangle](../../specs/pvt-fractured-rectangle-pss.md#public-contract) |
| `invalid_history` | [Declared interval history](production-clock.md#declared-interval-history), [monthly history](production-clock.md#monthly-history), [Monthly ratio fit and projection](../../specs/monthly-ratio-fit.md), [monthly ratio comparison](ratio-fit.md#compare-fits-on-reserved-months), [diagnostics](diagnostics.md#rejections) |
| `invalid_horizon` | [decline](decline.md), [activity forecast](production.md#wells-that-stop-and-restart) |
| `invalid_identification_threshold` | [decline](decline.md) |
| `invalid_identity` | [patterns](patterns.md), [sweep](sweep.md) |
| `invalid_inflow` | [well](well.md#rejections), [tubing](tubing.md#rejections) |
| `invalid_influx` | [oil in place](reservoir.md#oil_material_balance) |
| `invalid_input` | [decline](decline.md), [production](production.md), [sweep](sweep.md) |
| `invalid_interaction` | [fluids](fluids.md) |
| `invalid_interruption` | [production clocks](production-clock.md#set-the-forecast-clock) |
| `invalid_interval` | [decline](decline.md), [closed tank](reservoir.md#rejections), [patterns](patterns.md), [Continuous phase forecasts](../../specs/multiphase-continuous.md#results-and-numerical-domain), [radial transient](reservoir.md#radial-transient), [diluent](diluent.md) |
| `invalid_isolated_source` | [sweep](sweep.md) |
| `invalid_iterable` | [fluids](fluids.md), [series](series.md), [typewell](typewell.md), [comparison on reserved months](decline.md#comparison-on-reserved-months), [aquifer response](reservoir.md#aquifer_response) |
| `invalid_key` | [series](series.md) |
| `invalid_kind` | [Monthly ratio derivation](../../specs/monthly-ratio-fit.md#derive), [monthly ratio comparison](ratio-fit.md#compare-fits-on-reserved-months) |
| `invalid_length` | [rods](rods.md) |
| `invalid_level` | [well](well.md#rejections) |
| `invalid_limit` | [sweep](sweep.md) |
| `invalid_limits` | [decline](decline.md) |
| `invalid_line` | [sweep](sweep.md), [viscosity](viscosity.md) |
| `invalid_liquid_volume` | [Water cut](multiphase.md#water-cut) |
| `invalid_max_iter` | [series](series.md) |
| `invalid_member` | [patterns](patterns.md) |
| `invalid_method` | [monthly forecast with fallback](production.md#monthly-forecast-with-fallback), [series](series.md), [Monthly ratio fit and projection](../../specs/monthly-ratio-fit.md), [spatial](spatial.md) |
| `invalid_min_count` | [typewell](typewell.md) |
| `invalid_min_pairs` | [series](series.md) |
| `invalid_min_points` | [series](series.md) |
| `invalid_missing_policy` | [decline](decline.md), [series](series.md) |
| `invalid_mode` | [typewell](typewell.md) |
| `invalid_model` | [fluids](fluids.md), [decline](decline.md), [sweep](sweep.md), [spatial](spatial.md), [forecast_range](forecast_range.md) |
| `invalid_model_domain` | [decline](decline.md) |
| `invalid_molar_mass` | [fluids](fluids.md) |
| `invalid_month` | [decline](decline.md), [typewell](typewell.md), [patterns](patterns.md), [activity forecast](production.md#wells-that-stop-and-restart), [well allocation](well_allocation.md) |
| `invalid_month_end_policy` | [series](series.md) |
| `invalid_months` | [typewell](typewell.md) |
| `invalid_moving_operation` | [series](series.md) |
| `invalid_name` | [fluids](fluids.md), [pump_choice](pump_choice.md#rejections) |
| `invalid_nominal` | [decline](decline.md) |
| `invalid_null_policy` | [series](series.md) |
| `invalid_number` | [decline](decline.md), [fluids](fluids.md), [series](series.md), [closed tank](reservoir.md#rejections), [patterns](patterns.md), [sweep](sweep.md), [spatial](spatial.md), [radial transient](reservoir.md#radial-transient), [aquifer response](reservoir.md#aquifer_response), [heavy oil](heavy_oil.md) |
| `invalid_observation` | [EUR sensitivity](decline.md#windowed-rate-time-fits-and-eur-sensitivity), [decline](decline.md), [production](production.md), [typewell](typewell.md), [closed tank](reservoir.md#rejections), [oil in place](reservoir.md#oil_material_balance), [gas in place](reservoir.md#gas_material_balance), [well allocation](well_allocation.md) |
| `invalid_reservoir` | [type-curve match](decline.md#fit_fetkovich) |
| `invalid_observations` | [decline](decline.md#classic-production-scenarios) |
| `invalid_oil_fraction` | [well](well.md#rejections) |
| `invalid_operation` | [series](series.md), [spatial](spatial.md) |
| `invalid_option` | [closed tank](reservoir.md#rejections), [fluids](fluids.md#water-correlations), [dead oil](fluids.md#oil_dead_viscosity), [pcp](pcp.md#a-test-with-diluent), [changes](changes.md#rejections), [heavy oil](heavy_oil.md) |
| `invalid_options` | [windowed rate-time fitting](decline.md#windowed-rate-time-fits-and-eur-sensitivity), [historical monthly rate windows](decline.md#historical-monthly-rate-windows), [Duong, SEPD and PLE fits](decline.md#duong-sepd-and-ple-fits), [comparison on reserved months](decline.md#comparison-on-reserved-months), [closed tank](reservoir.md#rejections), [spatial](spatial.md), [monthly ratio comparison](ratio-fit.md#compare-fits-on-reserved-months), [daily to monthly](production.md#daily-volumes-to-months), [pump_choice](pump_choice.md#rejections), [tables](tables.md#refusals) |
| `invalid_origin` | [decline](decline.md), [Duong, SEPD and PLE fits](decline.md#duong-sepd-and-ple-fits), [comparison on reserved months](decline.md#comparison-on-reserved-months) |
| `invalid_outflow` | [tubing](tubing.md#rejections) |
| `invalid_outside_policy` | [series](series.md) |
| `invalid_pair` | [fluids](fluids.md) |
| `invalid_pairs` | [decline](decline.md), [series](series.md) |
| `invalid_parameter` | [sweep](sweep.md) |
| `invalid_partition` | [sweep](sweep.md) |
| `invalid_path` | [sweep](sweep.md) |
| `invalid_period` | [series](series.md) |
| `invalid_period_unit` | [series](series.md) |
| `invalid_permeability_m2` | [Rectangular-well productivity](../../specs/pvt-vertical-rectangle.md#inputs), [disk well](../../specs/pvt-vertical-pss.md#public-contract-verticaldisk), [two-slab fracture](../../specs/pvt-fractured-linear-pss.md#public-contract-fracturedslabs), [fractured rectangle](../../specs/pvt-fractured-rectangle-pss.md#public-contract) |
| `invalid_permeability_x_m2` | [horizontal well](../../specs/pvt-horizontal-well.md#accepted-range) |
| `invalid_permeability_y_m2` | [horizontal well](../../specs/pvt-horizontal-well.md#accepted-range) |
| `invalid_permeability_z_m2` | [horizontal well](../../specs/pvt-horizontal-well.md#accepted-range) |
| `invalid_plateau` | [decline](decline.md#classic-production-scenarios) |
| `invalid_point` | [sweep](sweep.md) |
| `invalid_points` | [viscosity](viscosity.md), [gas_deliverability](gas_deliverability.md) |
| `invalid_polygon` | [spatial](spatial.md) |
| `invalid_position` | [series](series.md) |
| `invalid_pressure` | [closed tank](reservoir.md#rejections), [aquifer influx](reservoir.md#aquifer_influx), [diagnostics](diagnostics.md#rejections), [well](well.md#rejections), [pcp](pcp.md), [tubing](tubing.md#rejections), [gas_deliverability](gas_deliverability.md), [heavy oil](heavy_oil.md), [pump_choice](pump_choice.md#rejections), [finite_aquifer](finite_aquifer.md) |
| `invalid_pressure_basis` | [well](well.md#rejections) |
| `invalid_primary` | [Monthly phase forecasts](multiphase.md#effective-monthly-ratios), [Continuous phase forecasts](../../specs/multiphase-continuous.md#results-and-numerical-domain), [Monthly ratio fit and projection](../../specs/monthly-ratio-fit.md), [monthly ratio comparison](ratio-fit.md#compare-fits-on-reserved-months) |
| `invalid_productivity` | [closed tank](reservoir.md#rejections) |
| `invalid_profile_tolerance` | [decline](decline.md) |
| `invalid_pseudo_pressure` | [gas_deliverability](gas_deliverability.md) |
| `invalid_pump` | [tubing](tubing.md#rejections) |
| `invalid_query` | [typewell](typewell.md) |
| `invalid_radii` | [disk well](../../specs/pvt-vertical-pss.md#public-contract-verticaldisk) |
| `invalid_ramp` | [decline](decline.md#classic-production-scenarios) |
| `invalid_rate` | [series](series.md), [Arps profiles](decline.md#arps-profiles-with-segments), [closed tank](reservoir.md#rejections), [sweep](sweep.md), [pcp](pcp.md), [well](well.md#rejections), [tubing](tubing.md#rejections), [changes](changes.md#rejections), [diluent_plan](diluent_plan.md), [gas_deliverability](gas_deliverability.md), [pump_choice](pump_choice.md#rejections) |
| `invalid_rate_basis` | [sweep](sweep.md) |
| `invalid_rate_limit` | [Continuous phase forecasts](../../specs/multiphase-continuous.md#results-and-numerical-domain) |
| `invalid_rate_sign` | [sweep](sweep.md) |
| `invalid_rate_unit` | [Continuous phase forecasts](../../specs/multiphase-continuous.md#results-and-numerical-domain) |
| `invalid_rated_pressure` | [pump_choice](pump_choice.md#rejections) |
| `invalid_ratio` | [Monthly phase forecasts](multiphase.md#effective-monthly-ratios), [Continuous phase forecasts](../../specs/multiphase-continuous.md#results-and-numerical-domain) |
| `invalid_record` | [patterns](patterns.md), [sweep](sweep.md) |
| `invalid_reducer` | [patterns](patterns.md) |
| `invalid_reference` | [patterns](patterns.md) |
| `invalid_reference_rate` | [decline](decline.md) |
| `invalid_refinement_tolerance` | [decline](decline.md) |
| `invalid_relative_permeability` | [relative_permeability](relative_permeability.md#rejections) |
| `invalid_request` | [call](serialization.md#call-with-json-values) |
| `invalid_reset_indices` | [series](series.md) |
| `invalid_rock_water` | [oil in place](reservoir.md#oil_material_balance) |
| `invalid_rod_diameter` | [rods](rods.md) |
| `invalid_saddle` | [spatial](spatial.md) |
| `invalid_sample` | [sweep](sweep.md) |
| `invalid_samples` | [log-time diagnostics](series.md#log-time-diagnostics), [spatial](spatial.md) |
| `invalid_saturations` | [relative_permeability](relative_permeability.md#rejections) |
| `invalid_scale` | [production](production.md) |
| `invalid_scales` | [radial transient](reservoir.md#radial-transient) |
| `invalid_scenarios` | [EUR sensitivity](decline.md#windowed-rate-time-fits-and-eur-sensitivity) |
| `invalid_schedule` | [decline](decline.md), [closed tank](reservoir.md#rejections) |
| `invalid_section` | [tubing](tubing.md#rejections) |
| `invalid_sections` | [rods](rods.md), [pump_choice](pump_choice.md#rejections) |
| `invalid_seed_count` | [sweep](sweep.md) |
| `invalid_seed_index` | [sweep](sweep.md) |
| `invalid_segment` | [decline](decline.md) |
| `invalid_selection` | [series](series.md), [closed tank](reservoir.md#rejections), [patterns](patterns.md) |
| `invalid_setting` | [sweep](sweep.md) |
| `invalid_settings` | [sweep](sweep.md) |
| `invalid_shape` | [fluids](fluids.md), [spatial](spatial.md) |
| `invalid_shape_parameter` | [relative_permeability](relative_permeability.md#rejections) |
| `invalid_side_x_m` | [Rectangular-well productivity](../../specs/pvt-vertical-rectangle.md#inputs) |
| `invalid_side_y_m` | [Rectangular-well productivity](../../specs/pvt-vertical-rectangle.md#inputs) |
| `invalid_skin` | [Rectangular-well productivity](../../specs/pvt-vertical-rectangle.md#inputs), [disk well](../../specs/pvt-vertical-pss.md#public-contract-verticaldisk) |
| `invalid_smoothing` | [log-time diagnostics](series.md#log-time-diagnostics), [diagnostics](diagnostics.md#rejections) |
| `invalid_specific_gravity` | [rods](rods.md) |
| `invalid_speed` | [pcp](pcp.md), [rods](rods.md), [changes](changes.md#rejections), [pump_choice](pump_choice.md#rejections) |
| `invalid_starts` | [decline](decline.md) |
| `invalid_state` | [changes](changes.md#rejections) |
| `invalid_station` | [tubing](tubing.md#rejections) |
| `invalid_statistical_input` | [Statistical objective](../statistical-decline.md#score-a-curve-against-data) |
| `invalid_storage` | [closed tank](reservoir.md#rejections) |
| `invalid_table` | [tables](tables.md#refusals) |
| `invalid_temperature` | [well](well.md#rejections), [diluent](diluent.md), [viscosity](viscosity.md), [heavy oil](heavy_oil.md) |
| `invalid_tensor` | [sweep](sweep.md) |
| `invalid_tensor_unit` | [sweep](sweep.md) |
| `invalid_terminal` | [THM options](decline.md#initial-and-terminal-thm-options) |
| `invalid_terminal_decline` | [classic production](decline.md#classic-production-scenarios), [Arps profiles](decline.md#arps-profiles-with-segments), [THM options](decline.md#initial-and-terminal-thm-options) |
| `invalid_termination` | [sweep](sweep.md) |
| `invalid_test` | [well](well.md#rejections), [tubing](tubing.md#rejections) |
| `invalid_tests` | [quality](quality.md) |
| `invalid_text` | [fluids](fluids.md) |
| `invalid_thickness_m` | [Rectangular-well productivity](../../specs/pvt-vertical-rectangle.md#inputs), [disk well](../../specs/pvt-vertical-pss.md#public-contract-verticaldisk), [horizontal well](../../specs/pvt-horizontal-well.md#accepted-range), [fractured rectangle](../../specs/pvt-fractured-rectangle-pss.md#public-contract) |
| `invalid_time` | [decline](decline.md), [series](series.md), [typewell](typewell.md), [Arps profiles](decline.md#arps-profiles-with-segments), [closed tank](reservoir.md#rejections), [sweep](sweep.md), [aquifer influx](reservoir.md#aquifer_influx), [finite_aquifer](finite_aquifer.md) |
| `invalid_times` | [decline](decline.md#classic-production-scenarios) |
| `invalid_tolerance` | [series](series.md), [closed tank](reservoir.md#rejections), [radial transient](reservoir.md#radial-transient), [aquifer response](reservoir.md#aquifer_response), [tubing](tubing.md#rejections) |
| `invalid_torque` | [rods](rods.md) |
| `invalid_torque_limit` | [rods](rods.md), [pump_choice](pump_choice.md#rejections) |
| `invalid_transition` | [Arps profiles](decline.md#arps-profiles-with-segments) |
| `invalid_tubing_diameter` | [rods](rods.md) |
| `invalid_tubing_pressure` | [well](well.md#rejections) |
| `invalid_uncertainty` | [well](well.md#rejections) |
| `invalid_unit` | [decline](decline.md), [series](series.md), [patterns](patterns.md), [sweep](sweep.md) |
| `invalid_value` | [series](series.md), [typewell](typewell.md), [closed tank](reservoir.md#rejections), [well allocation](well_allocation.md) |
| `invalid_viscosity` | [diluent](diluent.md), [pcp](pcp.md), [rods](rods.md), [viscosity](viscosity.md), [heavy oil](heavy_oil.md) |
| `invalid_viscosity_pa_s` | [Rectangular-well productivity](../../specs/pvt-vertical-rectangle.md#inputs), [disk well](../../specs/pvt-vertical-pss.md#public-contract-verticaldisk), [two-slab fracture](../../specs/pvt-fractured-linear-pss.md#public-contract-fracturedslabs), [horizontal well](../../specs/pvt-horizontal-well.md#accepted-range), [fractured rectangle](../../specs/pvt-fractured-rectangle-pss.md#public-contract) |
| `invalid_volume` | [decline](decline.md), [production](production.md), [series](series.md), [diagnostics](diagnostics.md#rejections), [diluent](diluent.md) |
| `invalid_water_cut` | [well](well.md#rejections) |
| `invalid_weight` | [sweep](sweep.md), [activity forecast](production.md#wells-that-stop-and-restart) |
| `invalid_weighting` | [sweep](sweep.md) |
| `invalid_weights` | [rate fits with weights](decline.md#window-and-weights), [historical monthly rate windows](decline.md#historical-monthly-rate-windows), [Duong, SEPD and PLE fits](decline.md#duong-sepd-and-ple-fits), [comparison on reserved months](decline.md#comparison-on-reserved-months), [monthly ratio comparison](ratio-fit.md#compare-fits-on-reserved-months) |
| `invalid_well` | [sweep](sweep.md), [activity forecast](production.md#wells-that-stop-and-restart), [diluent_plan](diluent_plan.md) |
| `invalid_well_field` | [sweep](sweep.md) |
| `invalid_well_length_m` | [horizontal well](../../specs/pvt-horizontal-well.md#accepted-range) |
| `invalid_well_radius_m` | [Rectangular-well productivity](../../specs/pvt-vertical-rectangle.md#inputs), [disk well](../../specs/pvt-vertical-pss.md#public-contract-verticaldisk), [horizontal well](../../specs/pvt-horizontal-well.md#accepted-range) |
| `invalid_well_x_m` | [horizontal well](../../specs/pvt-horizontal-well.md#accepted-range) |
| `invalid_well_y_m` | [horizontal well](../../specs/pvt-horizontal-well.md#accepted-range) |
| `invalid_well_z_m` | [horizontal well](../../specs/pvt-horizontal-well.md#accepted-range) |
| `invalid_wells` | [diluent_plan](diluent_plan.md) |
| `invalid_window` | [decline](decline.md), [production](production.md), [series](series.md), [typewell](typewell.md), [Duong, SEPD and PLE fits](decline.md#duong-sepd-and-ple-fits), [comparison on reserved months](decline.md#comparison-on-reserved-months), [closed tank](reservoir.md#rejections), [Monthly ratio fit and projection](../../specs/monthly-ratio-fit.md), [monthly ratio comparison](ratio-fit.md#compare-fits-on-reserved-months), [diagnostics](diagnostics.md#rejections) |
| `invalid_yield_strength` | [rods](rods.md) |
| `invalid_zero_policy` | [patterns](patterns.md) |
| `inward_interval` | [sweep](sweep.md) |
| `length_domain` | [horizontal well](../../specs/pvt-horizontal-well.md#accepted-range) |
| `level_below_intake` | [well](well.md#rejections) |
| `mapping_required` | [series](series.md) |
| `measured_zero` | [decline](decline.md), [production](production.md) |
| `mesh_not_converged` | [aquifer response](reservoir.md#aquifer_response) |
| `metric_range` | [closed tank](reservoir.md#rejections) |
| `misaligned_path` | [sweep](sweep.md) |
| `missing_column` | [series](series.md) |
| `missing_columns` | [tables](tables.md#refusals) |
| `missing_compressibility` | [fluids](fluids.md) |
| `missing_dependency` | [EUR sensitivity](decline.md#windowed-rate-time-fits-and-eur-sensitivity), [monthly forecast with fallback](production.md#monthly-forecast-with-fallback), [Duong, SEPD and PLE fits](decline.md#duong-sepd-and-ple-fits), [comparison on reserved months](decline.md#comparison-on-reserved-months) |
| `missing_diluent` | [diluent](diluent.md), [diluent_plan](diluent_plan.md) |
| `missing_gas_volume_factor` | [fluids](fluids.md) |
| `missing_gravity` | [diluent](diluent.md), [diluent_plan](diluent_plan.md) |
| `missing_membership` | [patterns](patterns.md) |
| `missing_month` | [monthly forecast with fallback](production.md#monthly-forecast-with-fallback), [monthly phase forecasts](multiphase.md), [activity forecast](production.md#wells-that-stop-and-restart) |
| `missing_pair` | [fluids](fluids.md) |
| `missing_support` | [series](series.md) |
| `missing_uncertainty` | [well allocation](well_allocation.md) |
| `missing_value` | [pumped_test](pumped_test.md), [tables](tables.md#refusals) |
| `missing_weight` | [sweep](sweep.md) |
| `model_range` | [closed tank](reservoir.md#rejections), [aquifer influx](reservoir.md#aquifer_influx), [oil in place](reservoir.md#oil_material_balance), [gas in place](reservoir.md#gas_material_balance), [finite_aquifer](finite_aquifer.md) |
| `molar_mass_names_mismatch` | [fluids](fluids.md) |
| `month_mismatch` | [well allocation](well_allocation.md) |
| `negative_allocation` | [well allocation](well_allocation.md) |
| `negative_differential` | [closed tank](reservoir.md#rejections) |
| `negative_laminar_coefficient` | [gas_deliverability](gas_deliverability.md) |
| `negative_net_crude` | [diluent](diluent.md) |
| `negative_rate` | [decline](decline.md) |
| `negative_turbulent_coefficient` | [gas_deliverability](gas_deliverability.md) |
| `no_common_rates` | [tubing](tubing.md#rejections) |
| `no_depletion` | [gas in place](reservoir.md#gas_material_balance) |
| `no_diluent_needed` | [diluent_plan](diluent_plan.md) |
| `no_earlier_test` | [changes](changes.md) |
| `no_injector` | [sweep](sweep.md) |
| `no_net_crude` | [changes](changes.md#rejections) |
| `no_recent_test` | [changes](changes.md) |
| `no_valid_observation` | [typewell](typewell.md) |
| `non_declining_fit` | [decline](decline.md) |
| `non_finite_input` | [decline](decline.md) |
| `non_finite_result` | [decline](decline.md) |
| `non_finite_value` | [call](serialization.md#call-with-json-values), [serialization](serialization.md) |
| `non_positive_fit` | [decline](decline.md) |
| `nonfinite_result` | [patterns](patterns.md), [sweep](sweep.md) |
| `nonincreasing_time` | [sweep](sweep.md) |
| `nonlocal_pattern` | [patterns](patterns.md) |
| `nonpositive_compressibility` | [fluids](fluids.md) |
| `nonpositive_matrix` | [fluids](fluids.md) |
| `nonpositive_rate` | [decline](decline.md), [Duong, SEPD and PLE fits](decline.md#duong-sepd-and-ple-fits), [comparison on reserved months](decline.md#comparison-on-reserved-months) |
| `nonpositive_viscosity` | [fluids](fluids.md) |
| `normalization_overflow` | [typewell](typewell.md) |
| `not_bracketed` | [series](series.md) |
| `not_spd` | [sweep](sweep.md) |
| `numeric_range` | [decline](decline.md), [fluids](fluids.md), [production](production.md), [series](series.md), [Duong, SEPD and PLE fits](decline.md#duong-sepd-and-ple-fits), [comparison on reserved months](decline.md#comparison-on-reserved-months), [monthly history](production-clock.md), [statistical objective](../statistical-decline.md#score-a-curve-against-data), [spatial](spatial.md), [radial transient](reservoir.md#radial-transient), [monthly ratio comparison](ratio-fit.md#compare-fits-on-reserved-months), [diagnostics](diagnostics.md#rejections), [well](well.md#rejections), [pcp](pcp.md), [tubing](tubing.md#rejections), [rods](rods.md), [well allocation](well_allocation.md), [pump_choice](pump_choice.md#rejections) |
| `numerical_domain` | [closed tank](reservoir.md#rejections) |
| `numerical_failure` | [aquifer response](reservoir.md#aquifer_response), [fluids](fluids.md) |
| `observation_outside_periods` | [series](series.md) |
| `off_grid` | [tables](tables.md#refusals) |
| `optional_backend_missing` | [patterns](patterns.md), [tables](tables.md) |
| `output_exists` | [tables](tables.md#refusals) |
| `output_limit` | [spatial](spatial.md) |
| `outside_declared_bdf` | [decline](decline.md), [Continuous phase forecasts](../../specs/multiphase-continuous.md#results-and-numerical-domain) |
| `outside_declared_bdf_window` | [decline](decline.md) |
| `outside_measured_range` | [tubing](tubing.md#gas-and-liquid) |
| `outside_measured_error` | [viscosity](viscosity.md), [heavy oil](heavy_oil.md) |
| `outside_measured_temperatures` | [viscosity](viscosity.md) |
| `outside_profile` | [Arps profiles](decline.md#arps-profiles-with-segments), [Continuous phase forecasts](../../specs/multiphase-continuous.md#results-and-numerical-domain) |
| `outside_schedule` | [decline](decline.md), [closed tank](reservoir.md#rejections), [Continuous phase forecasts](../../specs/multiphase-continuous.md#results-and-numerical-domain) |
| `outside_shrinkage_data` | [diluent](diluent.md), [diluent_plan](diluent_plan.md) |
| `outside_table` | [closed tank](reservoir.md#rejections) |
| `outside_viscosity_form` | [viscosity](viscosity.md) |
| `overallocated_weights` | [sweep](sweep.md) |
| `overlapping_membership` | [patterns](patterns.md) |
| `parameter_out_of_range` | [decline](decline.md) |
| `parameters_not_determined` | [relative_permeability](relative_permeability.md#rejections) |
| `partial_month` | [decline](decline.md) |
| `penetration_domain` | [horizontal well](../../specs/pvt-horizontal-well.md#accepted-range) |
| `period_required` | [series](series.md) |
| `position_absent` | [series](series.md) |
| `positive_match_elapsed_required` | [decline](decline.md) |
| `positive_required` | [decline](decline.md) |
| `precision_limit` | [closed tank](reservoir.md#rejections) |
| `prediction_out_of_range` | [decline](decline.md), [series](series.md), [comparison on reserved months](decline.md#comparison-on-reserved-months) |
| `pressure_outside_curve` | [pcp](pcp.md) |
| `pressure_outside_table` | [closed tank](reservoir.md#rejections) |
| `primary_mismatch` | [Ratio delivery checks](ratio-fit.md#delivery-checks) |
| `productivity_range` | [Rectangular-well productivity](../../specs/pvt-vertical-rectangle.md#inputs), [disk well](../../specs/pvt-vertical-pss.md#public-contract-verticaldisk), [two-slab fracture](../../specs/pvt-fractured-linear-pss.md#public-contract-fracturedslabs), [horizontal well](../../specs/pvt-horizontal-well.md#accepted-range), [fractured rectangle](../../specs/pvt-fractured-rectangle-pss.md#public-contract) |
| `projection_overlap` | [typewell](typewell.md) |
| `quadrature_limit` | [closed tank](reservoir.md#rejections) |
| `quadrature_not_converged` | [radial transient](reservoir.md#radial-transient) |
| `query_outside_domain` | [series](series.md) |
| `radius_domain` | [horizontal well](../../specs/pvt-horizontal-well.md#accepted-range) |
| `rank_deficient` | [series](series.md) |
| `rate_computable_not_reported` | [pumped_test](pumped_test.md#computed-rates) |
| `rates_not_distinct` | [gas_deliverability](gas_deliverability.md) |
| `ratio_coverage` | [Monthly phase forecasts](multiphase.md#effective-monthly-ratios), [monthly ratio comparison](ratio-fit.md#compare-fits-on-reserved-months) |
| `ratio_domain` | [Monthly ratio fit and projection](../../specs/monthly-ratio-fit.md), [Continuous phase forecasts](../../specs/multiphase-continuous.md#results-and-numerical-domain) |
| `removed_api` | [names and options that earlier versions had](../stability.md#removed-api) |
| `repeated_pump_name` | [pump_choice](pump_choice.md#rejections) |
| `resistance_range` | [two-slab fracture](../../specs/pvt-fractured-linear-pss.md#public-contract-fracturedslabs), [fractured rectangle](../../specs/pvt-fractured-rectangle-pss.md#public-contract) |
| `result_out_of_range` | [series](series.md), [closed tank](reservoir.md#rejections) |
| `reversed_interval` | [series](series.md) |
| `rod_drag_not_laminar` | [rods](rods.md) |
| `rod_not_inside_tubing` | [rods](rods.md) |
| `root_limit` | [closed tank](reservoir.md#rejections) |
| `rule_not_applicable` | [diluent](diluent.md) |
| `saturation_outside_curve` | [relative_permeability](relative_permeability.md#rejections) |
| `scaled_duration_out_of_range` | [closed tank](reservoir.md#rejections) |
| `scaled_time_out_of_range` | [decline](decline.md) |
| `selection_scope` | [patterns](patterns.md) |
| `shape_mismatch` | [spatial](spatial.md), [diagnostics](diagnostics.md#rejections) |
| `sheet_not_found` | [tables](tables.md#refusals) |
| `shut_in_values_differ` | [gas_deliverability](gas_deliverability.md) |
| `side_wall_domain` | [horizontal well](../../specs/pvt-horizontal-well.md#accepted-range) |
| `single_phase_requires_exponential` | [decline](decline.md) |
| `singular_system` | [spatial](spatial.md) |
| `singularity` | [sweep](sweep.md) |
| `skin_domain` | [Rectangular-well productivity](../../specs/pvt-vertical-rectangle.md#skin-limit), [disk well](../../specs/pvt-vertical-pss.md#skin-limit) |
| `source_unit_mismatch` | [series](series.md) |
| `species_mismatch` | [fluids](fluids.md) |
| `spectral_not_converged` | [aquifer response](reservoir.md#aquifer_response) |
| `speed_outside_curve` | [pcp](pcp.md) |
| `stagnation` | [sweep](sweep.md) |
| `standard_condition_mismatch` | [fluids](fluids.md) |
| `step_not_converged` | [tubing](tubing.md#rejections) |
| `sum_not_one` | [fluids](fluids.md) |
| `table_function` | [call](serialization.md#call-with-json-values) |
| `target_unreachable` | [diluent](diluent.md), [diluent_plan](diluent_plan.md) |
| `temperatures_too_close` | [viscosity](viscosity.md) |
| `time_before_anchor` | [decline](decline.md) |
| `time_domain_limit` | [closed tank](reservoir.md#rejections) |
| `too_few_pairs` | [changes](changes.md) |
| `too_few_points` | [viscosity](viscosity.md), [gas_deliverability](gas_deliverability.md), [relative_permeability](relative_permeability.md#rejections) |
| `topology_error` | [spatial](spatial.md) |
| `topology_rounding` | [spatial](spatial.md) |
| `transform_out_of_range` | [decline](decline.md) |
| `triangulation_failed` | [spatial](spatial.md) |
| `unattainable_tolerance` | [closed tank](reservoir.md#rejections) |
| `unbalanced_test` | [changes](changes.md) |
| `uncertified_panel` | [sweep](sweep.md) |
| `unconstrained_test` | [well](well.md#rejections) |
| `unexpected_dispersion_convention` | [series](series.md) |
| `unexpected_events` | [typewell](typewell.md) |
| `unexpected_fallback` | [typewell](typewell.md) |
| `unidentifiable` | [decline](decline.md) |
| `unidentifiable_fit` | [decline](decline.md#classic-production-scenarios) |
| `unidentifiable_time_axis` | [decline](decline.md) |
| `unit_mismatch` | [decline](decline.md) |
| `unknown_completion` | [typewell](typewell.md) |
| `unknown_fraction_basis` | [diluent](diluent.md) |
| `unknown_header` | [tables](tables.md#refusals) |
| `unknown_injector` | [sweep](sweep.md) |
| `unknown_model` | [relative_permeability](relative_permeability.md#rejections) |
| `unknown_operation` | [call](serialization.md#call-with-json-values) |
| `unknown_outside_choice` | [viscosity](viscosity.md) |
| `unknown_producer` | [sweep](sweep.md) |
| `unknown_rule` | [diluent](diluent.md) |
| `unknown_table` | [tables](tables.md#refusals) |
| `unknown_uptime` | [changes](changes.md#rejections) |
| `unknown_volume_method` | [diluent](diluent.md), [diluent_plan](diluent_plan.md) |
| `unknown_water_basis` | [diluent](diluent.md) |
| `unknown_water_cut_basis` | [pumped_test](pumped_test.md) |
| `unordered_observations` | [series](series.md) |
| `unordered_or_duplicate_pressure` | [closed tank](reservoir.md#rejections) |
| `unordered_or_overlapping_periods` | [series](series.md) |
| `unordered_windows` | [series](series.md) |
| `unreachable_rate` | [Arps profiles](decline.md#arps-profiles-with-segments) |
| `unreliable_constraint_solution` | [decline](decline.md) |
| `unreliable_system` | [spatial](spatial.md) |
| `unrepresentable_result` | [decline](decline.md), [sweep](sweep.md) |
| `unrepresentable_tensor` | [sweep](sweep.md) |
| `unsupported_aquifer` | [aquifer influx](reservoir.md#aquifer_influx), [finite_aquifer](finite_aquifer.md) |
| `unsupported_aspect_ratio` | [Rectangular-well productivity](../../specs/pvt-vertical-rectangle.md#inputs) |
| `unsupported_b` | [decline](decline.md) |
| `unsupported_basis` | [fluids](fluids.md) |
| `unsupported_constraints` | [decline](decline.md) |
| `unsupported_degree` | [series](series.md) |
| `unsupported_exterior` | [aquifer response](reservoir.md#aquifer_response) |
| `unsupported_fit` | [closed tank](reservoir.md#rejections) |
| `unsupported_fit_b` | [decline](decline.md) |
| `unsupported_inner_boundary` | [aquifer response](reservoir.md#aquifer_response) |
| `unsupported_model` | [decline](decline.md) |
| `unsupported_serialization` | [serialization](serialization.md) |
| `unsupported_size` | [spatial](spatial.md) |
| `unsupported_species` | [fluids](fluids.md) |
| `unsupported_topology` | [spatial](spatial.md) |
| `unsupported_unit` | [typewell](typewell.md) |
| `unsupported_units` | [fluids](fluids.md) |
| `unsupported_well` | [Reservoir productivity](reservoir.md#productivity) |
| `unused_compressibility` | [fluids](fluids.md), [heavy oil](heavy_oil.md) |
| `unused_gas_volume_factor` | [fluids](fluids.md) |
| `upper_boundary` | [decline](decline.md) |
| `value_unit_mismatch` | [spatial](spatial.md) |
| `viscosity_not_falling` | [viscosity](viscosity.md) |
| `viscosity_outside_curve` | [pcp](pcp.md) |
| `volume_unit_required` | [series](series.md) |
| `weak_curvature` | [decline](decline.md) |
| `well_not_small` | [Rectangular-well productivity](../../specs/pvt-vertical-rectangle.md#inputs) |
| `well_outside_box` | [horizontal well](../../specs/pvt-horizontal-well.md#accepted-range) |
| `wrong_drawdown_basis` | [gas_deliverability](gas_deliverability.md) |
| `x_mismatch` | [spatial](spatial.md) |
| `y_mismatch` | [spatial](spatial.md) |
| `zero_decline_no_time_scale` | [decline](decline.md) |
| `zero_primary` | [Monthly ratio derivation](../../specs/monthly-ratio-fit.md#derive) |
| `zero_theoretical_total` | [well allocation](well_allocation.md) |
| `zero_uncertainty` | [well allocation](well_allocation.md) |
| `zero_variance` | [typewell](typewell.md) |
