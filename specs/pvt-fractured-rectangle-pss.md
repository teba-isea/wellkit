# Sealed rectangle with finite-conductivity fracture: PSS closure

## Status and scope

Stable through `wellkit.reservoir`. Only **finite conductivity** is covered, without
partial penetration: vertical fracture of negligible hydraulic
thickness, fully penetrating in height and crossing the complete rectangle from end
to end. Homogeneous isotropic matrix, single-phase slightly compressible fluid,
Darcy, constant properties, without gravity, fracture storage or well storage.
It does not change #71 or its validations. No parity with a historical selector or
core is claimed. The preceding descriptive evidence delimits scenarios; it is not
an oracle of the finite-conductivity effect nor are its expressions, constants,
data or software incorporated.

Primary public source of the coupled problem: [Luo, Wang, Liu and Tian (2018),
*A simple and accurate calculation method for finite-conductivity fracture*,
DOI 10.1016/j.petrol.2017.11.053](https://www.sciencedirect.com/science/article/pii/S0920410517309415),
equation 1 and appendix A, A-1–A-12, consultable in indexed HTML. That appendix
considers the medium infinite **normal** to the fracture and bounded along its
length; the following rectangular closed-form is not attributed to it. The
publisher PDF was not accessible (HTTP 403). The **finite closed normal boundary**
variant is derived here from Darcy and conservation and compared by another
method. Neither the approximate correction for other geometries nor an equivalent
uniform-flow pressure point from the article is used. The closed PSS domain is
also distinguished from transient in [Xing et al. (2019), section 2 and
appendix A](https://www.mdpi.com/1996-1073/12/12/2449); its public PDF was
consulted, but its azimuth, anisotropy or pseudo-skin formulas are not implemented.

## Public contract

`reservoir.productivity`, `forecast` and `fit` are stable with
`reservoir.FracturedRectangle(permeability_m2, fracture_conductivity_m3, half_width_m,
half_length_m, thickness_m, viscosity_pa_s)`, in Python and through `wellkit.call`.
`half_width_m` is L, from the fracture to each sealed side; `half_length_m` is H, from the
well to each end of the fracture, which is also the end of the rectangle.
`Productivity.terms` holds `aspect_ratio` (r), `dimensionless_conductivity` (c),
`dimensionless_resistance` (b) and `resistance_pa_s_per_m3` (R).
Rejections are those in [the table below](#rejections), each with a message, `field`, and
value, unit and limit in `context` where there is one.

It does not tell:

- the rate of a fracture that ends before the boundary. There the flow round the tips
  matters, and this J is not that well's;
- the effect of damage, non-Darcy flow or fracture closure. Give the conductivity that is
  left after them;
- when pseudo-steady flow starts, or the early rate.

### Published comparison

J is on the **mean** pressure of the block: `J_D = q*mu/(2*pi*k*h*(pbar-pwf)) = 1/(2*pi*b)`.
[Energies 11(7), 1720 (2018)](https://www.mdpi.com/1996-1073/11/7/1720), appendix A
(equations A1 to A7 and Table A2, CC BY 4.0), prints the formula of Valkó and Economides for the
largest J_D of a given proppant number. The papers of Valkó and Economides were not read.

The article does not state the pressure on which its J_D is defined. Two facts settle that it is
the mean pressure:

- Its equation A6 for little proppant uses the shape factors of Dietz (Table A1), which belong
  to the mean pressure.
- In a square, for N of 10, 20, 50 and 100, the numerical solution below gives a J_D 0.6 % to
  0.8 % under the printed one on the mean pressure, and 30 % to 33 % under it on the pressure
  of the sealed side.

The limit of a very conductive fracture is derived here, not printed there: b tends to r/12, so
J_D tends to 6/(pi*r), which is 6/pi = 1.910 in a square. On the pressure of the sealed side it
would be 4/pi.

With x_e along the fracture and y_e across it, a fracture across the whole rectangle has
proppant number `N = 2*kf*w/(k*y_e) = c/r` and `y_e/x_e = r`.
The table gives J_D of Wellkit over the printed largest J_D, minus 1. In brackets is the part of
the rectangle that the printed optimum spans.

| y_e/x_e | N = 10 | 20 | 50 | 100 | 500 | 1000 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | -0.6 % (0.94) | -0.6 % (0.97) | -0.8 % (0.99) | -0.8 % (1.00) | +0.0 % (1.01) | +0.7 % (1.01) |
| 0.7 | -0.7 % (0.91) | -0.4 % (0.96) | -0.8 % (0.99) | -1.1 % (1.00) | -0.3 % (1.01) | +0.5 % (1.01) |
| 0.5 | -2.2 % (0.88) | -1.2 % (0.94) | -1.1 % (0.99) | -1.0 % (1.00) | +1.0 % (1.01) | +2.4 % (1.01) |
| 0.25 | -6.2 % (0.82) | -3.4 % (0.91) | -1.1 % (0.97) | -1.6 % (1.00) | -11 % (1.02) | -18 % (1.03) |

It is a comparison of two neighbouring problems, not an error of J:

- Wellkit always spans the rectangle, so a J_D below the largest one is expected where the
  optimum is shorter.
- The printed formula is a fit. Its constants are printed to three or four digits, and that
  rounding alone can move its J_D by up to 1.5 % to 6 % where its optimum spans more than 93 %,
  and by up to 1.5 % to 2.3 % in the square. Every difference there is smaller than that.
- From N = 500 the fit asks for a fracture longer than the rectangle, and in the narrow one
  its J_D falls as proppant is added. It is not used above N = 100.

The published formula therefore checks c from 10 to 100 in a square, and in the rectangles
the values with a span above 0.93. The rest of the accepted range is checked by the
numerical solution below and by the limits, not by a publication.

### Measured errors

`evaluation/evaluate_fractured_rectangle.py` solves the block and the fracture with finite
volumes on a refined grid. It does not use the formula of this page.

- J agrees with the numerical pseudo-steady solution, extrapolated from two grids, within
  5e-6 relative for r of 0.25, 0.5, 1, 1.1, 2 and 4 and c from 0.01 to 1e6.
- `forecast` and `fit` keep that J at constant bottomhole pressure. The tank declined at
  1.005 to 1.216 times the true late rate, extrapolated from two grids. It is nearest at
  c = 0.01 in a rectangle close to a square (r about 1.1), and reaches
  12/pi^2 = 1.216, that of [the two slabs](pvt-fractured-linear-pss.md#measured-errors), at
  high conductivity.
- At high conductivity J tends to that of `FracturedSlabs` with area 2Hh per side, and J_D of
  a square to 6/pi: 1.906 at c = 1000.

No field uncertainty is stated: J is conditional on the supplied properties.

## Geometry, faces and boundary conditions

In plan, the block is [-L,L] in normal direction x, [-H,H] in direction y along the
fracture, and has height h. The fracture is x=0, -H<=y<=H; the zero-width well is
at (0,0), communicating with the full height h. Both equal wings and both faces
are explicit. L=half_width_m, H=half_length_m and h=thickness_m.
The area of **each complete face** is 2Hh. The idealized matrix volume is
4LHh; no finite aperture volume/storage is added.

k [m²] is matrix permeability. F=kf*w [m³] is the product of axial fracture
permeability and aperture, constant and positive, not kf alone nor a rate.
w, porosity or storage are not inferred. mu [Pa*s] is viscosity. In symmetry
0<x<L, 0<y<H, for total q>0 withdrawn by the well:

```
C = mu*q/(4*k*h*L*H)
p_xx+p_yy = -C                         (PSS: uniform decline over time)
p_x(L,y)=0; p_y(x,0)=p_y(x,H)=0         (sealed matrix/symmetry)
p(0,y)=pf(y)                           (pressure continuity)
F*pf_yy + 2*k*p_x(0,y) = 0             (both faces feed each wing)
pf_y(H)=0; pf_y(0)=mu*q/(2*F*h)         (each wing sends q/2 to the well)
pwf=pf(0)
```

The second fracture equation comes from Qf(y)=F*h*pf_y/mu toward the well and
Qf'(y)=-2*k*h*p_x/mu. No radial skin, boundary pressure instead of mean, or extra
factor for wings after using total q is introduced.

## Spectral closure derivation

Use cosine coefficients fn=(1/H) integral_0^H pf(y)cos(n*pi*y/H)dy and
pf=f0+2 sum fn cos(n*pi*y/H). For lambda_n=n*pi/H:

```
p0(x) = f0+C*(L*x-x²/2)
pn(x) = fn*cosh(lambda_n*(L-x))/cosh(lambda_n*L), n>=1
pbar = f0+C*L²/3                       (volume average of the whole matrix)
```

Integrating pf_yy by parts leaves the boundary term -g/H, g=mu*q/(2Fh).
Omitting it would wrongly impose zero flow at the well. By continuity and conservation:

```
fn = -g/[H*(lambda_n²+(2k/F)*lambda_n*tanh(lambda_n*L))], n>=1
pbar-pwf = C*L²/3-2*sum fn
r=L/H; c=F/(k*H)
b=(k*h/mu)*(pbar-pwf)/q
b = r/12 + sum_{n=1}^infinity 1/[c*pi²*n²+2*pi*n*tanh(pi*n*r)]
R=(pbar-pwf)/q=mu*b/(k*h); J=1/R
```

b is a dimensionless resistance with **this** normalization, not a skin.
Term r/12 is the infinite-conductivity limit. In #71, A=2Hh per face and L per
slab give R=mu*L/(6kA)=mu*L/(12kHh), exactly the same limit.
The sum is positive and strictly decreases with c:

```
r/12 < b < r/12+1/(6c),  0<c<infinity
lim_{c->infinity} b = r/12
```

The upper bound corresponds to summing a uniformly fed fracture resistance.
It is **only a bound**, not the coupled solution: matrix flow redistributes when
pf varies. The c=0 limit is singular; it is not simulated with tiny J or an
infinite parameter. Nor is infinite conductivity simulated by supplying
float('inf'); #71 keeps that separate model.

## Numerical evaluation and conservative window

1/4<=r<=4 and 1/100<=c<=1e6 are admitted. They are **own numerical verification
limits**, not empirical rock ranges nor constraints extracted from sources.
Outside them the numerical context is rejected; no extrapolation or clipping.
Ratios are compared as exact fractions of the supplied floats, with a relative
allowance of 1e-12 for the rounding of the inputs. Without it, a well on a limit was
refused or not by the last digit of k, F and H, and a fit that scales k and F failed.

To avoid a costly 1/n² tail, the tanh=1 part is summed analytically:

```
a=2/(pi*c)
S0=sum 1/[c*pi²*n²+2*pi*n] = [psi(1+a)+EulerGamma]/(2*pi)
b=r/12+S0+sum delta_n
z=pi*n; t=tanh(z*r)
delta_n=2*(1-t)/[z*(c*z+2*t)*(c*z+2)] > 0
```

32 corrections are evaluated using exp(-2zr) and expm1; tanh is not subtracted
from one. The tail after N is bounded by
4*exp(-2*pi*r*(N+1))/(c²*pi³*(N+1)³*(1-exp(-2*pi*r))). In the window, N=32 makes
it less than 2e-23 (conservative bound). It is not a total rounding bound.

psi is evaluated by recurrence to x>=16 and Bernoulli expansion to x^-14:
[DLMF recurrence 5.5.2](https://dlmf.nist.gov/5.5.E2),
[expansion and remainder DLMF 5.11.2/ii](https://dlmf.nist.gov/5.11).
The first omitted term has magnitude <=3617/(8160*16^16)<2.5e-20.
Standard library suffices. Exact fractions avoid overflowed intermediate products
when forming R and J, but b uses binary64. Positive finite representable R and J
are required. Physical accuracy is not certified by the number of digits of the
result.

## Inputs

```python
from math import log
from wellkit._kernels.pvt.fractured_rectangle_pss import FracturedRectanglePSS

g = FracturedRectanglePSS(
    permeability_m2=1e-13, fracture_conductivity_m3=1e-11,
    half_width_m=100, half_length_m=100, thickness_m=10,
    viscosity_pa_s=0.001,
    context='closed_rectangle_full_span_finite_conductivity_pss',
    permeability_unit='m2', fracture_conductivity_unit='m3',
    length_unit='m', viscosity_unit='Pa*s',
)
S = 0.001  # declared TOTAL matrix storage, m3/Pa
half_life = S*g.resistance_pa_s_per_m3*log(2)
rows = g.forecast(
    [0, half_life, 2*half_life],
    initial_pressure_pa=2e7, bottomhole_pressure_pa=1e7,
    storage_m3_per_pa=S, pressure_unit='Pa', volume_unit='m3', time_unit='s',
)
print(g.resistance_pa_s_per_m3, g.productivity_m3_per_pa_s)
for row in rows:
    print(row.time_s, row.average_pressure_pa, row.rate_m3_per_s, row.cumulative_m3)
```

Immutable object; exact SI labels. Exposes r, c, b, R [Pa*s/m³] and J
[m³/(Pa*s)] with API names. Positive finite Python int/float; no bool, subclasses,
text, None or infinities. It makes no conversions nor checks that the user
correctly labeled a physical magnitude.

Spatial closure is derived for constant rate and uniform drawdown already in PSS.
`forecast` composes without duplication the public tank `pss_material_balance`:
S*pbar'=-q, q=J*(pbar-pwf). With constant pwf and variable rate it is a **PSS
shape approximation**, not an exact transient diffusion solution.
It does not determine PSS onset nor describe early bilinear flow. t=0 is the
chosen origin within closure, not an initially uniform matrix.
Total S>0 is explicitly declared; it is not multiplied again by faces/wings.
If S=4LHh*phi*c_eff is justified, the caller makes it coherent.

Mean and bottomhole pressures in absolute Pa, 0<=pwf<=pi. Rate and cumulative are
m³/s and m³ at reservoir conditions, on a fixed basis compatible with S. They are
not stock-tank nor are B, PVT correlation, aquifer or phase change added.
Order/repeats, non-negative fractional times, empty input, pi=pwf and public-core
MaterialBalanceError errors are preserved.

## Rejections

FracturedRectanglePSSError(ValueError) exposes `code`:

| code | condition |
| --- | --- |
| unsupported_context | assumptions other than declared rectangle |
| unsupported_units | labels other than m2/m3/m/Pa*s |
| invalid_<numeric field> | invalid type, finiteness or positivity |
| aspect_domain / conductivity_domain | ratio outside the window by more than 1e-12 of the limit |
| resistance_range / productivity_range | R/J infinite or rounded to zero |

There are no ignored skin parameters: unknown arguments give TypeError.
Partial penetration, fracture ending before boundary, partial height, anisotropy,
displaced well or finite radius, other boundaries, multiple fractures, aperture
with storage, damage/non-Darcy, interference and all transient behavior remain
outside. The general item remains partial.

## Synthetic cases and acceptance

New fixture `cases/pvt-fractured-rectangle-pss.json`: 15 combinations of
r=.25/1/4 and c=.01/.1/1/100/1e6. They were generated with 80-digit arithmetic,
quadrature of integral_0^1 (1-x^a)/(1-x)dx divided by 2*pi, and 200 positive
corrections. The [integral identity DLMF 5.9.16](https://dlmf.nist.gov/5.9.E16)
allows verifying psi without the implementation's recurrence/expansion.
The tail of 200 corrections is below 1e-137 in those cases. They are compared with
relative tolerance 3e-13; mpmath is not installed nor required in tests.

Another test solves Poisson on a 2D finite-volume grid, connected to a 1D fracture
by Darcy conductances. It contains no spectral functions.
The quarter-block has uniform source and discharge q/4; assigning F/2 to its
fracture shares axial conductance between both faces, avoiding double counting.
Preconditioned conjugate gradients verify absolute residual <1e-9, iterative
relative 1e-11. For r=1,c=1 dimensionless resistances on 12²/24²/48² grids are
.203392606376/.201231243322/.200563451520, toward oracle .200280535929.
For r=.25,c=.1, fine error remains .009765 (approx. 2.03%); for r=4,c=10 it is
.00009151. Error reduction by a factor <.4 per refinement is required, without
claiming many-digit accuracy of these grids. The well/fracture corner singularity
limits convergence.

The #71 limit, two faces and two wings, bounds/monotonicity with conductivity,
that summing uniform resistances is not exact, r/c scaling invariance, half-life
states and tank conservation, units, window boundaries, immutability, invalid
inputs and extreme products are also checked.

PR records exact SHA, wheel digest and installed suite: wheel without new deps,
clean venv without system-site-packages, tests/fixtures outside checkout and
`python -I -m unittest discover -s tests -v`. The public example is also run
with -I, verifying import from site-packages and module identity.
Field data, other versions/platforms, transients or excluded geometries are not
verified. No historical equivalence is certified.
