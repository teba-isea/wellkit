# Transformed monthly rate fitting

## Status and scope

Stable for `decline.fit_monthly_rate_window` with
`TransformedRateOptions`, both methods, and a declared `b`. `b_grid` and
`start_rule` are [deprecated](../docs/stability.md#deprecated-decline-options).
That public form takes
`start`, `stop` and `weights` as the
[rate fit](historical-rate-window.md#public-form) does, and with a declared b it
reports a vanishing curve in `diagnostics` instead of refusing it: the screen is
a Wellkit rule. With `b_grid` the screen
excludes the trial as described below. This contract fits an Arps
curve to monthly active rates. Each fixed exponent has a certified
transformed-space objective on the declared bounds. A declared grid selects
an exponent using training rate errors. This is an extension to historical
rate-window fitting after the first port.

## Inputs and sample

- Pass monthly reports and ordered month boundaries `history_start` and
  `cutoff`. Only months before the cutoff and information released on or
  before it can enter the fit.
- Window dates `start` and `stop`, the `weights` pairs and the deprecated
  `start_rule="latest_peak"` follow the
  [historical rate window](historical-rate-window.md). The rates are
  measured monthly volume divided by active days, in bbl/d. The age in days
  is the calendar midpoint counted from `history_start`, including when the
  fit uses a later window. Monthly active mean rates approximate
  instantaneous midpoint rates.
- `weights` multiply the loss: one (month, weight) pair per selected month, 0
  excludes, and omitting them means all 1. Measured zero, absent or incomplete
  reports and zero-weight months retain their exclusion reasons. At least 3
  months are required for fixed b and 4 for a grid.
- `TransformedRateOptions` requires finite increasing bounds on initial rate
  `rate_bounds_bbl_day` and nominal decline `decline_bounds_per_day`. Their
  lower bounds must be positive and nonnegative, respectively.
  `method` is `ordinary` or `soft_l1`. Soft-L1 requires both
  `transform_scale` (dimensionless) and `loss_scale_bbl_day` (bbl/d),
  finite and positive. Ordinary requires neither scale.
- Supply exactly one of `b` and `b_grid`. Each exponent is 0 or in
  `[1e-6, 1]`. A grid contains 2 to 101 strictly increasing exponents.

## Transform and fitting

Let r be the unweighted sample median in bbl/d, with the mean of the
middle two rates for an even count. For positive rate q, apply the Box–Cox
power transform to the dimensionless ratio q/r with power −b.

```text
z(q) = ln(q/r)                           b = 0, logarithmic
z(q) = [1 - (q/r)^(-b)] / b              b > 0, reciprocal at b = 1
z(q) = -expm1(-b ln(q/r)) / b            equivalent stable evaluation for b > 0
```

The Arps rate equation implies a line at each fixed exponent.

```text
q(t) = q0 exp(-D t)                      b = 0
q(t) = q0 (1 + b D t)^(-1/b)             b > 0
z(q(t)) = alpha - beta t
alpha = z(q0),   beta = D (1 - b alpha)
q0 = r exp(alpha)                        b = 0
q0 = r (1 - b alpha)^(-1/b)               b > 0
D = beta / (1 - b alpha)
```

The loss is a weighted sum of L(e) over the retained months, where
e is the predicted line value minus z(q).

```text
L(e) = e^2                               ordinary
L(e) = 2 s^2 (sqrt(1 + (e/s)^2) - 1)     soft_l1
```

Here s is `transform_scale`. It is approximately a relative rate error
near r. The derivative is `dz = (q/r)^(-b) dq/q`, so at positive b the
same s allows larger relative errors at high rates and smaller ones at
low rates. Changing r affects the soft-L1 optimum for positive b. A
large residual has bounded influence in soft-L1, but an extreme age
can still exert substantial leverage.

The physical bounds form a convex quadrilateral in (alpha, beta).
The transformed weighted loss F is strictly convex for distinct ages
and positive weights. Evaluate the unconstrained stationary point
using centered and scaled ages, and minimize F on each polygon edge.
A nonpositive unconstrained beta is reported as a diagnostic.
A nonpositive unconstrained `1 - b alpha` is reported as
`nonpositive_unconstrained_intercept`. The constrained candidate still qualifies.

For a feasible candidate x, the first-order convexity inequality
bounds its objective excess by the largest linearized decrease to
a vertex v. Apply the bound in transformed units.

```text
gap = max_v grad(F)(x) · (x - v)
Z = max(1, max_i |z_i|)
P = max(1, max_(v,i) |line_v(t_i) - line_x(t_i)|)
tolerance = 1e-8 F(x) + 64 (2^-52) n Z P
```

The candidate qualifies when gap is at most tolerance. Use the best
edge point in preference to a feasible interior candidate when the edge
objective is at most the interior objective plus the gap tolerance and
the edge point passes its own certificate. Equal objectives favor a
smaller gap. Wide bounds and cancellation at an edge can exhaust
floating-point precision, which can cause an otherwise valid fit to fail.

Contacts use the historical fit's scaled contact rule with q0 divided by
the lesser of the largest retained rate and upper q0 bound, and D
multiplied by the last retained midpoint age.

### Vanishing curve

Smooth log rates by a centered median over 5 retained months, reduced to
3 next to the ends. At the first month set the smoothed log rate to the
median of the observed log rate, the second smoothed log rate and
`m2 + 2 (m2 - m3) (t2 - t1) / (t3 - t2)`. Mirror at the last month.
With 3 retained months use the last observed log rate in the first
calculation, then use the new first smoothed value at the last month.
Let s_i be the resulting smoothed rate and V_i the effective weight times
s_i.

Mark a certified fit `vanishing_curve` when the months with predictions
below `s_i / 15` contribute over half of the sum of V_i and a feasible
curve of the same b predicts within a factor of 2 of s_i for months
contributing over half of that sum. Search for this witness at the lower
decline bound and at 60 log-spaced declines from
the greater of the lower bound and 1e-6 times the upper bound, through
the upper bound. At each decline consider the lower rate
bound and every `q0 = s_i / (2 S_i)` clipped to the rate bounds, where
S_i is the Arps rate for unit initial rate. Use the upper bound if S_i
underflows. Use a relative slack of 1e-12 at the factor-of-2 comparison.

This is a diagnostic screening rule based on synthetic validation.
Several adjacent months with rate-unit errors of 10 to 1000 times can
cause an erroneous mark. A collapse in only the first month is
indistinguishable from a spike in that month under this rule.

An accepted transformed fit can predict rates many times lower than the
observations, even without a `vanishing_curve` mark. Compare the errors in
bbl/d with the observed rates. `nonpositive_unconstrained_intercept` can
accompany a collapsed fit.

For every completed trial, use the same smoothed rates s_i and weights
V_i. Add `far_from_training_rates` to diagnostics when the months with
prediction ratios p_i/s_i outside `[0.5 - 0.5e-12, 2 + 2e-12]` account
for strictly more than half the sum of V_i. Exact factor-of-two predictions
are inside the band. This warning leaves the vanishing decision, fit
acceptance and grid selection as calculated. A marked curve can still
forecast well, and an unmarked curve can forecast poorly.

### Rate error and grid selection

Evaluate the curve with the same Arps rate kernel used for projection.
With d equal to predicted minus observed rate in bbl/d, report the
objective J as the weighted sum of L(d) using `loss_scale_bbl_day` for
soft-L1. Also report the weighted root mean squared error and weighted
mean of d in bbl/d. A log transform targets a median-like rate and a
reciprocal transform emphasizes low rates. These effects can produce
rate bias. No retransformation correction is applied.

Every grid trial uses the same months, weights and reference. Use J
among selectable trials, since F changes its metric with b. The tie
threshold is

```text
M(J_min) = sqrt(1e-11) J_min + 10 (1e-11) J0
J0 = sum_i w_i L(q_i)
```

Mark every selectable trial with J at most `J_min + M(J_min)` tied and
choose the smallest tied b. More than one tied value indicates that the
grid did not identify b. Also report whether the chosen b is an
endpoint of the declared grid. Fixed-b fits have absent grid flags.

## Outputs and rejections

The frozen Python records report the fitted Arps model, requested cutoff
and selected window, exclusions, observations, weights, median reference,
options and trials. A trial includes the same transformed and rate
objectives and rate errors as the selected fit, its certificate,
unconstrained line, physical contacts, diagnostics and tie flag. Each
observation includes its month, release date, midpoint age, observed and
predicted rates, effective weight and signed transformed residual.

- `invalid_window`, `invalid_weights`, `invalid_options`, and `invalid_b`
  identify inconsistent requests. Report validation follows the history
  route. A nonpositive rate reaching the transform raises `nonpositive_rate`.
- `insufficient_data` identifies too few retained months.
  `missing_dependency` identifies an unavailable numerical dependency.
- `numeric_range` identifies common data outside the numerical range or
  an unrepresentable fixed-b trial.
- `fit_failed` identifies an uncertified trial or an unrepresentable grid
  trial. A vanishing fixed-b trial also fails. A vanishing grid trial
  remains visible and is excluded from selection. A grid fails when no
  selectable trial remains.

The data and fit failures include window context and completed trial
information in grid order. Trial status is `ok`, `certificate_failed`,
`numeric_range` or `vanishing_curve`. Fields unavailable at failure
are null. The trial list is empty when fitting has not started.

## Synthetic cases and acceptance

The [frozen cases](cases/transformed-monthly-rate.json) and
`evaluation/evaluate_rate_curves.py transformed` give independent
expectations for the fitted parameters, objective and rate predictions.
The evaluator declares its objective and curve tolerances and checks the
returned certificate against its tolerance. Exact curves, boundary
contacts, late ages, very small weights, outliers, vanishing curves and
grid selection have separate cases. Agreement with a synthetic case
and the certificate concern the training objective. They supply no
forecast interval or statistical uncertainty for the chosen b.

## Sources and decisions

- J. J. Arps (1945), *Analysis of Decline Curves*, Transactions of the
  AIME 160, 228–247, rate–time equations for exponential, hyperbolic
  and harmonic decline. [Article](https://doi.org/10.2118/945228-G)
- G. E. P. Box and D. R. Cox (1964), *An Analysis of Transformations*,
  Journal of the Royal Statistical Society B 26(2), equation (1).
  [Article](https://doi.org/10.1111/j.2517-6161.1964.tb00553.x)
- M. Frank and P. Wolfe (1956), *An Algorithm for Quadratic Programming*,
  Naval Research Logistics Quarterly 3, 95–110, feasible linearization.
  [Article](https://doi.org/10.1002/nav.3800030109)
- M. Jaggi (2013), *Revisiting Frank-Wolfe*, equation (2) and the
  first-order convexity bound. [Article](https://proceedings.mlr.press/v28/jaggi13.html)

The median reference, losses, numerical tolerances, release and grid
rules and vanishing witness are Wellkit decisions.

## Evidence

With `method="soft_l1"` and a declared b the fit is a convex problem in two
parameters on the transformed line. The
[evaluator](../evaluation/evaluate_decline_promotion.py) compares it with SciPy's
own `soft_l1` loss on that line, with outliers, at b = 0, 0.5 and 1 and with
weights: the parameters agree within 1e-6. No published solved case was found.
It is stable on the same grounds as `"soft_l1"` in `fit_rate_time`.

Data set I of Anscombe (1973), as printed in
[Wikipedia](https://en.wikipedia.org/wiki/Anscombe%27s_quartet) (the paper was
not read), placed as logarithms of rate in eleven calendar months with b = 0,
gives the printed slope 0.500 within 0.001. These are regression data, not well
data. Calendar midpoints are unevenly spaced, so the same test also compares with
an independent ordinary least squares on the true dates to 1e-12. No published
case for b above 0 was found: the transform there is the exact Box-Cox line of
the Arps equation, checked on exact synthetic curves.
