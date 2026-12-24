# Streamlines with homogeneous SPD anisotropy and explicit metric controls

## Status and scope

Experimental through `sweep.trace` with `Anisotropic` permeability. A model of
streamlines on a homogeneous plane with a constant symmetric positive definite
(SPD) tensor, isotropic in affine coordinates. Signed net rates in one unit at
reservoir conditions, single-phase incompressible flow, no field calibration,
heterogeneity, geodesy or time dependence. The step and the capture disk are
defined in the affine metric, not in the physical plane.

The tracer is the isotropic one applied to transformed inputs and outputs.
Specification, fixture and tests are synthetic and use no external data.

No equivalence with any external engine is claimed.

## Darcy derivation and conservation

Let K be a constant SPD matrix, h constant thickness, mu constant viscosity and q
volumetric source rate at reservoir. For `d=p-p_i`, `rho²=d^T*K^-1*d`, the
transformed radial potential is log(rho). A point pressure solution, up to
constant and reference conditions, is:

```
P_i = -mu*q_i/(2*pi*h*sqrt(det K)) * log(rho_i)
grad(log rho_i) = K^-1*d_i / rho_i²
u_i = -(K/mu)*grad(P_i)
    = q_i*d_i/(2*pi*h*sqrt(det K)*rho_i²)
```

Therefore the Darcy superficial velocity contribution does **not** necessarily
point along the Euclidean normal of a pressure ellipse. For a single source it is
along d, with angularly dependent magnitude. For several sources/sinks those
contribution vectors are summed. The x/y components of an isotropic field are not
multiplied without derivation.

The form used for tracing is the field without the common factor `1/(2*pi*h)`:

```
F(p) = sum_i q_i*d_i/(sqrt(det K)*(d_i^T*K^-1*d_i))
```

F has units rate/length; it is not pore velocity nor does it provide times.
A common positive factor of K cancels between determinant and quadratic form:
with imposed q the required pressure changes, but not F or trajectories.
Therefore the API receives a **relative** tensor, without estimating absolute
permeability.

To show conservation and justify the reused tracer, define
`C=K/sqrt(det K)` (det C=1) and its Cholesky `C=A*A^T` (A lower triangular with
positive diagonal, det A=1). With `p=origin+A*xi`:

```
|xi-xi_i|² = d_i^T*C^-1*d_i
F_metric(xi) = sum_i q_i*(xi-xi_i)/|xi-xi_i|²
F_physical(p) = A*F_metric(xi)
```

Transformation of a vector is not confused with that of a gradient: the gradient
carries A^-T; Darcy C transforms it into A. Divergence under this constant change
conserves the source because det A=1. The flux of F/(2*pi*h) through a closed
affine curve around the source, multiplied by h, integrates q. That identity is
compared independently on an analytic ellipse.

If `dxi/ds_metric=F_metric/|F_metric|`, mapping it gives
`dp/ds_metric=A*F_metric/|F_metric|`, a positive multiple of F_physical. It is the
same integral curve with another parameterization. The Euler step in xi can
therefore be reused; **its physical length is not constant**. s_metric is not
turned into time or physical arc length.

## Inputs

```python
from wellkit.sweep import (
    Anisotropic, PermeabilityTensor, RadialWell, TraceControls, WellField, trace,
)

tensor = PermeabilityTensor(4, 0, 1, tensor_unit="relative")
result = trace(
    WellField(wells=[RadialWell("I", 0, 0, 100), RadialWell("P", 20, 0, -100)],
              coordinate_space="projected", length_unit="m", rate_unit="m3/day",
              rate_basis="reservoir"),
    permeability=Anisotropic(tensor=tensor, origin=(0, 0)),
    controls=TraceControls(
        metric_bounds=(-5, -5, 25, 5), seed_count=1,
        metric_seed_radius=1, metric_step=2, metric_stop_radius=.5,
        max_steps=20, cancellation_tolerance=1e-12,
    ),
)
line, = result.physical_lines
assert (line.termination, line.target_id) == ("producer_reached", "P")
```

