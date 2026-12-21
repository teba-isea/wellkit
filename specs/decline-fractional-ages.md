# Fractional-age PLE, SEPD and Duong calculations

## Public contract

The existing immutable `wellkit.decline.PLE`, `SEPD` and `Duong` records add three
experimental Python methods. Each accepts finite real scalars representable in
binary64, excluding booleans. Ages are in calendar days, including fractions.

| Method | Result |
| --- | --- |
| `rate_at_age(age_days)` | Instantaneous rate in bbl/day |
| `cumulative_at_age(age_days)` | Volume in bbl integrated from model age zero |
| `volume_between_ages(start_days, stop_days)` | Direct volume in bbl over the half-open interval |

For PLE and SEPD, age zero is the start of `anchor`. For Duong it is the start of
`origin`, and `anchor` still supplies the reference rate. Duong's age methods
can evaluate positive ages before its anchor. Its original rate formula has a
singularity at zero, so `rate_at_age(0)` raises `invalid_time`. Cumulative is
exactly zero at zero for all three curves. A volume may start at zero and must
have positive width. Each calendar method retains its date domain and forecast
conventions. Model fields and JSON envelopes remain the same, and calendar
forecasts still accumulate from the forecast start.

Negative or nonfinite ages raise `WellkitError` with code `invalid_time`. An
empty or reversed interval raises `invalid_interval`. Use `numeric_range` for a
nonrepresentable result or conversion, and `integration_limit` for quadrature
that cannot resolve a volume. Results below the binary64 range can round to
zero. The date-based nonlinear PLE and SEPD volume methods retain the legacy
limits on the right-edge exposure (at most 700) and n (at least 2e-6).
The age methods have no such thresholds. All three curves require finite ages.

## Equations and conventions

Ilk et al. (2008), equations 8–10, describe the PLE loss ratio and its
rate integral. [SPE 116731](https://doi.org/10.2118/116731-MS).
Valkó and Lee (2010), table 1, use SEPD with a time scale.
[SPE 134231](https://doi.org/10.2118/134231-MS).
Duong (2011), equation 5 and appendix A-9, gives the Duong rate for a
zero additive rate. [SPE 137748](https://doi.org/10.2118/137748-PA).

```text
PLE:  q(t) = q0 exp(-Dinf t - C t^n)
      -d ln(q)/dt = Dinf + D1 t^(n-1), D1 = n C
SEPD: q(t) = q0 exp(-(t/tau)^n)
      N(t) = q0 tau gamma_lower(1/n, (t/tau)^n) / n
```

PLE uses `d_hat_per_day_n=C`. Both C and D1 have units of day to the power
minus n. `d_infinity_per_day` is Dinf, with units of inverse days. For positive
Dinf the total loss ratio at day one includes Dinf. Dinf is the limiting
loss ratio when n is below one. When n equals one, the loss ratio is the sum
of Dinf and C. PLE admits nonnegative coefficients, including two zeros.
`PLE.from_loss_ratio(anchor=..., q0_bbl_day=..., d1_per_day_n=...,
d_infinity_per_day=..., n=...)` divides D1 by n.

SEPD uses `tau_days` in days. Its power coefficient is the inverse of tau
raised to n, with units of day to the power minus n. The constructor
`SEPD.from_power_coefficient(anchor=..., q0_bbl_day=..., coefficient_per_day_n=...,
n=...)` accepts this positive coefficient. SEPD equals PLE at zero Dinf
when their power coefficients match. Both become exponential at n equal
to one. Both accept positive n through one, including small n for which a
gamma prefactor can overflow. At any fixed positive age as n decreases to
zero, SEPD exposure tends to one and PLE exposure tends to Dinf times age
plus C. At age zero the rate remains q0, so the rate limit is nonuniform there.

```text
u = age / (1 day), uA = anchor age / (1 day)
H(u) = a (u^(1-m) - uA^(1-m)) / (1-m)
q(u) = qA (u/uA)^(-m) exp(H(u))
N(u) = (1 day) qA uA^m exp(H(u)) / a
N(0) = 0 for a > 0 and m > 1
```

Duong's a and m are dimensionless for the declared daily age coordinate.
The numeric value of a changes if the reference time unit changes. For a
unit of L days, the corresponding coefficient is a times L to the power
of one minus m. `Duong.from_day_one(origin=..., q1_bbl_day=..., a=..., m=...)`
sets the anchor one day after the origin, so its anchor rate is q1.
An existing Duong record can anchor at any later date. The origin cumulative
is the primitive with mathematical zero at the origin. To obtain volume
since the anchor, pass the anchor age as the lower interval bound. As m
approaches one from above, the positive-age rate relative to the anchor
approaches a power with exponent a minus one. For fixed positive a, the
cumulative also has a finite limit at each finite age.

Integrate each requested interval directly, including small intervals late
in a curve. Differences of rounded cumulative values can lose the interval
even when its volume is representable. Use analytical exponential and Duong
intervals and bounded quadrature for the nonlinear power-exponential family.
Synthetic checks establish numerical agreement for sampled cases. Parameter
uncertainty, reservoir regime changes and extrapolation error are outside
these calculations.

## Pinned inventory comparison

The assessment starts with the read-only 5K inventory at `a71c58a`.

- P's PLE uses Di as C. Its rate and instantaneous decline equations agree
  under this convention. The description of Di as an initial decline in
  inverse days is dimensionally wrong for general n. Its separate
  derivative of the loss ratio adds Dinf when differentiating a
  constant term, which should contribute zero.
- P's SEPD uses a time scale tau in its rate equation. Its class description
  gives tau units of day to the power n, which conflicts with the equation.
  Its analytic cumulative includes the gamma factor when using the
  regularized lower incomplete gamma function. Its tests check the origin,
  finite cumulatives and input domain.
- P and T use Duong's day-one rate and the origin-zero primitive at positive
  ages. P returns the zero-age limits. T rejects zero input, a domain choice.
  T's claim of trapezoidal integration in its docstring conflicts with its
  analytic implementation. Its tests check rate at day one and cumulative
  against quadrature of the rate. The different date anchor in Wellkit
  changes normalization, while the choice of cumulative origin changes its
  additive constant.

[P source](https://github.com/petbox-dev/dca/blob/a37d1506c175707c7dfdc8cc7505f6a35d37efab/petbox/dca/primary.py#L2377-L2720).
[P tests](https://github.com/petbox-dev/dca/blob/a37d1506c175707c7dfdc8cc7505f6a35d37efab/tests/test_dca.py#L94-L120).
[T source](https://github.com/mwburgoyne/pyResToolbox/blob/575c783bfa78b4eb1beaefa352455a64d76a15d2/pyrestoolbox/dca/dca.py#L374-L444).
[T tests](https://github.com/mwburgoyne/pyResToolbox/blob/575c783bfa78b4eb1beaefa352455a64d76a15d2/pyrestoolbox/tests/test_dca.py#L1040-L1044).

## Acceptance

Run `evaluation/evaluate_fractional_decline.py` with `python -I` from
outside the checkout against an installed wheel. The independent expectations
use Decimal antiderivatives, a termwise integrated expansion and local
limits. They also check additivity and date compatibility. The separate
baseline record identifies the first missing behavior on the base wheel.
