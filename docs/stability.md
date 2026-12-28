# API stability

This page is the promise about names: when one can change, what was removed and how a method becomes stable. [What is released, experimental or measured](status.md) is on its own page.

Every name that Wellkit exports is stable, except the [experimental](status.md#experimental) ones, which can change in any release. The public API is the names each module exports through
`__all__`; names beginning with an underscore and everything under `wellkit._kernels` are private.
At the package root, `wellkit.WellkitError` is the error type and `wellkit.__version__` reports the
installed version. In Python, `__stability__` on a module, function or record reads `"stable"`, also
on experimental names: it does not say that a calculation is validated.
The [serialization API](python-api/serialization.md) covers registered public records, including
the inputs and results of the operations.
[`wellkit.call`](python-api/serialization.md#call-with-json-values) returns a versioned result or
error for every operation. For `decline.fit_monthly`, the optional `diagnostics` flag selects the
[monthly decision audit](python-api/decline.md#monthly-decisions-in-json).

Methods without enough evidence are not in Wellkit: they are in the separate
[`wellkit-preview`](../preview/README.md) package, which is not published. The exception is what is
[experimental](status.md#experimental).

## Stable API

Starting with the 0.x series, Wellkit issues a `DeprecationWarning` for at
least one minor release before removing stable public API or changing it
incompatibly. For example, an API deprecated in 0.5.0 can be removed in
0.6.0 at the earliest.

### Rate fits

`decline.fit_rate_time` with `RateTimeOptions` takes `method="ordinary"`, and `"soft_l1"` with a
declared `b`. `decline.eur_sensitivity` takes both methods, because it always declares `b`.
`decline.fit_cumulative_time` takes a declared `b`. `decline.fit_monthly_rate_window` and
`fit_interval_rate` take `"ordinary"` with `b` or `b_bounds` and `"soft_l1"` with `b`;
`fit_monthly_rate_window` also takes `TransformedRateOptions` with `b`.
`decline.fit_rate_time` and `decline.fit_monthly_rate_window` also accept Duong,
SEPD and PLE fit options with either rate loss. `decline.compare_monthly_rate_curves`
compares `ArpsRateCandidate` and `DeclineRateCandidate` requests, and
`ratio_fit.compare_monthly_ratio_fits` ratio fits. Neither ranks its candidates.

### Removed API

The names and options of the table do not exist any more. A Python function, `wellkit.call` and the JSON
codec refuse a removed option with the code `removed_api`, and the message says what to use. The codec
refuses a removed record in the same way. Reading a removed name of a module raises an `ImportError`
that says the same, so a `from` import shows it too. A removed member of the forecast raises an
`AttributeError`. Most of them were experimental.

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
| `statistical_decline.fit_monthly`, `forecast_paths`, `Prior`, `objective(prior=...)` and the module `statistical_batch`, with their records | `production.volume_prediction_interval` for a range of error. `statistical_decline.objective` without a prior stays |
| The member `kept_fixed_fit_reason` of the fallback forecast, and `ExperimentalWarning` | `diagnostics`, which has `kept_fixed_fit` when the recommended curve was kept. Remove the warnings filter |

`start` with the `proposed_start` of an old result gives the same fit, and `method="lease_scaled"` gives the numbers
of `starting_rate_range="lease_scaled"`. The other replacements are other methods, so their numbers differ. The
default of 0.7.0, `starting_rate_range="auto"`, cannot be reproduced.

### Moved to wellkit-preview

These names left Wellkit because their evidence is not enough. An import, a call or a saved record
of one of them is refused with a message that says where it went. Their numbers are the same there.

| Moved | To |
| --- | --- |
| `fluids.heavy_oil`, `HeavyOilState` | [`wellkit_preview.fluids`](../preview/docs/heavy-oil.md) |
| `connectivity`, with `fit_connectivity` and its records | [`wellkit_preview.connectivity`](../preview/docs/connectivity.md) |
| `decline.fit_monthly_rate_duong`, `DuongRateCandidate`, `DuongRateOptions`, `DuongRateFit` | [`wellkit_preview.decline`](../preview/docs/duong-rate-fit.md) |
| `pcp.operating_check` and its three records | [`wellkit_preview.pcp`](../preview/docs/operating-check.md) |
| `sweep.Anisotropic`, with its use in `trace` and `fronts` | [`wellkit_preview.sweep`](../preview/docs/anisotropic-streamlines.md) |
| `production_clock.interpolate_monthly_history` and its records | [`wellkit_preview.production_clock`](../preview/docs/monthly-interpolation.md) |
| `tubing.gas_tubing_pressure` and its records | [`wellkit_preview.tubing`](../preview/docs/gas-tubing.md) |

Files with stable records and options still load. A result that only a removed option could have written is
refused. An option that is null asks for nothing and is ignored. A removed field of an old file is ignored
when it is empty, and refused with `removed_api` when it is not.

### Segmented THM

`SegmentedTHM`, `THMExponentialTerminal` and `THMHyperbolicTerminal` are records of `decline`. The
continuous forecasts of `multiphase` take them, and `decline.forecast` does not.

## Promotion to stable

A function, method or option enters Wellkit from `wellkit-preview`, or directly, with its public
input and result types. Both evidence and API readiness must pass.

### Evidence

| Kind | Required evidence |
| --- | --- |
| Exact method | Original source, unit review, limit cases and one published solved case. For a simple definition such as a ratio, sum or calendar rule, a hand-worked case is enough with a source or a statement that Wellkit defines the method. |
| Correlation | The exact-method evidence plus the original data range and the behavior outside it. If the original is paywalled, use one published worked example and two independent reprints that agree, and state that the original was not read. |
| Numerical method | The exact-method evidence plus agreement with an analytic solution or a published table, with the measured error. |
| Project-defined rule | Field data. Without them the method waits in `wellkit-preview`. |

Standard methods do not require large datasets. A project-defined option or default of a standard
method is judged on its own.

### API readiness

The English specification cites the evidence and documents units,
assumptions, limits and uncertainty. The stable route accepts plain data
and returns deterministic, serializable results with diagnostics and a
versioned method contract. Methods are covered by their record's
Python API contract.

### Registry entry

Each public function has one entry in `src/wellkit/_registry.py`: the records it accepts and returns
and its contract number. The JSON codec, `wellkit.call`, the NumPy number boundary and the catalog
read it. Add a `stable(...)` entry, run `python docs/render_stability.py`, and add a request to
`tests/test_call.py` and a sample of each new record to `tests/test_serialization.py`.
