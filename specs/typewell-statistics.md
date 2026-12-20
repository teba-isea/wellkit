# Monthly percentiles and cumulative distributions

## Status and scope

Independent contract with standard library, Python >=3.11 and synthetic data.
It covers exactly these TODO.md lines at base
`a6affe531f71fd3a757565239584450951bf7ed6` (without modifying that file):

- 24: `- [ ] Monthly exceedance percentiles P10/P50/P90 with minimum coverage.`
- 25: `- [ ] Empirical cumulative distribution of a sample.`
- 26: `- [ ] Normal fit of the cumulative distribution.`

It does not implement filling, P50 forecasting, identity inference, anchor
selection, unit conversion or parity with vendor software. Other capabilities
remain open. No vendor code/data or legacy tools are used. No dependencies are
added. Minimum coverage here is an absolute count, not a percentage of an
inferred population.

## Inputs

```python
from wellkit.typewell import (
    OffsetValue, monthly_percentiles, empirical_cdf, fit_normal_cdf,
)

rows = [OffsetValue(c, 0, v) for c, v in zip('ABC', [10, 20, 30])]
result, = monthly_percentiles(rows, min_count=3)
assert (result.p10, result.p50, result.p90) == (28, 20, 12)
assert empirical_cdf([10, 20, 20, 30]).cdf(20) == 0.75
assert fit_normal_cdf([-1, 1]).cdf(0) == 0.5
```

`OffsetValue(completion_id, offset_months, value)` represents a single
observation per completion and month. ID: non-empty, non-whitespace-only string,
preserved exactly and case-sensitive. `offset_months`: Python integer (not bool),
month index relative to an explicit anchor resolved by the caller; negative
indices and gaps are admitted. It does not represent days or an unresolved
calendar date. `value`: Python int/float (not bool or subclasses) or None. Finite
monthly values must be non-negative. Zero is measured. None, NaN and both
infinities are excluded. Integers outside float domain, strings and other objects
are rejected.

All rows must represent one magnitude and comparable unit, for example m³/month;
there is no dimensional check. Percentiles preserve that unit.
If the caller chooses normalized values, they keep value unit / factor unit.
Integration example with #6 only through its public API:

```python
from datetime import date
from wellkit.typewell import FirstValid, MonthlyValue, OffsetValue, align, monthly_percentiles

aligned = align([MonthlyValue('A', date(2024, 1, 1), 20)], FirstValid(), factors={'A': 2})
rows = [OffsetValue(r.completion_id, r.offset_months, r.normalized_value)
        for r in aligned]
assert monthly_percentiles(rows, min_count=1)[0].p50 == 10
```

Sample models also accept finite negative values. The caller supplies a sample
of one magnitude/unit. CDF returns a dimensionless probability; query x, mean
and sigma use the sample unit. For both models None/NaN/infinities are excluded,
keeping zero. A sample without finite values fails. Each finite occurrence
weighs the same, including ties. Queries accept int/float, including ±infinity
(CDF 0/1); they reject NaN, bool and other types.

## Rules

`monthly_percentiles(observations, *, min_count)` consumes a finite non-empty
iterable of OffsetValue. `min_count` is a positive integer, not bool.
It rejects all duplicate ID/month pairs, even null, to avoid overweighting.
It returns a tuple ordered by month of immutable `MonthlyPercentiles(offset_months, count, p10, p50,
p90)`. `count` counts only finite values from distinct
completions. A month present only with excluded rows has count=0. If
count < min_count, the three percentiles are None. That month is not omitted or
replaced by zero. A month without any row remains absent. Completions are not
invented. Count has no cohort denominator or implicit fraction.

With n sorted values x[0]…x[n−1], for **non-exceedance** probability p:
h=(n−1)p, i=floor(h), w=h−i and Q(p)=(1−w)x[i]+w*x[i+1]. If w=0, x[i] is
returned without accessing i+1. **Exceedance** outputs are P10=Q(0.9), P50=Q(0.5),
P90=Q(0.1); therefore P10 ≥ P50 ≥ P90. For [10,20,30], h=1.8,1,0.2 and results
28,20,12. For n=1 all three outputs coincide. They are interpolated quantiles,
not guarantees of exact frequency in a discrete sample.

