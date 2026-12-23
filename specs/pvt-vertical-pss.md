# Centered vertical well: finite radial PSS productivity and closed balance

## Status and scope

New standard-library implementation for a subset of TODO.md line 89 at base
`3142a6e6ee82a8bf539d99a2cd49bbc26c5f6651`:
`- [ ] Physical forecast for vertical geometry in the compared cases.`
The item remains **partial**: only a centered fully penetrating vertical well,
homogeneous/isotropic single-phase medium, constant thickness, closed drainage disk,
constant PSS productivity and constant bottomhole pressure. There are no vendor data
or code and no external parity claimed. TODO and existing modules are not changed.

The useful flow geometry is the annulus rw <= r <= re, excluding the well. It is
not a fracture, horizontal well, assisted rectangular geometry, transient regime,
non-Darcy flow, real gas, variable PVT or field calibration. PSS arrival time is
not predicted. k, h, mu, radii, skin or storage are not inferred from history.
Concrete gap: other vertical scenarios require geometry, property/time evolution
and boundary contracts and oracles before extending or closing the item. They are
not simulated by similarity of name with this radial closure.

## Independent Darcy and mean-pressure derivation

At equal thickness and storage per area, a PSS profile with uniform pressure
descent distributes extracted rate q according to the area outside each radius:

```
D = re²-rw²
q_in(r) = q*(re²-r²)/D
q_in(rw)=q; q_in(re)=0
```

The outer condition is therefore **no flow**, not constant external pressure.
Radial Darcy law for positive extraction is
`dp/dr = mu*q_in(r)/(2*pi*k*h*r)`. Integrating from wall rw to r gives

`p(r)-p_wall = C*[re²*ln(r/rw)-(r²-rw²)/2]/D`,
with `C=mu*q/(2*pi*k*h)`.

The entry pressure to the balance is the area average (equivalent to volume average
with constant h) over **the annulus**:

`pbar = (2/D) * integral_rw^re p(r)*r dr`.

To check the average without assuming the usual correction:

```
integral_rw^re r*ln(r/rw) dr = re²*ln(re/rw)/2 - D/4
integral_rw^re r*(r²-rw²) dr = D²/4
F = (pbar-p_wall)/C
  = re^4*ln(re/rw)/D² - re²/(2*D) - 1/4
  = [ln(re/rw)-3/4+a-a²/4]/(1-a)², a=(rw/re)²
```

Skin s is defined as the additional local jump `p_wall-pwf = C*s`, dimensionless.
A negative skin is a supplied effective stimulation jump, without inferring its
physical mechanism. F+s>0 is required. Resulting productivity is

`J = q/(pbar-pwf) = 2*pi*k*h / [mu*(F+s)]`.

This finite formula is exact **within the PSS uniform-descent profile and the
declared average**, not an exact transient solution at constant pwf.
When rw/re tends to zero, a→0 and F approaches `ln(re/rw)-3/4`; that approximation
is not substituted for the finite expression. For a narrow annulus,
F ~ ln(re/rw)/3. Thus no negative resistance is obtained by using -3/4 outside its
small-well limit.

## Forecast composition and physical approximation

`VerticalPSS.forecast` passes this J and declared storage S to the public API of
[pss_material_balance](pvt-pss-material-balance.md), without duplicating its
equations, validations or evaluation:

```
N = S*(pi-pbar), dN/dt=q, q=J*(pbar-pwf)
pbar(t)=pwf+(pi-pwf)*exp(-J*t/S)
q(t)=J*(pi-pwf)*exp(-J*t/S)
N(t)=S*(pi-pwf)*(1-exp(-J*t/S))
```

Applying spatial PSS resistance to a varying rate is a **concentrated/quasi-static
model closure**: full evolution of the spatial diffusion profile is not conserved
here. Every reservoir point is not promised to satisfy the exact transient PDE
simultaneously at constant pwf. Mean pressure, rate and cumulative do satisfy the
closed balance of core #59 within its constant assumptions and numeric precision.
There is no aquifer, injection or external source completing a missing volume.

S is supplied in m3/Pa and must be strictly positive. The client may resolve
S=Vref*ceff on a basis consistent with the annulus and phase, but the module does
not obtain porosity, compressibility or formation volume. k/h/radii are not enough
to infer S. Both rate and cumulative are **volumes at reservoir conditions**,
without hidden surface conversion or assumed B factor.

## Inputs

