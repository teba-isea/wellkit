# Centered isotropic horizontal: full penetration and rectangular PSS closure

## Status and scope

Independent core for part of TODO.md line 91 at base
`cc41248866ee58edf7c2d27dc8c4a480c64e2b4c` or descendant:
`- [ ] Physical forecast for horizontal geometry in the compared cases.`
The item remains **partial**. Only a centered well, parallel to Y, crossing the
entire Y dimension of a homogeneous/isotropic sealed box is implemented, with
single-phase slightly compressible fluid and PSS closure. These are not Joshi
steady equations nor a transient diffusion solution with open boundaries.
It changes no other modules, inventory, dependencies or infrastructure.

Concrete gap to widen: partial penetration needs a restricted-entry skin contract
and oracles; anisotropy and eccentric location need other geometric factors/
representative pressures; variable PVT, schedules and field scenarios are also
missing. Figure coefficients are not estimated, nor is the scope of a complete
family attributed to this subcase.

## Sources and decisions

Primary reference: D.K. Babu and A.S. Odeh, *Productivity of a Horizontal Well*,
SPE Reservoir Engineering (1989), DOI
[10.2118/18298-PA](https://doi.org/10.2118/18298-PA),
[visible copy, equations 3–4 and Table 1](https://studylib.net/doc/28408081/productivity-od-a-horizontal-well-babu-1989).
The closed geometry uses a PSS approximation with factor CH and penetration
correction sR. For L=b, sR=0. Other corrections are not implemented.

In isotropy, with center X=a/2 and Z=h/2, equation 4 reduces to

`ln(CH) = 6.28*(a/h)/12 - 0.5*ln(a/h) - 1.088`.

With A=a*h, dimensionless resistance of equation 3 is

`D = ln(sqrt(a*h)/rw) + ln(CH) - 0.75`.

Numbers 6.28 and 1.088 are kept as rounded coefficients of the published
approximation: 6.28 is not replaced by 2*pi to appear more accurate.
Table 1 provides approximate and exact factor values; aspects 5,10,20 are
compared. Figures are not copied nor a graph inverted to obtain parameters.
This is the only subcase of the reference attributed to the module.

## SI normalization and independent composition

Reservoir volume is used. For a cylindrical line of length b, the local Darcy
integral over the cylindrical surface gives pressure scale `mu*q/(2*pi*k*b)`.
Geometric coefficient D multiplies that scale; by dimensionality and that
normalization,

`J = 2*pi*k*b / (mu*D)` in m3/(Pa*s).

No field-unit coefficient or implicit formation factor B is used. From the two
preceding formulas the aspect semilogarithm cancels and equivalently

`D = ln(h/rw) + 6.28*(a/h)/12 - 1.838`.

This own algebraic reduction is compared in Decimal with the unsimplified form.
Productivity is a spatial-resistance approximation; it is not presented as an
exact Darcy identity over the whole box nor is uniform flow in the formulation
replaced by different well conditions.

`CenteredHorizontalPSS.forecast` composes exclusively the public API of
[pss_material_balance](pvt-pss-material-balance.md), supplying J and declared S:

```
pbar(t)=pwf+(pi-pwf)*exp(-J*t/S)
q(t)=J*(pi-pwf)*exp(-J*t/S)
N(t)=S*(pi-pwf)*(1-exp(-J*t/S))
```

It is the same concentrated/quasi-static closure of balance #59: it conserves
volume versus mean pressure within constant assumptions. It is not a transient
PDE resolution nor does it certify uniform pressure distribution along the well
or a field result. t=0 is the origin of that forecast already situated in its
assumed regime; it does not compute an initial phase until reaching PSS.
S>0 in m3/Pa is effective storage of the declared closed volume and phase.
It is not obtained from k/geometry without porosity and compressibility.
Reservoir cumulative is not interpreted as surface volume or economic reserve.

## Inputs

```python
from wellkit._kernels.pvt.horizontal_pss import CenteredHorizontalPSS

model = CenteredHorizontalPSS(
    permeability_m2=1e-13, viscosity_pa_s=0.001,
    box_x_m=100, box_y_m=1000, thickness_m=10,
    well_length_m=1000, well_radius_m=0.01,
    context='babu_odeh_1989_centered_isotropic_full_penetration_pss',
    permeability_unit='m2', length_unit='m', viscosity_unit='Pa*s',
)
rows = model.forecast(
    [0, 100, 200], initial_pressure_pa=3e7, bottomhole_pressure_pa=1e7,
    storage_m3_per_pa=1e-5, pressure_unit='Pa', volume_unit='m3', time_unit='s',
)
assert model.productivity_m3_per_pa_s > 0
assert rows[0].cumulative_m3 == 0
assert rows[0].rate_m3_per_s > rows[-1].rate_m3_per_s
assert abs(rows[-1].cumulative_m3 - 1e-5*(3e7-rows[-1].average_pressure_pa)) < 1e-10
```

`CenteredHorizontalPSS` is an immutable dataclass validated on construction.
Parameters: k in m2, mu in Pa*s; a=box_x_m, b=box_y_m, h=thickness_m,
L=well_length_m and rw=well_radius_m in m. All are positive finite Python int/float,
without bool or subclasses, converted to float. Exactly L=b is required in float,
without approximating incomplete penetration as complete. The center X=a/2, Z=h/2 and
isotropy are part of the context, not free parameters silently ignored.

Domain chosen for this port: `5 <= a/h <= 20`, `b/h >= 10`,
`1e-6 <= rw/h <= 1e-3`. It is an explicit evaluation and acceptance restriction,
not a new universal limit of the reference. It ensures sufficient geometric
separation in the chosen subcase and keeps positive resistance. Ratios of supplied
floats are validated; an input is not snapped to the boundary.
No additional damage/stimulation skin is modeled in this API. There are no
parameters for anisotropy, partial length or position; other contexts are rejected.

Required exact context:
babu_odeh_1989_centered_isotropic_full_penetration_pss.
Required exact units: m2,m,Pa*s. It does not convert md,ft,cP nor decide whether
a label matches the number's real unit. The client converts and justifies data
before entry. Derived properties: log_shape_factor=ln(CH), total_resistance=D and
productivity_m3_per_pa_s=J. They are not allowed as input arguments.

`forecast(times_s, *, initial_pressure_pa, bottomhole_pressure_pa,
storage_m3_per_pa, pressure_unit, volume_unit, time_unit)` requires Pa,m3,s and
returns the PSSState tuple of #59. Mean and pwf pressures are absolute;
pi>=pwf>=0, S>0. Rate m3/s and cumulative m3 refer to a fixed reservoir-conditions
basis. Order, repeated/fractional times and empty input are kept; inputs are not
mutated. Zero gradient produces zero rate/cumulative. Rejections of time, S,
pressure, units or non-representable products propagate from the public balance.

## Arithmetic and rejections

The relative-radius logarithm is used directly; sqrt(a*h) is not formed in the
implementation, avoiding unnecessary area overflow. The final J product is
computed with Fraction of the floats and math 2*pi before rounding; it does not
overflow k*b first if mu cancels that size. Non-finite J or positive J rounding to
zero is rejected. Precision is float and the published geometric approximation
dominates many differences; a narrow numerical comparison with the formula is not
turned into a physical precision claim.

`HorizontalPSSError(ValueError)` exposes .code. Order: context, labels, numbers
in order k/mu/a/b/h/L/rw, penetration, aspect, length, radius and J.

| Code | Condition |
| --- | --- |
| unsupported_context | Other regime/geometry/context |
| unsupported_units | Labels other than m2/m/Pa*s |
| invalid_permeability_m2, invalid_viscosity_pa_s | Non-positive/non-finite k or mu or invalid type |
| invalid_box_x_m, invalid_box_y_m, invalid_thickness_m | Invalid dimension |
| invalid_well_length_m, invalid_well_radius_m | Invalid length or radius |
| unsupported_penetration | L different from b |
| aspect_domain | a/h outside [5,20] |
| length_domain | b/h less than 10 |
| radius_domain | rw/h outside [1e-6,1e-3] |
| productivity_range | J outside positive finite float |

MaterialBalanceError of #59 propagates from forecast. Coefficients, S, radius,
units or context are not changed to recover a failed call.

## Synthetic cases and acceptance

[cases/pvt-horizontal-pss.json](cases/pvt-horizontal-pss.json) contains one new
synthetic SI case and three rows of public Table 1, with explicit provenance.
The approximate formula reproduces the published ln(CH) column with absolute
tolerance 3e-4 (rounded tabulated values). Using the exact column to build another
productivity, relative J difference is less than 5e-4 for the three tested aspects
and dimensions. It is a result for those three cases, not a universal bound over
all geometry nor a partial-penetration test.

For the SI case, 80-digit Decimal, ln, reference math pi and unsimplified form of
D are used, without calling the tested method. J, resistance and forecast are
checked: at times S*ln(2)/J and double, drawdown and rate reduce to half/quarter;
for S=1e-5 and pi-pwf=2e7 cumulatives are 100 and 150 m3.
Both algebraic forms are also compared at 70 digits. Numerical tolerances:
1e-14 for factors, 1e-14 relative in synthetic J, 1e-7 Pa, 1e-13 m3/s and
1e-12 m3. Public composition with #59, conservation, zero, scaling of k/mu and full
length, spatial dilation, immutability/non-mutation, domain boundaries, rejections
and representable extreme products are verified.

The PR records exact SHA, wheel SHA256, suite and example with API installed in a
clean venv using Python -I outside the checkout. Partial, off-center, anisotropic,
variable-fluid, field or other versions/platforms are not verified.
No new dependencies, vendor code/data or changes to other modules.

## Public status: experimental

`reservoir.HorizontalIsotropic` stays experimental. The Table 1 numbers above
are a transcription in this project, and no open citable copy of the paper or
independent reprint of the table was found. The bounds on a/h, b/h and rw/h were
chosen for this implementation; the wall condition of Eq. 4 is a lower bound and
sets no upper limit on a/h.
