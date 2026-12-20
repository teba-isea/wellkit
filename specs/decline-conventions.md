# Nominal and effective decline conversion

## Status and scope

New contract and implementation, Python >=3.11, standard library only.
It covers the item «Conversion between nominal and effective decline with an
explicit interval» for exponential (`b=0`), hyperbolic (`0<b<1`) and harmonic
(`b=1`). It includes secant and tangent effective decline, with an explicit
positive window. It does not modify monthly Arps. It does not claim parity with
any product. `b>1`, growing production, mixed conversions, regime changes, data
fitting and volume-averaged rates are outside scope. These limits are contract
decisions, not universal restrictions of decline methods.

## Inputs and API

Import from `wellkit._kernels.decline.conventions`:

```python
from wellkit._kernels.decline.conventions import (
    nominal_to_effective, effective_to_nominal,
)

# Nominal diario fraccional, pérdida efectiva secante de una ventana de 30 días.
e = nominal_to_effective(0.01, interval=30, b=0.5)
d = effective_to_nominal(e, interval=30, b=0.5)
# d ≈ 0.01 por día; e ≈ 0.2438563327032136 (fracción de pérdida).
percent = nominal_to_effective(0.01, interval=30, b=0.5,
                               effective_unit="percent")
```

Both functions take a positional rate and the following keyword options:

| Input | Domain and meaning |
| --- | --- |
| `nominal` | Finite `int` or `float` >=0, **fractional** per time unit; 0.1/year means 10% nominal/year |
| `effective` | Loss over the window, [0,1) or [0,100) depending on the explicit unit |
| `interval` | Required, finite `int` or `float` >0, in the reciprocal time unit of nominal |
| `b` | Finite `int` or `float` in [0,1], default 0 |
| `convention` | `"secant"` by default, or `"tangent"` |
| `effective_unit` | `"fraction"` by default, or `"percent"`; affects only the effective value |

Booleans, strings, `None` and other numeric types are not accepted. Numeric
inputs are converted to `float`. There is no inference of year/month/day or
calendar: for example, nominal 0.36/year and interval 1 year equal 0.03/month
and 12 months. A nominal percentage must be divided explicitly by 100 before
calling. A percentage effective value of 50 requires `effective_unit="percent"`.

## Definition, window and continuous limits

`D` is the nominal rate **instantaneous at the start of the window**, `T` its
duration and `e` the fractional effective decline. For secant, the actual loss
between the instantaneous rates at both endpoints is measured, not between
monthly volumes:

```
q(T)/q(0) = exp(-D*T)                  b = 0
q(T)/q(0) = (1 + b*D*T)^(-1/b)        0 < b <= 1
e = 1 - q(T)/q(0)

D = -log(1-e)/T                      b = 0
D = expm1(-b*log1p(-e))/(b*T)         0 < b <= 1
```

For tangent, `e=1-exp(-D*T)` and `D=-log(1-e)/T`, independently of `b`.
It is the exponential equivalent of the initial logarithmic slope; for `b>0`
it does not represent the secant loss of the hyperbolic curve. `b` is validated
even when the tangent convention does not use it.

For `b=1`, the secant satisfies `e=D*T/(1+D*T)` and
`D=e/((1-e)*T)`. The `b→0` limit is exponential. `D=0` and `e=0` convert to
zero exactly. For a later window of the same hyperbolic curve, the initial rate
changes to `D(t)=D(0)/(1+b*D(0)*t)`; the initial nominal rate must not be reused
without shifting it. The effective value is not annualized by multiplying by
duration nor divided by T to produce an effective rate per time.

## Outputs, precision and rejections

Each call returns a single `float`, with no state or partial results.
It uses `log1p` and `expm1`; it evaluates the ratios `log1p(x)/x` and
`expm1(x)/x` with limit 1 when x is zero, avoiding division by subnormal b. It
does not round to whole percentages or impose an arbitrary threshold to replace
b with zero.

`DeclineConventionError(ValueError)` exposes a stable `.code`:

| Code | Condition |
| --- | --- |
| `invalid_number` | Rate, interval or b with invalid type, non-finite, or integer not convertible to finite float |
| `invalid_interval` | Interval <=0 |
| `invalid_b` | b outside [0,1] |
| `invalid_convention` | Option other than secant/tangent |
| `invalid_unit` | Option other than fraction/percent |
| `invalid_nominal` | Negative nominal rate |
| `invalid_effective` | Negative effective value or >= full loss in the chosen unit |
| `numeric_range` | Non-finite or zero-rounded D*T exposure, non-representable positive result, percentage conversion underflow to zero, or computed effective value rounding to 1/100 |

Validation is performed in this order: rate type/finiteness, interval, b,
convention, unit, rate domain, calculation. Missing required arguments or
invalid argument names raise Python `TypeError`.
Conversion is not promised for every combination of finite floats: an overflowed
D*T product is rejected even if another algebraic evaluation could avoid it.
Relative accuracy of recovered nominal rates is also not guaranteed when e is so
close to 1 that its original precision was lost. Rounding and subnormals depend
on the platform's float arithmetic.

## Fixture and acceptance

[cases/decline-conventions.json](cases/decline-conventions.json) is standard JSON
without NaN/Infinity. It contains complete inputs, unique identifiers, synthetic
analytic results and rejections with expected code. Reference results::
exponential with `D*T=ln(2)` loses 1/2; hyperbolic with b=1/2 and D*T=2
loses 3/4; harmonic with D*T=1 loses 1/2. The cases do not come from a product.
Additional tests include non-finite values, invalid types, saturation, continuous
limits, unit change, consecutive windows and rates of order 1e-20.
Ordinary comparison: relative tolerance 1e-12 and absolute zero; a small rate is
not compared using absolute tolerance alone.

Verification from the checkout for development:

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
```

Delivery validation: build a wheel and install it with `pip --no-deps` in a new
venv; from an external directory run `python -I` to confirm that
`wellkit._kernels.decline.conventions.__file__` belongs to the venv and call both
functions; run the full suite and its own suite against that installation, plus
the existing Arps example and `git diff --check`. Commands, results and validation
artifacts are recorded in the delivery PR, without a required workspace path.
Linux/Python 3.12 was verified; macOS, Windows, Python 3.11/3.14 and hosted
Actions were not verified.

## Sources and decisions

Independent primary source: SPEE, *Recommended Evaluation Practice #6 —
Definition of Decline Curve Parameters*, version 1.0, Spring 2002, pages 1–4.
The [SPEE index](https://spee.org/recommended-evaluation-practices/) links the
[REP #6 PDF](https://www.dropbox.com/scl/fi/4opvoa8ms9dv09ikq2pn8/REP06-DeclineCurves.pdf?rlkey=2kcb0l0yw4oxgvdv175gbvfph&dl=0).
Definitions and equations were consulted; no vendor code or data was copied.
The explicit T, API names, units, bounded domain, errors and numeric range policy
are new decisions of this specification.
