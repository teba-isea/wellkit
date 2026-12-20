# decline-rate-cum-active

## Status and closed scope of the complement

Contract `decline-rate-cum-active/v1`: instantaneous rate–cumulative fit by
explicit family with active constraints **solved inside the objective**, not
applied afterwards. It complements #51/#57 in a separate module without changing
their APIs. The bounded convex core is closed and checked for:

1. b=0: closed intervals of q0 and nominal D, both free or fixed.
2. Any fixed b in [0,1]: interval of q0 and D>=0 without another direct bound on D.
3. Any fixed b in [0,1]: q0 fixed by two equal bounds and a closed interval of
   nominal D.

All require an explicit positive floor on fitted rate at each cumulative. The
general case of q0/D both free with nominal D bounds for b>0 is **not** declared
closed: its transformation introduces nonlinear boundaries different from the
half-planes tested here; it is rejected with `UNSUPPORTED_CONSTRAINTS`. Free b,
numeric selection or historical selector are not implemented either. Transformed
SSEs are not compared across families. Closing this bounded contract does not
depend on imitating a selector or undefined cases.

Base `2fbccbb6507efd2173ade8705e4b6c484179aefd`. It extends the reproducible
cases of this line, kept without editing:

```text
TODO.md:12: - [ ] Ajuste clásico tasa–acumulado en los casos definidos y cotejados.
```

It changes no other modules, exports, TODO, CI, infrastructure or dependencies.
Own data, oracles and mathematics; it does not incorporate or execute historical
material.

## Unambiguous API and constraints

```python
from wellkit._kernels.decline.classic_rate_cumulative_active import fit_rate_cumulative

result = fit_rate_cumulative(
    [
        {"cumulative_bbl": 0, "rate_bbl_day": 10},
        {"cumulative_bbl": 1, "rate_bbl_day": 9},
        {"cumulative_bbl": 2, "rate_bbl_day": 6},
    ],
    cumulative_origin_bbl=0, rate_unit="bbl/d", cumulative_unit="bbl",
    fixed_b=0, q0_bounds_bbl_day=[1, 9], decline_bounds_per_day=[0, 3],
    minimum_fitted_rate_bbl_day=0.1,
)
# q0=9, D=1.2; q0_upper activa. No es q0=9,D=2 por clipping de OLS.
```

