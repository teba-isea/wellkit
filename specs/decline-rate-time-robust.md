# Windowed rate-time Arps fits and EUR sensitivity

## Fit contract

The experimental Python API is in `wellkit.decline`.

```python
options = RateTimeOptions(
    rate_bounds_bbl_day=(1.0, 500.0),
    decline_bounds_per_day=(0.0, 0.2),
)
fit = fit_rate_time_window(points, start=start, stop=stop, b=0.5, options=options)
```

Supply exactly one of a fixed `b` in [0, 1] or `b_bounds=(lower, upper)` with
0 ≤ lower < upper ≤ 1. Supply finite bounds with 0 < qlo < qhi and
0 ≤ Dlo < Dhi. A `RatePoint` is an instantaneous surface oil rate in bbl/day
at the start of a calendar date. The explicitly supplied half-open window
`[start, stop)` anchors the model at `start`, even without a measurement
on that date. Read row types and dates to locate the window. Only selected
rows enter rate validation, ordering, scaling, initialization, fitting and
diagnostics. Selected dates must be strictly increasing. Calendar gaps retain
their elapsed days. Selected rates must be finite and nonnegative. Zero rates
remain observations and no transform, imputation, weighting or automatic
window or family selection takes place. Supply a window representative of the
decline regime. A rate affected by shut-in is a zero observation here.

Use Arps time-rate equations 10 and 13 with nominal decline D in inverse days,
age t in calendar days and q0 in bbl/day. At b = 0, q(t) = q0 exp(−Dt).
Otherwise q(t) = q0 (1 + bDt)^(−1/b), including the harmonic case at b = 1.
[Arps (1945)](https://doi.org/10.2118/945228-G).

All methods use predicted rate minus observed rate as the residual r. Bounds
apply at the window origin. Use at least three observations for fixed b or
four for free b. A wholly flat or nondecreasing series, or a fit on the
physical D = 0 boundary, raises `non_declining_fit`.

- `ordinary` minimizes the sum of r². It is the reference for this API.
- `soft_l1` requires a positive `loss_scale_bbl_day`, s. Minimize
  Σ 2s²(√(1 + (r/s)²) − 1).
- `ransac` requires `RansacControls(seed=..., threshold_bbl_day=..., trials=...)`.
  A seeded PCG64 samples two distinct rows for fixed b or three for free b
  per trial. Fit the bounded ordinary objective to each sample. A candidate
  row agrees if |r| ≤ the positive rate threshold. Require a strict majority
  and at least one more point than the parameter count. Rank by the number
  of agreements, then agreement SSE, then first draw. Refit once with the
  ordinary objective on the winning agreement set. Recompute agreement for
  the final curve and require the same minimum count. There is no fallback.
  [Fischler and Bolles (1981)](https://doi.org/10.1145/358669.358692).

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
when a solve is needed. The existing stable rate-time API retains its objective
and outputs. These experimental records support Wellkit JSON envelopes.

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
