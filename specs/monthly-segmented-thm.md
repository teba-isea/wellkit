# Segmented THM and its monthly fit

## Curve

Stable, with its [terminals and their published evidence](petbox-decline-options.md#published-evidence-of-the-terminals).

`decline.SegmentedTHM(q0_bbl_day=Q, decline_per_day=D, final_b=B, telf_days=T)`
evaluates the three-segment approximation at real elapsed days. It exposes
`knots_days`, `rate(days)` in surface bbl/d, `cumulative(days)` in surface bbl
from age zero, and `volume(start_days, stop_days)` in surface bbl over a
half-open interval with positive duration. The curve has finite positive
initial rate, nominal decline and transition age, finite nonnegative query
ages, and final exponent in [0, 2]. The early exponent is 2.

Sources are [Arps (1945)](https://doi.org/10.2118/945228-G),
[Fulford and Blasingame (2013), equations 1–5](https://doi.org/10.2118/167242-MS),
and [Fulford (2018), Appendix A](https://doi.org/10.15530/urtec-2018-2903036).
The [pinned public implementation, three-segment branch](https://github.com/petbox-dev/dca/blob/a37d1506c175707c7dfdc8cc7505f6a35d37efab/petbox/dca/primary.py#L1304-L1339)
also specifies the knots and segment exponents. This section describes the default three-segment approximation. See
[General Arps and terminal THM options](petbox-decline-options.md) for
optional exponents, terminal phases and calendar gaps.

```text
a = (0, (e-1)*T, (e+1)*T)
b = (2, 2-(2-B)/e, B)
z = log(1+b*D*u)/b
q(u) = Q*exp(-z)
D(u) = D/(1+b*D*u)
V(0,u) = (Q/D)*expm1((b-1)*z)/(b-1)
```

Here `u` is elapsed time since the start of a segment. At zero exponent,
use `z = D*u`. At unit exponent, the last quotient is `z`. Pass the
end rate and nominal decline to the next segment. The cumulative sum and
nominal decline are continuous at each knot, as is rate. Integrate directly
over the intersections of the requested interval and the segments to avoid
loss of precision when differencing late cumulative volumes. Reject values
outside the supported floating-point range with `numeric_range`. The range
of exponents is specific to segmented THM.

## Calendar fitting

This fit is not a public function. It is part of the
[monthly forecast with fallback](monthly-assumed-decline.md#monthly-forecast-with-fallback), which
runs it as Recipe P and then with the lease-scaled starting rate.

The fit uses complete, first-of-month `decline.MonthlyVolume` measurements and a
month-end cutoff. Data after the cutoff never inform the result. The fitted
months start at the earliest highest positive
calendar-average rate and end with the last report. Chronological order determines ties before
perturbation. Duplicate months and invalid or partial observations in
the candidate window are errors. Missing months in the fitted period are
errors. The message states how many months are missing and which is the first.
Months before the peak or after the last report are not counted. No gaps are
filled. A measured zero inside the period is retained.

Divide each accepted monthly total by its actual calendar days. The first
selected month's midpoint is model age zero. Use midpoint-to-midpoint days to
fit against observed average bbl/d, an approximation distinct from fitting
integrated historical volumes. The fit gives initial rate, annual
effective secant decline, final exponent and end of linear flow, within
[bounds](#recipe-p), except that the second fit has
[its own range](monthly-assumed-decline.md#method-and-second-fit) for the initial rate. Convert
the annual fraction once using the early segment exponent and 365.25 days
per nominal year, as obtained by inverting the Arps rate equation.

```text
D = expm1(-2*log1p(-annual_fraction))/(2*365.25)
```

The residual is the difference of natural logs after adding 0.000001 bbl/d to
both rates. Its loss is soft L1 with scale 0.35. See the
[SciPy least-squares cost function](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.least_squares.html).
Use bounded trust-region reflective least squares starting at the midpoint
of each bound, with up to 400 evaluations. Require finite results and solver success.

Return all requested future months with volumes integrated over real
calendar boundaries. The forecast with fallback reports the fitted parameters and
the active bounds, and handles an unsupported or failed fit.

## Recipe P

Recipe P is the first fit of the forecast with fallback. The caller cannot change it. It
selects the first peak, retains zeros, requires at least four observations and a positive maximum, and uses parameter bounds
in the following order.

| Parameter | Lower | Upper |
| --- | ---: | ---: |
| Initial rate (bbl/d) | 10 | 10000 |
| Initial annual secant decline (fraction) | 0.000001 | 0.8 |
| Final exponent (dimensionless) | 0.5 | 1.5 |
| End of linear flow (days) | 5 | 50 |

Use a log offset of 0.000001 bbl/d and soft L1 scale 0.35. Draw one
multiplicative normal factor per selected observation with mean one
and standard deviation 0.000001, using a new PCG64 generator initialized
with seed 20261220.
The perturbation applies to fit rates only, after window selection.
Use exact calendar integration with no forecast rescaling. The public
[THM fitting example at the pinned revision](https://github.com/petbox-dev/dca/blob/a37d1506c175707c7dfdc8cc7505f6a35d37efab/README.rst#L415-L502)
illustrates fitting choices. The calendar workflow and seed belong to the
recipe.

## Scope of evidence

The standalone acceptance script uses an installed public API. Independent
rate calculations and numerical quadrature check the continuous boundary
conditions and analytical integrals at fractional knots, including short
late intervals. The recipe check uses two fixed synthetic series with and
without a measured zero. Its per-period relative tolerance is 0.0002
because local optimization and finite differences can vary across versions.
A successful solve, especially on a parameter bound, is no guarantee of
unique parameters or field accuracy. These are deterministic point forecasts
with no calibrated uncertainty bands, pressure corrections, or uptime
adjustments.

The THM curve uses Python's standard library. NumPy and SciPy are runtime
dependencies of the wheel and are imported only when solving a fit.
