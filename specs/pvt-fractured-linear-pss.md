# Ideal fracture between two sealed slabs: linear PSS productivity

## Status and scope

**Partial** delivery of «Physical forecast for fractured geometry in the compared cases»:
a fully penetrating, infinite-conductivity, uniform-pressure fracture and two
homogeneous, single-phase, sealed equal slabs, with perpendicular linear flow.
Darcy resistance and mean pressure are derived from the specified triangular
profile; public balance #59 is composed with derived J and **explicit total S**.
Vertical, horizontal, PSS_MB, TODO or infrastructure are not touched.
Standard library only; without recovered or vendor code/data.

It does not cover finite conductivity, pressure drop inside the fracture, partial
penetration, rectangular shape with partial drainage, wings/multiple fractures,
bilinear/pseudoradial flow, interference, heterogeneity or diffusion transients.
Coverage is not attributed to uncorroborated recovered scenarios. To expand the
item, geometric contracts and independent oracles for those other configurations
are needed; a correction is not extrapolated by name. There is no skin: radial
skin is not transferred nor an ad hoc resistance added to this geometry.

## Derivation from the imposed profile

A is the flow area of **each face/side** [m²], L the distance from the fracture
to the sealed outer boundary of **each slab** [m]. The complete block has two
geometric volumes A*L, total 2*A*L. A is not the sum of both faces, nor L the
width of both slabs. It is not multiplied again by two fracture wings.
The caller declares A and L; they are not inferred from a partially drained
rectangle.

k>0 [m²] is constant normal permeability and mu>0 [Pa*s] constant viscosity.
x=0 is at the fracture and x=L at the outer boundary. q_side(x) [m³/s] is
positive **toward** the fracture; the Darcy component in +x direction is
negative. Gravity in that direction, multiphase and non-Darcy are neglected:

```
q_side(x) = q_side(0) * (1-x/L),  0<=x<=L
q_side(L)=0
q_side(x) = (k*A/mu) * dp/dx
p(x)-pf = (mu*q_side(0)/(k*A)) * (x-x²/(2L))
```

Mean pressure of the two equal slabs, with uniform section/properties, is the
same 1D mean of either one:

```
p_bar = [2*A*integral_0^L p(x) dx]/(2*A*L)
p_bar-pf = (mu*q_side(0)/(k*A*L)) * integral_0^L (x-x²/(2L)) dx
         = (mu*q_side(0)/(k*A)) * (L/2-L/6)
         = q_side(0) * mu*L/(3*k*A)
R_side = mu*L/(3*k*A)                                  [Pa*s/m³]
```

Infinite conductivity and absence of additional resistance imply pf=pwf.
Both sides have the same pressure drop and are connected **in parallel**:

```
q_total = q_side(0)+q_side(0) = 2*q_side(0)
R_total = (p_bar-pwf)/q_total = R_side/2 = mu*L/(6*k*A)  [Pa*s/m³]
J_total = 1/R_total = 6*k*A/(mu*L)                     [m³/(Pa*s)]
```

Using edge pressure p(L) instead of p_bar would give another resistance (3/2 of
the correct one for this mean). Nor does a constant rate in x correspond to a
sealed block in this PSS profile. Factors 1/3 and 2 come from integration/mean
and two parallel rates, respectively.

