# Fetkovich: transient radial flow at constant bottomhole pressure

> The public, stable names and error codes are those of the
> [unified contract](fetkovich-radial.md). This document describes the numerical
> evaluator.

## Status and scope

**Partial** delivery of «Fetkovich in transient regime». The verifiable domain of
finite well radius, infinite outer reservoir, constant bottomhole pressure and
**1 <= t_D <= 10^6** is implemented. The finite-outer-reservoir family and the
initial interval 0<t_D<1 are not completed. TODO.md and the late module remain
untouched. There is no fitting or regime inference.

Main source: M.J. Fetkovich, *Decline Curve Analysis Using Type Curves*,
SPE 4629, JPT June 1980, pp. 1065–1077,
[full TAMU original](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P648_17A/P648_17A_Lectures/20170412_P648_17A_Lec_18_SPE_004629_PA_%5BPDF%5D.pdf).
Eqs. 6–8 and Figs. 2–4 were inspected, PDF pp. 2–4 (JPT 1066–1068):
radial normalization and distinction between infinite and finite solutions.
Its curves are not digitized nor field data copied.

Additional primary mathematical basis: A.F. van Everdingen and W. Hurst,
*The Application of the Laplace Transformation to Flow Problems in Reservoirs*,
1949, T.P. 2732, [full TAMU original](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P620_12C/P620_12C_Final_Exam/P620_12C_Prob_01_ref_AIME_Trans_TP_2732_%28VEH%29_%28pdf%29.pdf),
pp. 313–314 (PDF 9–10), Eqs. VI-25–28: constant pressure condition and radial
gradient transform. The equation was read and its images inspected; no influx
table is used as if it were instantaneous rate.
The own Bessel series follow mathematical identities
[NIST DLMF 10.2.2](https://dlmf.nist.gov/10.2.E2) and
[10.8.2](https://dlmf.nist.gov/10.8.E2), without copying implementations.

## Physical problem and normalization

Homogeneous, isotropic, single-phase, slightly compressible radial medium, with
constant k, mu, c_t and B, positive thickness h and well radius r_w. Without
damage, well storage, fracture, gravity or bottomhole pressure variation.
Initial pressure is uniform p_i and at time zero p_wf<p_i is imposed.

With r_D=r/r_w, t_D=k*t/(phi*mu*c_t*r_w²) and
u=(p_i-p)/(p_i-p_wf), the problem is

```text
u_t = (r_D*u_r)_r / r_D,             r_D>1
u(r_D,0)=0, u(1,t_D)=1, u(infinity,t_D)=0
q_D(t_D) = -u_r(1,t_D)
```

It is flow toward a **circle of finite radius** r_D=1, not a line source at
r_D=0. The infinite domain is exterior; it does not mean zero well radius.
The solution contains no finite drainage radius or its closed or pressure-
maintained boundary. It does not compute when a real boundary would be felt.

Variables are Fetkovich's **radial q_D/t_D**, not the late decline variables
q_Dd=q/q_i and t_Dd=D_i*t. In SI:

```text
tau_s = phi*mu*c_t*r_w²/k
Qscale_surface_m3_s = 2*pi*k*h*(p_i-p_wf)/(mu*B)
t_D = elapsed_s/tau_s
q_surface_m3_s = Qscale_surface_m3_s * q_D
```

These scales derive directly from diffusion and Darcy. The article prints
rounded field constants 0.00634 and 141.3 in its Eqs. 7 and 6. The API uses
SI and 2*pi, without adjusting constants to force bitwise agreement with those
roundings. Labels and pressure condition are required in the contract; PVT, k,
radii or reserves are not inferred from a curve.

No Wd aquifer API is imported, evaluated or identified. The result is the
gradient/flow of **this** problem with imposed pressure, not pressure response to
imposed rate, nor automatic conversion from aquifer influx.

## Solution and numerical method

The normalized drawdown transform is K0(r_D*sqrt(s))/(s*K0(sqrt(s))).
Its gradient at the well directly gives

```text
Laplace[q_D](s) = K1(sqrt(s))/(sqrt(s)*K0(sqrt(s)))
q_D(t_D) = 4/pi² * integral_0^infinity
             exp(-u²*t_D) / (u*(J0(u)²+Y0(u)²)) du
```

The module integrates this spectral representation, without inverting a
line-source pressure or reciprocating an Ei function. The oracle instead uses
high-precision Laplace inversion: it does not share this quadrature or the
module's Bessel series.

Change u=exp(v), eliminating the integrand's logarithmic singularity.
Quadrature covers -24 <= v <= log(sqrt(45/t_D)). The lower tail is approximated
analytically through J0≈1, Y0≈2/pi*(log(u/2)+gamma):

```text
cola = 2/pi * atan(pi/(2*(24+log(2)-gamma)))
```

In the admitted domain, t_D*exp(-48)<=1.43e-15; omitted Bessel terms there are of
order exp(-48). The upper tail starts with exp(-45). They are explicit numerical
cuts, **not spatial boundaries**. Independent comparison uses other cuts and
another Bessel implementation. A rigorous total bound for all reals in the domain
is not promised.

J0 and Y0 are evaluated by their power series and harmonic numbers (u<=sqrt(45)).
Adaptive Simpson starts with 16 panels and subdivides with a global budget.
The result includes a **quadrature-only** error estimate; it is not a total bound
on series, tails or rounding. If the criterion is not met before the evaluation
or depth limit, it fails without returning partial rate.

## Inputs

The public API is `wellkit.reservoir.radial_rate` and
`wellkit.reservoir.radial_mean_rate`. The `fetkovich_transient` core implements
the following contract for dimensionless times starting at 1.

The parameter names below are those of the private core. The public functions
name them `time_d`, `start_time_d` and `stop_time_d`.

- `radial_rate(t_d, *, relative_tolerance=1e-8, max_evaluations=20000)` returns
  immutable `RadialRate(time_d,rate_d,quadrature_error_estimate,evaluations)`.
- `interval_mean(start_t_d,stop_t_d,...)` returns `RadialMeanRate` with the
  dimensionless **mean** rate, not instantaneous, over a positive interval. Both
  endpoints must belong to [1,10^6]. It integrates the factor
  exp(-start*u²)*(-expm1(-width*u²))/(width*u²), avoiding subtracting cumulatives.
- Time zero is the idealized pressure jump: instantaneous rate diverges as
  1/sqrt(pi*t_D). q_D(0)=1, zero or an invented epsilon is not delivered.
  Initial mean [0,t_D] is finite but is not implemented in this contract.
- The large logarithmic approximation 2/(log(4*t_D)-gamma) is used only as
  asymptotic comparison. It does not replace the finite-radius solution: at t_D=1
  it differs by more than a factor of two; even at 10^6 its relative error is
  ≈0.85%. It is not confused with the constant-rate pressure solution.

`relative_tolerance` in [1e-10,1e-4] is a numerical control, not physical
uncertainty. `max_evaluations` integer in [64,100000]. Exact finite Python
int/float numbers; bool, subclasses, texts, NaN and absence are rejected.

### Forward physical scaling

`RadialScales` receives all parameters by name. Units are k in m², h and r_w in
m, mu in Pa*s, phi as fraction, c_t in Pa^-1, absolute pressures in Pa and B in
reservoir volume per surface volume. All values positive, phi<=1 and p_i>p_wf.
The model assumes homogeneous infinite medium, one phase and constant pwf. The
additional envelope c_t*(p_i-p_wf)<=0.1 is a conservative decision of this
linearized contract, not a universal empirical domain attributed to the article.

It exposes `time_scale_s` and `surface_rate_scale_m3_s`. For physical rate use
`wellkit.reservoir.radial_surface_rate(elapsed_s, scales=scales)`.
`RadialSurfaceRate` keeps time, dimensionless result and surface rate m³/s. Unified
evaluation admits physical times giving t_D in [0.01,10^6].
There is no transition date, fitting, pressure superposition, implicit bbl/d
conversion or inversion to obtain k or PVT.

```python
from wellkit.reservoir import RadialScales, radial_mean_rate, radial_rate, radial_surface_rate
print(radial_rate(1).rate_d)             # 0.98377094169...
print(radial_mean_rate(1, 2).mean_rate_d)  # 0.87710695956...
scales = RadialScales(
    permeability_m2=1e-13, thickness_m=10, viscosity_pa_s=.001,
    porosity=.2, total_compressibility_per_pa=1e-9, well_radius_m=.1,
    initial_pressure_pa=2e7, bottomhole_pressure_pa=1e7,
    formation_volume_factor_m3_m3=1.2,
)
state = radial_surface_rate(100*scales.time_scale_s, scales=scales)
assert abs(state.radial.rate_d-.3455600042869674) < 1e-8
print(scales.time_scale_s, state.surface_rate_m3_s)
```

## Synthetic cases and acceptance

[Synthetic fixture](cases/fetkovich-transient.json) contains nine times,
four intervals and PDE checks. Rate values come from independent inversion of
K1/(sqrt(s)*K0) with mpmath, 80 digits and Stehfest degrees 80/96; for means the
flow antiderivative is inverted and endpoints are subtracted at high precision.
This is a mathematical oracle, not a Wd call.
mpmath is not required in the package or tests.

A second oracle solves u_t=exp(-2x)*u_xx, x=log(r_D), with finite differences,
unit inner pressure and a distant outer boundary at zero drawdown.
Grids 600/1200/2400, outer r_D 100/200, times 1/10/100: flow converges to the
infinite result (absolute error less than 1e-7 on the finest grid).
The far boundary is **only oracle truncation**, not an implemented finite
reservoir branch. The API does not replace a closed reservoir by this boundary.
The grid, scipy and mpmath are used only to generate external references.

Also 49 logarithmic points are compared with independent scipy/Bessel quadrature
and cuts -30/exp(-65), more demanding than production ones.
Installed tests verify literal references, refinement, mean additivity, interval
neighboring a float, physical scales, monotonicity, budget failures, invalid data
and separation from initial time/line source.
Acceptance relative error against references is 1e-8; it is not a demonstrated
uniform bound or experimental validation.

Rejections raise a `wellkit.WellkitError` with `code`, `field`, the value, its
unit and the limit; the codes are those of the
[unified contract](fetkovich-radial.md#public-contract-stable). There are no
partial results on failure.

The broad item remains partial: 0<t_D<1, initial mean, finite outer boundary,
well damage/storage, variable PVT/multiphase, variable radii, data fitting,
transition or junction to late are not delivered. The infinite radial limit does
not produce BDF by itself. Field or parity with another evaluator is not verified.
Delivery uses installed wheel without dependencies, tests and fixtures copied
outside the checkout and Python -I; SHA/hash and results in the delivery PR,
without a required workspace path.
