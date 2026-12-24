# Windowed rate-time Arps fits and EUR sensitivity

## Fit contract

The API is `wellkit.decline.fit_rate_time(points, options, *, origin,
start=None, stop=None, weights=None, b=None, b_bounds=None)` with a
`RateTimeOptions`. It is stable with `method="ordinary"`, and with `"soft_l1"`
for a declared b; `"ransac"`, and `"soft_l1"` with `b_bounds`, are
[deprecated](../docs/stability.md#deprecated-decline-options).
It returns `RateTimeResidualFit`. `eur_sensitivity`
is stable with `method="ordinary"` and `"soft_l1"`.

```python
options = RateTimeOptions(
    rate_bounds_bbl_day=(1.0, 500.0),
    decline_bounds_per_day=(0.0, 0.2),
)
fit = fit_rate_time(points, options, origin=start, start=start, stop=stop, b=0.5)
```

Supply exactly one of a fixed `b` in [0, 1] or `b_bounds=(lower, upper)` with
0 ≤ lower < upper ≤ 1. Supply finite bounds with 0 < qlo < qhi and
0 ≤ Dlo < Dhi. A `RatePoint` is an instantaneous surface oil rate in bbl/day
at the start of a calendar date. The model is anchored at `origin`, even without
a measurement on that date; a selected row before it raises
`time_before_anchor`. The half-open window `[start, stop)`, either end optional,
selects rows. Read row types and dates to locate the window. Only selected
rows enter rate validation, ordering, scaling, initialization, fitting and
diagnostics. Selected dates must be strictly increasing. Calendar gaps retain
their elapsed days. Selected rates must be finite and nonnegative. Zero rates
remain observations and no transform, imputation or automatic
window or family selection takes place. Supply a window representative of the
decline regime. A rate affected by shut-in is a zero observation here.

Use Arps time-rate equations 10 and 13 with nominal decline D in inverse days,
age t in calendar days and q0 in bbl/day. At b = 0, q(t) = q0 exp(−Dt).
Otherwise q(t) = q0 (1 + bDt)^(−1/b), including the harmonic case at b = 1.
[Arps (1945)](https://doi.org/10.2118/945228-G).

All methods use predicted rate minus observed rate as the residual r. Bounds
apply at `origin`. Use at least three observations for fixed b or
four for free b. A wholly flat or nondecreasing series, or a fit on the
physical D = 0 boundary, raises `non_declining_fit`.

- `ordinary` minimizes Σ w r². It is the reference for this API.
- `soft_l1` requires a positive `loss_scale_bbl_day`, s. Minimize
  Σ w 2s²(√(1 + (r/s)²) − 1), the `soft_l1` loss of
  [SciPy](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.least_squares.html)
  with `f_scale=s`.
- `ransac` requires `RansacControls(seed=..., threshold_bbl_day=..., trials=...)`.
  A seeded PCG64 samples two distinct rows for fixed b or three for free b
  per trial. Fit the bounded ordinary objective to each sample. A candidate
  row agrees if |r| ≤ the positive rate threshold. Require a strict majority
  and at least one more point than the parameter count. Rank by the number
  of agreements, then agreement SSE, then first draw. Refit once with the
  ordinary objective on the winning agreement set. Recompute agreement for
  the final curve and require the same minimum count. There is no fallback.
  [Fischler and Bolles (1981)](https://doi.org/10.1145/358669.358692).

Weights are `(date, weight)` pairs, exactly one for each selected row,
dimensionless, finite and nonnegative; none are filled in, and `weights=None`
is weight 1 for every row. w multiplies the loss of the row, not the residual,
so s keeps its meaning. A zero weight removes the row from the fit, from RMSE
and from R², which are otherwise weighted means; the row is still predicted.
`ransac` takes no weights.

With free b the solver also starts from b at one tenth and nine tenths of its
bounds and keeps the best. `status` is `"converged"`, or `"bound_limited"` or
`"b_unidentified"` with `model` None. The result carries the candidate and the
approximate 95 % interval of b in `free_b`; status, equation, source and limits
are in the [API reference](../docs/python-api/decline.md#free-b). The sum of
squares there is the weighted one. With `soft_l1` and free b, which is
deprecated, the fit is refitted at the two b bounds and each must raise the
objective by more than `4 σ² / sqrt(1 + (σ/s)²) * n/(n - 3)` times the mean
weight of the fitted points, with `σ = 1.4826 median|r|`. No published rule
supports this, so no interval is reported and `wellkit.call` rejects it.

`RateTimeOptions.max_nfev` caps each nonlinear solve and defaults to 500.
RANSAC performs at most `trials + 1` solves. Repeatability is for the same
input order, options and numerical environment. The result includes a
composable `Arps` model, controls, selected and fit-support indices, final
consensus indices for RANSAC, predictions, residuals, all-window RMSE and R²,
final solver status, final solve evaluations, active bounds, attempted
trials, and successfully fitted hypotheses. Indices refer to the original
zero-based input order. R² can be negative. A solver that exhausts its budget
or cannot produce a finite converged solution raises `fit_failed`.
Successful trial fits with no adequate agreement raise `no_consensus`.
A reported boundary or converged local fit does not establish parameter
identifiability or a global optimum.

Other fit rejections use `invalid_window`, `invalid_observation`,
`invalid_options`, `invalid_b`, `insufficient_data`, `numeric_range` or
`missing_dependency` on `WellkitError`. Invalid options include use of a
loss scale or RANSAC controls with a different method. NumPy and SciPy load
when a solve is needed. `RateTimeFixedB` keeps its transformed objective and
outputs, which differ from this one at the same b. These records support Wellkit JSON envelopes.

### Evidence for the fit

The rate law is Arps (1945) as above. Published case, free b:
[NIST StRD Bennett5](https://www.itl.nist.gov/div898/strd/nls/data/LINKS/DATA/Bennett5.dat),
y = b1 (b2 + x)^(−1/b3), 154 observations. It is magnetism data from a
laboratory, not from a well: its curve is an Arps curve with rate −y, t = x,
b = b3, D = 1/(b2 b3) and q0 = −b1 b2^(−1/b3). Time is taken as round(1e5 x)
whole days (1e6 would pass the last date Python holds). That rounding alone
moves the optimum by 6e-7 in q0, 5.3e-6 in D and 2.4e-5 in b, computed with
SciPy outside the library; the tolerances of the test, 2e-6, 2e-5 and 5e-5
relative, cover it. Against the optimum of the rounded data the fit is within
3e-7.

soft_l1 and weighted fits have no published case. On 16 synthetic rates with
and without three gross outliers, b fixed and free, unweighted and weighted,
eleven of the twelve fits agree with an optimum computed from the equations by
Nelder-Mead from five starts to 9e-7 relative in the parameters and 4e-13 in the
objective ([evaluator](../evaluation/evaluate_decline_fits.py)). The twelfth,
ordinary weighted least squares with free b on the outliers, ends on a bound of b
in both and returns no model. That is the error of the
numerical method, not of a forecast. No parameter uncertainty is estimated.

## EUR sensitivity contract

`eur_sensitivity(points, *, start, stop, b_scenarios, as_of, historical_bbl,
minimum_rate_bbl_day, options)` fits each distinct, explicit b with the same
window and controls. A finite exponent outside [0, 1] fails its scenario
with `invalid_b`. An empty list, duplicates or nonnumeric or nonfinite exponents
raise `invalid_scenarios`. Require a finite positive rate cutoff and finite
nonnegative historical surface oil in bbl, supplied through the start of
`as_of`, with `as_of >= stop`. An invalid as-of date, history or rate cutoff
raises `invalid_eur`. History must cover the intended historical production.
The library does not infer it from rate samples.

Let Q = q(as_of), A = D/(1 + bD(as_of − start)), L = ln(Q/q_limit), and u
be elapsed calendar days from as_of. For Q > q_limit, remaining duration is
expm1(bL)/(bA), with limit L/A at b = 0. Remaining bbl is the integral of
Q(1 + bAu)^(−1/b) over that duration. Substituting rate for time gives
Q/A × [−expm1(−(1 − b)L)]/(1 − b), with limit QL/A at b = 1.
For Q ≤ q_limit, both remaining duration and volume are zero. EUR adds
measured history once to remaining volume. Model volume before as_of never
enters the sum. No terminal change, uptime profile, economic model,
calendar rounding or additional horizon limit applies.

Each scenario reports b, its fit when available, duration from as_of,
remaining bbl and EUR bbl, or a machine-readable failure. The aggregate
reports the common as_of, history and cutoff, scenario results in input
order and min/max EUR for successful scenarios. These are scenario sensitivity
limits. Incomplete bands expose failures. Both limits are null if all
scenarios fail. Extrapolation assumes the fitted decline persists to the
rate cutoff. Scenario membership and the declared cutoff determine the
range. The range has no probability or confidence interpretation.

### Stable scope, evidence and uncertainty

`wellkit.call("decline.eur_sensitivity", request)` is method contract version 1.
It accepts `method="ordinary"` and `"soft_l1"`. A request with `"ransac"` is
rejected with `experimental_operation`, field `options.method`. Each scenario is
the stable `fit_rate_time` with that declared b, so `"soft_l1"` needs no other
evidence of its own. The [evaluator](../evaluation/evaluate_decline_promotion.py)
checks that the two agree.

The rate law and the remaining volume are exact Arps relations
([Arps, 1945](https://doi.org/10.2118/945228-G)). The fit is a bounded
numerical least squares. On 37 rates generated by the Arps law over 1080 days
with b = 0, 0.5 and 1, the measured relative error of the fitted q0 and D is at
most 3e-16. That is the error on exact data, not on measurements. The published case is Rfour Energy, ["Arps decline: a practical guide"](https://rfourenergy.com/blog/arps-dca-practical-guide), worked example 3 and
Table 5. It is a company technical page with the author's own worked values,
not a peer-reviewed source. It prints EUR 1.735, 2.836 and 5.47 million bbl
for qi 1000 bbl/d, Di 0.20 per year, a 50 bbl/d limit and b = 0, 0.5 and 1,
with 0.824 and 0.843 million bbl produced after three years for b = 0 and 0.5.
It prints no table of measured rates, so the check rebuilds the points from the
printed curve and therefore tests the EUR arithmetic more than the fit. For
b = 1 the page prints no history; the check computes it by hand.

Rates are in bbl/day, volumes in bbl, elapsed time in calendar days and decline
in inverse days. No parameter, measurement or forecast uncertainty is
estimated.

## Comparison boundaries

At the 5K pinned revision, pyResToolbox's rate-time exponential and harmonic
fits apply linear RANSAC to log(q) and 1/q. The hyperbolic fit applies it to
q^(−b) at each b on a grid and ranks the fits on rate R². A separate log-rate
RANSAC slope checks the window and initializes modified hyperbolic fits.
The shared regression uses a threshold derived from full-fit MAD and can
fall back to full OLS. Duong uses a separate nonlinear fit. Its pinned tests
cover clean recovery, windows, outliers, and Python/Rust replay. Its
`decline_b_range` keeps a rate-RMS neighborhood on the grid and integrates
from the fitted origin. [Pinned DCA source](https://github.com/mwburgoyne/pyResToolbox/blob/575c783bfa78b4eb1beaefa352455a64d76a15d2/pyrestoolbox/dca/dca.py#L896-L1420)
[Shared regression](https://github.com/mwburgoyne/pyResToolbox/blob/575c783bfa78b4eb1beaefa352455a64d76a15d2/pyrestoolbox/shared_fns/shared_fns.py#L300-L402)
[Pinned tests](https://github.com/mwburgoyne/pyResToolbox/blob/575c783bfa78b4eb1beaefa352455a64d76a15d2/pyrestoolbox/tests/test_dca.py#L803-L1117).

Wellkit's 5L modular monthly flow already offers bounded soft-L1 with
optional log residuals and an offset. It fits monthly mean rates, including
the explicit P recipe. This API uses the existing bounded solver behavior
and the existing Arps model, with instantaneous observations and a common
raw-rate residual for fitting and consensus. The threshold, fit window,
selection criteria and EUR accounting above define Wellkit behavior.
