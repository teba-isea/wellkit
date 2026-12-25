# 5AB monthly history preparation

## Stable history

`wellkit.production_clock.prepare_monthly_history(reports, *, start, cutoff,
as_of=None)` is stable in Python and through `wellkit.call`. It is a method
defined by Wellkit, with no external source. It prepares one well and one
phase. Supply one volume unit throughout, such as STB or scf.

### Terms

- A **report** is `MonthlyReport(month, through, available_on, volume,
  active_days)`. `month` is the first day of the reported month.
- **Coverage** is the half-open interval from `month` to `through`. A report
  is **partial** when `through` precedes the first day of the next month.
- `volume` is the amount produced during coverage, in the supplied unit.
  `active_days` is on-stream time during coverage, in days, fractions
  allowed. Either can be `None` when unknown.
- `available_on` is the **release date**, on or after `through`.
- The **window** is `[start, cutoff)`. `start` is the first day of a month.
  `cutoff` is excluded and can fall inside a month.
- `as_of` is the last release date used, inclusive. It defaults to `cutoff`
  and cannot precede it. A later `as_of` requires `cutoff` on the first day
  of a month.
- A **row** is the part of one calendar month inside the window. There is one
  row for every month, including months without any report.

For each month the latest report released through `as_of` is used. Later
releases are ignored, and reports for months outside the window are ignored.
Two releases of one month on one date are ambiguous.

### Row values

Each `MonthlyHistoryRow` holds `month`, `calendar_days` (days of the month
inside the window), `elapsed_days` (days from `start` to the end of the row),
`reported_through`, `available_on`, `volume` and `active_days`. With L the
covered days, V the volume and A the active days:

- `calendar_rate` is V/L and `active_rate` is V/A for positive A, both in
  volume units per day.
- `availability` is the fraction A/L.
- `cumulative_active_days` is the sum of A from `start`. It is `None` from the
  first row without full coverage or without exposure.

The flags are independent. `closed` marks A equal to zero. `measured_zero`
marks V equal to zero. `missing_volume` and `missing_exposure` mark an unknown
V or A. `incomplete_coverage` marks L shorter than `calendar_days`, which
includes a month without a report. A positive V with zero A is rejected.

The midpoint ages are properties. `calendar_age_days` is `elapsed_days` minus
half of `calendar_days`. `productive_age_days` is `cumulative_active_days`
minus half of `active_days`, or `None` when the cumulative value is unknown.
`exclusion` is the first reason a row cannot serve as a positive measured
observation, in this order: `missing_report`, `closed`, `measured_zero`,
`incomplete_coverage`, `missing_volume`, `missing_exposure`. Otherwise it is
`None`. `restart` marks an eligible row that follows at least one excluded row
since an earlier eligible row.

Nothing is filled in. A month without data keeps `None` values. No volume is
extrapolated across a partial month.

### Holding out later months

To read measured months after an issue date, call the function again with
`start=cutoff`, `cutoff` set to the end of those months and `as_of` set to the
release date that applies. Ages, cumulative exposure and `restart` are local
to each call. Later releases cannot alter a history prepared at its own
`as_of`.

### Errors and uncertainty

`invalid_history` covers invalid dates and windows, invalid report data and a
release before its coverage ends. `conflicting_history` covers duplicate
releases, active days above the covered days and a positive volume with zero
active days. `numeric_range` covers unrepresentable numbers and rates.
`calendar_domain` covers a month at the end of the calendar. Volumes and
exposure carry the measurement uncertainty of the selected reports. The rates
are averages over coverage and do not locate production inside it.

## Interpolation

Filling short gaps is not in Wellkit: it is in the preview package,
[monthly interpolation](../preview/docs/monthly-interpolation.md).

## Relationship to statistical decline

For [5V](statistical-decline.md), call `fit_monthly` with original report
versions and the same training dates. Its calendar and productive clock choices,
age units, eligibility, and residual gap policy retain their own contracts.
Compare later measured rows with forecasts issued at cutoff. Future operating
inputs must be available at issue for a prospective comparison. History
estimates are scenario diagnostics and do not become measured reports for 5V
or verified productive starting ages for 5U.

The [independent evaluator](../evaluation/evaluate_monthly_history.py) checks
synthetic releases, leap-month interpolation, volume balance, exposure bounds,
and chronological isolation through the public API.

[interp]: https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/dca/timeseries.py#L292-L390
[clean]: https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/dca/adca/utils.py#L473-L556
[split]: https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/dca/adca/well.py#L390-L406
[cases]: https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/tests/dca/test_timeseries.py#L13-L80

## Baseline check

The wheel built from `439efbbd539a6a2a37c7e419f3bd79e75343ee2e`
passed the legacy control and the production-clock, statistical-decline,
and continuous-multiphase examples in an external Python 3.14 environment.
The full evaluator reached the legacy control and then failed because
`HistoryInterpolation` was absent.
