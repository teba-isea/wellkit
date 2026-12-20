# Explicit scaling and multiplicative conversion of series

## Scope and traceability

Independent implementation of TODO.md line 66 at base
`aaf6e71455a3768a92cb11e83cc201fc4d083246`:
`- [ ] Scaling and unit conversion of series with explicit factors.`
Standard library only, synthetic cases and numbers resolved by the caller.
It does not modify the inventory or other modules. It does not build a universal
registry, infer dimensions or obtain factors from unit names.

Admitted conversion: target = source × declared positive factor. It does not
admit translations or affine/nonlinear formulas. A conversion such as Celsius to
Fahrenheit, which requires an offset, is outside the contract; it must not be
represented by a multiplier. Month duration, density, reference conditions,
currency, rate/volume or datum-dependent factors are not assumed either.
It is the caller's responsibility to declare comparable magnitudes and a correct
multiplicative factor. Labels are opaque: syntactic validation does not certify
physical validity of the factor. The package contains no implicit alias lists or
temperature unit catalog.

## API and example

```python
from wellkit._kernels.series.scaling import UnitConversion, convert_series, scale_series

conversion = UnitConversion(source_unit='L', target_unit='m3', factor=0.001)
converted = convert_series([1000, None, 0, -2500], source_unit='L', conversion=conversion)
assert converted.unit == 'm3'
assert converted.values == (1, None, 0, -2.5)
scaled = scale_series(converted.values, factor=-2, unit=converted.unit)
assert scaled.unit == 'm3'
assert scaled.values == (-2, None, 0, 5)
```

`UnitConversion(source_unit, target_unit, factor)` is an immutable container
validated on construction. Labels must be non-empty, non-whitespace-only Python
strings. They are preserved exactly, with case, spaces and symbols; no trimming
or alias resolution. `factor` must be a finite positive Python int/float,
excluding bool and numeric subclasses. It is stored as float. Its declared
dimension is target_unit / source_unit. There is no implicit factor or automatic
inversion.

`convert_series(values, *, source_unit, conversion)` requires source_unit to
match conversion.source_unit **exactly** and conversion to be UnitConversion. It
multiplies each available value by conversion.factor and returns
`ScaledSeries(values, unit=conversion.target_unit)`. A mislabeled source fails
before consuming the series. To invert, the caller declares another object with
swapped labels and a valid reciprocal factor; that contract is not inferred.

`scale_series(values, *, factor, unit)` applies a finite **dimensionless** factor.
It admits positive, negative or zero and keeps unit. Scaling by zero is an
explicit operation: known values become zero, but null remains null.

In both functions `values` is a finite, possibly empty iterable of None or finite
Python int/float (excluding bool and subclasses). Negatives and zero are accepted.
They are converted to float and order is preserved without sorting, grouping,
filling or inventing a key/date. A None value produces None, even if the factor is
zero. The consumer keeps its keys and associates outputs by position; rows are
not changed nor gaps compressed. Empty input returns values=().

## Results and numeric domain

`ScaledSeries(values, unit)` is immutable and values is a tuple. The input
iterable is not modified. Its constructors are output containers; functions
validate values and metadata. Calculations use binary float. Rounding and
representable subnormal results are allowed. An infinite result or underflow of a
non-zero product to zero fails with result_out_of_range: it is not silently
converted into a zero observation. An explicitly zero factor may produce zero.
No partial result is returned when a row fails. Failing iterators keep their
exception.

| SeriesError (stable message) | Condition |
| --- | --- |
| invalid_unit | Invalid label |
| invalid_number | Invalid numeric type, non-finite or integer outside float |
| invalid_conversion_factor | Non-positive conversion factor |
| invalid_conversion | Incorrect conversion object |
| source_unit_mismatch | Source different from declared label |
| result_out_of_range | Non-finite product or non-zero product rounding to zero |

Validation order: UnitConversion validates labels then factor; scale_series
validates unit and factor before values; convert_series validates source,
conversion type and match before values. Errors produced by the iterable itself
are not normalized. Numeric strings, Decimal, booleans, NaN or infinities are not
accepted.

## Portable cases and acceptance

[cases/series-scaling.json](cases/series-scaling.json) contains new cases and hand
results: 1000 L×0.001=1 m3; -2500 L×0.001=-2.5 m3; identity; negative scaling and
explicit zero scaling with null preserved. It uses no external registry or vendor
data.

`tests/test_series_scaling.py` consumes the fixture and verifies the public API,
inversion of an exact binary factor, composition, linearity, exact labels,
non-mutation, immutability, empty input, zero, null, negatives, types, limits,
subnormals and total overflow/underflow rejections. Exact equality is used in
exact binary cases; product 1e308×1e-308 is compared with 1 at absolute tolerance
1e-15. It is not claimed that every physical conversion or composition of decimal
factors produces exact equality.

The PR records tested SHA, wheel SHA256, full suite and examples installed in a
clean environment using Python -I outside the checkout. No new dependencies.
Other versions/platforms and external parity are not verified.

## Sources and decisions

Method defined by Wellkit: multiplicative scaling and conversion with explicit
opaque labels and factors, validation order and overflow rules are Wellkit's own
explicit contract decisions; no external unit standard or vendor conversion table
is used.
