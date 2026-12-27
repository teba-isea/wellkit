# Water influx from a finite radial aquifer: Fetkovich and Carter-Tracy

## Status and scope

`wellkit.finite_aquifer`, stable in Python and `wellkit.call`. It gives the cumulative water, in m3 at reservoir conditions, that a radial aquifer with a sealed outer circle gives a reservoir while the pressure at their boundary changes. The aquifer is homogeneous, horizontal, of constant thickness and holds a slightly compressible liquid. Not covered: an outer boundary at constant pressure, linear or bottom water drive, and any check that the aquifer has these properties. For an aquifer whose limit is not felt use [`reservoir.aquifer_influx`](pvt-aquifer-influx.md).

Both methods are approximations of the exact solution of van Everdingen and Hurst (1949). Their errors are measured below. Both published examples have synthetic or textbook data; no field measurement was compared.

## Sources

- Fetkovich, M. J. (1971). A simplified approach to water influx calculations: finite aquifer systems. *JPT* 23(7), 814-828, [DOI 10.2118/2603-PA](https://doi.org/10.2118/2603-PA). **Original not opened.**
- Carter, R. D. and Tracy, G. W. (1960). An improved method for calculating water influx. *Trans. AIME* 219, 415-417. **Original not opened.**
- Ahmed, T. *Reservoir Engineering Handbook*, chapter 10, Water influx. Read: the equations of both methods (10-34, 10-37 to 10-45) and Examples 10-9 and 10-10.
- van Everdingen, A. F. and Hurst, W. (1949). The application of the Laplace transformation to flow problems in reservoirs. *Trans. AIME* 186, 305-324: the sealed annulus and its Laplace transforms.
- Abate, J. and Valko, P. P. (2004). Multi-precision Laplace transform inversion. *Int. J. Numer. Methods Eng.* 60, 979-993: the fixed Talbot contour. Not opened; the inversion is checked against mpmath and Stehfest.

## Inputs

| Argument | Unit | Domain |
| --- | --- | --- |
| `times_s` | s since the start | first exactly 0, strictly increasing |
| `boundary_pressures_pa` | Pa, absolute, at the reservoir-aquifer boundary | one per time, at least 0 |
| `initial_pressure_pa` | Pa, absolute, of the aquifer at rest | at least 0 |
| `aquifer.permeability_m2` | m2 | above 0 |
| `aquifer.porosity`, `aquifer.circle_fraction` | fraction | above 0, at most 1 |
| `aquifer.viscosity_pa_s` | Pa s, water | above 0 |
| `aquifer.total_compressibility_per_pa` | 1/Pa, water plus rock | above 0 |
| `aquifer.thickness_m`, `aquifer.inner_radius_m` | m | above 0 |
| `aquifer.outer_radius_m` | m | above `inner_radius_m` |

Compressibility times the change from `initial_pressure_pa` must be at most 0.1, as for `reservoir.aquifer_influx`. The ratio `outer_radius_m / inner_radius_m`, here `R`, must be from 2.5 to 20 for Fetkovich and from 2.5 to 100 for Carter-Tracy. Below 2.5 the term `ln(R) - 3/4` approaches zero (it vanishes at R = 2.117); above the upper limits no error was measured for Fetkovich, and only early times for Carter-Tracy at 100. No argument has a default.

## Rules

With `r` the inner radius, `f` the open fraction, `t_D = k t / (phi mu c_t r^2)`:

```text
B  = 2 pi phi c_t h r^2 f                  [m3/Pa]
C  = B (R^2 - 1) / 2                       capacity, water per Pa of average pressure
J  = 2 pi k h f / (mu (ln(R) - 3/4))       [m3/s/Pa]
```

`J` in field units is 0.00708 k h f / (mu (ln R - 0.75)), Eq. 10-45 of the handbook. `C` is `c_t W_i f`, with `W_i` the water in the annulus.

**Fetkovich.** Over an interval of length `dt` the boundary is held at `p_b`, the mean of its two pressures. With `p_a` the average aquifer pressure before the interval:

```text
dW  = C (p_a - p_b) (1 - exp(-J dt / C))
p_a = p_initial - W / C
```

The book writes `W_ei / p_i` for `C`; the initial pressure cancels.

**Carter-Tracy.** With `dp_n = p_initial - p_n` the drop at the end of interval `n`, and `p_D`, `p'_D` the pressure and its slope at the inner radius of the sealed annulus under a unit constant rate at `t_Dn` (Eq. 10-34):

```text
W_n = W_(n-1) + (t_Dn - t_D(n-1)) (B dp_n - W_(n-1) p'_D) / (p_D - t_D(n-1) p'_D)
```

The textbook examples use the infinite aquifer's `p_D`. Here `p_D` is that of the sealed annulus, so a held drop fills to `C dp` and no further. Its Laplace transform, with `z = sqrt(s)`, is

```text
p_D(s) = [K1(Rz) I0(z) + I1(Rz) K0(z)] / [s z (I1(Rz) K1(z) - K1(Rz) I1(z))]
```

and `p'_D` is the inverse of `s p_D(s)`, both by the fixed Talbot contour with 32 points. Every time after 0 needs `t_D` from 0.01 to 1e6.

## Outputs

`FetkovichInflux`: `diagnostics` (`long_interval` when an interval exceeds one outer time, else empty), `aquifer`, `initial_pressure_pa`, `capacity_m3_per_pa`, `productivity_index_m3_s_pa`, `time_constant_s` (C/J) and `samples` with `time_s`, `time_d`, `time_over_outer_time` (`t_D / R^2`), `boundary_pressure_pa`, `average_aquifer_pressure_pa`, `cumulative_influx_m3`.

`CarterTracyInflux`: `aquifer`, `initial_pressure_pa`, `capacity_m3_per_pa`, `influx_constant_m3_per_pa` (B) and `samples` with `time_s`, `time_d`, `time_over_outer_time`, `boundary_pressure_pa`, `pressure_response_d`, `pressure_slope_d`, `cumulative_influx_m3`.

Negative influx is water returned to the aquifer. Volumes are at reservoir conditions.

## Rejections

| Code | Condition |
| --- | --- |
| `unsupported_aquifer` | `aquifer` is not a `FiniteRadialAquifer` |
| `invalid_aquifer` | a property outside its domain, or the outer radius not above the inner one |
| `invalid_time` | times that are not numbers, do not start at 0 or do not increase |
| `invalid_pressure` | a negative or non-numeric pressure, or a different number of pressures and times |
| `invalid_domain` | `R`, `t_D` or compressibility times pressure change outside its range |
| `model_range` | a scale or the influx outside floating-point range |

## Published cases

| Case | Printed | Wellkit |
| --- | --- | --- |
| Example 10-10, Fetkovich, four yearly steps, R = 5 (data of Dake, 1978) | 3.925, 13.540, 25.510, 37.971 MMbbl | within 0.1 % |
| Example 10-9, Carter-Tracy, four 6-month steps | 12,266 bbl at 6 months | within 0.5 % |
| Example 10-9, monthly steps, months 6, 12, 18, 24 | 7,057; 31,592; 81,579; 165,119 bbl | within 0.5 % |

The handbook's 6-month table has an arithmetic slip: its own second step gives 44,546 bbl, not 42,546, and the later values carry it. Wellkit matches the recursion redone without the slip within 0.5 %. Its data give B = 22.4 bbl/psi while the calculation uses 20.4; the tests reproduce 20.4 with the open fraction. Example 10-10 prints J = 116.5 with `ln(5)` in the formula, but the value is that of `ln(5) - 0.75`.

Carter-Tracy was also compared with `matbal.aquifer_influx` of pyrestoolbox (installed in a temporary environment, output only) on linear declines of 10 steps at R = 2.5, 5, 10 and 100: at most 0.0014 % apart.

## Errors against the exact solution

[`evaluation/evaluate_finite_aquifer.py`](../evaluation/evaluate_finite_aquifer.py) superposes the exact sealed solution, inverted by Stehfest's formula. It covers R = 2.5, 3, 4, 5, 7, 10, 14, 20, interval lengths of 0.05 to 1 outer times (`r_o^2 phi mu c_t / k`, that is `t_D / R^2`) and 20 intervals. Errors are absolute, percent, median and worst, grouped by the elapsed `time_over_outer_time`. "Step" is a pressure dropped at 0 and held, "ramp" a steady decline.

| History | Elapsed | Fetkovich | Carter-Tracy | Infinite aquifer | Tank that equalizes at once |
| --- | --- | --- | --- | --- | --- |
| step | below 0.3 | 12 / 73 | 11 / 22 | 0.2 / 9 | 255 / 1519 |
| step | 0.3 to 1 | 3.3 / 26 | 1.9 / 22 | 13 / 97 | 52 / 303 |
| step | 1 to 2.5 | 1.0 / 4.6 | 1.5 / 22 | 64 / 261 | 8 / 70 |
| step | 2.5 and more | 0.0 / 0.8 | 0.0 / 8 | 390 / 1862 | 0.0 / 13 |
| ramp | below 0.3 | 18 / 61 | 14 / 51 | 6 / 22 | 490 / 2694 |
| ramp | 0.3 to 1 | 7.0 / 46 | 0.5 / 48 | 5 / 45 | 143 / 618 |
| ramp | 1 to 2.5 | 2.9 / 38 | 0.6 / 35 | 27 / 129 | 52 / 188 |
| ramp | 2.5 and more | 0.7 / 11 | 0.0 / 4 | 195 / 1004 | 8.6 / 66 |

### Intervals longer than one outer time

The table above stops at intervals of 1 outer time. Nothing limits the interval, and Fetkovich's step with the mean pressure then fails on a changing pressure however late it is: on a steady decline it tends to `-1/(2n)` after `n` intervals. Measured at R = 2.5, 5, 10 and 20 with intervals of 2, 5 and 20 outer times, percent, lowest to highest:

| History | Fetkovich, 1 interval | Fetkovich, 4 | Carter-Tracy, 1 | Carter-Tracy, 4 |
| --- | --- | --- | --- | --- |
| steady decline | -50 to -22 | -12 to -4 | 0 to +19 | 0 to +0.3 |
| sudden drop, then held | 0 to +1 | 0 | -23 to -1 | -2 to 0 |
| decline over the first interval, then held | -50 to -22 | 0 | 0 to +19 | -1 to 0 |

So with a long interval use Carter-Tracy for a pressure that changes steadily, and Fetkovich for one that drops at once and holds. Fetkovich reports `long_interval`; the pressures at the ends do not say which of the two shapes happened.

What this means for use:

- Before `time_over_outer_time` of about 0.3 the sealed limit matters little and `reservoir.aquifer_influx` is better than either method.
- After about 1, with intervals of at most 1 outer time, the infinite aquifer is badly wrong and both methods are far closer.
- The worst cases are the first one or two intervals, whatever their length. Fetkovich ignores the transient. Carter-Tracy takes the pressure at the end of each interval, which gives too much water on a first interval of a decline. Halve the intervals and see whether the answer moves.
- With R = 100 and intervals of 0.001 outer times, Carter-Tracy errs by 18 % after the first interval of a step (39 % on a ramp) and by at most 5 % from the fifth.
- These errors leave out the uncertainty of the aquifer properties, usually the largest one.

The library's `p_D` differs from a Stehfest inversion by less than the Stehfest formula's own error (the script prints the largest difference), and from mpmath at the points of the case file by less than 1e-8.

## Cases and acceptance

[Case file](cases/finite-aquifer.json): the data of both examples, and `p_D`, `p'_D` and a steady-decline influx from mpmath, not from Wellkit. [Tests](../tests/test_finite_aquifer.py) use the public API and require the published totals, `p_D` against mpmath, the finite-volume solution of `reservoir.aquifer_response` and the late-time closed form, the closed form of Fetkovich for a held drop, the limit `C dp`, the error of each method on a steady decline, the `long_interval` diagnostic with the late-time closed form of a steady decline, and each rejection.
