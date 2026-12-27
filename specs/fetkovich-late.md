# Fetkovich: late decline branch declared BDF

## Status and scope

This contract covers the late branch alone: evaluation, integration, scaling by
matching point and rate fitting with **fixed b**. It does not select or estimate
the family and does not identify physical scales. The match of transient and
depletion data together is in [fetkovich-type-curves](fetkovich-type-curves.md).

M.J. Fetkovich, *Decline Curve Analysis Using Type Curves*, SPE 4629, JPT,
June 1980, pp. 1065–1077. The
[full original hosted at TAMU](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P648_17A/P648_17A_Lectures/20170412_P648_17A_Lec_18_SPE_004629_PA_%5BPDF%5D.pdf)
was downloaded. Pages 1066–1068 and 1071 (PDF pp. 2–4 and 7) were visually
inspected, besides text and nomenclature. No curves digitized nor field cases,
figures, code or external data copied. The fixture is synthetic and independent.

Equations 1–5 and Fig. 1: Arps family, `0 <= b <= 1`, with
`q_Dd=q/q_i`, `t_Dd=D_i*t`. Equations 9–22, Fig. 3 and Fig. 4 discussion:
the finite homogeneous slightly compressible model at constant bottomhole
pressure converges to the exponential depletion branch. It does not follow that
every branch with b>0 is a single-phase solution of that geometry. The API
distinguishes two bases:

- `single_phase_constant_pwf`: exponential branch, requires b=0. The caller states
  BDF regime and suitability of constant productivity/storage.
- `empirical_arps_bdf`: empirical late family b in [0,1], declared by the caller.
  It infers neither mechanism, dissolved gas nor backpressure exponent.

The complete type curves, with the closed-circle transients of Figs. 2–4, are in
[fetkovich-type-curves](fetkovich-type-curves.md). This contract does not use them.
`r_e/r_w`, transition time or regime are not estimated from data.
`bdf_since` is a caller statement, never a fitting result.

## Scales, origin and domain

Public inputs are `wellkit.decline.late_from_match` and
`wellkit.decline.fit_late` with `RateTimeFixedB`.

`LateBDF(origin, bdf_since, rate_scale_bbl_day, decline_scale_per_day, b, basis)`:

- Dates exactly `datetime.date`, without datetime or implicit conversion.
- `origin` is the mathematical origin of the decline curve; it is not a radial
  origin `t_D`, inferred production start or necessarily the beginning of BDF.
  `bdf_since >= origin`; evaluating/integrating before that date is forbidden.
- `rate_scale_bbl_day = q_i > 0`: instantaneous surface oil rate in bbl/day
  extrapolated mathematically to the declared origin.
- `decline_scale_per_day = D_i > 0`: initial nominal decline per day;
  not effective, percentage, time constant or later local decline.
- b is dimensionless in [0,1], without automatic selection. `basis` is required.
- Numbers: finite exact Python int/float; no bool, subclasses, None or texts.

With `elapsed=(at-origin).days`, the family is

```text
t_Dd = D_i * elapsed
q_Dd = exp(-t_Dd)                         b=0
q_Dd = (1 + b*t_Dd)^(-1/b)               0<b<=1
q(at) = q_i * q_Dd
```

`dimensionless(at)` returns `(t_Dd,q_Dd)`. log1p and the continuous limit at zero
are used. `rate(at)` and `volume(start,stop)` delegate to the public `Arps` API,
without reimplementing its calendar integration.
The integral covers [start,stop) and returns bbl; stop must be after start.
A monthly volume is not fitted as if it were instantaneous rate.
The contract rejects non-representable scales and positive production that
underflows to zero; it does not interpret those failures as physical cutoff.

### Explicit matching point

`wellkit.decline.late_from_match` requires origin, bdf_since, at, rate_bbl_day,
t_dd, q_dd, b and basis.
The point must be in BDF and after origin, with positive rate, t_dd and q_dd.
It checks q_dd against the chosen family (relative tolerance 1e-10, absolute 0).
It does not choose a point or estimate b. It returns the two scales:

```text
q_i = rate_bbl_day / q_dd
D_i = t_dd / (at-origin).days
```

A single match provides scales **conditioned** on b and declared origins; it does
not identify the family nor prove the history is in BDF.
The tolerance admits numerical rounding, not arbitrary graphical reading.

### Difference from physical parameters and radial variables

In the original, `q_D` of Eq. 6 and `t_D` of Eq. 7 include k, h, mu, B, phi,
c_t, r_w and pressures. Eqs. 20–22 relate those radial variables to q_Dd/t_Dd
using `r_e/r_w`. They are not interchangeable: these APIs do not receive q_D/t_D.
They include no hidden radii, permeability, porosity or PVT properties.

For the single-phase example, the caller supplies S (bbl/psi), J (bbl/day/psi),
p_i and p_wf absolute (psia). From linear storage and constant productivity:

```text
S * dp/dt = -J * (p-p_wf)
q_i = J * (p_i-p_wf),  D_i = J/S
q(t) = J*(p_i-p_wf)*exp(-J*t/S)
```