Data and units keep the domain of [#57](decline-rate-cum-bounds.md): list of
2..1024 pairs with exactly `cumulative_bbl`, `rate_bbl_day`, finite binary64
numbers without bool/string/null, positive rates, strictly increasing cumulatives
and a supplied non-negative origin <=all cumulatives. They are not monthly volumes
or times. b is required and fixed in [0,1]; it includes exponential, hyperbolic
and mathematical harmonic.

`q0_bounds_bbl_day=[lower,upper]` is required: list of two finite numbers with
`0<lower<=upper`. Equal bounds fix q0. `decline_bounds_per_day` is `None`
(equivalent to `[0,None]`) or a list `[lower,upper]`, with finite lower >=0 and
finite upper >=lower or `None` without bound. Equal bounds fix D. D is initial
nominal decline per day, without effective percentages or conversions.

`minimum_fitted_rate_bbl_day` is required, finite and **strictly positive**. No
default minimum value is invented. It is a constraint on the fit at observed
cumulatives, not an economic limit or forecast clipping. It makes the feasible
set closed and avoids searching for a minimum that would exist only as the limit
of rates tending to zero. Even observations below that floor are kept in the
objective; predictions are constrained, data are not filtered.

For b>0 with free q0, only D>=0 (lower=0,upper=None) is admitted. An additional
nominal bound requires q0 fixed in this core. The API does not silently reduce,
ignore or approximate an unsupported combination.

## Objective and constraint transformation

The objective of #57 is used, with q_ref=max observed rate, p=1-b:

```text
z(q)=((q/q_ref)^p-1)/p    p>0
z(q)=log(q/q_ref)        p=0
z_fit(N)=a-c*(N-N0)
minimize sum((z_i-a+c*x_i)^2), x_i=N_i-N0
```

There is no selector. The objective is specific to b and normalization; SSE in
original rate is a diagnostic, not an implemented comparison criterion.

Linear constraints in (a,c):

```text
z(q0_lower) <= a <= z(q0_upper)
c >= 0
z(minimum_rate) <= a-c*x_max
```

Since c>=0 and x_i>=0, the last cumulative has the minimum fitted rate;
imposing the floor there implies positivity at **all** cumulatives. All delivered
predictions are audited again. Neither only the origin is validated nor is a
negative power base raised.

The nominal relation is `D=c*q_ref*(q0/q_ref)^b`. For b=0 it is `D=c*q_ref`, so
its two bounds become constant bounds on c. For fixed q0, the factor
`K=q_ref*(q0/q_ref)^b` is also constant and `D_lower/K <= c <= D_upper/K`. This
explains exactly the supported combinations. If q0 and D are free and b>0, K
depends on a, and replacing it by a constant would not solve the requested
problem: the core rejects that case.

## Global solution, boundaries and empty set

For distinct cumulatives, the design matrix `[1,-x_i]` has rank 2; its sum of
squares is a strictly convex quadratic in (a,c). The admissible set is the
intersection of closed half-planes. Finite q0 bounds constrain a; c>=0 and the
floor at x_max>0 constrain c. Therefore the feasible set is compact if non-empty,
and the quadratic has a unique minimum, including regions degenerate to a segment
or point.

The algorithm enumerates:

1. The free OLS minimum, if it satisfies all inequalities.
2. For each boundary line, its quadratic minimum on the interval left by the other
   inequalities on that line.

A boundary `u*a+v*c=w` is parameterized as `P0+t*(-v,u)`. Each half-plane imposes
an exact interval for t. The objective restricted to the line is a strictly convex
parabola; its vertex is computed analytically and, if outside the feasible
interval, the corresponding endpoint is the minimum of **that restricted
one-dimensional problem**. Region vertices are included as endpoints. The
smallest loss among feasible candidates is chosen. It is not clipping q0/D of a
free solution: activating a boundary reoptimizes the other direction.

A global interior minimum must be the free one; a non-interior one belongs to
some enumerated boundary. That exhaustiveness in dimension 2 proves the global
minimum of the convex core, without parameter sampling, local optimizer or
arbitrary stopping criterion. If no feasible candidate exists,
`INFEASIBLE_CONSTRAINTS` is returned. It is not replaced by null or a clipped
curve. A box of a single feasible parameter pair is valid.

System calculations, inequalities, intervals and losses are performed with
`Fraction` exactly on the computed Decimal transformations. The same adaptive
normalization of #57 is used, widening the precision range to include both q0
bounds and the rate floor: `100+ceil((1-b)*log(max_rate/min_rate)/log(10))`.
Local HALF_EVEN context and exponents [-999999,999999]. Transformed nominal bounds
are subject to the declared transcendental rounding, without claiming infinite
real exactness.

Parameters and rates are recovered in logarithms; additionally, on the delivered
binary64 values `q0_lower<=q0<=q0_upper`, nominal D bounds and every rate >=floor
are verified. A conversion that violates a bound causes
`UNRELIABLE_CONSTRAINT_SOLUTION`, without shifting the result to a boundary.
Positive underflowed D and non-representable parameters/rates are rejected per
#57. Underflowed positive SSE diagnostics carry their explicit indicators.

## Analytic oracles that distinguish clipping

Exponential, N=(0,1,2), q=(10,9,6): free OLS q0=31/3,D=2. With q0<=9, at the
boundary q0=9 the fit minimizes D and gives
`D=sum(x*(9-q))/sum(x²)=6/5`. Predictions (9,7.8,6.6), rate SSE 2.8. Clipping only
q0 and keeping D=2 would give SSE=6, so it is not the solution. With D>=3, q0=34/3
is reoptimized; the free intercept is not kept.

Hyperbolic b=1/2, same cumulatives and q=(100,64,49): roots (10,8,7), OLS A=59/6
and D=29.5. With q0<=81, A<=9; at A=9, `B=sum(x*(9-sqrt(q)))/sum(x²)=1`, so
D=2*A*B=18. Predictions (81,64,49), normalized objective 0.04. Clipping q0 to 81
but keeping D=29.5 does not minimize the objective.

With q0 fixed at 81 and D<=10, the same b=1/2 has active D=10 and predictions
`(81,5776/81,5041/81)`. They are explicit nominal boundaries; the output is not
touched after recovering the parameters.

Active exponential floor: N=(0,1,2), q=(10,8,1), floor=3. On q0-2D=3, the
minimum gives D=19/5, q0=53/5 and predictions (10.6,6.8,3), on one curve.
Growing data may have constrained optimum D=0, even though the earlier free input
rejects its slope; the core solves that boundary instead of rejecting OLS before
imposing constraints.

## Output and compatibility

The normalized result fields of #57 are returned: parameters, origin/b,
transformation reference, dimensionless objective, rate SSE with unit `(bbl/d)^2`,
underflow flags, rates, residuals observed minus delivered binary64 prediction,
count and labels. Added:

```python
"constraints": {
    "q0_bounds_bbl_day": [lower, upper],
    "decline_bounds_per_day": [lower, upper_or_None],
    "minimum_fitted_rate_bbl_day": positive_floor,
},
"active_constraints": ["q0_upper"],
"solver": "exact_convex_active_set",
```

Possible names: `q0_lower`, `q0_upper`, `decline_lower`, `decline_upper`,
`minimum_fitted_rate`. Equal bounds may activate both names. Activation is decided
by exact equality in the rational transformed problem, not by a tolerance on
already rounded parameters. If constraints do not bind, the minimum matches OLS
of #57, except for declared rounding. Inputs are not modified and lists/dicts are
not shared with them.

The #51/#57 APIs and other models remain intact. No b selection is added; doing so
would require defining and verifying a common vector objective, different from
comparing transformed objectives for convenience.

## Errors and validation

Order: units; origin and b types/finiteness/range; structure and all pair numbers;
domain; degeneracy; order; q0 interval, D interval, floor; supported combination;
transformations; feasible solution; inversion/audit; diagnostics. A free OLS is
not rejected as non-physical before searching for the constrained minimum.

Codes from #51/#57 are reused for data, units and numeric representation. New
codes:

| Code | Condition |
| --- | --- |
| `INVALID_CONSTRAINTS` | Invalid shape/ranges of intervals or floor. |
| `UNSUPPORTED_CONSTRAINTS` | Free q0, b>0 and additional nominal D bounds. |
| `INFEASIBLE_CONSTRAINTS` | Empty feasible intersection, even if each separate interval is valid. |
| `UNRELIABLE_CONSTRAINT_SOLUTION` | Inversion or rounded parameters/rates violate the domain or bounds. |

Unaccepted and non-finite numeric types use `INVALID_INPUT`/`NON_FINITE_INPUT`;
inverted bounds are invalid, while individually valid bounds incompatible with
the floor are infeasible. Previous-class errors `RateCumulativeError(ValueError)`
with `code` attribute, without partial output.

## Acceptance and pending limits

[Fixture](cases/decline-rate-cum-active.json): 12 synthetic cases with `contract`,
`cases`, `id`, `input`, parameter/rate/bound expectations or error. It covers
upper q0, lower D, both bounds, b=1/2 case distinct from clipping, fixed q0 with
upper D, floor, constrained D=0 for growing data, non-binding OLS, exponential/
harmonic empty sets, unsupported combination and invalid interval.

Additional public tests: independent oracle for q0 fixed at 120 digits for
b=.1,.5,.8,1, on sparse noisy data, with upper D active or inactive. It regresses
unnormalized power or log(q) and analytically minimizes its one-dimensional
quadratic, without using the half-plane solver. Comparison with #57 when not
binding for b=0,.25,.75,.999999,1, harmonic continuity, region reduced to a point,
translations up to 2^50, constant rate 1e-300, non-mutation, units/finiteness and
invalid constraints. Relative tolerance 2e-12; zero reference with absolute
tolerance 1e-25.

Wheel in a clean venv, import with `Python -I` from outside the checkout and the
full installed suite; SHA and wheel hash recorded in the PR. The bounded contract
is considered closed by the proven global method and those independent cases,
without needing a legacy selector. Joint free q0/D bounds for b>0, free b,
selection, uncertainty, real data and physical adequacy remain open; they are not
declared resolved by this complement.

## Sources and decisions

Method defined by Wellkit: this constrained rate–cumulative estimator and its
active-constraint solution are defined algebraically in this contract, extending
the rate–cumulative contract in [decline-rate-cum-bounds.md](decline-rate-cum-bounds.md);
the underlying Arps family is cited in [arps-general.md](arps-general.md).
