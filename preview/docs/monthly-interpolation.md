# Filling short gaps in a monthly history

**Not in wellkit because** only one field has tested this rule. **It would come back with** the same test, with its rules fixed beforehand, on a second field with monthly volumes and days on production by well, under a licence that allows it.

The interpolation is a rule of Wellkit, so it needs [field data](../../docs/stability.md#evidence),
and only [one field](#field-evidence-for-interpolation) has tested it.
`wellkit_preview.production_clock.interpolate_monthly_history(rows, *, interpolation)` takes consecutive rows
from `prepare_monthly_history` and returns one `InterpolatedHistoryRow` for
each: `observed` (the unchanged row), `estimate` and
`interpolation_exclusion`. Prepare later
months in a separate call and leave them out of the interpolated rows.

Supply `HistoryInterpolation(max_gap_months, estimate_exposure=False)`. The
positive integer limit applies to each contiguous run of eligible missing
rows. Both adjacent anchors must be original, complete monthly measurements
with positive volume and exposure. A candidate needs full-month report
coverage and exactly one missing quantity. For missing volume the measured
active days must be positive. For missing exposure the measured volume must
be positive and `estimate_exposure` must be true. Absent reports, partial
months, closures, measured zeros and unselected missing-exposure rows block
interpolation across them. Estimates never supply anchors.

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

Equations for V and A follow the [5U normalization](../../specs/production-clock.md).
The interpolation adapts the linear reconstruction of Equinor
[TimeSeriesInterpolator][interp] at `ec1e3bf`. Equinor iterates on
cumulative exposure midpoints and caps inferred exposure. This policy uses
calendar midpoints and rejects inferred active days outside the positive
row length. Equinor's [cleaning][clean] can treat zero as missing and its
[split][split] acts on the prepared series. Here releases are selected
before interpolation and measured zeros stay in place. The [upstream
tests][cases] illustrate the differing interpolation grid, caps and edges.

A successful `HistoryEstimate` records `volume` and `active_days`, exactly
one of which is an estimate and the other is `None`. It also records
`calendar_rate`, `active_rate`, and the two `anchor_months`. Anchor release
dates are available in their original rows in the same window. Use
`interpolation_exclusion` to inspect an attempted repair without an estimate.
Reasons are `unbracketed`, `gap_too_long`, and `exposure_out_of_bounds`, in
that order. Ineligible rows have no interpolation exclusion. Rows that are not a
consecutive history and an invalid policy raise `invalid_history`, and
`numeric_range` applies.

Rate times its denominator gives the measured or estimated volume on the
corresponding support, subject to floating-point rounding. Estimated volumes
are separate from measured totals. An exposure estimate stays outside the
measured clock and weights. Interpolation is a deterministic local scenario
for positive production and does not quantify uncertainty, resolve within-month
ordering, or identify operating events. Keep validation target months with
measured zero deliveries. Treat missing, incomplete, and revised target totals
according to the stated release date.

## Field evidence for interpolation

On 2026-12-24 a trial outside this repository hid 172 months of six wellbores of the Volve field
and interpolated them. The median error was 4.4 % and the mean +3.8 %, and 90 % of the errors were
within 20.8 %. Repeating the last active rate had a median error of 10.1 %. The data are
[Equinor's](https://www.equinor.com/energy/volve-data-sharing), under its own open licence, and are
not in this repository.

**What is missing:** the same test, with its rules fixed beforehand, on a second field. It needs
monthly volumes and days on production by well, with a licence that allows it. The best candidate
found is the [MSEEL gas production data](https://edx.netl.doe.gov/dataset/mseel-mip-production). It
does not qualify yet:

- It gives no time on production. Counting days with gas cannot tell a closed day from lost data.
- Its page shows both "Creative Commons Attribution" and "License Not Specified".
- Its daily series have missing and repeated dates.
- The state's monthly volumes for the same wells disagree with it in some months and state no licence.

No test was run on it. The daily data of the UK regulator were not checked.

Example: [monthly_history.py](../examples/monthly_history.py).