Darcy pressure–flow constitutive law can be consulted in the public primary
research [Nordbotten et al. (2007), *Interpretation of macroscale variables in
Darcy's law*, equation 1](https://agupubs.onlinelibrary.wiley.com/doi/full/10.1029/2006WR005018).
The preceding resistance is derived here from the profile and declared
boundaries; a fracture solution is not attributed to that source nor are its
data taken.

## Dynamic composition and PSS meaning

The preceding resistance is an instantaneous pseudo-steady spatial closure,
not a transient solution of the pressure field. The specified flow profile is
imposed to derive the relation between mean and fracture pressure. Composing it
with a tank whose rate changes uses a PSS shape approximation with constant
productivity; **the resulting profile is not claimed to be an exact solution of
the diffusion equation with constant pwf**.
When PSS begins to be valid is not predicted. t=0 means the already chosen
closure origin, not physical production start or uniform initial spatial state.

`pss_material_balance` of #59 is called directly with:

```
S_total*dp_bar/dt = -q_total
q_total = J_total*(p_bar-pwf)
N(t) = S_total*(pi-p_bar(t))
p_bar(t) = pwf+(pi-pwf)*exp[-(J_total/S_total)*t]
q_total(t) = J_total*(pi-pwf)*exp[-(J_total/S_total)*t]
N(t) = S_total*(pi-pwf)*(1-exp[-(J_total/S_total)*t])
```

S_total [m³/Pa] is explicitly supplied for **both slabs together**. It is not
multiplied by two, not inferred from A/L and not identified with geometric
volume. If a compatible storage model justifies S=2*A*L*phi*c_eff, the client
may declare it; phi/c_eff are not estimated here. Increasing A/L may require
reviewing S coherently. The code does not change it silently.

pi and pwf are absolute Pa; pi is **mean** pressure, not boundary pressure.
N is volume extracted since t=0, in m³ at reservoir conditions on a fixed basis
compatible with S and rate. It is not initial oil volume nor stock-tank m³.
B, surface conversion or PVT correlation is not introduced. Constant properties
and phase over the whole pressure range are caller hypotheses. No aquifer,
injection, variable bottomhole pressure, economic limits or fitted factors.

## Inputs

```python
from math import log
from wellkit._kernels.pvt.fractured_linear_pss import FracturedLinearPSS

geometry = FracturedLinearPSS(
    permeability_m2=1e-13, area_per_side_m2=1000, half_width_m=100,
    viscosity_pa_s=0.001,
    context='closed_equal_slabs_infinite_conductivity_linear_pss',
    permeability_unit='m2', area_unit='m2', length_unit='m', viscosity_unit='Pa*s',
)
J = geometry.productivity_m3_per_pa_s
S = 0.001  # total storage in m3/Pa, supplied by the caller
rows = geometry.forecast(
    [0, S/J*log(2), S/J*log(4)],
    initial_pressure_pa=2e7, bottomhole_pressure_pa=1e7,
    storage_m3_per_pa=S, pressure_unit='Pa', volume_unit='m3', time_unit='s',
)
print(J, geometry.resistance_pa_s_per_m3)
for state in rows:
    print(state.time_s, state.average_pressure_pa, state.rate_m3_per_s, state.cumulative_m3)
```

FracturedLinearPSS is immutable. It exposes per-side resistance, total resistance
and total productivity with SI suffixes. Context must be exactly the indicated
one: assumption declaration, not automatic detection. Geometry labels exactly
m2/m2/m/Pa*s. mD, ft², ft or cP are not converted. Labels do not detect a number
incorrectly labeled by the caller.

Each dimension/property is a positive finite Python int/float; no bool, subclasses,
None or text. k=0, A=0, L=0 or mu=0 are not a finite-resistance slab and are
rejected. Impermeability is not simulated by J underflow.

Forecast requires S>0, 0<=pwf<=pi and labels Pa/m3/s; it inherits immutable states,
order/repeats/empty times and complete #59 validation. Times are non-negative
elapsed seconds, including fractional ones, not dates/months.
With pi=pwf it returns constant pressure and zero rate/N. It does not duplicate
dynamic formulas or singular behaviors of the core in this module.

## Rejections

Resistance and J are formed as exact rational quotients of supplied floats before
conversion: huge/small intermediate products do not erase a representable result.
Finite representable positive R_side, R_total and J_total are required.
Final binary64 rounding does not certify physical precision.

FracturedLinearPSSError(ValueError) exposes code:

| code | Condition |
| --- | --- |
| unsupported_context | Context other than ideal two-slab case |
| unsupported_units | Geometry labels other than declared SI |
| invalid_permeability_m2 / invalid_area_per_side_m2 / invalid_half_width_m / invalid_viscosity_pa_s | Invalid type, finiteness or positivity |
| resistance_range | Per-side/total resistance overflowed or rounded to zero |
| productivity_range | J overflowed or rounded to zero |

Context, units, inputs and range are validated before constructing the object.
Forecast pressure/S/time/label errors are MaterialBalanceError of the public core,
keeping its codes. Omitting parameters or supplying skin keeps Python TypeError;
there is no ignored skin parameter. Limits of products J*H, S*H, exponents, tails
and conservation are those of #59: tails may round to zero and pressures to pwf;
they do not represent a new operational event.

## Synthetic cases and acceptance

`cases/pvt-fractured-linear-pss.json` uses k=1e-13 m², A=1000 m² per side,
L=100 m, mu=0,001 Pa*s. The 80-digit Decimal oracle evaluates the integrated
profile moments `int_0^1(y-y²/2)dy=1/3`, does not call the module.
R_side=333333333,333…, R_total=166666666,666… Pa*s/m³ and J_total=6e-9 m³/(Pa*s).
With pi=20 MPa, pwf=10 MPa and S=0,001 m³/Pa, q(0)=0,06 m³/s; at S/J*ln2:
p=15 MPa, q=0,03 m³/s, N=5000 m³; at S/J*ln4: p=12,5 MPa, q=0,015 m³/s and N=7500 m³.

Tests also **numerically** integrate q_side(x) by trapezoids to obtain p(x), and
average p with Simpson: independent oracle for R/J and two faces. Pressure/rate/N,
conservation, exact connection with #59, doubled k and time scale, doubled A with
explicitly doubled total S, doubled L/mu, units, excluded contexts, range and
zero gradient are checked. Ordinary tolerance 3e-12 relative/1e-12 absolute, not a
universal bound.

Run checkout suite; build wheel without deps; install --no-deps in clean venv
without system-site-packages; copy tests/specs/cases outside and run there
`python -I -m unittest discover -s tests -v`. Run the preceding public block
with -I and verify site-packages, source/installed hash and empty Requires-Dist.
PR records exact SHA and wheel digest. Other systems/Python, field data,
single-phase validity of a real fluid or excluded geometries are not verified.
The general fractured-geometry item remains partial.

## Public contract: FracturedSlabs

`reservoir.productivity`, `forecast` and `fit` are stable with
`reservoir.FracturedSlabs(permeability_m2, area_per_side_m2, half_width_m,
viscosity_pa_s)`, in Python and through `wellkit.call`. `half_width_m` is L, the
distance from the fracture to each sealed end. `Productivity.terms` holds
`resistance_per_side_pa_s_per_m3` and `resistance_pa_s_per_m3`, in Pa·s/m³.
Rejections are those in the table above, each with a message, `field`, and
value, unit and limit in `context` where there is one.

### Published case

Table 1.4 of Ahmed and McKinney, *Advanced Reservoir Engineering*, page 1/34
(PDF page 34), reprints Earlougher (1977); the original was not read. For a
fracture across the whole of a square (xf/xe = 1) it uses `(xe/xf)^2` in place of
`A/rw^2` and prints a shape factor of 0.7887 and
`0.5*ln(2.2458/CA) = 0.5232`.
[Ahmed and McKinney, Table 1.4](https://booksite.elsevier.com/samplechapters/9780750677332/9780750677332.PDF#page=34)

A square of side `2*xe` and thickness h is `half_width_m = xe` and
`area_per_side_m2 = 2*xe*h`. The dimensionless resistance `2*pi*k*h/(mu*J)` is
then pi/6, about 0.523599. It differs from the printed 0.5232 by 0.08%. That is
more than the rounding of the printed digits explains; the source does not say
how the value was computed. The acceptance tolerance for this case is 0.1%.

### Measured errors

`evaluation/evaluate_well_geometries.py` solves the slab with finite volumes and
does not use the formula above.

- J agrees with the numerical pseudo-steady solution within 1e-7 relative. The
  problem scales with k, A, L and mu, so one case covers the domain.
- `forecast` and `fit` keep that J at constant bottomhole pressure. The exact
  late decline is slower: the tank decline rate is 12/pi^2 = 1.2159 times the
  true one. From a uniform initial pressure, the largest difference in recovered
  volume at any time is 0.113 of the final volume, for every geometry.

No field uncertainty is stated: J is conditional on the supplied properties.
