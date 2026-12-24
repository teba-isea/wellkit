# linear-waterflood

## Status and scope

The contract is stable, in Python and `wellkit.call`, and implemented as `waterflood.linear_waterflood`. Three limits remain. No measured flood above an oil to water viscosity ratio of 30.45 has checked it. Published criteria for a stable front disagree, so the recovery is an estimate only when the front passes both criteria named below, and an upper bound otherwise. The original papers of the method were not read.

It gives the front, breakthrough, recovery and water cut when water displaces oil along one homogeneous, horizontal, linear path. It has no layers, areal sweep, gravity, capillary pressure, free gas or correction for fingers. It recommends no injection.

## Inputs

- `relative_permeability`: 3 to 2000 `RelativePermeabilityPoint(water_saturation, water, oil)`. Water saturation is a fraction and increases. The water curve does not decrease and the oil curve does not increase. Both share one base permeability, and a value may not exceed 10.
- `relative_permeability_source`: `"measured"` or `"estimated"`. Required.
- `initial_water_saturation`: fraction. Water must be still there, so the row at or above it has zero water relative permeability.
- `free_gas_saturation`: fraction. Required, and only 0 is accepted.
- `oil_viscosity_cp`, `water_viscosity_cp`: at reservoir conditions. Their ratio is between 1e-3 and 1e7.
- `oil_volume_factor_bbl_per_stb`, `water_volume_factor_bbl_per_stb`: used only for the surface water cut.
- `oil_viscosity_relative_error`, `water_viscosity_relative_error`, `relative_permeability_ratio_relative_error`: fractions from 0 to 0.9. Required. The last is the error of the water to oil ratio of the curves.
- `pore_volumes_injected`: up to 1000 values above 0.

## Rules

Fractional flow without gravity or capillary pressure:

```text
fw = (krw/µw) / (krw/µw + kro/µo)
```

The front is the tangent to `fw` from `(Swi, 0)`, the steepest chord (Welge). With `Sf` its saturation, breakthrough comes at `Wb = (Sf - Swi) / fw(Sf)` pore volumes, and the oil recovered until then is the same volume.

After breakthrough, with `W` pore volumes injected, the outlet saturation `S2` has slope `dfw/dSw = 1/W`, and the average saturation is `S2 + W (1 - fw(S2))`. That point gives the least value of the expression over the curve, so the recovery is

```text
Np = min over S of [S - Swi + W (1 - fw(S))]
```

This form needs no numerical derivative, and it stays correct when the curve has more than one front. The recovered fraction is `Np / (1 - Swi)`, at constant pressure.

Relative permeabilities are linear between rows. In each interval `fw` is then a ratio of two linear functions and both tangents have a closed form. The interval between the last row with still water and the first with moving water is not interpolated. A straight line from zero there gives a front at the initial saturation, which is false. If the front lands on that first mobile row, the true front is at or below it, and the recovery is an upper bound.

The surface water cut is `1 / (1 + (Bw/Bo) (1/fw - 1))`.

Stability uses two ratios:

```text
Ms = (krw(Sf)/µw + kro(Sf)/µo) / (kro(Swi)/µo)
M  = (krw(1 - Sor)/µw) / (kro(Swi)/µo)
```

- `"unstable"`: `Ms > 1`, Hagoort's criterion. It holds for a homogeneous rock without gravity.
- `"disputed"`: `Ms ≤ 1` and `M > 1`, or `M` unknown because the table ends while oil flows. Maas et al. report experiments with an unstable front at `Ms < 1`, propose a stricter limit and say that no consensus exists.
- `"stable"`: both at 1 or less.

`recovery_reading` is `"estimate"` only for a stable front that the table resolves, and `"upper_bound"` otherwise. A front above either limit may finger, and fingers only lower the recovery, so the theory still bounds it from above.

Both criteria are disputed. Maas et al. call the end-point ratio too restrictive, because a flood may not cover the saturations up to the end point, and Hagoort's ratio in doubt, because of the floods above. They also say that their own criterion is necessary and not sufficient. It holds a front stable when `M ≤ α`, or when `Ms < Mα` with `Mα = (1 - α) / (1 - α/M)` and `0 < α < 1`. For `α < M < 1` that `Mα` is above 1, so a front with `Ms ≤ 1` and `M < 1` passes their criterion too. This last step is Wellkit's arithmetic on their equation 22, and `α` is not computed.

