# 5AC historical monthly rate fitting

Stable for `wellkit.decline.fit_monthly_rate_window`. The window, weights and
free-b rule of the public function are in [Public form](#public-form). The rest
of this page defines selection and the solver as the kernel runs them, with
`window_start`, `last_n`, weight mappings, `half_life_months`, `base_weight` and
solver starts. The [reserved-month comparison](rate-curve-comparison.md) fits
through the public form.

## Public form

Keywords `start` and `stop` select months with start <= month < stop inside
`[history_start, cutoff)`; both are first days of months. `weights` are (month,
weight) pairs, exactly one per usable month in that window, before any
`latest_peak` trim. A weight is finite and 0 or more; 0 excludes the month and
None means all 1. The loss is `sum(w_i L(r_i))` with the weights as given. The
solver scales them to a mean of 1 and the reported objectives are scaled back.
`start_rule="latest_peak"` is [deprecated](../docs/stability.md#deprecated-decline-options): pass `start`.

For `b_bounds` with the ordinary loss, the 95 % profile interval of b is the one
of the [rate-time fits](decline-rate-time-refinement.md): refit q0 and D with b
held and keep every b whose weighted sum of squares stays within
`loss (1 + F(0.95; 1, n-3) / (n-3))`. A model is returned only when no parameter
rests on a bound and the interval reaches neither b bound. It assumes
independent errors of equal variance after weighting. With `soft_l1` and free b,
which is deprecated, no interval is computed.

### Evidence

The Ceres curve-fitting data (67 points of `y = exp(m x + c)`, read backwards so
that they decline) placed one per calendar month recover the printed m and c of
the [Ceres tutorial](http://ceres-solver.org/nnls_tutorial.html): m within
0.1 %, because calendar months have 28 to 31 days while x is evenly spaced, and
c within 0.001. These are curve-fitting data, not well data. Weighted, windowed
and soft-L1 fits are compared with an independent SciPy optimum from several
starts: the parameters agree to 2e-5 and the loss to 1e-8. NIST Bennett5 for
free b is run through [interval fits](interval-rate-fit.md), which share the
solver and the interval. `latest_peak` has no published case.

## Selection and solver

`history_start` and `cutoff` are ordered first-of-month dates defining the
history envelope `[history_start, cutoff)`. The latest report released by
cutoff (inclusive) supplies each month. The envelope defines both the months
audited and the model origin. Pass report volumes in bbl and measured exposure
in active days. For a month of length L with volume V and A active days,
fit the active rate V/A (bbl/day) at the calendar midpoint t, in elapsed days
from history_start. The midpoint is a proxy for monthly mean active rate. The
calendar clock advances across all gaps and the model does not infer when
during a month the well was active.
The training preparation drops partial months. The history envelope itself
must start and end on month boundaries.

## Window and exclusions

This section states selection with the names of the kernel. The public function
takes `start`, `stop`, `weights` and `start_rule` only, reports the applied
interval as `start` and `stop`, and has no age window or `last_n`.

Use optional first-of-month `window_start` and `window_stop` within the
history envelope for a half-open date interval. Omitted dates use the envelope
bounds. Alternatively use `age_window_days=(lower, upper)`, selecting midpoints
with lower ≤ t < upper and 0 ≤ lower < upper ≤ the envelope length in days. Supply
`last_n` to keep exactly the last N eligible positive-weight observations in
that interval. Alternatively request `start_rule="latest_peak"` to propose
and use the month with the largest eligible positive-weight active rate.
This is the only automatic start rule. Use the latest month on a tie. Keep
that month and the interval after it.
The peak can be a transient or an outlier. Inspect the proposal and choose
explicit dates when the peak does not represent a decline regime. The rule
neither scores windows nor changes the age origin.

The result reports `history_start`, `cutoff`, `window_start` and
`window_stop` (the calendar-month envelope of the applied interval),
`proposed_start` (only for the peak rule), and chronological
`exclusions` as (month, reason) pairs for every omitted month in the history
envelope. Apply reason precedence in this order:

1. `outside_window` for the explicit date or age filter.
2. The first applicable 5AB measured-history reason (`missing_report`,
   `closed`, `measured_zero`, `incomplete_coverage`, `missing_volume`,
   `missing_exposure`).
3. `zero_weight` for an eligible row assigned an explicit zero.
4. `before_last_n` or `before_proposed_start` for the optional left trim.

Explicit age bounds translate to the envelope of midpoint-selected months.
Last N trims to the oldest retained month. Peak trims to its proposed month.
The right edge stays at the end of the date/age selection, even if some final
months lack valid observations. Months outside the history envelope are
outside the audit. Invalid selections raise `invalid_window`. A fixed-b fit
needs three retained observations and a free-b fit needs four. An undersized window,
or fewer eligible rows than requested by last N, raises `insufficient_data`
with the actual and required counts, exclusions and window in error context.
The context also reports the requested date bounds and any requested age
bounds, even when the age interval contains no monthly midpoint.

## Objective and weights

Choose fixed b in [0, 1] or bounds in [0, 1] as in
[windowed Arps](decline-rate-time-robust.md). Use Arps equations 10 and 13:
`q(t) = q0 (1 + b D t)^(-1/b)` and `q(t) = q0 exp(-D t)` at b = 0.
Here D is nominal decline per day and q0 is in bbl/day at history_start.
[Arps (1945)](https://doi.org/10.2118/945228-G).

`weights` is an optional mapping keyed by first-of-month dates. For eligible
measurements inside the explicit date or age interval, before last N or peak
trimming, the keys must cover exactly those months. Keys for months starting
at/after cutoff are ignored with their values. All other extra keys, missing
keys, negative or nonfinite values, and nonnumeric values raise
`invalid_weights`. Zero excludes a row before data counting and start
selection. Default explicit factors are one.

Choose a base factor `base_weight` of `uniform` (1), `exposure` (A/L),
or `volume` (V). `half_life_months` must be finite and positive when supplied.
Multiply the base by the explicit factor and by
`2^(-m/H)`, where m is the ordinal calendar-month distance back from the
last retained observation and H is the supplied half-life in calendar months.
Gaps count as elapsed months. Normalize retained products to sum to the
number of retained observations using relative log weights. An effective
weight that rounds to zero is a `numeric_range` error. Report the effective
weights alongside the observed months, ages, rates and predictions. Volume
and exposure priorities change the estimator and do not establish a
measurement variance model.

For residual r = predicted minus observed, minimize `J = sum(w_i L(r_i))`
in (bbl/day)². Ordinary uses `L(r)=r²`. Soft-L1 uses
`L(r)=2 s² (sqrt(1+(r/s)²)-1)` with positive s in bbl/day. Multiply
the loss by w after applying robustness at the shared physical scale s.
This keeps the robust transition independent of the weight. Use
`RateTimeOptions` for the bounds, loss and default evaluation budget. The
calendar window route rejects RANSAC and 5V statistical options as
`invalid_options`. 5V already scales innovations by exposure and applies
weights to conditional log densities. A zero weight on a conditional term
would also need an explicit decision about lag state. This route models
neither AR(1), transformed rates, nor integrated-volume residuals.
[SciPy least squares, loss equations](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.least_squares.html).

## Solver and result

The primary solve is bounded trust-region reflective (`trf`). Override it
with `primary=FitStart(...)` and optionally supply an ordered sequence of
`alternatives` of the same type. Each attempt can choose `trf` or `dogbox`,
its own positive `max_nfev` or the `RateTimeOptions` budget, and its own
`initial` tuple in physical parameter order (q0, D, and b if free).
Explicit starts must be finite and inside bounds. The default start places
the largest retained rate at the first retained age. It estimates decline
at that age from the positive endpoint log-rate drop over the retained time
span, using zero decline when the last rate equals or exceeds the first.
It uses the midpoint b when free. For log drop g and elapsed time h, the
Arps decline producing that drop is `expm1(b g)/(b h)` for positive b and
`g/h` at b = 0. Map decline at the first age a back to the history origin
with `D0 = D_at_a/(1 - b D_at_a a)` when the denominator is positive.
Otherwise start from the upper decline bound. Reduce D0 as needed so the
upper q0 bound can produce the chosen first-age rate if the decline bounds
allow it, then map the rate back through the Arps equation. Apply the
physical bounds to the seed. Fit ages and the model origin stay unchanged.
Use the last retained midpoint age as the scaling time span. This historical
fit can report a converged zero-decline boundary and does not require
monotone observations.

Try the primary first, advance only after a failed attempt, and return the
first eligible converged finite fit. Use a single objective comparison for
every finite solver success, independent of residual signs. Let τ = 1e-11
(the solver's gradient, step and objective tolerances), J the candidate
objective, and J0 the loss of predicting zero on the retained data with
the same normalized weights and loss scale. Reject if any feasible
reference has objective Jref satisfying

`J - Jref > sqrt(τ) J + 10 τ J0`.

The relative allowance is conservative because a solver termination
test measures a step or gradient, not the error in the objective. The
absolute floor allows solver-scale error near a zero objective and scales
with the physical units and robust loss. These are numerical allowances,
not statistical confidence limits. A true constrained optimum cannot be
beaten by a feasible reference in exact arithmetic. This rule can reject
a materially dominated stationary local minimum. Passing the finite set
of comparisons cannot certify global optimality or detect every stall.
Raw-rate fits are not convex in general. Free b with soft-L1 is the
most exposed. Its default fit can raise `fit_failed` or return a local
solution that every reference misses. A fixed-b fit from a custom start
can also stop at a local solution.
A second call with a different primary start is advisable. Compare the
objectives for the same data, weights and loss. An alternative start
runs only after a failed attempt and cannot expose an accepted local
solution. Agreement between starts does not prove global optimality.

Build references only on the retained support using the same loss, weights,
history origin and bounds. Use 17 values equally spaced in log(1 + D T)
including the endpoints, where T is the last retained age in days. Use
fixed b or both bounds and their midpoint. At each pair let x be the
predictions for unit q0 and y the observed rates. For ordinary loss clip
sum(w x y) / sum(w x²) to the rate bounds (use upper if denominator
vanishes). For soft-L1 bisect the rate bounds 48 times using the sign of
sum(w x r / hypot(s, r)), the objective derivative divided by 2s.
This derivative is monotone. Retain the lowest grid objective and check
bounded TRF from the grid winner, candidate and default seed. A finite
feasible iterate provides a witness even at the check budget. Rescore
with the fit kernel. A failed check without a usable iterate contributes
no witness. Never substitute a reference for the requested solution.

Each solver success thus costs an additional 17 or 51 profiles (48
derivative passes for soft-L1) and three TRF checks with at most 100
reported function evaluations each, excluding finite differences. The
median time per fit was 3 to 8 ms for 12 to 120 months in warm runs on
one machine with one BLAS thread. This is an observation, not a limit. The
requested budget and evaluation count apply only to the requested solve.
Grid storage is linear in the number of observations. The attempt fields
`reference_objectives_bbl_day2` and `improvement_tolerance_bbl_day2` report
the checks and threshold in physical units, with None for unavailable
values and an empty reference tuple when the solver failed.

Every attempt reports its method, requested
budget, start after clipping, convergence, status, message, evaluations,
initial and final objective and active bounds as available. Report contact with the nearest
bound c when the distance is at most 32 τ max(1, |c|), capped at one
percent of the interval width. Use q0 divided by the smaller of the
maximum retained rate and q0 upper bound, D multiplied by T and b unchanged.
This includes small interior offsets from reflective steps. Contact does
not establish a binding physical constraint. Missing contact does not
establish an interior optimum, because a solve can stop farther inside
where the objective is flat. All attempts
on the same support and loss and their objectives are comparable. If every
attempt fails, raise `fit_failed` and include the attempts, window and
exclusions in structured error context. Check for budget exhaustion,
nonfinite results or a materially better feasible reference. Inspect the
window and bounds, increase the budget for exhausted solves or supply
an alternative TRF start in physical units. Invalid input never triggers a
retry. A successful result includes the composable physical Arps model,
all used attempts and the objective in physical units. Numerical
convergence is local and does not establish parameter identifiability,
regime validity, uncertainty bounds, or predictive skill.

The [synthetic case](cases/historical-rate-window.json) declares its
parameter tolerance and calendar expectations. The
[independent evaluator](../evaluation/evaluate_historical_rate_window.py)
checks those inputs through the installed public API, including a profiled
exponential reference, an intentionally leaked revision, late-window
regressions based on the independent review, ordered recovery after a poor
explicit start, and noisy, flat, increasing and bound-limited controls.

## Relation to earlier work

Wellkit already has exact monthly-volume fits including a recency-weighted
exponential, instantaneous rate-time date windows with ordinary, soft-L1
and RANSAC losses, 5U/5AB release selection and exposure, and 5V conditional
log-rate weighting and an optimizer status. Those entry points retain their
contracts. 5AC combines 5AB selection and the bounded raw-rate Arps approach
in an opt-in monthly-rate route.

Equinor dca `well` splits a prepared series by count, fraction, exposure or
date. Cleaning and interpolation can cross the split unless the input is
frozen first. Its recency term is attached to the selected clock and combined
with squared exposure, with weights normalized to total exposure. Held-out
innovation scoring is conditional on earlier holdout residuals. This
does not measure the same quantity as a fixed-issue forecast. 5I recorded a
synthetic change from 1,633.12 to 1,820.35 bbl when post-cutoff data entered
cleaning. This route uses no future cleaning, tuning, prior or holdout
scoring. Equinor's `solver` wraps transformed BFGS and accepts a finite
objective even when SciPy reports failure, with an automatic Nelder–Mead
retry for nonfinite output. Here bounds are enforced during the solve,
retries require explicit caller choices, and finite failure stays a
failure. Neither solver establishes a global optimum.
[Pinned well split and fit](https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/dca/adca/well.py#L390-L477)
[Pinned solver policy](https://github.com/equinor/decline-curve-analysis/blob/ec1e3bf3774d18f5fa7f1de7411c35ff4dd33ebc/dca/models.py#L539-L606)
[Lab 5I](https://github.com/teba-isea/wellkit-lab/blob/c7d4f204dcdcfe754082ada0cf9091fbe29b7a16/research/5i.es.md)
[Lab 5Y matrix](https://github.com/teba-isea/wellkit-lab/blob/c7d4f204dcdcfe754082ada0cf9091fbe29b7a16/research/5y-matrix.csv).
