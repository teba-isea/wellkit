# decline-classic-rate-cumulative

> **Historical since 0.2.0.** To evaluate the current API, use [the active contract](decline-rate-cum-bounds.md). The historical rejection of b=1 no longer applies after the harmonic logarithmic limit was incorporated.

## Status: partial item

Independent core for fitting explicit **instantaneous rate bbl/d versus cumulative
bbl** pairs, with a supplied cumulative origin. Contract
`decline-classic-rate-cumulative/v1`: exponential `b=0` and a single fixed
hyperbolic `b=1/2`, through explicit linearized objectives. No automatic family
selection, free b fit, user active constraints, inherited score, harmonic b=1 or
undefined output. It does not fit time, average monthly rate or monthly volumes.

Base `0182e4bc9f5257a1ce48da000a2f7710aadec1ee`. Only this exact line is
**partially** covered, kept without editing:

```text
TODO.md:12: - [ ] Ajuste clásico tasa–acumulado en los casos definidos y cotejados.
```

The item must remain open: these two synthetic mathematical cases and their
rejections are checked, without claiming parity of the historical set.
Rate–time fitting and anchoring belong to separate work; their modules and shared
files are not modified. No new dependencies or external executable material
incorporated into the package.

## Primary source and independent provenance

The fit and its acceptance criteria are derived from Arps's public relations and
the explicit objectives of this specification. The fixture input pairs and
oracles are new and synthetic; they require no files, executables or external
results to reproduce.