`PermeabilityTensor(xx,xy,yy,*,tensor_unit)` represents `[[xx,xy],[xy,yy]]` in the
supplied physical x/y axes. tensor_unit must be exactly relative: dimensionless
components on the same scale. Finite Python int/float numbers without bool,
converted to float. Positive diagonals and positive determinant, evaluated by
Cholesky in float precision. An indefinite, singular or ill-conditioned tensor is
not fixed by eigenvalue clipping.

The tensor is immutable. `.affine` returns A as a tuple of two rows.
`to_metric(point, *, origin)` and `to_physical(point, *, origin)` perform the
affine/contragredient change with explicit origin. All points and origin are finite
planar pairs. They do not admit latitude/longitude or perform a projection. For
stability, the tensor is internally scaled by its largest component before
computing Cholesky and normalizing determinant; the scale has no physical meaning.
The metric basis is that deterministic Cholesky, not a hidden principal-angle
choice. Rotating a tensor may change seed phase; the physical field does transform
correctly as a vector, as the rotated test checks.

`radial_field(wells, point, *, tensor)` returns `(Fx,Fy)` unnormalized. It requires
RadialWell, unique identities and finite coordinates; it omits zero rate. An
active well center is singular and fails; empty or cancelled field may return
(0,0). Rates must be in one unit/basis; that provenance is not inferred.
The operation is mathematical, without h/phi or a physical velocity result. Darcy
flux would need thickness and coherent volumetric units per the derivation, and
pore velocity also porosity: they are not supplied here.

`trace_anisotropic` requires all named arguments of the example, except optional
cancel=None. coordinate_space must be projected and rate_basis reservoir.
length_unit and rate_unit keep the tracer contract: m/km/ft and m3/day/bbl/day.
Rates are not converted when a label changes. Wells in the same projection, common
units and volume basis are the caller's responsibility. The origin is physical; a
pattern center is not inferred.

## Field metric versus numeric controls

The metric_* names are deliberate and required:

- metric_seed_radius: seed circle in xi, with uniform angles from +xi_x.
  In physical space it is an ellipse around each injector.
- metric_step: Euler length in xi. In physical space it depends on A direction.
- metric_stop_radius: capture disk in xi. In physical space it is an ellipse, not
  a Euclidean circle with that radius. The example arrival is at that declared
  ellipse.
- metric_bounds: rectangle in xi transformed into a physical parallelogram.
  It is a numerical termination boundary, not a field flow barrier.

The metric is of length (`|A^-1*d|`); normalizing det A to 1 keeps a stable scale
when multiplying all K by a constant. It is not geodesic distance, physical arc
length or time. step, seed and capture are specified separately from the tensor;
they are not estimated from permeability, rates or neighborhood.
In isotropy K=cI, A=I: all those controls coincide exactly with the existing
isotropic contract, with origin (0,0).

The previous tracer controls unit/limit validation, disk singularities, relative
cancellation, segment-intersection capture, maximum steps, lack of progress and
cancellation. All those controls run in xi; intersections are mapped afterwards.
source_id, seed_index, termination, target_id and steps are preserved, even in a
cancelled prefix. No extra lines, allocation from them or time field are introduced.

`StreamlineTrace(metric_result,physical_lines,tensor,origin)` is immutable:
metric_result is StreamlineResult in xi, with unit/cancellation metadata;
physical_lines is a tuple of Streamline with physical points. steps counts metric
steps, not physical distance. Both representations are delivered together to audit
seed, capture and termination geometry. Their points must not be mixed as if in
the same system.

## Synthetic cases and acceptance

Portable fixture: `specs/cases/pattern-anisotropy.json`. K=diag(4,1), therefore
`C=diag(2,.5)` and `A=diag(sqrt(2),1/sqrt(2))`. Source (0,0) with q=100, sink
(20,0) with q=-100. The physical +x seed is at sqrt(2), and capture on the axis
occurs at `20-.5*sqrt(2)=19.292893218813454`. With metric step 2 there are seven
advances; with a large step it is clipped at the same endpoint, without jumping
the sink.

