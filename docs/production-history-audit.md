# Monthly production history audit

`production.audit_monthly_history(history, *, as_of, start=None, volume_basis,
volume_unit)` returns a frozen `MonthlyHistoryAudit` with a row for each
calendar month in the requested window. Run it on a single well's
snapshot of reports available at the cutoff. The audit preserves the
observations and supports the [calendar-rate persistence reference](python-api/production.md#calendar-rate-persistence).
It makes no forecast, fit, imputation or inference about shutdowns or restarts.
The audit function and result records are available through the Python API.

## Input and calendar window

Declare `volume_basis="surface"` and `volume_unit="bbl"` explicitly. The
audit performs no conversion and relies on your unit declaration. Supply a
finite iterable of `AvailabilityVolume(observation, on_stream_hours)`
records, in any order. Each selected observation is a `decline.MonthlyVolume`
with a first-of-month label, `complete=True` and finite, nonnegative oil
volume. Hours are `None` if unknown, or a finite number from zero through
24 times the length of the month. Use finite binary64 floats or integers
whose conversion to binary64 is finite. Booleans are excluded.

`as_of` must be a month end with a representable next day. `start` is an
optional, inclusive first of a month no later than `as_of`. Dates must be
exact `datetime.date` objects. The audit uses Gregorian calendar days of
24 hours each. With no explicit start, it validates all reports through the
cutoff and begins the ledger at the first selected report. Earlier coverage
is unknown. With an explicit start, the ledger begins there even if no
report exists for that month. The audit consumes the iterable in input
order once. Outside the window it checks record types and month labels,
and keeps only the sorted labels, including repeats, in `excluded_before`
and `excluded_after`. At least one report must fall inside the window.

## Monthly measurements and rates

Each frozen `MonthlyHistoryAuditRow` carries `month`, `calendar_days`,
original `volume_bbl` and `on_stream_hours`, `measured_zero`, and
`exposure`. For a report of V bbl in a month of L days, the calendar rate
is V/L bbl/d. For h positive active hours, the producing rate is
V/(h/24) bbl per 24 active hours and the full-month equivalent is
V/(h/(24L)) bbl. These follow from volume balance, V = (V/L)L =
(V/(h/24))(h/24). The Equinor report's time-series preprocessing section
defines producing rates as production divided by time on. Wellkit keeps
the ledger on calendar time. [Equinor DCA technical report](https://equinor.github.io/decline-curve-analysis/dca_report.html#time-series-preprocessing) ·
[Wellkit monthly forecast equations](../specs/monthly-forecast-methods.md#availability-scenario)

| Exposure | Evidence | Calendar rate | Producing rate and equivalent | `availability_omission_reason` |
| --- | --- | --- | --- | --- |
| `missing` | No report | `None` | `None` | `missing_month` |
| `unknown` | Report with `None` hours | V/L | `None` | `unknown_hours` |
| `off` | Zero hours and zero oil | 0 | `None` | `zero_hours` |
| `active` | Positive hours | V/L | Calculated, including zero for zero oil | `None` |

The output names are `calendar_rate_bbl_day`, `producing_rate_bbl_day`
and `equivalent_bbl`. The calculations use the exact value of each integer
and the represented binary64 value of each float. Each result rounds once,
to nearest binary64 with ties to even. An equivalent assumes that the
observed operating hours are representative of the full month. Keep it
separate from measured oil when reconciling totals. No uncertainty band
follows from these identities. Log accuracy, timing within the month and
conditions during inactive hours are outside the data supplied to the audit.
Missing reports have `None` for all measurements and `measured_zero`.
Either sign of a reported zero sets `measured_zero=True`, and the original
volume and hours retain their signs. An active zero has a calculable
equivalent and still cannot enter a positive-only fit.

## Review and persistence

`rows` is an ascending tuple. The report retains `as_of`,
`requested_start`, `effective_start`, and the fixed labels
`volume_basis="surface"`, `volume_unit="bbl"` and `rate_unit="bbl/d"`.
`leading_missing`, `internal_missing` and `trailing_missing` count gaps
before, between and after reports. Only the latest report sets
`used_for_persistence=True`. The audit returns its original `MonthlyVolume`
as `last_observed` and its age in calendar months as
`months_since_last_observation`, equal to `trailing_missing`.
This applies even if the latest report has zero oil or unknown hours.

`review_required` is true if any row has a `review_reasons` entry.
`missing_month` marks a gap, `measured_zero` marks a reported zero, and
`limited_hours` marks known hours below the full month, including zero
hours. Multiple reasons are kept in that order. Unknown hours alone leave
the review flag false. No staleness threshold or automatic window reset
applies. A zero-hours record documents exposure. Keep event dates, causes,
data vintage and the original log with your snapshot.

Call `persist_monthly` separately with the original observations, start and
cutoff. For a future month of J days, legacy persistence multiplies the
latest volume by the rounded ratio J/L. The audit's rounded daily rate
and the producing rate serve as diagnostics. Extreme inputs may be valid
for persistence while a derived audit quantity is out of range.

## Rejections and verification

The audit fails as a whole with `WellkitError`. `field` identifies the
offending field or derived quantity. A row error includes its zero-based
input index as `context["index"]`. The declarations and window are checked
first. For each row the checks proceed from record type and label to
selection. Selected rows are checked for duplicates, completeness, volume
and hours in that order. Positive oil with zero operating hours is invalid.

The [error codes](python-api/error-codes.md) are `invalid_unit`,
`invalid_month`, `calendar_domain`, `invalid_window`, `invalid_observation`,
`duplicate_month`, `partial_month`, `invalid_volume`, `invalid_availability`,
`insufficient_data` and `numeric_range`. The last code covers overflow of a
derived value or a positive derived value that rounds to zero.

Run [the independent evaluator](../evaluation/evaluate_monthly_history_audit.py)
with the wheel installed outside the checkout. Its synthetic expectations
cover the monthly ledger and conservation. Its separate persistence grid
compares 96 cases against both the legacy two-step calculation and the
exact rational reference VJ/L. The relative error bound on this normal,
finite grid is 3 × 2⁻⁵³ with zero absolute allowance. Each of the two
roundings contributes relative error at most 2⁻⁵³ on this grid.
The [integer rounding checks](../evaluation/test_monthly_history_integer_rounding.py)
exercise exact integer inputs around 2⁵³ and the binary64 overflow boundary.
