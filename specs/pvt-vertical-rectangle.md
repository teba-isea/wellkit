# Centered vertical in sealed rectangle: shape factor and PSS closure

## Status and scope

`reservoir.productivity` is stable in Python and JSON for `VerticalRectangle`
with constant permeability and viscosity. The result gives reservoir volume
per unit pressure and time. The stable scope covers the centered small-radius
line source in the sealed, homogeneous single-phase PSS model below.

Base `1e7126bc6be02ee2530120d74a40c12117b1c10f`. Extends the vertical case of
TODO.md L89, `Physical forecast for vertical geometry in the compared cases.`
It covers the **centered sealed rectangle** within the line-source, small-well,
1≤side ratio≤4, fully penetrating, homogeneous/isotropic single-phase, constant
thickness and properties domain. The declared case is covered; the general vertical
item remains partial for other domains/transients or recovered constraints without
an independent contract. It does not change TODO or #63.

Geometry and shape factor are taken from the scientific publication cited below,
with independent derivation and oracles. X and Y represent total rectangle
dimensions and the well is at its center. Equivalence with another evaluator is not
presumed. The finite circular annulus of #63 is not turned into a rectangle by
changing its radius; its implementation remains intact.

## Sources and decisions

[Gao, Hu, Duan and Ai (2019), Energies 12(1),176](https://doi.org/10.3390/en12010176),
Appendix A, equations A9–A12, publishes CA through a rectangle influence function
and places the well at the center when evaluating it. Table A1 gives, among others,
rounded values CA=30.88,21.84,5.38 for long/short side=1,2,4 (its ky is 1/rho).
The article attributes that function to Valkó et al. (2000); reading the complete
text of that original is not claimed. Only that point geometry is used here: not
its fracture optimizations.

The centered specialization is derived below, without interpolating or extrapolating
that table. The HTML source is readable; reading Dietz 1965's complete original
table is not attributed from its abstract. Constants of three published cases are a
rounding comparison, not CA calibration to vendor results.

The convention is fixed through

`F = (pbar-p_wall)/(q*mu/(2*pi*k*h))`
`  = 0.5*ln[4*A/(exp(gamma_E)*CA*rw²)]`,

with gamma_E=0.57721566490153286... (Euler–Mascheroni), **not**
exp(gamma_E)=1.781... as an additional exponent. Skin s is added to F:
p_wall−pwf=(q*mu/(2*pi*k*h))*s.
Flow q uses reservoir volume; there is no hidden surface B factor.

## Centered derivation and evaluation without extrapolating CA

Let a=short side, b=long side, rho=b/a. In coordinates normalized by a, the well
is at (1/2,rho/2). The polynomial part of the influence function at center is
pi*rho/6. Only even modes contribute in the trigonometric part, with factor
coth(n*pi*rho). Splitting coth(x)=1+2/(exp(2x)−1) and using
Σ cos(n*theta)/n=−ln(2*sin(theta/2)), the point-source limit gives

`ln(CA) = ln(16*pi²*rho) - gamma_E - pi*rho/3`
`         - 4*sum(n>=1) 1/[n*(exp(2*pi*rho*n)-1)]`.

This series computes CA for each rho in the domain; it does not look up two table
rows to interpolate them, nor admit ratios outside [1,4]. The implementation uses
q=exp(−2*pi*rho) and 16 terms q^n/[n*(1−q^n)], avoiding large exponentials.
The tail in ln(CA) is less than `4*q^17/[17*(1-q)^2]`, below 2e−47 for rho≥1.
The dominant numerical error is float, not that truncation. A user-entered CA is
not offered.

## Geometry, radius and average

Inputs side_x_m and side_y_m are **complete sides**, not semiaxes or well-boundary
distances. The well is exactly at center; there are no ignored offset parameters.
Swapping x/y is allowed without changing the result.

A=side_x*side_y is the **complete** rectangle area in the line-source model.
pi*rw² is not subtracted: CA uses a zero-area source and rw is the well's
logarithmic cut radius. An exact finite solution for a circular cavity of arbitrary
radius is not claimed, unlike the explicit annulus of #63.
rw/min(sides)≤1e−3 is required; it is a conservative small-well limit of this
contract, not a universal published finite-radius error bound.

Pressure pbar is the area average over the whole rectangle (equivalent to volume
average with constant h and uniform properties). equal_area_radius_m=sqrt(A/pi)
is only an area descriptor: it does **not** replace the rectangle by a circular
boundary nor determine F with ln(re/rw)−3/4. Rectangles of equal area and different
proportion keep different CA, resistance and productivity.

## PSS versus steady and time composition

The geometry satisfies **no-flow** outer boundary, not constant external pressure.
For the PSS profile of uniform drawdown and constant extraction, write
p(x)=pbar−[q*mu/(2*pi*k*h)]*G(x), with mean(G)=0. Then

`-laplacian(G)=2*pi*(well_delta-1/A)`, `normal_derivative(G)=0` at the boundary.

The regular part at center defines the logarithmic radius and F above. It is not a
steady solution with boundary feed. PSS arrival time is not determined here nor is
a diffusion transient evaluated.

Resulting SI productivity is

`J=q/(pbar-pwf)=2*pi*k*h/[mu*(F+skin)]`.

Its `forecast` directly composes public API #59 with this J and storage S
**supplied** in m3/Pa. It does not deduce S from geometry/k/h nor mix inventory area
with resistance. The client's S must be coherent with the phase and deposit area A
being modeled. Pressure in absolute Pa, time in s, q in m3/s and cumulative in
reservoir m3, never implicit stock-tank.

Constant-pwf evolution uses the tank closure of #59:
N=S*(pi−pbar), q=J*(pbar−pwf), pbar=pwf+(pi−pwf)*exp(−Jt/S). Keeping spatial PSS
resistance when q varies is a concentrated/quasi-static approximation; **it does
not** claim the complete profile is an exact transient PDE solution for that pwf.
There is no aquifer, injection, other phases, anisotropy, partial penetration,
variable PVT, fracture, inclined geometry or non-Darcy correction.

## Inputs

```python
from wellkit._kernels.pvt.vertical_rectangle_pss import CenteredRectanglePSS
m = CenteredRectanglePSS(permeability_m2=1e-12, thickness_m=10,
    viscosity_pa_s=0.001, well_radius_m=0.1, side_x_m=1000, side_y_m=2000,
    skin=1, context="closed_rectangle_centered_line_source_single_phase_pss",
    permeability_unit="m2", length_unit="m", viscosity_unit="Pa*s")
rows = m.forecast([0,500,1000], initial_pressure_pa=3e7,
    bottomhole_pressure_pa=1e7, storage_m3_per_pa=1e-5,
    pressure_unit="Pa", volume_unit="m3", time_unit="s")
```

Immutable dataclass, non-suppliable derived values: area_m2, aspect_ratio,
equal_area_radius_m, dietz_shape_factor, geometric_resistance=F,
total_resistance=F+skin and productivity_m3_per_pa_s. It does not alter #63 or
inherit a circular approximation. Context/labels must match the example exactly.

Exact Python int/float parameters, without bool/subclasses, finite and converted
to float. k/h/mu/rw/sides must be positive. Finite skin may be negative as a
declared effective jump, but F+skin must be strictly positive/finite.
There is no epsilon clipping a small total: such a case is sensitive to parameters
and must be justified externally, without identification or plausibility claim.

Area and J are formed rationally from the floats to avoid intermediate products
that overflow. Both must be finite positive values representable as float, without
underflow to zero. F is computed with separated logarithms of sides/rw, without
forming A/rw². Outputs remain float, not exact physical arithmetic.
forecast keeps contract #59 (order, repeats, empty list, units and errors) without
retry, clipping or changes to S/pwf.

RectanglePSSError(ValueError) exposes `.code` with stable text:
unsupported_context, unsupported_units, invalid_permeability_m2,
invalid_thickness_m, invalid_viscosity_pa_s, invalid_well_radius_m,
invalid_side_x_m, invalid_side_y_m, invalid_skin, unsupported_aspect_ratio,
well_not_small, skin_domain, area_range, productivity_range.
MaterialBalanceError of #59 propagates from forecast. There is no partial output.

## Independent Neumann oracle and tabulated references

[cases/pvt-vertical-rectangle.json](cases/pvt-vertical-rectangle.json) contains
synthetic SI geometry and mpmath 50-digit quadrature results, without using the
implemented CA series. Oracle construction starts from the Neumann heat kernel at
the center of a rectangle of sides 1,rho:

`K_L(t)=1/L * [1+2*sum(n>=1) exp(-4*pi²*n²*t/L²)]`.

To separate the logarithmic singularity, define

`Creg=ln(2)-gamma_E + 2*pi*integral_0^inf`
` [K_1(t)*K_rho(t) -1/rho -exp(-t)/(4*pi*t)] dt`.

The 1/rho term removes the constant mode and fixes mean(G)=0; the free term
regularizes the singularity. For small t it uses the equivalent image form, not
the implementation's coth series. CA=4*rho*exp(−gamma_E−2*Creg).
With physical sides a,rho*a, F=−ln(rw/a)+Creg. It is an independent numerical
solution of the same spatial PSS equation, not a table fit.

The test also repeats quadrature with standard library in log(t), composite Simpson
of 8192 subintervals, domain t=[exp(−20),40], lower asymptotic contribution and
images/eigenvalues. It compares CA with tolerance 2e−8. The high-precision fixture
is compared at 4e−13 in CA, 2e−14 in F and 3e−14 relative in J.
mpmath was used only to generate references; it is not a package/test dependency.

At rho=1,1.5,2,4, numerical CA values are approximately 30.88110623049673,
27.63764446212054,21.83623962612638,5.378109860083861. The three Table A1 cases
are compared with absolute tolerance 0.005, consistent with two-decimal rounding,
without forcing identity with older tables of different precision.
Orientation, scale, equal area with different resistance, skin, limits, extreme
representability and conservation with public #59 forecast are tested. With
S=1e−5 and pi−pwf=2e7, t=S*ln(2)/J gives N=100 m3 and pbar=2e7 Pa.

Table 1.4 in Ahmed and McKinney, *Advanced Reservoir Engineering*, page 1/34
(PDF page 34), reprints Earlougher (1977). The centered rectangle shape
factors at aspect ratios 1:1, 2:1 and 4:1 are 30.8828, 21.8369 and 5.3790.
The implementation differs from these three values by at most 0.017% relative.
The published values validate the geometric shape factor.
[Ahmed and McKinney, Table 1.4](https://booksite.elsevier.com/samplechapters/9780750677332/9780750677332.PDF#page=34)

For a separate hand-worked productivity check, take a 1000 m square, a
0.1 m well radius, permeability of 1e−12 m², thickness of 10 m, viscosity of
0.001 Pa·s and skin of 1. Using the published square shape factor in the
resistance equation gives F ≈ 7.899780 and total resistance ≈ 8.899780.
Then J = 2πkh/(μ(F+s)) ≈ 7.05993327e−9 m³/(Pa·s). The check allows 0.001%
relative error to account for the difference in the shape factor. The
productivity remains conditional on the prescribed fluid and rock properties,
geometry and skin. The shape-factor check supplies no field uncertainty interval.

## Skin limit

The resistance F(rw)+s of a negative skin is not that of a wider well of radius
`r_eff = rw*exp(-s)`. A negative skin is accepted only while r_eff is at most 0.1
of the equal-area radius sqrt(A/pi); a lower skin is rejected with `skin_domain`,
whose `limit` is the lowest skin accepted. This is a limit chosen by Wellkit.

`evaluation/evaluate_well_geometries.py` solves the rectangle around a circular
well of radius r_eff with finite differences and no library formula. At the
limit:

| Long/short side | J / J of the wider well | Tank decline / true late decline |
| --- | --- | --- |
| 1 | 1.0268 | 1.0724 |
| 2 | 1.0261 | 1.1034 |
| 4 | 1.0243 | 1.1754 |

The decline ratio is the constant-J tank over the numerical late decline at
constant bottomhole pressure.

## Delivery and pending limits

The small centered rectangle in the declared domain is resolved without extrapolating
CA. Outside rho∈[1,4] or small-well condition it is rejected, not copied from the
nearest table row. Other recovered vertical/transient/assisted cases, off-center
position, anisotropy and finite well are not certified by this PR; therefore closure
of the complete vertical item or legacy equivalence is not claimed.

The PR records exact SHA, wheel hash and full suite separately in source and
against a wheel installed without dependencies in a new venv. Python -I runs
outside the checkout with portable copies of tests/specs; it checks import from
site-packages without source on sys.path. Vendor, other Python versions or
operating systems were not verified. No merge or CI retries.
