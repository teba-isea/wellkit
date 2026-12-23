# Radial pressure at constant rate: finite radius, infinite exterior

## Status and scope

Contract `pvt-aquifer-rate-pressure/v1`: **dimensionless pressure response** at
inner boundary rD=1 to unit constant extraction. It is not volumetric Wd or
cumulative volume at imposed pressure; it neither changes nor imports that
calculation. The numerical core uses no published data or tables. Only new own files, without
references to
historical files, TODO, dependencies or infrastructure.

## Sources and decisions

A. F. van Everdingen and W. Hurst (1949), *The Application of the Laplace Transformation to Flow Problems in Reservoirs*, T.P.2732, [DOI](https://doi.org/10.2118/949305-G), [complete TAMU PDF, 20 pages](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P620_12C/P620_12C_Final_Exam/P620_12C_Prob_01_ref_AIME_Trans_TP_2732_%28VEH%29_%28pdf%29.pdf). SHA256 of the reviewed PDF: `322a7846582e037878c5b5891ce5e1982d9f2a879d130e41f7b74313101a6020`. Visual inspection of printed pages 306,308,311–313: II-4, IV-10/11, condition and transform VI-3/4, limits VI-7/15 and solution VI-24. The full publication was downloaded. The rows of its Table I used as test expectations are listed in the [coverage contract](pvt-aquifer-coverage-contract.md#published-evidence).

The source prescribes gradient −1 at unit radius for constant rate and computes
pressure drawdown, initially zero. Its IV-11 uses rate per thickness; including h
gives Δp=qμ pD/(2πkh). II-4 fixes dimensionless time through diffusivity and inner
radius. VI-4 gives the Laplace solution for finite radius; VI-24 its real integral
at the boundary. The latter is implemented, without replacing finite radius by a
point sink nor the Neumann problem by a fixed-pressure problem.

Explicit derivation/convention, in coherent SI units:

```text
rD = r/rb
alpha = k/(phi*mu*c)                       [m²/s]
tD = alpha*T/rb²                          [1]
pD = 2*pi*k*h*(pi_initial-p_boundary)/(q*mu) [1]
```

k[m²], h/rb[m], T[s], μ[Pa*s], c[1/Pa], φ[1], q[m³/s] **at reservoir conditions**,
not standard rate without conversion. c is the model's constant compressible
storage; the original derivation considers slightly compressible liquid and fixed
porosity. Incorporating rock compressibility would require declaring the appropriate
effective storage; the API does not select it. q>0 means extraction toward the
boundary: pD>0 is drawdown, not absolute pressure nor increase from injection.
The API does not receive or convert these physical parameters; the caller must
build tD coherently. Bg, B, salinity, initial pressure or field properties are not
inferred.

Problem defined by this contract:

```text
pD_t = pD_rr + pD_r/rD, rD >= 1
at time 0: pD=0; pD(rD -> ∞,tD)=0
pD_r(1,tD)=-1, for tD>0
salida: pD(1,tD)
```

Homogeneous, isotropic, single-phase and linear; constant finite inner radius,
without skin, well storage, closed/finite exterior, fractures or annulus unloading.
It does not solve rD>1 profiles, schedules or superposition, field fitting or
parameter inversion. Response under imposed pressure requires another boundary
problem; it is not obtained by taking 1/pD(tD).

## Inputs

```python
from wellkit._kernels.pvt.aquifer_rate_pressure import constant_rate_pressure_dimensionless

initial = constant_rate_pressure_dimensionless(0)  # 0.0
pressure_d = constant_rate_pressure_dimensionless(1)  # aproximadamente 0.8021451666033
```

Finite int/float input, excluding bool. Accepts exactly **tD=0**, or
**1e-4<=tD<=1e3**. Returns a dimensionless float, positive for tD>0. All
0<tD<1e-4 and tD>1e3 are rejected, without extrapolation or saturation.
The rejection is a `wellkit.WellkitError` that includes `code` and
`field='times_d'`: `invalid_number`,
`invalid_domain`. The domain is an own verified numerical decision, not an empirical
calibration range. Acceptance target relative **2e-9** on compared points;
not a rigorous error interval for all real inputs.

## Algorithm without SciPy/mpmath at runtime

Transform defining the independent oracle, with Laplace s:

```text
F(s)=K0(sqrt(s))/(s*sqrt(s)*K1(sqrt(s)))
```

Implemented integral:

```text
pD(t)=4/pi² * integral_0^infinity [(1-exp(-t*u²))/(u³*(J1(u)²+Y1(u)²))] du
```

Change y=ln(u); composite Simpson integration on −28<=y<=28, 4096 even panels;
`-expm1(-t*u²)` avoids numerator cancellation. The dominant upper tail
`(2/pi)*exp(-28)` is added. The omitted lower tail is of order `(t/2)*exp(-56)`;
the next upper correction is of order exp(-84). These asymptotic estimates do not
replace a rigorous bound of the complete error.

J1/Y1 are computed by own mathematical series up to u=14. J1: initial term u/2,
recurrence a_k/a_(k−1)=−u²/[4k(k+1)]. Y1 is expressed with log(u/2), Euler constant
and harmonic numbers H_k+H_(k+1). Mathematical references
[NIST DLMF 10.8.1](https://dlmf.nist.gov/10.8.E1) and
[10.2.2](https://dlmf.nist.gov/10.2.E2); sums with `math.fsum`, absolute term
cutoff 1e-18, maximum 90 terms counting the initial one. No approximants, fitted
coefficients or vendor implementations were copied.

For u>14 Hankel coefficients are generated [DLMF 10.17.1/3/4](https://dlmf.nist.gov/10.17):
a_n/a_(n−1)=[4−(2n−1)²]/(8n). Alternating even/odd P/Q are built;
J1²+Y1²=2(P²+Q²)/(πu), phase cancelling. It is truncated before asymptotic growth
or at term<1e-18, maximum 199 terms. This is a bounded numerical approximation for
the indicated private use, not a general Bessel API. Up to three immutable grids
generated by formulas are cached; response does not depend on call order.

## Synthetic cases and acceptance

[Synthetic fixture](cases/pvt-aquifer-rate-pressure.json): 29 values tD=10^(-4+i/4), i=0..28, obtained **from the equations**, not published tables. F(s)
was inverted with mpmath 1.3.0, 35 digits, de Hoog degree 24; eight times
(i multiple of 4) were repeated with degree 32. Reproducible procedure outside runtime:

```python
import mpmath as mp
mp.mp.dps = 35
F = lambda s: mp.besselk(0, mp.sqrt(s))/(s*mp.sqrt(s)*mp.besselk(1, mp.sqrt(s)))
reference = mp.invertlaplace(F, mp.mpf(tD), method='dehoog', degree=24)
```

As second comparison SciPy Bessel and adaptive `quad` over the transformed integral
were used, abs/rel tolerances 2e-12, split at ln(14), same upper tail; versions are
recorded in the fixture. Those libraries were only used to generate/compare
references; they are not runtime or distributed-test dependencies. Ten additional
synthetic J1²+Y1² values, generated with mpmath, compare both sides of the u=14
switch.

Maximum relative values observed in generation:

| Comparison | Maximum |
| --- | ---: |
| Runtime vs independent Laplace inversion, 29 times | 3.649e-13 |
| Integral with independent Bessel/quadrature vs Laplace, 29 | 8.179e-14 |
| Simpson 4096→8192 panels, 29 | 5.811e-14 |
| Laplace degree 24→32, eight | 5.700e-23 |

They are observed errors of the mathematical model, without laboratory or field
accuracy. The figure from an earlier investigation is not attributed to this
implementation.

[Public test](../tests/test_pvt_aquifer_rate_pressure.py): accepts fixture with
tolerance 2e-9; positivity and monotonicity at 141 times; zero and domain limits;
refinement 8192/16384; early planar limit `2*sqrt(t/pi)` and late logarithmic
`.5*(ln(4t)−gamma)` with asymptotic tolerances, without using them as general
replacement.

Independent PDE verification without Bessel: annular finite volumes, masses
`(r_hi²−r_lo²)/2`, conductances `1/ln(r_c,next/r_c)`, unit inner flux, implicit
Euler and Thomas. Exterior truncated at `1+15*sqrt(tD)` with zero drawdown; times
.01/1/100. Joint refinements (cells,steps)=(100,400),(200,800),(400,1600) reduce
maximum relative errors approximately .003410→.001709→.000856. The test requires
reduction and fine error<.001; it does not confuse that truncated approximation with
the algorithm's mathematical infinite exterior.

Wheel and suite are verified in clean Python3.11 and3.12 venvs with --no-deps
installation, Python -I outside the checkout; exact SHA/digest and results in PR.
No Wd item is closed or modified and multiphase flow or field use is not promised.