Primary source: J. J. Arps, [Analysis of Decline Curves, Transactions of the AIME 160, 228–247 (1945), DOI 10.2118/945228-G](https://doi.org/10.2118/945228-G). The original text was consulted in a [public OCR reproduction](https://www.docsity.com/en/docs/analysis-of-decline-curves/8743316/), section Rate-cumulative Relationship, equation 4 and discussion of hyperbolic relations. Direct download of the publisher PDF was not accessible through the tool. The exponential rate–cumulative relation is derived below; no tables, examples or fitting algorithms from the article are transferred. The OLS objective and acceptance constraints are explicit decisions of this contract, not attributions of behavior to another tool.

## Derivation and parameter meaning

Start from the empirical Arps family with initial rate q0, initial nominal
decline D0 and fixed exponent b:

```text
q(t) = q0*exp(-D0*t)                         b=0
q(t) = q0*(1+b*D0*t)^(-1/b)                 b>0
dN/dt = q(t)
```

Using `dq/dN=(dq/dt)/q` gives `dq/dN=-D0*(q/q0)^b`. For b<1:

```text
q(N)^(1-b) = A - B*(N-N0)
A = q0^(1-b)
B = (1-b)*D0/q0^b
```

N0 is the supplied cumulative origin. q0 is the model's rate at that origin,
**not a forced observation or a date**. D0 is instantaneous nominal decline per
day, not an effective monthly/annual percentage.

Implemented cases:

- b=0: `q(N)=A-B*(N-N0)`, q0=A, D0=B. SSE is minimized **in rate**, not log(rate).
- b=1/2: `sqrt(q(N))=A-B*(N-N0)`, q0=A², D0=2*A*B. SSE is minimized **in square
  root of rate**, which differs from minimizing SSE in rate. It is not labeled as
  a nonlinear minimum in rate.

Accepted parameter domain: q0>0, D0>=0, b exactly 0 or 1/2, all finite. With
D0>0 the physical domain of positive rates is
`N0 <= N < N0 + q0/((1-b)*D0)`; with D0=0 it is constant rate for N>=N0. It is
not evaluated beyond that, nor is the square of a negative linear root allowed
to produce artificial growth. This module returns only the fit to the supplied
pairs, without generating a forecast or declaring reserves.

## API, pairs, origin and units

```python
from wellkit._kernels.decline.classic_rate_cumulative import (
    RateCumulativeError, fit_rate_cumulative,
)

result = fit_rate_cumulative(
    [
        {"cumulative_bbl": 1000, "rate_bbl_day": 100},
        {"cumulative_bbl": 2000, "rate_bbl_day": 90},
    ],
    cumulative_origin_bbl=1000,
    rate_unit="bbl/d", cumulative_unit="bbl", fixed_b=0,
)
# q0_bbl_day=100, decline_per_day=0.01, b=0
```

`pairs` must be a list of 2..1024 dictionaries with exactly the fields
`cumulative_bbl` and `rate_bbl_day`. Finite Python `int`/`float` numbers
interpreted as binary64; booleans, numeric strings and `None` are rejected.
All rates must be strictly positive. An observed zero is not turned into absence
or removed: it falls outside the reduced positive-fit domain and is rejected.
There is no point selection or implicit filtering.

Cumulatives must be strictly increasing in the supplied order. They are not
sorted or averaged for duplicates; all-equal cumulatives are explicit degeneracy,
other duplicates or inversions are rejected. N0 must be finite, >=0 and <=every
cumulative. It is not automatically inferred from the first point nor fitted as
an additional parameter. Changing N0 changes the meaning of q0 and, for b=1/2,
of D0; it is not equivalent to shifting a date.

`rate_unit` must be literally `bbl/d` and `cumulative_unit` literally `bbl`;
units are not converted. Cumulatives are not time indices. Rates are not monthly
volumes nor means computed from that volume. The API cannot detect mislabeled
numeric values: supplying true instantaneous rates is the caller's responsibility.

## Objective, solution and reproducible constraints

For x_i=N_i-N0 and y_i=q_i or sqrt(q_i), minimize without weights:

```text
S(A,B) = sum((y_i - (A-B*x_i))²)
mx = mean(x), my = mean(y)
Sxx = sum((x_i-mx)²)
B = -sum((x_i-mx)*(y_i-my))/Sxx
A = my+B*mx
```

There are two free parameters A/B; b and N0 are fixed. Passing through the first
observation is not imposed. Individual rates may be non-monotone due to noise,
as long as the accepted fit is physically decreasing or constant.

The **unconstrained** OLS minimum is computed and accepted only if B>=0, A>0 and
all fitted linearized values are >0. B<0 produces `NON_DECLINING_FIT`; a line
crossing zero within the observations produces `NON_POSITIVE_FIT`. No projection
to the D0=0 edge is performed, no artificial D0 limit is applied and predictions
are not clipped. Therefore this core does not solve a constrained optimization
when the free minimum is non-physical: those cases remain out of scope, with
explicit rejection. Positive constant data give valid D0=0; they do not identify
b and it remains the supplied choice.

The regression uses exact rationals of the binary64 numbers with `Fraction`,
subtracting the origin and centering exactly before sums and products. This
avoids cancellation of large cumulatives and overflowed intermediate squares in
the normal equations. For b=1/2, `math.sqrt(q_i)` is first rounded to binary64;
OLS is exact over those already-rounded roots. Squaring the rational
reconstruction may differ by rounding from the original q even for a non-square
constant rate; the rate SSE reflects it.

Only output numbers are converted to float. A non-finite result is rejected
with `NON_FINITE_RESULT`; an exact non-zero number that would round to zero is
rejected with `UNREPRESENTABLE_RESULT`, also in parameters, residuals or
diagnostics. An underflowed positive decline is not turned into constant rate
nor an error into apparent zero. This is conservative and may reject physically
valid data whose diagnostics do not fit in binary64. Reliability refers to
binary64 inputs, without recovering measurement precision or promising exact
real values of irrational roots.

## Output and diagnostics

A new dictionary is returned with exactly:

- `cumulative_origin_bbl`, `q0_bbl_day`, `decline_per_day`, `b`.
- `objective`: `unweighted_rate_sse` or `unweighted_sqrt_rate_sse`.
- `objective_value`, `objective_unit`: `(bbl/d)^2` for b=0; `bbl/d` for b=1/2.
- `rate_sse`, `rate_sse_unit: "(bbl/d)^2"`: diagnostic in original rate for
  both models, distinct from the objective with b=1/2.
- `fitted_rates_bbl_day`, `residuals_bbl_day`: lists in input order; residual
  defined as observed minus fitted.
- `n_observations`, `rate_unit: "bbl/d"`, `cumulative_unit: "bbl"`.

SSEs and residuals are computed on the rational fitted values before output
rounding. Returned parameters are also rounded; recomputing from them does not
promise bit-for-bit equality of the lists. Synthetic expectations are checked
with explicit relative tolerance. No R², inherited score, uncertainty or
best-model label is returned. Inputs are not modified and lists are not shared
with them.

## Validation order and codes

First unit labels; origin and b type/finiteness; origin range and supported b;
pair structure/limit; all their types/numbers in cumulative and rate order;
positive domain and origin; degeneracy; cumulative order; OLS and physical
constraints; output conversion. An invalid input is not hidden behind
degeneracy or filtering.

| Code | Condition |
| --- | --- |
| `UNIT_MISMATCH` | Labels other than the two accepted literal units. |
| `INVALID_INPUT` | Unaccepted numeric type, including bool/null/string. |
| `NON_FINITE_INPUT` | Non-finite number or outside binary64 range. |
| `INVALID_ORIGIN` | Negative cumulative origin. |
| `UNSUPPORTED_B` | b other than 0 or 1/2, including 1. |
| `INVALID_PAIRS` | Invalid structure/fields/count. |
| `INVALID_DOMAIN` | Cumulative before origin or rate <=0. |
| `DEGENERATE_FIT` | All cumulatives coincide; no identifiable slope. |
| `INVALID_CUMULATIVE_ORDER` | Remaining duplicates or non-increasing cumulatives. |
| `NON_DECLINING_FIT` | B<0, increasing rate slope. |
| `NON_POSITIVE_FIT` | Non-positive intercept or adjusted linearized value. |
| `NON_FINITE_RESULT` | Parameter/diagnostic/output outside finite range. |
| `UNREPRESENTABLE_RESULT` | Exact non-zero output that would round to zero. |

Own-class errors `RateCumulativeError(ValueError)` with stable `code` attribute.
The public entry point is only in `wellkit._kernels.decline.classic_rate_cumulative`;
it does not modify previous modules or exports.

## Independent synthetic cases and acceptance

[Fixture](cases/decline-classic-rate-cumulative.json): 18 new cases, `contract`,
partial `scope`, `cases`, each with `id`, `input` and `expected: {result: ...}`
or `{error: ...}`. All expected values are independent analytic constants;
recovery results are not used.

References: exact two/three-point exponential, explicit cumulative origin, noisy
OLS with q0=31/3, D0=2, SSE=2/3; non-monotone data; constant; exact b=1/2
(q0=100,D0=.02) and noisy with roots 10,8,7, q0=3481/36, D0=59/2 and objective
1/6; non-physical constraints, degeneracy, order, zero, b=1, origin and extremes.

Additional public tests derive pairs from an independent b=1/2 Arps trajectory:
q(t)=100/(1+.01t)^2 and N(t)=10000*(1-1/(1+.01t)), at t=0,25,100,300, give
N=0,2000,5000,7500 and q=100,64,25,6.25. They check q0=100,D0=.02 without
passing any time to the API. Others verify exponential elimination, normal
equations with 80-digit Decimal, units, different objectives, origin translation
up to 2^50, scales 1e-100/1e100, subnormal constant, non-mutation,
types/finiteness/precedence, overflowed parameters or SSE and underflowed
decline. Fixture: exact zeros and metadata, other numbers finite with relative
error <=1e-12, without absolute floor.

Verify the installed wheel in a clean venv from outside the checkout with
`Python -I`, import in `site-packages` and the full suite with copied
tests/fixtures. Exact SHA, wheel hash and results are recorded in the PR. Parity
with other evaluators, other b, b=1, automatic selection, active constraints,
historical score and suitability for a real well are not verified. Because of
these exclusions, the item remains **partial and open**.
