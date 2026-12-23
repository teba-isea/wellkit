# Classic single-stream production curves

This contract has three entry points. The staged production curve
(`ProductionCurve`, `Ramp`, `Plateau`) and `decline.solve_target_eur` with its
`TargetEUR` result are stable, and so is the cumulative fit with a declared b;
with `b=None` it is experimental. Each uses surface oil
rates in bbl/day, volumes in bbl, and elapsed days of uniform length. Calendar
dates identify the beginning of the stated day. The methods are deterministic
scenario calculations.

## Staged production and terminal decline

`decline.ProductionCurve(anchor, q0_bbl_day, decline_per_day, b, *, ramp=None,
plateau=None, terminal_decline_per_day=None)` starts at the specified date.
`Ramp(initial_rate_bbl_day, duration_days)` grows linearly from a nonnegative
initial rate to the positive `q0_bbl_day`. `Plateau(duration_days)` holds that
same rate. Both durations are positive, finite, and may be fractional. Omit a
stage to give it zero duration. Equal start and end rates are valid. The clock
for decline starts after both durations, at elapsed day `decline_start_days`.

For ramp length L, initial rate R, and peak Q, the rate is
`R + (Q - R) * t/L`. The direct volume over any ramp interval is its length
times the mean of its two end rates. The plateau volume is Q times its length.

For local decline age u use the Arps rate equation and its instantaneous
nominal decline, with D in reciprocal days and dimensionless b in [0, 1].

```text
q(u) = Q * (1 + b*D*u)^(-1/b)         b > 0
q(u) = Q * exp(-D*u)                  b = 0
D(u) = D / (1 + b*D*u)
N(t) = integral from 0 to t of q(s) ds
```

Zero D gives a constant rate. With a terminal nominal decline d, require
`0 < d < D` and positive b. The unique switch at
`u_s = (D-d)/(b*D*d)` starts an exponential with rate `q(u_s)` and decline d.
Its absolute elapsed day is available as `terminal_start_days`, or None
when no terminal was declared. Rate, cumulative, and rate derivative match
at this switch. At ramp and plateau ends, rate and cumulative match.
The stage change can change slope. A terminal decline equal to D would
start exponential immediately, expressible directly with b=0.

`rate_at_days(t)`, `cumulative_at_days(t)`, and
`volume_between_days(start, stop)` use nonnegative finite elapsed days.
An empty interval returns zero. Integrate intersections with each stage
using local rate, local nominal decline and interval width. This preserves
small tail increments where subtraction of global cumulative loses precision.
Date methods `rate(at)` and `volume(start, stop)` also support
`decline.forecast` and its existing `ForecastRow` convention. A month uses
its actual days and can span multiple knots, including fractional ones.
The first row is the reference with zero increment and zero forecast
cumulative. A month-end rate is the rate immediately after that day.

### Evidence

A ramp is a trapezoid and a plateau a rectangle. A hand-worked case checks them
with the decline that follows: 0 to 120 bbl/day in 10 days (600 bbl), 5 days at
120 bbl/day (600 bbl), then a rate that halves every 20 days, which adds
1200/ln 2 bbl over the next 20 days. No published ramp and plateau example was
found.

