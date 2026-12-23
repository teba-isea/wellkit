# Single-well statistical decline

The Python module is `wellkit.statistical_decline`. Its `objective` is stable.
The fit and the other exports are experimental and may change. The fit covers
one surface-oil history at one release cutoff with rates in bbl/day.
Logarithms are natural and use the numerical magnitude of the supplied rate.
Times, nominal decline, and half-life use one declared age unit.

## Curve

Use Arps' hyperbola, as given in [Equinor's original parametrization][arps].
`Curve(q0, decline, b)` takes finite `q0 > 0`, `D >= 0`, and `0 <= b <= 1`.
For age `t >= 0`,

```text
log q(t) = log(q0) - log1p(b*D*t)/b
q(t) = exp(log q(t))
q(t) at b=0 = q0 exp(-D*t)
```

Use `log_rate`, `rate`, `log_rate_gradient`, and `rate_gradient`. The latter two
differentiate in order `(q0, decline, b)`, with continuous derivatives at the
physical boundaries. `integral(start, stop, power=1)` integrates `q^k` for
`k` equal to 1 or 2. `integral_gradient` uses the same parameter order. With `h`
the interval length and `d = D/(1+b*D*start)`,

```text
L(z) = log1p(z)/z, F(y) = -expm1(-y)/y, L(0) = F(0) = 1
integral = q(start)^k * h * L(b*d*h) * F((k-b)*d*h*L(b*d*h))
integral to infinity = q(start)^k / ((k-b)*d)
```

Omit `stop` for the tail. The tail requires `D > 0` and `k > b`. Finite
intervals include zero length. A first-power integral is a volume in bbl when
age advances in active days at full operation. Otherwise its units are
(bbl/day) × age unit. Second-power integrals have squared rate units × age
unit. The continuous curve alone represents capacity before future
availability.

`Curve.from_theta(theta)` and `curve.to_theta()` use the interior transform
from [Lee and Mallick][lee] and [Equinor][arps].

```text
q0 = exp(theta[0] - theta[1])
b = logistic(theta[2])
D = exp(-theta[1])/(1-b)
```

The inverse requires `D > 0` and `0 < b < 1`. The physical curve retains
exponential, harmonic and constant limits. Out-of-range floating-point
calculations raise `WellkitError`.

## Loss and noise

`objective(theta, observations, *, loss, weights, prior=None,
previous_residual=None)` compares the Arps curve of `theta` with observations.
It is stable in Python and through `wellkit.call`, except for the `prior`
option. The weighting and the two losses are a method defined by Wellkit. The
links below record the public code they started from.

### Terms

- `theta` is the triple of dimensionless coordinates of the transform above.
  `q0` has the rate unit of the observations, `D` is per unit of age and `b` is
  a fraction.
- An **observation** is `Observation(age, rate, availability, restart=False)`.
  `age` is nonnegative time since the curve origin in any unit, strictly
  increasing. `rate` is a positive volume per active time, in a unit that need
  not match the age unit: `q0` uses the rate unit, while `D` and the half-life
  use the age unit. `availability` (tau) is the active fraction of the observed period,
  `0 < tau <= 1`. `restart` breaks the residual lag before this row.
- A zero rate has no logarithm and is rejected. A measured zero month stays in
  the history with exclusion `measured_zero`.
- `weights` is `Weights(half_life, availability_power)`. Both are required.
- `loss` is `Noise(sigma, phi, p)` or `PowerLoss(power, scale)`.
- The result is `Loss(total, data, penalty, weights, gradient)`. `data` is the
  weighted sum over observations, `penalty` is the prior term, `total` is
  their sum, `weights` holds the effective weight of each observation and
  `gradient` is the analytic derivative of `total`.

### Weights

`half_life` (H) is in the unit of age, or `None` to drop recency. The
`availability_power` (a) is nonnegative, and zero drops exposure weighting.
The raw weight of row i is `tau_i^a * 2^(-(t_last-t_i)/H)`. The weights are
then scaled so their sum equals the sum of tau. A raw weight that underflows
becomes zero and its row contributes nothing. Availability scaling of
innovation variance is separate from weighting. Neither operation rescales
observed volumes.

### Power loss

