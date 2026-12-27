# PLE forecast (power-law exponential)

The [fractional-age extension](decline-fractional-ages.md) supersedes the
historical integration algorithm described here. Its shared implementation and
the retained date restrictions are listed in the
[Python API](../docs/python-api/decline.md#fractional-decline-ages).

## Status and scope

Completes «PLE forecast (power-law exponential).» in the parameter and
evaluation domain declared here: rate and monthly integral. This contract does no
fitting or automatic selection; the [rate-fit specification](non-arps-rate-fits.md)
covers estimating the parameters. It does not implement EUR, economic cutoff or piecewise
transition. It does not modify Arps, Duong, SEPD, TODO or shared files. Standard
library, without legacy or vendor code/data and no new dependencies.

## Sources and decisions

D. Ilk, J. A. Rushing, A. D. Perego and T. A. Blasingame (2008), *Exponential vs.
Hyperbolic Decline in Tight Gas Sands — Understanding the Origin and Implications
for Reserve Estimates Using Arps' Decline Curves*, SPE 116731,
[DOI 10.2118/116731-MS](https://doi.org/10.2118/116731-MS),
[publisher record](https://onepetro.org/SPEATCE/proceedings-abstract/08ATCE/08ATCE/SPE-116731-MS/145104),
[public text of the original article and presentation](https://www.scribd.com/document/499650594/SPE-116731-Ilk-Exp-vs-Hyp-in-Gas-Wells-WPres),
equations 8–10 and slide 9. The equations are used, not their field data,
figures, calibration or published reserves.

Equation 8 models instantaneous decline and its integral leads to equation 9:

```
D(t) = -d ln(q)/dt = D_inf + D1 t^(n-1)
q(t) = q0 exp[-D_inf t - (D1/n) t^n]
C = D_hat_i = D1/n
```

The API uses `d_hat_per_day_n=C`, coefficient of the t^n term, **not** the
initial decline or D_i of previous Arps. With t in days, C and D1 have units
day^(-n), D_inf day^(-1), n dimensionless and q0 bbl/d. The article's label
«intercept at one day» is interpreted according to equation 8:
`D(1 day)=D_inf+n*C*(1 day)^(n-1)`. D1 is not identified with total D at one
day when D_inf is positive. The following unit formulas, limits and integration
are derived from the original relation.

## Origin, formula and family limits

`anchor` is the **origin t=0**, at the start of that date. q0 is the
instantaneous rate at that origin, not a monthly volume, average or necessarily
the maximum measured rate. A historical curve is not re-anchored simply by
changing anchor.

```
q(t) = q0 exp[-D_inf t-C t^n]                         [bbl/d]
V(a,z) = integral_a^z q(t) dt                        [bbl]
D(t) = D_inf+n*C*t^(n-1)                             [1/d], t>0
```

Domain: q0>0, C>=0, D_inf>=0 and 0<n<=1 finite; ages t>=0. Non-increasing rates.
For C>0 and n<1, q(0)=q0 is finite and the integral exists, although D(t) and
the derivative are singular as they approach zero. D(0) is not evaluated nor is
a finite initial decline invented. n=0 is rejected: that limit is not uniform
at the origin. Inputs n>1 are not part of this contract.

- D_inf=0, C>0: exactly SEPD with `tau_days=C^(-1/n)`; the conversion must be
  representable to construct a SEPD model. PLE does not need to convert tau.
- n=1: exponential with decline **D_inf+C**. At this edge D_inf alone is not
  the limit of D(t); for 0<n<1 it is.
- C=0: exponential with D=D_inf, for any admitted n; if both are zero, constant
  rate. These are algebraic limits, not automatic selection.
- With both positive and 0<n<1, the instantaneous term n*C*t^(n-1) tends to zero;
  instantaneous decline tends to D_inf. The curve is not replaced by an
  exponential at a chosen date nor is its t^n term removed.

## Inputs

```python
from datetime import date
from wellkit.decline import PLE, forecast

model = PLE(anchor=date(2024, 2, 1), q0_bbl_day=120,
              d_hat_per_day_n=0.13, d_infinity_per_day=0.004, n=0.5)
rows = forecast(model, as_of=date(2024, 1, 31), months=2)
print(rows[-1])
```

Immutable PLE; Python int/float parameters, without bool/strings. Dates date
without time. `rate(at)` returns bbl/d at the start of the date and
`volume(start,stop)` bbl over [start,stop), stop>start. Dates before the origin
are not accepted.

ForecastRow and forecast are reused from the monthly module without modifying
it. as_of must be month-end and months a non-negative integer, excluding bool.
Initial row with zero volume/cumulative and rate at as_of+1 day; then complete
month integrals with actual days, leap days and year changes. Close label of
29-02-2024 means start of 01-03-2024. Cumulative starts at the forecast, without
history. months=0 returns only the reference. Each projected interval must start
on or after the origin.

## Stable evaluation and numeric limits

log(q)=log(q0)-E(t) is evaluated, E=D_inf*t+C*t^n; q0 is preserved exactly at
zero. To avoid overflowing C*t^n it is computed in logarithms. If that term
exceeds 2000, it is treated as infinity: even with maximum binary64 q0 no rate
remains representable. This is not a minimum rate or economic cutoff.

Exponential branches are analytic, with expm1 to avoid cancellation and a form
that preserves the constant limit for tiny D. If D*h overflows, the unit
integral uses 1/D. A non-finite exponential coefficient is rejected.

In the genuinely mixed case, C>0 and n<1, volume requires **n>=2e-6 and
E(stop)<=700**. They are numeric evaluator bounds, not physical. Outside them
the window is rejected with ValueError and prefix numeric_range. Rate admits the
full declared mathematical domain, although the integral may reject it.

For a>0 the rate normalized by q(a) is integrated over x∈[0,1], using the stable
local change `D_inf*h*x+C*a^n*expm1(n*log1p(h*x/a))`. For a=0 change to
`t=h*x^k`, k=2/n. The normalized integrand comes from:

```
k*x^(k-1)*exp(-A*x^k-B*x²), A=D_inf*h, B=C*h^n
```

It is divided at the interior maximum when it exists: unique root of
`k*A*x^k+2*B*x²=k-1`, refined with 60 bisections; otherwise the maximum is at 1.
It is scaled by its height to resolve peaks without missing them between nodes.
The own integration uses adaptive Simpson and Richardson correction (factor 15),
budget 1e-12 of the first normalized estimate per segment, depth 40 and rejection
if after 100000 intervals a subdivision remains unsolved. Private SEPD helpers
are not imported and that code is not modified.

The estimated Simpson error is not a universal rigorous bound. If it does not
converge, ValueError with prefix integration_limit; if grid/volume exceed range,
numeric_range; invalid inputs, ValueError. Binary64 may underflow to zero or
lose small contributions; precision is not guaranteed for every extreme finite
float. Reused calendar/cumulative may raise OverflowError/ValueError when leaving
years 1–9999 or overflowing the cumulative.

## Synthetic cases and acceptance

`cases/ple.json`: q0=120 bbl/d, C=0,13 day^(-0,5), D_inf=0,004/d, n=0,5,
origin 2024-02-01. Reference 2024-01-31, two months. The oracle integrates in
80-digit Decimal, with 16-node Gauss–Legendre and 8 panels, after t=u²:
`2*q0*u*exp(-D_inf*u²-C*u)`. Legendre roots are obtained by Newton in Decimal
and weights by `2/[(1-x²)P16'(x)²]`. Doubling to 16 panels changes the result
by less than 1e-60 bbl. It is independent of production Simpson. February
integrates 2101,075377288013 bbl and closes at 53,059839183075646 bbl/d; March
integrates 1324,0483715987175 bbl and closes at 34,48471121984864 bbl/d.

The tests enter through forecast, compare n=1 and C=0 with the existing
exponential, D_inf=0 with SEPD for several exponents, both positive with the
fixture and with an independent double series integrated to one day:
`q0*sum[(-D_inf)^j*(-C)^k/(j!*k!*(j+n*k+1))]`. They also test n→1, initial
singularity, additivity, constant, dates and range rejections. Ordinary
tolerances 2e-10 relative/1e-10 absolute, and 2e-9 for n→1 at separation 1e-10;
they are evidence for those cases, not universal guarantees.

## Reproducible verification

From the checkout, `PYTHONPATH=src python -m unittest discover -s tests -v`.
Build a wheel with `python -m pip wheel --no-deps`, install with --no-deps in a
clean venv without system-site-packages, copy tests/specs/cases outside the repo
and run there `python -I -m unittest discover -s tests -v`. Also run the previous
example with -I; confirm import from site-packages, source hash equal to installed
and empty Requires-Dist. Exact SHA, wheel hash and results are recorded in the PR.
Other systems/Python versions and field data are not verified; physical suitability
of a real projection is not claimed.