The three errors act on one factor of the mobility ratio, from `(1 - eo)/(1 + ew)·(1 - ek)` to `(1 + eo)/(1 - ew)·(1 + ek)`. Recovery falls as the factor rises, so its range is exact at the two ends. Water cut and `Ms` need not follow that order, so 33 values of the factor are swept. Stability is the worst of them.

A row behind the front more than 0.01 of water cut below the envelope of the other rows is reported in `later_fronts`. The limit is Wellkit's: values printed to three decimals move the water cut by less.

## Outputs

`LinearWaterflood` holds the front, its rows on each side, breakthrough, both ratios, stability, the reading, one `FloodPoint` per injected volume and warnings. Each number with a range is a `FloodEstimate(value, low, high)`. The range covers only the declared errors.

## Rejections

- `invalid_relative_permeability`: a row out of range, fewer than 3 rows, or no phase flowing at a row.
- `not_monotonic`: the saturations or either curve break their order.
- `invalid_relative_permeability_source`.
- `saturation_not_covered`: the table starts above the initial saturation, never lets water flow, or ends while oil flows and the front or a requested volume needs more.
- `mobile_initial_water`: the initial saturation is above the last row with still water. The tangent from a moving initial state is published, but no readable case prints its answer.
- `free_gas`.
- `invalid_flood`: any other number out of range.

## Cases and acceptance

[Cases](cases/linear-waterflood.json), with the reason for each tolerance:

| Case | Quantity | Printed | Wellkit |
| --- | --- | --- | --- |
| PERM 4-3, viscosity ratio 100, unstable | oil at breakthrough, `Ms` | 0.15, 1.40 | 0.148, 1.45 |
| PERM 4-3, viscosity ratio 10, disputed | oil at breakthrough, `Ms` | 0.35, 0.91 | 0.357, 0.96 |
| PERM 4-3, viscosity ratio 0.4, stable | oil at breakthrough, `Ms` | 0.60, 0.15 | 0.600, 0.15 |
| PERM 4-2 | front saturation, water cut | 0.46, 0.85 | 0.460, 0.839 |
| PERM 4-2 | oil after 0.46 to 16.3 pore volumes | 8 values | within 0.005 on 12 rows and 0.001 on 105 |
| PERM 4-2 | water cut at 8 outlet saturations | 0.8668 to 0.9992 | within 0.001 on 105 rows |
| OILANY, 2 cP | front, water cut, breakthrough | 0.535, 0.816, 0.349 | same digits |
| OILANY, 20 cP | front, water cut, breakthrough | 0.3625, 0.625, 0.180 | same digits |

The page prints `M` as 37.50, 3.75 and 0.15 for the three viscosity ratios. Only the last front passes both criteria, so only its recovery reads `"estimate"`.

Three values on the PERM page are not used as printed. In Example 4-3 it gives a water cut of 0.85 at the front of the second case, where its own table has 0.699. In Example 4-2 it prints the coefficient 1.00677, which misses its own table by up to 0.01. With 1.000677 the eleven rows and eight later water cuts agree to four decimals. The slopes it prints for those water cuts are up to 8 % away from the slope of the same equations, so the test takes the slope from the equations.

At a viscosity ratio of 100 the tangent is nearly flat: the page reads the front at 0.297 and Wellkit finds 0.281, between the same rows, while breakthrough agrees.

`evaluation/evaluate_linear_waterflood.py` also runs an explicit finite-volume flood with its own arithmetic. Its largest difference in recovery falls from 0.0036 pore volumes with 50 cells to 0.0011 with 200.

### Distance from measured floods

Miller (1983) flooded unconsolidated sand packs with water at oil to water viscosity ratios from 8.83 to 30.45. The report prints the measured breakthrough and the one that the theory infers from the later recovery of the same flood:

