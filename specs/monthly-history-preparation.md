# 5AB monthly history preparation

## Issue and validation windows

`wellkit.production_clock.prepare_monthly_windows` accepts the same
single-well, single-phase `MonthlyReport` versions as
[5U](production-clock.md). The training window is `[start, cutoff)`.
`cutoff` is also the inclusive training release date.

To request validation, supply both `validation_end` and `validation_as_of`.
The validation window is `[cutoff, validation_end)`. Both window boundaries
must be first-of-month dates and the validation release date must be on or
after `validation_end`. Without validation, training can end midmonth.
Each window selects the latest version for each of its months using its own
release date before interpreting volume, exposure, or coverage. Later
revisions to training months and validation reports cannot alter training.
Validation rows retain their selected observations and are never interpolated.
The caller supplies the dates and any interpolation policy.

The result has `training` and optional `validation` windows. A window exposes
`start`, `stop`, `as_of`, and chronological `rows`. Each row contains
`observed`, the unmodified 5U `HistoryRow` for that window. The window's
calendar includes leap days and missing months. Raw rates use the reported
support, including positive prefixes shorter than the row. A measured zero
volume and measured zero active days remain independent flags.

At the midpoint of a calendar row with length L and window-relative start
offset S, `calendar_age_days` is S + L/2. For a row with complete exposure,
`productive_age_days` is measured cumulative active days at row end minus
half the row's measured active days. A closure leaves productive age fixed.
An incomplete row or missing exposure makes the productive midpoint unknown
for that and all later rows in the same window. Both clocks originate at each
window's start. Validation ages are local diagnostics.

`exclusion` identifies the first reason a row cannot serve as a measured
positive log-rate observation. The order is `missing_report`, `closed`,
`measured_zero`, `incomplete_coverage`, `missing_volume`, and
`missing_exposure`. A missing productive age is orthogonal to these
exclusions. `restart` marks the first eligible measured row after at least
one excluded row since a previous eligible row in the same window. This marks
a residual break and leaves the clocks unchanged.

## Optional interpolation

Supply `HistoryInterpolation(max_gap_months, estimate_exposure=False)` for
training. The positive integer limit applies to each contiguous run of
eligible missing rows. Both adjacent anchors must be original, complete
monthly measurements with positive volume and exposure. A candidate needs
full-month report coverage and exactly one missing quantity. For missing
volume the measured active days must be positive. For missing exposure the
measured volume must be positive and `estimate_exposure` must be true.
Absent reports, partial months, closures, measured zeros and unselected
missing-exposure rows block interpolation across them. Estimates never supply
anchors.

Use actual calendar-day midpoints and the straight line between the anchors'
active-day rates. With calendar ages x and anchor rates q in volume units per
active day, the equations are

```text
w = (x - x_left) / (x_right - x_left)
q = (1 - w) * q_left + w * q_right
V_est = q * A_measured
A_est = V_measured / q
q_calendar = V / L
```

Equations for V and A follow the [5U normalization](production-clock.md).
The interpolation adapts the linear reconstruction of Equinor
[TimeSeriesInterpolator][interp] at `ec1e3bf`. Equinor iterates on
cumulative exposure midpoints and caps inferred exposure. This policy uses
calendar midpoints and rejects inferred active days outside the positive
row length. Equinor's [cleaning][clean] can treat zero as missing and its
[split][split] acts on the prepared series. Here the two release windows
precede interpolation and measured zeros stay in place. The [upstream
tests][cases] illustrate the differing interpolation grid, caps and edges.

A successful `HistoryEstimate` records `volume` and `active_days`, exactly
one of which is an estimate and the other is `None`. It also records
`calendar_rate`, `active_rate`, and the two `anchor_months`. Anchor release
dates are available in their original rows in the same window. Use
`interpolation_exclusion` to inspect an attempted repair without an estimate.
Reasons are `unbracketed`, `gap_too_long`, and `exposure_out_of_bounds`, in
that order. Validation, disabled interpolation and ineligible rows have no
interpolation exclusion. Invalid window and policy combinations raise
`invalid_history`. The existing report errors and `numeric_range` apply.

Rate times its denominator gives the measured or estimated volume on the
corresponding support, subject to floating-point rounding. Estimated volumes
are separate from measured totals. An exposure estimate stays outside the
measured clock and weights. Interpolation is a deterministic local scenario
for positive production and does not quantify uncertainty, resolve within-month
ordering, or identify operating events. Keep validation target months with
measured zero deliveries. Treat missing, incomplete, and revised target totals
according to the stated validation release date.

## Relationship to statistical decline

For [5V](statistical-decline.md), call `fit_monthly` with original report
versions and the same training dates. Its calendar and productive clock choices,
age units, eligibility, and residual gap policy retain their own contracts.
Use validation observations to compare with forecasts issued at cutoff.
Future operating inputs must be available at issue for a prospective
comparison. History estimates are scenario diagnostics and do not become
measured reports for 5V or verified productive starting ages for 5U.
Existing history and forecast entry points and stable JSON remain unchanged.

The independent evaluator checks synthetic releases, leap-month interpolation,
volume balance, exposure bounds, and chronological isolation through the public
API. Its legacy control exercises the original 5U entry point.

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
