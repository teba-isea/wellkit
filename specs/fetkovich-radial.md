# Verified transient radial public contract

## Status and scope

`wellkit.reservoir` provides the stable rate functions of a well at constant
bottomhole pressure for **0.01 <= t_D <= 1e6**.
Selection at t_D=1 is exclusively numerical: both bands solve the same
problem of imposed bottomhole pressure, finite well radius and infinite outer
boundary. It does not classify a physical regime nor detect when a field
satisfies its assumptions.

## Public contract (stable)

```python
from wellkit.reservoir import RadialScales, radial_mean_rate, radial_rate, radial_surface_rate

assert abs(radial_rate(.01).rate_d - 6.12891178495204) < 1e-8
assert abs(radial_rate(1).rate_d - .98377094169422) < 1e-8
scales = RadialScales(
    permeability_m2=1e-13, thickness_m=10, viscosity_pa_s=.001,
    porosity=.2, total_compressibility_per_pa=1e-9, well_radius_m=.1,
    initial_pressure_pa=2e7, bottomhole_pressure_pa=1e7,
    formation_volume_factor_m3_m3=1.2,
)
state = radial_surface_rate(.25*scales.time_scale_s, scales=scales)
```

One solution, three questions:

| Function | Question | Accepted range | Result |
| --- | --- | --- | --- |
| `radial_surface_rate(elapsed_s, *, scales)` | What does this well produce at this time, in surface m3/s? | t_D = `elapsed_s / scales.time_scale_s` in [0.01, 1e6] | `RadialSurfaceRate(elapsed_s, radial, surface_rate_m3_s)` |
| `radial_rate(time_d)` | What is the dimensionless type-curve value? | [0.01, 1e6] | `RadialRate(time_d, rate_d, ...)` |
| `radial_mean_rate(start_time_d, stop_time_d)` | What is the average over a period, for a produced volume? | 1 <= start < stop <= 1e6 | `RadialMeanRate(start_time_d, stop_time_d, mean_rate_d, ...)` |

All three take `relative_tolerance` (1e-10 to 1e-4, default 1e-8) and
`max_evaluations` (64 to 100000, default 20000), and report
`quadrature_error_estimate` and `evaluations`. The estimate covers quadrature
only. For t_D < 1 the early-time evaluator runs, from t_D = 1 the later one.

`RadialScales` is keyword-only: `permeability_m2`, `thickness_m`,
`viscosity_pa_s`, `porosity` (at most 1), `total_compressibility_per_pa`,
`well_radius_m`, `initial_pressure_pa`, `bottomhole_pressure_pa` (below the
initial pressure) and `formation_volume_factor_m3_m3`. All are positive, and
compressibility times drawdown is at most 0.1.

Rejections raise `wellkit.WellkitError` naming the field, the value, its unit
and the limit: `invalid_number`, `invalid_domain`, `invalid_interval`,
`invalid_tolerance`, `invalid_budget`, `invalid_scales`, `numeric_range`,
`quadrature_not_converged` and `bessel_not_converged`. There are no partial
results. Each function is also a `wellkit.call` operation, contract 1.

## Preserved model and units

The definition is that of normalized radial gradient at r_D=1, for homogeneous
slightly compressible liquid with constant k, mu, c_t and B:

```
qbar_D(s) = K1(sqrt(s))/(sqrt(s)*K0(sqrt(s)))
t_D = k*t/(phi*mu*c_t*r_w²)
q_surface_m3_s = 2*pi*k*h*(p_i-p_wf)/(mu*B) * q_D
```

Exactly the SI scales and requirements of absolute pressure, physical assumptions
and linearized drawdown of the previous interface are reused. PVT, radii or
pressures are not inferred. Changing evaluator does not change this radial
normalization.

Derivations, primary public sources (SPE4629, Van Everdingen–Hurst and DLMF),
Laplace inversion oracles, Bessel/tail controls and precision limits are
documented in the specs of
[the early band](fetkovich-early-radial.md) and
[the band from t_D=1](fetkovich-transient.md). This composition introduces no new
physical approximations or new integration core.

## Published evidence