For the isolated source, direct derivation gives
`F=q*(x,y)/(2*(x²/4+y²))`: (2,0) gives (100,0), (0,1) gives (0,50) and (2,1)
gives (50,25). On the pressure ellipse `(2*cos(theta),sin(theta))`, `rho²=1` and
the normal vector per angle element is `(cos(theta),2*sin(theta))`. Its product
with F is q for every theta. Integrating and dividing by 2*pi recovers the rate:
this is verified at 128 angles, without using the code transformation as geometric
oracle.

For a metric source/sink pair at 0/10, the semicircle
`xi=(5+5*cos(theta),5*sin(theta))` is an exact streamline. The physical curve is
its affine image, and its tangent toward the producer is
`(sqrt(2)*sin(theta),-cos(theta)/sqrt(2))`. Tangency and F sign are checked off
principal axes. Tracer convergence is also tested on
`psi=atan2(xi_y,xi_x)-atan2(xi_y,xi_x-10)`, constant on the exact curve:
for metric length 2, steps .2/.1/.05 reduce error approximately by half; the last
is below .006 radians. Euler order is validated in that case, without global
guarantee.

A tensor rotated 45 degrees, `[[2.5,1.5],[1.5,2.5]]`, is compared with its analytic
inverse and Darcy applied to the gradient of log(rho), and with rotation of the
diagonal tensor field. Tests cover exact isotropy, common K scaling, affine
round trip, translation, seeds, capture, boundary, variable physical length,
cancellation and invalid inputs. Tolerances: 1e-12 in ordinary oracles and
coordinates; 1e-14 comparing scaled transformations, plus declared convergence
threshold.

## Rejections

AnisotropyError(ValueError) exposes `.code`: invalid_number, invalid_point,
invalid_tensor_unit, not_spd, unrepresentable_tensor, invalid_tensor,
invalid_well, duplicate_well, singularity, nonfinite_result,
invalid_coordinate_space and invalid_rate_basis. Errors from controls of the reused
core remain StreamlineError with its public codes.
Omitting required arguments raises TypeError. There is no partial output on error;
cooperative cancellation does return a prefix flagged by the tracer.

Float arithmetic, without exact predicates or SPD repair. Nearly singular tensors
or ratios that underflow may be rejected; non-representable coordinates, fields
and sums fail. A mathematically SPD tensor may lose that property after rounding.
An appropriate origin helps with translated maps, but does not recover precision
lost in inputs. Absolute permeability and pressure are not estimated from these
lines.

Euler convergence must be studied for each geometry and K contrast; mapping can
amplify physical error. General precision near stagnation/separatrices is not
demonstrated. Anisotropic fronts, times and allocation require their own contracts
and validation; they are not obtained automatically by mapping points. No promise
about real fields or vendor behavior.

Distribution validation installs the wheel in a new venv and runs copied
suite/fixtures outside the checkout with Python `-I`. After installing the package,
use `python -m unittest discover -s tests`.

## Stability and evidence

`sweep.Anisotropic` is experimental. The affine transform is derived above and
checked against analytic fields, but no original source with a published solved
case was found for anisotropic streamlines. It warns when first accessed and on
its first call, and `wellkit.call` rejects it with `experimental_operation`.
`PermeabilityTensor` is stable as part of the trace result.

The search of 2026-12-24 found no source that prints an anisotropic streamline, breakthrough time
or areal sweep that Wellkit can reproduce:

- Mortada and Nabor (1961), the solved case wanted here, and Landrum and Crawford (1960), sweep of
  a pattern against the direction of permeability, were not read. OneMine and OnePetro refused
  automated access.
- [An Atlantis Press paper](https://download.atlantis-press.com/article/10892.pdf) gives its
  anisotropic results as small curves, for two-phase flow in fractured nine-spots. Its one
  table of sweep is isotropic.

**What is missing:** one solved case with printed numbers, or permission to read either paper. A
line drive along the principal axes equals the isotropic one in stretched coordinates, which checks
the transform but is not a published case. `Anisotropic`, with its use in `sweep.trace` and
`sweep.fronts`, is planned to move unchanged to a separate preview package before 1.0.
