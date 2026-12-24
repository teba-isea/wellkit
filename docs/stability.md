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
| `wellkit.reservoir` | stable |
| `wellkit.spatial` | stable |
| `wellkit.sweep` | stable |
| `wellkit.patterns` | stable |
| `wellkit.multiphase` | stable |
| `wellkit.ratio_fit` | stable |
| `wellkit.production_clock` | experimental |
| `wellkit.statistical_decline` | experimental |
| `wellkit.statistical_batch` | experimental |
| `wellkit.well` | stable |
| `wellkit.tubing` | stable |
| `wellkit.diagnostics` | stable |
| `wellkit.pcp` | stable |
| `wellkit.diluent` | stable |
| `wellkit.connectivity` | experimental |
| `wellkit.waterflood` | stable |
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
was found for anisotropic streamlines. The
[specification](../specs/pattern-anisotropy.md#stability-and-evidence) lists what was searched.

`wellkit.pcp.operating_check` warns when first accessed, and so do its three records. It is a
diagnosis of Wellkit that was never compared with a real well. Wells with the pump's own bench
curve, their readings and what was found when the pump was pulled would promote it.

`wellkit.decline.fit_rate_time` with `RateTimeOptions` is stable with
`method="ordinary"`, and with `method="soft_l1"` for a declared `b`.
`wellkit.decline.eur_sensitivity` is stable with both methods, because it always
declares `b`. `wellkit.decline.fit_cumulative_time` is stable and takes a declared `b`.

`wellkit.fluids.heavy_oil` warns when first accessed. Independent measurements of
heavy-oil viscosity were found for few oils, and none of bubblepoint below 10 °API
inside the data. More of either would promote it.

### Monthly and interval rate fits

`wellkit.decline.fit_monthly_rate_window` and `fit_interval_rate` are stable for
least squares on rates with `RateTimeOptions`: `method="ordinary"` with `b` or
`b_bounds`, and `"soft_l1"` with `b`. `fit_monthly_rate_window` is also stable with
`TransformedRateOptions` and `b`, for both methods.

`fit_monthly_rate_duong` is experimental: no published solved case of a Duong
least-squares fit was found, and exact data from its curve do not replace one.

### Comparisons on reserved months

`wellkit.decline.compare_monthly_rate_curves` is stable over `ArpsRateCandidate`
with the options of the monthly rate fit above. `DuongRateCandidate` is
experimental: it warns when used directly and `wellkit.call` refuses it with
`experimental_operation`.
`wellkit.ratio_fit.compare_monthly_ratio_fits` is stable. Neither comparison ranks its candidates.

### Removed API

The names and options of the table do not exist any more. A Python function, `wellkit.call` and the JSON
codec refuse a removed option with the code `removed_api`, and the message says what to use. The codec
refuses a removed record in the same way. Reading a removed name of `wellkit.decline` or
`wellkit.production`, or a removed member of the forecast, raises an `AttributeError` that says the same. All of them were experimental, except the fields of the last row.

| Removed | Use |
| --- | --- |
| `production.forecast_monthly_modular`, `production.forecast_monthly_assumed_decline` and their records | `production.forecast_monthly_with_fallback` |
| `method="average"`, `"auto"` and `"fixed"` and `starting_rate_range` of `forecast_monthly_with_fallback` | `method="lease_scaled"` |
| The members `detail`, `fitted`, `notice` and `starting_rate_range` of its result, and the record `AverageParts` | `source`, `method`, `diagnostics`, `curve_parameters` and `parameters_at_bound` |
| `decline.SmoothTHM` | `decline.SegmentedTHM` |
| `method="ransac"` and `decline.RansacControls` | `method="soft_l1"` with a declared `b` |
| `method="soft_l1"` with `b_bounds` | A declared `b`, or `method="ordinary"` with `b_bounds` |
| `b_grid` | `b_bounds` with `RateTimeOptions(method="ordinary")` |
| `decline.fit_cumulative_time(b=None)` | A declared `b`, or fit b on rates with `fit_interval_rate` or `fit_rate_time` |
| `start_rule="latest_peak"` of `fit_monthly_rate_window`, `fit_monthly_rate_duong` and `compare_monthly_rate_curves` | `start`, the first month to fit |
| The fields `proposed_start` and `b_grid` of `MonthlyRateFit`, `tied` of `TransformedRateTrial`, `free_b` of `CumulativeTimeFit`, and `consensus_indices`, `trials_attempted` and `hypotheses_solved` of `RateTimeResidualFit` and `WindowedRateTimeFit` | Nothing. Only the removed options filled them |

`start` with the `proposed_start` of an old result gives the same fit. The other replacements are other
methods, so their numbers differ.

Files with stable records and options still load. A result that only a removed option could have written is
refused. An option that is null asks for nothing and is ignored. A removed field of an old file is ignored
when it is empty, and refused with `removed_api` when it is not.

### Segmented THM and Duong fit

`SegmentedTHM`, `THMExponentialTerminal` and `THMHyperbolicTerminal` are stable. The continuous
forecasts of `multiphase` take them, and `decline.forecast` does not. The records of the Duong fit and
`fit_monthly_rate_duong` are available through Python and may change in any minor
release. Importing them emits no stability warnings.

### Monthly forecast with fallback

`production.forecast_monthly_with_fallback` is stable, and so are the fields of `MonthlyFallbackForecast`.

- **A named method never moves.** `"lease_scaled"` always means the same calculation: the first fit that decides
  whether to use the fallback, the second fit, the order of the fallback and its constants. The
  tolerance between supported NumPy and SciPy versions is a relative 0.0002 on each volume.
- **`"recommended"` may move** to a better method in a minor version, with a changelog entry and a higher
  contract number in `wellkit.call`. It is `"lease_scaled"` today, and `result.method` names what was used.
- **New values can appear** in `method`, `source` and `diagnostics`. Handle a value that you do not know.
  The wording of `fit_failure_message` can change.

The member `kept_fixed_fit_reason` is experimental and stays out of the result of `wellkit.call`.
[What was measured and where the default is weak](production-methods.md#which-monthly-forecast-to-use).

## Experimental modules

`wellkit.connectivity` is experimental. Its limits and refusal thresholds are
Wellkit's own, checked only on simulated fields, and no open case prints both a
rate history and the fitted connectivities.

### Tiers that differ from the module

An export that is not in this table has the tier of its module. A stable export in an experimental
module has the same deprecation policy as any other stable API. `wellkit.call` refuses every row that
starts with "With" with `experimental_operation`. In Python, `__stability__` on a function or record gives its tier.

<!-- begin generated tiers: run python docs/render_stability.py -->
| API | Scope |
| --- | --- |
| `wellkit.production.MonthlyFallbackForecast.kept_fixed_fit_reason` | Entire member |
| `wellkit.decline.DuongRateCandidate` | Entire export |
| `wellkit.decline.DuongRateFit` | Entire export |
| `wellkit.decline.DuongRateOptions` | Entire export |
| `wellkit.decline.compare_monthly_rate_curves` | With `DuongRateCandidate` |
| `wellkit.decline.fit_monthly_rate_duong` | Entire export |
| `wellkit.fluids.HeavyOilState` | Entire export |
| `wellkit.fluids.heavy_oil` | Entire export |
| `wellkit.sweep.Anisotropic` | Entire export |
| `wellkit.sweep.fronts` | With `Anisotropic` |
| `wellkit.sweep.trace` | With `Anisotropic` |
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
| `wellkit.tubing.GasFluidPoint` | Entire export |
| `wellkit.tubing.GasProfilePoint` | Entire export |
| `wellkit.tubing.GasTubingPressure` | Entire export |
| `wellkit.tubing.gas_tubing_pressure` | Entire export |
| `wellkit.pcp.CurveBalance` | Entire export |
| `wellkit.pcp.OperatingCheck` | Entire export |
| `wellkit.pcp.ReadingEffect` | Entire export |
| `wellkit.pcp.operating_check` | Entire export |
<!-- end generated tiers -->

`reservoir.productivity`, `reservoir.forecast` and `reservoir.fit` are stable
with every well of the module. `reservoir.forecast_tabulated` takes no well and is stable.

`multiphase.forecast_oil_continuous` and `forecast_gas_continuous` are stable
with `ConstantRatio` or `PowerRatio` ratios and an Arps, Schedule, SEPD, PLE, Duong, LateBDF,
ArpsProfile, ProductionCurve or SegmentedTHM primary, with or without a `ForecastClock`.

`statistical_decline.objective` is stable without a prior. Passing a `Prior`
warns on its first call, even when the caller already holds the record.

Importing a module is silent. Which experimental names warn depends on where
they are.

- In `production_clock`, `statistical_decline`,
  `statistical_batch`, `tubing`, `pcp` and `sweep`, the first access to an experimental export emits
  `wellkit.ExperimentalWarning`, once per module in each Python process. It says
  the module still has experimental API and names that export.
- In `decline` and `production`, accessing an experimental export is silent, and
  so is a direct call to `fit_monthly_rate_duong`. `wellkit.call` has no operation for it
  and answers `unknown_operation`.
- The options, methods and record choices that the sections above say "warn" do
  so when they are used, in any module.

Accessing stable exports is silent. Use Python’s standard warnings filter to
silence the category.

```python
import warnings

from wellkit import ExperimentalWarning

warnings.filterwarnings("ignore", category=ExperimentalWarning)
```

`wellkit.pcp` is stable except [`operating_check` and its three records](#experimental-free-b-api-in-stable-modules).
`wellkit.diluent` is stable, with every function and record. Read [what the evidence of the pump](python-api/pcp.md)
and [of the mixing rules](python-api/diluent.md) does not cover.

`wellkit.tubing.gas_tubing_pressure` warns when first accessed, and so do its three records. The rest
of `wellkit.tubing` is stable. With free gas the measurements come from separate sets of data, and one
measured well supports the common tubing sizes. Measured pressures in tubing of 2 to 4 in with oil and
gas, with their fluid properties and temperatures, would promote it.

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
