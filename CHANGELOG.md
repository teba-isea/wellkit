# Changelog

<a id="0100"></a>
## [0.10.0] - 2026-12-28

`wellkit.tables` and `wellkit.field` turn a workbook of well tests into answers about each well, and the new
package `wellkit-mcp` lets you ask for them from Claude.

New calculations for progressing cavity pumps, rod strings, diluent, viscosity and heavy oil,
well tests, data quality, relative permeability, gas wells, aquifer influx, deviated wells, tubing with
free gas, chokes, gas liquid loading, volumetrics and monthly forecasts, a rate-now range, and new options
of `fluids.oil`. No name is removed,
and the numbers for inputs that 0.9.0 accepted are unchanged unless you pass a new option, except the
[corrected fits](#fixed-fits-near-a-limit).
`fluids.oil` can add a diagnostic and `fluids.sour_gas` returns new fields.

Several new calculations are **experimental**: not validated against measurements and not covered by the
deprecation promise. They are `last_test`, the activity forecast and its back-forecasts, `diluent_plan`,
`quality`, `rods`, `survey.rod_contact`, `pump_choice`, `outcome`, `tables` and `field`
([status](docs/status.md#experimental)).

### Upgrading from 0.9.0

- **The three decline rate fit and comparison contracts are 3** in `wellkit.call`.
  `fit_rate_time` and `fit_monthly_rate_window` fit Duong, SEPD and PLE, and
  `compare_monthly_rate_curves` accepts those families and includes them in its
  list of unrequested families when absent.
- **In `wellkit.call` the contract of `fluids.oil` is 5** and that of `fluids.sour_gas` is 2. Accept
  those numbers if you check them.
- **In `wellkit.call` the contract of seven operations is 2**, because their
  [corrected fits](#fixed-fits-near-a-limit) can answer differently near a search limit: `decline.fit_monthly`,
  `production.compare_monthly`, `compare_monthly_or_persistence`, `forecast_monthly` and
  `forecast_monthly_with_availability`, `typewell.forecast_p50` and `reservoir.fit`. Accept that number if you
  check it.
- **A new diagnostic code of `fluids.oil`, `undersaturated_viscosity_may_read_high`,** appears by
  default more than 2000 psi above the bubblepoint for oils up to 22.3 degAPI.
- **Some inputs that 0.9.0 refused are answered:** `fluids.gas_from_gravity` and `gas_z_kareem` below
  reduced pressure 0.2 and gas gravity from 0.553 (methane), and `well.calibrate_inflow` without the
  three uncertainties (all or none; then no range is given and `diagnostics` holds
  `no_declared_uncertainty`). Values that 0.9.0 answered are unchanged. If you relied on those
  refusals to screen inputs, screen them yourself.
- **`SourGasState` has new fields** (`viscosity_cp` and three that describe it). Records saved by
  0.9.0 load, with no viscosity and the reason that it was not recorded, and the 0.9.0 keywords still
  build one. Records saved now do not load in 0.9.0.
- **A request to `wellkit.call` may now omit record fields that have a Python default.** An omitted
  `MonthlyVolume.complete` then means a full month, as in Python. `from_dict` and `loads` stay strict.

### Added

- **`wellkit-mcp`, a separate experimental package**: ask about a workbook or run a calculation from Claude or
  another assistant that starts local MCP servers ([how](docs/ask-from-claude.md)). What it answers reaches the
  company that runs the model. `wellkit` gains no dependency for it.
- On Windows the `tables` extra also installs `tzdata`: without it every `time_zone` was refused there.

`decline.fit_fetkovich` and `decline.FetkovichStem`: the complete Fetkovich type curves (closed
circular reservoir joined to the Arps stems) and a match of dated rates that leaves out what the data
do not determine. [How to use it](docs/python-api/decline.md#fit_fetkovich).

The documentation starts again from the reader: a [getting-started guide](docs/getting-started.md) from an
invented workbook ([field.xlsx](examples/field.xlsx)) to today's oil and the wells that lost it,
[the field questions one by one](docs/field-questions.md), [how tests and wells are judged](docs/how-tests-are-judged.md),
[pump design](docs/pump-design.md), one page for [what is released, experimental or measured](docs/status.md)
and a [glossary](GLOSSARY.md). The Spanish getting-started guide is gone; the README stays in Spanish.

Two new modules work on whole tables, behind the optional extra `wellkit[tables]` (Polars and a spreadsheet reader; pandas tables are accepted). They are Python functions, not `wellkit.call` operations.

- **`wellkit.tables`** turns a spreadsheet or CSV into standard tables of tests, monthly volumes, readings, pumps, wells, jobs and events: `read_raw`, `match_columns`, `clean`, `match_wells`, `join_nearest` and `regular_steps`. Every input row is accepted or set aside with a reason, and every changed cell is logged. Headers match exact synonyms only; a doubt about a unit, a percent column, a date order, a decimal sign, a time zone or an hour refuses the file and names the argument that settles it. Rows that could not be read, or a blank gap, with accepted rows after them are listed in the result to check that they belong to the same table; `stop_row` ends the table. An unheaded second table glued to the first cannot be detected. A group title that leaves a header's meaning as it is (`PRODUCCION`, `TEST DATA`) is read without it. [How to use it](docs/python-api/tables.md).
- **`wellkit.field`** asks six questions about every well of those tables: `rates_now`, `rate_changes`, `forecast`, `diluent_need`, `suspect_tests` and `job_outcomes`. Each answer has a row per well, test or horizon with a status and a reason, and lists the options and defaults used. The numbers are those of the one-well functions and carry their limits. Where the data give a value but not its range or its comparison, the value is still given, labelled `value_without_range` (or `other_interval`, `need_only`), with the reason. [How to use it](docs/python-api/field.md).

Each new operation answers in Python and `wellkit.call`; it is stable unless listed above as experimental.

- **`pcp.surface_efficiency`** gives the volumetric efficiency of a well test from surface liquid and diluent rates, the pump constant, the speed and where the diluent enters, without intake fluid properties. [How to use it](docs/python-api/pcp.md).
- **Pump speed change is not in Wellkit:** its accuracy is not validated, so it is in the unpublished [wellkit-preview](preview/docs/speed-change.md) package.
- **What those results warn about:** `rate_now` says when the test it uses is outside its expected range, `check_tests` flags an efficiency far below the well's own past (on by default) and one above 1.05 from the pump constant, reported or not, `explain_latest` uses the uptime of a test record and water cut gives oil and water when computed rates are allowed. Two records of one well and date that disagree in what a question reads are never chosen by list order: they answer `conflicting_tests` or the date is left out; two speed readings of one time that disagree answer `conflicting_readings`. A test that cannot be true never lifts a stop: the reason names it.
- **`wellkit.last_test`** gives the liquid rate, net oil rate or intake pressure of a pumped well now, as its last usable test (rates scaled with pump speed; a test marked `valid=False` is never used), with a range learned from how past tests of your wells missed the next one, the day a new test is worth it and how unusual a new test is. Coverage holds on average for exchangeable errors only, which field tests are not. [How to use it](docs/python-api/last_test.md).
- **`wellkit.pumped_test`**: `PumpedWellTest` is one record of a pumped-well test for the operations that read tests, with `PumpInstallation` and `displacement_in_force` for the pump in the well on a date. [How to use it](docs/python-api/pumped_test.md).
- **Calls over many wells** answer with a row per item, with its status and reason: `well_allocation.test_rates` and `theoretical_volumes`.
- **Rates computed from other readings are opt-in.** Operations on test records use reported rates only; `compute_missing_rates=True` allows computed ones, and result rows name them in `computed_rates`. Records you pass on to another operation do not carry that mark.
- **`quality.repeatability`, `last_test.suggest_age_limits`, `diluent.implied_crude_api`, `production.back_forecast_horizons` and `production.score_back_forecast`** are also new.
- **`wellkit.outcome`** measures what came after a job on a well: `job_outcome` compares the rates after it with a baseline fixed at the job date (the recommended monthly forecast, or a recent level for days and tests), corrected by wells without jobs when you pass them, and gives downtime, the oil of the measured days and the other known changes. **It gives no range and no verdict**: the one tried failed its test on public data. [How to use it](docs/python-api/outcome.md).
- **`wellkit.rods`**: `rod_torque` adds hydraulic torque, declared pump friction and laminar rod drag; `rod_stress` gives the von Mises stress of a solid rod; `torque_margin` compares a torque with its limit. Pump friction is declared, never predicted, the axial load is an input, and no measured torque has been reproduced. [How to use it](docs/python-api/rods.md).
- **`wellkit.viscosity`**: `fit_temperature` and `viscosity_at` give dead oil viscosity at another temperature from two or more measurements (the Walther line of ASTM D341 with 0.7). Beyond the measured temperatures it answers only on request, with the errors measured on published heavy oils. It refuses a density outside 40 to 75 lbm/ft3 and flags a point far off a line of three or more. [How to use it](docs/python-api/viscosity.md).
- **`wellkit.changes`**: `explain_change` splits the change in net crude between two tests into pump displacement, speed, efficiency, water, diluent and declared downtime, which add up to the total. Each test declares whether the diluent joins below or above the pump; if that was not recorded, both readings and their difference are returned, and without a pump constant the pump and efficiency effects are merged. It is arithmetic, not a finding of cause. [How to use it](docs/python-api/changes.md).
- **`wellkit.diluent_plan`**: `diluent_balance` compares each well's injected diluent with what a target gravity needs; `share_diluent` splits a declared total in proportion to need. It works on volumes, and gravities are predicted. [How to use it](docs/python-api/diluent_plan.md).
- **`wellkit.well_allocation`**: `theoretical_volumes` and `compare_with_reported` set test-implied volumes beside booked monthly volumes; `allocate_total` shares a measured total in proportion or by uncertainty. [How to use it](docs/python-api/well_allocation.md).
- **`wellkit.gas_deliverability`** fits back-pressure and laminar-inertial-turbulent deliverability to flow-after-flow, isochronal and modified isochronal tests of a gas well, with open flow and the rate at a flowing sandface pressure. Line or wellhead pressure is not converted to sandface. [How to use it](docs/python-api/gas_deliverability.md).
- **`wellkit.heavy_oil`**: `state` gives viscosity, volume factor and density of a 6 to 22.3 degAPI oil with gas from a measured dead oil viscosity and solution gas-oil ratio, with the errors found on published oils, and refuses outside them. [How to use it](docs/python-api/heavy_oil.md).
- **`heavy_oil.solubility`** estimates the bubblepoint or the dissolved gas of an oil up to 16.5 degAPI, only with a correlation you name (Valko-McCain 2003, or an empirical fit for methane in extra-heavy oil, `coates_2005_methane_bitumen`, off by 5 to 34 % on the gas depending on the oil). It never replaces a measured value, and refuses outside each window. [How to use it](docs/python-api/heavy_oil.md).
- **`fluids.sour_gas` gives a viscosity** (Elsharkawy 2006) only for CO2 and N2 up to 0.10 together without H2S, inside a stated window; elsewhere it is `None` with the reason. No measured gas with ethane or heavier was compared. [Contract](specs/pvt-sour-gas.md).
- **`tubing.gas_liquid_pressure`** gives the pressure at the lower end of a tubing with free gas, from the wellhead pressure, by Beggs and Brill (1973), flow upward, with a fluid table and temperatures you declare. On 37 published wells held out from the choice of method the mean error of the pressure drop was 10.4 % (95 % interval 7.0 to 14.1). It refuses outside the range of the measured wells and with a rod string. It names a well shallower than the measured ones, and a fluid table with more dissolved gas than the well produces, which it reads at the bubblepoint. [Contract](specs/gas-liquid-tubing.md).
- **`wellkit.survey`**: `positions` gives true vertical depth from a directional survey, `doglegs` the dogleg severity, `pump_seat` the depths at a pump, and `rod_contact` the soft-string contact of rods with the tubing. The friction coefficient has no default, wear is not predicted and no measurement was reproduced. [How to use it](docs/python-api/survey.md).
- **`tubing.gas_liquid_fluid`** builds the fluid table of `gas_liquid_pressure` from correlations you name, for a black oil or a heavy oil with a measured dead viscosity, and says how far other correlations would differ. [Contract](specs/gas-liquid-tubing.md).
- **`tubing.critical_flow_choke`** gives rate or wellhead pressure at critical flow (Gilbert, Ros, Baxendell, Achong); on 485 published tests the mean error was 20 to 23 % read as psia, and under 1000 STB/d it reads much higher and gives no error figure. **`tubing.minimum_unloading_rate`** gives the Turner or Coleman gas rate to lift liquids; no error was measured. [Contract](specs/choke-and-unloading.md).
- **`reservoir.volumetric_oil_in_place` and `volumetric_gas_in_place`** with the bounds of the declared inputs, which are not percentiles, and **`oil_material_balance_by_point`**, the hand calculation without uncertainties. [Contract](specs/volumetric-in-place.md).
- **`well.static_gas_column`** gives the bottom pressure under dry sweet gas at rest. Largest errors found against a reference equation of state: 0.5 % to gravity 0.60, 2.1 to 2.9 % at 0.69 to 0.81, and 7.5 % where it flags `may_condense`; no well measurement. [Contract](specs/static-gas-column.md).
- **`wellkit.quality`** flags impossible, inconsistent, duplicated, stale and unit-slipped values and outliers, reports stops and level shifts as events, and `fit_line` adds robust straight lines. It changes no value and is not a validator of well tests. [How to use it](docs/python-api/quality.md).
- **`wellkit.pump_choice`**: `check_pumps` states, for your own list of progressing cavity pumps, the speed each needs, its margins, the limits it breaks and what is unknown. It does not rank, recommend or forecast. [How to use it](docs/python-api/pump_choice.md).
- **`wellkit.relative_permeability`**: `corey` and `let` build water and oil curves for `waterflood.linear_waterflood`, and `fit_curve` fits either to measured rows with approximate 95 % intervals, refusing too few or uninformative rows. [How to use it](docs/python-api/relative_permeability.md).
- **`production.forecast_monthly_with_activity`** mixes the recommended forecast with the recent producing rate times the expected share of producing months, and fades that share for stopped wells; `tune_activity_weight` learns the mix from your own past forecasts, which `back_forecast_activity` builds without reading later months. The default forecast does not change: on public data the two tie. [Contract](specs/monthly-activity-forecast.md).
- **`wellkit.forecast_range`**: `monthly_forecast_ranges` gives the 80 % range of the oil each well will produce over the next months, and of their total, from how past forecasts of your wells missed. It does not change the forecast, was tested on public Texas and Brazil data, and does not cover a stop of many wells at once. [How to use it](docs/python-api/forecast_range.md).
- **`wellkit.finite_aquifer`** gives cumulative water influx from a sealed radial aquifer by Fetkovich and Carter-Tracy, with errors measured against the exact solution; both are poor in the first one or two intervals, and Fetkovich is also poor for intervals longer than the aquifer's outer time, which it reports as `long_interval`. [How to use it](docs/python-api/finite_aquifer.md).
- **`fluids.oil` has five new options:** the McCain-Hill volume factor and density (`volume_factor_correlation="mccain_hill_1995"`), the Kartoatmodjo-Schmidt viscosity with gas (`live_viscosity_correlation`), tuning to a measured bubblepoint pressure and volume factor, and the Bergman (2004) viscosity above the bubblepoint (`above_bubblepoint_viscosity_correlation`, 16.5 to 22.3 degAPI). It gives no viscosity, with the reason, where the correlation would leave the physical range, and refuses a measured volume factor that makes it fall with pressure. No default changed. [Sources and errors](specs/pvt-oil-density.md).

A refusal of `wellkit.call` for missing input now lists every missing name with its type and unit in
`error.context.missing`, and every numeric field of every operation states its unit or says
that it is not stated.

<a id="fixed-fits-near-a-limit"></a>
### Fixed

Bounded fits missed an optimum lying between a search limit and the nearest point they sampled.
Fits whose answer is away from the limits keep their numbers; `FreeB` can change in the ninth digit.

- **`decline.fit_monthly` with `Exponential` and `Hyperbolic`** refused with `upper_boundary` a decline up to
  about 0.2 % below `max_decline_per_day`, and `production.compare_monthly_or_persistence` then returned
  `PersistenceOnly`. Both now give the fit. `upper_boundary` again means a decline at the limit or above it;
  `Exponential` still gives it just below a limit steeper than about 0.8 per day, where rounding hides the difference.
- **`decline.fit_monthly` with `FreeB`** returned slightly wrong parameters near a bound of D or b. With true
  D = 0.00995 and b = 0.5 under a bound of 0.01 it gave 0.00992 and 0.4975.
- **`decline.fit_monthly` for production that does not decline** could return a decline near 1e-18 per day
  with `at_zero_boundary=False`. It now returns zero with the flag, also with `WeightedExponential`.
- **`reservoir.fit`** returned the bound, with `active_bounds`, for a storage or productivity close to it: up to
  2 % away on rates with `FitStorage` and bounds a factor of 100 apart, less for the other fits.
- **`reservoir.fit` of rates with `FitProductivityAndStorage`** and bounds of equal ratio for J and S could stop at
  the J/S where two corners of the bounds meet, up to 0.5 % away in S, reported as `interior`.

<a id="090"></a>
## [0.9.0] - 2026-12-25

`fluids.oil` answers more oils, and daily volumes can be summed into the monthly history that the
forecasts read. No name is removed, and results for inputs that 0.8.0 accepted are unchanged.

### Upgrading from 0.8.0

- **`fluids.oil` answers inputs that it used to refuse:** gas gravity above 0.95 and up to 1.7, tank
  gravity from 45 to 57 °API and Rsb above 1425 and up to 2200 scf/STB. If you relied on
  `invalid_domain` to screen your fluids, screen them yourself. Refusals outside the new limits name
  those limits.
- **A new diagnostic code, `extrapolated_bubblepoint`,** can appear in `diagnostics`, alone or with
  `viscous_oil_may_read_low`. A tank gravity from 45 to 57 °API alone does not raise it.
- **`OilState` has a new field, `bubblepoint_model`.** Records saved by 0.8.0 load. An `OilState`
  saved by 0.9.0 does not load in 0.8.0.
- **In `wellkit.call` the contract of `fluids.oil` is 3.** Accept that number if you check it.
- The deprecated `fluids` names of 0.6.0, such as `oil_equilibrium` and `temperature_rankine`, still
  work and still warn.

### Added and changed

- **`fluids.oil` answers more oils:** gas gravity to 1.7 (was 0.95), tank gravity to 57 °API (was under 45) and Rsb to 2200 scf/STB (was 1425). Outside those former limits Bo comes from Al-Marhoun (1992); the new option `volume_factor_correlation` names the equation. `oil_bubblepoint` keeps its former limits; use `oil` outside them. Oils under 16.5 °API are still refused. **The new bubblepoints can be far off:** about 20 % with gas above 0.95. [Measured errors](specs/pvt-oil-checked-state.md#measured-error).
- **New and stable: `production.monthly_volumes_from_daily`**, with the records `MonthlyTotal` and `MonthlyTotals`, sums daily volumes by calendar month, in Python and `wellkit.call`, and gives the forecast only the months in which every day is known. It never estimates a missing day; `absent_day="closed"` declares that an absent day was a closed well. [How to use it](docs/python-api/production.md#daily-volumes-to-months).

<a id="080"></a>
## [0.8.0] - 2026-12-25

Everything Wellkit exports is now stable. The default monthly forecast with fallback changes, and
experimental names are removed or move to `wellkit-preview`, which is not published. Upgrading from
0.7.0? Read the breaking changes first.

### Breaking changes since 0.7.0

Read this first. Stable calculations give the numbers of 0.7.0. What changes is the default of the
monthly forecast with fallback, which was experimental in 0.7.0, and the list below. A removed or
moved name, option or saved record is refused with a message that says what to use.

#### The monthly forecast with fallback

`production.forecast_monthly_with_fallback` now takes `method`, and its default, `"recommended"`, is
`"blended_decline"`. [What was measured, and its limits](docs/production-methods.md#which-monthly-forecast-to-use).

**Coming from 0.7.0, "the former numbers" below are those of `starting_rate_range="lease_scaled"`.**
Its default, `"auto"`, is not in 0.8.0:

> **`"recommended"` is now `"blended_decline"`, so default forecasts change.** Pass `method="lease_scaled"`
> to keep the former numbers, to the last bit on the same platform, NumPy and SciPy. Another build of them can stop
> a curve fit at a slightly different point: in our tests volumes then differed by up to 0.023 %.
> **If you calibrated `volume_prediction_interval` with the former default, that calibration does not
> describe the new forecasts.** Do one of two things. Keep `method="lease_scaled"` in the forecast and keep
> your calibration. Or rebuild it: for each past cut-off, run `method="blended_decline"` with only the reports
> available then, for the same number of months, and replace `forecast_bbl`. `observed_bbl` stays.
> `scale_bbl` stays unless you took it from the forecast. Never mix methods in one calibration.
> `result.method` says which one made each forecast, and saving it with the calibration avoids this next time.
> Wellkit cannot detect the mix.

- **`starting_rate_range` is removed.** If you wrote `starting_rate_range="lease_scaled"`, write
  `method="lease_scaled"`: the calculation is the same. If you used the default of 0.7.0, `"auto"`,
  or `"fixed"`, **0.8.0 cannot reproduce those numbers**. `method="lease_scaled"` is the closest. On 30
  synthetic histories, its six-month totals differed from those of `"auto"` by up to 32 %. If you need
  the old numbers, stay on `wellkit==0.7.0`. A calibration made with those
  numbers has to be rebuilt.
- Members of its result that are gone:

  | 0.7.0 | Write instead |
  | --- | --- |
  | `detail` | `curve_parameters`, `parameters_at_bound` and `diagnostics` |
  | `fitted` | `source == "fit"` |
  | `notice` | `source` and `diagnostics` |
  | `starting_rate_range` | `method` |
  | `kept_fixed_fit_reason` | `"kept_fixed_fit" in diagnostics` |

- Results of this function pickled with 0.7.0 raise `unsupported_serialization`. Run the forecast again.

#### Removed names and options

Most were experimental. The result fields in the last row belonged to stable records and go without
the usual deprecation notice: only the removed options filled them.

| Removed | Write instead |
| --- | --- |
| `production.forecast_monthly_modular`, `ModularMonthlyForecast`, `MonthlyTHM`, `MonthlyExponential`, `MonthlyObjective`, `MonthlyWindow`, `MonthlyFitDiagnostics` and `THMRecipeP` | `production.forecast_monthly_with_fallback`. You lose your own bounds, loss, window and zero policy, and fits that skip missing months |
| `production.forecast_monthly_assumed_decline` and `AssumedDeclineForecast` | `production.forecast_monthly_with_fallback`, which applies the rule with its former defaults when the fit is refused. You lose your own first-year loss, `b` and base months |
| `decline.SmoothTHM` | `decline.SegmentedTHM`. You lose the Gompertz transition |
| `method="ransac"` and `decline.RansacControls` | `method="soft_l1"` with a declared `b` |
| `method="soft_l1"` with `b_bounds` | A declared `b`, or `method="ordinary"` with `b_bounds` |
| `b_grid` | `b_bounds` with `RateTimeOptions(method="ordinary")` |
| `decline.fit_cumulative_time(b=None)` | A declared `b`, or `fit_interval_rate` or `fit_rate_time` on rates |
| `start_rule="latest_peak"` | `start`, the first month to fit. The same month gives the same fit |
| `statistical_decline.fit_monthly`, `forecast_paths`, `FitOptions`, `Fit`, `Curve`, `Prior`, `PathForecast`, `PathMonth`, `VolumeSummary` and `objective(prior=...)` | `production.volume_prediction_interval` for a range of error. `statistical_decline.objective` without a prior does not change |
| The module `statistical_batch`: `forecast_batch`, `WellInput`, `WellResult`, `BatchResult`, `Group`, `GroupMonth`, `GroupResult` and `MedianPrior` | Loop over your wells with `production.forecast_monthly_with_fallback` and `production.volume_prediction_interval`. There is no group prior |
| `reservoir.HorizontalIsotropic`, `HorizontalAnisotropic` and `HorizontalPartial` | `reservoir.HorizontalWell`, which gives the same J. Give `permeability_x_m2`, `permeability_y_m2` and `permeability_z_m2`, equal where you had one permeability, and the midpoint of the well: `well_x_m`, `well_y_m` and `well_z_m`, half of each side for a centred well. The codes `unsupported_penetration`, `case1_domain` and `skin_range` and the `Productivity.terms` keys `anisotropy_ratio`, `scaled_aspect` and `full_penetration_resistance` are gone; `total_resistance` less `restricted_entry_skin` is the resistance of the whole-length well |
| `ExperimentalWarning`. Nothing in Wellkit is experimental any more | Delete the filter or import that names it |
| Fields `proposed_start` and `b_grid` of `MonthlyRateFit`, `b_grid` of `ArpsRateCandidate`, `tied` of `TransformedRateTrial`, `free_b` of `CumulativeTimeFit`, `consensus_indices`, `trials_attempted` and `hypotheses_solved` of `RateTimeResidualFit` and `WindowedRateTimeFit`, `ransac` of `RateTimeOptions`, and the `proposed_start` key of the monthly rate fit error | Nothing: they were empty unless a removed option was used. A saved file where they are empty loads; one where they are not is refused with `removed_api` |

#### Moved to `wellkit-preview`, which is not published

Install it from a checkout of the repository (`pip install . ./preview`), or stay on `wellkit==0.7.0`.
Their numbers do not change.

| 0.7.0 | Now |
| --- | --- |
| `decline.fit_monthly_rate_duong`, `DuongRateCandidate`, `DuongRateOptions` and `DuongRateFit` | `wellkit_preview.decline` |
| `sweep.Anisotropic` | `wellkit_preview.sweep` |
| `production_clock.interpolate_monthly_history`, `HistoryInterpolation`, `InterpolatedHistoryRow` and `HistoryEstimate` | `wellkit_preview.production_clock` |

#### Other changes that can affect working code

- `SegmentedTHM` refuses a terminal that would start before its last segment, at `(e + 1) * telf_days`.
  0.7.0 moved a timed one to `7 * telf_days`, and started an exponential one with a decline below the one
  declared. Declare a later age or a lower decline.
- In `wellkit.call` the contract of `decline.compare_monthly_rate_curves`, `eur_sensitivity`,
  `fit_cumulative_time`, `fit_interval_rate`, `fit_monthly_rate_window`, `fit_rate_time` and `fluids.oil`
  is now 2. Accept that number if you check it. The result of `fluids.oil` gains `diagnostics`; the others lose the fields above.
- `wellkit.call` answers `invalid_options` instead of `experimental_operation` when
  `decline.fit_interval_rate` receives transformed rates with `"soft_l1"`.
- `wellkit.call` refuses a removed option, such as `ransac`, sent inside a plain-value envelope. 0.7.0 ran it without saying so.
- The former `fluids` names of 0.6.0, such as `oil_equilibrium` and `temperature_rankine`, still work and still warn.

### Added and changed

- **New recommended monthly forecast: `method="blended_decline"`** of `production.forecast_monthly_with_fallback`, the mean of the fitted decline curve and the recent rate, which declines as similar leases did. It passed a sealed test at 6, 12 and 24 months; it still forecasts too little in total. New sources `blend` and `declining_rate`, and new codes `recent_level_used`, `short_history` and `recent_start_assumed`. `beyond_tested_horizon` appears beyond 24 months with it. Its contract in `wellkit.call` is 2. [What was measured](docs/production-methods.md#which-monthly-forecast-to-use).

- Saved records can gain fields: a file written before a field existed still loads when the record declares what older files mean. Every other missing field, and a field from a newer version, is refused by name. `fluids.OilState` is the first with such a field.
- Records holding NumPy integers, floats or booleans now save as plain JSON values, and load equal to the original.
- **Stable operations accept NumPy integers, floats and booleans**, `float32` included, and one-dimensional arrays where a list is expected. The answer is that of the plain number of equal value, and results hold plain Python numbers, with two exceptions: an array given in a record field that takes one number stays as given, and `series.group_observations` returns an observation value that is not a NumPy number, such as an array, as it was given. Text, `Decimal`, a boolean given as a number, an array where one number is expected and a masked array are not converted: in a masked array pass `None` for a missing value, or fill it.
- **New option `as_of`** in `fit_monthly_rate_window`, `fit_interval_rate`, `compare_monthly_rate_curves`, `compare_monthly_ratio_fits` and `prepare_interval_history`: the last release date to use, for [reports loaded in bulk](docs/python-api/production-clock.md#reports-loaded-in-bulk). Without it nothing changes.
- Refusals name the row and the value, and the path in saved JSON. A fit with too few observations says how many were excluded and why. Some messages that were only a code now continue after it. Codes, fields and what is refused do not change.
- `multiphase.forecast_oil` and `ratio_fit.project_monthly_ratios` accept the result of `production.forecast_monthly_with_fallback`.
- Refusals about one month of a history now name the month. Codes and what is refused do not change.
- **Now stable, in Python and `wellkit.call`:** `wellkit.diluent` with every function and record, `wellkit.pcp` with all but `operating_check` and its records, `diagnostics.chan_diagnostic`, `hall_plot` and `hall_slope`, with their input and result records, `wellkit.well` with every function and record, `wellkit.tubing` with all but `gas_tubing_pressure` and its records, `multiphase.PowerRatio`, `waterflood.linear_waterflood` with its records, and `production_clock.ForecastClock` with `MonthlyAvailability` and `Interruption`. The modules `multiphase`, `ratio_fit` and `waterflood` are now stable as a whole. The continuous oil and gas forecasts now accept a clock and a `PowerRatio` as stable input, without a warning. No result of a stable function changes. `ForecastClock` keeps `monthly` and `interruptions` as tuples.
- **New and stable: `reservoir.HorizontalWell`**, a horizontal well anywhere in a sealed box with three permeabilities, by the method of Babu and Odeh. `reservoir.productivity`, `forecast` and `fit` accept it, also through `wellkit.call`; their results for the other wells do not change. J assumes equal inflow along the well and the pressure of its midpoint, and [a well at one pressure delivers more](specs/pvt-horizontal-well.md#a-real-well).
- **`wellkit.reservoir` is now stable, with every function and record.** `reservoir.FracturedRectangle`, a fracture of finite conductivity across the whole of a sealed rectangle, no longer warns in `productivity`, `forecast` and `fit`, and `wellkit.call` and JSON accept it. Its numbers do not change, nor those of any other well. A well exactly on the limit of conductivity or aspect ratio is now accepted whatever the rounding of its inputs; before, half of the fits of such a well failed with `conductivity_domain`. J is within 0.9 % of the published optimum of Valkó and Economides in a square for proppant numbers 10 to 100. At constant bottomhole pressure the forecast declines 0.5 % to 22 % faster than the true late decline. A fracture that ends inside the rectangle [is not covered](specs/pvt-fractured-rectangle-pss.md#public-contract).
- **The continuous oil and gas forecasts of `multiphase` accept a `decline.SegmentedTHM` curve as stable input**, with or without a terminal, also through `wellkit.call`. They no longer warn, and no number changes. `PrimaryCurve` still needs the `anchor` date of its day 0.
- **Now stable in `wellkit.decline`:** `SegmentedTHM` with its two terminals, the rate, cumulative and volume of `Duong`, `SEPD` and `PLE` at an age, and `"soft_l1"` with a declared `b` in `eur_sensitivity` and on transformed monthly rates, also through `wellkit.call`. No result of a stable function changes.
- **`production.forecast_monthly_with_fallback` is now stable, in Python and `wellkit.call`.** The stable methods are `"recommended"` and `"lease_scaled"`. A named method keeps its calculation. `"recommended"` may move to a better method in a minor version, with an entry here. `"lease_scaled"` bounds the starting rate by the well's own highest rate; it gives the numbers that 0.7.0 gave with `starting_rate_range="lease_scaled"`.
  - The result says which method it used, the last report and its age, the curve's parameters and which of them rest on a limit. `diagnostics` marks a last report of zero, a low last month, an old last report, more months ahead than were tested, and a lease-scaled fit that failed. [The codes](docs/python-api/production.md#monthly-forecast-with-fallback) report, they do not act.
  - The result can be saved as JSON.
  - With `"lease_scaled"`, on 26,855 Texas oil leases that no study had used, at six months, the median error fell from 36.4 % to 31.8 %. The forecast is still 8 % low in total. Under 1 bbl/d the median error was 74.9 %. Beyond six months the evidence is exploratory, there is none for gas, and no range of error is offered. Read [where it is weak](docs/production-methods.md#which-monthly-forecast-to-use).
- New: `waterflood.linear_waterflood` gives the front, breakthrough, recovery and water cut of a linear waterflood from the relative permeability curves you give, with a range from the errors you declare. The recovery is an estimate only when the front is stable by both Hagoort's and the end-point criterion, which published work disputes. Otherwise, as with heavy oil, the result marks it as an upper bound: in eleven published core floods the theory put breakthrough 5 % to 75 % too late. It includes no layers, gravity or well pattern.
- New: `wellkit.pcp` gives the displacement of a progressing cavity pump, its volumetric efficiency at surface and intake conditions, rate and slip inside your own bench curve, the hydraulic torque of a differential pressure, in field units. The check of readings is `operating_check`, in `wellkit-preview`.
  - `curve_rate` refuses anything outside the tested speeds, pressures and viscosities. Between readings of one measured pump it missed by up to 6.2 %.
  - `pump_load` gives hydraulic torque only, in `hydraulic_torque_not_shaft_lbf_ft`. It is not shaft torque: do not size rods, drive or motor with it alone.
- New: `wellkit.diluent` gives the gravity and dead viscosity of crude mixed with diluent, the diluent that reaches a target, and the net crude of a well that receives diluent, with its error from the errors you declare. You name the mixing rule and see the others. A missing diluent volume is refused, never taken as zero. Every function is stable.
  - The viscosity rules are `"refutas"` and `"shu"`. Against measured blends with condensate the median error is 9 and 12 %, and the largest 20 and 44 %. No blend with naphtha was found. Of six calculated rows printed for `"shu"`, heptane does not agree and naphtha only within the rounding of the bitumen density.
- Results now say when to doubt them. `well.Inflow.diagnostics` reports one test, no declared uncertainty tests that disagree beyond the declared errors, or a water cut above 97 % on Vogel's curve. `diagnostics.HallSlope.diagnostics` reports a period injecting at a pressure not above the reservoir pressure. No number changes.
- `diagnostics.hall_plot` now refuses a history with no usable period, with `insufficient_points` and the count of periods by reason, instead of returning an empty plot.
- New: `wellkit.tubing` integrates the pressure of liquid along the production tubing, with or without rods, and finds every rate where the inflow of a well, with or without a pump, balances an outflow curve, calculated or your own. It says which are stable and gives a range from the errors you declare. The pressure with free gas is in `wellkit-preview`.
  - `gas_tubing_pressure` answers only where its correlation was compared with measurements: liquid up to 6.557 cP, tubing of 1 to 11.7 in, liquid up to 14.3 ft/s and gas up to 98 ft/s. The rest is refused with `outside_gas_evidence`. In common tubing one measured well supports it, and the result says so with `tubing_size_rests_on_one_well`. `slow_liquid_under_fast_gas` and `large_acceleration` name where the error was largest.
  - A pump enters `operating_points` as its rate in stock-tank barrels against added pressure, taken as given. `pump_curve_not_corrected` says so on every answer with a pump: compare `node_pressure_psia` with the intake pressure you converted the curve at.
- New: `wellkit.well` estimates the pressure of a pumping well from casing pressure, the annular gas you declare and fluid levels, and calibrates the inflow of an oil well from dated tests, in field units. The gas column is the integrated weight of a real gas, no longer the field rule casing pressure times depth over 30,000.
  - Gas that weighs more than 0.010 psi/ft is refused, because its error was too large. That is about 320 psig at 80 °F for gravity 0.8. Lean gas is accepted up to about 10,100 psia: gravity up to 0.62, at most 0.02 of CO2, H2S and nitrogen, declared, and no temperature below 65 °F. `diagnostics` says when the gas may condense.
  - The specification says [how wrong the pressure can still be](specs/well-inflow.md#how-wrong-can-the-pressure-still-be).
- New: `diagnostics.chan_diagnostic` returns the water-oil ratio and its time derivative against calendar or productive time, and `diagnostics.hall_plot` and `hall_slope` return Hall's pressure integral against cumulative injection, its derivative and the slope over a window you choose. They return numbers, not the cause of water production or of an injectivity change.
- New in `wellkit-preview`: `connectivity.fit_connectivity` estimates from injection and production history which injectors support which producers, with the producer-based capacitance-resistance model. It gives nominal 95 % limits, no value when the data do not support one, an estimate marked `slow_response` without limits when the response is slow against the sampling, and compares its prediction of held-out months with repeating the last rate and with sharing by distance.
- New: `reservoir.oil_material_balance` estimates the oil originally in place and the share of each drive from cumulative volumes, average pressures and fluid properties, with a gas cap and water influx given or fitted. It returns the straight line of Havlena and Odeh, its 95 % limits from the errors you declare, and its fit statistics. It does not judge the line: an aquifer or gas cap you did not declare makes the oil too high, and can leave the true value outside those limits with R² above 0.99.
- New: `reservoir.gas_material_balance` estimates the gas in place of a volumetric reservoir from p/z and cumulative production, with 95 % limits from the errors you declare and the fit statistics of the line. `diagnostics` says on every result what the points cannot settle: water influx, abnormal pressure, and shut-ins too short.
- New in `wellkit-preview`: `fluids.heavy_oil` gives bubblepoint, solution gas, volume factor, density and viscosity of oils from 6 to 22.3 °API with a set of correlations you name, only inside its data. Correlated viscosity can be wrong by a factor of about five, and you can pass a measured dead-oil viscosity.
- **`fluids.oil` takes your dead-oil viscosity, and says when a viscous oil may read low.** The new option `dead_oil_viscosity_cp` takes a value at the fluid's temperature, also above 176 °F. No number changes without it. Every `OilState` gains `diagnostics`: `viscous_oil_may_read_low` marks a dead oil above 20 cP, yours or computed. With a measured one, the viscosity with gas was low on all 24 samples compared, by 32 % on average. Calls without the new option can carry it too. The contract of `fluids.oil` in `wellkit.call` is now 2. Files saved by 0.7.0 load with `diagnostics` as `None`.
- New: `fluids.oil_dead_viscosity` gives dead-oil viscosity from Beggs–Robinson, for 70–295 °F and 16–58 °API. It is a rough estimate: 46 % off on average on 138 samples.
- New: `fluids.sour_gas` gives Z, volume factor, density and compressibility of a gas with CO₂, H₂S or N₂ from its gravity, with the Wichert and Aziz adjustment and only inside its measurements. Z was 1.3 % off on average on 805 points. [The documentation](docs/python-api/fluids.md#sour_gas) reports a set of measurements that disagrees by 5.9 %, and a disputed sign in the published equation.

<a id="070"></a>
## [0.7.0] - 2026-12-23

Far more of Wellkit is now stable: fluid properties, reservoir wells and aquifers, maps,
patterns and streamlines, monthly and interval rate fits with free b, phase ratios and
multiphase forecasts. `wellkit.call` grows from 47 operations to 110, all at contract 1.
No name that was stable in 0.6.0 is removed or made experimental.
`multiphase`, `ratio_fit`, `production_clock`, `statistical_decline` and `statistical_batch` are new
modules since 0.6.0.

**Upgrading from 0.6.0?** If you only used `production`, `typewell`, `series` and `decline`
without a free b, keep your code. If you used `fluids`, `reservoir`, `spatial`, `sweep`,
`patterns` or `FreeB`, which were experimental in 0.6.0, read
[Moving from 0.6.0](#moving-from-060) first: names changed and some answers differ.
NumPy and SciPy are now required.

### Moving from 0.6.0

#### Everyone

- NumPy (1.26 or later, below 3) and SciPy (1.16 or later, below 2) are now required. Installing Wellkit without them, for example with `pip install --no-deps`, is unsupported: date-based PLE and SEPD volumes, which worked without them in 0.6.0, then fail with `ModuleNotFoundError`. Wellkit imports both only when a calculation needs them.
- Stable code from 0.6.0 needs no change. Saved JSON records from 0.6.0 still load, except the experimental `FreeBMonthlyFit`. Some results differ at floating-point precision: date-based PLE and SEPD volumes with a nonzero fractional-power term now use SciPy integration. At extreme parameters, far from field values, PLE and Duong now return numbers where 0.6.0 raised `integration_limit` or `numeric_range`, and Duong can return a nonzero volume where 0.6.0 underflowed to zero.
- Some messages changed without changing their code: `numeric_range` for date-based PLE and SEPD volumes, and `invalid_model` from `fit_rate_time` and `fit_late`, which now also reports `field`.

#### Check first: the same call can answer differently without an error

- A free-b fit can now return no model (`bound_limited`, `b_unidentified`), and b, D and q0 can differ. See [Fits with a free b](#fits-with-a-free-b).
- `gas_from_gravity` returns `viscosity_cp=None` outside the viscosity data, including M from 22.31 to 24 g/mol, which had a value before. `water` does the same above 30 MPa, and `oil` outside the data of its viscosity correlations.
- `gas_from_composition` can now return a state with `standard=None` and no volume factor, where 0.6.0 raised.
- `reservoir.fit` can return a slightly different S for a weakly identified rate fit.

#### Fits with a free b

- **`decline.FreeB` is now stable** in `fit_monthly` and in `production.forecast_monthly`, `compare_monthly` and `compare_monthly_or_persistence`, also through `wellkit.call` and as JSON. It follows the rule of the other free-b fits, so answers differ from 0.6.0: `FreeBMonthlyFit` replaces `profile_interval_b`, `profile_delta_bbl2`, `quality` and `context` with `free_b` (`FreeBEvidence`, the 95 % profile interval of b); fits are refused when that interval reaches a b bound, which is stricter for noisy or short histories; `ambiguous` is no longer raised; four months are enough instead of five. `fit.quality` has no replacement: a returned fit passed the rule.
- **A free-b fit that is not an ordinary answer now returns no model.** In `fit_rate_time` with `RateTimeFreeB` and `fit_late` with `LateFreeB`, `status` is `"bound_limited"` when b, the decline or the rate rests on a bound, and `"b_unidentified"` when the approximate 95 % profile interval of b (F test) reaches a b bound; `model` is None, and the new field `free_b` (`FreeBEvidence`) gives the candidate q0, D and b and the interval. These fits return `FreeBRateTimeFit` and `FreeBLateFit`. Before, they said `"converged"` with a model. An exponential or harmonic history fitted with b free between 0 and 1 is now `"bound_limited"`: declare b.
- `RateTimeFreeB` and `LateFreeB` are now stable, also through `wellkit.call` and as JSON, with `RefinementControls`. They finish the search with a least-squares descent, so b, D and q0 can differ from 0.6.0: the pattern search alone could stop short, by 0.2% in b on NIST Bennett5. Their rejections now carry a message and `field`.

#### Fluid properties

- `fluids` now reads in field units everywhere except Kestin viscosity and the composition functions. `gas_from_gravity` and `gas_volume_factor_from_z` take `temperature_f` and `standard_temperature_f` instead of °R, and their results report °F. The one exception is `pseudocritical_temperature_r`, in °R: `temperature_reduced = (temperature_f + 459.67) / pseudocritical_temperature_r`. Numbers do not change: °F is converted as the decimal you wrote plus 459.67.
- Renamed `fluids` arguments and result fields. The old names still work for this version and emit a `DeprecationWarning`:

  | 0.6.0 | Now |
  | --- | --- |
  | `temperature_rankine`, `standard_temperature_rankine` (°R) | `temperature_f`, `standard_temperature_f` (°F) |
  | `pseudocritical_temperature_rankine` | `pseudocritical_temperature_r` (still °R) |
  | `PseudocriticalProperties.pressure_psia`, `.temperature_rankine` | `pseudocritical_pressure_psia`, `pseudocritical_temperature_r` (still °R) |
  | `gas_specific_gravity_air` | `gas_specific_gravity` |
  | `bubble_point_psia` | `bubblepoint_pressure_psia` |
  | `bg_rb_scf`, `bg_rcf_scf`, `bg_m3_m3` | `formation_volume_factor_rb_scf`, `_rcf_scf`, `_m3_m3` |
  | `bw_rb_stb`, `bw_model` | `formation_volume_factor_rb_stb`, `formation_volume_factor_model` |
  | `rsw_scf_stb` | `solution_gwr_scf_stb` |
  | `cg_per_psi`, `cg_per_kpa` | `compressibility_per_psi`, `compressibility_per_kpa` |
  | `above_pb_compressibility_per_psi` | `above_bubblepoint_compressibility_per_psi` |
  | `negative_log_bo_derivative_per_psi` | `negative_log_formation_volume_factor_derivative_per_psi` |
  | `reference_pressure_kpa`, `reference_temperature_k` | `standard_pressure_kpa`, `standard_temperature_k` |
  | `state.reference`, `state.reference_z_factor` | `state.standard`, `state.standard_z_factor` |
  | `density_g_cm3` | `density_lbm_ft3` (field units) |

  Result records renamed this way can no longer be built from the old names or by position (`FreeGasVolumeFactor(bg_rb_scf=...)` still works), and `dataclasses.asdict` shows the new names. Result records are built by the library and are keyword-only. They have no defaults, except the standard pressure and temperature of `FreeGasVolumeFactor`, so `WaterVolumetrics`, `WaterEquilibrium` and `WaterState` no longer fill in standard conditions or `viscosity_basis`. Rejections name the new field and, for temperatures, give the value and limit in °F.
- Below the bubblepoint, pass the result of `gas_from_gravity` or `gas_volume_factor_from_z` straight to `oil` or `water` as `gas_volume_factor`. `FreeGasVolumeFactor` is only needed for a Bg from elsewhere, and its standard conditions now default to 14.65 psia and 60 °F.
- `gas_from_gravity` now defaults to 14.65 psia, 60 °F, `standard_z_factor=1.0` and a dry-air molar mass of 28.9647 g/mol, all shown in the signature and reported in the result.
- `fluids.oil` and `oil_bubblepoint` are now stable, with `BlackOil` and `OilState`, also through `wellkit.call` and as JSON. Changes from 0.6.0:
  - **`oil_equilibrium` is now part of `oil`**, which takes its `above_bubblepoint_compressibility_per_psi`. The old name works for this version, emits a `DeprecationWarning` and returns an `OilState`; `OilEquilibrium` is gone.
  - `oil` accepts 100–325 °F and 130–7000 psia instead of 100–175 °F and 130–5000 psia.
  - **`oil_bubblepoint` now refuses a temperature above 258 °F**, the end of Standing's data, with `invalid_domain` on `temperature_f`; 0.6.0 returned a number up to 325 °F. Above 258 °F use `oil`, which gives `bubblepoint_pressure_psia` up to 325 °F and marks it in `outside_data_reasons`.
  - **`live_oil_viscosity_cp` is now `viscosity_cp`** (the old name still reads it, with a `DeprecationWarning`).
  - **Viscosities can be `None`**, with `viscosity_unavailable_reason`, outside the data of their correlation. New cases that 0.6.0 computed: Rs under 20 scf/STB, and above Pb a viscosity over 148 cP or a pressure under 140.65 psia.
  - Below Pb, `gas_volume_factor` is now optional: without it, or where it gives no positive compressibility, `compressibility_per_psi` is `None` with a reason. `oil` no longer raises `missing_gas_volume_factor`.
  - `OilState` adds `density_lbm_ft3`, the oil with its dissolved gas and without free gas (McCain 1991, eqs. 7–8, water of 62.368 lbm/ft³).
  - `OilState` adds `outside_data_reasons` (for example above Standing's 258 °F), `data_ranges` and the two reason fields; its `contract` is `pvt-oil-checked-state/v2`. Values that 0.6.0 returned are unchanged.
- `fluids.gas_from_composition` is now stable, with `PRComponent`, `PRInteraction`, `ComponentMolarMass`, `PRGasVolume` and `CompositionGasState`, also through `wellkit.call` and as JSON. Changes from 0.6.0:
  - **A cubic with three real roots is no longer refused outright.** The gas root is used when it has a lower Gibbs energy than the liquid-like root of the same composition, and `root_policy` says so. This is not a flash. Otherwise the code is `gas_root_not_stable`, which replaces `non_unique_root`.
  - **If only the standard conditions lack a gas root**, the reservoir state is returned: `standard`, `standard_z_factor` and `formation_volume_factor_m3_m3` are `None` and `standard_unavailable_reason` says why. 0.6.0 raised.
  - The density differs from 8 measured methane binaries by −6.3 % to +4.3 % (kij = 0). Read this before trusting it.
  - `missing_pair` names the pairs without a `kij`. Rejected component values name the component and field, for example `reservoir.CH4.critical_temperature_k`, instead of the component name alone; a non-positive pressure or temperature names `pressure_kpa` or `temperature_k` instead of `state`.
- `fluids.binary_gas_viscosity` is now stable, with `DiluteComponent`, `DiluteLimit`, `FirstDensity`, `DiluteViscosity` and `FirstDensityViscosity`, also through `wellkit.call` and as JSON. It takes the data of any pair; only CO2/N2 was checked. Changes from 0.6.0:
  - **`FirstDensity` takes `pure_co_volumes_m3_per_mol=(b11, b22)` and `cross_co_volume_m3_per_mol=b12`** instead of `co_volumes_m3_per_mol=(b11, b22, b12)`, whose order was easy to mistake.
  - The density limit is 670 mol/m3 instead of 300.
- `gas_from_gravity` computes Z, volume factor, density and compressibility over Sutton's gravity range and Kareem's reduced pressure and temperature. It no longer limits pressure, temperature, molar mass (20–24 g/mol) or density (0.01–0.30 g/cm³) for them. Outside the Lee viscosity data (molar mass 16.6–22.31 g/mol, 100–340 °F, 100–8000 psia) **`viscosity_cp` is `None`** and `viscosity_unavailable_reason` says why. `GravityGasState` also names the viscosity model and its ranges. **Gas with M from 22.31 to 24 g/mol, which had a viscosity before, now has none.**
- `water` now accepts pressure up to 10,000 psia and bubblepoint up to 5,000 psia, instead of 30 MPa (about 4351 psia) for both. Above 30 MPa, the end of the Kestin viscosity data, **`viscosity_cp` is `None`** and `viscosity_unavailable_reason` says why.
- `gas_pseudocritical_mccain` accepts gas gravity 0.57–1.68, Sutton's data range, instead of 0.6–1.6.
- `fluids.gas_volume_factor_from_z` and its result `GasFormationVolumeFactor` are now stable, also through `wellkit.call` and as JSON. Standard conditions now default to 14.65 psia and 60 °F. The result also carries `pressure_psia`, `temperature_f` and `z_factor`. `standard_z_factor` now defaults to 1.0, the usual convention and not a measured value. The result repeats it.
- `water_viscosity_kestin` now covers the whole range of its authors' tables. It
  accepts pressures from 0.1 MPa, or the vapour pressure of the solution if higher,
  instead of 1 MPa. With the new keyword `extrapolate_beyond_measurements=True` it
  reaches 35 MPa and 6 mol/kg; the measurements end at 30 MPa and 5.4 mol/kg, and
  the authors give no separate uncertainty beyond them. Without the keyword, 30–35 MPa
  and 5.4–6 mol/kg are now refused with `extrapolation_required` instead of
  `invalid_domain`. Inputs that 0.6.0 accepted give the same results.
- The experimental `water_viscosity_mccain` was removed. At 10,000 psia its published
  pressure factor (McCain 1991, eq. 65) exceeds the NIST pure-water factor by 63–69%.
  Use `water_viscosity_kestin` with `temperature_c = (temperature_f - 32) * 5 / 9`,
  `pressure_mpa = pressure_psia * 0.006894757293168` and
  `nacl_molality = 1000 * w / (58.44277 * (1 - w))`, where `w` is NaCl weight percent
  divided by 100. Use it for methane-free NaCl solutions. The replacement leaves
  pressures below about 14.5 psia or above 5076 psia and salinity above about 26 wt%
  uncovered, and needs `extrapolate_beyond_measurements=True` above about 4351 psia or 24 wt%.

#### Reservoir wells, forecasts and aquifers

- **Removed: `reservoir.schedule`**, `ScheduleUnits`, `PressureState` and `ScheduleEvaluation`. Call `reservoir.forecast(reservoir.ConstantProductivity(productivity_m3_per_pa_s=J), times_s, initial_pressure_pa=..., storage_m3_per_pa=S, bottomhole_pressure_pa=[reservoir.PressureInterval(start_s, stop_s, pressure_start_pa, pressure_stop_pa), ...])`. It is SI only: convert psia and other volume or time units first. `flow_mode="signed"` is `allow_injection=True`; a query side `"left"` is `at_steps="before"`. `PressureInterval` fields are renamed with units, the schedule starts at 0 s, and `reservoir_pressure`, `rate`, `cumulative` and `flowing_pressure` are `average_pressure_pa`, `rate_m3_per_s`, `cumulative_m3` and `bottomhole_pressure_pa`.
- Stabilize `reservoir.forecast`, `reservoir.forecast_tabulated` and `reservoir.fit`, with JSON operations and records. `forecast` and `fit` are stable with a `VerticalRectangle` or `ConstantProductivity` well, and `ConstantProductivity` is now stable in `productivity` too.
- `reservoir.forecast` states are now `ForecastState` records, which add `bottomhole_pressure_pa`, so `dataclasses.asdict` and `repr` show one more field.
- `reservoir.forecast_tabulated`: the seven numerical settings move to `options=TabulatedOptions(...)`. A failure raises `WellkitError` naming what to change instead of returning `states=None`; `status` and `converged` are gone. State `pressure_pa` is renamed `average_pressure_pa`, and the code `invalid_pressure_regime` is now `invalid_pressure`, both as in `forecast`. The solver now integrates once, so long or multi-time requests that ended in `evaluation_limit` with the default settings now succeed, with results within 4e-10 relative of the previous ones.
- `reservoir.fit` now accepts every well model, cumulative data with S alone, and bounds with J·t/S up to 1e6 instead of 100. Its sensitivity threshold only labels the result, so a weakly identified rate fit of S can return a slightly different S. Rejections carry field, value, unit and limit, and some codes are more specific.
- Stabilize `reservoir.radial_surface_rate`, `radial_rate`, `radial_mean_rate` and `aquifer_response` with `RadialScales`, `RadialRate`, `RadialSurfaceRate`, `RadialMeanRate`, `InfiniteAquifer`, `SealedAquifer`, `AquiferSample` and `AquiferResponse`, also through `wellkit.call` and as JSON. Numbers are unchanged. Changes from 0.6.0:
  - **Renamed:** `radial_rate(t_d)` is now `radial_rate(time_d)`, and `radial_mean_rate(start_t_d, stop_t_d)` is now `(start_time_d, stop_time_d)`. Result fields `t_d`, `q_d`, `start_t_d`, `stop_t_d` and `mean_q_d` are now `time_d`, `rate_d`, `start_time_d`, `stop_time_d` and `mean_rate_d`. `PhysicalRate` is now `RadialSurfaceRate` and `IntervalMean` is now `RadialMeanRate`.
  - **Renamed:** `RadialScales(flowing_pressure_pa=..., formation_volume_factor=...)` is now `bottomhole_pressure_pa` and `formation_volume_factor_m3_m3`; `SealedAquifer(atol=..., rtol=...)` is now `absolute_tolerance` and `relative_tolerance`.
  - Radial rejections now name the field, value, unit and limit. `outside_time_domain`, `positive_required`, `invalid_porosity`, `positive_drawdown_required` and `outside_linearized_drawdown` are now `invalid_domain`. A time outside the range of `radial_surface_rate` names `elapsed_s` and gives the limits in seconds.
- `VerticalDisk` and `VerticalRectangle` now reject a negative skin that widens the well (`well_radius_m * exp(-skin)`) past 0.1 of the drainage or equal-area radius, with code `skin_domain` and the lowest accepted skin. Such inputs were accepted before, with J far from that of a well that wide. `nonpositive_resistance` can no longer occur and is gone.
- **Renamed:** `FracturedSlabs(half_spacing_m=...)` is now `half_width_m`, and its code `invalid_half_spacing_m` is `invalid_half_width_m`, as in `FracturedRectangle`.
- On the experimental wells, `Productivity.terms["resistance"]` is now `terms["total_resistance"]` for the three horizontal wells. The codes `aspect_window` and `conductivity_window` are now `aspect_domain` and `conductivity_domain`, and `scaled_aspect_domain`, `scaled_length_domain` and `scaled_radius_domain` drop `scaled_`.
- Every well geometry rejection now has a message and `field`, with value, unit and limit in `context` where there is one. Apart from the skin limit above, `VerticalRectangle` codes are unchanged.

#### Maps

- Stabilize `wellkit.spatial`, also through `wellkit.call` and as JSON. Changes from 0.6.0:
  - `IDW`, `ThinPlate` and `Kriging` require `max_neighbors`; `interpolate` rejects a method without it with `invalid_options`. Pass the sample count for the former IDW default, and 12 for the former thin-plate and kriging default.
  - `CoverageIntegral` adds `uncovered_area`, the polygon area over missing cells or outside the grid.
  - `ContourLine` is now a keyword-only record with `crs`, `coordinate_unit` and `value_unit`. `contours` requires those labels, rejects `NaN` (use `None`) and reports a wrong value count or a bad axis as `invalid_grid`, not `invalid_shape` or `invalid_axis`.
  - `coverage_integral` now rejects with `numeric_range` a polygon whose uncovered area is beyond the float range, which 0.6.0 accepted.
  - Omitting `max_neighbors` in a `wellkit.call` method is `invalid_options`.
  - Kriging rejections name `correlation_range`, `min_neighbors` or `max_neighbors`, the field at fault.
  - Rejections of results or inputs that touch at a point say what to do, and several messages report the offending item instead of the whole input. Numeric results are unchanged.

#### Patterns and streamlines

- `wellkit.patterns` and `wellkit.sweep` are stable, with `wellkit.call` operations and JSON records for `patterns.aggregate_monthly`, `allocate_monthly`, `assign_monthly`, `reconcile_monthly`, `planar_geometry`, `geodesic_geometry` and `sweep.trace`, `fronts`, `radial_travel_time`, `allocate`, `isolated_radial_partition`. Only `sweep.Anisotropic` stays experimental. Numbers are unchanged; code written for 0.6.0 needs the changes below.
- `sweep.trace` and `sweep.fronts` take the new `sweep.WellField(wells=, coordinate_space=, length_unit=, rate_unit=, rate_basis=)` and a required `permeability=`: `trace(well_field, permeability=..., controls=...)` and `fronts(well_field, times, permeability=..., thickness=, porosity=, time_unit=, controls=..., timing_controls=...)`. `trace_controls` is now `controls`.
- `sweep.allocate` accepts traced lines directly and takes `weighting=` by keyword. `sweep.seed_outcomes` is removed: pass `trace(...).physical_lines` to `allocate`. The parameter `terminations` is now `outcomes`.
- `patterns.select_pattern`, `union`, `intersect` and `filter_completions` are now `Selection.of_pattern`, `selection.union`, `selection.intersect` and `selection.restrict`.
- The first argument of `patterns.allocate_monthly` is now `volumes`.
- `patterns.geodesic_geometry` no longer needs `backend=`; it uses GeographicLib from the `geodesy` extra and says how to install it when missing.
- Errors from both modules name the field, the value and the limit, with units where they apply. Existing codes keep their meaning. New: `invalid_well_field` for a field that is not a `WellField`, `unrepresentable_result` for an exact share too long to write, and codes such as `invalid_record` or `invalid_selection` where a non-iterable argument had none.

#### Error codes and warnings

- Standardize rejection codes in `fluids`, `spatial` and `reservoir.aquifer_response`
  on lowercase snake case, and report the rejected field, value, units and applicable
  limits. All of these codes belonged in 0.6.0 to experimental functions. This change leaves the codes of already stable functions as they were. Update handlers
  as follows:
  - Uppercase codes are now the same name in lowercase (`CRS_MISMATCH` is now
    `crs_mismatch`), except the ones below.
  - `OUTSIDE_DOMAIN` is now `invalid_domain`.
  - `NON_FINITE_INPUT` is now `invalid_number`.
  - `NON_FINITE_RESULT`, `NONFINITE_RESULT`, `UNREPRESENTABLE_RESULT`,
    `UNREPRESENTABLE_AREA` and `OUTPUT_AREA_RANGE` are now `numeric_range`.
  - `INCOMPATIBLE_STANDARD_BASE` is now `standard_condition_mismatch`, and
    `NON_POSITIVE_COMPRESSIBILITY` is now `nonpositive_compressibility`.
  - `fraction_sum` is now `sum_not_one`, and `viscosity_range` is now `numeric_range`.
  - `density_outside_domain`, `radius_window`, `time_window` and, in
    `aquifer_response`, `outside_time_domain` are now `invalid_domain`.
  - The `binary_gas_viscosity` codes `invalid_temperature`, `invalid_viscosity`,
    `invalid_interaction_viscosity`, `invalid_cross_section_ratio`,
    `invalid_molar_mass`, `invalid_fraction`, `invalid_molar_density`,
    `invalid_co_volumes` and `invalid_contact_diameters` are now `invalid_number`,
    `invalid_domain` or, for a wrong number of values, `invalid_shape`.
  - In `aquifer_response`, `invalid_time`, `invalid_tolerance` and
    `invalid_radius_ratio` for a value that is not a finite number are now
    `invalid_number`.
  - In `spatial`, a coordinate, value, level or numeric parameter that is not a
    finite number, including a boolean, is now `invalid_number`. An object that is
    not a `Grid` is now `invalid_grid` in every operation.
- Add offending values and bounds to domain errors on the promoted operations, with lowercase error codes.
- Move `ExperimentalWarning` from module import to first access to an experimental export in each experimental module. The new fractional-age methods on `PLE`, `SEPD` and `Duong` warn on first call. The stability policy now qualifies individual functions, methods and options with their public types.

### What you can do now: stable

These names follow the [stability policy](docs/stability.md): at least one minor release of
deprecation notice before an incompatible change.

#### Fit decline curves

- New since 0.6.0 and stable: `decline.fit_monthly_rate_window` (monthly rate fits, on rates or on transformed rates, with `MonthlyRateFit`) and `decline.fit_interval_rate` (periods of any length, with `IntervalRateFit`), also through `wellkit.call` and as JSON. `start_rule="latest_peak"`, `b_grid`, transformed `"soft_l1"`, `"soft_l1"` with `b_bounds` and `decline.fit_monthly_rate_duong` stay experimental.
- Fit monthly rates on transformed rates with `fit_monthly_rate_window` and `TransformedRateOptions`. Selection from a declared b grid (`b_grid`) stays experimental.
- Fit periods of any length: `production_clock.prepare_interval_history` prepares declared reporting periods and `decline.fit_interval_rate` fits them at their midpoints, with uniform weights or weights you pass.
- `decline.fit_rate_time` gains optional `start`, `stop`, `weights`, `b` and `b_bounds`, and takes `RateTimeOptions`; calls with `RateTimeFixedB` return what they did. Least squares with `method="ordinary"` is stable, and `"soft_l1"` with a declared `b`; `"ransac"`, and `"soft_l1"` with `b_bounds`, stay experimental.
- New since 0.6.0 and stable: `decline.fit_cumulative_time` with `CumulativeTimePoint` and `CumulativeTimeFit`, for a declared b. A free b (`b=None`) stays experimental: it warns, `wellkit.call` rejects it, and its interval of b is too narrow for cumulative data. Its result has no model on a bound or when b cannot be identified, with the candidate and the interval in `free_b`.
- Solve for an inverse rate-limited volume target with explicit historical volume, and compare EUR across explicit b scenarios at a common historical cutoff, with `decline.solve_target_eur` and `decline.eur_sensitivity`.
- `decline.compare_monthly_rate_curves` is now stable, also through `wellkit.call` and as JSON, and **returns errors without a ranking**. It fits with `fit_monthly_rate_window` and `fit_monthly_rate_duong`. `DuongRateCandidate`, `start_rule`, `b_grid` and the experimental soft-L1 options stay experimental.
- New since 0.6.0 and stable: `decline.ArpsProfile` with `ArpsSegment` and `ArpsDiagnostics`, a segmented Arps curve on fractional elapsed days with shut-ins, restarts, signed decline, an inverse from rate to day and a terminal decline; and `decline.ProductionCurve` with `Ramp` and `Plateau`. `decline.forecast` accepts both, also through `wellkit.call`, and the records can be stored as JSON.
- New since 0.6.0 and stable: the parameter constructors `PLE.from_loss_ratio`, `SEPD.from_power_coefficient` and `Duong.from_day_one`. Rejections of `PLE`, `SEPD` and `Duong` now name the field, the value and the limit.
- New since 0.6.0 and stable, with `wellkit.call` operations: `decline.convert_decline` (every convention, unit and `b` is a required argument), `decline.solve_target_eur`, `decline.eur_sensitivity` with `method="ordinary"` and `series.bourdet_derivative`.
- `decline.convert_decline` covers signed nominal, secant and tangent conversions across fixed periods with explicit units.
- Add an opt-in monthly decision audit to `wellkit.call("decline.fit_monthly", request)`.

#### Describe fluids

- All of `wellkit.fluids` is now stable: using it no longer emits an `ExperimentalWarning`.
- The new stable functions are listed in [Moving from 0.6.0](#fluid-properties), with what changed in each.
- `fluids.water`, `water_saturated_volumetrics_mccain`, `water_solution_gas_mccain`, `gas_from_gravity`, `gas_pseudocritical_mccain` and `gas_z_kareem` are now stable, with `WaterState`, `WaterEquilibrium`, `WaterVolumetrics`, `GravityGasState`, `PseudocriticalProperties` and `FreeGasVolumeFactor`, also through `wellkit.call` and as JSON.
- `WaterState` also names the viscosity correlation and its range: `viscosity_model` and the three `viscosity_*_range_*` fields.
- `fluids.water_viscosity_kestin` is stable and no longer emits `ExperimentalWarning`.
  Its results match 0.6.0. It is new in `wellkit.call`, which 0.6.0 did not offer
  for this function.

#### Forecast associated phases

- Stabilize `multiphase.water_cut`, `multiphase.forecast_oil` and `multiphase.forecast_gas` for monthly volumes. They can now be called through `wellkit.call` and their records can be stored as JSON. Use a list or tuple for `MonthlyRatios.values` in the JSON contract.
- Derive, fit and project effective monthly ratios independently of the primary forecast, with fit windows, dated exclusions and water cut from liquid volumes. Forecast calendar-month associated gas and water from oil, or condensate and water from gas, from explicit surface ratios with `wellkit.multiphase`.
- All of `wellkit.ratio_fit` is now stable: using it no longer emits an `ExperimentalWarning`. The module keeps its experimental tier for names added later.
- Stabilize `ratio_fit.derive_monthly_ratios` and its JSON contract. The resulting `RatioHistory.closing_primary_volume` exposes the exact closing balance as a fraction in STB for oil or scf for gas.
- Stabilize `ratio_fit.fit_monthly_ratio` and `project_monthly_ratios`, also through `wellkit.call` and as JSON. `RatioFit` adds `coordinate_unit` and `ratio_unit`. `fit_monthly_ratio` now refuses, with `invalid_history` or `invalid_gas_basis`, a hand-built history that `derive_monthly_ratios` could not return, such as one with skipped months or no gas basis. Projection returns the exported `ProjectedMonthlyRatios` for every kind, with `gas_basis`, `primary_volumes` and `primary_volume_unit`. Numbers are unchanged.
- `ratio_fit.compare_monthly_ratio_fits` is now stable, also through `wellkit.call` and as JSON, and **returns errors without a ranking**. It compares declared ratio fits by associated-volume error, conditional on actual primary volumes.
- Delivering fitted ratio schedules validates gas reporting conditions and realized primary volumes. Time-axis schedules remain portable across forecasts for the same months.
- Integrate instantaneous surface ratios over calendar months for oil- or gas-primary forecasts, with one availability factor and a continuous capacity cutoff, with `forecast_oil_continuous` and `forecast_gas_continuous`.

- Stabilize `multiphase.forecast_oil_continuous` and `forecast_gas_continuous` with `ConstantRatio`, `PrimaryCurve` and `ContinuousForecast`, also through `wellkit.call` and as JSON. They now accept `ArpsProfile`, `ProductionCurve` and, experimentally, THM curves (`PrimaryCurve(curve, unit, anchor=date)`). `PrimaryCurve` rejects a bad curve or unit when created; `PowerRatio`, `clock` and THM curves stay experimental and warn.
- A `missing_month` refusal states how many months are missing and which is the first, in `production.forecast_monthly_modular`, the `fit_failure_message` of `production.forecast_monthly_with_fallback`, `multiphase.forecast_oil`, `multiphase.forecast_gas`, `ratio_fit.derive_monthly_ratios` and `ratio_fit.project_monthly_ratios`.

#### Prepare histories and grids

- Stabilize `production_clock.prepare_monthly_history` with `MonthlyReport` and `MonthlyHistoryRow` (formerly `HistoryRow`), also through `wellkit.call` and as JSON. Rows now carry `restart`, `calendar_age_days`, `productive_age_days` and `exclusion`, and the new `as_of` argument reads later releases. Numbers are unchanged.
- Stabilize `production_clock.prepare_interval_history` and `series.log_time_grid`, with versioned JSON operations for both.
- Stabilize `statistical_decline.objective` with `Observation`, `Noise`, `Weights`, `Loss` and the new `PowerLoss`, also through `wellkit.call` and as JSON.

#### Model a reservoir, a map or a pattern

- Stabilize `reservoir.productivity` and its JSON contract for a centered `VerticalRectangle` with constant properties.
- Stabilize `VerticalDisk` and `FracturedSlabs` in `reservoir.productivity`, `forecast` and `fit`, also through `wellkit.call` and as JSON. Their J is unchanged. At constant bottomhole pressure the forecast declines faster than the true late decline: by up to 22% for the disk and for the slabs; the [disk](specs/pvt-vertical-pss.md#public-contract-verticaldisk) and [slab](specs/pvt-fractured-linear-pss.md#public-contract-fracturedslabs) contracts give the measured errors. `FracturedRectangle` and the horizontal wells still warn.
- New and stable: `reservoir.aquifer_influx`, the cumulative water influx in m³ from an infinite radial aquifer (`InfiniteRadialAquifer`) under a history of boundary pressures, also through `wellkit.call` and as JSON. Finite aquifers stay in `reservoir.forecast` with `ConstantProductivity`.
- New and stable: `spatial.kriging_variance` gives the ordinary kriging variance of a map, in squared value units, and `spatial.convex_hull` gives the polygon around the samples, to mask extrapolated cells with `mask_centers`. Both also through `wellkit.call`. `interpolate` and `Grid` do not change. The variance does not measure a wrong variogram, and a cell inside the hull is not necessarily good.
- Aquifer response, radial transient rates, `wellkit.spatial`, `wellkit.patterns` and `wellkit.sweep` are stable. Their changes are in [Moving from 0.6.0](#moving-from-060).

#### Store results and run jobs

- Library errors can be pickled, so a rejected job in a process pool returns its own
  error instead of breaking the pool.
- Include the `py.typed` marker for type checkers.
- The source distribution no longer includes the test files.

### Experimental

Experimental names may change in any minor release.

#### Monthly forecasts when a fit is not possible

Read the [measured limits](docs/production-methods.md#compare-forecasts) first: in one field
comparison the fallback policy forecast below reported production. That comparison was measured
before `"auto"` became the default.

- Add experimental `production.forecast_monthly_with_fallback` to try Recipe P and report whether the volumes came from a fit, an assumed decline, or the last rate.
- Add the experimental `production.forecast_monthly_assumed_decline` fallback for a rate that jumped recently and left too few months to fit.
- `forecast_monthly_with_fallback` follows wells over 10,000 bbl/d. Its `starting_rate_range` is `"auto"` by default, which uses the `"lease_scaled"` range if any reported month through `as_of` averages more than 10,000 bbl/d across its calendar days, and `"fixed"` (10 to 10,000 bbl/d) otherwise. The fixed range cannot start a curve above 10,000 bbl/d, so its forecast of those wells can be far too low or too high.
  - You can also pass `"lease_scaled"` for any history, such as a small oil lease, or `"fixed"`. The result names the range used, never `"auto"`.
  - A `volume_prediction_interval` calibration made with `"fixed"` forecasts does not describe the default for wells over 10,000 bbl/d. Pass `"fixed"` or rebuild the calibration.
- The guide to a second fit that skips missing months says what it did to the error: more fits, but no reliable gain. The evidence is exploratory.

#### Other decline curves and fits

- `decline.fit_monthly_rate_duong` fits anchored Duong rates and `DuongRateCandidate` compares them on reserved months.
- Fit windowed Arps rate-time histories with seeded RANSAC, or with soft-L1 and bounds on b.
- Fractional-age rate, cumulative and direct interval calculations for PLE, SEPD and Duong.
- The smooth THM curve with nominal decline diagnostics and direct interval integration.
- Segmented THM on fractional days and a modular calendar-month forecast with exponential and THM fitting, explicit objectives and windows, and opt-in persistence.
- Add optional initial exponents, annual secant constructors and terminal phases for segmented and smooth THM. Allow modular THM fits to skip missing months while retaining calendar midpoint distances.
- A free b (`b=None`) in `fit_cumulative_time` is experimental too.

#### Histories, ageing and ratios

- Monthly history with separate training and validation releases (stable, through `prepare_monthly_history`) has experimental measured clock diagnostics and bounded opt-in interpolation with provenance.
- As-of monthly exposure history and calendar or productive ageing for continuous multiphase forecasts, from monthly availability or dated interruptions.

#### Statistical decline

- Single-well statistical Arps fits with explicit release cutoffs, production clocks, generalized-normal log-rate noise, configurable priors and convergence diagnostics.
- Single-well oil production paths from those fits: monthly and cumulative volumes with seeded residuals, scheduled availability and petroleum P90/P50/P10 summaries.
- In-memory statistical decline batches with per-well coverage, optional group median priors, and monthly and cumulative volume distributions from summed paths.

### Only if you used unreleased development builds

None of this affects code written for 0.6.0.

- If you used these from the development branch: `fit_monthly_rate_transformed` is now `fit_monthly_rate_window` with `TransformedRateOptions`. `window_start`/`window_stop` are `start`/`stop`; `age_window_days` and `last_n` are gone, pass dates. `weights` are (date, weight) pairs; `half_life_months`, `base_weight` and, for intervals, `base_weight="active_days"` are gone, pass the weights. `primary`, `alternatives`, `decline.FitStart` and `decline.HistoricalRateFit` are gone: the public fits choose their starts and return `MonthlyRateFit`, `IntervalRateFit` or `DuongRateFit`. `decline.TransformedRateFit` and `decline.TransformedRateObservation` are gone too: a transformed fit returns `MonthlyRateFit`, with `HistoricalRateObservation` rows. `HistoricalRateFit.window_start`, `window_stop` and `objective_bbl_day2` are `MonthlyRateFit.start`, `stop` and `loss`; `IntervalRateFit.objective_bbl_day2` is `loss`. With a free b there is no model when it rests on a bound or cannot be identified.
- If you used the experimental `decline.fit_rate_time_window` from the development branch after 0.6.0, it is gone. Call `decline.fit_rate_time(points, options, origin=start, start=start, stop=stop, b=b)`, or with `b_bounds`. It returns `RateTimeResidualFit`: `active_bounds` `(("b", "lower"),)` is now `active_constraints` `("b_lower",)`, with `rate_` for `q0_bbl_day` and `decline_` for `decline_per_day`. Fixed-b numbers do not change; a free b can now find a better minimum, and returns no model in the cases above.
- `compare_monthly_rate_curves`, changes after 0.6.0 and before this release:
  - **Renamed arguments:** `holdout_start` is now `test_start`, `cutoff` is now `test_stop` and `window_start` is now `start`. New optional `test_weights` takes (month, weight) pairs. `weights` are now (month, weight) pairs instead of a mapping: pass `tuple(mapping.items())`.
  - **Removed arguments:** `include_refit` and `refit_weights`. To refit on the test months, call the fit with `cutoff=test_stop`: `decline.fit_monthly_rate_window(reports, history_start=history_start, cutoff=test_stop, options=candidate.options, b=candidate.b, b_bounds=candidate.b_bounds, b_grid=candidate.b_grid)` for an `ArpsRateCandidate`, and `fit_monthly_rate_duong` with the same `history_start`, `cutoff` and `options` for a `DuongRateCandidate`. `last_n`, `half_life_months` and `base_weight` are removed, as in the monthly rate fit: pass `start` and `weights`.
  - **Candidates:** `TransformedRateCandidate` is now `ArpsRateCandidate` with `TransformedRateOptions`. `primary` and `alternatives` are removed. A single candidate is accepted.
  - **Removed results:** `order_status`, `required_months`, `rank`, `tied`, `refit`, `refit_failure`, `lower_objective_labels`, `warnings` (`far_from_training_rates`), `training_weighted_rmse_bbl_day` and `training_weighted_mean_error_bbl_day`. The tie margin and the warning were Wellkit rules. To order curves: `sorted((o for o in result.outcomes if o.errors), key=lambda o: o.errors[0].rmse)`. To repeat the former ties, start a new rank when `rmse - leader > 0.01 * leader + 1e-4 * R`, where `R` is the RMS `observed_rate_bbl_day` over the months in `fit_months`. The fit error is `outcome.fit.rmse_bbl_day` (`weighted_rmse_bbl_day` for Duong).
  - **Renamed results:** `holdout_start` and `cutoff` are `test_start` and `test_stop`; `evaluation_months` is `test_rows`; `training_months` and `training_weights` are `fit_months` and `fit.observations` of each outcome; `history_rows` is new. `outcome.evaluation.rmse_bbl_day`, `mae_bbl_day` and `mean_error_bbl_day` are `outcome.errors[0].rmse`, `mae` and `mean_error`; `predicted_rates_bbl_day` is `outcome.predictions`, with `month` and `rate_bbl_day`. `RateCurveEvaluation` is removed and `RateCurveFailure` is `ComparisonFailure`.
  - **`outcome.fit`** is a `MonthlyRateFit` or a `DuongRateFit` instead of `HistoricalRateFit` or `TransformedRateFit`.
  - **A free-b fit that rests on a bound or cannot be identified is now a failed candidate** without errors, with `bound_limited` or `b_unidentified` in `failure.code`, as in the monthly rate fit.
  - **A transformed candidate with a declared b is no longer screened for a vanishing curve**: it gets errors, and the fit keeps its `diagnostics`.
  - **One or two test months now give errors.** Before, the errors were `None` below 3 months.
- `compare_monthly_ratio_fits`, changes after 0.6.0 and before this release:
  - **Renamed arguments:** `holdout_start` is now `test_start` and `cutoff` is now `test_stop`. New optional `test_weights` takes (month, weight) pairs.
  - **Removed:** `order_status`, `required_months` and, on each outcome, `rank`, `tied` and `evaluation`. The 1 % tie margin was a Wellkit rule without a source. To order candidates: `sorted((o for o in result.outcomes if o.errors), key=lambda o: o.errors[0].rmse)`. To repeat the former ties, walk that list and start a new rank when `rmse - leader > 0.01 * leader + 1e-4 * R`, where `leader` is the RMSE that began the group and `R` is the RMS `associated_volume` of the `history_rows` with `scored` true. The former order needed at least 3 test months and 2 candidates with errors.
  - **Renamed fields:** `holdout_start` and `cutoff` are `test_start` and `test_stop`; `training_months` and `evaluation_months` are `history_rows` and `test_rows`. The result adds `kind` and `test_weights`.
  - **Errors:** `outcome.evaluation.associated_volume_rmse` and `ratio_rmse` are now `outcome.errors[0].rmse` and `outcome.errors[1].rmse`, each a new `decline.ErrorMeasures` with `mae`, `mean_error`, `unit` and `definition`; `outcome.evaluation.predictions` is `outcome.predictions`. Outcomes add `fit_months` and `test_months`.
  - **One or two test months now give errors.** Before, RMSE was `None` below 3 months. A single candidate is now accepted.
  - **A failed prediction** lists every month it could not predict in `failure.months`. `RatioCurveFailure` is now `decline.ComparisonFailure`, with `months` instead of `month`; `RatioCurveEvaluation` is removed.
- Continuous forecasts, from the development branch: `InstantaneousConstant(kind, value)` is removed, use `ConstantRatio(kind, value)`; `minimum_primary_rate` is now `minimum_rate_bbl_day` for oil and `minimum_rate_scf_day` for gas.
- `RatioFit` renames its private `_closing_balance` to the public `closing_primary_volume`, also as a constructor argument.
- If you used the experimental Arps profiles from the development branch, after 0.6.0 and before this release:
  - `GeneralArpsProfile(...)` is now `ArpsProfile(...)`, with the same arguments.
  - `ArpsTransition(at_days, b, decline_per_day=d)` is now `ArpsSegment(at_days, b=b, decline_per_day=d)`.
  - `transitions=` is now `segments=`.
  - `ArpsParameter` and `parameter_descriptors()` were removed with no replacement. Names, units and limits are in the [Arps profile reference](docs/python-api/decline.md#arps-profiles-with-segments).
  - On `ProductionCurve`, a negative elapsed day is now `invalid_time` instead of `before_anchor`, which now only means a date before `anchor`.
- Rename the experimental multiphase result records to `PhaseForecast` and `PhaseForecastRow`.
- A bad `start` or report month in monthly history now raises `invalid_history` instead of `invalid_month` or a date error, also through the experimental functions that prepare that history (`statistical_decline.fit_monthly` (not `decline.fit_monthly`), `forecast_batch`, the monthly rate fits and `compare_monthly_ratio_fits`).
- Remove the experimental `production_clock.prepare_monthly_windows`, `PreparedHistory`, `HistoryWindow` and `PreparedHistoryRow`. Call `prepare_monthly_history(reports, start=start, cutoff=cutoff)` for the old `training.rows`, and `prepare_monthly_history(reports, start=cutoff, cutoff=validation_end, as_of=validation_as_of)` for the old `validation.rows`. Read `row.volume` where you read `row.observed.volume`.
- Gap filling is now the experimental `production_clock.interpolate_monthly_history(rows, interpolation=HistoryInterpolation(...))`, which returns `InterpolatedHistoryRow(observed, estimate, interpolation_exclusion)`.
- `forecast_monthly_with_fallback`, from the development branch: the default forecast changes for wells over 10,000 bbl/d and all other wells keep the same forecast. Pass `starting_rate_range="fixed"` to keep the former forecasts. `"fixed"` and `"lease_scaled"` give the same numbers as before.
- `statistical_decline.objective`: It replaces the experimental `curve_loss`, and its arguments changed: `objective(theta, noise, rows)` is now `objective(theta, rows, loss=noise, weights=weights)`, and `curve_loss(theta, rows, power=2, scale="log")` is now `objective(theta, rows, loss=PowerLoss(2, "log"), weights=weights)`.
- `Weights` no longer has defaults. Pass `Weights(half_life=None, availability_power=2)` for the values used before. `FitOptions` still uses them.
- Correct the experimental `fluids.water_viscosity_mccain` to use the published coefficient 0.9994, which raised its results by 0.32% to 0.54%. The function is removed in this same release (see above).

## [0.6.0] - 2026-12-19

- Add `wellkit.call` for the 47 stable operations, with per-operation contract versions and structured responses.
- Add deterministic JSON envelopes for public stable records and structured error serialization.
- Give all stable rejections a lowercase code. The rate-cumulative fit changes these codes:

  - `DEGENERATE_FIT` → `degenerate_fit`
  - `INFEASIBLE_CONSTRAINTS` → `infeasible_constraints`
  - `INVALID_CONSTRAINTS` → `invalid_constraints`
  - `INVALID_CUMULATIVE_ORDER` → `invalid_cumulative_order`
  - `INVALID_DOMAIN` → `invalid_domain`
  - `INVALID_INPUT` → `invalid_input`
  - `INVALID_ORIGIN` → `invalid_origin`
  - `INVALID_PAIRS` → `invalid_pairs`
  - `NON_DECLINING_FIT` → `non_declining_fit`
  - `NON_FINITE_INPUT` → `non_finite_input`
  - `NON_FINITE_RESULT` → `non_finite_result`
  - `NON_POSITIVE_FIT` → `non_positive_fit`
  - `UNIT_MISMATCH` → `unit_mismatch`
  - `UNRELIABLE_CONSTRAINT_SOLUTION` → `unreliable_constraint_solution`
  - `UNREPRESENTABLE_RESULT` → `unrepresentable_result`
  - `UNSUPPORTED_B` → `unsupported_b`
  - `UNSUPPORTED_CONSTRAINTS` → `unsupported_constraints`

## [0.5.0] - 2026-12-19

- Classify `production`, `decline`, `typewell` and `series` as stable and `fluids`, `reservoir`, `spatial`, `sweep` and `patterns` as experimental. Each module declares its tier in `__stability__`.
- Document the experimental free-b API in `decline` and `production`.
- Emit `wellkit.ExperimentalWarning` once per experimental module per process and document the [API stability policy](docs/stability.md).

## [0.4.0] - 2026-12-19

Wellkit covers decline analysis, monthly production forecasts, type wells, fluid properties, reservoir response, spatial calculations, pattern allocation, sweep and time series. The repository includes a workflow catalog, scientific contracts, synthetic cases, nine runnable examples and an installed-package evaluator. The optional `geodesy` extra supports WGS84 geometry.

- Compare fitted and rescaled monthly oil forecasts with calendar-rate persistence. Inspect the last observed total, fitted volume, residual and scale factor. `production.compare_monthly_or_persistence` preserves the persistence reference, observation age and fit error when fitting is rejected.
- Project monthly volumes using explicit cutoffs, recency-weighted exponential fits, operating-hours scenarios or recent rates with supplied coefficients. Build prediction intervals from forecasts with later observations.
- Align cohorts on a common calendar and reconcile gross pattern allocations. The contracts describe the limits of calendar-based P50 comparisons and the surface basis of radial transient rates.
- Preserve structured `WellkitError` rejection codes for invalid monthly volumes, Arps parameters, calendar horizons and nonfinite projections. Preserve representable exponential integrals at long horizons and handle large integer decline rates consistently with floating-point rates.
