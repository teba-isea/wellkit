# Centered isotropic horizontal: partial longitudinal penetration, Case 1

`wellkit._kernels.pvt.horizontal_partial_pss.CenteredPartialHorizontalPSS` adds
a single variant: horizontal segment parallel to Y, centered in X, Y and Z,
length L<=b in a homogeneous isotropic sealed box. **Penetration means L/b along
Y**, not perforated height or vertical layer penetration.
Its endpoints are Y1=(b-L)/2 and Y2=(b+L)/2. It is not linked to #89 anisotropy.

## Status and scope

Babu and Odeh, *Productivity of a Horizontal Well*, SPE Reservoir Engineering
(1989), pp.417–421, [DOI 10.2118/18298-PA](https://doi.org/10.2118/18298-PA),
[visual copy](https://studylib.net/doc/28408081/productivity-od-a-horizontal-well-babu-1989).
Eqs. 2–9 on pp. 417–418 and Example 1/Table 2 on p. 419 were inspected.
Fig. 1 and the physical description define L between Y1/Y2, parallel to Y, with
L<=b. Therefore longitudinal penetration smaller than the box is expressed in the
original; it is not deduced from a generic horizontal-well name.

The chosen variant is **Case 1, Eqs. 5–9**, reduced to isotropy and center.
Its original condition becomes a>=0.75*b and b>=h. Additional Case 2 formulas
Eqs. 10–12 are not used. Representative pressure of Eq. 7 is evaluated at
Ymid=(Y1+Y2)/2=b/2; uniform pressure along the whole segment is not presumed.
In isotropy the anisotropic angular-average convention or equivalent radius of
#89 is not added.

## Formulas, branches and normalization

Let p=L/b and r=p/2. The original defines, with natural logarithms:

```
F(x) = -x*[0.145+ln(x)-0.137*x²]                for 0<x<=1
F(x) = (2-x)*[0.145+ln(2-x)-0.137*(2-x)²]      for 1<x<2
Pxyz = (b/L-1)*[ln(h/rw)-1.84]
Pxy' = 2*b²/(L*h)*{F(L/(2b)) + [F(1+p/2)-F(1-p/2)]/2}
sR = Pxyz + Pxy'
```

Symmetry of Eqs. 8–9 gives `F(1+r)=-F(1-r)`. Thus at this center,
`Pxy'=2*b²/(L*h)*[F(r)-F(1-r)]`. One F branch is not used for all arguments:
the reduction explicitly incorporates both original branches.

Full-length resistance D0 is obtained from public API #69, with the same box and
a reference well L=b:

```
D0 = ln(h/rw) + 6.28*(a/h)/12 - 1.838
D = D0 + sR
J = 2*pi*k*b/(mu*D)
```

The numerator keeps **b, not L**: length reduction is already in sR, as in Eq. 3
of the original. SI Darcy normalization is the same as #69; rounded coefficients
0.145,0.137,1.84,6.28,1.088 are kept. No implicit B factor is added: q and N are
reservoir volumes. When L=b exactly, sR=0 and D0 and J of #69 are returned exactly.

To avoid cancellation near L=b, d=1-p and q=(1-p)/p are computed with Fraction of
input floats, and evaluated:

```
F(r)-F(1-r) = d*[0.145+ln(0.5)-0.137*(3+d²)/4]
             + [(1+d)*log1p(d)-(1-d)*log1p(-d)]/2
Pxyz = q*[ln(h/rw)-1.84]
Pxy' = 2*(b/h)*(1+q)*[F(r)-F(1-r)]
```

Only L=b enters the exact full branch. A float length smaller than b is not snapped
to full penetration by tolerance. Property p may round in float; the difference
for skin keeps the rational ratio.

## Inputs

```python
from wellkit._kernels.pvt.horizontal_partial_pss import CenteredPartialHorizontalPSS

m = CenteredPartialHorizontalPSS(
    permeability_m2=1e-13, viscosity_pa_s=0.001,
    box_x_m=100, box_y_m=100, thickness_m=10,
    well_length_m=50, well_radius_m=0.01,
    context='babu_odeh_1989_case1_centered_isotropic_longitudinal_partial_pss_midpoint',
    permeability_unit='m2', length_unit='m', viscosity_unit='Pa*s',
)
assert abs(m.restricted_entry_skin-10.973986716627615) < 1e-13
states = m.forecast(
    [0,1000,2000], initial_pressure_pa=3e7, bottomhole_pressure_pa=1e7,
    storage_m3_per_pa=1e-5, pressure_unit='Pa', volume_unit='m3', time_unit='s',
)
assert states[0].cumulative_m3 == 0
assert abs(states[-1].cumulative_m3-1e-5*(3e7-states[-1].average_pressure_pa)) < 1e-12
```

Immutable dataclass. Context and labels must match the example exactly.
It does not convert md/ft/cP. Numbers are exact Python int/float of those types,
positive finite, without bool/subclasses, converted to float.
The complete reference geometry must pass all #69 checks: aspect a/h in [5,20],
b/h>=10, rw/h in [1e-6,1e-3] and representable positive full J. Added are
**0.5<=L/b<=1** and **a>=0.75*b**, checked with Fraction of the floats. Coupling
these constraints leaves a/h at least 7.5 if b/h=10. There is no automatic boundary
snapping.

They are conservative implementation limits, not universal empirical precision.
Centered geometry ensures the Eq. 4 distance to walls.
An L/b below 0.5 or Case 2 geometry is rejected; no approximation from another
branch is returned by presumed continuity.

Derived properties: `penetration_ratio`, `restricted_entry_skin`,
`full_penetration_resistance`, `total_resistance` and `productivity_m3_per_pa_s`.
They are not allowed as input arguments. J uses Fraction before rounding to avoid
overflow of cancellable intermediate products.

`forecast` composes without modifying [pss_material_balance](pvt-pss-material-balance.md):
absolute pressures Pa, time s, S in m³/Pa, q m³/s and N reservoir m³.
`bottomhole_pressure_pa` is representative pressure at the **segment midpoint** of
this approximation. It is not a longitudinal pressure distribution nor uniform
pressure imposed on the well. pi>=pwf>=0, S>0, supplied by the caller. The
concentrated/quasi-static closure conserves volume, but is not the transient PDE
solution of the original at constant rate nor does it compute entry into PSS.
It does not estimate storage, surface reserve or variable PVT from this geometry.

## Rejections

`PartialHorizontalPSSError(ValueError)` exposes `.code`. First it validates context,
then propagates full geometry #69 codes as this error type. Then it validates length,
penetration and Case 1. Own codes: `unsupported_context`, `invalid_well_length_m`,
`penetration_domain`, `case1_domain`, `skin_range`, `productivity_range`. It also
keeps `unsupported_units`, `invalid_<field>`, `aspect_domain`, `length_domain`,
`radius_domain` and `productivity_range` from #69. Forecast errors propagate as
`MaterialBalanceError`. Skin, length, units or storage are not changed to rescue a
failed call.

[JSON fixture](cases/pvt-horizontal-partial-pss.json): three SI cases **only
synthetic**, L/b=0.5,0.75,1. The Decimal85 oracle uses Eqs. 5–9 without the log1p
reduction, evaluates its three F arguments separately and computes the unsimplified
resistance of Eqs. 3–4. Tests repeat a synthetic grid of 15 geometries/lengths,
including boundary a=0.75b, and the float immediately below L=b.
They check exact reduction to #69, numerator b, length effect, scaling, conservation
and composition with public balance. Numerical tolerances: 3e-14 relative in
fixture J/skin, 5e-14 relative in nearly full skin, 1e-7 Pa, 1e-13 m³/s and
1e-12 m³. They do not represent field physical error.

Separate primary reference, without archiving rows in fixture/suite: the reader
may reproduce Eqs. 5–9 with full data of **Example 1, p.419**.
Reproduced skin components differ by less than 0.02 from rounded published figures
and total skin by less than 0.3 % of its published total.
That example is explicitly selected for having all inputs and both F branches.
Its location and anisotropy are outside the API: it validates general Case 1
coefficients and branches, **not** an anisotropic or eccentric capability of this
implementation. The independent synthetic oracle checks the implemented centered/
isotropic specialization. It is not promised that error versus the exact solution
is 0.3 %; it is a reproduction difference of rounded published arithmetic.

Table 2 alone does not provide b/h dimensions, radius, rate and all data needed to
reproduce its dimensional pressures. Those values are not invented nor is the table
used as a complete J oracle. Nor is the inconsistent typographic sign of ln(CH)
substitution in Example 1 adopted: general Eq. 4, already accepted in #69, keeps its
positive quadratic term. The preceding primary comparison is limited to skin.

Outside: vertical penetration, Case 2, L/b<0.5, #89 anisotropy, eccentricity,
uniform/infinite-conductivity pressure along the segment, damage or stimulation,
open boundaries, initial transient, multiphase and field.
#69/#89 remain intact. The item `Physical forecast for horizontal geometry in the
compared cases.` remains **partial**.

## Public status: experimental

`reservoir.HorizontalPartial` stays experimental: no published case inside its
accepted range was found. The closest one, Example 3 (after Economides et al.,
1996) on the PetroWiki page "Estimating horizontal well productivity" (read from an archived copy), has
a = aH = 4000 ft across the well, b = bH = 2000 ft along it (Lw/b = 0.75) and
h = 20 ft, so a/h = 200 (b/h is 100), and rw/h = 0.02, outside the bounds on a/h and rw/h. Those
bounds were chosen for this implementation, not taken from the method. Widening
them needs an independent solution and a measured error over the wider range.