`PowerLoss(power, scale)` takes a power from 1 to 2 and a scale of `"log"` or
`"rate"`, both required. With c_i the curve rate at age t_i, the residual is
`log(c_i) - log(y_i)` on the log scale and c_i minus y_i on the rate scale. The
data term is the weighted sum of absolute residuals to the power, dimensionless
on the log scale and in the rate unit to that power on the rate scale. The gradient
is in theta order. For power one, the subgradient at an exact residual of zero
is zero. `previous_residual` is rejected for this loss. The separate form of
[Equinor's curve loss][loss] motivated it.

### Noise loss

With `Noise`, `data` is a weighted negative log likelihood and the gradient is
in `(*theta, sigma, phi, p)` order.

The generalized-normal AR(1) equations follow [Equinor's likelihood][noise].
For `r_i = log(y_i) - log(q_i)`, define `v_i = r_i - phi*r_(i-1)` and
`a_i = sigma*sqrt(tau_i)`. Each retained observation contributes one
innovation, independent of spacing on the age axis. Its negative log density
on the **log-rate** response is

```text
log(2 a_i / p) + lgamma(1/p) + abs(v_i/a_i)^p
```

At the first observation, `previous_residual` supplies a known lag if given.
Without a known lag and at each later `restart`, use a zero-mean Gaussian
with variance `s^2 = sigma^2*Gamma(3/p)/(Gamma(1/p)*(1-phi^2))`.
This is a moment-matched approximation for non-Gaussian innovations and uses
unit availability at the stationary boundary. `Noise(sigma, phi, p)` uses
`sigma > 0`, `0 <= phi < 1`, `1 < p <= 2`. `p=2` gives an innovation
standard deviation of `sigma * sqrt(tau/2)`. With `phi=0`, a supplied lag
or unit availability makes the first observation agree with the independent
Gaussian density. The objective has no rate-scale Jacobian.

`Prior` adds independent negative log densities. Its defaults match
[Equinor's regularization][prior]. The curve term is a normal in theta with
configurable `theta_mean`, `theta_sd`, and `theta_strength` (defaults zero,
one and 0.0001). The other terms are Gamma(shape 1.5, scale 1) on sigma,
Beta(2, 100) on phi and Beta(10, 10) on p−1. Configure or disable each pair
via `sigma_gamma`, `phi_beta`, and `p_beta`. Set `prior=None` to drop all
penalties. With Beta terms enabled keep trial values in their open support.
Density constants are included. A selected prior is an input and must come
from information available by cutoff.

### Prior

The `prior` option is experimental. Its defaults are copied from public code
without a published reason, and passing a `Prior` warns with
`wellkit.ExperimentalWarning`. `wellkit.call` refuses it with
`experimental_operation`. With no
prior the penalty is zero.

### Errors and uncertainty

`invalid_statistical_input` covers invalid records, unordered ages, a wrong
loss or weights type and a lag supplied with a power loss. `numeric_range`
covers results outside floating-point range. The result is a deterministic
score. It states no confidence interval, and it is comparable only between
curves scored on the same observations, loss and weights.

## As-of monthly history and fit

Call `fit_monthly(reports, start=..., cutoff=..., clock=..., time_unit=...,
options=...)` with 5U `MonthlyReport` records. Require `clock="calendar"`
or `"productive"` and `time_unit="day"` or `"month"`. Day uses actual days.
Month uses elapsed fractions of each actual calendar month, so complete
calendar months have midpoint ages 0.5, 1.5 and so on. Productive age
increments by measured active days, or by active days divided by the full
month length. Use 5U release selection before age construction.

Use the midpoint of each eligible observed interval and active rate
`V/A` for both clocks. The calendar clock ages even during closures.
The productive clock stops during measured closures. Known exposure still
advances productive age when volume is missing or zero. Unknown cumulative
exposure makes later productive ages unavailable. Exclude incomplete coverage,
missing volume, missing exposure, closures, measured zeros and positive rows
whose productive age is unavailable. Return the full 5U history and labeled
exclusions. A release at cutoff can cover a month-to-date interval if its
coverage reaches cutoff. Never reconstruct volumes or exposure across a gap.
Reset the residual at the next retained row after an exclusion by default.
`gap_policy="retained"` explicitly links successive retained rows.

`FitOptions` records `weights`, `prior`, `gap_policy`, `bounds`,
`initial`, and `max_iterations`. Its weights default to
`Weights(half_life=None, availability_power=2)`. Bounds are pairs in objective gradient
order and may fix a coordinate by setting both limits equal. The defaults
are theta in [-25, 25], sigma in [0.001, 5], phi in [0.000001, 0.99] and
p in [1.000001, 1.999999]. Use a log-linear fit on retained rows to initialize
theta, residual scale from that fit, and start phi at 0.66 and p at 1.5.
Clip the initial point to the declared bounds. A supplied `initial` uses
objective gradient order. Require more retained rows than free parameters,
with at least two distinct retained ages. Insufficient support raises
`insufficient_history`.

Use bounded L-BFGS-B with an analytic gradient and an internal log sigma
coordinate. Load NumPy and SciPy only at a numerical operation. Return
solver success, status, message, iteration count, starting point, bound
contacts, final objective and gradient. A finite unconverged candidate remains
available for diagnosis, while `median_rate(age)` raises `fit_not_converged`.
The median is the fitted zero-residual curve, unconditional on the last
observed residual and conditional on fitted parameters. It is an instantaneous
active rate with no correction for arithmetic mean. Forecast age must be at
or after cutoff on the declared clock. If productive age at cutoff is
unknown, `median_rate` raises `unknown_cutoff_age`. Caller-supplied future
age and availability define operations. On a productive-day clock, integrate
over active age to obtain volume without multiplying by availability again.
On a calendar-day clock, multiply each segment's integral by its availability.
For a month-clock midpoint delivery, multiply active rate by actual active days.

## Comparability and uncertainty

[5I and 5K][lab] distinguish the Equinor native model and Lab's adapter. On
the fully exposed synthetic E case of 5K, monthly clock ages, the weighted
log objective, and the default prior coincide near the solution. Lab fits
calendar-average `V/L` with unit availability and predicts an approximate
unconditional arithmetic mean by multiplying the midpoint rate by
`exp(s^2/2)*L` for full future exposure. Wellkit uses active rate and observed
exposure, provides the median, avoids interpolation, reports convergence,
and uses a bounded solver. The independent evaluator applies Lab's
delivery formula solely for the fully exposed comparison. At partial
availability the inputs differ. Parameters can be weakly identified,
especially with short records or near-constant rates. This contract establishes
numerical behavior on synthetic data. It supplies no uncertainty intervals or
calibration claims.

[arps]: https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/dca/decline_curve_analysis.py#L326-L613
[lee]: https://doi.org/10.1007/s13571-020-00245-8
[noise]: https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/dca/models.py#L743-L840
[prior]: https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/dca/models.py#L47-L94
[loss]: https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/dca/decline_curve_analysis.py#L36-L241
[lab]: https://github.com/teba-isea/wellkit-lab/tree/a71c58ab207070c4b2ee0914b8d2e277baa70112/research
