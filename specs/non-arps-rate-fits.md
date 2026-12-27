# Duong, stretched exponential and power-law exponential rate fits

Use `decline.fit_rate_time(points, spec, origin=...)` for dated instantaneous rates in bbl/day.
Use `decline.fit_monthly_rate_window(reports, options=..., history_start=..., cutoff=...)`
for monthly oil volumes in bbl and exposure in days. Pass the same family options to either
function. `DeclineRateCandidate(label=..., options=...)` puts the monthly fit beside an
`ArpsRateCandidate` on reserved months.

| Options | Rate bound describes | Additional bounds |
| --- | --- | --- |
| `DuongFitOptions` | Instantaneous rate at the declared `anchor` date | Dimensionless daily-convention `a > 0`, `m > 1` |
| `SEPDFitOptions` | Instantaneous rate at age zero | `tau_days > 0`, `0 < n <= 1` |
| `PLEFitOptions` | Instantaneous rate at age zero | `d_hat_per_day_n >= 0`, `d_infinity_per_day >= 0`, `0 < n <= 1` |

Each pair is finite and strictly increasing, with a positive rate lower bound.
The caller supplies `origin` for dated rates or `history_start` for monthly volumes.
They set calendar age zero even when training starts later. Duong's rate anchor can
be anywhere strictly after age zero. Its training ages must be positive. The anchor
can follow some training points because the age evaluator works on either side of
it. The date-based forecast interface starts at the anchor or later.

## Equations and sample

For numerical age `u = age / (1 day)` and the corresponding Duong anchor age `u_A`:

```text
Duong q(u) = q_A (u/u_A)^(-m) exp[a/(1-m) (u^(1-m) - u_A^(1-m))]
SEPD  q(t) = q_0 exp[-(t/tau)^n]
PLE   q(t) = q_0 exp[-d_hat t^n - d_infinity t]
```

`start` and `stop` filter the sample to an inclusive start and exclusive stop.
Point weights and month weights are explicit (date, weight) pairs. A zero weight
excludes a point or month from the solve. The monthly path fits volume divided by
reported active days, using the instantaneous model at the calendar midpoint
as an approximation of the active-day mean. Release rules and missing, incomplete
and measured-zero month exclusions match monthly Arps. Within-month producing-day
timing is unknown. This can matter in early rapid decline or during intermittent production.
Comparison measures active-rate errors on shared scored months. THM's existing
monthly recipe fits a different sample and returns forecast volumes, so it is
outside this comparison contract.

## Objective, solver and status

There must be more positive-weight observations than free parameters. Fit
`sum(w * L(predicted - observed))` in (bbl/day)², using squared errors with
`method="ordinary"` or `L(e) = 2 s² (sqrt(1+(e/s)²) - 1)` with
`method="soft_l1"` and positive `loss_scale_bbl_day=s`.
The robust loss acts on the residual before the observation weight.
RMSE always uses squared rate errors. Weight scale changes the loss without
changing the curve. Dated `r_squared` is null for a zero weighted variance.

The fit screens a bounded shape grid with the amplitude profiled out, following
the preview Duong method. It runs bounded trust-region least squares from the best
point in each of the three best exponent bands. PLE replaces one grid start
with a bounded log-rate regression profiled over the exponent. At a fixed
exponent, the log rate is linear in the log initial rate and the two decline
coefficients. The regression supplies a start for the declared rate objective.
`max_nfev` applies per nonlinear start.
If a tested feasible reference materially improves the best converged loss, the fit
refuses. Multiple starts improve coverage of the search and cannot guarantee
a global optimum. Monthly fits include the bounded attempts and their objectives.

The smallest singular value of the loss-adjusted Jacobian provides a local
identification screen in the solver coordinates. The scale for rate is its fitted
amplitude. Duong's other coordinates are log(a) and log(m−1), SEPD uses log(tau)
and n, and PLE uses n and log1p of its coefficients above their lower bounds, scaled
by the square root of the greatest age and greatest age respectively. A direction
is weak if its smallest singular value is at most 1e-6 times the largest,
at or below 1e-8 times the norm of the rate-scaled observations, or at most
four times the residual loss scale estimated from degrees of freedom.
PLE at the pure exponential limit can only determine a
combined decline coefficient or have an irrelevant exponent. This local screen
is a warning about parameter precision. It gives neither confidence intervals
nor an extrapolation error bound.

Both result types retain a fitted curve under `parameters_unidentified`,
`bound_limited` or `evaluation_limit`. The last status retains a budget-limited
curve only if its loss is within the numerical acceptance floor based on the
zero-rate objective. A budget-related refusal names `options.max_nfev`.
Its stored coefficients reproduce the predictions. Read them
as one feasible curve under the declared bounds. The `converged` status means
neither warning fired. A comparison scores a retained curve even when its
coefficient status is weak, and reports the fit status with the scores.
This is especially important for SEPD and PLE when the window covers only a short
part of their decline. Check a later holdout before relying on the long tail.

[Independent acceptance](../evaluation/evaluate_non_arps_rate_fits.py) uses
published equations, noiseless and noisy synthetic recovery, differential
evolution and optional petbox-dca curve kernels fitted on the same data.

## Sources

The rate equations come from [Duong (2011), equation 5 and appendix A (A-9)](https://doi.org/10.2118/137748-PA),
[Valkó and Lee (2010)](https://doi.org/10.2118/134231-MS), and
[Ilk et al. (2008), equations 8–10](https://doi.org/10.2118/116731-MS).
See [Duong](duong.md), [SEPD](sepd.md), and [PLE](ple.md) for the parameter
conventions and the supported forecast and integration domains.
