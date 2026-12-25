# Curve objective

The Python module is `wellkit.statistical_decline`. Its `objective` scores one
Arps curve against observed rates. Logarithms are natural and use the numerical
magnitude of the supplied rate. Times, nominal decline, and half-life use one
declared age unit.

The one-well statistical fit, its paths, its batches and the `prior` option of
`objective` were removed. A study found that their ranges held the observed
volumes less often than stated. Use
[`production.volume_prediction_interval`](../docs/python-api/production.md) for
a range of future volume.

## Curve

Use Arps' hyperbola, as given in [Equinor's original parametrization][arps].
The curve has finite `q0 > 0`, `D >= 0`, and `0 <= b <= 1`.
For age `t >= 0`,

```text
log q(t) = log(q0) - log1p(b*D*t)/b
q(t) = exp(log q(t))
q(t) at b=0 = q0 exp(-D*t)
```

`theta` uses the interior transform from [Lee and Mallick][lee] and [Equinor][arps].

```text
q0 = exp(theta[0] - theta[1])
b = logistic(theta[2])
D = exp(-theta[1])/(1-b)
```

Out-of-range floating-point calculations raise `WellkitError`.

## Loss and noise

`objective(theta, observations, *, loss, weights,
previous_residual=None)` compares the Arps curve of `theta` with observations.
It is stable in Python and through `wellkit.call`. The weighting and the two losses are a method defined by Wellkit. The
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
  weighted sum over observations, `total` is
  their sum (the penalty is 0, so `total` equals `data`), `weights` holds the effective weight of each observation and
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

### Errors and uncertainty

`invalid_statistical_input` covers invalid records, unordered ages, a wrong
loss or weights type and a lag supplied with a power loss. `numeric_range`
covers results outside floating-point range. The result is a deterministic
score. It states no confidence interval, and it is comparable only between
curves scored on the same observations, loss and weights.

[arps]: https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/dca/decline_curve_analysis.py#L326-L613
[lee]: https://doi.org/10.1007/s13571-020-00245-8
[noise]: https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/dca/models.py#L743-L840
[loss]: https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/dca/decline_curve_analysis.py#L36-L241
