# Horizontal well anywhere in a sealed box

`reservoir.HorizontalWell` gives the pseudo-steady productivity of one horizontal well, with the
method of Babu and Odeh. It is stable in `reservoir.productivity`, `forecast` and `fit`, in Python
and through `wellkit.call`. It replaces three experimental wells, `HorizontalIsotropic`,
`HorizontalAnisotropic` and `HorizontalPartial`, which were centred and could not combine partial
length with anisotropy.

## What it describes

A sealed box of width a (x), length b (y) and thickness h (z), with permeabilities kx, ky and kz
along those axes. One slightly compressible fluid. The well has radius rw and length L, runs
parallel to y and lies anywhere inside the box.

| Field | Meaning |
|---|---|
| `box_x_m`, `box_y_m`, `thickness_m` | a, b and h |
| `permeability_x_m2`, `permeability_y_m2`, `permeability_z_m2` | kx, ky and kz |
| `viscosity_pa_s` | Viscosity at reservoir conditions |
| `well_length_m`, `well_radius_m` | L and the drilled radius rw |
| `well_x_m`, `well_y_m` | x0 and y0: the **midpoint** of the well, from one corner of the box |
| `well_z_m` | z0: height of the well above the base |

A centred well has `well_x_m = box_x_m / 2`, `well_y_m = box_y_m / 2` and
`well_z_m = thickness_m / 2`. The position has no default.

J is in reservoir m³/(Pa·s). It has no formation volume factor. No mechanical skin is included.

**Two conditions define this J**, and both come from the published method:

- The inflow is the same along the whole well.
- The bottomhole pressure is that of the midpoint of the well, as the mean of the highest and lowest
  pressure around the wall. It is not a pressure that is uniform along the well.

## Equations

With u = (a/h)·sqrt(kz/kx), all logarithms natural:

```
J = 2*pi*sqrt(kx*kz)*b / (mu*D)
D = ln(sqrt(a*h)/rw) + ln(CH) - 0.75 + sR
ln(CH) = 6.28*u*(1/3 - x0/a + (x0/a)^2) - ln(sin(pi*z0/h)) - 0.5*ln(u) - 1.088
sR = 0 when L = b
```

For L < b the skin sR of the restricted entry has two cases. Pxyz is common to both:

```
Pxyz = (b/L - 1)*(ln(h/rw) + 0.25*ln(kx/kz) - ln(sin(pi*z0/h)) - 1.84)
```

Case 1, when a/sqrt(kx) >= 0.75*b/sqrt(ky):

```
sR = Pxyz + (2*b^2/(L*h))*sqrt(kz/ky)
            *(F(L/(2*b)) + 0.5*(F((4*y0+L)/(2*b)) - F((4*y0-L)/(2*b))))
F(x) = -x*(0.145 + ln(x) - 0.137*x^2)                  0 < x <= 1
F(x) = (2-x)*(0.145 + ln(2-x) - 0.137*(2-x)^2)         1 < x < 2
```

Case 2, when b/sqrt(ky) is longer than that:

```
sR = Pxyz + Py + Pxy
Py  = (6.28*b^2/(a*h))*(sqrt(kx*kz)/ky)*(1/3 - y0/b + (y0/b)^2 + (L/(24*b))*(L/b - 3))
Pxy = (b/L - 1)*6.28*u*(1/3 - x0/a + (x0/a)^2)
```

The rounded coefficients are kept as published. `Productivity.terms` holds
`effective_permeability_m2` (sqrt(kx·kz)), `penetration_ratio` (L/b), `log_shape_factor` (ln CH),
`restricted_entry_skin` (sR) and `total_resistance` (D).

## Sources

