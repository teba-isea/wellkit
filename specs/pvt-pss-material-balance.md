# Linear single-phase closed balance with pseudo-steady productivity

## Public contract: `reservoir.forecast`

Stable since the release after 0.6.0, in Python and `wellkit.call`, with a
`VerticalRectangle` or `ConstantProductivity` well. This is an exact method: the
solution of `S dp/dt = -J (p - pwf)`. Pressures are absolute Pa, times elapsed s,
S is reservoir m³/Pa and J reservoir m³/(Pa·s). S and J are constant and supplied,
the tank is closed, single-phase and homogeneous, and nothing is said about when
pseudo-steady state starts. The result carries no statistical uncertainty: its
error is that of the inputs and of the lumped model.

A constant `bottomhole_pressure_pa` uses the closed form of this document. A
sequence of `PressureInterval` uses the segment solution of
[the schedule contract](pvt-pressure-schedules.md). The intervals are contiguous,
start at 0 s and cover every requested time. `at_steps` picks the side of a rate
jump. A bottomhole pressure above the tank pressure needs `allow_injection=true`.
`J = 0` leaves the pressure unchanged. Rejections carry a code, field and, where
there is one, unit and limit.

### Published case

The method is Fetkovich's finite aquifer: M. J. Fetkovich, "A Simplified Approach
to Water Influx Calculations. Finite Aquifer Systems", J. Pet. Technol. 23 (1971),
doi:10.2118/2603-PA. **That paper was not read.** The numbers come from a teaching
reprint, the University of Mosul reservoir engineering
[tutorial, lecture 9](https://uomosul.edu.iq/science/wp-content/uploads/sites/12/2025/03/Tutorial-Lec-9-.docx),
images 8 to 11 (inputs) and 26 to 29 (steps): maximum encroachable water
211.9e6 bbl, initial pressure 2740 psi, J 62.2 bbl/(day·psi), 365-day steps with
boundary pressure means 2620, 2395, 2199 and 2029 psi. S is 211.9e6/2740 bbl/psi.
The last two means are used as printed; the exact means of the boundary pressures
are 2199.5 and 2029, and using 2199.5 gives 17,007,144 and 26,668,840 bbl for
steps 3 and 4.

| Step | Tutorial cumulative, bbl | Wellkit, bbl | Difference |
| --- | --- | --- | --- |
| 1 | 2,360,811 | 2,360,893 | 0.0035% |
| 2 | 8,538,267 | 8,547,851 | 0.11% |
| 3 | 17,009,645 | 17,016,981 | 0.043% |
| 4 | 26,670,372 | 26,676,175 | 0.022% |

The differences come from the tutorial's rounding: the factor
1 − exp(−J·p_i·Δt/We_max) as 0.25439, and the aquifer pressure of each step to
1 psi or better (2709 psi for 2709.47). Each step alone, from the printed pressures,
agrees within 0.004% for steps 1 to 3; step 4 differs by 0.008% because the source
prints 9,660,727 for a product of 9,659,654. The four-step call agrees with the
closed form of the same recurrence to 1e-12 relative.

## Status and scope

New independent core of the capability in TODO.md line 94:
`- [ ] Material balance in pseudo-steady state (PSS_MB).`
The item remains **partial**. This kernel covers a homogeneous, closed,
single-phase tank with constant positive effective storage, constant bottomhole
pressure and supplied constant pseudo-steady productivity. Steps, ramps and
injection are in [the schedule contract](pvt-pressure-schedules.md), tabulated
properties in [the variable contract](pvt-pss-variable.md) and fitting in the fit
contracts. Equivalence with a complete physical controller is not claimed nor
TODO modified.

The client resolves pseudo-steady regime and its coefficients before calling.
Its onset time is not predicted, nor is J derived from permeability, geometry,
skin, boundaries or properties. Tank mean pressure is evaluated, not a spatial
pressure field nor a transient diffusivity solution.
No aquifer, compartments, multiphase, real gas, calendar, economic reserves or
operational limits are included.

Concrete gap to widen the item: an additional public contract must specify how
storage and productivity depend on pressure/state/PVT, the volume definition and
its conversion, temporal evolution/boundary conditions and independent oracles
of those scenarios. Those rules are not recovered by name. Wd is a distinct
capability and does not intervene here.

## Independent physical derivation

N(t) is volume extracted from origin, q(t) extraction rate, p(t) mean pressure and
pwf constant bottomhole pressure. All volumes are expressed on the **same declared
and fixed reservoir-conditions basis**. There is no implicit conversion from tank
volume to surface volume.

Conservation in a closed system without sources:

`dN/dt = q`, `N(0)=0`.

Linear effective storage is **defined** by `N = S*(pi-p)`, S>0 constant, whence
`S*dp/dt = -q`. If the client defines compatible reference volume Vref and
effective compressibility ceff, they may supply S=Vref*ceff. It is a constant linear
storage approximation, not integration of a variable PVT law nor automatic ceff
inference. S has units volume/pressure.

The imposed productivity law is `q = J*(p-pwf)`, J>=0 constant. With
H=pi-pwf>=0 and λ=J/S:

```
p(t) = pwf + H*exp(-λ*t)
q(t) = J*H*exp(-λ*t)
N(t) = S*H*(1-exp(-λ*t))
```

Substituting in the three equations verifies derivatives and initial conditions.
Final model volume is S*H and rate decays to zero; p tends to pwf. Extraction is
not extended below pwf nor max(q,0) used to hide a model with inverted gradient.
For J=0 the well does not communicate: p=pi and q=N=0. For H=0 no gradient and
q=N=0. S=0 is singular and rejected before dividing.
They are explicit balances and a constitutive law, not constants fitted to another
product. Spatial regime and physical parameter validity are supplied by the client;
the solution alone does not certify single-phase state over the whole range.

## Inputs

```python
from math import log
from wellkit._kernels.pvt.pss_material_balance import pss_material_balance

rows = pss_material_balance(
    [0, log(2), log(4)],
    initial_pressure_pa=300, bottomhole_pressure_pa=100,
    storage_m3_per_pa=2, productivity_m3_per_pa_s=2,
    pressure_unit='Pa', volume_unit='m3', time_unit='s',
)
assert rows[0].rate_m3_per_s == 400
assert abs(rows[1].average_pressure_pa - 200) < 1e-12
assert abs(rows[1].cumulative_m3 - 200) < 1e-12
assert abs(rows[2].rate_m3_per_s - 100) < 1e-12
```

`pss_material_balance(times_s, *, initial_pressure_pa, bottomhole_pressure_pa,
storage_m3_per_pa, productivity_m3_per_pa_s, pressure_unit, volume_unit, time_unit)`
requires all parameters and labels, without implicit units:

| Magnitude | Unit and domain |
| --- | --- |
| initial_pressure_pa, bottomhole_pressure_pa | Absolute Pa, 0 <= pwf <= pi |
| storage_m3_per_pa | m3/Pa, strictly positive |
| productivity_m3_per_pa_s | m3/(Pa*s), non-negative; zero closes communication |
| times_s | Elapsed seconds from origin, finite non-negative |
| PSSState.average_pressure_pa | Absolute Pa, mean pressure |
| PSSState.rate_m3_per_s | m3/s, positive extraction |
| PSSState.cumulative_m3 | m3 extracted since t=0, without added historical cumulative |

Required labels must be exactly Pa, m3, s respectively. psi, STB, days and variants
are rejected without conversion. SI parameter/output suffixes reinforce the
contract; labels do not detect numbers the client mislabeled. m3 is reservoir
volume on the model's declared fixed basis; no formation-volume factor is assumed
nor presented as stock-tank m3. The client must perform any explicit conversion
before entry. No PVT dependencies or conversions are added.

Numbers: strictly finite Python int/float, excluding bool and subclasses; converted
to float. None, NaN, infinities or numeric strings are not accepted.
A time is not a date nor row index. Fractional, repeated, unordered times and an
empty iterable are allowed. Output is a tuple of immutable PSSState preserving
order; no samples are created nor inputs mutated.
Each query is from the same origin and can be evaluated alone or inside a batch.

## Precision and numeric limits

J*H and S*H are required to be representable as finite float; an exact non-zero
product rounding to zero also rejects the model. This avoids approving parameters
whose initial state or final volume cannot be represented.
With H=0 both products are valid zero, and no null gradient division occurs.

λ*t is formed as a rational product/quotient of supplied floats before converting
to float. J/S is not overflowed first nor time lost through intermediate subnormal
division. A too-large exponent is evaluated in the representable asymptotic limit:
p=pwf, q=0 and N=S*H.

Cumulative uses -expm1(-λ*t) to preserve small increments. For λ*t<1e-16 its
linear term is used, multiplying rationally by S*H before converting: relative
correction of the omitted term is less than 5e-17. Thus an exponent that alone
would round to zero does not erase representable cumulative from large storage.
That small increment is not added to a large pressure to try to recover digits
float does not keep.

Rate and decayed gradient avoid losing a representable product through underflow
of the isolated exp factor: for exponent >=700 magnitude is computed through
exp(log(amplitude)-exponent). The threshold is a float arithmetic decision, not a
physical transition. Initial states and zero cases are returned directly, without
log(0). Subnormals and final rounding are allowed.
A physically positive tail may round to zero; pressure may round to pwf before rate
does. That rounding is not interpreted as a new operational shut-in nor is a cutoff
time invented.

Conservation identities hold up to float precision, not bit-for-bit equality of
cancelled subtractions. At very small times, p may round to pi while N is
representable positive. Tests use decimal solution and explicit absolute
tolerances; field physical precision is not certified.

## Rejections

`MaterialBalanceError(ValueError)` exposes stable .code:

| Code | Condition |
| --- | --- |
| unsupported_units | Labels other than Pa/m3/s |
| invalid_pressure | Type/finiteness or domain 0 <= pwf <= pi violated |
| invalid_storage | Type/finiteness or S <= 0 |
| invalid_productivity | Type/finiteness or J < 0 |
| model_range | J*H or S*H non-finite/non-zero rounding to zero |
| invalid_time | Invalid, non-finite or negative query time |

Unit, pressures, S, J and model products are validated before consuming times;
then each time in order. Even with empty iterable the model is validated.
Missing arguments or using a broken iterable keep Python exception. Failure returns
no partial results nor replaces invalid values with zero.

## Synthetic cases and acceptance

[cases/pvt-pss-material-balance.json](cases/pvt-pss-material-balance.json) contains
only new cases. With pi=300, pwf=100 Pa, S=2 m3/Pa and J=2 m3/(Pa*s), λ=1/s:
at t=0 it gives (p,q,N)=(300,400,0); at ln(2) s, (200,200,200); at ln(4) s,
(150,100,300). They are powers of two and conservation calculated analytically,
not expectations generated by the tested method. J=0 and H=0 are added.

`tests/test_pvt_pss_material_balance.py` consumes the fixture and compares other
states with 70-digit Decimal exp; checks N=S*(pi-p), q=J*(p-pwf), monotonicity and
independent composite midpoint numerical integration of q.
Tolerances: 1e-12 absolute for states/identities in ordinary cases;
2e-5 m3 for independent quadrature with 2000 subintervals. Invariance under
doubling S and times, order/repeats/non-mutation/immutability, empty input, units,
singular parameters, rejected dates and extremes are verified.
Extreme cases include t=1e-20, non-representable exponent, representable cumulative
with subnormal exponent and representable rate when exp(-800) alone would round to
zero. For the last, 1e-11 relative is used.

The PR records exact SHA, wheel SHA256 and full suite through installed API in a
clean venv and Python -I outside the checkout. Complete PSS_MB, inferred parameters,
variable PVT, other platforms or external parity are not verified. The linear core
is useful within its assumptions but does not close the declared physical gap.
