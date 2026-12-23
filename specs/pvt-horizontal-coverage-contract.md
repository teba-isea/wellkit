# Coverage contract: horizontal PSS forecast in three domains

In the public `reservoir` module, the three horizontal wells are experimental.

## Status and scope

The verified capability consists of obtaining geometric resistance, productivity
and closed-balance forecast for the **union of three explicit domains**. This
contract closes coverage of those domains; it does not promise every variant of an
article nor field validation. It is not the Cartesian product of anisotropy, length
and location.

## Public basis and common conditions

Public primary sources:

1. D.K. Babu and A.S. Odeh, *Productivity of a Horizontal Well*, SPE Reservoir
   Engineering 4(4), 417–421, November 1989; DOI `10.2118/18298-PA`.
   Fig. 1 and Eqs. 1–4 define box, well direction and geometric factor;
   Eqs. 5–9 are Case 1 restricted entry; Eqs. 10–12 are Case 2.
2. D.K. Babu and A.S. Odeh, *Authors' Reply to Discussion of Productivity of
   a Horizontal Well*, SPE Reservoir Engineering, May 1990, p. 256,
   SPE 20403. It states physical radius and the mean of perimeter extreme pressures
   of their anisotropic formulation, distinguishing it from an isopotential well
   and other equivalent-radius definitions.

Common geometry: homogeneous sealed box, dimensions X=a, Y=b and Z=h;
well of physical radius rw parallel to Y, center X=a/2 and Z=h/2. Single-phase
slightly compressible fluid, constant viscosity and permeability, PSS spatial
approximation. Segment length is L. In the partial domain its longitudinal center
is b/2 and endpoints are (b-L)/2 and (b+L)/2.
**Partial penetration means L/b, not vertical perforated height.**

Resistance models come from uniform-flow approximations. Forecast uses a
concentrated quasi-static balance closure; it does not solve the original transient
PDE at constant rate nor compute when PSS begins. Representative pressure values
must correspond to the chosen domain. Numerically equating those pressures across
domains in a synthetic test does not make their boundary conditions physically
interchangeable.

## Admitted domains and APIs

| Domain | Public entry | Length and permeability | Representative pressure |
|---|---|---|---|
| Full isotropic | `wellkit._kernels.pvt.horizontal_pss.CenteredHorizontalPSS` | L=b; one k | Pwf of isotropic full subcase |
| Full transverse anisotropy | `wellkit._kernels.pvt.horizontal_anisotropic_pss.CenteredAnisotropicHorizontalPSS` | L=b; diagonal kx and kz, X/Z axes | Arithmetic mean of maximum and minimum around perimeter |
| Partial longitudinal isotropic Case 1 | `wellkit._kernels.pvt.horizontal_partial_pss.CenteredPartialHorizontalPSS` | 0.5<=L/b<=1; one k; a>=0.75b | Representative pressure at segment midpoint, per Eq. 7 |

Required contexts, respectively:

```
babu_odeh_1989_centered_isotropic_full_penetration_pss
babu_odeh_1989_centered_anisotropic_full_penetration_pss_mean_extrema
babu_odeh_1989_case1_centered_isotropic_longitudinal_partial_pss_midpoint
```

All constructors require `viscosity_pa_s`, `box_x_m`, `box_y_m`,
`thickness_m`, `well_length_m`, `well_radius_m`, `context`,
`permeability_unit='m2'`, `length_unit='m'`, `viscosity_unit='Pa*s'`.
Isotropic domains also require `permeability_m2`; anisotropic requires
`permeability_x_m2` and `permeability_z_m2`, without isotropic k or implicit ky.
At full length the uniform subcase introduces no Y variation.
There is no unit conversion or automatic phase, tensor, location or variant
selection. Classes are immutable and their geometric results are not input arguments.

Admitted numbers: exact Python int/float of those types, positive finite, without
bool/subclasses, converted to float. Restrictions are conservative implementation
envelopes, not universal empirical precision ranges:

| Domain | Geometric envelope |
|---|---|
| Full isotropic | L=b exactly; 5<=a/h<=20; b/h>=10; 1e-6<=rw/h<=1e-3 |
| Full anisotropic | L=b exactly; 1<=R=kx/kz<=100; 5<=u=(a/h)/sqrt(R)<=20; with h'=h R^0.25: b/h'>=10 and 1e-6<=rw/h'<=1e-3 |
| Partial Case 1 | Admissible isotropic full geometry plus 0.5<=L/b<=1 and a>=0.75b; representable full-reference well J |

Eq. 4 wall condition is satisfied at chosen centers and aspects.
Permeability ratio, penetration and Case 1 condition use Fraction of floats where
the API specifies it; other ratios are evaluated in float. Inputs are not snapped
to boundaries. J must be representable finite positive. Exact reductions between
classes are understood **in the intersection of their domains**, not for every box
admitted by either one.

## Verified resistance and normalization

For the full domain, u=a/h in isotropy, and u=(a/h)*sqrt(kz/kx) in transverse
anisotropy. Original rounded coefficients are kept:

```
ln(CH) = 6.28*u/12 - 0.5*ln(u) - 1.088
D0 = ln(sqrt(a*h)/rw) + ln(CH) - 0.75
J = 2*pi*k_eff*b/(mu*D)
k_eff = k                       (isotropy)
k_eff = sqrt(kx*kz)             (transverse anisotropy)
D = D0                         (full penetration)
D = D0 + sR                    (partial penetration, Case 1)
```