- A. Kamkom, *Modeling Performance of Horizontal, Undulating, and Multilateral Wells*, dissertation,
  Texas A&M University (2007), p. 12. Opened in the
  [public capture of the Internet Archive](https://web.archive.org/web/20170814120634/http://oaktrust.library.tamu.edu/bitstream/handle/1969.1/ETD-TAMU-1591/KAMKOM-DISSERTATION.pdf).
  Its Eqs. 2.4–2.7 print the solution that Babu and Odeh start from: a line of equal inflow at any
  x0, y0 and z0 in a sealed box, as three cosine series integrated in time. Eq. 2.8 prints the form
  of J with ln(CH) and sR.
- E. A. Grassi, *Analysis of Babu and Odeh's Model*, thesis, Texas A&M University (2015), Appendix A.
  Opened in the
  [public capture of the Internet Archive](https://web.archive.org/web/20170814055002/http://oaktrust.library.tamu.edu/bitstream/handle/1969.1/155433/GRASSI-THESIS-2015.pdf?sequence=1).
  It prints both cases of sR, F and their conditions for a well at any position.
- The [open article PMC10845694](https://pmc.ncbi.nlm.nih.gov/articles/PMC10845694/), Eq. 26, prints
  the convergence term ln(h/rw) + 0.25·ln(kx/kz) − ln(sin(π·z0/h)) − 1.838 of Odeh and Babu.
- PetroWiki, *Estimating horizontal well productivity*,
  [archived copy](https://web.archive.org/web/2020id_/https://petrowiki.spe.org/Estimating_horizontal_well_productivity):
  two solved wells. The images with its equations are not in the archive.
- D. K. Babu and A. S. Odeh, *Productivity of a Horizontal Well*, SPE Reservoir Engineering 4(4),
  417–421 (1989), [DOI 10.2118/18298-PA](https://doi.org/10.2118/18298-PA). **Not opened for this
  version.** Earlier specifications of the three centred wells took its Eq. 4 at the centre and its
  coefficients 6.28 and 1.088 from a copy that now sits behind an automated-access check, and the
  authors' reply (SPE 20403, 1990, p. 256) for the pressure around the wall.

**ln(CH) with x0 and z0 free was not found printed in a source that could be opened**, only the
solution it comes from. For L = b the series in y drops out of Eq. 2.4, and the time integral of the
rest, less the fall of the mean pressure, is a sum that closes for rw much smaller than h and a not
smaller than h in scaled lengths:

- Terms that vary only with x: 2π·u·(1/3 − x0/a + (x0/a)²).
- The other terms: ln(h/rw) + 0.25·ln(kx/kz) − ln(sin(π·z0/h)) − ln(2π), the convergence term above.

Their sum is ln(sqrt(a·h)/rw) + ln(CH) − 0.75 with ln(2π) − 0.75 = 1.088 and 2π rounded to 6.28. It
is the equation above. At the centre it is the published Eq. 4, and against the numerical integral of
Eq. 2.4 it holds within 0.3 % for any position.

**One factor differs from the thesis.** It prints sqrt(kz/kx) in the second term of Case 1, and this
page uses sqrt(kz/ky). The solution of Eq. 2.4 does not change when y is stretched by a factor and ky
by its square: with sqrt(kz/ky) neither does sR, and with sqrt(kz/kx) it does. The two agree when
kx = ky, as in both solved wells. In the two boxes of the tests with kx = 4·ky and ky = 4·kx, D is
within 1 % of the numerical integral with sqrt(kz/ky), and 18 % and 10 % away with sqrt(kz/kx).

## Accepted range

Lengths are compared after scaling each axis by its permeability. Outside these limits the well is
refused: nothing is moved to a limit.

| Condition | Code |
|---|---|
| The whole well inside the box | `well_outside_box` |
| 0.01 <= kx/kz <= 1000 | `anisotropy_domain` |
| u <= 250 | `aspect_domain` |
| 1e-7 <= rw/(h·(kx/kz)^0.25) <= 0.03, and rw at most 1/5 of the distance to the top or base | `radius_domain` |
| Distance to the nearer side wall at least 0.75·h·sqrt(kx/kz) | `side_wall_domain` |
| L >= h·sqrt(ky/kz) | `length_domain` |
| L/b >= 0.2 | `penetration_domain` |

A well shorter than the box also needs:

| Condition | Code |
|---|---|
| L at most 2·a·sqrt(ky/kx) | `length_domain` |
| Case 1: distance to the nearer side wall at least 1.25·sqrt(kx/ky) times the longer distance from a well end to the end of the box | `side_wall_domain` |
| Case 2: L at least sqrt(ky/kx)·(0.5·a + 3·abs(x0 - a/2)) | `length_domain` |

The wall distance of 0.75·h·sqrt(kx/kz) is the authors'. The rest were chosen here from the measured
error. Without the last two conditions D was more than 50 % wrong in some boxes.
The limit of 2·a·sqrt(ky/kx) is there for another reason: in a longer, narrower box, equal inflow
along the well stops being a fair picture of a real well.

Each input must be a finite number above 0, or it is refused as `invalid_<field>`. A J outside
floating-point range is `productivity_range`. Refusals carry the field, value, unit and limit.

## How far to trust it

### Published wells

[Case file](cases/horizontal-well.json), from the PetroWiki page. Both wells are off-centre and
anisotropic, one in each case. The three former wells refused both.

| Well | Printed | Wellkit |
|---|---|---|
| Example 1, sR | 11.0 | 11.01 |
| Example 2, sR | 31.7 | 31.70 |
| Example 2, J in STB/D/psi | 25.6 | 25.57 |

The tolerance is half of the last printed digit. The page gives example 2 a thickness of 2,000 ft.
Its distances from the well to the base and the top, 50 and 150 ft, add up to 200 ft, and 200 ft
gives its answers. Wellkit uses 200 ft.

### Exact solution of the same conditions

`evaluation/evaluate_horizontal_well.py` integrates in time the exact solution of a line of equal
inflow in the sealed box. It shares no formula with the library. Error of J:

| Boxes | Least | 99 % of boxes | Most |
|---|---|---|---|
| Example 1 | +0.8 % | | |
| Example 2 | −3.2 % | | |
| 3000 drawn over the accepted range, L < b | −5.3 % | −3.4 % to +1.5 % | +2.8 % |
| The same, L = b | −0.1 % | −0.1 % to +0.1 % | +0.2 % |

**The worst boxes are rarer than a draw shows.** A search that climbs from random boxes to larger
errors ended at −9.8 % and +8.5 %: boxes over 100 scaled thicknesses wide, with the well at the limit
of the conditions above. The evaluation keeps one of each. These are the largest errors found, not a
proven bound.

The method has two steps, both inside those errors:

- From Case 1 to Case 2, J changes by up to 8 %, 2 % in the median. A box a little longer can
  therefore show a J that much higher.
- F jumps by 0.016 at x = 1, so in Case 1 J changes by up to about 3 % where 4·y0 + L = 2·b or
  4·y0 − L = 2·b. Example 1 sits on that point. Its mirror image differs by 1 %.

### A real well

A well with little friction is close to one pressure along its length, not to equal inflow. It then
delivers more than this J. Measured with the well cut in ten segments of free inflow at one pressure:

| Boxes | J of this method over J at one pressure |
|---|---|
| Example 1, example 2 | 0.96, 0.91 |
| 800 drawn over the accepted range, L < b | 0.98 in the median, above 0.79 in 95 %, 0.63 the lowest |
| The same, L = b | 1.00 |

### Forecast and fit

`forecast` and `fit` keep this J at constant bottomhole pressure. Over the same 800 boxes, the tank
declines at 0.87 to 1.57 times the true late rate of a well at one pressure, 1.21 in the median. The
draw does not hold the extremes. The ratio falls to 0.79 in the box of the largest error of J in
Case 2, a short well in a wide thin box. It rises towards 1.62 for a long thin box with the well one
third of the way across: two unequal halves drain at different rates, and the tank has only one.
A search from the extreme boxes of other draws found none outside 0.79 to 1.62. The onset of pseudo-steady flow
is not computed.

### The three former wells

900 wells drawn over the accepted ranges of the three former records give the same J with
`HorizontalWell`, within 1e-15 relative. Use their single permeability for the three axes. For
`HorizontalAnisotropic`, which had no ky, a well as long as the box does not depend on it: ky only
enters the limit L >= h·sqrt(ky/kz).

### Not included

Damage, gravity, friction in the well, a well not parallel to a side of the box, permeability axes
that are not those of the box, open boundaries, more than one well, flow before pseudo-steady state,
and more than one phase. Field error is not known: J holds for the properties and the box you give.

pyResToolbox 3.10.3 has no function for this well, so there was nothing to compare.

## Example

```python
from wellkit.reservoir import HorizontalWell, productivity

well = HorizontalWell(
    permeability_x_m2=1e-13, permeability_y_m2=1e-13, permeability_z_m2=2e-14,
    viscosity_pa_s=0.001, box_x_m=600, box_y_m=1200, thickness_m=60,
    well_length_m=300, well_radius_m=0.08, well_x_m=300, well_y_m=450, well_z_m=15,
)
result = productivity(well)
assert 30 < result.terms["restricted_entry_skin"] < 32
```
