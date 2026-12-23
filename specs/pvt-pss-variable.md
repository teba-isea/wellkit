# Conservative single-phase PSS with tabulated storage and productivity

## Public contract: `reservoir.forecast_tabulated`

Stable since the release after 0.6.0, in Python and `wellkit.call`. Units are
absolute Pa, s, reservoir m³/Pa for S and reservoir m³/(Pa·s) for J. The seven
numerical settings are the fields of `TabulatedOptions`, with the defaults below.
It returns one state per requested time or raises `WellkitError`; the code is one
of the statuses of this document, and `field` names what to change. The table is
the caller's model: its uncertainty is not estimated.

### Published case and measured error

OpenStax, Calculus Volume 2,
[section 4.4, The Logistic Equation](https://openstax.org/books/calculus-volume-2/pages/4-4-the-logistic-equation),
deer population: K = 1,072,764, P₀ = 900,000, r = 0.2311 per year and
P(3) ≈ 978,830. With x = K − P, S = 1 and J(x) = r(K − x)/K, the tank equation
S dx/dt = −J x is the logistic equation and cumulative volume is P − P₀. Here t is
the book's years entered as seconds. Wellkit gives P(3) = 978,830.23.

Against the closed form x(t) = q j₀/(1 − q b), q = H e^(−j₀t)/(j₀ + bH), for the
two table nodes J = j₀ + b x, 200 times from 0.5 to 100 with the default settings
have a largest pressure error of 5.4e-7 Pa on a 172,764 Pa drawdown (1,873
evaluations).

### Cost

`max_evaluations` is shared by all the times of a call. Times are solved in
increasing order. The integral accepted so far is kept, so each new point only
integrates the gap from the nearest point below it, and each time is found with a
Newton step (dt/dy is S/J) kept inside the bracket. Before this, every bisection
step integrated again from zero: the case above needed 30,909 evaluations at
t = 33, over the default 30,000, and now needs 861; 200 daily times on the
three-row table of the
[`forecast_tabulated` example](../docs/python-api/reservoir.md#forecast_tabulated)
needed 3.6 million and now need 2,977. Results differ from the earlier solver by
less than 4e-10 relative in those comparisons.

## Status and scope

Base `e90e81b5dd68dc3cc2e3c72ab5290b9d7c0f666d`. Extends TODO.md item L94,
`Material balance in pseudo-steady state (PSS_MB).`, with an independent model of
coherent conservation and temporal evolution in the tested domain: **closed
single-phase tank, constant bottomhole pressure, continuous piecewise-linear
S(p)>0 and J(p)>0, bounded pressure and time as declared below**.
This end-to-end contract is covered. A general fluid/PVT balance, correlations,
phases or legacy constraints are not claimed.

Only adds pvt/pss_variable.py, this spec, its test and fixture. It modifies no other
modules, TODO, infrastructure or dependencies. It reuses the already merged and
tested public API of #59 exclusively when all tabulated S and J are constant; it
does not change that API. The constant case is also compared against #65.
It uses no vendor data/code nor depends on a pending PR.

## Volumetric basis, reference and inventory

The single unit system is **absolute Pa, reservoir m3 and s**. `volume_basis="reservoir"`
is a required caller statement: S and J are expressed on the **same fixed effective
reservoir volumetric basis** for this accounting. They are not some values in tank
volume and others in surface volume. It does not accept stock-tank, stb, psi,
another time unit or implicit conversion.

Accounting inventory is defined by a supplied reference pressure:

`I(p) = integral from p_ref to p of S(u) du`, with `I(p_ref)=0`.

It is stored volume-equivalent on that effective basis, **not** remaining geometric
volume, absolute fluid mass or EOS result. It may be negative if p<p_ref: its zero
is an accounting gauge, not absence of fluid. Net produced relative to initial
state is

`N(p)=integral from p to p_initial of S(u)du = I(p_initial)-I(p)`.

Therefore `I(p)+N(p)=I(p_initial)` and `dN/dt=q` in the model. The client provides
S=dI/dp and J already consistent with the same q basis. Any volume/density correction
required by their physical interpretation must be incorporated in **both effective
coefficients** before calling; a PVT correlation or volume factor is not inferred.
Reference pressure of I only fixes its zero and does not convert surface to reservoir.

## Inputs

```python
from wellkit._kernels.pvt.pss_variable import ConstitutivePoint, variable_pss
r = variable_pss([0,1,2], table=[ConstitutivePoint(0,1,0.5),
    ConstitutivePoint(2,3,1.5), ConstitutivePoint(4,5,2.5)],
    initial_pressure_pa=4, bottomhole_pressure_pa=0,
    inventory_reference_pressure_pa=0, volume_basis="reservoir",
    pressure_unit="Pa", volume_unit="m3", time_unit="s",
    time_atol_s=1e-10, time_rtol=1e-11, pressure_atol_pa=1e-8,
    pressure_rtol=1e-11, max_evaluations=30000, max_depth=20, max_iter=100)
assert len(r.states) == 3
```

`ConstitutivePoint(pressure_pa, storage_m3_per_pa, productivity_m3_per_pa_s)` requires
p≥0, S>0 and J>0. The table must have at least two strictly increasing pressure
nodes; it rejects duplicates, even with different S/J, and inversions. It interpolates
S and J **linearly** between each pair. Nodal positivity guarantees positivity of
both laws in each segment. It does not smooth, deduplicate, fill or extrapolate.
S and J may increase or decrease with p; a constitutive trend not given is not
required.

All numeric inputs are exact Python int/float, without bool/subclasses, finite and
representable in float; they are normalized to binary64 like constant API #59.
It accepts no None, NaN, infinity, strings or out-of-range integers. It does not
promise preserving integer differences lost when normalizing to float. Zero absolute
pressure/time is valid; zero S or J is rejected. There are no missing values.

Initial and reference pressures must be inside the table. `bottomhole_pressure_pa`
is constant, non-negative and ≤p_initial; it may lie below table minimum, but the
state is never propagated below that minimum. It does not admit injection, variable
pwf schedules, phase changes, inferred compressibility/PVT or explicitly time-
dependent coefficients. Those problems remain outside, not replaced by constants
or by another module's schedules.

`times_s` contains non-negative elapsed times from initial pressure; order and
repetitions are kept. Each query depends on the same initial state, not the previous
query. The accepted integral is shared, so a state can change in its last digits,
within the tolerances, with the other times of the call. Table/iterables are not mutated. Repeated queries are resolved once. An empty
list validates the contract and returns states=().

## Temporal evolution and monotone regime

The model is

`dp/dt = -J(p)*(p-pwf)/S(p)`, `q=J(p)*(p-pwf)`.

For p_initial>pwf and positive coefficients, p decreases, N increases and q≥0
while the state remains in the table. Rate need **not** be monotone for arbitrary
J(p); that condition is not imposed. If p_initial=pwf, pressure and inventory remain
constant and q=N=0 for every requested time.

Mean pressure is a lumped homogeneous tank. Spatial diffusion, general geometry,
aquifer influx, well storage, multiphase or fluid mixing are not solved. J is
supplied effective productivity/mobility, without inferring it from skin, k,
viscosity or a geometry. Table defines the model; its physical validity for a
fluid/reservoir is resolved by the client, without universal EOS claim.

To avoid direct time singularity at p=pwf, use
`y=ln((p_initial-pwf)/(p-pwf))`, `p(y)=pwf+(p_initial-pwf)exp(-y)`. Then

`t(y)=integral from 0 to y of S(p(v))/J(p(v)) dv`.

This integrand is positive and finite on the table. It is integrated in y by
adaptive Simpson with 80-digit Decimal, also splitting exactly at constitutive-node
crossings. Quadrature only determines time; **N and I are integrated analytically**
by trapezoids of linear law S(p), without integrating sampled rates or multiplying
current S by a finite pressure drop.

The ratio of two positive affine laws has fixed-sign derivative within each segment;
its global minimum is at a node. Therefore min_nodes(S/J)>0 gives a lower bound of
dt/dy to enclose the time root. The interval starts at 0≤y≤min(60, t/min(S/J), y_table),
with y_table=ln((p_initial-pwf)/(p_min-pwf)) if p_min>pwf. For p_min≤pwf there is
no exit through table minimum before reaching numerical limit y=60.
A law is never extended to construct a bracket.

Inversion takes Newton steps with dt/dy = S/J, bisects when a step leaves the
bracket, and uses the positive dt/dy lower bound to shrink the bracket while
preserving the time sign. If quadrature uncertainty hides that sign, it tightens
the tolerance by four and integrates again.
Simpson correction `abs((S_izq+S_der-S_total)/15)` is a numerical error
estimate, **not a universal mathematical certificate**; it is compared with
independent oracles. It is not parameter fitting or statistical confidence.

## Tolerances, convergence and budget

`time_atol_s` and `pressure_atol_pa` must be positive; `time_rtol` and
`pressure_rtol` non-negative, all finite and explicit. For t>0 on the variable path:

- T_tol=time_atol_s+time_rtol*|t|.
- P_tol=pressure_atol_pa+pressure_rtol*|p_initial| (declared fixed reference).
- Converges only if `abs(t_calculated-t)+estimated_error <= T_tol` and remaining
  pressure interval width ≤P_tol.
- Initial quadrature receives T_tol/8 distributed proportionally over its segments;
  its tolerance may be tightened if the bracket is ambiguous.

Precision beyond the context is not promised: if T_tol<t*1e−30 or
P_tol<|p_initial|*1e−30, it raises `unattainable_tolerance`. If Decimal
representation loses a positive drop or the state reaches pwf by finite-time
rounding, it raises `precision_limit` instead of inventing stationary pressure/rate.
Fixed limit y≤60 is an explicit conservative numerical domain, not a physical cutoff
or table saturation.

`max_evaluations` limits new S/J integrand evaluations for the whole call; there is
a shared cache and a shared accepted integral between queries. `max_depth` is maximum subdivision
depth per segment, integer between 1 and 40. `max_iter` limits time inversions per
unique query, positive integer. There are no implicit retries outside those budgets
nor substitution by a frozen-coefficient formula.

Returns `VariablePSSResult(states, method, evaluations, iterations,
inventory_reference_pressure_pa)`. Any of the following raises `WellkitError` with
that code **for the whole call**, even if other times would converge:

- evaluation_limit, quadrature_limit, root_limit: the matching setting.
- outside_table: requested time requires leaving the minimum pressure.
- time_domain_limit: requires y>60.
- domain_boundary_ambiguous: estimated time error cannot decide a boundary query;
  not accepted by clipping/tolerance outward.
- precision_limit, unattainable_tolerance: insufficient precision as defined above.

No partial states are returned. Invalid inputs raise `WellkitError` too.
A converged state contains time_s, average_pressure_pa, rate_m3_per_s,
cumulative_m3, inventory_m3 and estimated_time_error_s as floats.
The last is time discrepancy plus estimated quadrature error, not a CI.
Volume accounting conserves I+N at final rounding level; exported pressure,
inventory and N may round independently.

## Constant reduction and verified composition

If all nodes have identical S and J, `method="constant_public_api"` delegates
pressure/rate/cumulative to `pss_material_balance` of #59 with verified SI units.
S/J strictly positive, p_initial≥pwf regime and valid table are asserted beforehand.
Pressure domain is also verified **in log-differential**, before accepting a rounded
pressure float: a drop outside the table is not hidden because that float rounds to
the minimum. It keeps y≤60; final pressure outside table or positive rate underflowing
to zero is not accepted.

Thus constant reduction is exactly the existing API in its three physical values,
within the common domain. Inventory reference follows the new contract I(p_ref)=0.
estimated_time_error_s=0 indicates no numerical time inversion occurred, not infinite
real precision of the donor float. Inversion tolerances apply to the variable path;
constant uses verified binary64 analytic precision of the method. The equilibrium
case requires no inversion on either path.

The test also compares against #65 on a constant bottomhole-pressure segment.
The implementation does not depend on #65 nor modify either of those modules.
It does not convert reservoir/stock-tank nor introduce a PVT correlation to compose
them.

## Representability, errors and limits

Variable operations use a local 80-digit Decimal context with wide exponent;
the table is normalized to floats before that calculation. Every exposed physical
value must fit finite float; a non-zero value underflowing to zero fails with
`result_out_of_range`. Estimated time error is exported with float rounding, not as
an exact high-precision bound. Relative precision in arbitrary cancellations or
bitwise equivalence with another solver is not promised.

Own ValueError errors: `invalid_number`, `invalid_constitutive_point`,
`unsupported_units_or_basis`, `invalid_pressure`, `invalid_tolerance`,
`invalid_budget`, `constitutive_point_required`, `unordered_or_duplicate_pressure`,
`insufficient_table`, `pressure_outside_table`, `invalid_time`, `result_out_of_range`.
Constant path also keeps ValueError errors of public #59 model (e.g. model_range).
Result dataclasses are immutable containers; ConstitutivePoint validates its input.
Broken iterables keep Python errors. No final state after exhaustion nor partial
results on error are returned.

This model is usable end to end within its tables and domain, without requiring a
complete EOS. Variable-pwf with variable S/J, injection, multiple phases, variable
temperature, aquifers, all geometry, PVT correlations or inferred volumetric
conversion remain outside. They are not presented as migrated capabilities nor is
the claim extended to other PSS_MB contracts without their coefficients.

## Synthetic cases and acceptance

[cases/pvt-pss-variable.json](cases/pvt-pss-variable.json) is synthetic. It includes
an independent 70-digit mpmath oracle, version recorded, that integrates
**directly in pressure** S(p)/(J(p)*(p−pwf)) with its quadrature and searches
pressure with a bracket, instead of the implementation's logarithmic variable/Simpson.
It integrates S(p) for volume by an independent route. Reference constants were
generated using mpmath already available only as a tool; the package and tests do
not import it or add it as a dependency.

Exact manufactured case: S(p)=1+p, J(p)=(1+p)/2, p_initial=4, pwf=0. Then
p(t)=4 exp(−t/2), I(p)=p+p²/2 for p_ref=0 and N=12−I(p). **Both** coefficients vary,
although their ratio is constant. Another case with J=1 and S=1+p verifies
`t=4−p+ln(4/p)` and proves freezing S is insufficient. The general fixture has
variable S/J ratio and crosses a mobility node, with state at t=15:
p≈163.03781206013753 Pa, N≈6.665555471330789 m3.

Tests compare each state, monotonicity, sign, accounting reference, large pressure
scale with explicit coefficients, exact #59 reduction, #65 comparison, boundaries
without extension, degenerate tables and failures of the three budgets.
For the general reference, 5e−8 Pa, 2e−9 m3/s and 5e−9 m3 are tolerated, besides
checking requested time tolerance. Expectations are not generated with the tested
module nor vendor data used.

The PR records exact SHA and full suite from source and against a wheel without
dependencies installed in a new venv. The installed suite uses Python -I outside
the checkout with portable tests/specs; it verifies import from site-packages
without source on sys.path. Not verified with vendor software, other Python versions
or operating systems. No PR merge or CI retries.
