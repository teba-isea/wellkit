# Centered horizontal, full penetration and X/Z anisotropy

## Status and scope

Independent extension of [#69](pvt-horizontal-pss.md), without modifying it:
`CenteredAnisotropicHorizontalPSS` in
`wellkit._kernels.pvt.horizontal_anisotropic_pss`. It adds only diagonal X/Z
anisotropy to the centered geometry parallel to Y, L=b, homogeneous sealed box and
single-phase slightly compressible PSS closure. It adds no partial penetration or
eccentric position. The item `Physical forecast for horizontal geometry in the
compared cases.` remains **partial**.

## Sources and decisions

D.K. Babu and A.S. Odeh, *Productivity of a Horizontal Well*, SPE Reservoir
Engineering (1989), pp.417–421, [DOI 10.2118/18298-PA](https://doi.org/10.2118/18298-PA),
[visual copy of original and discussions](https://studylib.net/doc/28408081/productivity-od-a-horizontal-well-babu-1989).
Pages 417–418 (PDF 1–2) were visually inspected: equations 2–4, Fig. 1 geometry,
Eq. 4 restrictions and Table 1. Nomenclature p. 421 defines A=a*h. For L=b, sR=0.
Y permeability does not intervene in this subcase of uniform flow along all Y;
ky is neither supplied nor inferred.

The authors' own reply to Brigham, *Authors' Reply to Discussion of Productivity
of a Horizontal Well*, SPE 20403, May 1990, p. 256 (PDF 11 of the same copy), was
also verified. There they state the convention used: physical radius rw and
representative pressure equal to the arithmetic mean of maximum and minimum around
the perimeter. **That Babu–Odeh convention** is adopted. rw is not replaced by an
ellipse capacity radius nor is uniform/isopotential well pressure claimed.
Discussions show they are distinct boundary conditions, not interchangeable
corrections of the same API.

The uniform-flow spatial formula is used as quasi-static PSS resistance. Composing
it with concentrated balance does not turn the forecast into the original transient
PDE solution at constant rate, nor validate real well conditions.

## Rules

For x0=a/2 and z0=h/2, define R=kx/kz and u=(a/h)*sqrt(kz/kx). Eq. 4 becomes:

```
ln(CH) = 6.28*u/12 - 0.5*ln(u) - 1.088
D = ln(sqrt(a*h)/rw) + ln(CH) - 0.75
  = ln(h/rw) + 0.25*ln(R) + 6.28*u/12 - 1.838
J = 2*pi*sqrt(kx*kz)*b/(mu*D)
```

Published coefficients 6.28 and 1.088 are kept; 6.28 is not changed to 2*pi.
The SI Darcy scale is obtained from the diagonal unit-determinant transformation:
x'=x/R**0.25 and z'=z*R**0.25, whose transverse operator is sqrt(kx*kz) through the
scaled Laplacian. The flow integral per unit length gives scale
2*pi*sqrt(kx*kz)*b/mu. This is the same SI normalization as #69 and the dependence
on sqrt(kx*kz)*b of Eq. 3; it uses no rounded field-unit coefficient nor implicit B.
q and N are reservoir volumes.

The implementation evaluates h'=h*R**0.25 and
`D=-ln(rw/h')+6.28*u/12-1.838`. That reduction is algebraic; it changes neither
physical radius nor promises an equivalent isopotential solution. Setting R=1
exactly recovers resistance, J and forecast of #69.

## Inputs

```python
from wellkit._kernels.pvt.horizontal_anisotropic_pss import CenteredAnisotropicHorizontalPSS

model = CenteredAnisotropicHorizontalPSS(
    permeability_x_m2=4e-13, permeability_z_m2=1e-13,
    viscosity_pa_s=0.001, box_x_m=200, box_y_m=1000,
    thickness_m=10, well_length_m=1000, well_radius_m=0.01,
    context='babu_odeh_1989_centered_anisotropic_full_penetration_pss_mean_extrema',
    permeability_unit='m2', length_unit='m', viscosity_unit='Pa*s',
)
assert abs(model.productivity_m3_per_pa_s/1.1799783293874435e-7-1) < 1e-14
states = model.forecast(
    [0,100,200], initial_pressure_pa=3e7, bottomhole_pressure_pa=1e7,
    storage_m3_per_pa=1e-5, pressure_unit='Pa', volume_unit='m3', time_unit='s',
)
assert states[0].cumulative_m3 == 0
assert abs(states[-1].cumulative_m3 - 1e-5*(3e7-states[-1].average_pressure_pa)) < 1e-12
```

Immutable dataclass. All numbers must be exact Python int/float of those types,
positive finite, without bool/subclasses; converted to float.
Exact labels `m2`, `m`, `Pa*s` and the shown context are required, including the
representative-pressure convention. It converts no units.
Center and Y direction are part of the contract, without ignored coordinates.
L=b is required exactly in float, without approximating partial penetration.

Conservative envelope chosen for this implementation:

- `1 <= kx/kz <= 100`, checked with Fraction of input floats.
- `5 <= u <= 20`, evaluated with supplied float ratios.
- `b/h' >= 10` and `1e-6 <= rw/h' <= 1e-3`.

They are not universal experimental limits of the article. Original Eq. 4
restrictions, a>=0.75*h*sqrt(R) and min(x0,a-x0)>=0.75*h*sqrt(R), are satisfied
at this center because u>=5. The envelope excludes kz>kx, rotated tensor or
off-axis permeabilities. Scaled-length evaluation keeps the computed float h',
without snapping inputs to the boundary.

Derived properties: `anisotropy_ratio`, `scaled_aspect`,
`effective_permeability_m2`, `log_shape_factor`, `total_resistance` and
`productivity_m3_per_pa_s`. They are not input parameters. sqrt(kx) times sqrt(kz)
is computed to avoid intermediate kx*kz product; J uses Fraction of the floats
(including math 2*pi) before final rounding. Non-representable finite positive J is
rejected.

`forecast` has the same arguments and returns the same `PSSState` of
[pss_material_balance](pvt-pss-material-balance.md). `bottomhole_pressure_pa`
is **the perimeter representative pressure defined above**, not any local pressure.
pi and pwf absolute, pi>=pwf>=0; S>0 in m³/Pa explicitly supplied. Pressures Pa,
times s, q m³/s, N reservoir m³.
Storage is not derived from geometry without other data nor is time to enter PSS
computed.

## Rejections

`AnisotropicHorizontalPSSError(ValueError)` exposes `.code`: context, units,
numbers in order kx/kz/mu/a/b/h/L/rw, penetration, R, u, length, radius and J range.
Codes `unsupported_context`, `unsupported_units`, `invalid_<field_name>`,
`unsupported_penetration`, `anisotropy_domain`, `aspect_domain`,
`length_domain`, `radius_domain`, `productivity_range`. Forecast
errors propagate as `MaterialBalanceError` of the public balance API. Units,
radii, skin or storage are not changed to rescue a rejected call.

## Synthetic cases and acceptance

[JSON fixture](cases/pvt-horizontal-anisotropic-pss.json): three **only synthetic**
SI cases, R=1,4,100. It contains no table rows or primary numerical examples. An
independent Decimal80 generator evaluates Eqs. 3+4 without simplifying
`ln(sqrt(a*h)/rw)` and uses sqrt(kx*kz), high-precision pi and exponential for the
forecast. Tests reproduce that form on a grid of 12 states, check isotropy against
intact #69 API, scaled algebraic reduction, composition with public balance,
conservation, half-life, k/b scaling, immutability, labels, penetration and
representable extreme values. Numerical tolerances: 3e-14 relative in synthetic
J/factors, 1e-7 Pa, 1e-13 m³/s and 1e-12 m³. They are not attributed to physical
precision.

Separate primary reference: the reader may compare ln(CH) with the Eq. 4 column of
Table 1, p. 418, for scaled aspects u=5,10,20, using the preceding formula; maximum
absolute rounding difference is <3e-4. Those rows are not archived in new fixtures
or tests. The table verifies the aspect factor, not pressure or productivity
precision for arbitrary anisotropy. Pressure/radius convention is compared
separately with the primary reply p. 256. Field error is not inferred from these
tests.

Outside: partial penetration (requires sR, its branches and another longitudinal
representative pressure), eccentric well, non-diagonal tensor, uniform perimeter
pressure, Brigham equivalent radius, damage/stimulation, open boundaries, initial
transient phase, variable PVT, multiphase and field applications. sR is not
implemented from a shared name nor is #69 modified. The broad horizontal-geometry
item is not closed.

## Public status: experimental

`reservoir.HorizontalAnisotropic` stays experimental, for the same reason as the
[isotropic well](pvt-horizontal-pss.md#public-status-experimental): no citable
published case has been checked.
