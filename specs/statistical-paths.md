# 5W single-well statistical production paths

## Inputs and delivery

Call `wellkit.statistical_decline.forecast_paths(fit, *, horizon, seed,
simulations=1000, availability=1.0, monthly=None, interruptions=None,
previous_residual=None, restart_months=())` with a converged
[5V monthly fit](statistical-decline.md) and known age at its cutoff. Supply an
exclusive end date after cutoff. Rows partition `[fit.cutoff, horizon)` at
calendar month boundaries, with partial first and last months allowed. Dates
use midnight and 24-hour calendar days. The 5U operating scenarios are uniform
availability, one `MonthlyAvailability` per intersected month, or dated
`Interruption` intervals within the forecast window. These inputs are mutually
exclusive except for the default scalar of one. Availability is scenario
input, independent of past report revisions released after cutoff.

Let A be the active days in a forecast row, L the number of covered calendar
days, and tau = A/L. Integrate the fitted capacity curve over each interval of
constant availability u, using the [5U delivery integral](production-clock.md)
and [5V Arps integral](statistical-decline.md):

```text
B = sum of d * u * integral q(x) dx for calendar age
B = sum of d * integral q(x) dx for productive age
```

Here x is the fitted age starting at cutoff, q is the fitted active rate in
bbl/day, and d is 1 for day-based fits and the number of days in the full
calendar month for month-based fits. Calendar age advances by segment days/d.
Productive age advances by active segment days/d. A closed segment advances
calendar age and contributes zero volume. This integrates the central curve
instead of sampling its midpoint, including for month-based fits. The result
B is the zero-residual delivered volume in bbl. Availability reduces delivered
volume once and separately scales the variance of new log-rate innovations.

## Residual process

Use one residual multiplier per producing forecast row, shared across its
operating segments. Let (sigma, phi, p) be the fixed fitted 5V noise, where
sigma > 0, 0 <= phi < 1 and 1 < p <= 2. A known lag r from
`previous_residual` is an as-of log-rate residual supplied by the caller,
in natural logs on the bbl/day rate basis. For example, compute
`log(observation.rate) - fit.curve.log_rate(observation.age)` from a retained
observation when it represents a lag appropriate for the issue. Passing zero
supplies a known zero lag. By default the forecast draws a boundary residual
and never automatically reads a historical lag.

On the **first producing row** a supplied lag takes precedence over a restart
marker, as in 5V. Without a supplied lag use the boundary law. At later
producing rows use the boundary law if the month appears in `restart_months`
or follows one or more fully closed rows. Otherwise use the transition. A
partial closure within a producing row has no automatic restart. Full closures
produce exactly zero, draw no residual and do not change cumulative volume.
A restart marker identifies an intersected calendar month by its first day.
The history fit's gap policy applies to fitting. Forecast boundaries use these
rules.

```text
Transition: r_i = phi * r_lag + sigma * sqrt(tau_i) * e_i
            density(e) = p / (2 Gamma(1/p)) * exp(-abs(e)^p)
Boundary:   r_i ~ Normal(0, s^2)
            s^2 = sigma^2 * Gamma(3/p) / (Gamma(1/p) * (1-phi^2))
Delivery:   V_i = B_i * exp(r_i)
Cumulative: C_i = sum(V_j for j <= i on the same trajectory)
```

The transition and boundary follow the [5V likelihood](statistical-decline.md).
Boundary variance uses unit availability and is moment-matched for p != 2.
Boundary draws are independent of prior rows, and all new random draws are
independent across paths. The recurrence steps once per retained producing
row. The physical age interval affects the decline curve, while the row
availability affects the innovation scale. For p=2 and a fixed lag m with
variance zero, the first log multiplier has mean phi*m and variance
sigma^2*tau/2. Each subsequent linked row has log mean phi times the preceding
mean, variance phi^2 times the preceding variance plus sigma^2*tau/2, and
covariance with the preceding row equal to phi times the preceding variance.

## Outputs and limits

`PathForecast` records `cutoff`, `horizon`, `clock`, `time_unit`, `seed`,
`months`, and two read-only float64 matrices, `monthly_paths` and
`cumulative_paths`. Matrix shape is (simulations, rows). Each `PathMonth`
records `month`, `start`, `stop`, `active_days`, `start_age`, `end_age`,
`central_volume`, and `monthly` and `cumulative` volume summaries. All
volumes are in bbl of surface oil. Cumulative volume begins at zero at
issuance. For each column and matrix independently, `VolumeSummary` reports
the arithmetic `mean` and petroleum **exceedance** `p90` (low), `p50`
(median), `p10` (high). These are ascending statistical quantiles 0.10,
0.50 and 0.90 using linear interpolation at index (n-1)*q in the sorted
sample. Never sum percentiles. A percentile sequence need not be a trajectory.

The local random generator accepts a Python integer seed from 0 to 2^64-1.
Same inputs, seed and numerical environment reproduce the paths. Bit streams
across numerical library versions are unspecified. There are 1 to 100,000
simulations and at most 2,000,000 path-month cells across either matrix.
Working memory beyond the two matrices scales with the number of simulations
and calendar segments, not the path-month product. Importing the public module
defers NumPy and SciPy. Existing stable Python and JSON interfaces are unchanged.
Invalid fit type, dates, seed, count or restart inputs raise `invalid_paths`.
Excessive size raises `path_limit`. A failed fit or unknown cutoff age uses
`fit_not_converged` or `unknown_cutoff_age`. Numeric overflow and positive
delivery rounding to zero raise `numeric_range`. Availability errors use the
existing 5U codes.

## Source and interpretation

Pinned Equinor [point predictions][point] approximate marginals as lognormal
using a scaled stationary standard deviation. Its [mean test][point-test]
sets exposure to one and uses Gaussian noise. Native [path simulation][paths]
uses a Gaussian lag draw followed by an innovation at the first step when no
lag is supplied. Its [cumulative forecast][cumulative] uses mean exposure
spacing and interpolates. The [pinned cumulative tests][path-test] distinguish
native point predictions and simulated accumulations. Equinor labels P90 as
the ascending 90th percentile. 5W uses the 5V boundary on the first row
itself, actual future operations and empirical marginals from the delivered
trajectories. Lab's adapter uses calendar-average rates and unit exposure for
its E comparison. The [5I study and 5K inventory][lab] describe these as
separate contracts. Wellkit has no Equinor or Lab runtime dependency.

The ensemble represents fitted log-residual variation conditional on one fit,
its parameters, the initial residual choice and a future operating scenario.
Parameter and model uncertainty, future availability uncertainty, changes in
regime and multiwell dependence are outside this model. Finite ensembles have
sampling error. Synthetic numerical checks establish the forecast equations.
They provide neither empirical calibration nor a reserves assessment.

Run `evaluation/evaluate_statistical_paths.py` with the wheel installed in
an isolated environment. Before the candidate, the normal wheel from
`8a9af979ada7a24c85143e5b2f89893cbb72664c` ran the 5V example from an
external Python 3.11 environment and rejected the evaluator with exit 1
and `ImportError: cannot import name 'forecast_paths'`.

[point]: https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/dca/adca/well.py#L1453-L1535
[point-test]: https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/tests/adca/test_well.py#L292-L310
[paths]: https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/dca/models.py#L310-L377
[cumulative]: https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/dca/adca/well.py#L1537-L1596
[path-test]: https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/tests/adca/test_well.py#L451-L519
[lab]: https://github.com/teba-isea/wellkit-lab/tree/a71c58ab207070c4b2ee0914b8d2e277baa70112/research
