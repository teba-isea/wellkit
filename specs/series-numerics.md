# Bounded root and R² fit quality without state

## Status and scope

Autonomous standard-library Python >=3.11 specification, without new
dependencies or vendor code/data. Exact base:
`67a5f6f062f89256eb364a7266ef10536a7f74f6`. It completes these TODO.md items,
without editing it:

- L78: `Root search with explicit function and interval.`
- L80: `Fit quality calculation (R²) without session state.`

No partial parts of these two items remain within this contract.
It does not implement curve fitting, global optimization, model selection or
automatic interval search. It only adds numerics.py and its own tests/spec/fixture;
it modifies no other series, infrastructure, indices or configuration.

## Numeric domain and units

Numeric inputs are exact Python int/float, excluding bool and subclasses, finite
and within float range. Rejects NaN, infinities, strings and integers outside
that range. None only represents a missing value in R² pairs. Zero and negatives
are valid. Calls do not read session state or mutate inputs.

For root, x, lower, upper and x_atol share a unit; x_rtol is dimensionless;
f(x) and f_atol share another unit. For R², observed and predicted of all pairs
must have the same magnitude/unit, resolved by the caller. R² is dimensionless.
There is no dimensional analysis or implicit unit conversion.

## Bisection with explicit function and interval

```python
from wellkit._kernels.series.numerics import bisect_root
r = bisect_root(lambda x: x*x - 2, lower=1, upper=2,
                x_atol=1e-12, x_rtol=1e-12, f_atol=0, max_iter=100)
assert r.converged
assert abs(r.root - 1.4142135623730951) < 4e-12
```

`bisect_root(function, *, lower, upper, x_atol, x_rtol, f_atol, max_iter)` requires
a scalar, deterministic callable **continuous** on the closed interval.
Continuity is a caller precondition: it cannot be verified with a finite number
of evaluations. A discontinuous sign jump can satisfy the width criterion without
a mathematical root. Uniqueness, global root, smallest root or detection of roots
without sign change is not guaranteed either.

The search operates on floats: lower/upper are converted to finite float and must
satisfy lower < upper **after conversion**. For example, consecutive integers that
round to the same float do not form a valid interval. Both endpoints are evaluated
once, even if the first returns zero. The function receives floats and must return
a finite int/float in the common domain; its output is normalized to float. Its
errors/rounding/underflow are the function's responsibility.
It does not accept None as an answer or automatically recover an invalid point.

An endpoint returning **exactly zero** is an accepted root with status
`endpoint` (left precedence). Otherwise strictly opposite signs are required; if
there are none, it fails with `not_bracketed`, even if a residual fits f_atol.
Thus a large tolerance does not replace a valid bracket. It does not multiply
values to check sign, avoiding overflow/underflow.

The three tolerances are explicit, finite and non-negative; x_atol and x_rtol
cannot both be zero. f_atol=0 requires exact zero for the residual criterion.
`max_iter` is a positive integer, without bool. No hidden defaults are set.
After validating the bracket, it accepts an endpoint with |f| ≤ f_atol, left
first, with status `residual`. This guarantees only the declared residual, not an
x error bound independent of slope.

In each step it computes a float midpoint from the exact rational midpoint of the
endpoints, without adding/subtracting in float first. It evaluates that candidate
and accepts with these priorities:

1. f(mid)=0: `exact`.
2. |f(mid)| ≤ f_atol: `residual`.
3. max(mid−lower, upper−mid) ≤ x_atol + x_rtol*|mid|: `interval`.

The third criterion uses the **actual radius of the rounded candidate** to the
bracket, not an exactly representable midpoint assumption. Under continuity it
bounds its distance to some root contained in the bracket; it does not promise a
small residual. Distance/tolerance comparisons use rational arithmetic to avoid
overflow with extremes such as ±1e308. If it does not converge, it replaces the
endpoint with the same sign as f(mid), preserving the bracket.

## Rejections

Returns immutable dataclass `RootResult(root, value, bracket, endpoint_values,
iterations, evaluations, status)`. bracket and endpoint_values are pairs of floats
that keep the endpoints and values of the current bracket. `iterations` counts
only new midpoint evaluations; `evaluations` includes both endpoints, so
evaluations=iterations+2 in normal results. A stagnation reusing an endpoint is
not counted as an iteration. Property `converged` is True if root is not None.

| status | root/value | Meaning |
| --- | --- | --- |
| endpoint | float/float | An endpoint returned exact zero |
| exact | float/float | A midpoint returned exact zero |
| residual | float/float | Residual within f_atol, after validating bracket |
| interval | float/float | Candidate within explicit x criterion |
| max_iterations | None/None | Exhausted allowed interior evaluations |
| stagnated | None/None | Midpoint rounds to an endpoint and does not satisfy x criterion |

If the midpoint rounds to an endpoint but its radius meets the x criterion, it
returns `interval` using the already evaluated value, without repeating the
function. On max_iterations it returns the bracket after the last reduction; an
additional evaluation is not consumed to propose a root. On max_iterations and
stagnated **no estimate is presented as a root**. The diagnostic lets the caller
decide whether to change tolerances or budget, without implicit retries.

