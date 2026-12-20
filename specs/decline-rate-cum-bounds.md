# decline-rate-cum-bounds

## Status and scope

Contract `decline-rate-cum-bounds/v1`: independent fit to explicit instantaneous
rate `bbl/d` versus cumulative `bbl` pairs, with **b fixed and supplied over all
[0,1]**. It includes exponential b=0, hyperbolic 0<b<1 and harmonic b=1 through
its own logarithmic limit. It does not select families or compare scores across
b. It does not imitate undefined outputs nor use recovery data, code or
dependencies.

Base `817d4b58ca757b1c529fc367b698ba355f2a77e8`. It extends the mathematical
coverage per family of this exact line, kept without editing:

Quoted from TODO.md in the original Spanish.

```text
TODO.md:12: - [ ] Ajuste clásico tasa–acumulado en los casos definidos y cotejados.
```

The #51 API in `classic_rate_cumulative.py` keeps its implementation, signature,
objectives, units and rejections intact. This new module has another explicit
entry point and a normalized objective. The basic families are defined and
checked within this contract's scope; exhaustiveness of the historical selector
is not claimed. **Active q0/D constraints, free b, automatic selection and
historical equivalences remain pending.** Subsequent clipping is not implemented
as a substitute for solving active constraints.

Only new module, test, spec and fixture; no shared changes, TODO, CI,
infrastructure or dependencies.

## Derivation and harmonic limit