SI scale 2*pi*k_eff*b/mu is the Darcy scale per reference well length, coherent with
Eq. 3. 6.28 is not changed to 2*pi inside the geometric factor nor an implicit B
added. In partial, the numerator remains **b**, because length reduction is already
in sR.

For centered isotropic partial, p=L/b and F is the function of Eqs. 8–9:

```
F(x) = -x*[0.145+ln(x)-0.137*x²]              0<x<=1
F(x) = (2-x)*[0.145+ln(2-x)-0.137*(2-x)²]    1<x<2
sR = (b/L-1)*[ln(h/rw)-1.84]
     + 2*b²/(L*h)*{F(p/2)+[F(1+p/2)-F(1-p/2)]/2}
```

The partial implementation uses an algebraically equivalent log1p form to avoid
cancellation near L=b. This isotropic formula is not mixed with anisotropic
factors. Radius rw is physical in all three APIs; it is not replaced by the capacity
radius of an isopotential ellipse.

## Forecast and units

All classes provide:

```
forecast(times_s, *, initial_pressure_pa, bottomhole_pressure_pa,
         storage_m3_per_pa, pressure_unit, volume_unit, time_unit)
```

Labels must be explicitly supplied as Pa, m3 and s. A tuple of
`PSSState` from `wellkit._kernels.pvt.pss_material_balance` is returned, keeping
order, repeated times and empty sequence. Absolute pressures, pi>=pwf>=0; S>0
supplied by caller in m³/Pa; time t>=0 in s. For each t:

```
pbar = pwf + (pi-pwf)*exp(-J*t/S)
q = J*(pi-pwf)*exp(-J*t/S)
N = S*(pi-pwf)*[1-exp(-J*t/S)] = S*(pi-pbar)
```

J in m³/(Pa s), q in m³/s and N in m³, all on reservoir-volume basis.
They are not economic reserves or surface volume. S is not derived from
k/geometry nor is mean pressure attributed to every reservoir point.
Variable PVT, phase change, schedules or well friction are not computed.

Minimal synthetic example through an existing API:

```python
from wellkit._kernels.pvt.horizontal_partial_pss import CenteredPartialHorizontalPSS
m = CenteredPartialHorizontalPSS(
    permeability_m2=1e-13, viscosity_pa_s=0.001,
    box_x_m=200, box_y_m=200, thickness_m=10,
    well_length_m=100, well_radius_m=0.005,
    context='babu_odeh_1989_case1_centered_isotropic_longitudinal_partial_pss_midpoint',
    permeability_unit='m2', length_unit='m', viscosity_unit='Pa*s',
)
assert abs(m.productivity_m3_per_pa_s/3.717538377871317e-9-1) < 1e-13
rows = m.forecast([0,500,2000], initial_pressure_pa=3e7,
    bottomhole_pressure_pa=1e7, storage_m3_per_pa=1e-5,
    pressure_unit='Pa', volume_unit='m3', time_unit='s')
assert abs(rows[-1].cumulative_m3-1e-5*(3e7-rows[-1].average_pressure_pa)) < 1e-12
```

## Portable cross-test and coverage

`specs/cases/pvt-horizontal-coverage.json` contains seven strictly synthetic SI
cases and five rejections. It contains no measurements or primary table rows.
The independent oracle in `tests/test_pvt_horizontal_coverage.py` uses Decimal85,
unsimplified resistance, both F branches and the exponential balance solution,
without calling private helpers or simplified production formulas. It includes
complete inputs and portable decimal results.

The seven cases distinguish:

- Full isotropic and its two identity reductions (kx=kz and L=b) produce exactly
  the same resistance, J and forecast.
- With constant k_eff, changing the transverse ratio modifies only the geometric
  factor; at constant ratio, doubling k_eff doubles J without changing D.
- Reducing L/b to 0.75 and 0.5 modifies sR and reduces J relative to full isotropic
  in the same box, keeping numerator b.

D and J are compared at 4e-14 relative against the oracle, pbar at 1e-7 Pa,
q at 1e-13 m³/s and N at 1e-12 m³. Conservation, non-mutation and rejection of
domain mixes are verified. They are synthetic numerical tolerances; they do not
validate field error nor allow transferring a measured pressure between different
conventions.

Geometric errors are `HorizontalPSSError`, `AnisotropicHorizontalPSSError` or
`PartialHorizontalPSSError`, with `.code`. `unsupported_penetration`,
`anisotropy_domain`, `case1_domain` and `penetration_domain` are tested; there is
no fallback to another class. Additional anisotropic parameters in the partial class
do not belong to its signature. Time, pressure, S, unit and non-representable
balance-result errors propagate as `MaterialBalanceError`.

## What Case 2 means for this closure

Case 2 is **documented in the original**, Eqs. 10–12; it is not a nonexistent
formula. In isotropy its published condition includes b>1.33a and a>=h, and adds
other skin components. Its implementation and comparison would be a **possible
extension outside this contract**, not a gap in the three domains declared and
checked here. Rounded coefficients of article conditions are not reinterpreted as
an exhaustive automatic partition of every box.

An elongated Y box may admit a full well, but its partial segment does not thereby
enter Case 1. The cross-test expressly demonstrates acceptance of the full and
rejection of the partial in that situation. Implementing the whole article is not
required to complete the bounded capability, nor can Case 2 coverage be claimed from
this closure.

Coverage is complete **only for the union of the three domains**.
Outside: anisotropic partial, partial Case 2, L/b<0.5, vertical penetration,
eccentricity, rotated tensor, isopotential well/equivalent radius, damage or
stimulation, open boundaries, initial transient, multiphase, variable PVT and field
scenarios. Existing contracts are not silently widened nor parity with other
correlations promised.