`empirical_cdf(values)` returns `EmpiricalCDF(sample)` with a finite sorted
immutable sample. Its `.cdf(x)` method evaluates F_n(x)=#{X_i≤x}/n; it preserves
multiplicity and is right-continuous. It does not interpolate between
observations. For [10,20,20,30], F(19)=1/4 and F(20)=3/4; below the minimum it is
zero and from the maximum it is one. A constant sample defines a valid unit jump.

`fit_normal_cdf(values)` returns `NormalCDF(count, mean, sigma)`. It is an
**estimated normal CDF**, distinct from the empirical CDF. It uses arithmetic mean
and sigma=sqrt(Σ(X_i−mean)²/n), population MLE dispersion (ddof=0), not sample
correction with n−1. `.cdf(x)` evaluates Φ((x−mean)/sigma), with
Φ(z)=(1+erf(z/√2))/2. Domain: finite non-empty sample with representable, finite
and strictly positive sigma. A constant sample, including n=1, fails with
`zero_variance`; no epsilon is invented nor is a point mass presented as a normal
with positive dispersion. If rounding makes sigma zero it also fails.
It does not estimate fit quality, uncertainty, normality or model validity.

Result objects are built by the functions; their dataclass constructors are
containers and do not validate manual parameters. Inputs are not mutated.
Arithmetic is binary float; normal rounding and underflow are admitted.
Interpolation uses a convex sum and the CDF uses standardization that avoids
overflowing the subtraction of opposite extremes or the product sigma*√2.
Permuted samples give identical results because they are sorted before
calculation.

## Rejections

`StatisticsError(ValueError)` exposes a stable `.code`. Text is informative.
min_count is validated, then each row (type, ID, month, duplicate, value), then
empty input and per-month results. For samples: each value, empty and fit.
No partial results are returned. A broken or non-iterable iterable keeps its
original Python error; there is no string coercion or silent type recovery.

| Code | Condition |
| --- | --- |
| invalid_min_count | Threshold other than positive integer |
| invalid_observation | Row is not OffsetValue |
| invalid_completion | Invalid ID |
| invalid_month | Monthly index not integer or bool |
| duplicate_month | Repeated ID/month, even if value is missing |
| invalid_value | Invalid type, non-representable integer or negative finite monthly value |
| empty_input | No monthly row |
| empty_sample | No finite value in sample |
| invalid_query | Invalid query, NaN or non-representable integer |
| zero_variance | Estimated dispersion equal to zero in float |
| fit_domain | Estimated parameters outside finite float domain |

## Evidence and limits

[cases/typewell-statistics.json](cases/typewell-statistics.json) contains new
units, inputs and constant outputs. Percentiles are computed by the preceding
weights; empirical CDF by counting. For [-1,1], mean=0, sigma=1 exactly;
Φ(0)=1/2 and rounded Φ(±1) values are fixed in the fixture, with absolute
tolerance 2e−15. Expectations are not generated by calling the tested
implementation.

## Sources and decisions

The CDF by counting is the standard empirical distribution function. The normal
CDF uses the standard normal distribution with maximum-likelihood estimates of
location and scale. Method defined by Wellkit: the coverage threshold,
exceedance mapping, percentile interpolation and numerical policies are
specific to this contract.

### Reproduction

`tests/test_typewell_statistics.py` consumes the fixture and checks the public
API, #6 alignment, permutations, immutability, coverage limits, null, absent
months, zero, duplicates, ties, type domain, zero variance, infinities and extreme
scales. Commands from the checkout:

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
git diff --check
python -m pip wheel --no-deps --no-build-isolation --wheel-dir /tmp/typewell-wheel .
```

The PR records base/final SHA, wheel and installed test in a clean venv with
`python -I` from outside the checkout. Not compared against vendor software/data,
and other operating systems or Python versions were not verified.
