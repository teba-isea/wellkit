# Duong forecast with explicit parameters

The [fractional-age extension](decline-fractional-ages.md) adds direct access
to the origin-based primitive and to rates at positive ages before the anchor.
The date methods follow the calendar rules below.

## Status and scope

Completes «Duong forecast.» in the declared scope: base Duong model, additive
term q∞=0, instantaneous rate and analytic integral and monthly projection.
The [rate-fit specification](non-arps-rate-fits.md) covers estimating these
parameters from dated rates or monthly production.
This forecast uses declared parameters and a zero additive rate. Its scope
ends at the instantaneous rate, integral and monthly projection.

## Sources and decisions

A. N. Duong (2011), *Rate-Decline Analysis for Fracture-Dominated Shale
Reservoirs*, SPE Reservoir Evaluation & Engineering 14(3), 377–387,
[DOI 10.2118/137748-PA](https://doi.org/10.2118/137748-PA),
[public text of the article](https://www.academia.edu/120530863/Rate_Decline_Analysis_for_Fracture_Dominated_Shale_Reservoirs),
equation 5 and appendix A (A-9). Its base rate–time relation is used, without
copying field cases. Equation 10 with nonzero q∞ is not implemented.
The anchor normalization and following local integral are derived here.

Let u=age/(1 day), uA=anchor_age/(1 day). a and m are dimensionless under this
fixed daily convention; parameters defined with months cannot be transferred to
this API without conversion. The origin defines age zero and the anchor declares
an instantaneous rate qA in bbl/d, not a volume or the day-one rate:

```
q(u) = qA (u/uA)^(-m) exp[a/(1-m) (u^(1-m)-uA^(1-m))]
G(u) = qA uA^m / a * exp[a/(1-m) (u^(1-m)-uA^(1-m))] * (1 day)
V(start,stop) = G(u_stop)-G(u_start)                    [bbl]
```

G is an antiderivative with an arbitrary constant; it is not returned as history.
In the article's day-one form q1 replaces qA and uA=1. The implemented domain is
a>0, m>1 and age>=anchor_age>0. The expression is singular at u=0 and the
original parameterization divides by 1-m: coincident origin/anchor and m<=1 are
rejected. Its limit extensions at u=0 or m=1 are not evaluated.
For m near 1 a stable continuous evaluation is used. Before the maximum the
curve may grow: monotonicity is not forced nor is the start of the decline regime
inferred. The caller selects origin, anchor and parameters.

To avoid subtracting nearby antiderivatives, in h days from age u:

```
L = log1p(h/u)
z = (1-m) L
R(x) = expm1(x)/x, R(0)=1
H = a u^(1-m) L R(z)
V = q(start) u L R(z) R(H) * (1 day)
```

The rate also uses the exponent change from the anchor and log1p. qA is preserved
exactly at the anchor. The integral is additive; the forecast cumulative represents
only future production from the reference.

## Inputs

```python
from datetime import date
from wellkit.decline import Duong, forecast

model = Duong(origin=date(2024, 1, 2), anchor=date(2024, 2, 1),
              q_anchor_bbl_day=100, a=60, m=2)
rows = forecast(model, as_of=date(2024, 1, 31), months=2)
print(rows[-1])
```

Duong is immutable. Dates datetime.date without time; numeric int/float parameters
finite, without bool/strings; qA>0, a>0 and m>1. `rate(at)` returns bbl/d at the
start of the date, `volume(start,stop)` returns bbl over the half-open interval
with stop>start. Both reject dates before the anchor. The origin choice is
independent of the anchor: moving the anchor while keeping age and normalizing
qA preserves the curve, but this API does not estimate or choose the origin.

`forecast` and ForecastRow are reused without modifying the previous monthly
module. Reference as_of month-end, months non-negative integer excluding bool.
The initial row has zero volume/cumulative and rate at as_of+1 day. The following
ones integrate complete months with actual durations, leap days and year change.
The close of 29-02-2024 represents the instant 01-03-2024. months=0 returns only
the initial row. Each month must start on or after the anchor.

## Evidence and limits

`cases/duong.json`: origin 2024-01-02, anchor 2024-02-01 (age 30 days),
qA=100 bbl/d, a=60, m=2. A 70-digit Decimal oracle uses the independent
antiderivative `1500 exp(2) exp(-60/u)` directly, without calling the model.
Leap February integrates 2508,8962560611885 bbl and closes at 69,09904491918165
bbl/d; March integrates 1681,6055859635778 bbl. The tests enter through forecast,
and also verify anchor, additivity, normalization to another anchor, independent
midpoint quadrature, tiny a and m→1, dates and errors.

Ordinary tolerance 2e-12 relative/1e-10 absolute; independent quadrature 2e-8
relative and m→1 limit at distance 1e-10 with tolerance 1e-9. They are evidence
for those cases, not a universal binary64 guarantee. Growth or extreme parameters
may overflow exponents, rates or volumes; ValueError with prefix numeric_range
declares it. Validations also raise ValueError. Underflow may give zero and lose
small contributions. Not every finite float is covered. Reused cumulative and
calendar may raise OverflowError/ValueError if they overflow; years supported by
date are 1–9999.

## Reproduction

Run `PYTHONPATH=src python -m unittest discover -s tests -v`. Build a wheel
with `python -m pip wheel --no-deps`, install it --no-deps in a clean venv, copy
tests and specs/cases outside the checkout and run there `python -I -m
unittest discover -s tests -v`. Also run the previous Python block there with -I;
check import from site-packages and absence of Requires-Dist. Exact SHA and wheel
hash are recorded in the PR. Other systems/Python, real data, parameter
identification and physical suitability of the model in a well are not verified.
