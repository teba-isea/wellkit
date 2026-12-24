# `wellkit.production`

Use [the multiphase module](multiphase.md) to compose associated
phases from the projected oil volumes.

## How much surface oil will a well produce after the cutoff?

`forecast_monthly(history, model, *, as_of, months, start=None) -> MonthlyForecast`
fits one explicit Arps model and integrates the fitted rate over future calendar months.

```python
from datetime import date
from wellkit import decline, production

history = [
    decline.MonthlyVolume(date(2024, 1, 1), 310),
    decline.MonthlyVolume(date(2024, 2, 1), 290),
    decline.MonthlyVolume(date(2024, 3, 1), 310),
    decline.MonthlyVolume(date(2024, 4, 1), 275),
]
result = production.forecast_monthly(
    history, decline.Exponential(), as_of=date(2024, 3, 31), months=2
)
assert result.excluded_months == (date(2024, 4, 1),)
assert result.forecast[-1].cumulative_bbl == 610
```

The synthetic history through March is exactly 10 bbl/d over 31, 29 and 31 days.
The April observation is held out. At constant rate the projection gives
300 bbl in April and 310 bbl in May. April's observed 275 bbl illustrates
the distinction between a projection and an observation.

- Supply complete calendar-month surface oil volumes in bbl, dated on the first day.
  Choose [Exponential, WeightedExponential, Hyperbolic or FreeB](decline.md#fit_monthly).
- `as_of` is a calendar month end. `start` is the optional first day of the fit
  window. The fit uses observations from that day through `as_of`, inclusive.
  Outside this window only record shape and month labels are checked. For a
  historical forecast use data and model settings available at that cutoff.
- `used_months` and `excluded_months` list the supplied month labels in chronological
  order. Missing months stay absent. Duplicate dates, partial months and measured
  zeros inside the fit window raise `wellkit.WellkitError`. The fit also enforces
  its model's observation count and identification limits. Use the
  [monthly rejection codes](decline.md#monthly-rejection-codes) to distinguish
  those failures from a calendar or numerical error.
- `fit` includes the fitted model and the sum of squared errors in bbl².
  `WeightedMonthlyFit` reports `weighted_sse_bbl2`. Inspect
  `fit.identification` for fixed models or `fit.free_b.b_interval` for FreeB.
- `forecast[0]` marks the cutoff with zero incremental and cumulative production.
  The next `months` rows contain full-month volume and cumulative volume since
  cutoff in bbl, and the instantaneous closing rate in bbl/d. A zero horizon
  returns only the cutoff row. Each interval needs a representable next day.
  The result labels these quantities with `volume_basis="surface"`,
  `volume_unit="bbl"` and `rate_unit="bbl/d"`.

## What the forecast cannot know about your months

A `MonthlyVolume` holds a month, a volume and `complete`. It holds no dates of coverage and no mark of how the volume was obtained.

- **A partial month.** `complete=True` is the default and your claim: nothing checks it, and a partial month passed as complete is fitted as a low month. If you know the dates each report covers, build the monthly rows with [`prepare_monthly_history`](production-clock.md) and pass `complete=not row.incomplete_coverage`. A `partial_month` refusal then tells you to leave that month out. A row with `missing_volume` has no volume to pass.
- **A shut-in month.** A measured zero inside the fit window raises `measured_zero`. The message does not name the month: list those inside your window with `[row.month for row in history if row.volume_bbl == 0 and row.month <= as_of]`, leaving out months before any `start` you pass. To fit what followed, pass `start` as the first day of the month after the last zero. That fit uses nothing before it. No `start` helps when the last month through `as_of` is zero.
- **An estimated month.** It is fitted like a measured one. Keep your own list of estimated months, compare it with `used_months`, and forecast again without them to see how much they decide. Missing months are allowed, and the fit still needs enough months to identify its model.

## How much does the last reported volume change the projection?

`compare_monthly(history, model, *, as_of, months, start=None) -> MonthlyComparison`
uses the same fit window and models as `forecast_monthly`. It returns three
projections from one fit. You choose how to use them.

```python
from datetime import date
from wellkit import decline, production

history = [
    decline.MonthlyVolume(date(2023, 8, 1), 405),
    decline.MonthlyVolume(date(2023, 10, 1), 180),
    decline.MonthlyVolume(date(2023, 12, 1), 120),
]
comparison = production.compare_monthly(
    history, decline.Exponential(), as_of=date(2024, 1, 31), months=1
)
print(comparison.last_observed.month, f"{comparison.last_residual_bbl:+.2f} bbl")
print(f"Scale {comparison.scale_factor:.2f}")
for row in comparison.rows:
    print(row.month_end, f"{row.fitted_bbl:.2f}", f"{row.rescaled_bbl:.2f}",
          f"{row.persistence_bbl:.2f}")
```

```text
2023-12-01 +20.00 bbl
Scale 1.20
2024-02-29 46.74 56.09 112.26
```

The last observation used in the fit is December's 120 bbl. The fitted
curve integrates to 100 bbl that month. January has no report and its
31 days still elapse. February has 29 days.

| Field | Meaning |
| --- | --- |
| `fitted` | Original `MonthlyForecast`, including the cutoff row, fit diagnostics and excluded dates |
| `last_observed`, `last_fitted_bbl` | Last `MonthlyVolume` used by the fit and the curve's integral for that same month |
| `last_residual_bbl` | Observed minus fitted bbl, positive when the fit is low |
| `scale_factor` | Observed divided by fitted volume, dimensionless |
| `rows` | Tuple of `MonthlyComparisonRow` for the projected months only, empty for a zero horizon |

Each row gives `month_end` and three surface oil volumes in bbl.
`fitted_bbl` copies the original forecast. `rescaled_bbl` integrates the
curve after [matching its last observed monthly total](decline.md#re-anchoring-and-scaling)
while preserving the decline shape. `persistence_bbl` carries the last
observed calendar-day average forward, here 120 × 29 / 31 bbl.

Check the age of the observation and whether downtime affected it.
The residual describes a month included in the fit. The spread between
scenarios has no calibrated probability or coverage. To assess predictive
skill, score later measurements that were unavailable at the cutoff.

All three scenarios must be calculable. A nonpositive or nonfinite fitted
reference volume or scale factor raises `WellkitError` with `numeric_range`,
even with a zero horizon. Each projection must also stay finite and positive.
An extreme extrapolation can round a positive Arps integral to zero. The
comparison rejects it with `numeric_range`. `forecast_monthly` remains
available independently and can return that rounded zero.
[Equations, assumptions and analytical controls](../../specs/monthly-comparison.md)

## Keep a reference when the fit fails

`compare_monthly_or_persistence(history, model, *, as_of, months, start=None) -> MonthlyComparison | PersistenceOnly`

Use this call when a batch should keep a reference for a well whose model
cannot be fitted. A successful call to `compare_monthly` gives the same
`MonthlyComparison` here. Check the type before reading any curve fields.

```python
from datetime import date
from wellkit import decline, production

history = [
    decline.MonthlyVolume(date(2023, 11, 1), 0),
    decline.MonthlyVolume(date(2023, 12, 1), 310),
]
result = production.compare_monthly_or_persistence(
    history, decline.Exponential(), as_of=date(2024, 1, 31), months=2
)
if isinstance(result, production.PersistenceOnly):
    print(result.fit_error_code, result.review_required)
    print(result.last_observed.month, result.months_since_last_observation)
for row in result.rows:
    print(row.month_end, row.persistence_bbl)
```

November's zero prevents the fit. December is the last observation, one
calendar month before `as_of`. The reference carries 310 / 31 = 10 bbl/d
into February and March, giving 290 and 310 bbl. January stays missing.

`PersistenceOnly` retains `as_of`, `last_observed`, `months_since_last_observation`
and the original [fit rejection code](decline.md#monthly-rejection-codes)
in `fit_error_code`. Each `PersistenceRow` holds just `month_end` and
`persistence_bbl`. The volume basis is `surface` and the unit is `bbl`.
With `months=0`, `rows` is empty and the rejection remains visible.

`review_required` is always true on this result. A recorded zero in the
last month gives a zero reference. Check downtime, reporting gaps and
changes in operations. A reference based on reported totals cannot tell
you what the well could produce under different operating conditions.

An empty window, malformed input or invalid model still raises `WellkitError`.
A numerical rejection during fitting can leave a valid reference. Failure
to project or rescale an accepted fit, or to represent the persistence
volume itself, still raises an error. Use `compare_monthly` when you
require all three scenarios.

## Check the result before use

1. If you specify `start`, count the months from that date up to the first
   used month, excluding the first observation. Then count calendar months
   from the first through the last used month and subtract the number of used months.
   This counts internal gaps. Check the months from the last used month to
   `as_of` separately. For example, observations ending in June 2023 with a
   June 2028 cutoff leave 60 months without measurements, even if
   `excluded_months` is empty. The [runnable example](../../examples/production_forecast.py)
   computes all three counts. Its requested window starts in December 2023,
   a month before the first report.
2. For a fixed exponent, `zero_boundary` means that the best allowed nominal
   decline is zero. Both a constant rate and a rising series can lead to this
   result because D cannot be negative. Review recent operations and residuals.
   An interior optimum does not establish a flow regime either. The FreeB
   interval describes b under an independent equal-variance error model. Neither
   diagnostic quantifies uncertainty in future volumes.
3. Compare like periods. April's predicted minus observed volume is
   300 − 275 = +25 bbl. One held-out month cannot establish predictive skill.
   Use [rolling forecasting origins](https://otexts.com/fpptr/tscv.html) and
   reserve observations for evaluation after choosing the model and window.
   Keep the forecast cutoffs fixed across methods when reports are delayed
   or missing.

The [own-data guide](../arps-monthly.md) uses a documented restart to set
`start` and exports the projected months to JSON.

The workflow composes the existing [monthly fit](../../specs/arps-monthly.md),
[fixed-b fit](../../specs/arps-general-fit.md), [free-b fit](../../specs/arps-free-b.md)
and [integrated curves](../../specs/arps-general.md).
[Arps (1945), Analysis of Decline Curves](https://doi.org/10.2118/945228-G)
· [Runnable example](../../examples/production_forecast.py)

## Choose an explicit method

### Calendar-rate persistence

`persist_monthly(history, *, as_of, months, start=None) -> PersistenceForecast`
carries the latest complete observed volume divided by its calendar days into
each future month. The result exposes `last_observed`,
`months_since_last_observation` and `rows`. One record is sufficient. A
reported zero produces a zero projection. Review gaps and downtime before use.

### Recency-weighted exponential

Pass `decline.WeightedExponential(half_life_months=12)` to the same fitting and
comparison calls. A 12-month separation halves the influence of the older
record on the least-squares objective. Choose the half-life before testing.
Each comparison keeps the weighted fit, its re-anchored alternative and
persistence available for review.

### Operating-hours scenario

`forecast_monthly_with_availability(history, *, as_of, months, future_fraction,
start=None) -> AvailabilityForecast` accepts
`AvailabilityVolume(observation=MonthlyVolume(...), on_stream_hours=...)`
records. It fits an exponential to full-availability equivalent volumes.
`None` hours and zero-hours zero-volume months are listed in `omitted_months`.
`full_availability` contains the fit and projection of those equivalents. Read
`rows` for the scenario volumes under the declared future fraction in [0, 1].
The adjustment assumes that volume scales with on-stream hours. It carries no
estimate of productivity under a different lift setting or drawdown.

### Recent rates with external coefficients

`project_monthly_from_recent_rates(previous, latest, *, last_on_stream_fraction,
coefficients) -> tuple[ScenarioVolume, ...]` uses two consecutive complete
months. The last month end is the cutoff. Each triple in `coefficients`
weights the latest calendar rate, the previous rate times the latest active
fraction, and the previous rate times the complement of that fraction.
Provide one triple per forecast month. The package provides the equation so
you can use independently calibrated coefficients with your own data.

### Intervals from expired forecasts

`volume_prediction_interval(calibration, *, forecast_bbl, scale_bbl, coverage)
-> VolumeInterval` takes `VolumeCalibration(forecast_bbl, observed_bbl,
scale_bbl)` records for a single comparable target. Build each record using a
forecast already made and its later observation. Choose the scale using
information available at the forecast cutoff. Use e.g. `coverage=0.8`. The interval uses
two signed-error ranks and needs at least nine records at this level. It returns
`lower_bbl`, `upper_bbl`, `nominal_coverage`, `observations` and
`tail_rank`. Aggregate each forecast and observation to the desired horizon
before calibrating an interval for the horizon total. Check coverage and width
on a separate sample that reflects the intended forecasting conditions.

[Runnable synthetic example](../../examples/production_methods.py) ·
[Equations and rejection codes](../../specs/monthly-forecast-methods.md) ·
[Method selection guide](../production-methods.md)

## Fit monthly average rates with independent curve and objective settings

`forecast_monthly_modular(history, model, *, as_of, months, objective=None,
window=None, zeros=None, fallback="raise", max_nfev=None)` fits midpoint
rates and integrates the curve over complete calendar months after `as_of`.
The input uses complete calendar-month surface oil volumes in bbl, labeled
by month start. The cutoff is a month end.

**This experimental function is deprecated.** The next minor release removes it with its records. Use
[`forecast_monthly_with_fallback`](#monthly-forecast-with-fallback), which fixes these choices.

Choose `MonthlyExponential(q0_bounds_bbl_day=..., decline_bounds_per_day=...)`
or `MonthlyTHM(q0_bounds_bbl_day=..., annual_secant_bounds=...,
final_b_bounds=..., telf_bounds_days=...)`. Every bound is a pair of finite
values in the parameter's units. For THM, annual secant decline is a
fraction strictly between zero and one.

- `MonthlyObjective` defaults to ordinary least squares on linear rate
  residuals. Choose `loss="soft_l1"` with a positive `scale`, expressed in
  bbl/d for linear residuals or dimensionless for log residuals. Choose
  `residual="log"` with an explicit nonnegative `log_offset_bbl_day`.
- `MonthlyWindow` defaults to the available prefix through the cutoff.
  `mode="manual"` takes first-of-month `start` inclusive and `stop`
  exclusive. `mode="first_peak"` starts at the earliest highest positive
  calendar-average rate. The default requires contiguous selected history.
  Otherwise the code is `missing_month` and the message states how many
  months are missing.
  Set `MonthlyTHM(..., gaps="skip")` to fit available selected observations
  at their original calendar-midpoint distances. Missing months add no
  residuals, including at manual window endpoints. Their days still count as
  elapsed time, so a shut-in is read as decline. Read
  [what skipping gaps did to the error](#what-skipping-missing-months-does).
  `excluded_months` records the months removed by peak selection.
  `months_since_last_observation` reports how old the last selected
  measurement is relative to the cutoff.
- The default zero policy retains measured zeros. Set `zeros="reject"`
  to reject them. A log objective with zero offset requires positive rates.
- `THMRecipeP(seed=20261220, perturbation_stddev=1e-6)` fixes the model
  bounds, window, objective and zero handling according to the [scientific
  contract](../../specs/monthly-segmented-thm.md#recipe-p). Set the
  perturbation standard deviation to zero to omit the draw.
- Each forecast row represents one complete forecast month. The cumulative
  column is the running sum across the requested forecast months.
  `origin_month` plus `origin_offset_days` locates model age zero.
  `midpoint_days` gives the observed ages relative to that origin.
- `fit` reports the parameter values, active bounds, cost, residuals,
  optimality, solver status, evaluation count and dependency versions.
  Recipe residuals are computed against the perturbed rates.
- `fallback="persistence"` can replace the whole horizon after a fit
  failure or a nonrepresentable projection. Inspect `status`,
  `failure_code` and `failure_message` and use `last_observed` to verify
  the source rate. The default propagates the failure as `WellkitError`.
  An invalid request remains an error.

Install Wellkit normally to get the optimizer dependencies. NumPy and
SciPy are loaded on the first solve. See the [synthetic example](../../examples/monthly_segmented_thm.py).

## Monthly forecast with fallback

`forecast_monthly_with_fallback(history, *, as_of, months, method="recommended") -> MonthlyFallbackForecast`
fits a decline curve. When Recipe P refuses the fit, it issues a fallback that fits
nothing: an assumed decline if at least three reported months through `as_of` have positive
volumes. It repeats the last rate if there are fewer positive months or if the
assumed decline runs outside the numeric range. Invalid input raises.

The function is stable with `method="recommended"` and `"lease_scaled"`, and so is every field of its result.
[`wellkit.call`](serialization.md#call-with-json-values) offers it with those two methods.

```python
from datetime import date

from wellkit import decline, dumps, loads, production

rates = [90, 88, 86, 84, 82, 80, 78, 30]
history = [decline.MonthlyVolume(date(2024, month, 1), rate * 30) for month, rate in enumerate(rates, 1)]
result = production.forecast_monthly_with_fallback(history, as_of=date(2024, 8, 31), months=6)
assert (result.method, result.source) == ("lease_scaled", "fit")
assert result.diagnostics == ("last_month_low",)
assert loads(dumps(result)) == result
```

Read `source` first. `fit` is one fitted curve, `average` is the mean of a curve and a
fallback, and `assumed_decline` and `last_rate` fit nothing. `fit_failure_code` and
`fit_failure_message` then give the fit refusal. `forecast` holds month ends and surface bbl.

`diagnostics` names reasons to doubt the answer. No code changes a volume.

| Code | What it means | What to do |
| --- | --- | --- |
| `last_report_zero` | The last reported volume is zero. The forecast can still be positive | Check whether the well is shut in before you add it to a total |
| `last_month_low` | The last daily rate is under the median of up to six reports before it, divided by 1.5 | Check whether that month is partial. If it is, leave it out. [`MonthlyReport.through`](production-clock.md#monthly-history) records how far a report covers its month |
| `last_report_old` | The last report is more than two months before `as_of` | Look for newer reports. No separate error is known for this delay |
| `beyond_tested_horizon` | You asked for more than six months | Treat it as untested. Expect a low total at long horizons. [What was measured](../production-methods.md#longer-horizons) |
| `kept_fixed_fit` | The lease-scaled fit failed and Recipe P supplied the curve | Check the well's rates. That curve can only start between 10 and 10,000 bbl/d, so it can be far off for a smaller or larger well |

An empty tuple does not mean that the forecast is accurate. [Exact rules and evidence](../../specs/monthly-assumed-decline.md#diagnostics).

`curve_parameters` and `parameters_at_bound` describe the fitted curve only, and are empty without one.
`annual_secant` sets the initial decline and is [not the loss of the first year](../../specs/monthly-assumed-decline.md#output).
In an average the curve is one of two parts, so its parameters do not reproduce the volumes. A
parameter on a limit was set by Wellkit's range and not by the data.

The result does not tell you how wrong the forecast can be, whether the well will keep
producing, or why its rate changed. It does not forecast added wells.

What is known about its error comes from one sealed test, on Texas oil leases, six months ahead:

- The median error was 31.8 %, over the 21,293 leases that produced oil. The total over all 26,855 leases was
  8.0 % below reported production.
- Under 1 bbl/d the median error was 74.9 %.
- Beyond six months the error grows and the evidence is only exploratory.
- It covers oil only. No gas or offshore well was tested.
- There is no range of error to offer.

The fields can be [saved as JSON](serialization.md) and load equal. `detail` and
`kept_fixed_fit_reason` are experimental Python members and stay out. The function always sets `detail`, so
`None` means that the result was loaded from JSON. `detail` is deprecated, and the next minor release removes it.
Results pickled with 0.7.0 do not load. Run the forecast again.

The function moves to the fallback
on `missing_month`, and `fit_failure_message` states how many months are missing.
The code in the next section instead attempts a second fit that skips gaps, which
gives more fits but [not reliably a lower error](#what-skipping-missing-months-does). [Policy contract](../../specs/monthly-assumed-decline.md#monthly-forecast-with-fallback).

`method` chooses the calculation and the bounds of the fitted starting rate:

| `method` | Use it for | Bounds |
| --- | --- | --- |
| `"recommended"` (default) | New forecasts. It is `"lease_scaled"` today. A minor release may move it to a better method, with a changelog entry | Those of the method it names |
| `"lease_scaled"` | The same calculation in every release | 0.01 to 10 times the highest reported monthly calendar-day rate through `as_of` |
| `"average"`, deprecated | Up to six months | Those of `"lease_scaled"`, for the curve that it averages |
| `"auto"`, deprecated, the default in 0.7.0 | Repeating earlier forecasts | `"lease_scaled"` if any reported month through `as_of` averages over 10,000 bbl/d across its calendar days, otherwise `"fixed"` |
| `"fixed"`, deprecated | Repeating Recipe P | 10 to 10,000 bbl/d |

`result.method` names the method used, never `"recommended"` or `"auto"`.
The deprecated methods are experimental. They emit a `DeprecationWarning`, `wellkit.call` refuses them with
`experimental_operation`, and the next minor release removes them. The same holds for the former
option `starting_rate_range`, which takes the last four names. The former members `fitted`,
`starting_rate_range` and `notice` of the result warn too.

`"average"` is the mean of the `"lease_scaled"` curve and the fallback, month by month.
**It is not a decline curve** and has no ultimate recovery of its own.
`detail` is then an `AverageParts` record with the two forecasts in `fit` and `fallback`.
Each is a complete result with its own `source`, `forecast` and `detail`.
A refused fit leaves nothing to average, so the fallback supplies the volumes.

The fixed range cannot start a curve above 10,000 bbl/d, so its forecast
of a larger well can be far too low or too high. `"auto"` changes only wells that have reported more than that. A
well at exactly 10,000 bbl/d keeps the fixed range.

The lease-scaled range always runs the fixed policy first, and a refused fixed fit
goes to the fallback. A successful one triggers a second solve of up to 400
evaluations, without Recipe P's small random perturbation. If the second fit
fails, the fixed fit supplies the curve, `diagnostics` has `kept_fixed_fit` and
`kept_fixed_fit_reason` explains why.

If you calibrated `volume_prediction_interval` with past forecasts of one choice, those
errors do not describe another choice. Pass the one you calibrated with or rebuild
the calibration.

Read [what was measured and what is not proved](../production-methods.md#which-monthly-forecast-to-use)
before you use the default.

## Forecast after a recent jump when the fit is refused

`forecast_monthly_assumed_decline(history, *, as_of, months,
first_year_loss=0.65, b=1.0, base_months=12) -> AssumedDeclineForecast` is an
experimental fallback, not a fitted curve. **It is deprecated, and so is `forecast_monthly_modular`.** The
next minor release removes both, with their records. `forecast_monthly_with_fallback` keeps the same
fit and the same assumed decline with fixed settings. It keeps the earlier base rate flat
and assumes that the part of the last rate above the base declines from the
peak month.

Use the fit when it succeeds. Use this forecast only when the fit is refused
and the history has at least three positive months. With fewer, repeat the last
rate.

```python
from wellkit import WellkitError, production

REFUSED = {"insufficient_data", "fit_failed", "numeric_range", "missing_month"}
RECIPE = {"model": production.THMRecipeP(seed=20261220, perturbation_stddev=1e-6)}
# The recipe's bounds, objective and window, with missing months skipped.
SKIP_GAPS = {
    "model": production.MonthlyTHM(
        q0_bounds_bbl_day=(10, 10000), annual_secant_bounds=(1e-6, 0.8),
        final_b_bounds=(0.5, 1.5), telf_bounds_days=(5, 50), gaps="skip",
    ),
    "objective": production.MonthlyObjective(
        residual="log", loss="soft_l1", scale=0.35, log_offset_bbl_day=1e-6,
    ),
    "window": production.MonthlyWindow(mode="first_peak"),
}


def forecast(history, *, as_of, months):
    history = tuple(history)
    for fit in (RECIPE, SKIP_GAPS):
        try:
            return production.forecast_monthly_modular(history, **fit, as_of=as_of, months=months)
        except WellkitError as error:
            if error.code not in REFUSED:
                raise
    positive = sum(row.volume_bbl > 0 for row in history if row.month <= as_of)
    if positive < 3:
        return production.persist_monthly(history, as_of=as_of, months=months)
    return production.forecast_monthly_assumed_decline(history, as_of=as_of, months=months)
```

The second fit handles a gap after the peak, which Recipe P refuses with
`missing_month`. The bounds in `SKIP_GAPS` are the recipe's. They are not a
recommendation, so choose bounds for your own wells. The assumed decline runs
only when both fits are refused. An invalid history still raises `WellkitError`.
Leave `fallback` at its default, because `fallback="persistence"` repeats the
last rate instead of raising the refusal.

Before you copy the second fit, read
[what skipping missing months did to the error](#what-skipping-missing-months-does).
The evidence is exploratory and shows no reliable gain.

`as_of` selects production months. The function does not know when a volume was
published or revised. For a historical forecast, supply only the volumes and
revisions available at that cutoff.

| Parameter | Default | Range | Meaning |
| --- | --- | --- | --- |
| `first_year_loss` | 0.65 | Between 0 and 1, both excluded | Fraction of the excess lost one year after the peak month |
| `b` | 1 | 0 to 1 | Arps exponent of the excess. 1 is harmonic and 0 is exponential |
| `base_months` | 12 | Integer, at least 1 | Reported months before the peak that set the base |

The 0.65 is the middle of the 60 to 70 % first-year decline that
[EIA reported for Eagle Ford wells](https://www.eia.gov/todayinenergy/detail.php?id=18171)
in 2014. It was not tuned. Change it when you have evidence from comparable wells.

Read `peak_month`, `base_rate_bbl_day`, `base_used_months` and
`excess_rate_bbl_day` before you use `forecast`. When the last rate is at or
below the base, `status` is `persistence`, `reason` is
`last_rate_at_or_below_base` and the forecast repeats the last rate.

These figures were measured on Texas leases in the lab. They cover requests
where Wellkit's four-curve rule failed and the lease had at least three positive
months. They come from the half of the operators kept for confirmation, after
the rule was chosen on the other half. The error is total absolute error divided
by oil produced, with leases weighted to their natural mix. Failures of
`THMRecipeP` were not measured.

| Forecast | Error at 6 months | Error at 12 months |
| --- | ---: | ---: |
| Repeat the last rate | 0.70 | 0.82 |
| Assumed decline | 0.38 | 0.46 |

Three limits remain:

- Nobody checked what caused the jumps. A workover or a return to production may
  not follow the assumed decline.
- The first-year loss comes from one shale play.
- A fit can succeed on very few points after a jump and still be poor. Leases
  with a jump and a successful fit had an error of 0.62 at 6 months and 0.72 at
  12. This forecast does not correct it.

### What skipping missing months does

Exploratory: these figures come from data that had already been seen, so they
prove nothing about other wells. In two sets of onshore wells in Brazil, the second
fit gave many more wells a curve of their own. In the later set, fitted forecasts
rose from 62 % to 94 % of the 6-month requests. The error did not reliably
fall. This is the total absolute error divided by the oil produced, over the
requests refused for a missing month:

| Forecast | Earlier set, 6 months | Earlier set, 12 months | Later set, 6 months | Later set, 12 months |
| --- | ---: | ---: | ---: | ---: |
| Fallback after the refusal | 52.4 % | 56.4 % | 48.5 % | 50.8 % |
| Second fit that skips gaps | 56.9 % | 61.3 % | 49.7 % | 50.7 % |

A list of monthly volumes cannot tell a shut-in from a month that was produced but
not reported. The second fit counts the missing days as decline, which is wrong for a
well that was shut in. Use it only when you know that the missing months
were produced. Otherwise prefer `forecast_monthly_with_fallback`, which does not skip
gaps.

[Runnable synthetic example](../../examples/recent_jump_forecast.py) ·
[Rule, cases and rejection codes](../../specs/monthly-assumed-decline.md)
