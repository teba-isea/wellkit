# Radial diffusion in an annulus with sealed exterior

## Independent contract and source

Two different linear problems on 1<r<R: fixed inner pressure produces
**dimensionless cumulative Wd**; fixed inner rate produces **dimensionless pressure
drawdown at r=1**. Impermeable exterior in both. They are not the same observable,
nor is one obtained by pointwise inversion of the other.

Public primary source: A.F. van Everdingen and W. Hurst (1949), *The Application
of the Laplace Transformation to Flow Problems in Reservoirs*, Transactions AIME
186, 305–324, [DOI 10.2118/949305-G](https://doi.org/10.2118/949305-G),
[readable public PDF](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P620_19C/P620_19C_Reading_Portfolio_%28Refs%29/12_SPE_949305-G_%28van_Everdingen_Hurst%29.pdf).
Definitions of sections II/IV, early VI limit, sealed boundary and VII transforms
were verified, and Tables II–III visually on printed pages 315–316.
VII-11–13, page 321, allow comparing the late solution of the rate mode.
Tables only receive the aggregate comparison indicated at the end; they are not
fixtures or fitting data.

Homogeneous slightly compressible single-phase radial medium, constant properties
and linear Darcy are assumed. No gravity, well storage/damage, PVT variation or
phase change. This delivery only covers the sealed annulus and the two declared
unit steps; it does not certify a general aquifer family.
It modifies no other modules, TODO, index, dependencies or infrastructure.

## Normalization and boundary conditions

Use a coherent dimensional system: inner radius a>0, outer radius Ra,
thickness h, k, mu, porosity phi and effective compressibility/storage c_t
positive constants. The client resolves those physical data; this API only
receives dimensionless r, R and t_D:

```
r=radio/a; R=radio_exterior/a
t_D=k*T/(phi*mu*c_t*a²)                 (sin factor 4)
u_t = (r*u_r)_r/r; u(r,0)=0; u_r(R,t)=0
```

**pressure_step**: u=(p_initial-p)/Delta_p, Delta_p>0 constant,
u(1,t>0)=1. The boundary jump at t=0 is not an initial mass:

```
Wd(t)=integral_1^R r*u(r,t)dr
Wd'(t)=-u_r(1,t)
W(T)=2*pi*phi*c_t*h*a²*Delta_p*Wd(t_D)
mean_drawdown_D=Wd/C; C=(R²-1)/2
```

W is reservoir-conditions volume on a fixed basis compatible with storage.
It is not stock-tank nor does it require an inferred volume factor.

**constant_rate**: constant total q>0 toward the well from T=0,
u=2*pi*k*h*(p_initial-p)/(q*mu), u_r(1,t)=-1:

```
P_D(t)=u(1,t)
integral_1^R r*u(r,t)dr=t_D
mean_drawdown_D=t_D/C
```

Factor 2*pi already accounts for the whole circumference; it is not multiplied
again by faces. Withdrawn volume is q*T; P_D is normalized pressure, not that
volume. The normalization is neither estimated nor adjusted with the tables. The
API does not convert units and cannot detect physical time mislabeled as t_D.

## Derived analytic controls

Conservation and the maximum principle give 0<=Wd<=C and Wd→C. In rate mode, the
mean rises exactly with slope 1/C=2/(R²-1). For the late regime write
u=t_D/C+v(r), with mean of v equal to zero:

```
A=R²-1
v'(r)=(r²-R²)/(A*r)
v(r)-v(1)=(r²-1)/(2*A)-(R²/A)*log(r)
I(R)=v(1)=R^4*log(R)/A²-(3*R²-1)/(4*A)
P_D(t_D)=t_D/C+I(R)+transitorios decrecientes
```

The test numerically integrates the logarithmic profile to check I(R),
independently of the closed expression. For time small relative to the outer
boundary scale, both observables have leading term 2*sqrt(t_D/pi). The next term
differs by mode: this limit is not an exact formula for finite times. Tests check
progressive approximation when reducing t_D to .001; there relative difference is
below 1.5%, including core numerical tolerance.

## Method and convergence criterion

Standard library, without external special functions. Finite volumes on uniform
radial-step annuli: center c_i, mass m_i=dr*c_i, conductance between centers
g_i=1/log(c_(i+1)/c_i). In fixed pressure, inner conductance 1/log(c_0) is added;
in fixed rate, a unit source is added, without conductance to a pressure reservoir.
At the exterior neither flow nor fixed pressure is added.

The symmetric matrix M^-1/2 L M^-1/2 is tridiagonal. Eigenvalues are located by
Sturm counts and bisection; they are refined by conservative flux shooting with
analytic derivative for Newton. Unreliable roots are rejected; normalized system
residual <=1e-7*max(1,lambda) is also required. Vectors are normalized with ring
mass. In rate mode the exact zero mode is separated; no division by a near-zero
eigenvalue.

```
presión: Wd=C-sum a_n*exp(-lambda_n*t), a_n>=0, sum a_n=C
caudal:  P_D=t/C+I_mesh-sum b_n*exp(-lambda_n*t), b_n>=0
```

I_mesh is obtained from the discrete steady solution with zero mean and
logarithmic reconstruction of the inner-cell average. It converges to I(R); the
continuous intercept or a table row is not forced in the discrete solution.
Its reconstruction has a half-cell mean jump at time zero on a finite grid; the
API defines exact initial zero and only evaluates positive times from .001,
subject to grid convergence.

The **discrete** spectrum tail is bounded by total positive weight multiplied by
exp(-lambda_next*t_min). The grid is refined 32,64,128,..., at most 1024 cells.
At least three levels are needed; at each sample, change between the last two
grids plus both tails must be <=atol+rtol*abs(response), and change must contract
(factor .6, with rounding margin .05 of tolerance). The fine grid is returned,
without extrapolation or clipping to a benchmark.

The tail is a mathematical bound for the exact discrete decomposition; it does not
include rounding of the spectral calculation. Grid change is an **observed
estimate**, not a rigorous continuous error bound. Diagnostics report both
separately. A universal number of physical digits is not guaranteed.
If tolerances or budgets are not satisfied, the whole call fails.

## Own API and numeric domain

```python
from wellkit._kernels.pvt.aquifer_finite_sealed import sealed_annulus_response

wd = sealed_annulus_response([0, .1, 1, 10], radius_ratio=2,
                             mode='pressure_step')
pd = sealed_annulus_response([0, .1, 1, 10], radius_ratio=2,
                             mode='constant_rate')
assert wd.quantity == 'cumulative_influx_D'
assert pd.quantity == 'pressure_drop_D'
assert wd.capacity_D == 1.5
for result in (wd, pd):
    print(result.quantity, result.cells, result.mesh_change_D)
    for row in result.samples:
        print(row.time_D, row.response_D, row.mean_drawdown_D)
```

R between 1.5 and 3 inclusive; t_D=0 or .001<=t_D<=100. It is an own verification
and numerical cost window, not a published empirical range. R→1, R→infinity are
not computed nor is the boundary changed to accept out-of-domain inputs.

atol=3e-5 and rtol=1e-5 by default; 1e-10<=atol<=1e-3 and 0<=rtol<=1e-3 admitted.
max_cells is 128/256/512/1024 (default 1024) and max_modes is an integer between
1 and 128 (default 128). An admissible tolerance may exceed budget capability:
that produces convergence error, not a response with pretended precision. No
extrapolation to positive time below the minimum.

Finite Python int/float numerical inputs, without bool, text, subclasses or implicit
conversions. Output rows and result are immutable. Order and repeats are kept,
without mutating the iterable; empty and all-zero times return analytic states
without grid. A missing or non-iterable iterable keeps Python TypeError.
quantity identifies the magnitude; response_D has that meaning and
mean_drawdown_D corresponds to the normalization of **its own mode**.
capacity_D and diagnostics rate_late_slope_D/rate_late_intercept_D describe the
annulus; the latter are from rate mode even when pressure is queried.
The spatial field and singular initial derivative are not exposed.

SealedAnnulusError(ValueError) exposes code:

| code | condition |
| --- | --- |
| invalid_radius_ratio / invalid_time | Invalid type or finiteness |
| radius_window / time_window | Outside declared window |
| unsupported_mode | Inner condition other than the two admitted ones |
| invalid_tolerance / invalid_budget | Inadmissible tolerance or budget |
| eigensystem_not_converged | Unreliable numeric root or vector |
| spectral_not_converged | Insufficient mode budget for tail |
| mesh_not_converged | Insufficient grid budget for criterion |

There is no null, partial result, conversion to another boundary, parameter
fitting, variable history, superposition, open aquifer or general case selection.

## Synthetic oracles and honest public comparison

[Independent synthetic fixture](cases/pvt-aquifer-finite-sealed.json): 24
references for R=1.5/2/3, t_D=.001/.1/1/10 and both modes, generated by Talbot
inversion of the Laplace transforms with mpmath already available as a research
tool; it is not a library/test dependency. With z=sqrt(s):

```
N=K1(R*z)*I0(z)+I1(R*z)*K0(z)
D=I1(R*z)*K1(z)-K1(R*z)*I1(z)
Pbar=N/(s*z*D); Wbar=D/(s*z*N)
Pbar*Wbar=1/s³                         (relación en Laplace, no en tiempo)
```

The module was not imported to generate references. Talbot degree 24, with
40 requested digits, was rounded to 16 significant figures without claiming
40-digit accuracy. Three degree-36 controls (pressure: R3/t.5 and R1.5/t.1;
rate: R3/t1) changed by less than 9e-17. Another resolution by independent
tridiagonal diagonalization checked refinements from 128 to 1024 cells against
inversion; both formulations converge to the same result. Maximum 1024
refinement error in those 24 cases is approximately 8.51e-6.

The [tests](../tests/test_pvt_aquifer_finite_sealed.py) use the public API,
Laplace oracles, capacity, slope/intercept, early limit, conservation by another
explicit time integration of fluxes, both mean-pressure types, order/repeats,
non-mutation and budget/domain errors. Explicit integration is a separate coarse-
grid conservation and consistency check, not the source of 16-digit references.

Visual comparison of Tables II–III: only selectors and aggregate differences are
kept; rows are not transcribed nor used as test expectations.
Comparison used an independent 2048-cell grid, without modifying scale:

| Table/mode | Selectors (R; times t_D) | Maximum absolute difference | RMS difference | Within half a unit of .001 |
| --- | --- | --- | --- | --- |
| II / pressure | 1.5: .05/.1/.2; 2: .1/.5/1; 3: .5/1/3 | .001327545 (R3,t.5) | .000602596 | 5 of 9 |
| III / rate | 1.5: .1/.3/.6; 2: .3/1/3; 3: .6/1/3 | .000498302 (R3,t1) | .000299400 | 9 of 9 |

Table II is not uniformly reproduced to the last printed digit: four selectors
exceed half a unit of .001, and maximum exceeds one unit. No undemonstrated cause
is attributed nor tolerance widened to hide it.
The core is grounded in conservation and independent PDE/Laplace agreement, not
tabular parity. That comparison limit remains explicitly open. Table III meets the
rounding threshold at indicated selectors, without claiming all its values or radii
are covered.

Delivery records SHA, wheel digest and installed suite in a clean venv with
Python -I outside the checkout. Field, nonlinearity, other boundaries, other
systems/Python or compatibility with other implementations are not verified.
