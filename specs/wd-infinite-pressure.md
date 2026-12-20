# Cumulative Wd: pressure step, finite inner radius and infinite exterior

## One contract, status and primary reading

**Partial** delivery of «Dimensionless aquifer response (Wd) in the compared
cases». `wd-infinite-pressure/v1` defines only positive cumulative volume under a
unit pressure-drawdown step at a finite-radius circular boundary, with infinite
exterior medium and linear radial diffusion. It is not a general Pressure/Rate
family nor certification of its 13 cases. TODO.md, transient and other modules
remain untouched.

Source: A.F. van Everdingen and W. Hurst (1949), *The Application of the Laplace
Transformation to Flow Problems in Reservoirs*, T.P. 2732,
[complete TAMU original](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P620_12C/P620_12C_Final_Exam/P620_12C_Prob_01_ref_AIME_Trans_TP_2732_%28VEH%29_%28pdf%29.pdf).
PDF pp. 3 and 10 (printed 307 and 314) were visually inspected: step conditions,
Eqs. IV-1–4, Table I header and columns t, Q(t), P(t).
Q(t) is cumulative under constant terminal pressure; P(t) is pressure response to
constant terminal rate and is **not** interchanged with Q(t).

### Table discrepancies, without forced calibration

The PDF allows reading rows and normalization. To reproduce the comparison, open
PDF p. 10 (printed 314), Table I, upper-left three-column t/Q(t)/P(t) block; select
Q(t), not P(t), at dimensionless times {0.01, 0.1, 1, 10}. Resolve repetition quotes
and powers of ten against the t column. Compare visual readings with inversion of
VI-27 through mpmath, 60 digits and Stehfest degree 80, with
`F(s)=K1(sqrt(s))/(s**1.5*K0(sqrt(s)))`. Thus the comparison is identified without
distributing a transcription of its rows.

Over those four selectors, mean absolute deviation is 0.00581861115491 and RMS
deviation is 0.00830162134454. Maximum absolute is 0.01547830625312, at t=10, with
negative sign for equation minus table. Largest deviation relative to printed value
is approximately 5.13358%, at t=0.01. These are documentary comparison summaries,
**not acceptance tolerances nor gold**. Larger differences are not explained by the
last printed digit and are **not attributed to rounding alone**.

"Computation of P(t) and Q(t)", PDF pp. 12–13 (printed 316–317), Eqs. VI-33–39 and
the paragraph before "Limited Reservoirs" were also reviewed. The authors describe
Simpson integration, approximation `1-exp(-u²*t) ≈ u²*t` when u²*t<=0.02, Bessel/
logarithm simplifications near the origin and use of Bessel tables; they indicate
three significant figures for Table I. They are explicit calculation approximations,
but not an errata or quantitative explanation of truncation establishing the cause
of the discrepancies in this comparison. Additional search for errata or correction
did not locate it; this does not prove nonexistence. **The cause remains
unestablished.** The model is not corrected with factors, offsets or adjusted
tolerances to pass the table. Primary rows are not distributed in this spec,
fixtures or tests. The implementation represents the verified equation and physical
problem, **not exact reproduction of the printed table**.

## Exact convention and link to #83 gradient

Own derivation from diffusion and conservation. Let r=physical_r/r_i, with r_i
inner radius, and t_D=k*T/(phi*mu*c*r_i²). A positive pressure drop DeltaP at the
boundary defines u=(p_initial-p)/DeltaP:

```text
u_t = (r*u_r)_r/r, r>1
u(r,0)=0, u(1,t>0)=1, u(infinity,t)=0
q_D(t)=-u_r(1,t)
Wd(t)=Q(t)=integral_0^t q_D(s) ds
```

Integrating the PDE with weight r gives

```text
Wd(t) = integral_1^infinity u(r,t)*r dr, Wd(0)=0
dWd/dt = [r*u_r]_1^infinity = -u_r(1,t) = q_D(t)
Laplace[Wd](s) = K1(sqrt(s))/(s^(3/2)*K0(sqrt(s)))
```

Equation IV-4 fixes physical cumulative **at reservoir conditions**:

```text
W(T) = 2*pi*phi*c*h*r_i²*DeltaP*Wd(t_D)
```

Fractional phi, c in Pa^-1, h/r_i in m and DeltaP in Pa give W in m³. The article
expresses the result per unit thickness; here h is explicit.
The factor is 2*pi, not pi or 4*pi. There is no hidden B or surface conversion.
If surface volume is desired, B and its basis require another explicit contract.
This dimensionless API estimates none of those inputs.

q_D of #83 has the same normalized condition and sign; in the common part of its
domain, Q(b)−Q(a)=(b−a)*interval_mean(a,b). That identity is verified through
public APIs, without modifying or duplicating transient. #83 is not integrated
from zero: that module does not cover 0<t_D<1 and its rate is singular at zero.
Complete initial cumulative is computed by conservation, not discarded or replaced
by a rectangle with invented q_D(0).

## Numerical method independent of transient

The new module uses only standard library and imports neither transient, its Bessel
series, its quadrature nor a table. It solves diffusion with conservative finite
volumes in x=log(r):

```text
exp(2*x)*u_t = u_xx
almacenamiento de celda = integral_celda exp(2*x) dx
flujo entre centros = diferencia de u / DeltaX
Wd = suma(almacenamiento * u_celda)
```

