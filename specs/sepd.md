# SEPD forecast (stretched exponential)

## Status and scope

Completes «SEPD forecast (stretched exponential).» in the declared domain:
explicit parameters, rate and integration by calendar months. This contract
does no fitting, family selection, economic cutoff or EUR calculation; the
[rate-fit specification](non-arps-rate-fits.md) covers estimating the parameters. Standard library
only; it does not modify Arps, TODO or shared files.

## Sources and decisions

P. P. Valkó and W. J. Lee (2010), *A Better Way To Forecast Production From
Unconventional Gas Wells*, SPE 134231,
[DOI 10.2118/134231-MS](https://doi.org/10.2118/134231-MS),
[public text of the article, table 1](https://www.scribd.com/document/265114550/SPE-134231-MS).
The relation was also compared visually in B. Can (2011), *Probabilistic
Performance Forecasting for Unconventional Reservoirs With Stretched-Exponential
Model*, Texas A&M thesis supervised by P. Valkó, table 3.1, equations 3.1–3.2,
printed page 14 (PDF 27),
[institutional repository and public PDF](https://oaktrust.library.tamu.edu/items/292a17ae-4065-4911-a5cc-bc90b471ff55).
The mathematical relation is used, without copying data, figures or code from
those works.

Age t is calendar days since the start of anchor. q0 is the rate at that date
(t=0), tau is a characteristic time in days and n is dimensionless:

```
q(t) = q0 exp[-(t/tau)^n]                            [bbl/d]
V(a,z) = integral_a^z q(t) dt                       [bbl]
D(t) = n/tau^n * t^(n-1)                            [1/d], t>0
```

With tau>0 and 0<n<=1, q(0)=q0 is finite. For n<1 the derivative and D(t) are
singular as t approaches t=0; derivatives are not computed in this API. The origin
is not shifted to a fictitious day one. n=0, n>1 or negative ages are rejected.
n=1 is the exponential with D=1/tau; it is integrated analytically:
`V=q(a)*tau*(-expm1(-(z-a)/tau))`. The previous exponential is not altered.

## Integration and numeric domain

The [fractional-age extension](decline-fractional-ages.md) supersedes the
historical integration algorithm described here. Its shared implementation and
the retained date restrictions are listed in the
[Python API](../docs/python-api/decline.md#fractional-decline-ages).

For n other than 1 the rate is integrated directly, without subtracting
cumulatives or implementing incomplete gamma functions. In a window with a>0 it
is normalized by q(a), using `exp(-E(a)*expm1(n*log1p(h*x/a)))`, E(t)=(t/tau)^n,
0<=x<=1. In a window starting at zero, t=h*x^(2/n); the integrand is
`(2/n)*x^(2/n-1)*exp(-E(h)*x²)`, multiplied by q0*h. It is divided at its
analytic interior maximum, if any, and normalized by that height. This handles the
origin derivative singularity without omitting a narrow peak between nodes.

Adaptive Simpson is used, comparing each interval with its two halves and
Richardson correction (factor 15). Error budget 1e-12 of the first normalized
estimate per segment, split on subdivision; maximum depth 40 and rejection if
after 100000 interval evaluations a subdivision remains unsolved. It is a numeric
error estimate, not a universal rigorous bound. If it does not converge,
ValueError with prefix integration_limit.

Volume calculation for n!=1 requires **n>=2e-6 and E(stop)<=700**; otherwise it
returns ValueError with prefix numeric_range. They are evaluator limits, not
universal physical restrictions. SEPD accepts 0<n<=1 to evaluate rates, although
volume may reject a window outside those limits. Rates are evaluated in
logarithms; exposures greater than 2000 are treated as infinity because even
with the largest binary64 q0 no rate remains representable. Rate/integral or
intermediate product underflow may lose contributions and return zero. Extreme
finite values have no precision guarantee; non-finite volumes are rejected.

## Inputs

```python
from datetime import date
from wellkit.decline import SEPD, forecast

model = SEPD(anchor=date(2024, 2, 1), q0_bbl_day=100, tau_days=29, n=0.5)
rows = forecast(model, as_of=date(2024, 1, 31), months=2)
print(rows[-1])
```

Immutable SEPD; anchor datetime.date without time, finite positive int/float
parameters, excluding bool/strings, with n<=1. `rate(at)` returns bbl/d at the
start of the date and `volume(start,stop)` bbl over [start,stop), stop>start.
Dates before the anchor are not admitted. Measured values, fitting and
identification are not part of this contract. Other invalid inputs raise ValueError.

ForecastRow and forecast are reused from the existing monthly module without
modifying it: as_of month-end, months non-negative integer, without bool. First
row zero volume and cumulative, rate at the start of the day after as_of; then
complete months with actual calendar days. The close label of February represents
the start of March. Cumulative starts at the forecast, without history. months=0
returns only the reference; a forecast before the origin fails. Cumulative
overflow or dates outside date (years 1–9999) may raise OverflowError/ValueError.

## Synthetic cases and acceptance

`cases/sepd.json`: q0=100, tau=29 days, origin 2024-02-01, n=0,5 and n=1. The
independent 70-digit Decimal oracle uses, for n=0,5, the antiderivative
`F(t)=2*q0*tau*[1-(1+sqrt(t/tau))*exp(-sqrt(t/tau))]`; for n=1 it uses the
exponential antiderivative. It does not call the production integrator. Leap
February with n=0,5 integrates 1532,598482411269 bbl and closes at
36,787944117144235 bbl/d; March integrates 911,2130032237106 bbl. With n=1
February integrates 1833,1496206028173 bbl.

The API tests verify the fixtures through forecast, n=1 against the existing
exponential module, n→1, additivity and singular start. For n=0,1, 0,25, 0,6,
0,9 and 0,99 the volume up to t=tau is compared with the independent series
`q0*tau*sum((-1)^k/[k!*(n*k+1)])`, 40 terms. Validation and numeric limits are
tested. Tolerance 2e-10 relative/1e-10 absolute in ordinary cases; it is not a
precision guarantee for all accepted inputs.

## Reproduction

Run `PYTHONPATH=src python -m unittest discover -s tests -v`. Build a wheel without
new deps, install with --no-deps in a clean venv and copy tests/fixtures outside
the checkout. From there run `python -I -m unittest discover -s tests
-v` and the
previous Python block with -I. Verify import from site-packages and empty
Requires-Dist. The PR records exact SHA, wheel hash and result. Other systems/
Python versions and field data are not verified; no physical validation of a real
extrapolation is offered.