The mathematical basis is the family of [Arps, Analysis of Decline Curves (1945), DOI 10.2118/945228-G](https://doi.org/10.2118/945228-G), with the independent derivation described in [the previous contract](decline-classic-rate-cumulative.md). For `dN/dt=q`, `dq/dN=-D0*(q/q0)^b`, and b<1:

```text
q(N)^(1-b) = q0^(1-b) - (1-b)*D0/q0^b * (N-N0)
```

N0 is a supplied cumulative origin, q0 is the model rate at that origin and D0
the initial nominal decline per day. They are not a date, monthly volume or
effective percentage.

Let `p=1-b` and `q_ref=max(q_i)` over all observations. The dimensionless
transformation is defined:

```text
z_p(q) = ((q/q_ref)^p - 1)/p       p>0
z_0(q) = log(q/q_ref)             p=0, b=1
```

With L=log(q/q_ref), `(exp(p*L)-1)/p -> L` as p→0. Therefore a continuous limit
exists, without dividing by zero at b=1. `z_i = a-c*(N_i-N0)` is fitted by
unweighted least squares. For p>0, z is an affine transformation of q^p:
normalization preserves the minimum of that power objective but changes its
scale. For b=1, direct integration gives `log(q/q0)=-(D0/q0)*(N-N0)`.

Inversion and parameters:

```text
p>0: log(q0/q_ref)=log(1+p*a)/p
p=0: log(q0/q_ref)=a
D0 = c*q_ref*(q0/q_ref)^b
```

For b=1 this gives `q0=q_ref*exp(a)`, `D0=c*q0`. The hyperbolic calculation is not
forced with a zero divisor nor is any undefined output reproduced. For fixed
finite positive sets, transformed observations, centered OLS and inversion
converge continuously to harmonic if kept in the positive representable domain.
The convergence tolerance depends on the data; equal parameters are not claimed
for nearby but distinct b.

Physical domain: q0>0 and D0>=0. For b<1 and D0>0, positive rates on
`N0 <= N < N0+q0/((1-b)*D0)`; for b=1, all N>=N0 with mathematically positive q.
If a rate or parameter cannot be represented as positive binary64, the output is
rejected. D0=0 gives constant rate and b remains a supplied choice, not identified
by those data.

## Inputs

```python
from wellkit._kernels.decline.classic_rate_cumulative_bounds import fit_rate_cumulative

result = fit_rate_cumulative(
    [
        {"cumulative_bbl": 0, "rate_bbl_day": 64},
        {"cumulative_bbl": 100, "rate_bbl_day": 32},
        {"cumulative_bbl": 200, "rate_bbl_day": 16},
    ],
    cumulative_origin_bbl=0, rate_unit="bbl/d", cumulative_unit="bbl",
    fixed_b=1,
)
```

b is required: there is no default value that chooses a family. Finite Python
`int`/`float` numbers, without booleans, numeric strings or `None`. b must be in
[0,1]. The origin must be >=0 and <=every cumulative. Pairs: list of 2..1024
dictionaries with exactly the two fields of the example, strictly increasing
cumulatives, strictly positive rates. Data are not sorted, grouped, filtered or
imputed. All numbers are validated before checking domain or degeneracy.
All-equal cumulatives are explicit degeneracy.

Units must be literally `bbl/d` and `bbl`, without conversion. The module does not
detect mislabeled average rates or numeric volumes; the caller must supply
instantaneous rates. Spacing between observations may be irregular, with large
cumulative gaps: no time interval is assumed nor are data densified.

The error class is the same `RateCumulativeError(ValueError)` from #51 with a
stable `code` attribute. Nothing changes in its previous public entry point: it
still admits only b=0 or b=1/2 and returns its original objective. The new
dimensionless objective mathematically matches its OLS after positive scaling for
those two families, but transformation rounding and diagnostics do not promise
bit-for-bit equality.

## Objective and acceptance constraints

`sum((z_i-(a-c*x_i))²)` is minimized with `x_i=N_i-N0`, through the centered
normal equations:

```text
c = -sum((x_i-mean(x))*(z_i-mean(z))) / sum((x_i-mean(x))²)
a = mean(z)+c*mean(x)
```

The free minimum is rejected if c<0, without projecting it to zero. For b<1, all
`1+p*z_fit` and `1+p*a` must be strictly positive: a negative base is not raised
to a power to create an artificial rate. In harmonic, exponential inversion keeps
mathematical positivity; representation limits are checked separately.

There are no user-fixed q0/D or active minimum/maximum bounds, rate constraints
at the first point, or a posteriori clipping. Those extensions would require
proving their constrained objective is solved, with cases touching boundaries, and
remain pending. b is not fitted and transformed objectives are not compared across
families, even though all are dimensionless: each b transforms residuals
differently. Neither selector scores nor a best-model label are offered.

## Normalization and reproducible precision

q_ref bounds ratios to (0,1]. Computing them in float is avoided: the
transformation is evaluated with standard-library `Decimal`, from the binary64
inputs. The local context fixes HALF_EVEN rounding and exponents [-999999,999999],
independently of the caller's Decimal context. The number of decimal digits is:

```text
precision = 100 + ceil((1-b)*(log(q_max)-log(q_min))/log(10))
```

The logarithms of this precision selection are binary64; the 100-digit margin
prevents a possible one-digit rounding in the estimate from affecting the
practical objective. The full finite binary64 rate range requires fewer than 734
digits. The additional term retains the small-power extreme when subtracting one,
avoiding saturating z to `-1/p` and losing a positive rate. Near b=1, the base 100
digits also resolve subtracting one from exp(p*L); the contract's exact
logarithmic branch is used when b=1.

Computed z are converted to `Fraction` rationals and the centered regression is
solved exactly over those already-rounded values. The cumulative origin is
subtracted rationally to avoid cancellation with large translations. Inversion
and D0 are computed in Decimal logarithms; overflowed rate powers are not formed,
nor is a float ratio underflow allowed to erase an observation. Wide logarithmic
gates avoid enormous Decimal exponents; final conversion decides binary64
representability.

Fitted parameters and rates must be representable positive values, except exact
D0=0. A positive D0 that would round to zero is an error, not a silent constant
curve. An overflowed parameter/rate rejects the whole fit. The described precision
is a reproducible numeric policy checked against independent oracles, not a
guarantee of correctly directed rounding for all transcendental functions nor of
physical observation precision.

Rate residuals are computed exactly as observed binary64 minus **delivered
binary64 prediction**. Rate SSE is summed rationally over those residuals. The
transformed objective is computed on z/rationals before final rounding. A positive
SSE that underflows may be returned as 0, but is explicitly flagged in
`diagnostic_underflow`; it does not equal exact zero error. An overflowed
diagnostic produces `NON_FINITE_RESULT` rejection. Very small losses of
transcendental transformations must not be interpreted as evidence of real noise
either.

## Outputs

New dictionary with:

- `cumulative_origin_bbl`, `q0_bbl_day`, `decline_per_day`, `b`.
- `transform_reference_rate_bbl_day`, equal to the observed maximum.
- `objective: "normalized_fixed_b_transform_sse"`, `objective_unit: "1"`, `objective_value`.
- `rate_sse`, `rate_sse_unit: "(bbl/d)^2"`.
- `diagnostic_underflow: {"objective": bool, "rate_sse": bool}`.
- `fitted_rates_bbl_day`, `residuals_bbl_day`, in input order, with residual
  observed minus delivered prediction.
- `n_observations`, `rate_unit: "bbl/d"`, `cumulative_unit: "bbl"`.

Inputs are not mutated and output lists/dictionaries are independent. No
forecast, uncertainty, family comparison or inherited state is returned.

## Rejections

Order: units; origin and b type/finiteness; origin and b range; pair
structure/limit; all their numbers, cumulative and rate; domain; degeneracy;
cumulative order; transformation/OLS; physical constraints; parameters and
rates; diagnostics. Any rejection invalidates the whole operation.

Codes kept from the previous class: `UNIT_MISMATCH`, `INVALID_INPUT`,
`NON_FINITE_INPUT`, `INVALID_ORIGIN`, `UNSUPPORTED_B` (now means outside [0,1]
in this entry point), `INVALID_PAIRS`, `INVALID_DOMAIN`, `DEGENERATE_FIT`,
`INVALID_CUMULATIVE_ORDER`, `NON_DECLINING_FIT`, `NON_POSITIVE_FIT`,
`NON_FINITE_RESULT`, `UNREPRESENTABLE_RESULT`. Their conditions correspond to the
preceding rules. The semantics of these codes in the #51 API do not change.

## Analytic references and acceptance

[Fixture](cases/decline-rate-cum-bounds.json): 14 independent cases, with
`contract`, `cases`, `id`, `input` and `expected: {parameters: ...}` or
`{error: ...}`. Computable cases:

- b=1/4: N=(0,148,224,252), q=(256,81,16,1), q^(3/4)=(64,27,8,1), q0=256,D0=4/3.
- b=3/4: N=(0,100,200,300), same q, q^(1/4)=(4,3,2,1), q0=256,D0=2.56.
- b=1: N=(0,100,200,300), q=(64,32,16,8), q0=64,D0=64*log(2)/100, computed with Decimal.
- previous b=0 and b=1/2, translated origin, constants, constraints, degeneracy,
  zero, non-physical power base and overflowed harmonic parameter.

The test includes an **independent oracle for noisy and sparse data**, at 120
digits: it regresses unnormalized q^(1-b) (or log(q) in harmonic), with Decimal
OLS, instead of the implementation's z/Fraction formulation. It checks
q0,D0,rates and SSE conversion for b=0,.1,.25,.5,.8,.99,1. Relative tolerance
<=2e-12; analytic fixture constants follow the same criterion and absolute
tolerance 1e-25 only when the reference value is zero.

Continuity b→1 is checked with b=.999,.999999 and the float immediately below 1;
relative parameter tolerances 3e-3,3e-6,2e-12 respectively. The independent
harmonic identity uses `q(t)=100/(1+.02t)` and `N(t)=5000*log(1+.02t)` before
forming pairs: the fit never receives times. Two-point extremes between 1e-300
and 1e300, subnormal and 1e308 constants, 2^50 translation, underflowed D0,
flagged tiny diagnostics and unit/domain/type/order errors. The compatibility
test also invokes the previous API and its intact rejections.

Verify the installed wheel without new dependencies in a clean venv, import with
`Python -I` from outside the checkout and the full suite. Record exact SHA, wheel
hash and evidence in the PR. Exhaustiveness of a historical selector, foreign
undefined outputs, active constraints and model suitability for a real well are
not verified; they are separate scopes and remain open.