- **Lohman (1972), USGS Professional Paper 708,
  [Table 7](https://pubs.usgs.gov/pp/0708/report.pdf), p. 24**, after Jacob and
  Lohman (1952): the function G(alpha), which is q_D at t_D = alpha. The tests
  use alpha = 0.01, 0.1, 1, 2, 5, 10, 20, 50, 100, 1e3, 1e4, 1e5 and 1e6 with a
  0.4 % relative tolerance. This is wider than print rounding: the integral was
  replaced by a summation and solved numerically (p. 23), and the table is the
  less exact side. An independent numerical
  Laplace inversion agrees with Wellkit within 2e-10 where the table differs by
  up to 0.3 %.
- **[van Everdingen and Hurst 1949](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P620_12C/P620_12C_Final_Exam/P620_12C_Prob_01_ref_AIME_Trans_TP_2732_%28VEH%29_%28pdf%29.pdf), Table I, p. 314**: the cumulative influx W_D printed at t_D = 1 and 20
  (1.570 and 12.29) gives a mean rate of 0.5642, which `radial_mean_rate(1, 20)`
  matches within 0.5 % (0.5659). Only the whole span is used. Between
  neighbouring rows the differences amplify the rounding and errors of the table,
  up to 2.9 %.
- **Lohman (1972), Table 8 and pp. 24-25, Artesia Heights flow test**: measured
  rates of one well, with T = 11.7 ft2/day, S = 1.5e-5, well radius 0.276 ft and
  drawdown 92.33 ft. `radial_surface_rate` stays within 7 % of the 19
  measurements. T and S were derived in the report from the same test by the
  straight-line method, so **this checks units and scale only. It is not a
  decimal check.**

## Measured numerical error

`evaluation/evaluate_radial_aquifer_precision.py` compares the installed
functions with a Talbot inversion of the Laplace solution using SciPy's Bessel
functions, at the default controls:

| Function | Range measured | Largest relative error |
| --- | --- | --- |
| `radial_rate` | t_D 0.01 to 1e6, 243 points | 1.5e-10 |
| `radial_mean_rate` | intervals from 1e-9 of the start to the whole of [1, 1e6], 33 | 4.2e-11 |
| `radial_surface_rate` | t_D 0.01 to 1e6, 43 | 4.1e-11 |

At the change of evaluator, t_D = 1, the step is 2e-16 at a relative tolerance of
1e-10. These errors are numerical. The physical uncertainty is that of the
inputs and of the assumptions: single-phase, slightly compressible, homogeneous
infinite reservoir, constant bottomhole pressure, no skin and no storage.

## Synthetic cases and acceptance

Tests use the independent synthetic oracles already incorporated by both bands.
The unified interface is compared with the early-band Laplace inversion anchors
and all points of the other band, including both global endpoints. Rate acceptance
tolerance 1e-8 relative.

The splice is verified at float neighbors of 1 and at 1±h, h=1e-3,1e-4,1e-5:
it is compared against both evaluators, decreasing difference and lateral slope
consistency are verified. At float neighbors, with tol=1e-10, absolute difference
less than 1e-10 is required. It is numerical evidence, not a uniform rigorous bound
nor proof of physical precision in a reservoir.

The mean is `radial_mean_rate`, **1<=start<stop<=1e6**. Volume conservation
on [1,10] is tested: mean by duration against partition [1,2]+[2,10], and against
Simpson of 256 subintervals applied to the unified instantaneous rate. Integral
comparison allows relative error 1e-8. In SI, multiplying that integral by
`time_scale_s*surface_rate_scale_m3_s` produces surface m3.
This control does not turn the test quadrature into a cumulative API.

Early means or means crossing 1 from below are rejected, because their lower
endpoint falls outside the previous contract. Band means are not silently summed
nor integration started from zero. Physical scaling of both bands is checked
against original APIs and SI expressions, varying k, drawdown, B and r_w at fixed
t_D. Extreme times and errors propagated by both branches are also tested.

Distribution validation installs wheel --no-deps in a clean venv and runs the
suite with Python -I and tests/fixtures copied outside the checkout. The PR records
exact head, digest and results. No test or runtime dependencies are added.

## Exclusions

0 < t_D < 0.01, the singular rate at zero, the initial cumulative, means with an
end below 1, a finite outer radius, skin and wellbore storage, multiphase or
variable PVT, pressure superposition, regime selection and transition to late
decline are not covered.
