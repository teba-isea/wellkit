# API stability

Each public module declares its tier in `__stability__`.

<!-- begin generated modules: run python docs/render_stability.py -->
| Module | Tier |
| --- | --- |
| `wellkit.production` | stable |
| `wellkit.decline` | stable |
| `wellkit.typewell` | stable |
| `wellkit.series` | stable |
| `wellkit.fluids` | stable |
| `wellkit.reservoir` | experimental |
| `wellkit.spatial` | stable |
| `wellkit.sweep` | stable |
| `wellkit.patterns` | stable |
| `wellkit.multiphase` | experimental |
| `wellkit.ratio_fit` | experimental |
| `wellkit.production_clock` | experimental |
| `wellkit.statistical_decline` | experimental |
| `wellkit.statistical_batch` | experimental |
| `wellkit.well` | stable |
| `wellkit.tubing` | experimental |
| `wellkit.diagnostics` | stable |
| `wellkit.pcp` | stable |
| `wellkit.diluent` | stable |
| `wellkit.connectivity` | experimental |
| `wellkit.waterflood` | experimental |
<!-- end generated modules -->

The public API of these modules consists of the names they export through
`__all__`. Names beginning with an underscore and everything under
`wellkit._kernels` are private. At the package root, `wellkit.WellkitError`
is the error type, `wellkit.ExperimentalWarning` is the warning category,
and `wellkit.__version__` reports the installed package version. The
[serialization API](python-api/serialization.md) covers registered public records, including the inputs and results of stable operations. [`wellkit.call`](python-api/serialization.md#call-with-json-values)
returns a versioned result or error for every stable operation.
For `decline.fit_monthly`, the optional `diagnostics` flag selects the
[monthly decision audit](python-api/decline.md#monthly-decisions-in-json).

## Stable API

Starting with the 0.x series, Wellkit issues a `DeprecationWarning` for at
least one minor release before removing stable public API or changing it
incompatibly. For example, an API deprecated in 0.5.0 can be removed in
0.6.0 at the earliest.

<a id="experimental-free-b-api-in-stable-modules"></a>

### Experimental API in stable modules

Some exports, members and options of the stable modules may change in any minor release.
[One table](#tiers-that-differ-from-the-module) lists them all. An operation listed there with an
option is experimental only when you use that option.

`sweep.trace` and `sweep.fronts` are stable with `Isotropic()` permeability.
`Anisotropic` warns when first accessed and on its first call, and
`wellkit.call` rejects it with `experimental_operation`. No published solved case
was found for anisotropic streamlines.

`wellkit.pcp.operating_check` warns when first accessed, and so do its three records. It is a
diagnosis of Wellkit that was never compared with a real well. Wells with the pump's own bench
curve, their readings and what was found when the pump was pulled would promote it.

`wellkit.decline.fit_rate_time` with `RateTimeOptions` is stable with
`method="ordinary"` and `method="soft_l1"`. `method="ransac"` with
`RansacControls` remains experimental, and so does `method="soft_l1"` with a free
b (`b_bounds`), which emits `ExperimentalWarning` once.

`wellkit.decline.eur_sensitivity` is stable with `RateTimeOptions(method="ordinary")`.
Its `"soft_l1"` and `"ransac"` methods remain experimental.

`wellkit.call` rejects each experimental method above with
`experimental_operation`. Used directly from Python they emit no warning, except
`soft_l1` with a free b.

`wellkit.decline.fit_cumulative_time` is stable with a declared `b`. With `b=None`
it is experimental: it emits `ExperimentalWarning` once and `wellkit.call` rejects
it with `experimental_operation`. The fit itself is available from Python. In
cumulative data each error carries into the next, so the interval of b that
decides the status assumes independence that the data do not have, and comes out
too narrow. Declare `b`, or fit rates with `fit_rate_time`. A published interval
for correlated errors, or validation on field data, would promote it.

`wellkit.fluids.heavy_oil` and `oil_dead_viscosity` warn when first accessed.
Independent measurements of heavy-oil viscosity were found for few oils, and none of
bubblepoint below 10 °API inside the data. More of either would promote them.
`wellkit.fluids.oil` is stable without `dead_oil_viscosity_cp`. With it, `oil` warns
once and `wellkit.call` rejects it with `experimental_operation`; `null` is accepted.

`wellkit.fluids.sour_gas` warns when first accessed. Its largest set of measurements is
probably the one the method was fitted to, and none was found of the viscosity of a gas
with H₂S. Independent measurements of Z above 15 % H₂S would promote it.

### Monthly and interval rate fits

`wellkit.decline.fit_monthly_rate_window` and `fit_interval_rate` are stable for
least squares on rates with `RateTimeOptions`: `method="ordinary"` with `b` or
`b_bounds`, and `"soft_l1"` with `b`. `fit_monthly_rate_window` is also stable with
`TransformedRateOptions(method="ordinary")` and `b`. These options are
experimental on their own, warn once when used directly and are refused by
`wellkit.call` with `experimental_operation`:

- `start_rule="latest_peak"`, Wellkit's rule for where the data start;
- `b_grid`, whose tie margin and vanishing-curve screen are Wellkit's own;
- transformed rates with `method="soft_l1"`;
- `"soft_l1"` with `b_bounds`, which has no published interval.

`fit_monthly_rate_duong` is experimental: no published solved case of a Duong
least-squares fit was found, and exact data from its curve do not replace one.

### Comparisons on reserved months

`wellkit.decline.compare_monthly_rate_curves` is stable over `ArpsRateCandidate`
with the stable options of the monthly rate fit above. `DuongRateCandidate`,
`start_rule`, `b_grid`, transformed `"soft_l1"` and `"soft_l1"` with `b_bounds`
are experimental: they warn when used directly and `wellkit.call` refuses them
with `experimental_operation`. `wellkit.ratio_fit.compare_monthly_ratio_fits` is
stable. Neither comparison ranks its candidates.

### Experimental decline and modular monthly fitting

The THM and Duong records of `decline`, `fit_monthly_rate_duong`, and the modular and assumed-decline
forecasts of `production` are available through Python and may change in any minor
release. Importing them emits no stability warnings.

`production.forecast_monthly_modular` and `forecast_monthly_assumed_decline` are deprecated, with the
records that only they use. Each call emits a `DeprecationWarning`. The next minor release removes them. Use
`forecast_monthly_with_fallback`.

### Monthly forecast with fallback

`production.forecast_monthly_with_fallback` is stable with `method="recommended"` and
`method="lease_scaled"`, and so are the fields of `MonthlyFallbackForecast`.

- **A named method never moves.** `"lease_scaled"` always means the same calculation: the first fit that decides
  whether to use the fallback, the second fit, the order of the fallback and its constants. The
  tolerance between supported NumPy and SciPy versions is a relative 0.0002 on each volume.
- **`"recommended"` may move** to a better method in a minor version, with a changelog entry and a higher
  contract number in `wellkit.call`. It is `"lease_scaled"` today, and `result.method` names what was used.
- **New values can appear** in `method`, `source` and `diagnostics`. Handle a value that you do not know.
  The wording of `fit_failure_message` can change.

The methods `"average"`, `"auto"` and `"fixed"`, the former option `starting_rate_range` and the member
`detail` are experimental and deprecated. They emit a `DeprecationWarning`, and the next minor release
removes them. `wellkit.call` refuses the methods and the option with `experimental_operation`, and `detail` is
not in its result. The member `kept_fixed_fit_reason` is experimental too.
[What was measured and where the default is weak](production-methods.md#which-monthly-forecast-to-use).

### Experimental members of stable records

These fractional-age methods warn on first call. The parameter constructors
`PLE.from_loss_ratio`, `SEPD.from_power_coefficient` and `Duong.from_day_one`
are stable.
See the [decline API](python-api/decline.md#fractional-decline-ages).

## Experimental modules

`wellkit.connectivity` is experimental. Its limits and refusal thresholds are
Wellkit's own, checked only on simulated fields, and no open case prints both a
rate history and the fitted connectivities.

`wellkit.waterflood` is experimental. No measured flood above an oil to water
viscosity ratio of 30 has checked it, published criteria for a stable front
disagree, and the original papers of the method were not read.

Every export of `wellkit.ratio_fit` is stable, including
`compare_monthly_ratio_fits`: the module keeps its experimental tier only for
names added later.

### Tiers that differ from the module

An export that is not in this table has the tier of its module. A stable export in an experimental
module has the same deprecation policy as any other stable API. `wellkit.call` refuses every row that
starts with "With" with `experimental_operation`, except the reservoir wells: they have no JSON form,
so it answers `invalid_envelope`. In Python, `__stability__` on a function or record gives its tier.

<!-- begin generated tiers: run python docs/render_stability.py -->
| API | Scope |
| --- | --- |
| `wellkit.production.AssumedDeclineForecast` | Entire export |
| `wellkit.production.AverageParts` | Entire export |
| `wellkit.production.ModularMonthlyForecast` | Entire export |
| `wellkit.production.MonthlyExponential` | Entire export |
| `wellkit.production.MonthlyFallbackForecast.detail` | Entire member |
| `wellkit.production.MonthlyFallbackForecast.fitted` | Entire member |
| `wellkit.production.MonthlyFallbackForecast.kept_fixed_fit_reason` | Entire member |
| `wellkit.production.MonthlyFallbackForecast.notice` | Entire member |
| `wellkit.production.MonthlyFallbackForecast.starting_rate_range` | Entire member |
| `wellkit.production.MonthlyFitDiagnostics` | Entire export |
| `wellkit.production.MonthlyObjective` | Entire export |
| `wellkit.production.MonthlyTHM` | Entire export |
| `wellkit.production.MonthlyWindow` | Entire export |
| `wellkit.production.THMRecipeP` | Entire export |
| `wellkit.production.forecast_monthly_assumed_decline` | Entire export |
| `wellkit.production.forecast_monthly_modular` | Entire export |
| `wellkit.production.forecast_monthly_with_fallback` | With `method="average"`, `"auto"` or `"fixed"` |
| `wellkit.production.forecast_monthly_with_fallback` | With `starting_rate_range` |
| `wellkit.decline.Duong.cumulative_at_age` | Entire member |
| `wellkit.decline.Duong.rate_at_age` | Entire member |
| `wellkit.decline.Duong.volume_between_ages` | Entire member |
| `wellkit.decline.DuongRateCandidate` | Entire export |
| `wellkit.decline.DuongRateFit` | Entire export |
| `wellkit.decline.DuongRateOptions` | Entire export |
| `wellkit.decline.PLE.cumulative_at_age` | Entire member |
| `wellkit.decline.PLE.rate_at_age` | Entire member |
| `wellkit.decline.PLE.volume_between_ages` | Entire member |
| `wellkit.decline.RansacControls` | Entire export |
| `wellkit.decline.SEPD.cumulative_at_age` | Entire member |
| `wellkit.decline.SEPD.rate_at_age` | Entire member |
| `wellkit.decline.SEPD.volume_between_ages` | Entire member |
| `wellkit.decline.SegmentedTHM` | Entire export |
| `wellkit.decline.SmoothTHM` | Entire export |
| `wellkit.decline.THMExponentialTerminal` | Entire export |
| `wellkit.decline.THMHyperbolicTerminal` | Entire export |
| `wellkit.decline.compare_monthly_rate_curves` | With `start_rule="latest_peak"` |
| `wellkit.decline.compare_monthly_rate_curves` | With `DuongRateCandidate` |
| `wellkit.decline.compare_monthly_rate_curves` | With a candidate that uses `b_grid`, transformed `"soft_l1"` or `"soft_l1"` with `b_bounds` |
| `wellkit.decline.eur_sensitivity` | With `method="soft_l1"` or `"ransac"` |
| `wellkit.decline.fit_cumulative_time` | With a free b (`b=None`) |
| `wellkit.decline.fit_interval_rate` | With transformed rates and `method="soft_l1"` |
| `wellkit.decline.fit_interval_rate` | With `method="soft_l1"` and `b_bounds` |
| `wellkit.decline.fit_monthly_rate_duong` | Entire export |
| `wellkit.decline.fit_monthly_rate_window` | With `start_rule="latest_peak"` |
| `wellkit.decline.fit_monthly_rate_window` | With `b_grid` |
| `wellkit.decline.fit_monthly_rate_window` | With transformed rates and `method="soft_l1"` |
| `wellkit.decline.fit_monthly_rate_window` | With `method="soft_l1"` and `b_bounds` |
| `wellkit.decline.fit_rate_time` | With `method="ransac"` |
| `wellkit.decline.fit_rate_time` | With `method="soft_l1"` and `b_bounds` |
| `wellkit.fluids.HeavyOilState` | Entire export |
| `wellkit.fluids.SourGasState` | Entire export |
| `wellkit.fluids.heavy_oil` | Entire export |
| `wellkit.fluids.oil` | With `dead_oil_viscosity_cp` |
| `wellkit.fluids.oil_dead_viscosity` | Entire export |
| `wellkit.fluids.sour_gas` | Entire export |
| `wellkit.reservoir.AquiferInflux` | Stable export |
| `wellkit.reservoir.AquiferInfluxSample` | Stable export |
| `wellkit.reservoir.AquiferResponse` | Stable export |
| `wellkit.reservoir.AquiferSample` | Stable export |
| `wellkit.reservoir.ConstantProductivity` | Stable export |
| `wellkit.reservoir.ConstitutivePoint` | Stable export |
| `wellkit.reservoir.CumulativeObservation` | Stable export |
| `wellkit.reservoir.FitProductivityAndStorage` | Stable export |
| `wellkit.reservoir.FitStorage` | Stable export |
| `wellkit.reservoir.Forecast` | Stable export |
| `wellkit.reservoir.ForecastState` | Stable export |
| `wellkit.reservoir.FracturedSlabs` | Stable export |
| `wellkit.reservoir.GasMaterialBalance` | Stable export |
| `wellkit.reservoir.GasMaterialBalancePoint` | Stable export |
| `wellkit.reservoir.GasMaterialBalanceRow` | Stable export |
| `wellkit.reservoir.InfiniteAquifer` | Stable export |
| `wellkit.reservoir.InfiniteRadialAquifer` | Stable export |
| `wellkit.reservoir.KnownInflux` | Stable export |
| `wellkit.reservoir.MaterialBalancePoint` | Stable export |
| `wellkit.reservoir.MaterialBalanceRow` | Stable export |
| `wellkit.reservoir.OilMaterialBalance` | Stable export |
| `wellkit.reservoir.PSSState` | Stable export |
| `wellkit.reservoir.PhysicalFit` | Stable export |
| `wellkit.reservoir.PressureInterval` | Stable export |
| `wellkit.reservoir.PressureObservation` | Stable export |
| `wellkit.reservoir.Productivity` | Stable export |
| `wellkit.reservoir.RadialMeanRate` | Stable export |
| `wellkit.reservoir.RadialRate` | Stable export |
| `wellkit.reservoir.RadialScales` | Stable export |
| `wellkit.reservoir.RadialSurfaceRate` | Stable export |
| `wellkit.reservoir.RateObservation` | Stable export |
| `wellkit.reservoir.ScaledInflux` | Stable export |
| `wellkit.reservoir.SealedAquifer` | Stable export |
| `wellkit.reservoir.TabulatedOptions` | Stable export |
| `wellkit.reservoir.VariablePSSResult` | Stable export |
| `wellkit.reservoir.VariablePSSState` | Stable export |
| `wellkit.reservoir.VerticalDisk` | Stable export |
| `wellkit.reservoir.VerticalRectangle` | Stable export |
| `wellkit.reservoir.aquifer_influx` | Stable export |
| `wellkit.reservoir.aquifer_response` | Stable export |
| `wellkit.reservoir.fit` | Stable export |
| `wellkit.reservoir.fit` | With `FracturedRectangle`, `HorizontalIsotropic`, `HorizontalAnisotropic` or `HorizontalPartial` |
| `wellkit.reservoir.forecast` | Stable export |
| `wellkit.reservoir.forecast` | With `FracturedRectangle`, `HorizontalIsotropic`, `HorizontalAnisotropic` or `HorizontalPartial` |
| `wellkit.reservoir.forecast_tabulated` | Stable export |
| `wellkit.reservoir.gas_material_balance` | Stable export |
| `wellkit.reservoir.oil_material_balance` | Stable export |
| `wellkit.reservoir.productivity` | Stable export |
| `wellkit.reservoir.productivity` | With `FracturedRectangle`, `HorizontalIsotropic`, `HorizontalAnisotropic` or `HorizontalPartial` |
| `wellkit.reservoir.radial_mean_rate` | Stable export |
| `wellkit.reservoir.radial_rate` | Stable export |
| `wellkit.reservoir.radial_surface_rate` | Stable export |
| `wellkit.sweep.Anisotropic` | Entire export |
| `wellkit.sweep.fronts` | With `Anisotropic` |
| `wellkit.sweep.trace` | With `Anisotropic` |
| `wellkit.multiphase.ConstantRatio` | Stable export |
| `wellkit.multiphase.ContinuousForecast` | Stable export |
| `wellkit.multiphase.GasMonthlyVolume` | Stable export |
| `wellkit.multiphase.GasStandard` | Stable export |
| `wellkit.multiphase.MonthlyRatio` | Stable export |
| `wellkit.multiphase.MonthlyRatios` | Stable export |
| `wellkit.multiphase.PhaseForecast` | Stable export |
| `wellkit.multiphase.PhaseForecastRow` | Stable export |
| `wellkit.multiphase.PhaseVolume` | Stable export |
| `wellkit.multiphase.PrimaryCurve` | Stable export |
| `wellkit.multiphase.forecast_gas` | Stable export |
| `wellkit.multiphase.forecast_gas_continuous` | Stable export |
| `wellkit.multiphase.forecast_gas_continuous` | With `PowerRatio` |
| `wellkit.multiphase.forecast_gas_continuous` | With `SegmentedTHM` or `SmoothTHM` |
| `wellkit.multiphase.forecast_oil` | Stable export |
| `wellkit.multiphase.forecast_oil_continuous` | Stable export |
| `wellkit.multiphase.forecast_oil_continuous` | With `PowerRatio` |
| `wellkit.multiphase.forecast_oil_continuous` | With `SegmentedTHM` or `SmoothTHM` |
| `wellkit.multiphase.water_cut` | Stable export |
| `wellkit.ratio_fit.ProjectedMonthlyRatios` | Stable export |
| `wellkit.ratio_fit.RatioCandidate` | Stable export |
| `wellkit.ratio_fit.RatioComparison` | Stable export |
| `wellkit.ratio_fit.RatioCurveOutcome` | Stable export |
| `wellkit.ratio_fit.RatioEvaluationMonth` | Stable export |
| `wellkit.ratio_fit.RatioExclusion` | Stable export |
| `wellkit.ratio_fit.RatioFit` | Stable export |
| `wellkit.ratio_fit.RatioHistory` | Stable export |
| `wellkit.ratio_fit.RatioObservation` | Stable export |
| `wellkit.ratio_fit.RatioPrediction` | Stable export |
| `wellkit.ratio_fit.compare_monthly_ratio_fits` | Stable export |
| `wellkit.ratio_fit.derive_monthly_ratios` | Stable export |
| `wellkit.ratio_fit.fit_monthly_ratio` | Stable export |
| `wellkit.ratio_fit.project_monthly_ratios` | Stable export |
| `wellkit.production_clock.ForecastClock` | Stable export |
| `wellkit.production_clock.Interruption` | Stable export |
| `wellkit.production_clock.IntervalHistoryRow` | Stable export |
| `wellkit.production_clock.IntervalReport` | Stable export |
| `wellkit.production_clock.MonthlyAvailability` | Stable export |
| `wellkit.production_clock.MonthlyHistoryRow` | Stable export |
| `wellkit.production_clock.MonthlyReport` | Stable export |
| `wellkit.production_clock.prepare_interval_history` | Stable export |
| `wellkit.production_clock.prepare_monthly_history` | Stable export |
| `wellkit.statistical_decline.Loss` | Stable export |
| `wellkit.statistical_decline.Noise` | Stable export |
| `wellkit.statistical_decline.Observation` | Stable export |
| `wellkit.statistical_decline.PowerLoss` | Stable export |
| `wellkit.statistical_decline.Weights` | Stable export |
| `wellkit.statistical_decline.objective` | Stable export |
| `wellkit.statistical_decline.objective` | With `Prior` |
| `wellkit.tubing.inflow_corners` | Stable export |
| `wellkit.pcp.CurveBalance` | Entire export |
| `wellkit.pcp.OperatingCheck` | Entire export |
| `wellkit.pcp.ReadingEffect` | Entire export |
| `wellkit.pcp.operating_check` | Entire export |
<!-- end generated tiers -->

`reservoir.productivity`, `reservoir.forecast` and `reservoir.fit` are stable
with a `VerticalRectangle`, `VerticalDisk`, `FracturedSlabs` or
`ConstantProductivity` well. The other listed
well models warn on their first call to each of these functions, even when the
caller already holds the well record. `reservoir.forecast_tabulated` takes no
well and is stable.

`multiphase.forecast_oil_continuous` and `forecast_gas_continuous` are stable
with `ConstantRatio` ratios and an Arps, Schedule, SEPD, PLE, Duong, LateBDF,
ArpsProfile or ProductionCurve primary, with or without a `ForecastClock`. A `PowerRatio` or a
THM primary curve (`SegmentedTHM` or `SmoothTHM`) warns on the first call that
uses it, and `wellkit.call` rejects it with `experimental_operation`.

`statistical_decline.objective` is stable without a prior. Passing a `Prior`
warns on its first call, even when the caller already holds the record.

Importing a module is silent. Which experimental names warn depends on where
they are.

- In `reservoir`, `multiphase`, `production_clock`, `statistical_decline`,
  `statistical_batch`, `tubing`, `pcp`, `sweep` and `diluent`, the first access to an experimental export emits
  `wellkit.ExperimentalWarning`, once per module in each Python process. It says
  the module still has experimental API and names that export.
- In `decline` and `production`, accessing an experimental export is silent, and
  so is a direct call to `fit_monthly_rate_duong`. `forecast_monthly_modular` and
  `forecast_monthly_assumed_decline` emit only their `DeprecationWarning`.
  `wellkit.call` has no operation for these three and answers `unknown_operation`.
- The options, methods and record choices that the sections above say "warn" do
  so when they are used, in any module.

Accessing stable exports is silent. Use Python’s standard warnings filter to
silence the category.

```python
import warnings

from wellkit import ExperimentalWarning

warnings.filterwarnings("ignore", category=ExperimentalWarning)
```

`wellkit.pcp.displacement_from_geometry` and `volumetric_efficiency` are stable, with their
records. The rest of `wellkit.pcp` is experimental: no field well or progressing cavity pump case
with free gas has checked it, measured torque did not confirm its formula, and its interpolation
between readings is a choice of Wellkit.

`wellkit.diluent.blend_density` and `diluent_for_api` are stable, with their records. The rest
of `wellkit.diluent` is experimental: its viscosity mixing rules were checked on measured blends of Canadian
heavy oil and bitumen with condensate and pure solvents, not with naphtha or Venezuelan crude,
and no published solved case of net crude was found.

`wellkit.tubing.inflow_corners` is stable: it repeats `well.calibrate_inflow` at the ends of the
declared errors. The rest of `wellkit.tubing` is experimental: no measurement of heavy oil with gas
or of a pumped well has checked it, and the way a pump curve enters may change.

## Promotion to stable

A function, method or option can become stable independently. Promote its
public input and result types with it. Both evidence and API readiness must
pass.

### Evidence

| Kind | Required evidence |
| --- | --- |
| Exact method | Original source, unit review, limit cases and one published solved case. For a simple definition such as a ratio, sum or calendar rule, a hand-worked case is enough with a source or a statement that Wellkit defines the method. |
| Correlation | The exact-method evidence plus the original data range and the behavior outside it. If the original is paywalled, use one published worked example and two independent reprints that agree, and state that the original was not read. |
| Numerical method | The exact-method evidence plus agreement with an analytic solution or a published table, with the measured error. |
| Project-defined rule | Field data. Only this kind of method may remain experimental for lack of evidence. |

Standard methods do not require large datasets. Mark a project-defined
option or default in a standard method experimental on its own so the
supported modes can qualify separately.

### API readiness

The English specification cites the evidence and documents units,
assumptions, limits and uncertainty. The stable route accepts plain data
and returns deterministic, serializable results with diagnostics and a
versioned method contract. Methods are covered by their record's
Python API contract.

### Registry entry

Each public function has one entry in `src/wellkit/_registry.py`: its tier, the records it accepts and
returns, the experimental options that `wellkit.call` refuses and its contract number. The JSON codec,
`wellkit.call`, `__stability__`, the catalog and the tables above read it.

- **New trial operation:** add a `trial(...)` entry with its records.
- **Promotion:** change `trial` to `stable`, and declare in `refuses` each option that stays experimental.
- **New experimental option:** declare it in `refuses` and make it warn in Python with
  `_warn_experimental`. If its declaration is forgotten, `wellkit.call` still refuses a result that warned.

Then run `python docs/render_stability.py`, which rewrites the tables, and add a request to
`tests/test_call.py` and a sample of each new record to `tests/test_serialization.py`.
