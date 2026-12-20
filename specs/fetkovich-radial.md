# Verified transient radial public contract

## Status and scope

`wellkit.reservoir` provides access to instantaneous rate
for **0.01 <= t_D <= 1e6**, keeping the two previous APIs unchanged.
Selection at t_D=1 is exclusively numerical: both bands solve the same
problem of imposed bottomhole pressure, finite well radius and infinite outer
boundary. It does not classify a physical regime nor detect when a field
satisfies its assumptions.

## Inputs

```python
from wellkit.reservoir import RadialScales, radial_rate, radial_surface_rate

assert abs(radial_rate(.01).q_d - 6.12891178495204) < 1e-8
assert abs(radial_rate(1).q_d - .98377094169422) < 1e-8
scales = RadialScales(
    permeability_m2=1e-13, thickness_m=10, viscosity_pa_s=.001,
    porosity=.2, total_compressibility_per_pa=1e-9, well_radius_m=.1,
    initial_pressure_pa=2e7, flowing_pressure_pa=1e7,
    formation_volume_factor=1.2,
)
state = radial_surface_rate(.25*scales.time_scale_s, scales=scales)
```

- `radial_rate(t_d, *, relative_tolerance=1e-8, max_evaluations=20000)` returns
  the previous public `RadialRate`, without altering fields or units.
- `physical_rate(scales, elapsed_s, *, relative_tolerance=1e-8,
  max_evaluations=20000)` returns the previous `PhysicalRate`. It requires a
  validated `RadialScales` and positive time in seconds, converted to the same
  dimensionless domain. It does not extrapolate or clip times to the admitted
  edge.

For t_D<1 it delegates to `early_radial_rate`; for t_D>=1 to `radial_rate` of
the previous interface. At equality the latter is chosen deterministically.
The value is neither blended nor adjusted to force continuity. Numerical controls
are passed unchanged. It preserves **quadrature-only** error estimation, global
budget, failures without partial result and exact finite int/float types (without
bool or subclasses).

Tolerance 1e-10–1e-4, integer budget 64–100000. `TransientError.code` preserves
invalid_number, outside_time_domain, invalid_tolerance, invalid_budget,
quadrature_not_converged, bessel_not_converged, positive_required, numeric_range;
invalid_scales identifies an incompatible physical object. Missing or unrecognized
arguments raise TypeError. Previous API domains are not widened.

## Preserved model and units

The definition is that of normalized radial gradient at r_D=1, for homogeneous
slightly compressible liquid with constant k, mu, c_t and B:

```
qbar_D(s) = K1(sqrt(s))/(sqrt(s)*K0(sqrt(s)))
t_D = k*t/(phi*mu*c_t*r_w²)
q_surface_m3_s = 2*pi*k*h*(p_i-p_wf)/(mu*B) * q_D
```

Exactly the SI scales and requirements of absolute pressure, physical assumptions
and linearized drawdown of the previous interface are reused. PVT, radii or
pressures are not inferred. Changing evaluator does not change this radial
normalization.

Derivations, primary public sources (SPE4629, Van Everdingen–Hurst and DLMF),
Laplace inversion oracles, Bessel/tail controls and precision limits are
documented in the specs of
[the early band](fetkovich-early-radial.md) and
[the band from t_D=1](fetkovich-transient.md). This composition introduces no new
physical approximations or new integration core.

## Synthetic cases and acceptance

Tests use the independent synthetic oracles already incorporated by both bands.
The unified interface is compared with the early-band Laplace inversion anchors
and all points of the other band, including both global endpoints. Rate acceptance
tolerance 1e-8 relative.

The splice is verified at float neighbors of 1 and at 1±h, h=1e-3,1e-4,1e-5:
it is compared against both evaluators, decreasing difference and lateral slope
consistency are verified. At float neighbors, with tol=1e-10, absolute difference
less than 1e-10 is required. It is numerical evidence, not a uniform rigorous bound
nor proof of physical precision in a reservoir.

There is no new mean API. The only available mean remains
`fetkovich_transient.interval_mean`, **1<=start<stop<=1e6**. Volume conservation
on [1,10] is tested: mean by duration against partition [1,2]+[2,10], and against
Simpson of 256 subintervals applied to the unified instantaneous rate. Integral
comparison allows relative error 1e-8. In SI, multiplying that integral by
`time_scale_s*surface_rate_scale_m3_s` produces surface m3.
This control does not turn the test quadrature into a cumulative API.

Early means or means crossing 1 from below are rejected, because their lower
endpoint falls outside the previous contract. Band means are not silently summed
nor integration started from zero. Physical scaling of both bands is checked
against original APIs and SI expressions, varying k, drawdown, B and r_w at fixed
t_D. Extreme times and errors propagated by both branches are also tested.

Distribution validation installs wheel --no-deps in a clean venv and runs the
suite with Python -I and tests/fixtures copied outside the checkout. The PR records
exact head, digest and results. No test or runtime dependencies are added.

## Contract sufficiency and exclusions

**It is sufficient for the bounded transient Fetkovich instantaneous-rate
contract, finite well/infinite exterior, at t_D=0.01..1e6**: there is continuous
public access to the two verified bands and common physical scaling. This
conclusion is not equivalent to covering all positive times or all geometries of
a broader item. The catalog must explicitly keep that domain and those assumptions.

0<t_D<0.01, rate at zero (singular), initial cumulative, means outside the
previous domain, finite outer radius, well skin/storage, multiphase/variable PVT,
pressure superposition, regime fitting/selection, transition to late decline and
Wd influx are excluded. Coverage is not attributed to other implementations.
TODO and index are not modified.
