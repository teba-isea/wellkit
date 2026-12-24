# Declared interval history

This operation is stable in Python and JSON. Wellkit defines the release
selection and age conventions on the explicit reporting grid.

Use `wellkit.production_clock.prepare_interval_history(reports, periods=..., start=..., cutoff=...)`
for one well on an explicit calendar grid. Supply ordered, adjacent
`wellkit.series.Period` values that partition `[start, cutoff)`. Use Gregorian
dates and half-open periods. Declare a period even when its report is missing.
A short period, such as a partial calendar month, is complete when a report
covers it exactly.

An `IntervalReport(start, stop, available_on, volume, active_days)` supplies
surface liquid volume and producing exposure for one whole period. Use bbl
for oil volume and days for exposure. Volume and exposure must be finite and
nonnegative when supplied. Use `None` for an unknown value. Exposure can be
fractional and cannot exceed the period length. Zero exposure with positive
volume is inconsistent.

Discard releases after `as_of` before matching reports. `as_of` is a date on or
after cutoff and defaults to cutoff. Ignore reports wholly
outside the declared history. Each other report must match both edges of a
declared period. The latest release through `as_of` wins. Duplicate release
dates for a period conflict. The selected release cannot precede the period
stop. To switch from daily reports to a monthly total, supply the period
grid and the corresponding reports for that aggregation.

Each `IntervalHistoryRow` preserves its period, selected release, observed
values and exclusion reason. For period length L, volume V and exposure A,
calendar rate is V/L, active rate is V/A for positive A, and availability is
A/L. Ages are in days. Calendar age is the period midpoint measured from
`start`. Productive age is cumulative active days through the period minus
A/2. An interval with unknown exposure makes cumulative and productive age
unknown from that interval onward. The first applicable exclusion is
`missing_report`, `closed`, `measured_zero`, `missing_volume`, or
`missing_exposure`.

The rates describe averages over their reported support. Exposure alone
does not locate production within the period. The API makes no inference
about missing reports or within-period operations. Volumes and exposure come
from the selected report and carry its measurement uncertainty. Normalized
rates have units of supplied volume per day, and availability is dimensionless.

`invalid_history` covers invalid dates, a grid that does not partition the
window, invalid report data, a report that does not match a period, and
a selected release before its period ends. `conflicting_history` covers
duplicate releases, exposure exceeding the period length, and positive volume
with zero exposure. `numeric_range` covers unrepresentable numeric inputs
or normalized rates.

The installed-package [expectation](../evaluation/evaluate_interval_history.py)
checks that 1,500 bbl in 15 active days from January 17 through February 1
exclusive gives 100 bbl/day at age 7.5 days.