```python
from wellkit._kernels.pvt.vertical_pss import VerticalPSS

model = VerticalPSS(
    permeability_m2=1e-12, thickness_m=10, viscosity_pa_s=0.001,
    well_radius_m=1, drainage_radius_m=10, skin=1,
    context='closed_disk_centered_single_phase_pss',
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

`VerticalPSS(...)` is immutable and validates on construction. k in m2, h/rw/re in m,
mu in Pa*s: all strictly positive finite Python int/float, without bool or
subclasses, converted to float; re>rw. Skin is finite int/float with F+skin>0.
Negative sign is allowed, no implicit physical maximum imposed. A nearly null total
is sensitive to parameter error; the client must justify it.
Numeric positivity does not certify physical plausibility or identification.

Context must be exactly closed_disk_centered_single_phase_pss. Required labels:
m2, m, Pa*s; md, ft and cP are rejected, without automatic conversion.
The client supplies numbers already converted to SI. Labels do not detect a
mislabeled magnitude. Case/space is not normalized nor a CRS assumed.

Derived properties: geometric_resistance=F, total_resistance=F+skin,
productivity_m3_per_pa_s=J. They cannot be passed manually in the constructor.
`forecast(times_s, *, initial_pressure_pa, bottomhole_pressure_pa,
storage_m3_per_pa, pressure_unit, volume_unit, time_unit)` requires Pa,m3,s and
returns the same tuple of public PSSState as #59. It keeps order, repeats,
fractional times and empty input; does not mutate inputs. It inherits zero gradient,
singular-storage rejection, pressure/time domains and representability limits of
J*(pi-pwf) and S*(pi-pwf). It adds no historical cumulative or dates.

## Numerical stability

re²/rw² or re/rw are not formed where they could overflow. For close radii,
L=log1p((re-rw)/rw) is used; for non-finite ratio, L=log(re)-log(rw).
Let z=1-exp(-2L), evaluated through -expm1(-2L). Then

`F = [L-z/2-z²/4]/z²`.

When z<=1/2, cancellation is avoided with the convergent series derived from
`L=-log(1-z)/2`:

`F = sum(n=1..∞) z^n/[2*(n+2)]`.

80 terms are summed with fsum; for z<=1/2 the tail is less than
`(1/2)^81/[2*83*(1-1/2)]`, far below float rounding of F at the most demanding
point. The other branch uses the direct finite expression. This split is numeric,
not a new physical regime. The adjacent-float-radius annulus is not replaced by
zero radius or -3/4 resistance.

J is formed through a rational product/quotient of already validated floats and
math 2*pi, and rounded once to float. It avoids intermediate k*h overflow that can
cancel with mu. Non-finite J or positive J rounding to zero is rejected.
Results remain float, not arbitrary exact geometry or physics. Tail/small-cumulative
precautions of #59 are inherited.

## Rejections

`VerticalPSSError(ValueError)` exposes stable .code. Validation: context, labels,
positive parameters in order k/h/mu/rw/re, skin, radius order, resistance and J.

| Code | Condition |
| --- | --- |
| unsupported_context | Other geometry/physics/regime |
| unsupported_units | Labels other than m2/m/Pa*s |
| invalid_permeability_m2, invalid_thickness_m, invalid_viscosity_pa_s | Non-finite number/wrong type or non-positive |
| invalid_well_radius_m, invalid_drainage_radius_m | Non-finite radius/wrong type or non-positive |
| invalid_skin | Non-finite skin or wrong type |
| invalid_radii | re<=rw |
| skin_domain | negative skin with rw*exp(-s) above 0.1 re |
| productivity_range | J outside positive finite float domain |

Public MaterialBalanceError errors of #59 propagate from forecast without retry
with another S/unit/context. There is no partial output or silent correction of
radii, skin, pressure or negative rates.

## Synthetic cases and acceptance

[cases/pvt-vertical-pss.json](cases/pvt-vertical-pss.json) contains new synthetic
SI parameters, without attribution to an asset. Expectations calculated by the
finite formula in 80-digit Decimal, ln and reference math pi, without calling the
tested module. k=1e-12 m2, h=10 m, mu=.001 Pa*s, rw=1 m, re=10 m,
skin=1. With S=1e-5 m3/Pa and pi-pwf=2e7 Pa, times S*ln(2)/J and its double reduce
drawdown and rate to half and quarter; cumulatives are 100 and 150 m3.

`tests/test_pvt_vertical_pss.py` verifies installed constructor and forecast,
equality with public composition of #59, conservation, zero gradient, order/
non-mutation/immutability and propagated balance errors. An independent oracle
integrates by composite Simpson the profile obtained from Darcy before averaging
by area, without using closed F for the expectation. It also compares with 90-digit
Decimal finite radii, small rw/re limit and adjacent-radius annulus; scales k, h,
mu and skin, and tests extreme radius ratios/products.
Tolerances: ordinary F 1e-14 absolute, quadrature 1e-12, decimal reference
2e-14 relative, states 1e-7 Pa, 1e-13 m3/s and 1e-12 m3. Limit -3/4 only for
rw/re=1e-6, absolute tolerance 3e-11 in F; that error is not claimed for other radii.

The PR records exact SHA, wheel SHA256 and installed suite in a clean venv with
Python -I outside the checkout. Full vertical forecast or other platforms/versions,
excluded scenarios, field properties or external parity are not verified.
No new dependencies or changes to composed modules.

## Public contract: VerticalDisk

`reservoir.productivity`, `forecast` and `fit` are stable with
`reservoir.VerticalDisk`, in Python and through `wellkit.call`. Records hold
permeability in m², thickness and radii in m, viscosity in Pa·s and a
dimensionless skin. `Productivity.terms` holds the dimensionless
`geometric_resistance` (F) and `total_resistance` (F+s). Rejections are those in
the table above, each with a message, `field`, and value, unit and limit in
`context` where there is one.

### Published case

Table 1.4 of Ahmed and McKinney, *Advanced Reservoir Engineering*, page 1/34
(PDF page 34), reprints Earlougher (1977); the original was not read. For a well
in the center of a circle it prints a shape factor of 31.62 and
`0.5*ln(2.2458/CA) = -1.3224`.
[Ahmed and McKinney, Table 1.4](https://booksite.elsevier.com/samplechapters/9780750677332/9780750677332.PDF#page=34)

The table is the small-well limit, with total resistance
`ln(sqrt(A)/rw) - 1.3224` and A the disk area. With rw/re = 1e-6 the library
agrees within 5e-5, half a unit of the last printed digit.

### Measured errors

`evaluation/evaluate_well_geometries.py` solves the annulus with finite volumes
and does not use the formula above. Skin enters as a series resistance at the
well.

- J agrees with the numerical pseudo-steady solution within 1e-6 relative for
  rw/re from 1e-8 to 0.99, and within 2e-5 at 0.999, with skin 0, 5 and 50.
- `forecast` and `fit` keep that J at constant bottomhole pressure. Against the
  numerical transient from a uniform initial pressure, the table gives the tank
  decline rate over the true late decline rate, and the largest difference in
  recovered volume at any time as a fraction of the final volume.

| rw/re | Decline ratio | Recovery difference |
| --- | --- | --- |
| 1e-6 | 1.0009 | 0.0008 |
| 1e-4 | 1.0021 | 0.0018 |
| 1e-3 | 1.0039 | 0.0034 |
| 0.01 | 1.0099 | 0.0081 |
| 0.1 | 1.0421 | 0.0310 |
| 0.5 | 1.1408 | 0.0844 |
| 0.9 | 1.2038 | 0.1091 |
| 0.999 | 1.2157 | 0.1131 |

These rows have no skin. A positive skin lowers both errors: with skin 5 the
ratio stays at or below 1.0024.

### Skin limit

The library keeps the resistance F(rw)+s, which for a negative skin is not the
resistance of a wider well of radius `r_eff = rw*exp(-s)`. A negative skin is
therefore accepted only up to `r_eff/re = 0.1`, that is `s >= ln(10*rw/re)`, and
never below 0 when rw/re already exceeds 0.1. Past that the two diverge without
bound, because the additive resistance reaches zero near r_eff/re = 0.47. A
lower skin is rejected with `skin_domain`, whose `limit` is the lowest skin
accepted. This is a limit chosen by Wellkit.

The next table compares the library with the finite-volume annulus of radius
r_eff, for rw/re of 1e-6 and 1e-4, which give the same rows. At the limit J is
2.7% high and the forecast declines 5.9% faster than the wider well.

| r_eff/re | J / J of the wider well | Decline ratio | Recovery difference |
| --- | --- | --- | --- |
| 0.001 | 1.0000 | 1.0039 | 0.0034 |
| 0.01 | 1.0002 | 1.0100 | 0.0081 |
| 0.1 | 1.0269 | 1.0594 | 0.0297 |

No field uncertainty is stated: J is conditional on the supplied properties.