Unit inner pressure imposed from the start, zero initial interior state and zero
drawdown at the distant numerical boundary. Truncation radius is chosen
1+16*sqrt(t_D): it is a **computational cut**, not a physical finite boundary.
It is compared with cut 1+32*sqrt(t_D). A closed or finite aquifer model is not
delivered; the contract is infinite exterior limit.

Advance uses time nodes T*(j/N)^4, two initial implicit-Euler half-steps and then
Crank–Nicolson. Initial q_D singularity is integrable: the method evolves storage
from Q(0)=0 without evaluating infinite rate. Own tridiagonal systems are solved,
without scipy.

Space and time are refined together, N=64,128,256,..., until change between two
cumulatives is <= relative_tolerance*Q_fine. Grid change is a convergence
diagnostic, **not a rigorous bound** of total error, exterior truncation or
rounding. The value is not Richardson-extrapolated nor fitted to a reference.
Insufficient budget fails without returning the last approximation as an accepted
response.

## API, domain and rejections

```python
from wellkit._kernels.pvt.wd_infinite_pressure import wd_infinite_pressure

assert wd_infinite_pressure(0).wd == 0
state = wd_infinite_pressure(3.7)
assert state.wd > 0 and state.relative_mesh_change <= 1e-4
print(state.wd, state.cells, state.relative_mesh_change)
# Volumen de yacimiento solo con todos los insumos suministrados:
from math import pi
phi, c, h, radius, drop = .2, 1e-9, 10., 100., 1e6  # SI explícito
volume_m3 = 2*pi*phi*c*h*radius**2*drop*state.wd
print(volume_m3)
```

`wd_infinite_pressure(t_d, *, relative_tolerance=1e-4, max_cells=2048)`:

- Dimensionless t_D: exact zero or [1e-8,1e6]. It does not extrapolate to negative
  times, interval (0,1e-8) or above verified domain.
- Exact finite Python int/float; no bool, subclasses, NaN, None or texts.
- `relative_tolerance` in [2e-5,1e-3], grid-change control.
- `max_cells`: one of 128,256,512,1024,2048. It also determines time budget.
  At small times the finest grid may be needed.
- Returns immutable `WdResponse`: time, cumulative `wd`, absolute change,
  `relative_mesh_change`, cells, actual steps performed and numerical radius.
  It does not return pressure P(t), initial rate or inferred physical parameters.

`WdError(ValueError).code`: `invalid_number`, `outside_time_domain`,
`invalid_tolerance`, `invalid_budget`, `numerical_failure`,
`mesh_not_converged`. Invalid controls also fail when querying t=0.
There is no persistent state, required files or partial results.

Explicit endpoint check with default budget `max_cells=2048`: t=0 returns exact
zero cumulative; t=1e-8 and t=1e6 converge with default controls and with both
admitted tolerance extremes. Cells consumed were:

| relative_tolerance | t=1e-8 | t=1e6 |
| --- | --- | --- |
| 1e-4 (default) | 1024 | 256 |
| 2e-5 | 2048 | 512 |
| 1e-3 | 256 | 128 |

No budget increase above default is needed at these extremes.
Reducing it to 128 fails with `mesh_not_converged` at both extremes at default
tolerance; for t=1e-8, it also fails at 1e-3. At tolerance 2e-5, t=1e-8 requires
2048 and t=1e6 requires 512. An admitted budget does not guarantee convergence
for every time/control; explicit failure remains part of the contract. Endpoint
checking does not prove uniform convergence over all intermediate reals.

## Synthetic oracles and acceptance

[Fixture](cases/wd-infinite-pressure.json): eleven own times not taken from the
primary comparison rows. References by another quadrature of accumulated spectral
solution VI-28, with scipy/Bessel and upper cuts 10000/20000.
The large-radius asymptotic term is subtracted from the integrand and its initial
contribution integrated exactly as 2*sqrt(t/pi); the rest converges as 1/u^4.
The discrepancy between cuts is kept. Production PDE is not used as expectation
nor #83 code reused.

Three initial times are also compared by inversion of the **accumulated** transform
K1/(s^(3/2)*K0), 80-digit mpmath, Stehfest degrees 80/96.
Documentary comparison at table times was also computed with this transform.
scipy and mpmath are external reference tools, not package or test dependencies.

Integral startup 2*sqrt(t_D/pi) as limit, zero cumulative, monotonicity, refinement,
budget failures and numeric controls are verified. The relation with #83 gradient
is compared only over its domain, using well-conditioned cumulative differences and
explicit intervals. No initial constant from a printed row is introduced.

Transform comparison uses relative tolerance 1e-4 for default control and 2e-5 in
refined cases. It is numerical acceptance for these cases and domain, not a uniform
proof over all reals nor reproduction of Table I's discrepant figures. Primary
comparison, scripts, captures, boundary sensitivity and installed results are kept
in `/workspace/evidence-wd-infinite-pressure/`; SHA/hash and commands in the PR.

## What is not certified

Only positive unit pressure-drawdown step, finite-radius circular inner boundary,
infinite exterior and constant properties in the linear equation. It does not
include finite outer boundary, imposed rate, P(t) response, Pressure/Rate histories,
multi-step superposition, the preceding 13 cases, variable PVT, gas/multiphase,
non-radial geometry, inverse fitting, external parity or field validation. The
discrepancy with some primary figures remains declared. The broad Wd item remains
partial and unmarked.