An invalid, non-finite, non-callable function, an exception during evaluation or
an interval without a bracket produces SeriesError, not an invented numeric
result. `function_evaluation_failed` keeps the original exception as `__cause__`.
It does not intercept KeyboardInterrupt/SystemExit. No error returns a partial
result or explores outside the interval.

## R² on explicit pairs

```python
from wellkit._kernels.series.numerics import r_squared
r = r_squared([(0, 0), (None, 8), (2, 1)], missing="omit", min_pairs=2)
assert (r.score, r.count, r.omitted, r.status) == (0.5, 2, 1, "ok")
assert r_squared([(1, 0), (2, 0), (3, 0)], missing="raise", min_pairs=2).score == -6
```

`r_squared(pairs, *, missing, min_pairs)` receives a finite iterable of
**(observed, predicted)** pairs already paired by the caller. It does not receive
two sequences that could accidentally align by position, nor infer keys or rows.
Each complete occurrence weighs the same; explicit duplicates keep their weight.
It does not reorder, normalize, fit an intercept or estimate parameters. It uses
centered R², not squared correlation or adjusted or uncentered R² variants.

For n complete pairs, μ=Σobserved/n,
SST=Σ(observed−μ)², SSE=Σ(observed−predicted)² and R²=1−SSE/SST.
Mean and both sums use **exactly the same set of pairs**.
A missing predicted value does not leave the observed value in the denominator.
R² can be negative without a finite lower bound: the predictor can be worse than
the mean. R²=1 is perfect fit for non-constant observed values, R²=0 matches the
error of predicting their mean. It is not clipped to [0,1] nor interpreted as
causality, model validity, uncertainty or out-of-sample quality.

`min_pairs` must be an integer >=2, excluding bool. Null is exclusively None;
invalid values are rejected even in a pair whose other element is None.
Explicit policies:

- `missing="omit"`: discards the entire pair if either value is missing.
- `missing="propagate"`: if there are incomplete pairs, returns score=None,
  status=`missing_pairs`, keeping counts.
- `missing="raise"`: any incomplete pair fails with `incomplete_pair`.

It validates the whole input before deciding coverage or missing policy.
Returns `R2Result(count, omitted, score, status)`, immutable dataclass. count
counts complete pairs; omitted counts incomplete pairs (also under propagate,
even though no score is computed). If both are None, it counts one omission, not
two.

After applying the missing policy, count < min_pairs produces
`insufficient_pairs` with score=None, including empty input. With a sufficient
sample and SST=0 it returns `constant_observed` and score=None, **also if SSE=0**:
a perfect constant fit does not invent R²=1 and an imperfect one does not invent
R²=0. This condition is evaluated after the minimum and uses no variance epsilon.
Otherwise it returns a float score and status=`ok`.

## Stability and errors

R² uses Fraction to preserve supplied integers and binary floats: it does not
round large integers before centering, nor use unstable subtraction of sums of
squares. SST and SSE may exceed or fall below float range; only the final quotient
is converted. It tests observed ±1e308 and ±1e−300 and centers 10**16 with
one-unit increments. If the final score falls outside finite float, it fails with
`result_out_of_range`; it does not return −infinity. Normal output rounding/
underflow is admitted. Bisection cannot recover information lost by the callback
itself when evaluating f.

SeriesError with stable text: `invalid_number`, `function_required`,
`invalid_bracket`, `invalid_tolerance`, `invalid_max_iter`,
`function_evaluation_failed`, `invalid_function_value`, `not_bracketed`,
`invalid_missing_policy`, `invalid_min_pairs`, `incomplete_pair`,
`result_out_of_range`. It validates options before invoking callback or consuming
pairs. Broken iterables and malformed pairs keep their original Python error.
Dataclass constructors are containers, without additional manual validation.
Rational arithmetic/materialization of pairs may be expensive; no streaming API
or specialized optimizer performance is offered.

## Synthetic cases and acceptance

[cases/series-numerics.json](cases/series-numerics.json) has constant synthetic
expectations: line roots, x²−2 and x³−8, exact endpoints and R² perfect,
baseline, negative, constant, null and empty. For observed [1,2,3] and predicted
[0,0,0], μ=2, SST=2, SSE=14 and R²=−6. Expectations are not generated by calling
the implementation.

`tests/test_series_numerics.py` verifies the public API, analytic roots, separate
criteria, calls and bracket, stagnation between adjacent floats, callback/no-
bracket failures, large/small numbers and overflow rejection.
The independent R² oracle uses Decimal and the pairwise-difference identity
SST=Σ_iΣ_j(y_i−y_j)²/(2n), different from the implemented centered calculation.

The PR records exact SHA, Python version, wheel hash and separate results of the
full source suite and against a wheel installed in a new venv without system
packages. The installed suite uses portable copies of tests and specs outside the
checkout with `python -I`, verifying import from site-packages and absence of the
checkout on sys.path. Other Python versions, operating systems or vendor
evaluators have not been verified; continuity of an arbitrary function remains a
precondition that cannot be checked by sampling.

## Sources and decisions

Method defined by Wellkit: bisection with explicit tolerances and statuses,
centered R-squared on explicit pairs and rational intermediate arithmetic are Wellkit's
own explicit numerical contract definitions; no vendor software or external
standard is attributed.
