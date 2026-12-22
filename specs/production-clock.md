# 5U production clocks and availability

## History at issue date

`wellkit.production_clock.prepare_monthly_history` builds a single well and phase
series from explicit report versions. Supply one volume unit throughout, such as
STB or scf. `MonthlyReport(month, through, available_on, volume, active_days)`
covers the half-open interval from the first day of the month to `through`,
with release on `available_on` at or after `through`. Choose the latest
release through the inclusive issue date `cutoff`, independently for each
month, ignoring versions released later. Two versions for the same month and
release date are ambiguous. A missing month has a calendar row with unknown
observations. A partial report covers only its stated prefix. The history
window is `[start, cutoff)` with a first-of-month start.

For reported exposure length L in calendar days and on-stream time A in active
days, the calendar rate is V/L, the active rate is V/A for positive A, and the
observed availability is A/L. Supply fractional days for fractional exposure.
The output keeps supplied values, the reported end, and the issue-window length
and elapsed calendar days. It marks verified closure (A is zero), measured zero
(V is zero), missing volume, missing exposure and incomplete coverage
independently. A positive V with zero A is inconsistent. Cumulative active days
from start are unknown after any support gap or missing exposure. Missing
volumes alone do not prevent accumulating known exposure. No interpolation,
partial-month extrapolation, or fitting weights are produced.

## Forecast

The experimental 5T continuous oil and gas entry points accept an optional
`ForecastClock`. Omission preserves 5T. Select `calendar` or `productive`
for both the capacity curve and instantaneous ratios. Both use the same supplied
capacity units and no fit weights. Time is measured in days. The forecast begins
and ends at calendar month boundaries as in 5T. Use the existing scalar
availability for uniform operation, a complete set of `MonthlyAvailability`
values for uniform availability within each month, or half-open dated
`Interruption` intervals for binary off/on operation. Intervals must lie within
the forecast window, with adjacent but disjoint interruptions allowed. Dates
denote midnight boundaries with 24-hour days. Scheduled availability is
exclusive with any non-unit scalar.

Write u(t) for availability at calendar offset t and define
`x_calendar(t) = t` and `x_productive(t) = integral_0^t u(s) ds`. The age in
each model is its starting age plus the chosen offset. For calendar mode, use
the dated primary anchor or schedule start and the origin of each power ratio.
For productive mode, explicitly provide `primary_active_days` from the
primary anchor or schedule start, and `hydrocarbon_active_days` and
`water_active_days` from the respective power ratio origins when used.
Each prior active age lies between zero and its elapsed calendar age. Power
ratios still require strictly positive age. Constant ratios have no age.
Duong preserves its positive model reference age at its anchor. Late BDF
requires the starting active age to reach its declared minimum BDF age. For productive
schedules, date differences from the schedule start give knot ages in active
days and the reached age must lie within schedule coverage.

With capacity q and phase ratio R evaluated on the same selected offset x,
forecast volumes over a calendar interval are:

```text
V_primary = integral u(t) * q(age_q + x(t)) dt
V_secondary = integral u(t) * q(age_q + x(t)) * R(age_R + x(t)) dt
```

Use 5T gas and liquid units and its conversion for bbl/MMscf. In productive
mode the integral is directly against the active offset because dx = u(t) dt.
For calendar ageing an outage contributes no volume but advances both models.
For productive ageing both models pause and resume at the reached age.
At full availability the modes agree when starting ages match. Capacity
limits use the first crossing of the unmasked primary rate, even during
calendar-mode downtime. A crossing at a productive plateau belongs to its
earliest calendar offset. Threshold equality at the horizon reports both
causes. Temporary outages alone never cause a permanent stop. Calendar rows
before the first capacity stop retain the 5T full-month mean denominator and
per-phase forecast accumulations, including zero-delivery months.

Input errors use `WellkitError`. History uses `invalid_history` and
`conflicting_history`. Forecast clock metadata uses `invalid_clock`,
`invalid_clock_age`, `invalid_availability`, and `invalid_interruption`, in
addition to existing 5T error codes. Floating-point failures use
`numeric_range` or the 5T integration error. Calculations are deterministic
scenario predictions. Uniform availability cannot recover actual within-month
ordering. Restart transients, production overrides, future availability
uncertainty and statistical inference are outside this model.

## References and verification

The phase integrals extend [5T](multiphase-continuous.md). The clock comparison
uses the read-only 5K inventory at `a71c58a` (`research/5k-contracts.csv` and the Spanish issue-date study). Pinned Equinor
[clock code](https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/dca/adca/well.py#L989-L1042)
and [fit tests](https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/tests/adca/test_well.py#L385-L425)
switch period coordinates, rate normalization and exposure weights together.
Here the normalization and weights are independent of the clock. Pinned
pyResToolbox [forecast code](https://github.com/mwburgoyne/pyResToolbox/blob/575c783bfa78b4eb1beaefa352455a64d76a15d2/pyrestoolbox/dca/dca.py#L1478-L1568)
and [uptime test](https://github.com/mwburgoyne/pyResToolbox/blob/575c783bfa78b4eb1beaefa352455a64d76a15d2/pyrestoolbox/tests/test_dca.py#L724-L731)
scale capacity and cumulative by uptime on a fixed calendar grid. Its threshold
uses the effective sampled rate. The 5U integrals use the 5T capacity threshold
and explicitly model the timing of outages.

The standalone evaluator uses analytic exponential and linear-ratio
antiderivatives, calendar fixtures, and typed rejection cases through the
installed public API.

Before candidate edits, the normal wheel built from
`2a59a9d4cbd370e626aba59c6ec00680cad9af3e` ran the 5T continuous example
and rejected the evaluator in an external Python 3.14 environment with
exit status 1 and `ModuleNotFoundError: No module named 'wellkit.production_clock'`.
