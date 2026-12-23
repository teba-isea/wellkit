# grid-bilinear-resample

## Status and scope

Independent contract `grid-bilinear-resample/v1`: bilinear resampling of source
grid values at the explicit centers of a destination grid. Implementation and
data fully synthetic derived from the rules of this task; without vendor code,
data, legacy tools or dependencies. No parity with third parties is claimed.
It does not include reprojection, unit conversion, IDW or subtraction with
resampling.

It covers exclusively `TODO.md:33`, whose exact line at base `8fbb5d2` is:

Quoted from TODO.md in the original Spanish.

```text
- [ ] Remuestreo bilineal a los centros de una grilla destino.
```

TODO remains unchanged. Other capabilities and any equivalence with external
software remain open.

## Inputs

```python
from wellkit._kernels.grid.subtract_aligned import GridError
from wellkit._kernels.grid.resample import resample_bilinear

result = resample_bilinear(source, destination)
```

Both arguments are complete grids with the exact format and validations of
[grid-subtract-aligned/v1](grid-subtract-aligned.md): `shape: [ny, nx]`, lists
`x`, `y` of increasing regular centers, explicit labels `crs`, `coordinate_unit`,
`value_unit`, and row-major `values` list. Only `None` / JSON `null` represents
absence. Numbers are interpreted as binary64; booleans and numeric strings are
not valid numbers. The existing validator is reused without modifying it,
including its internal regularity tolerance and geometric overflow rejections.

`destination.values` is required and fully validated, although its values do not
participate in interpolation and are replaced in the output. It may contain only
`null`. CRS, coordinate-unit and value-unit labels must match literally between
both grids. Requiring the value unit avoids labeling source results with an
incompatible destination unit. Shape, extent, centers or resolution are not
required to match.

## Intervals, weights and absence

For each destination center `(x, y)`:

1. If any coordinate is outside the closed interval `[first center, last center]`
   of the source, produce `null`. The domain is the center range, not extended to
   cell edges.
2. If a coordinate exactly matches a binary64 source center, use only that index
   with weight 1 on that axis. Do not query zero-weight neighbors.
3. Otherwise, find the two consecutive actual centers `l < q < r`. Their weights
   are `(r-q)/(r-l)` and `(q-l)/(r-l)`. Do not reconstruct coordinates from origin
   and nominal step, do not extrapolate and do not apply tolerance to move a
   destination center.
4. Take the Cartesian product of supported indices of both axes. If any of their
   source values is `null`, produce `null`. Do not renormalize around gaps. Support
   is decided by strict geometric inequalities, before computing weights: a
   mathematically positive weight that underflows to zero still propagates absence.
5. If all required neighbors have values, interpolate first in X for each row and
   then in Y. Each axis interpolation uses `math.fsum(value * weight)`; it does not
   use value differences that could overflow when subtracting opposite extremes.
   Each intermediate result must be finite. Both weights are computed from their
   respective distances, without obtaining one as `1 - other`.

A single-center axis has support exclusively at its exact coordinate; any other
coordinate produces `null`. With one singleton axis and the other with several
centers, interpolation is linear over the latter. A 1x1 source only returns its
cell at its exact center. An exact center on both axes uses only that cell, even
if all surrounding ones are absent.

Arithmetic is binary64 and very small values may underflow to zero; this does not
change support or the meaning of absence. Real arithmetic exactness or integral
volume conservation is not promised. The sign of zero is not part of the contract.

## Rejections

Required order:

1. Fully validate `source`, then `destination`, using exactly the order, rules
   and codes of #5. Finiteness is validated even outside the domain or next to
   absent values.
2. Compare `crs`, `coordinate_unit`, `value_unit` in that order: `crs_mismatch`,
   `coordinate_unit_mismatch`, `value_unit_mismatch`.
3. Interpolate in row order. An overflow or non-finite intermediate result rejects
   the whole operation with `numeric_range`, without partial output.

Other inherited codes: `invalid_grid` for structure, container and label types, metadata
and invalid axes; `invalid_number` for coordinates or values that are not numbers, including booleans, or
are non-finite or outside binary64 range;
`numeric_range` for internal non-finite geometric arithmetic with finite
inputs. `GridError` is the same public class from #5, subclass of `ValueError`,
with stable `code` attribute.

The output keeps exactly the shape, centers, CRS and both unit labels of the
destination after the binary64 numeric conversion already specified by #5. Values
come exclusively from the source. Inputs are not modified and output lists are
not shared with them. The previous `subtract_aligned` API and all its validations
are preserved.

## Synthetic cases and acceptance

[JSON fixture](cases/grid-bilinear-resample.json): `contract`, `operation`, list
`cases`, each with `id`, `input: {source, destination}` and `expected: {grid: ...}`
or `{error: ...}`. It contains 17 synthetic cases with independent expected
constants: plane `z=2x+3y+5`, half step, finer and coarser resolutions, X/Y limits
and exterior, zero and positive weight neighbors, singleton rows/columns, 1x1,
large opposite values, incompatibilities and geometric overflow. A legal JSON
number `1e309` checks finite rejection; the strict reader rejects non-standard
`NaN` and `Infinity` tokens.

`tests/test_grid_bilinear_resample.py` runs the public API, compares all metadata
and lengths, checks list ownership and absence of mutation, and adds one-ULP,
underflowed-weight, real intervals within inherited tolerance and shared
validation regressions. Metadata, `null` and zeros are compared exactly. Non-zero
values: finiteness and relative error <= `1e-12`, without absolute floor. The
interval test uses `Fraction` as independent reference on the actual binary64
coordinates.

Run `python -m unittest discover -s tests -v` with the package installed. To verify
distribution, build a wheel without new dependencies, install in a clean virtual
environment and run with `python -I` from outside the checkout, copying tests and
fixtures to that directory. Check that `wellkit.__file__` comes from the clean
environment's `site-packages`. This acceptance verifies the synthetic contract
and installed package; it does not check real data, vendor software or
capabilities outside scope.

## Public contract and evidence

This function is stable and is registered in `wellkit.call`; its records travel as JSON.
Coordinates are planar and already projected, and labels are compared literally.

`spatial.resample_bilinear`. The bilinear equation v = ax + by + cxy + d, as stated in
[BYU CS 450, Bilinear Interpolation and Mapping](https://faculty.cs.byu.edu/~farrell/cs450/BilinearInterpolationAndMapping.pdf)
and in the [NIST Dataplot reference manual](https://itl.nist.gov/div898/software/dataplot/refman2/ch3/bilinter.pdf).
Neither prints a numeric result, so the case is worked by hand: v = 1 + 2x + 3y + 4xy
gives 3.5 at (0.25, 0.5).

Measured on a 0 to 100 m square against exact surfaces: a plane and a bilinear
surface are reproduced to below 1e-9 m. For 10 + 5 sin(x/30) cos(y/40) the largest
error is 0.101 m at 10 m spacing and 0.0256 m at 5 m, second order in the spacing.
Outside the source centers the result is missing: there is no extrapolation.