| Run | Viscosity ratio | Measured | Theory | Theory / measured |
| --- | --- | --- | --- | --- |
| 2/1 | 29.77 | 0.466 | 0.488 | 1.05 |
| 2/2 | 30.45 | 0.440 | 0.474 | 1.08 |
| 2/3 | 12.16 | 0.420 | 0.545 | 1.30 |
| 2/4 | 29.12 | 0.363 | 0.457 | 1.26 |
| 2/5 | 30.45 | 0.346 | 0.482 | 1.39 |
| 2/6 | 8.83 | 0.548 | 0.589 | 1.07 |
| 3/1 | 30.45 | 0.257 | 0.445 | 1.73 |
| 3/2 | 12.00 | 0.438 | 0.542 | 1.24 |
| 3/3 | 8.89 | 0.543 | 0.571 | 1.05 |
| 4/1 | 30.45 | 0.248 | 0.434 | 1.75 |
| 4/2 | 8.93 | 0.525 | 0.568 | 1.08 |

The four floods with stored curves all have an unstable front, with `Ms` between 1.80 and 3.31. The other seven have no stored curves, so their fronts were not classified, and no measurement here is known to check an `"estimate"`.

The theory is always late. The shortfall runs from 1.05 to 1.75 at almost the same viscosity ratio, so no correction is offered.

Curves from a flood reproduce that flood by construction. A test that does not is to take the curves of the cold flood, at a ratio of 30.45, and predict the hot flood of the same core. Breakthrough comes out 6.8 % late for run 3/3 and 8.6 % late for run 4/2. Later recovery is between 0.1 % low and 1.0 % high. The hot floods start with 1 to 1.5 % more water than the cold ones, which this comparison ignores.

## Sources and decisions

- PERM Inc., Fundamentals of Fluid Flow in Porous Media, chapter 4: [theory](https://perminc.com/resources/fundamentals-of-fluid-flow-in-porous-media/chapter-4-immiscible-displacement/buckley-leverett-theory/), [recovery](https://perminc.com/resources/fundamentals-of-fluid-flow-in-porous-media/chapter-4-immiscible-displacement/water-injection-oil-recovery-calculations/) and [mobility ratio](https://perminc.com/resources/fundamentals-of-fluid-flow-in-porous-media/chapter-4-immiscible-displacement/water-injection-oil-recovery-calculations/mobility-ratio-effect/). Read. It cites Dake (1978) and Green and Willhite (1998) for the examples.
- J. Kleppe, NTNU TPG4150, [Buckley-Leverett](https://www.ipt.ntnu.no/~kleppe/TPG4150/BL.pdf) and [Dykstra-Parsons](https://www.ipt.ntnu.no/~kleppe/TPG4150/dp.pdf) notes and exercises 4 to 6, from the Internet Archive. Read. The exercises print no answers.
- M. A. Miller (1983), [SGP-TR-64](https://pangea.stanford.edu/ERE/pdf/SGPreports/SGP-TR-064.pdf). Read in part: breakthrough, viscous fingering and Appendix J.
- J. G. Maas et al. (2022), [SCA2022-01](https://www.jgmaas.com/SCA/2022/SCA2022-01.pdf). Read.
- [OILANY](https://www.oilany.com/en/oilknowledge/buckley-leverett-theory.html). Read. It names no author, so it supports a numeric case and no formula.
- Not read: Buckley and Leverett (1942), Welge (1952), Hagoort (1974), Peters and Flock (1981), Dykstra and Parsons (1950), Stiles (1949). The first four are taken as the sources above report them.

Left out:

- Layers. No readable source prints a solved case. The Stanford report DOE/BC/14899-20, A study of Dykstra-Parsons curves ([OSTI 10115919](https://www.osti.gov/servlets/purl/10115919)) gives the Dykstra-Parsons equations and charts, but the closed form it prints disagrees with its charts. A worked example with printed answers would unlock it.
- Gravity in a dipping layer. The readable exercise prints no answer.
- The Peters and Flock number. It needs the rate, interfacial tension, core diameter and a wettability constant. Miller quotes its theoretical onset at 13.56 and an observed one near 110.

Open code checked on 2026-12-24 with `evaluation/compare_linear_waterflood.py`:

- pyResToolbox 3.10.3 (GPL-3.0, only called) has tables of relative permeability and no fractional flow. Its 25-row tables give the exact breakthrough within 0.1 % at a mobility ratio of 4, 1 % at 40 and 5 % at 400.
- pywaterflood 0.4.0 (BSD-2-Clause) has fractional flow with power laws that end at 1. Its slope at the exact front gives the same breakthrough to four decimals. Its front function returned the connate water saturation in every case tried, also in the example of its guide, which shows 0.405.
