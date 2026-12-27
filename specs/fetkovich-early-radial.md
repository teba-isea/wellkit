# Early transient radial: verified positive threshold

> The public, stable names and error codes are those of the
> [unified contract](fetkovich-radial.md). This document describes the numerical
> evaluator.

## Status and scope

Separate interface `wellkit._kernels.pvt.fetkovich_early_radial` for instantaneous
rate in **0.01 <= t_D <= 1**. It changes neither #83, its API, rejections nor
domain 1<=t_D<=1e6. Both interfaces are compared at t_D=1; there is no automatic
selector. Coverage of all positive times is not claimed: **0<t_D<0.01 remains
open**.

The physical problem of [#83](fetkovich-transient.md) is kept: constant bottomhole
pressure after a step, finite well radius r_D=1 and infinite exterior, homogeneous
slightly compressible single-phase fluid, without well skin/storage or variable
PVT. The interface does not identify a field regime.

Primary sources consulted:

- [Fetkovich, SPE4629](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P648_17A/P648_17A_Lectures/20170412_P648_17A_Lec_18_SPE_004629_PA_%5BPDF%5D.pdf),
  JPT1980, Eqs. 6–8: radial normalization and imposed pressure.
- [Van Everdingen–Hurst 1949, TP2732](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P620_12C/P620_12C_Final_Exam/P620_12C_Prob_01_ref_AIME_Trans_TP_2732_%28VEH%29_%28pdf%29.pdf),
  Eqs. VI25–28, pp. 313–314: gradient transform for constant pressure.
- [DLMF 10.2.2](https://dlmf.nist.gov/10.2.E2),
  [10.8.2](https://dlmf.nist.gov/10.8.E2): J0/Y0 series;
  [10.40.2](https://dlmf.nist.gov/10.40.E2): K expansion for large argument.

No curves are digitized nor measured, private or vendor data used.

## Solution and singularity

The same flow of #83 is evaluated, not the reciprocal of a line-source pressure:

```
qbar_D(s) = K1(sqrt(s))/(sqrt(s)*K0(sqrt(s)))
q_D(t) = 4/pi² integral_0^infinity exp(-t*u²)/(u*(J0²+Y0²)) du
```

Dividing the K1/K0 expansions and applying the inverse of powers of s gives
`q_D(t) ~ 1/sqrt(pi*t) + 1/2 - sqrt(t)/(4*sqrt(pi)) + t/8 + O(t^1.5)`.
It is a mathematical derivation, not a fit. Ideal flow diverges as it approaches
zero. The expansion is used only for comparison, never as numerical replacement
or permission to evaluate below the threshold. At t=.01 the error of the first
four terms is approximately 2.11e-5 relative; the leading term alone lacks that
precision. No invented finite initial rate is returned.

## Core and numerical budget

Integration uses u=exp(v), v between −24 and log(sqrt(45/t)). The lower tail uses
the same analytic term of #83, with J0≈1 and Y0≈2/pi*(log(u/2)+gamma).
Here t*exp(−48)<=1.43e-21 and u²<=1.43e-21 in that tail. The upper tail is
truncated with exp(−45). Both are numerical cuts, not spatial boundaries.

The early interval carries u up to sqrt(4500)<68, where summing series in binary64
loses digits through cancellation. Therefore they are summed with **Decimal80**,
pi/gamma constants of more than 60 digits and a fixed local context independent
of the caller's Decimal context. Dominant terms are of order exp(68) (less than
10^30); ample guard digits remain before converting J/Y to float.
The sum ends with `abs(term)*(1+harmonic)<1e-65` after 40 terms, or fails upon
reaching 400. This and the limit u<68 motivate a conservative explicit threshold;
it is not widened by isolated coincidences outside the domain.

Adaptive Simpson starts with 16 panels, subdivides to depth 24 and uses a global
evaluation budget. `relative_tolerance` accepts 1e-10–1e-4; it is a numerical
control, not physical uncertainty. The total absolute panel target is tol/10
before the factor 4/pi². In this domain q_D>=0.98, so it is conservative relative
to the requested relative control.

The result reports **only a quadrature error estimate**. Series, tails and rounding
are not included in that field; no uniform rigorous bound is claimed. Acceptance
also relies on the independent oracle indicated below.
If the budget is exhausted, it fails without partial rate.

## Inputs

```
early_radial_rate(t_d, *, relative_tolerance=1e-8, max_evaluations=20000)
reservoir.radial_surface_rate(elapsed_s, *, scales, relative_tolerance=1e-8,
                              max_evaluations=20000)
```

The first returns the immutable `RadialRate` of #83: t_D, dimensionless q_D,
quadrature estimate and evaluations. The second requires public `RadialScales`
already validated by #83 and returns its `RadialSurfaceRate`. It reuses existing scales:

```
tau_s = phi*mu*c_t*r_w²/k
t_D = elapsed_s/tau_s
q_surface_m3_s = 2*pi*k*h*(p_i-p_wf)/(mu*B) * q_D
```

The public entry point `wellkit.reservoir.radial_surface_rate` chooses this core
for t_D<1. Physical parameters and pressure domain are those of #83; no PVT or
transition date is inferred. Permeability, thickness, drawdown, B and radius
scaling are verified separately at the same dimensionless time. There is no
implicit conversion of bbl/d, gauge pressure or field units.

Exact finite Python int/float types; bool and subclasses are not accepted. Budget
is an integer 64–100000. Rejection codes are those of the
[unified contract](fetkovich-radial.md#public-contract-stable).

```python
from wellkit._kernels.pvt.fetkovich_early_radial import early_radial_rate
assert abs(early_radial_rate(.01).rate_d - 6.12891178495) < 1e-8
```

## Synthetic cases and acceptance

The synthetic fixture separates oracle from implementation: Laplace inversion of
K1/(sqrt(s)*K0) with mpmath, without using the module's integrator or series.
It stores convergence controls by degree, an inclusive logarithmic grid,
independent comparison of J0²+Y0² and of the upper tail through scipy.
Stehfest degrees 24/32 (33/44 working digits) and 48 (66 digits) were used at
.01/.1/1. At the 13 logarithmic points, maximum 24/32 discrepancy was 2.40e-12
relative; 32/48 anchors differ by less than 3.27e-16. Against degree 32,
production with tol=1e-10 differs by less than 6.73e-15. The Bessel module was
compared at 501 points up to u=67.083: maximum relative error 3.78e-15 against
scipy. The tail contribution between exp(−45) and exp(−90) was less than 1.35e-20
on that grid. They are reproducible observations, not bounds for all reals.

External libraries are used only when generating evidence, not as dependencies or
requirements of installed tests. Values are synthetic mathematical values, not
production tables or Wd influx.

Asymptotic comparisons with times below the threshold are **only evidence of the
mathematical transform limit**. They are not permitted API evaluations and do not
close the initial gap. Rate acceptance tolerance is 1e-8 relative; refinement and
union with #83 are also compared. Tests include endpoints and float neighbors,
extreme physical times, rejections and pressure/scaling.

No mean rates, cumulative from zero, Wd, finite outer radius, superposition, regime
selector, fitting or coupling with late decline in this interface; the closed circle
and the match of data are in [fetkovich-type-curves](fetkovich-type-curves.md).
Field data or legacy parity are not verified.
Distribution is tested installed --no-deps in a clean venv with Python -I outside
the checkout; exact SHA, digest and counts are recorded in the PR.
