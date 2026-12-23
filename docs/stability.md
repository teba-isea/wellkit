# API stability

Each public module declares its tier in `__stability__`.

| Module | Tier |
| --- | --- |
| `wellkit.production` | stable |
| `wellkit.decline` | stable |
| `wellkit.typewell` | stable |
| `wellkit.series` | stable |
| `wellkit.fluids` | experimental |
| `wellkit.reservoir` | experimental |
| `wellkit.spatial` | experimental |
| `wellkit.sweep` | experimental |
| `wellkit.patterns` | experimental |
| `wellkit.multiphase` | experimental |
| `wellkit.ratio_fit` | experimental |
| `wellkit.production_clock` | experimental |
| `wellkit.statistical_decline` | experimental |
| `wellkit.statistical_batch` | experimental |

The public API of these modules consists of the names they export through
`__all__`. Names beginning with an underscore and everything under
`wellkit._kernels` are private. At the package root, `wellkit.WellkitError`
is the error type, `wellkit.ExperimentalWarning` is the warning category,
and `wellkit.__version__` reports the installed package version. The
[serialization API](python-api/serialization.md) covers public records in
the four stable modules. [`wellkit.call`](python-api/serialization.md#call-with-json-values)
returns a versioned result or error for every stable operation.
For `decline.fit_monthly`, the optional `diagnostics` flag selects the
[monthly decision audit](python-api/decline.md#monthly-decisions-in-json).

## Stable modules

Starting with the 0.x series, Wellkit issues a `DeprecationWarning` for at
least one minor release before removing stable public API or changing it
incompatibly. For example, an API deprecated in 0.5.0 can be removed in
0.6.0 at the earliest.

<a id="experimental-free-b-api-in-stable-modules"></a>

### Experimental API in stable modules

The following exports may change in any minor release. Fully experimental
exports declare `__stability__ = "experimental"`. Shared entry points are
experimental only when called with the listed model. Importing and using
this API emits no stability warnings.

| Export | Experimental scope |
| --- | --- |
| `wellkit.decline.ArpsDiagnostics` | Entire export |
| `wellkit.decline.ArpsParameter` | Entire export |
| `wellkit.decline.ArpsProfile` | Entire export |
| `wellkit.decline.ArpsSegment` | Entire export |
| `wellkit.decline.ArpsTransition` | Entire export |
| `wellkit.decline.GeneralArpsProfile` | Entire export |
| `wellkit.decline.convert_decline` | Entire export |
| `wellkit.decline.CumulativeTimeFit` | Entire export |
| `wellkit.decline.CumulativeTimePoint` | Entire export |
| `wellkit.decline.Plateau` | Entire export |
| `wellkit.decline.ProductionCurve` | Entire export |
| `wellkit.decline.Ramp` | Entire export |
| `wellkit.decline.TargetEUR` | Entire export |
| `wellkit.decline.fit_cumulative_time` | Entire export |
| `wellkit.decline.solve_target_eur` | Entire export |
| `wellkit.decline.forecast` | With `ArpsProfile` or `ProductionCurve` |
| `wellkit.decline.FreeB` | Entire export |
| `wellkit.decline.FreeBMonthlyFit` | Entire export |
| `wellkit.decline.RateTimeFreeB` | Entire export |
| `wellkit.decline.LateFreeB` | Entire export |
| `wellkit.decline.RefinementControls` | Entire export |
| `wellkit.decline.fit_monthly` | With `FreeB` |
| `wellkit.decline.fit_rate_time` | With `RateTimeFreeB` |
| `wellkit.decline.fit_late` | With `LateFreeB` |
| `wellkit.production.forecast_monthly` | With `FreeB` |
| `wellkit.production.compare_monthly` | With `FreeB` |
| `wellkit.production.compare_monthly_or_persistence` | With `FreeB` |

### Experimental decline, modular monthly fitting and log-time diagnostics

These exports are available through Python and may change in any minor
release. Importing them emits no stability warnings.

On the stable `PLE`, `SEPD` and `Duong` records, the fractional-age methods
and the alternative parameter constructors are experimental Python additions.
See the [decline API](python-api/decline.md#fractional-decline-ages).

| Export | Experimental scope |
| --- | --- |
| `wellkit.decline.SegmentedTHM` | Entire export |
| `wellkit.decline.SmoothTHM` | Entire export |
| `wellkit.decline.THMExponentialTerminal` | Entire export |
| `wellkit.decline.THMHyperbolicTerminal` | Entire export |
| `wellkit.decline.RansacControls` | Entire export |
| `wellkit.decline.RateTimeOptions` | Entire export |
| `wellkit.decline.WindowedRateTimeFit` | Entire export |
| `wellkit.decline.EURScenario` | Entire export |
| `wellkit.decline.EURSensitivity` | Entire export |
| `wellkit.decline.fit_rate_time_window` | Entire export |
| `wellkit.decline.eur_sensitivity` | Entire export |
| `wellkit.decline.FitStart` | Entire export |
| `wellkit.decline.HistoricalRateAttempt` | Entire export |
| `wellkit.decline.HistoricalRateFit` | Entire export |
| `wellkit.decline.HistoricalRateObservation` | Entire export |
| `wellkit.decline.fit_interval_rate` | Entire export |
| `wellkit.decline.IntervalRateFit` | Entire export |
| `wellkit.decline.IntervalRateObservation` | Entire export |
| `wellkit.decline.fit_monthly_rate_window` | Entire export |
| `wellkit.decline.ArpsRateCandidate` | Entire export |
| `wellkit.decline.DuongRateCandidate` | Entire export |
| `wellkit.decline.DuongRateFit` | Entire export |
| `wellkit.decline.DuongRateOptions` | Entire export |
| `wellkit.decline.RateCurveComparison` | Entire export |
| `wellkit.decline.RateCurveEvaluation` | Entire export |
| `wellkit.decline.RateCurveFailure` | Entire export |
| `wellkit.decline.RateCurveOutcome` | Entire export |
| `wellkit.decline.RateEvaluationMonth` | Entire export |
| `wellkit.decline.TransformedRateCandidate` | Entire export |
| `wellkit.decline.TransformedRateFit` | Entire export |
| `wellkit.decline.TransformedRateObservation` | Entire export |
| `wellkit.decline.TransformedRateOptions` | Entire export |
| `wellkit.decline.TransformedRateTrial` | Entire export |
| `wellkit.decline.compare_monthly_rate_curves` | Entire export |
| `wellkit.decline.fit_monthly_rate_duong` | Entire export |
| `wellkit.decline.fit_monthly_rate_transformed` | Entire export |
| `wellkit.series.bourdet_derivative` | Entire export |
| `wellkit.series.log_time_grid` | Entire export |
| `wellkit.production.MonthlyExponential` | Entire export |
| `wellkit.production.MonthlyTHM` | Entire export |
| `wellkit.production.THMRecipeP` | Entire export |
| `wellkit.production.MonthlyObjective` | Entire export |
| `wellkit.production.MonthlyWindow` | Entire export |
| `wellkit.production.MonthlyFitDiagnostics` | Entire export |
| `wellkit.production.ModularMonthlyForecast` | Entire export |
| `wellkit.production.forecast_monthly_modular` | Entire export |
| `wellkit.production.AssumedDeclineForecast` | Entire export |
| `wellkit.production.forecast_monthly_assumed_decline` | Entire export |
| `wellkit.production.forecast_monthly_with_fallback` | Entire export |
| `wellkit.production.MonthlyFallbackForecast` | Entire export |

## Experimental modules

Any minor release may change an experimental module, including its public
API. Wellkit emits `wellkit.ExperimentalWarning`, a subclass of
`UserWarning`, once per experimental module per Python process, on its
first import. Importing `wellkit` or a stable module is silent. The
[examples](../examples/) and [evaluator](../evaluation/evaluate.py)
intentionally display the warning when they import experimental modules.

Use Python's standard warnings filter before importing an experimental
module to silence this category.

```python
import warnings

from wellkit import ExperimentalWarning

warnings.filterwarnings("ignore", category=ExperimentalWarning)

from wellkit import fluids
```

## Promotion to stable

An experimental module can become stable when all three conditions hold.

1. Its methods accept plain data and return deterministic, serializable
   results that include diagnostics and the method version.
2. Its specifications are in English and cite their sources.
3. A consuming product needs the API.
