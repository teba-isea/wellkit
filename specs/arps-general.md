# Hyperbolic and harmonic Arps: projection with declared parameters

## Status and scope

Delivered scope: instantaneous rate and analytic monthly integral for `0<b<1`
(hyperbolic), `b=1` (harmonic) and the `b=0` limit (exponential). No external
dependencies or proprietary library. No fitting of q0, D or b, family
selection, observation preparation, uncertainty, re-anchoring, transition to
terminal decline or economic cutoff is implemented. Therefore the broad items
«Hyperbolic Arps» and «Harmonic Arps» are not declared complete: fitting and
its identification limits remain to be defined and validated. TODO and the
previous exponential API are not touched.

## Sources and decisions

- J. J. Arps (1945), *Analysis of Decline Curves*, Transactions of the AIME
  160, 228–247, [DOI 10.2118/945228-G](https://doi.org/10.2118/945228-G).
  [Public AIME/OneTunnel record and abstract](https://onetunnel.org/documents/petroleum-economics-analysis-of-decline-curves-t-p-1758-petr-tech-sept-1944-).
  The full text of this edition requires access; it was not used as evidence
  of having read the equations.
- H. Dou et al. (2009), *Analysis and Comparison of Decline Models: A Field
  Case Study for the Intercampo Oil Field, Venezuela*, SPE Reservoir Evaluation
  & Engineering 12(1), 68–78, [DOI 10.2118/106440-PA](https://doi.org/10.2118/106440-PA).
  [Public text deposited by the author](https://www.researchgate.net/publication/250089911_Analysis_and_Comparison_of_Decline_Models_A_Field_Case_Study_for_the_Intercampo_Oil_Field_Venezuela),
  section «Analysis of Decline Models», equations 1, 2, 4 and 6. Its
  rate–time relation is used with the exponent `n` renamed to `b`. The
  following integral is derived directly from that relation; the field data in
  the article are neither copied nor used to validate this module.

With `t` in days elapsed since the anchor and `D` nominal daily:

```
q(t) = q0 (1+b D t)^(-1/b)                  b > 0       [bbl/d]
q(t) = q0 exp(-D t)                        b = 0       [bbl/d]

F(t) = q0/[D(1-b)] [1-(1+b D t)^((b-1)/b)]  0<b<1      [bbl]
F(t) = q0/D log(1+D t)                     b = 1       [bbl]
F(t) = q0/D [1-exp(-D t)]                   b = 0       [bbl]
F(t) = q0 t                                D = 0       [bbl]
V(a,z) = F(z)-F(a)
```

The code integrates locally to avoid subtracting nearly equal cumulatives. If
`h=z-a`, `d=D/(1+b D a)`, `x=b d h`, `r=log1p(x)/x`, `y=(1-b)d h r`:

```
V(a,z) = q(a) h r [-expm1(-y)/y]
```

Each ratio is taken as exactly 1 at zero. This covers `D=0`, `b→0`, `b→1` and
products that underflow to zero without arbitrary b thresholds. For `b=0` it
delegates directly to the previous exponential model: exact equality of rates,
volumes and rows. The derivative of F is q and the integral is additive.

## Minimal public contract

```python
from datetime import date
from wellkit.decline import Arps, forecast

model = Arps(anchor=date(2024, 2, 1), q0_bbl_day=100,
              decline_per_day=2/29, b=0.5)
rows = forecast(model, as_of=date(2024, 1, 31), months=2)
for row in rows:
    print(row.month_end, row.volume_bbl, row.cumulative_bbl, row.rate_bbl_day)
```

`Arps` is immutable, requires a `datetime.date` without time, positive finite
q0, non-negative finite D and finite b in `[0,1]`. Parameters must be finite
real numbers. Booleans and strings are rejected with `invalid_model`.
When declaring a curve, each `Decimal` parameter is converted to binary64.
If conversion loses a non-zero value by rounding it to zero, overflows, or
changes an interior b to 1, it is rejected with `numeric_range`. This check
avoids changing the declared family. The [July 2024 control](../tests/test_dca_rejections.py)
integrates from day 182 to 213, with origin 1 January, q0 = 100 bbl/d
and D = 0,001 d⁻¹. It subtracts the values of N(t) = 100000(1 − exp(−t/1000))
for b = 0 and of N(t) = 100t/(1 + t/2000) for b = 0,5.
D is nominal fraction per day at the anchor, never a percentage, effective loss
or monthly decline. It is consistent with `conventions.nominal_to_effective`
from #9 using `interval=days, b=b, convention='secant'`. The local D changes
with time for b>0. b outside the domain is rejected, not clipped.

`model.rate(at)` returns bbl/d at the start of that date. `model.volume(start,
stop)` returns bbl over `[start,stop)`, with strictly positive duration.
Both reject dates before the anchor with `WellkitError` and code `before_anchor`.

`forecast` and `ForecastRow` are reused from the monthly module without
modifying it: `as_of` must be month-end and `months` a non-negative integer
excluding bool. The first row has zero volume and cumulative; its rate is that
of `as_of+1 day`. The following ones integrate complete calendar months.
Close label of 29 February 2024 = instant of 1 March. The cumulative starts at
the projection and does not include history. Anchors on any day are allowed,
although the first projected window must start on or after the anchor.
`months=0` returns only the initial row. Rates and volumes are not rounded.

## Synthetic cases and acceptance

`cases/arps-general.json` declares interoperable inputs and results:
q0=100 bbl/d, D=2/29 per day, anchor 2024-02-01, reference 2024-01-31.
Leap February has 29 days and March 31. With b=0,5 February integrates 1450 bbl
and closes at 25 bbl/d; with b=1 it integrates 1450 ln(3) bbl and closes at
100/3 bbl/d. The fixture values come from antiderivatives evaluated with
60-digit Decimal and exact rational D; JSON inputs/outputs are rounded to float.

The tests use the public `forecast` entry point and an independent Decimal
oracle for shifted intervals, additivity, interior and near-singular b; they
compare the previous exponential module exactly and the secant conversion of
#9. They cover D=0, tiny D, subnormal b, b near 1, new year, leap years, zero
months, validation and a one-day interval far from the anchor that avoids
cancellation.

binary64 precision: ordinary tolerance 3e-13 relative/1e-12 absolute and 3e-8
relative when comparing limits at distance 1e-8. It is not a universal
guarantee. For b>0 the calculation rejects a non-representable D×days product.
An underflow may return a zero rate. For b=0 the
[exponential limit](arps-monthly.md#projection-and-closes) applies. The projection
rejects non-finite results, including the cumulative, with `numeric_range`.
A close requiring a date after December 9999 causes `calendar_domain`. Both are
`WellkitError` codes.
No EUR is estimated: the harmonic with D>0 has an unbounded cumulative without a
cutoff, and D=0 does too. No synthetic test proves physical suitability in a real
well.

## Reproducible verification

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
python -m pip wheel --no-deps --wheel-dir /tmp/arps-general-wheel .
python -m venv /tmp/arps-general-venv
/tmp/arps-general-venv/bin/python -m pip install --no-deps /tmp/arps-general-wheel/wellkit-0.3.0-py3-none-any.whl
```

Copy tests and specs/cases to a folder outside the checkout and run from there
with `/tmp/arps-general-venv/bin/python -I -m unittest discover -s tests -v`.
Isolated mode avoids PYTHONPATH and the checkout. Verify that `__file__` points
to site-packages and that the installed metadata declares no dependencies. Also
run the preceding Python block there: it is the documented user entry point.
Code SHA, wheel hash and actual result are recorded in the PR.
Only Linux/Python available in Cloud is verified; other systems, other Python
versions, field data and parameter fitting remain unverified.