Rfour Energy, ["Arps decline: a practical guide"](https://rfourenergy.com/blog/arps-dca-practical-guide),
a company web page with its author's own worked values and not a reviewed
article, checks the decline and its terminal switch (Example 4, Table 6):
1000 bbl/day, 0.80 per year, 8 % per year effective terminal decline and a
10 bbl/day limit give 0.822 and 1.326 million bbl for b = 0.5 and 0.9, switching
at 21.5 and 11.9 years of 365.25 days.

The records serialize to JSON and `wellkit.call("decline.forecast", ...)`
accepts the curve. Its rejections are `invalid_date`, `invalid_number`,
`invalid_b`, `invalid_ramp`, `invalid_plateau`, `invalid_terminal_decline`,
`before_anchor` for an early date, `invalid_time` for a negative elapsed day,
`invalid_interval` and `numeric_range`. Inputs are taken as
exact, so there is no uncertainty estimate.

## Fit cumulative against elapsed time

`decline.fit_cumulative_time(points, *, origin, cumulative_origin_bbl, basis,
b, decline_bounds_per_day, max_iterations=128)` accepts
`CumulativeTimePoint(at, cumulative_bbl)` in strict date order. The only
basis in this contract is `surface`. Supply the observed cumulative datum
at origin, even when there is no row at origin. A row there must match the
datum exactly. Accept nondecreasing cumulative, including zeros and repeated
totals without deleting them. Dates may have gaps. Require three dates
strictly after the origin for fixed b and four for free b, and positive
increment somewhere. No base offset or origin is inferred.

For each date i fit the cumulative increment `Y_i = N_i - N_origin` by
unweighted least squares in volume. For given D and b, let G be cumulative
from zero with unit initial rate. The positive initial rate is profiled as
`Q = sum(G_i * Y_i) / sum(G_i^2)`. Search D within caller-supplied finite
bounds, including zero if allowed. Supply b in [0, 1] to hold it fixed, or
explicitly supply None to search [0, 1]. A declared b is stable; None is
experimental ([stability](../docs/stability.md)). A bounded deterministic search
examines minima sampled on each profile, refines their brackets with
SciPy, and compares endpoints explicitly. Every refinement must succeed
before the fit reports `converged`. The fit raises `fit_not_converged`
when a refinement fails, including on iteration exhaustion. Convergence
describes the sampled searches. [SciPy bounded scalar minimization](https://docs.scipy.org/doc/scipy/reference/optimize.minimize_scalar-bounded.html)

With free b, `status` is `"bound_limited"` when b or D rests on a bound, and
`"b_unidentified"` when the interval of b reaches 0 or 1 or cannot be computed.
In both cases `model` is None; `free_b` holds the candidate and the interval:
every b with SSE(b) <= SSE_min (1 + F(0.95; 1, n − p)/(n − p)), D and q0
refitted, n the dates after origin and p = 3 (2 with equal decline bounds).
Source and limits are in the [API reference](../docs/python-api/decline.md#free-b).
Each error of a cumulative volume carries into the next, so this interval is too
narrow. For that reason a free b is experimental here: it warns, and
`wellkit.call` rejects it. Declare b, or fit rates. A published interval for
correlated errors, or field data, would promote it. The sensitivity diagnostic
below does not decide the status.

Published cases, with b fixed: NIST StRD
[Misra1a](https://www.itl.nist.gov/div898/strd/nls/data/LINKS/DATA/Misra1a.dat),
[Misra1b](https://www.itl.nist.gov/div898/strd/nls/data/LINKS/DATA/Misra1b.dat),
[Misra1c](https://www.itl.nist.gov/div898/strd/nls/data/LINKS/DATA/Misra1c.dat),
[Misra1d](https://www.itl.nist.gov/div898/strd/nls/data/LINKS/DATA/Misra1d.dat)
and [BoxBOD](https://www.itl.nist.gov/div898/strd/nls/data/LINKS/DATA/BoxBOD.dat).
These are laboratory data, not well data. Their curves are cumulative Arps with
b = 0, 1/3, 2/3, 1/2 and 0: q0 = b1 b2, and D = b2, 1.5 b2, 3 b2, 2 b2 and b2.
One unit of x is taken as 10 days, so q0 and D divide by 10 and no time is
rounded. The fit reaches the certified values within 1e-8 relative.

The result includes the fitted `Arps` model (None for a refused free b), fitted incremental volumes and
residuals (observed minus model) in bbl, RMSE, objective evaluation count,
active bounds and local identification status. The diagnostic examines local
shape sensitivity near the selected parameters after eliminating amplitude,
and, when b is free, decline. A zero decline leaves free b unidentified.
Short histories, nearly linear histories and observations late in a
saturated curve can show weak sensitivity. The diagnostic can report weak
identification at an active bound. An identified result indicates local
numerical sensitivity only. The residuals of cumulative
observations can be correlated and can vary in variance over time.
Fitting interval volumes, rates in time, and rate against cumulative each
defines a separate loss. See also [classic rate–cumulative fit](decline-rate-cum-bounds.md).

## Invert a rate-limited volume target

`decline.solve_target_eur(*, anchor, historical_bbl, target_total_bbl,
q0_bbl_day, b, minimum_rate_bbl_day, decline_bounds_per_day)` solves for the
sole unknown, the initial nominal decline D of a single classical Arps
segment. Anchor is the start of remaining production, with history already
known as of that instant. Supply a strictly positive rate floor smaller than Q,
and finite decline bounds with positive upper bound. The condition is the
first crossing of the stated constant rate. The input target includes
history. The returned `TargetEUR` contains the model, historical, remaining,
and total bbl, the elapsed day and rate at the crossing, and the forward
total-minus-target residual in bbl.

Let `x = log(Q / q_min)` and `exprel(y) = (exp(y)-1)/y` with value one at
zero. In the log-rate coordinate the age and volume at the rate floor are

```text
age = x * exprel(b*x) / D
remaining = Q * x * exprel((b-1)*x) / D
```

The remaining volume decreases strictly with positive D, so its inverse is
unique within the bounds. Reevaluate rate and interval volume at the crossing.
A target at or below history or a solved D outside the bounds is infeasible.
A floor equal to Q makes the crossing immediate independently of D and is
ambiguous. Zero floor is asymptotic for positive decline. Above-Q floor is
infeasible. At zero D there is no finite positive-age crossing. The result
does not include staged, terminal, economic cash-flow, or infinite-time
inversion. Cutting at the target volume is a distinct forward workflow.

`wellkit.call("decline.solve_target_eur", request)` is method contract version 1.
The relations are the exact Arps ones
([Arps, 1945](https://doi.org/10.2118/945228-G)); `b` is in [0, 1]. Inputs are
taken as exact, so the result carries no uncertainty estimate. Rejections are
`invalid_date`, `invalid_number`, `invalid_b`, `invalid_bounds`,
`asymptotic_target`, `ambiguous_target`, `infeasible_target` and
`numeric_range`.

Two published cases check it.

- Rfour Energy, ["Arps decline: a practical guide"](https://rfourenergy.com/blog/arps-dca-practical-guide), worked example 3 and Table 5, a company technical page with the
  author's own worked values: qi 1000 bbl/d and a 50 bbl/d limit, targets of
  1.735, 2.836 and 5.47 million bbl for b = 0, 0.5 and 1 give the page's Di of
  0.20 per year, and 592 bbl/d with 0.843 million bbl produced gives 0.154.
- Rahaman et al., [conference paper on arXiv](https://arxiv.org/abs/2505.12333),
  Semutang gas field Well 5: 2.6755 to 0.03 MMscf/d with 10,941.9205 MMscf
  produced, targets 11,139.34587 and 14,021.9205 MMscf, gives D = 0.0134 per
  day (b = 0) and 0.0039 per day (b = 1). The arithmetic does not depend on the
  volume unit. The paper's text prints a harmonic life of 22,611 days and its
  equation prints 2611; the formula gives 22,611.

## Evidence and alternatives

- [Arps, Analysis of Decline Curves (1945)](https://doi.org/10.2118/945228-G)
  supplies the exponential, hyperbolic and harmonic rate law.
  [Robertson, Generalized Hyperbolic Equation (1988)](https://doi.org/10.2118/18731-MS)
  describes the generalized transition. The switch above follows by solving
  instantaneous nominal decline for the terminal level.
- aRpsDCA uses a linear buildup and shifted decline, and fits cumulative
  with bounded volume loss. Its cumulative fitting examples omit zero
  totals and allow a wider b domain. [Pinned buildup source](https://github.com/cran/aRpsDCA/blob/5120098359dc523463e3c018411a796837246a0b/R/s3.R#L117-L151)
  [Pinned cumulative fit](https://github.com/cran/aRpsDCA/blob/5120098359dc523463e3c018411a796837246a0b/R/bestfit.R#L273-L369)
  [Pinned cumulative examples](https://github.com/cran/aRpsDCA/blob/5120098359dc523463e3c018411a796837246a0b/tests/fit_and_plot_from_Np.R)
- pyResToolbox uses a nominal reciprocal-time terminal decline, and inverts
  a rate-limited target for initial nominal decline in its two-hyperbolic
  model. [Pinned source](https://github.com/mwburgoyne/pyResToolbox/blob/575c783bfa78b4eb1beaefa352455a64d76a15d2/pyrestoolbox/dca/dca.py#L784-L880)
  [Pinned continuity and integration tests](https://github.com/mwburgoyne/pyResToolbox/blob/575c783bfa78b4eb1beaefa352455a64d76a15d2/pyrestoolbox/tests/test_dca.py#L185-L269)
- Petbox MH converts annual secant initial decline and annual tangent
  terminal decline. Its monthly equivalent uses an average month, and
  some segments permit a wider b domain. [Pinned MH source](https://github.com/petbox-dev/dca/blob/a37d1506c175707c7dfdc8cc7505f6a35d37efab/petbox/dca/primary.py#L1125-L1195)
  [Pinned equivalence test](https://github.com/petbox-dev/dca/blob/a37d1506c175707c7dfdc8cc7505f6a35d37efab/tests/test_dca.py#L3669-L3694)

The read-only Wellkit 5K inventory report and its contracts table record
these distinctions and identifies sensitivity to fit objective, calendar and
continuation rules. Wellkit keeps nominal inputs, explicit stages and actual
calendar months. The existing finite date-boundary `Schedule` remains
available for explicit conventional segments and resets. Cumulative fitting
loads SciPy on demand. Staged projection and rate-floor inversion use closed
form calculations. The fit applies to a single classical decline curve.

[Independent executable expectations](../evaluation/classic_production.py)
use synthetic cases, explicit formula values and quadrature, through the
installed public API. Run from an isolated directory with the wheel installed.