This corresponds to Eqs. 9–16 with `N_pi=S*p_i` and
`(q_i)_max=J*p_i`. `N_pi` in the article is idealized cumulative production to
zero pressure, not a universal estimate of recoverable reserves.
`q_i/D_i=S*(p_i-p_wf)` depends on those assumptions and is not delivered as
reserves. The example **supplies** S/J/p_i/p_wf: it does not deduce them from
fitted scales. Inferring k or drainage volume would require independent geometry,
properties and pressure, plus its own contract and validation. That inversion is
outside the module. This tank is also not extrapolated to variable PVT/gas or
multiphase.

## Late fixed-b fitting

The `wellkit._kernels.pvt.fetkovich_late` core receives
`fit_late(observations, *, origin, bdf_since, b, basis,
reference_rate_bbl_day, rate_bounds_bbl_day, decline_bounds_per_day)` and consumes
`(date, positive instantaneous rate in bbl/day)` pairs. It requires at least three
distinct dates inside BDF, sorts without mutating and rejects duplicates,
absences and zero. It does not silently select a window or filter transient data.

It reuses **without modification** `decline.classic_rate_time.fit_rate_time`:

- b=0: least squares of `ln(q/qref)`.
- fixed b in [1e-6,1]: least squares of `(q/qref)^(-b)`.
- explicit positive qref; finite positive q_i bounds and finite non-negative D_i
  bounds required, each pair closed and ordered; fixed parameters allowed.
- The public solver resolves constraints in the transformed objective.
  Objectives at different b are not compared to select a family.
- A D_i=0 result is rejected: it does not define a decline time scale.
  A constant curve may require another contract; D_i is not invented.

`LateFit` keeps model, original `RateTimeFit` (transformed SSE, active constraints
and counts), additional original-rate SSE in `(bbl/day)^2` and declared b/origin/
BDF diagnostics. Original-rate SSE is informative, **not** the minimized objective.
There is no statistical confidence or identification test.
For evaluation all b in [0,1] are accepted; for fitting the public solver domain is
kept, without extending its behavior to `0<b<1e-6`.

Numerical fitting is a decision of this new contract; no automatic regression
algorithm is attributed to the article. Fetkovich warns on p. 1066 that families
are hard to distinguish in the small t_Dd range (Fig. 1), and the example on
p. 1072 shows non-unique interpretations. Fixing b avoids presenting a
conditional scale as free family identification.

## Reproducible synthetic BDF example

```python
from datetime import date
from math import exp
from wellkit.decline import RatePoint, RateTimeFixedB, fit_late, late_from_match

# Declared physical inputs, independent of the fit:
pi, pwf = 3000.0, 1000.0       # psia absolutas
J, S = 2.0, 200.0             # bbl/day/psi y bbl/psi
origin, since = date(2024, 2, 1), date(2024, 2, 11)
model = late_from_match(origin=origin, bdf_since=since,
    at=date(2024, 5, 11), rate_bbl_day=J*(pi-pwf)*exp(-1),
    t_dd=1, q_dd=exp(-1), b=0, basis="single_phase_constant_pwf")
assert abs(model.rate_scale_bbl_day-4000) < 1e-9
assert abs(model.decline_scale_per_day-.01) < 1e-14
observations = [RatePoint(day, model.rate(day)) for day in
    [since, date(2024, 3, 12), date(2024, 4, 11), date(2024, 5, 11)]]
settings = RateTimeFixedB(
    b=0, reference_rate_bbl_day=4000, rate_bounds_bbl_day=(1000, 10000),
    decline_bounds_per_day=(0, .1),
)
result = fit_late(observations, settings, origin=origin, bdf_since=since,
                  bdf_until=date(2024, 5, 11), basis="single_phase_constant_pwf")
print(result.model.rate_scale_bbl_day, result.model.decline_scale_per_day)
print(result.model.rate(date(2024, 5, 11)))
print(result.model.volume(since, date(2024, 5, 11)))
```

## Rejections

`FetkovichError(ValueError).code` is one of: `invalid_number`,
`positive_required`, `date_required`, `bdf_before_origin`, `invalid_b`,
`invalid_basis`, `single_phase_requires_exponential`, `outside_declared_bdf`,
`numeric_range`, `invalid_interval`, `positive_match_elapsed_required`,
`inconsistent_match`, `unsupported_fit_b`, `insufficient_points`,
`duplicate_date`, `zero_decline_no_time_scale`. Missing required arguments
and malformed pairs keep Python errors; limit validation and numeric errors of
the public fitter keep its documented `ValueError`.

[JSON fixture](cases/fetkovich-late.json): exponential, hyperbolic b=1/2 and
harmonic with rates/integrals computed by 80-digit Decimal antiderivatives,
plus the exponential tank with explicit S/J/pressures. It includes leap February
and irregular dates. The fixture does not reproduce article measurements.
Additional tests: noisy fit against independent Decimal regression, active
constraints, public Arps comparison, additivity, b→0 limits, BDF domain,
inconsistent matching point, constant data and float ranges.

Delivery: wheel without new runtime dependencies, clean venv outside the checkout,
tests/fixtures copied without sources, Python -I, imports in site-packages, full
suite and public example. SHA, versions, wheel/hash, commands, results and
validation artifacts in the delivery PR, without a required workspace path.
Field, radial transients, transition, physical inversion, free b selection or
parity with another evaluator are not verified.
