# `wellkit.decline`

Fit decline curves to monthly volumes, dated rates or rate–cumulative pairs, project any curve onto calendar month ends, and cut a projection at rate, time or volume limits.

```python
from wellkit import decline
```

All dates are `datetime.date` values without a time. Rates are instantaneous surface rates in bbl/day at the start of a calendar day. Monthly volumes are full-calendar-month integrals in bbl. Nominal declines are fractional per day. Every rejection raises `wellkit.WellkitError`; its `code` comes from the [stable error-code catalog](error-codes.md).

The specifications linked in each section give the equations, sources and validation cases.

The [API stability policy](../stability.md#removed-api) lists what this module no longer has.

## Records

**Inputs**

| Record | Fields | Meaning |
| --- | --- | --- |
| `MonthlyVolume` | `month: date`, `volume_bbl: float`, `complete: bool = True` | Volume produced in one calendar month. `month` is the first day. Monthly fits reject partial months and measured zeros inside the selected window. |
| `RatePoint` | `at: date`, `rate_bbl_day: float` | Instantaneous rate at the start of `at`. Not a monthly average. |
| `CumulativePoint` | `cumulative_bbl: float`, `rate_bbl_day: float` | Instantaneous rate when cumulative production reached `cumulative_bbl`. |

**Curves.** Every curve has `rate(at) -> bbl/day` and `volume(start, stop) -> bbl` over the half-open day interval `[start, stop)`. Any curve can go to `forecast`.

| Curve | Fields | Domain |
| --- | --- | --- |
| `Arps` | `anchor`, `q0_bbl_day`, `decline_per_day`, `b` | `q0 > 0`, `D >= 0`, `0 <= b <= 1`. `b = 0` is exponential, `b = 1` harmonic. Evaluates on or after `anchor`. [Spec](../../specs/arps-general.md) |
| `Duong` | `origin`, `anchor`, `q_anchor_bbl_day`, `a`, `m` | Age counts days from `origin`. `anchor > origin`, `a > 0`, `m > 1`. [Spec](../../specs/duong.md) |
| `SEPD` | `anchor`, `q0_bbl_day`, `tau_days`, `n` | Stretched exponential, `tau > 0`, `0 < n <= 1`. [Spec](../../specs/sepd.md) |
| `PLE` | `anchor`, `q0_bbl_day`, `d_hat_per_day_n`, `d_infinity_per_day`, `n` | Power-law exponential, coefficients `>= 0`, `0 < n <= 1`. [Spec](../../specs/ple.md) |
| `Schedule` | `segments: tuple[Segment, ...]` | Adjacent calendar segments of Arps. [Spec](../../specs/arps-schedule.md) |
| `Segment` | `start`, `stop`, `decline_per_day`, `b`, `mode`, `q0_bbl_day=None` | `mode="reset"` starts at the declared `q0_bbl_day`. `mode="continuous"` starts at the rate the previous segment reached. The first segment must reset. |
| `FetkovichStem` | `re_over_rw`, `b` | One type curve in `t_Dd`: `rate_dd`, `cumulative_dd`, `junction_t_dd`. See [`fit_fetkovich`](#fit_fetkovich). |
| `FetkovichReservoir` | see [`fit_fetkovich`](#fit_fetkovich) | Properties that turn a match into permeability and volumes. |
| `LateBDF` | `origin`, `bdf_since`, `rate_scale_bbl_day`, `decline_scale_per_day`, `b`, `basis` | Late boundary-dominated Fetkovich branch. Evaluates only on or after `bdf_since`. `dimensionless(at)` returns `(t_Dd, q_Dd)`. See [`fit_late`](#fit_late). |

Duong, SEPD and PLE accept declared or [fitted parameters](#duong-sepd-and-ple-fits).
Nonlinear SEPD and PLE retain the date-based volume limits of exposure at most 700 and n at least 2e-6.

```python
from datetime import date
from wellkit import decline

schedule = decline.Schedule((
    decline.Segment(date(2024, 2, 1), date(2024, 3, 1), 0.02, 0.0, "reset", 120.0),
    decline.Segment(date(2024, 3, 1), date(2024, 5, 1), 0.01, 0.5, "continuous"),
))
rows = decline.forecast(curve=schedule, as_of=date(2024, 1, 31), months=3)
rows[1].volume_bbl   # 2640.6098006075877  (February 2024)
rows[3].rate_bbl_day # 39.452036222514785  (May 1 start, left side of the schedule end)
```

## Windowed rate-time fits and EUR sensitivity

[`fit_rate_time`](#fit_rate_time) with `RateTimeOptions` is least squares on
instantaneous rates, with an optional window, optional weights and a choice of
estimator. It replaces the experimental `fit_rate_time_window`:

```python
# Before
decline.fit_rate_time_window(points, start=start, stop=stop, b=0.5, options=options)
# Now
decline.fit_rate_time(points, options, origin=start, start=start, stop=stop, b=0.5)
```

`RateTimeOptions` requires bounds for the anchor rate in bbl/day and nominal
decline in inverse days. `method="ordinary"` minimizes `sum(w r^2)` and
`method="soft_l1"` with `loss_scale_bbl_day=s` minimizes
`sum(w 2 s^2 (sqrt(1 + (r/s)^2) - 1))`, where `r` is predicted minus observed
rate in bbl/day. Both are stable with a declared `b`. With `b_bounds`, use `"ordinary"`:
`"soft_l1"` is refused with `removed_api`.

`eur_sensitivity(points, *, start, stop, b_scenarios, as_of, historical_bbl,
minimum_rate_bbl_day, options)` refits each declared exponent. Supply measured
surface oil through the start of `as_of`, on or after `stop`. Each scenario
adds modeled production after `as_of` until the positive rate cutoff. The
returned limits span successful scenarios and the result retains each
scenario failure. The range describes sensitivity to the supplied exponents
and cutoff. It carries no probability or confidence level.

`eur_sensitivity` is stable with `method="ordinary"` and `"soft_l1"`, also through
`wellkit.call`.

See the [worked example](../../examples/robust_rate_time.py) and
[specification](../../specs/decline-rate-time-robust.md) for the objectives,
fit and scenario failures, and extrapolation limits.

## Historical monthly rate windows

```python
fit_monthly_rate_window(reports, *, history_start, cutoff, options, b=None, b_bounds=None,
                        start=None, stop=None, weights=None,
                        as_of=None) -> MonthlyRateFit
```

Stable. It fits one Arps curve to one oil well's
[`MonthlyReport`](production-clock.md) records, as released by `cutoff`
(inclusive): active rate in bbl per active day at each calendar midpoint. The
curve is anchored at `history_start`. `history_start`, `cutoff`, `start` and
`stop` are first days of months.

```python
fit = decline.fit_monthly_rate_window(
    reports, history_start=first_month, cutoff=issue_month, b=0.4,
    start=window_first_month, weights=weights,
    options=decline.RateTimeOptions(
        rate_bounds_bbl_day=(1, 1000), decline_bounds_per_day=(0, 0.05),
    ),
)
```

| `options` | Loss | Shape |
| --- | --- | --- |
| `RateTimeOptions`, `method="ordinary"` | squared rate residual, (bbl/day)² | `b` or `b_bounds` in [0, 1] |
| `RateTimeOptions`, `method="soft_l1"` | soft L1 with `loss_scale_bbl_day` | `b` |
| `TransformedRateOptions`, `method="ordinary"` | squared residual of the transformed rate: log at b = 0, Box–Cox power above | `b` |
| `TransformedRateOptions`, `method="soft_l1"` | soft L1 of the transformed residual, with `transform_scale` | `b` |

- `start` and `stop` keep the months in [start, stop); the default is the whole
  history.
- `weights` are (month, weight) pairs, exactly one per usable month in the
  window. A usable month has a complete, open report with a positive rate, as
  given by [`prepare_monthly_history`](production-clock.md). 0 excludes a
  month, None means all 1, and weights multiply the loss. A recency half-life H
  in months is `2 ** (-months_back / H)`; exposure weighting is
  `row.availability`; volume weighting is `row.volume`.
- To fit from the peak, pass its month as `start`. Wellkit does not look for it.
- `as_of`, on or after `cutoff`, is the last release date to use. Without it that is
  `cutoff`. Pass it for [reports loaded in bulk](production-clock.md#reports-loaded-in-bulk),
  which otherwise count as missing.
- With `b_bounds` the rule of [free b](#free-b) applies: `status` is
  `"converged"` with a model only when nothing rests on a bound and the 95 %
  profile interval of b reaches neither b bound.

A free b that is not accepted is reported differently by the monthly fits.
`fit_monthly` raises: with `FreeB`, `boundary` or `weak_curvature`, with the
candidate and the interval in the error context. `fit_monthly_rate_window` and
`fit_interval_rate` return a result with `model=None`, `status`
`"bound_limited"` or `"b_unidentified"`, and the candidate and the interval in
`free_b`; check `status` before using `model`. With a declared `b` the status is
`"solved"` and the model is returned even when a rate or decline bound appears in
`active_constraints`. All three raise on invalid input, too few observations or
a failed solve.

`MonthlyRateFit` has `status`, `model` (`Arps` or None), `objective`, `loss`,
`active_constraints`, `diagnostics`, `history_start`, `cutoff`, `start`, `stop`,
`b_bounds`, `options`, `exclusions` ((month, reason) pairs),
`observations` (`HistoricalRateObservation`, with the weight given), `rmse_bbl_day`,
`attempts`, `reference_rate_bbl_day` and `trials` (transformed fits) and
`free_b`. An accepted solve can still be a local one: the check of a finite set of
reference curves is not a proof of a global optimum. Rejections are
`invalid_window`, `invalid_b`, `invalid_options`, `invalid_weights`,
`insufficient_data`, `fit_failed`, `numeric_range`, `missing_dependency`,
`nonpositive_rate` and, from the reports, `invalid_history`,
`conflicting_history`, `invalid_month` or `calendar_domain`.

The [specification](../../specs/historical-rate-window.md) gives eligibility and
numerical limits, the [transformed specification](../../specs/transformed-monthly-rate.md)
the transform, and the [example](../../examples/historical_rate_window.py) a gap
and a late revision.

## Declared interval rate fitting

```python
fit_interval_rate(reports, *, periods, history_start, cutoff, options, b=None,
                  b_bounds=None, start=None, stop=None, weights=None, as_of=None) -> IntervalRateFit
```

Stable. The same fit on rates for periods of any length, such as daily, weekly or
irregular tests. `options` is a `RateTimeOptions`. `start` and `stop` are any
dates that do not cut a declared period. `weights` are (period start, weight)
pairs, one per usable period; weights proportional to active days are
`[(row.period.start, row.active_days) for row in usable]`. Long intervals or
uneven exposure can bias a midpoint fit. `"soft_l1"` needs a declared `b`. A free b that is not accepted returns `model=None`, as described
for [monthly rate windows](#historical-monthly-rate-windows), where `fit_monthly`
raises. See the [contract](../../specs/interval-rate-fit.md) and
[example](../../examples/interval_rate.py).

## Duong, SEPD and PLE fits

Pass `DuongFitOptions`, `SEPDFitOptions` or `PLEFitOptions` to
`fit_rate_time` for dated rates or to `fit_monthly_rate_window` for monthly
volumes and active days. Both fit ordinary or soft-L1 rate residuals inside
your parameter bounds. The time clock starts at `origin` or `history_start`.
Use `start`, `stop` and `weights` as for the Arps rate fit. The monthly
fit compares volume per active day to the rate at the calendar midpoint.

- **Duong** is a candidate for fracture-dominated shale decline, including an early
  rise that fits its single-peak shape. Supply an anchor after origin where you can
  bound the rate. Re-check fits across workovers, shifts or a long transition to
  another flow regime.
- **SEPD** is a candidate for smoothly flattening decline. Short windows can
  leave the time scale and exponent poorly determined. Its nominal decline
  approaches zero at late ages for exponents below one.
- **PLE** adds a terminal exponential decline when late data support estimating
  it. A short tail can trade off the terminal decline, the early decline and the
  exponent. Use the `parameters_unidentified` status to distinguish a curve you
  can evaluate from coefficients you can interpret. `bound_limited` means that
  a declared bound influenced the estimate for any of these three families.

`evaluation_limit` means that the solver used all of `max_nfev` but its curve already
fits to within the numerical acceptance floor; `diagnostics` then holds
`max_nfev_exhausted`. A fit that runs out of evaluations above that floor raises, and the
message names `options.max_nfev`.

See the [fit specification](../../specs/non-arps-rate-fits.md) and
[example](../../examples/non_arps_rate_fits.py).

### What the public holdouts showed

A retrospective used two December cutoffs and scored 12 and 24 later months
on 60 Texas oil leases and 120 Brazilian wells. Fixed-b Arps and the recommended
forecast were the baselines. Pooled error is the sum of the monthly absolute
volume errors divided by the sum of observed volume.

| Texas | Cases | Recommended | Arps | Duong | SEPD | PLE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 12 months | 111 | 33.6% | 37.9% | 49.6% | 34.4% | 34.3% |
| 24 months | 56 | 43.9% | 46.4% | 40.1% | 41.3% | 41.3% |

No family showed a clear advantage over both baselines at both horizons.
In Brazil, SEPD and PLE were close to Arps on several groups. Duong was
sensitive to some onshore histories. At 24 months its pooled error for the
onshore wells outside the heavy-oil group was 117% versus 33% for Arps.
With a longer assumed reporting lag it was 212% versus 37%. The samples
were small, exposure was approximated with calendar days and historical
release dates were simulated. [Texas RRC data](https://www.rrc.texas.gov/resource-center/research/data-sets-available-for-download/)
[Brazil ANP well data](https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/producao-de-petroleo-e-gas-natural-por-poco)

## Comparison on reserved months

`compare_monthly_rate_curves` takes monthly reports, `history_start`,
`test_start`, `test_stop` and uniquely labelled candidates. Each
`ArpsRateCandidate` carries the `options` and `b` or `b_bounds` of
`fit_monthly_rate_window`. A `DeclineRateCandidate` carries the corresponding
Duong, SEPD or PLE options. Model fits with a warning status retain
their status and are scored when they return a curve.
Candidates are fitted on the months before `test_start`, with shared `start` and
`weights`. Errors use the months in
[`test_start`, `test_stop`) as reported by `test_stop`. `as_of`, on or after
`test_stop`, replaces both release dates for [reports loaded in
bulk](production-clock.md#reports-loaded-in-bulk). `test_weights` takes one
(month, weight) pair per usable test month; `None` weighs every month 1. Choose
bounds, loss scales and the Duong origin before inspecting the test
months. It is stable, also through `wellkit.call`.

Each `RateCurveOutcome` keeps request order and gives `label`, `family`,
`method`, `status`, `fit`, `fit_months`, `test_months`, `predictions` and
`errors`. `errors` holds one `ErrorMeasures` in bbl/d with `rmse`, `mae`,
`mean_error`, `months` and their `definition`. A failed candidate has a
`ComparisonFailure` in `failure` and no errors. A free-b fit without a model
fails with its own status, `bound_limited` or `b_unidentified`.

Nothing is ranked. To order the curves, sort the numbers:

```python
ordered = sorted((o for o in result.outcomes if o.errors), key=lambda o: o.errors[0].rmse)
```

One test period gives one trial of forecast performance.
[Comparison specification](../../specs/rate-curve-comparison.md)
[Synthetic comparison example](../../examples/compare_rate_curves.py)

## Fractional decline ages

PLE, SEPD and Duong have stable Python methods for finite, fractional days.
PLE and SEPD count days from `anchor`. Duong counts days from `origin`,
including positive ages before its rate anchor.

| Method | Result |
| --- | --- |
| `model.rate_at_age(age_days)` | Instantaneous bbl/day. Duong requires a positive age. |
| `model.cumulative_at_age(age_days)` | bbl from model age zero. This is a modeled primitive. |
| `model.volume_between_ages(start_days, stop_days)` | Direct bbl over a positive-width interval. The calculation resolves short late intervals without subtracting rounded cumulative totals. |

The methods evaluate the parameters you give. They do not say whether the curve
fits the well or how far ahead it holds, and they carry no range of error.
Duong's rate rises from zero to a peak before it falls, and its cumulative counts
that rise from day 0.

The three parameter constructors are stable.
`PLE.from_loss_ratio` accepts the coefficient of `t**(n-1)` in the instantaneous
loss ratio and divides it by n to obtain `d_hat_per_day_n`. Both coefficients
have units of day to the power minus n. `d_infinity_per_day` is the constant
term in inverse days. `SEPD.from_power_coefficient` converts the coefficient
of `t**n` in the rate exponent into `tau_days`. `Duong.from_day_one` places
the rate anchor one day after the origin.

Nonlinear PLE and SEPD evaluate a scaled local integrand in log displacement.
SciPy loads when that quadrature first runs. The quadrature uses a relative
error target of 2e-12 for each side of the peak. Binary64 rounding can dominate
this target and underflow can return zero. The age methods accept the full
parameter domain, subject to numerical range and convergence limits. Duong
and the exponential limits use analytical interval formulas.

Invalid ages, nonpositive interval widths, numerical range failures and
unresolved quadrature raise `WellkitError` with codes `invalid_time`,
`invalid_interval`, `numeric_range` and `integration_limit`, respectively.
See the [fractional-age specification](../../specs/decline-fractional-ages.md)
and [synthetic example](../../examples/fractional_decline.py).

## `fit_monthly`

```python
fit_monthly(history, spec, *, start=None, stop=None) -> MonthlyFit | WeightedMonthlyFit | FreeBMonthlyFit
```

Fits an Arps curve to complete calendar-month volumes by least squares on the monthly integrals. Weights are equal unless you pass `WeightedExponential`. The objective uses volumes in bbl. It selects the months in `[start, stop)`. The curve is anchored at `start`, or at the first selected month when `start` is None. Gaps between months keep their elapsed days.

Every input must be a `MonthlyVolume` with a valid first-of-month date.
The fit checks duplicates, completeness and volume only inside the window. A record cannot show [a partial or an estimated month](production.md#what-the-forecast-cannot-know-about-your-months) that you pass as complete.
Use [`production.forecast_monthly`](production.md) to inspect which months were
used and excluded at a calendar cutoff.

| Spec | Controls | Fits |
| --- | --- | --- |
| `Exponential(max_decline_per_day=1.0)` | Upper search bound for D. | q0 and D, b = 0. [Spec](../../specs/arps-monthly.md) |
| `WeightedExponential(half_life_months=H)` | Required positive finite H. A month H calendar months older than the latest usable month has half the weight. D is bounded by 1/day. | q0 and D, b = 0. [Spec](../../specs/monthly-forecast-methods.md#recency-weighted-exponential-arps) |
| `Hyperbolic(b, max_decline_per_day=1.0)` | Declared `0 < b <= 1`, no default. `b=1` is harmonic. | q0 and D at that b. [Spec](../../specs/arps-general-fit.md) |
| `FreeB(b_bounds, decline_bounds_per_day)` | Both bounds required. `b_bounds` strictly inside `(0, 1)`. | q0, D and b. [Spec](../../specs/arps-free-b.md) |

`MonthlyFit` (Exponential and Hyperbolic):

| Field | Unit | Meaning |
| --- | --- | --- |
| `model` | | `Arps` anchored at the window start. |
| `sse_bbl2` | bbl² | Sum of squared monthly-volume residuals. |
| `max_decline_per_day` | 1/day | Search bound used. |
| `at_zero_boundary` | | True when the best D is 0. |
| `identification` | | `"zero_boundary"` or `"interior_bounded_profile"`. |

`WeightedMonthlyFit` returns the same `Arps` model type and identification labels, along with `half_life_months` and `weighted_sse_bbl2`. Use a single criterion on reserved data to compare methods fitted with different weights.

`FreeBMonthlyFit` holds `model`, `sse_bbl2`, `b_bounds`, `decline_bounds_per_day`, `observations`, `volume_scale_bbl`, `normalized_sse` and `free_b`, the [`FreeBEvidence`](#free-b) of the rate-time fits: `b_interval` is the approximate 95 % profile interval of b (F test). It assumes independent monthly errors of equal variance. A fit is returned only when b and D are off their bounds and the interval reaches neither b bound; otherwise `fit_monthly` raises, with the candidate and the interval in the error context. No published free-b fit of monthly volumes was found: see the [evidence](../../specs/arps-free-b.md#evidence-and-its-limit). `diagnostics=True` in `wellkit.call` is not available with `FreeB`.

```python
from datetime import date
from wellkit import decline

history = [
    decline.MonthlyVolume(month=date(2024, 2, 1), volume_bbl=2677.6419958899164),
    decline.MonthlyVolume(month=date(2024, 4, 1), volume_bbl=653.2356053642561),
    decline.MonthlyVolume(month=date(2024, 5, 1), volume_bbl=326.08803467783173),
]
fit = decline.fit_monthly(history, decline.Exponential())
fit.model           # Arps(anchor=date(2024, 2, 1), q0_bbl_day=128.0, decline_per_day=0.02390162691586018, b=0.0)
fit.identification  # 'interior_bounded_profile'
```

### Monthly decisions in JSON

Pass `diagnostics` as a JSON boolean to
`wellkit.call("decline.fit_monthly", request)`. Set it to `true` to
inspect the measured-production inputs to an exponential, recency-weighted
exponential or fixed-b hyperbolic fit. Omit it or set it to `false` for the
ordinary response.

```python
from wellkit import call, decline, from_dict, to_dict

reply = call("decline.fit_monthly", {
    "history": [to_dict(row) for row in history],
    "spec": to_dict(decline.Exponential()),
    "start": "2024-02-01",
    "stop": "2024-07-01",
    "diagnostics": True,
})
audit = reply["result"]["data"]
fit = from_dict(audit["fit"])
```

On success, the result is a `dict` envelope with audit schema version 1,
target `measured_production`, status `fitted` and the ordinary fit envelope
in `fit`. On failure, `ok` is false and the ordinary error code and message
accompany the audit in `error.context.monthly_audit`. Its status is
`rejected` before objective inputs are assembled or `abstained` after
they are assembled. The audit's `fit` is null in either case.

The audit records the requested bounds, calendar anchor and exclusive
stop as ISO dates. With no requested stop, the audit ends after the last
selected observation when that date is representable. Rows appear in
calendar order, including gaps and submitted observations outside the
window. The audit represents strict monthly volumes and applies no
report-release filter or interpolation. Duplicate observations keep their
original input order. Each row
has a month, a zero-based input index, original volume in bbl, original
completeness, an action and a reason. Gaps have null original fields.
Rows inside the window give their start and stop offsets in days from
the anchor. The audit includes at least one row for every month in the
resolved window, including months without observations. A `start` far
before the observations or a `stop` far after them can make the reply
very large, including when the fit returns an error.

Fit inputs have an effective volume equal to the original measured volume.
Unweighted inputs have `weight` equal to 1. Weighted inputs report
`root_weight`, the multiplier applied to the scaled observed volume.
If this multiplier rounds to zero, the fitter still evaluates that row's
model basis in log space. Withheld and excluded rows have a null effective
volume. The ledger reports measured zeros and their position among positive
months, and the fit still rejects measured zeros inside the window.

When the call cannot construct a calendar ledger, the audit has stage
`before_monthly_decisions`, null resolved bounds and any available
submitted rows in input order. It retains the raw observation where
JSON-safe, including malformed dates. Values outside the JSON domain are
represented as null in this early audit.

### Monthly rejection codes

Catch `wellkit.WellkitError` and read `error.code`. The monthly workflow
preserves the reason from the fit or projection. A code describes the
request or the numerical result. It cannot identify an operating event.

| Code | What to check |
| --- | --- |
| `invalid_observation`, `invalid_month`, `invalid_window` | Supply monthly records, valid month boundaries and a start before the exclusive stop. |
| `duplicate_month`, `partial_month`, `invalid_volume` | Check the reports in the window. Each month needs one complete, finite, nonnegative volume. Booleans and strings are invalid. |
| `measured_zero` | A supplied volume is zero inside the fit window. Keep the measurement and investigate its origin. |
| `insufficient_data` | Count the selected observations. Fixed b needs three positive months and FreeB needs four. |
| `invalid_model` | Check the model, numerical bounds and declared parameters. Booleans are invalid. |
| `upper_boundary`, `unidentifiable` | With fixed b, the best D reached its upper limit or the numerical profile was flat. Review identification before changing a bound. |
| `boundary`, `weak_curvature` | With FreeB, b or D rests on a bound, or b cannot be identified. See [acceptance](../../specs/arps-free-b.md). |
| `fit_failed` | With FreeB, the b profile found a better fit than the candidate. |
| `invalid_horizon`, `calendar_domain`, `before_anchor` | Check the month count, representability of the first day after each month and the Arps anchor. |
| `numeric_range` | The calculation could not represent a finite result. Check units, magnitude and horizon. |

Use the code to identify the rejection. See the [full catalog](error-codes.md) for other decline operations.

## `forecast`

```python
forecast(curve, *, as_of, months) -> tuple[ForecastRow, ...]
```

Projects a curve onto calendar months after `as_of`, which must be a month end. `curve` is an `Arps`, `Duong`, `SEPD`, `PLE`, `Schedule`, `LateBDF`, `ArpsProfile` or `ProductionCurve`. The THM curves have no calendar anchor and are not accepted. The first row is `as_of` with zero volume and the rate at the start of the next day. Each following row integrates one full calendar month.

`ForecastRow`: `month_end` (date), `volume_bbl` (month integral), `cumulative_bbl` (since `as_of`), `rate_bbl_day` (instantaneous rate at the start of the day after `month_end`).

Rejections: `as_of` not a month end, `months` negative or not an int, a month outside the curve's domain.

```python
rows = decline.forecast(curve=fit.model, as_of=date(2024, 5, 31), months=2)
rows[1]  # ForecastRow(month_end=date(2024, 6, 30), volume_bbl=152.00883237283335,
         #             cumulative_bbl=152.00883237283335, rate_bbl_day=3.4655959168331627)
```

## `forecast_to_limits`

```python
forecast_to_limits(curve, *, start, horizon, minimum_rate_bbl_day=None, time_limit=None,
                   cumulative_limit_bbl=None, cumulative_basis=None, historical_bbl=None) -> LimitedForecast
```

Integrates an `Arps` curve or a `Schedule` from `start` until the first instant where the rate falls to `minimum_rate_bbl_day`, the date reaches `time_limit`, or the cumulative reaches `cumulative_limit_bbl`, whichever comes first, and never past `horizon`. Crossings are solved in continuous time, including fractional days. Production never restarts after the cut. [Spec](../../specs/forecast-limits.md)

`cumulative_basis` is required with a cumulative limit: `"incremental"` counts from `start`, `"total"` also requires `historical_bbl` and counts history plus the forecast.

`LimitedForecast`: `start`, `horizon`, `stop` (datetime of the cut), `elapsed_days`, `causes` (tied limits that ended it, or `"horizon"`), `not_reached`, `volume_bbl`, `rate_before_bbl_day`, `rate_after_bbl_day`, `historical_bbl`, `total_bbl`, and `rows`. Each `LimitedRow` covers one calendar month or the partial month cut by the stop: `start`, `stop` (datetimes), `duration_days`, `volume_bbl`, `cumulative_bbl`, `rate_bbl_day` (left-side rate at the row end), `partial_month`.

Rejections: `horizon <= start`, a curve other than `Arps` or `Schedule`, a window outside the schedule, `"total"` without `historical_bbl`, a basis without a cumulative limit.

```python
cut = decline.forecast_to_limits(curve=decline.Arps(date(2024, 2, 1), 80.0, 0.06601401719618527, 0.0),
                                 start=date(2024, 2, 1), horizon=date(2024, 5, 1),
                                 minimum_rate_bbl_day=40.0)
cut.stop, cut.causes, cut.volume_bbl  # datetime(2024, 2, 11, 12, 0), ('rate',), 605.9319171733647
```

## `fit_rate_time`

```python
fit_rate_time(points, spec, *, origin, start=None, stop=None, weights=None,
              b=None, b_bounds=None) -> RateTimeFit | RateTimeResidualFit
```

Fits Arps to dated instantaneous rates. Time counts calendar days from `origin`, and the returned curve is anchored at `origin`. Points before `origin` are rejected.

| Spec | Objective | Controls |
| --- | --- | --- |
| `RateTimeFixedB(b, reference_rate_bbl_day, rate_bounds_bbl_day, decline_bounds_per_day)` | Least squares in `log(q/q_ref)` for b = 0, or in `(q/q_ref)^-b` for `1e-6 <= b <= 1`, solved exactly inside the bounds. Needs two distinct dates and positive rates. Points may be out of order. [Spec](../../specs/decline-classic-rate-time.md) | All required. |
| `RateTimeFreeB(reference_rate_bbl_day, rate_bounds_bbl_day, decline_bounds_per_day, b_bounds, controls=RefinementControls())` | Normalized rate error `sum(((q - q_fit)/q_ref)^2)` for every b, profiled on a grid, refined by bounded multistart pattern search and finished by a least-squares descent. Needs three distinct dates. Zero rates are allowed. It runs in exact arithmetic: 154 points took about 25 s. [Spec](../../specs/decline-rate-time-refinement.md) | Bounds required, controls defaulted. |
| `RateTimeOptions(rate_bounds_bbl_day, decline_bounds_per_day, method="ordinary", loss_scale_bbl_day=None, max_nfev=500)` | Least squares on rates in bbl/day with `b` or `b_bounds`, or soft-L1 with `b`. Needs more points than parameters, in strictly increasing date order. Needs NumPy and SciPy. [Spec](../../specs/decline-rate-time-robust.md) | Bounds required. |

The first two objectives are not comparable: never compare a fixed-b loss with a free-b loss to choose a family.

### Window and weights

- `start` and `stop` keep the points dated in the half-open `[start, stop)`. Either may be None for no limit. They work with every spec and do not move `origin`.
- `weights` is taken only with `RateTimeOptions`: `(date, weight)` pairs, one for each point in the window and no others. Weights are dimensionless, finite and 0 or more. A weight of 0 removes the point from the fit and from RMSE and R²; it is still predicted. `weights=None` gives every point weight 1. Nothing else weights the data: there is no recency, volume or exposure weighting. The objective is multiplied by `w`; the soft-L1 scale is not changed by it.
- `b` and `b_bounds` are taken only with `RateTimeOptions`. With the other specs they are rejected, never ignored.

### Free b

`model` is None unless the status is `"converged"`:

| `status` | Meaning |
| --- | --- |
| `"converged"` | Nothing rests on a bound and the interval of b reaches neither b bound. |
| `"bound_limited"` | b, the decline or the anchor rate rests on a bound, listed in `active_constraints`. A bound of b counts within 1e-6 of the b range, the others within 1e-8 of theirs. |
| `"b_unidentified"` | The interval of b reaches a bound of b, or it could not be computed. |
| `"evaluation_limit"`, `"iteration_limit"` | `RateTimeFreeB` did not converge. With `RateTimeOptions` a solver that does not converge raises `fit_failed`. |

**The interval of b** holds b at a value, refits the other parameters and keeps every b whose sum of squares `S(b)` satisfies

`S(b) <= S_min * (1 + F(0.95; 1, n - p) / (n - p))`

where n counts the fitted observations (weight above 0), p the fitted parameters (b, and q0 and D unless equal bounds fix one) and F is the quantile from SciPy. It is the F test for one parameter of a nonlinear least-squares fit: A. Ruckstuhl, [Introduction to Nonlinear Regression](https://stat.ethz.ch/~stahel/courses/cheming/nlreg10E.pdf) (ZHAW, 2010), section 4.d. Bates and Watts, *Nonlinear Regression Analysis and Its Applications* (1988), is the usual reference and was not consulted.

Read it with these limits:

- It is approximate, and assumes independent errors of equal variance, or weights that are inversely proportional to the variances. Recency or preference weights are not variances.
- The allowed rise of the sum of squares is never below a floor of 1e-12 times the sum of squares of the data (weighted), so that rounding does not decide it. On data that follow the curve almost exactly this floor, not the F quantile, sets the width: a narrow interval there reflects numerical tolerance, not a confidence level. On eight rates computed from an Arps curve with b = 0.5 it is about 0.5 ± 0.00001.
- It is cut at the declared b range. An end equal to a bound says that the bound is not excluded; it is not a confidence limit. The calibration is weaker when the estimate itself rests on a bound.
- It runs from the lowest to the highest accepted b, even across a rejected gap.
- `"converged"` says only that the data exclude both b bounds at this level. It does not mean that b is precise: judge the width of `b_interval` yourself.

Converged, and imprecise. These eight rates follow b = 0.5 with 3 % alternating errors:

```python
origin = date(2024, 1, 1)
points = [decline.RatePoint(origin + timedelta(days=t),
                            100 * (1 + 0.5 * 0.05 * t) ** -2 * (1 + 0.03 * (-1) ** i))
          for i, t in enumerate((0, 3, 7, 12, 20, 31, 45, 70))]
options = decline.RateTimeOptions(rate_bounds_bbl_day=(1, 1000), decline_bounds_per_day=(0, 1))
fit = decline.fit_rate_time(points, options, origin=origin, b_bounds=(0, 1))
fit.status            # "converged"
fit.model.b           # 0.56
fit.free_b.b_interval  # (0.23, 0.93)
```

An exponential or harmonic history fitted with `b_bounds=(0, 1)` ends on a bound: declare `b` instead.

**The numbers are always shown.** `free_b` holds a `FreeBEvidence`, also when `model` is None. These are candidate values, not an accepted curve; `free_b` itself is None for fixed b, and when `RateTimeFreeB` or `LateFreeB` found no solution.

| Field | Unit | Meaning |
| --- | --- | --- |
| `candidate_q0_bbl_day`, `candidate_decline_per_day`, `candidate_b` | bbl/day, 1/day, 1 | The fitted point, with rate and decline at `origin`. |
| `b_interval` | | `(low, high)`, or None when it could not be computed. |
| `level` | | 0.95, or None whenever `b_interval` is None. |
| `degrees_of_freedom` | | n - p. |
| `interval_problem` | | None, `"no_degrees_of_freedom"`, `"profile_not_evaluated"` or `"profile_found_lower_objective"`: the refits found a sum of squares below that of the candidate, which is then not the best fit. |

`RateTimeFit` (from `RateTimeFixedB` and `RateTimeFreeB`):

| Field | Meaning |
| --- | --- |
| `status` | `"solved"` (fixed b) or a free-b status above. |
| `model` | `Arps` at `origin`, or None as above. |
| `objective` | `"transformed_fixed_b_sse"` or `"normalized_rate_sse"`. Dimensionless. |
| `loss` | Objective value, None without a solution. |
| `active_constraints` | Bounds the solution sits on, such as `"rate_upper"` or `"b_lower"`. |
| `diagnostics` | Free-b flags such as `"constraint_limited"`, `"b_not_identified"`, `"ambiguous_refined_solutions"`, `"zero_rate_unidentified"`. They do not decide `status`. |

`RateTimeFreeB` returns a `FreeBRateTimeFit`, a `RateTimeFit` with the added field `free_b`.

`RateTimeResidualFit` (from `RateTimeOptions`):

| Field | Unit | Meaning |
| --- | --- | --- |
| `status`, `model` | | `"solved"` (fixed b) or a free-b status above. |
| `objective` | | `"rate_residual_sse"` or `"rate_residual_soft_l1"`. |
| `loss` | (bbl/day)² | Objective value over the fitted points. |
| `active_constraints`, `diagnostics` | | As above. |
| `start`, `stop`, `b_bounds`, `options`, `weights` | | What was asked; `weights` in the order of `selected_indices`. |
| `selected_indices`, `fit_indices` | | Positions in `points`: in the window, and used by the fit. |
| `predicted_rates_bbl_day`, `residuals_bbl_day` | bbl/day | One per selected point, predicted minus observed, as in `WindowedRateTimeFit`. `CumulativeTimeFit` and `RateCumulativeFit` report observed minus model. |
| `rmse_bbl_day`, `r_squared` | bbl/day | Weighted by `weights`, over the points with weight above 0. |
| `solver_status`, `nfev` | | Solver record. |
| `free_b` | | `FreeBEvidence` with `b_bounds`, None with `b`. |

Rejections: fewer points than required, a single distinct date, a nonpositive rate (fixed b), a negative rate (other specs), invalid bounds, unsupported b, a non-`date` value, `invalid_window`, `invalid_weights`.

```python
origin = date(2024, 1, 1)
points = [decline.RatePoint(at=date(2024, 1, 1), rate_bbl_day=12.0),
          decline.RatePoint(at=date(2024, 1, 2), rate_bbl_day=6.0),
          decline.RatePoint(at=date(2024, 1, 4), rate_bbl_day=2.4)]
fit = decline.fit_rate_time(points, decline.RateTimeFixedB(
    b=1.0, reference_rate_bbl_day=12.0, rate_bounds_bbl_day=(1.0, 30.0),
    decline_bounds_per_day=(0.0, 3.0)), origin=origin)
fit.model  # Arps(anchor=date(2024, 1, 1), q0_bbl_day=14.000000000000004, decline_per_day=1.583333333333334, b=1.0)
```

## `fit_late`

```python
fit_late(points, spec, *, origin, bdf_since, bdf_until, basis) -> LateFit
late_from_match(*, origin, bdf_since, at, rate_bbl_day, t_dd, q_dd, b, basis) -> LateBDF
```

Fits the late boundary-dominated branch of Fetkovich (1980) to dated surface oil rates in bbl/day. The caller declares the decline `origin`, the boundary-dominated window `[bdf_since, bdf_until]` and the `basis`. Every point must lie inside the window. Nothing detects the regime, fits the origin or inverts reservoir properties. [Spec](../../specs/fetkovich-late.md), [free b](../../specs/fetkovich-late-free-b.md)

`basis` is `"single_phase_constant_pwf"` (requires b = 0) or `"empirical_arps_bdf"` (0 <= b <= 1).

| Spec | Behavior |
| --- | --- |
| `RateTimeFixedB(...)` | Same fixed-b objective as `fit_rate_time`. At least three distinct dates. |
| `LateFreeB(reference_rate_bbl_day, rate_bounds_bbl_day, decline_bounds_per_day, b_bounds, controls=RefinementControls(), b_sensitivity_floor=1e-6, sensitivity_det_floor=1e-8)` | Same refinement as `RateTimeFreeB`, `empirical_arps_bdf` only, at least four distinct dates. The two floors flag weak b sensitivity and correlated parameters. |

`LateFit`:

| Field | Unit | Meaning |
| --- | --- | --- |
| `status` | | `"solved"` (fixed b) or a [free-b status](#free-b). |
| `identification` | | `"b_fixed"`, `"not_flagged"`, `"weak"`, `"not_evaluated"` or `"undefined_time_scale"`. A sensitivity flag at the candidate: it does not decide `status`, so a `"converged"` fit can be `"weak"`. |
| `model` | | `LateBDF`, or None without a usable solution or, with free b, unless `"converged"`. |
| `rate_sse_bbl2_day2` | (bbl/day)² | Rate residual sum of squares. |
| `active_constraints`, `diagnostics` | | As in `fit_rate_time`. |
| `b_sensitivity_rms`, `sensitivity_determinant` | | Free-b identification evidence, None for fixed b. |

`LateFreeB` returns a `FreeBLateFit`, a `LateFit` with the added field `free_b`.

`late_from_match` scales a declared curve through one type-curve match point: `q_i = rate/q_Dd` and `D_i = t_Dd/(at - origin)`. `q_dd` must agree with the curve at `t_dd` within relative 1e-10, or it raises `code="inconsistent_match"`.

Rejections: a point outside the window (`"outside_declared_bdf_window"`), `bdf_until < bdf_since`, b ≠ 0 with the single-phase basis, a fitted D of zero (`"zero_decline_no_time_scale"`), duplicate dates.

```python
points = [decline.RatePoint(at=date(2024, 2, 11), rate_bbl_day=99.17355371900827),
          decline.RatePoint(at=date(2024, 2, 21), rate_bbl_day=83.33333333333333),
          decline.RatePoint(at=date(2024, 3, 12), rate_bbl_day=61.224489795918366),
          decline.RatePoint(at=date(2024, 4, 1), rate_bbl_day=46.875)]
late = decline.fit_late(points, decline.RateTimeFixedB(
    b=0.5, reference_rate_bbl_day=128.0, rate_bounds_bbl_day=(1.0, 1000.0),
    decline_bounds_per_day=(0.0, 0.1)),
    origin=date(2024, 2, 1), bdf_since=date(2024, 2, 11), bdf_until=date(2024, 4, 1),
    basis="empirical_arps_bdf")
late.model.rate_scale_bbl_day, late.model.decline_scale_per_day  # 119.99999999999997, 0.019999999999999987
```

## `fit_fetkovich`

Matches dated rates, and cumulative volumes if you have them, to the Fetkovich type curves: the
transient curves of a closed circular reservoir joined to the Arps depletion curves. [Spec](../../specs/fetkovich-type-curves.md),
[example](../../examples/fetkovich_type_curves.py).

```text
fit_fetkovich(points, *, origin, cumulative=None, reservoir=None, rate_noise_fraction=0.02) -> FetkovichFit
FetkovichStem(re_over_rw, b=0).rate_dd(t_dd), .cumulative_dd(t_dd)
```

- `origin` is the day production started at constant bottomhole pressure. Rates are instantaneous
  surface bbl/d, not monthly volumes.
- Early data (before the boundary is felt) show how the well flows; late data show how much the
  reservoir holds. `coverage` says which of the two your data have. What they cannot determine is
  `None` and listed in `undetermined`; do not fill it in.
- Each number comes as `Estimate(value, low, high)`. `value` is `None` when the range is too wide.
- Drainage radius, area and oil in place need `b = 0` (single-phase depletion). With `b > 0` they are
  `None`: a hyperbolic curve is empirical, and its integral is not a material balance. For the same
  reason `FetkovichStem(..., b > 0).cumulative_dd` is refused once it exceeds what the circle holds.
- The curves at `b = 0` and just above 0 do not meet (at `r_e/r_w` 10, 4.7 % in rate at `t_Dd` 1
  and 14 % at 2). For small drainage ratios a match with `b > 0` can shift the time scale by several
  percent, and the ranges do not cover it. See the [spec](../../specs/fetkovich-type-curves.md).
- With a `FetkovichReservoir` you also get permeability, skin, effective well radius, drainage
  radius and area, and oil in place.
- `rate_noise_fraction` is how noisy you consider the rates. A larger value widens the ranges.

## `fit_rate_cumulative`

```python
fit_rate_cumulative(points, *, cumulative_origin_bbl, b, bounds=None) -> RateCumulativeFit
```

Fits q0 and nominal D for a declared `0 <= b <= 1` to instantaneous rates against cumulative production, by least squares on the normalized transform `((q/q_ref)^(1-b) - 1)/(1-b)` (`log(q/q_ref)` at b = 1), with `q_ref` the largest observed rate. `cumulative_origin_bbl` is declared, not fitted. Cumulatives must increase strictly. [Spec](../../specs/decline-rate-cum-bounds.md)

`bounds=None` fits without constraints and rejects a rising or nonpositive fit. `RateCumulativeBounds(q0_bounds_bbl_day, minimum_fitted_rate_bbl_day, decline_bounds_per_day=(0.0, None))` solves the constrained problem exactly inside the objective. A `None` upper D bound means unbounded. For b > 0 with a free q0, only `D >= 0` is supported; fix q0 with equal bounds to bound D. [Spec](../../specs/decline-rate-cum-active.md)

`RateCumulativeFit`: `q0_bbl_day`, `decline_per_day`, `b`, `cumulative_origin_bbl`, `transform_reference_rate_bbl_day`, `transform_sse` (dimensionless), `rate_sse_bbl2_day2`, `fitted_rates_bbl_day`, `residuals_bbl_day`, `active_constraints` (empty without bounds), `underflowed` (names of diagnostics that rounded to zero).

| Code | What to check |
| --- | --- |
| `invalid_pairs`, `invalid_domain`, `invalid_cumulative_order`, `invalid_origin` | Supply 2–1024 points in cumulative order with positive rates and a valid origin. |
| `unsupported_b`, `invalid_constraints`, `unsupported_constraints`, `infeasible_constraints` | Check the exponent, bounds and minimum fitted rate. |
| `degenerate_fit`, `non_declining_fit`, `non_positive_fit` | Check cumulative span and whether the fit can resolve a positive declining curve. |
| `unreliable_constraint_solution`, `non_finite_result`, `unrepresentable_result` | Check the numerical range of the fit and diagnostics. |

```python
points = [decline.CumulativePoint(cumulative_bbl=n, rate_bbl_day=q)
          for n, q in ((0.0, 10.0), (1.0, 9.0), (2.0, 6.0))]
fit = decline.fit_rate_cumulative(points, cumulative_origin_bbl=0.0, b=0.0,
                                  bounds=decline.RateCumulativeBounds(
                                      q0_bounds_bbl_day=(1.0, 9.0), minimum_fitted_rate_bbl_day=0.1,
                                      decline_bounds_per_day=(0.0, 3.0)))
fit.q0_bbl_day, fit.decline_per_day, fit.active_constraints  # 9.0, 1.2, ('q0_upper',)
```

## Re-anchoring and scaling

```python
reanchor(curve, *, at) -> Arps
scale_to_rate(curve, *, at, rate_bbl_day) -> Arps
scale_to_monthly_volume(curve, *, observation) -> Arps
```

`reanchor` moves an `Arps` origin forward without changing any rate or integral after `at`: `q0` becomes `rate(at)` and `D` becomes `D/(1 + b*D*days)`. `scale_to_rate` also moves the origin to `at` and then sets the amplitude to an observed instantaneous rate. `scale_to_monthly_volume` moves the origin to `observation.month` and sets the amplitude so that month integrates to the observed volume. Scaling changes the forecast. None of them edits history or fits. [Spec](../../specs/anchoring.md)

Rejections: `at` before the anchor (`code="before_anchor"`), a curve other than `Arps`, a partial or nonpositive monthly volume.

```python
arps = decline.Arps(date(2024, 2, 1), 128.0, 0.06896551724137931, 0.5)
decline.reanchor(curve=arps, at=date(2024, 3, 1))
# Arps(anchor=date(2024, 3, 1), q0_bbl_day=32.0, decline_per_day=0.034482758620689655, b=0.5)
decline.scale_to_monthly_volume(curve=arps, observation=decline.MonthlyVolume(month=date(2024, 3, 1), volume_bbl=1500.0))
# Arps(anchor=date(2024, 3, 1), q0_bbl_day=74.24916573971078, decline_per_day=0.034482758620689655, b=0.5)
```

## Nominal and effective decline

```python
nominal_to_effective(nominal, *, interval, b, convention, effective_unit) -> float
effective_to_nominal(effective, *, interval, b, convention, effective_unit) -> float
```

Converts between a nominal rate at the start of a window and the loss over that window. Supply all four options explicitly. `interval` uses the time unit reciprocal to the nominal rate. `convention="secant"` uses Arps `b`. `"tangent"` uses the exponential equivalent for any valid `b`. `effective_unit` is `"fraction"` or `"percent"`. [Spec](../../specs/decline-conventions.md)

Rejections, by `code`: `invalid_interval`, `invalid_b`, `invalid_convention`, `invalid_unit`, `invalid_nominal`, `invalid_effective` (a full or larger loss), `numeric_range`.

```python
decline.nominal_to_effective(0.5, interval=4, b=0.5, convention="secant", effective_unit="fraction")  # 0.75
decline.effective_to_nominal(50, interval=4, b=1, convention="secant", effective_unit="percent")     # 0.25
```

## Period conversion and Arps profiles

`convert_decline(value, *, from_period_days, to_period_days,
from_convention, to_convention, b, from_unit, to_unit)` converts a nominal slope
or an effective loss at a shared starting instant. Supply each fixed period in
days, choose `"nominal"`, `"tangent"` or `"secant"` for each representation and
`"fraction"` or `"percent"` for each unit. No argument has a default. Secant
supports b above 1, and signed growth when b and decline are both negative. An effective loss close to 100%
can lose precision on round-trip.

The conversion is stable and available through `wellkit.call`.
[Equations and domain](../../specs/arps-profiles.md) ·
[Runnable example](../../examples/arps_profiles.py)

### Arps profiles with segments

`ArpsProfile(anchor, q0_bbl_day, decline_per_day, b, *, segments=(),
end_days=None, terminal_decline_per_day=None)` evaluates a declared profile of
one surface stream. Rates are in bbl/day, ages in days since `anchor` and
declines nominal per day. A negative decline is growth.

| Argument | Meaning and limits |
| --- | --- |
| `q0_bbl_day` | At least 0. At 0, `decline_per_day` and `b` are 0. |
| `decline_per_day` | Any finite value. 0 holds the rate. |
| `b` | Dimensionless. Above 0 needs a decline of at least 0; below 0 needs a negative decline. |
| `segments` | Tuple of `ArpsSegment(at_days, *, q0_bbl_day=None, decline_per_day=None, b=None)` in increasing order of `at_days`. An omitted value continues from the segment before. `q0_bbl_day=0` shuts the well in; restarting needs `decline_per_day`. |
| `end_days` | Last valid age. Required when the last segment grows. |
| `terminal_decline_per_day` | Turns the last segment exponential where its decline falls to this value. |

`rate_at_days`, `cumulative_at_days` and `volume_between_days` take fractional
elapsed days. `rate`, `volume` and `decline.forecast` take calendar dates.
`knots_days` lists where segments start. `diagnostics_at_days` returns an
`ArpsDiagnostics(decline_per_day, beta, b)`, using the segment to the right of a
knot. `time_at_rate` returns the only elapsed day with that rate, and raises
`flat_rate`, `ambiguous_rate` or `unreachable_rate` when there is no single one.
The records serialize to JSON, and `wellkit.call("decline.forecast", ...)`
accepts an `ArpsProfile`.

```python
from datetime import date
from wellkit.decline import ArpsProfile, ArpsSegment

curve = ArpsProfile(date(2024, 1, 1), 500, 0.01, 1.2,
                    segments=(ArpsSegment(365, b=0.5),),
                    terminal_decline_per_day=0.0002)
curve.cumulative_at_days(3650)  # bbl
```

Use `Arps` for one segment with `b` in [0, 1] and calendar dates only. Use
`ArpsProfile` for segments, fractional days, growth or `b` above 1. Use
`ProductionCurve` when the well starts with a ramp or a plateau, which an Arps
segment cannot express as a straight line. The dated `Schedule` remains for
segments that start on calendar dates.
[Equations and domain](../../specs/arps-profiles.md) ·
[Runnable example](../../examples/arps_profiles.py)

## Classic production scenarios

These operations use nominal decline per day and surface volumes in bbl.
`ProductionCurve`, `Ramp` and `Plateau` are stable, and `decline.forecast`
accepts the curve, also through `wellkit.call`. `solve_target_eur` and
`TargetEUR` are stable and have their own `wellkit.call` operation; the
cumulative fit is stable. See the [equations and assumptions](../../specs/classic-production.md)
and [runnable example](../../examples/classic_production.py).

- `ProductionCurve(anchor, q0_bbl_day, decline_per_day, b, *, ramp=None, plateau=None,
  terminal_decline_per_day=None)` starts at the beginning of `anchor`.
  `Ramp(initial_rate_bbl_day, duration_days)` builds to `q0_bbl_day`.
  `Plateau(duration_days)` holds that rate. Either stage can be omitted.
  Arps starts at `decline_start_days`. With positive b and terminal decline
  strictly between zero and initial decline, the exponential starts at
  `terminal_start_days`. Both properties use elapsed days since `anchor`.
  Use `rate_at_days`, `cumulative_at_days` and `volume_between_days` for
  fractional times, or `rate`, `volume` and `forecast` for calendar dates.
- `fit_cumulative_time(points, *, origin, cumulative_origin_bbl, basis, b,
  decline_bounds_per_day, max_iterations=128)` fits dated
  `CumulativeTimePoint(at, cumulative_bbl)` observations. Pass `basis="surface"`
  and declare b. In cumulative data each error carries into the next, so these data cannot
  give a fair interval of b. To estimate b, fit rates with [`fit_rate_time`](#fit_rate_time).
  `CumulativeTimeFit` returns an Arps model, the supplied
  datum and basis, fitted incremental bbl, residuals in bbl (observed minus model),
  RMSE, active bounds, identification, convergence status and evaluations. SciPy refines sampled minima with
  bounded scalar searches that use `max_iterations` per refinement. The
  requested `xatol=1e-11` applies in normalized coordinates. Final numerical
  precision depends on the solver's stopping criterion and the shape of the
  objective. Endpoints compete with refined candidates and can be returned
  exactly. A failed refinement raises
  `fit_not_converged`. Identification measures local sensitivity of the
  volume shape after eliminating amplitude.
  Short or saturated histories can remain weakly identified even when the
  solver succeeds or a bound is active. The diagnostic describes numerical
  sensitivity near the chosen solution and supplies no confidence interval
  or global uniqueness guarantee. A `"converged"` fit can be `"weak"`.
  The fit uses the cumulative volume
  objective. `fit_rate_cumulative` uses instantaneous rates as the response.
- `solve_target_eur(*, anchor, historical_bbl, target_total_bbl, q0_bbl_day, b,
  minimum_rate_bbl_day, decline_bounds_per_day)` solves the initial nominal
  decline for a single Arps segment. `TargetEUR` reports historical and
  remaining volume separately, the modeled total, cutoff age and rate, and
  the forward residual. The target is an engineering scenario conditional on
  those inputs. The end condition is a positive rate floor.

## Fractional-day segmented THM

Stable. The [continuous oil and gas forecasts](multiphase.md) accept it, also through
`wellkit.call`. `SegmentedTHM(q0_bbl_day, decline_per_day, final_b, telf_days)` takes
keyword arguments. Initial rate and nominal daily decline are positive.
`final_b` is dimensionless and lies in [0, 2]. `telf_days` is positive.

```python
from wellkit import decline

curve = decline.SegmentedTHM(
    q0_bbl_day=500, decline_per_day=0.013, final_b=0.75, telf_days=25.125
)
rate = curve.rate(49.5)           # surface bbl/d
total = curve.cumulative(49.5)   # surface bbl since age zero
volume = curve.volume(49.5, 80)  # surface bbl in [49.5, 80)
```

The first segment defaults to exponent 2. Inspect `knots_days` for the
fractional start times of the active segments. Use `D`, `beta` and `b`
for right-hand diagnostics. The three-segment approximation preserves
rate, nominal decline and cumulative production at the transitions. Use
`volume` for interval totals, especially when the interval is short relative
to elapsed time. See the [scientific contract](../../specs/monthly-segmented-thm.md)
for equations, sources, limits and numerical checks.

The curve evaluates the parameters you give. It does not fit them, does not say
whether the well has left transient flow, and carries no range of error. Without a
terminal and with `final_b` of 1 or more, the volume grows without limit: state the
age or the rate at which you stop.

### Initial and terminal THM options

`SegmentedTHM` accepts `initial_b` and `terminal` as keyword arguments.
Use `SegmentedTHM.from_annual_secant(...)` to supply an annual secant fraction
on a fixed 365.25-day basis in place of nominal daily decline. Pass
`THMHyperbolicTerminal(at_days=..., b=...)` for a timed tail, or
`THMExponentialTerminal(annual_tangent=...)` for a decline threshold.
`SegmentedTHM` refuses a terminal that would start before its last segment, at
`(e + 1) * telf_days`: a timed tail with `invalid_terminal`, and a yearly decline
above the curve's own decline there with `invalid_terminal_decline`. The error
gives the limit. Inspect `knots_days` for the realized switch. See the [terminal timing and decline rules](../../specs/petbox-decline-options.md#thm-inputs-and-terminals).

## Other records

Results and parts of results that the text above does not name.

| Record | What it holds | Fields |
| --- | --- | --- |
| `RateCurveComparison` | Every declared candidate on the same months, in request order. | `history_start`, `test_start`, `test_stop`, `history_rows`, `test_rows`, `test_weights`, `scored_months`, `outcomes`, `families_not_requested` |
| `RatePrediction` | Predicted rate at the calendar midpoint of one test month, in bbl/d. | `month`, `rate_bbl_day` |
| `RateEvaluationMonth` | One month of a comparison. Rates are active rates in bbl/d. | `month`, `available_on`, `age_days`, `observed_rate_bbl_day`, `exclusion`, `scored` |
| `TransformedRateTrial` | One declared `b` tried by a transformed rate fit, with its errors in bbl/d. | `b`, `model`, `transformed_objective`, `objective_bbl_day2`, `weighted_rmse_bbl_day`, `weighted_mean_error_bbl_day`, `optimality_gap`, `gap_tolerance`, `unconstrained_alpha`, `unconstrained_beta_per_day`, `active_bounds`, `diagnostics` |
| `EURScenario` | The fit and the ultimate recovery for one declared `b`, or the error it gave. | `b`, `fit`, `remaining_days`, `remaining_bbl`, `eur_bbl`, `error_code`, `error_message` |
| `EURSensitivity` | Ultimate recovery over the declared values of `b`, with its lowest and highest value. | `as_of`, `historical_bbl`, `minimum_rate_bbl_day`, `scenarios`, `eur_min_bbl`, `eur_max_bbl` |
| `HistoricalRateAttempt` | One attempted start, including any finite result from a failed solver. | `method`, `max_nfev`, `initial`, `initial_objective_bbl_day2`, `objective_bbl_day2`, `success`, `status`, `message`, `evaluations`, `active_bounds`, `reference_objectives_bbl_day2`, `improvement_tolerance_bbl_day2` |
| `IntervalRateObservation` | Measured and predicted midpoint rates for one fitted period. | `period`, `available_on`, `age_days`, `observed_rate_bbl_day`, `predicted_rate_bbl_day`, `effective_weight` |
