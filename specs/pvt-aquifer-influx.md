# Water influx from an infinite radial aquifer under a pressure history

## Status and scope

`reservoir.aquifer_influx` is stable, also as a `wellkit.call` operation
(contract 1) and as JSON. It gives the cumulative water, in m³ at reservoir
conditions, that enters a circular reservoir while the pressure at the
reservoir-aquifer boundary changes. The aquifer is radial, homogeneous,
horizontal, of constant thickness and without an outer limit.

It is a numerical method in the terms of the
[stability policy](../docs/stability.md#promotion-to-stable): the original source
was read, one published solved case is reproduced with its difference explained,
and the error is measured against an independent inversion. The plateau rule is that
of the solved case, not a rule of this project.

Finite aquifers are out of scope. `reservoir.forecast` with `ConstantProductivity`
covers them in the pseudo-steady state (Fetkovich's method). The transient sealed
response of `aquifer_response` is not offered here because it stops at t_D = 100 and
at a radius ratio of 3. In the case below t_D = 100 is 101 days.

## Inputs

| Argument | Unit | Domain |
| --- | --- | --- |
| `times_s` | s since the start | first exactly 0, strictly increasing |
| `boundary_pressures_pa` | Pa, absolute | one per time, at least 0 |
| `initial_pressure_pa` | Pa, absolute | at least 0 |
| `aquifer.permeability_m2` | m² | above 0 |
| `aquifer.porosity` | fraction | above 0, at most 1 |
| `aquifer.viscosity_pa_s` | Pa·s, water | above 0 |
| `aquifer.total_compressibility_per_pa` | 1/Pa, water plus rock | above 0 |
| `aquifer.thickness_m` | m | above 0 |
| `aquifer.inner_radius_m` | m, reservoir radius | above 0 |
| `aquifer.circle_fraction` | open angle over 360° | above 0, at most 1 |

Every interval must be at least 1e-8 in t_D and the last time at most 1e6, the range
of the infinite response. Compressibility times the change from
`initial_pressure_pa` must be at most 0.1, the same limit as `RadialScales`: the
equation is that of a slightly compressible liquid. No argument has a default.

## Rules

With r the inner radius and f the open fraction:

```text
t_D = k t / (phi mu c_t r^2)
U   = 2 pi phi c_t h r^2 f                          [m3/Pa]
m_j = (p_(j-1) + p_j) / 2                           pressure held in interval j
d_1 = p_initial - m_1,   d_j = m_(j-1) - m_j        drop that starts at t_(j-1)
W(t_n) = U * sum_(j=1..n) d_j W_D(t_Dn - t_D(j-1))
```

The sum is Eq. IV-13 of van Everdingen and Hurst for a series of pressure plateaus.
Holding each interval at the mean of its two ends is the rule of the solved case
below. With p_0 = p_initial it gives its drops (p_initial - p_1)/2, (p_0 - p_2)/2,
(p_1 - p_3)/2. The paper leaves the plateaus to the user and asks for intervals as
short as the accuracy needs.

- A first boundary pressure below `initial_pressure_pa` is a sudden step at 0 s. A
  constant history below it is one step, whose response is that of
  `aquifer_response`.
- Equal pressures add no drop. Splitting a constant pressure into more times returns
  the same bits, and adding later times does not change earlier results.
- A pressure that rises gives negative drops. Water returns to the aquifer and the
  cumulative falls. It can be negative.

### Evaluating W_D

One solve of the infinite response takes about 0.09 s of processor time above
t_D = 0.1 and 1.5 s below 0.002. A history of n times needs up to n(n+1)/2 of them, so
W_D is not solved at each one:

- **From t_D = 10^(-4/3) = 0.0464 to 1e6:** the response is solved at fixed times, three
  per decade, and ln W_D is interpolated against ln t_D with the six nearest. The
  times are fixed, so W_D never depends on the rest of the request. At most 23 values
  are solved, once per process.
- **Up to t_D = 0.0464:** seven terms of the short-time series. The Laplace transform of
  W_D is K1(z)/(z^3 K0(z)) with z = sqrt(s) (paper, section VI). The expansion of K0
  and K1 for large z ([DLMF 10.40.2](https://dlmf.nist.gov/10.40.E2)) gives

```text
K1(z)/K0(z) = 1 + 1/(2z) - 1/(8z^2) + 1/(8z^3) - 25/(128z^4) + 13/(32z^5) - 1073/(1024z^6)
W_D = sum_(n=0..6) c_n t_D^((n+1)/2) / Gamma((n+3)/2)
```

  Its first term is the linear-flow limit 2 sqrt(t_D/pi) of the paper's Eq. VI-30.

## Outputs

`AquiferInflux(aquifer, initial_pressure_pa, influx_constant_m3_per_pa, samples)`.
Each `AquiferInfluxSample` has `time_s`, `time_d`, `boundary_pressure_pa` and
`cumulative_influx_m3`, one per input time. The first is 0.

## Rejections

`WellkitError` with `code` and `field`; range errors carry the value and the limit.

| Code | Condition |
| --- | --- |
| `unsupported_aquifer` | `aquifer` is not an `InfiniteRadialAquifer`, for example a `SealedAquifer`; the message names `reservoir.forecast` |
| `invalid_aquifer` | a property is not a finite number above 0, or a fraction is above 1 |
| `invalid_time` | times that are not numbers, do not start at 0 or do not increase |
| `invalid_pressure` | a negative or non-numeric pressure, or a different number of pressures and times |
| `invalid_domain` | t_D outside its range, or compressibility times pressure change above 0.1 |
| `model_range` | a scale or the influx outside floating-point range |

## Published case

[University of Mosul, Tutorial Lec. 8A](https://uomosul.edu.iq/science/wp-content/uploads/sites/12/2025/03/Tutorial-Lec-8A-.docx),
a worked example with text and images, both read. Aquifer: 100 md, porosity 0.2,
0.8 cP, 1e-6 1/psi, 25 ft, radius 2000 ft, full circle. Boundary pressure: 2500, 2490,
2472, 2444 and 2408 psi every 182.5 days. The reservoir column of its data table is
not used.

| Month | Tutorial, bbl | Wellkit, bbl | Difference |
| --- | --- | --- | --- |
| 6 | 7,798.56 | 7,774.10 | -0.31 % |
| 12 | 35,691.75 | 35,571.99 | -0.34 % |
| 18 | 94,154.68 | 93,829.18 | -0.35 % |
| 24 | 193,088.47 | 192,402.90 | -0.36 % |

The difference has two causes:

1. **The table of W_D that the tutorial reads.** It prints 69.512 at t_D = 180 and
   71.09 at 185. Inversion gives 69.324 and 70.899, so the printed table is 0.27 % high
   there. The interpolation between rows is not the cause. Its four readings, 69.638,
   123.69, 174 and 222.14, are 0.24 to 0.30 % above the inversion.
2. **The rounded constant.** It uses 22.4 bbl/psi. Its own formula gives 22.38, which
   is 0.08 % lower.

With its own readings and constant the superposition returns its totals within
0.012 %. The rest is arithmetic in the tutorial: 22.4 × 5 × 69.638 is 7,799.46, not
7,798.56, and 22.4 × 5 × 222.14 is 24,879.68, not 24,880.46.

## Time step

For a pressure that falls linearly the exact influx is the integral of W_D (paper,
Eq. IV-14). The plateau rule replaces that integral by the trapezoid rule. W_D is
concave, so a steady decline gives too little water. Error against the exact value for
ten years of steady decline:

| Interval | First interval | 2 years | 10 years |
| --- | --- | --- | --- |
| t_D = 30 a month: 12 months | -8.9 % | -2.8 % | -0.17 % |
| 6 months | -9.8 % | -0.95 % | -0.05 % |
| 3 months | -10.9 % | -0.32 % | -0.02 % |
| 1 month | -12.9 % | -0.06 % | -0.002 % |
| t_D = 0.01 a month: 12 months | -22.6 % | -8.3 % | -0.70 % |
| 6 months | -23.2 % | -3.1 % | -0.25 % |
| 3 months | -23.7 % | -1.1 % | -0.09 % |
| 1 month | -24.2 % | -0.22 % | -0.02 % |

The first interval approaches -25 % at small t_D, where W_D grows as the square root of
time. The error depends on the number of intervals since the pressure began to move, not
on their length alone. A history that turns sharply late has the same error again on
the new part. In the published case, joining the pressures by straight lines with ten
times as many points raises the influx by 10.6 % at month 6 and 1.7 % at month 24. That
is far more than the difference from the tutorial.

## Numerical error and cost

Measured by `evaluation/evaluate_aquifer_influx.py` against the Talbot inversion of
`evaluation/evaluate_radial_aquifer_precision.py`:

- One step, 3,004 times from t_D = 1e-8 to 1e6 with both ends: 3.3e-5 relative. Almost all
  of it is the error of the underlying response.
- Jump at t_D = 0.0464, where the series gives way to the interpolation: 7.5e-6 relative.
- One step against `aquifer_response`, 63 times from t_D = 1e-5 to 1e6: 3.0e-5 relative. Both
  carry their own error, so they agree within it and not bit for bit.
- Twelve histories of 120 months, smooth and with random changes: 2.3e-5 of the sum of
  the absolute contributions |d_j| W_D. When a recovery cancels most of the influx, the
  error relative to the total is larger.
- Ten years of calendar months at the scale of the published case: 1.0 s of processor
  time on the first call and 0.02 s after it, 12 values of W_D solved. On a
  shared, overloaded Mac the first call took 2.7 to 4.7 s on the clock.

## What the result does not say

- Whether the outer limit has been felt. A sealed aquifer with an outer radius R times
  the inner one has taken in 1 % less than the infinite one from t_D = 0.22 R² (R = 5),
  0.29 R² (R = 10) and 0.35 R² (R = 20). After that this function gives too much water.
- Influx from below or from a linear aquifer.
- The pressure at the original boundary, which the user supplies. The average reservoir
  pressure is another quantity.
- The uncertainty of the aquifer properties, which is usually the largest one.
- Surface volumes. No water formation volume factor is applied.

## Cases and acceptance

[Case file](cases/pvt-aquifer-influx.json): the printed data of the tutorial and
expected values from the inversion, not from Wellkit.
[Tests](../tests/test_aquifer_influx.py) use only the public API and require:

- the four totals of the inversion within 4e-5, and those of the tutorial with a
  difference between -0.37 % and -0.30 %;
- one step within 4e-5 of the inversion at ten times, and of `aquifer_response`;
- identical results after splitting a constant pressure;
- the exact influx of a steady decline, approached as the interval shortens;
- each rejection above.

## Sources and decisions

- A. F. van Everdingen and W. Hurst (1949), *The Application of the Laplace
  Transformation to Flow Problems in Reservoirs*, T.P. 2732,
  [DOI](https://doi.org/10.2118/949305-G),
  [scan](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P620_12C/P620_12C_Final_Exam/P620_12C_Prob_01_ref_AIME_Trans_TP_2732_%28VEH%29_%28pdf%29.pdf):
  "Superposition Theorem", printed pages 308 and 309, Eqs. IV-13 and IV-14.
- The response W_D, its normalization and its published tables are in the
  [aquifer contract](pvt-aquifer-coverage-contract.md).
- Decisions of this project: the initial pressure is a separate argument, so that a
  sudden step can be written; the lattice and the series that evaluate W_D; the limit
  of 0.1 on compressibility times pressure change.
