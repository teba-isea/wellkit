# Fractional-age PLE, SEPD and Duong calculations

## Public contract

The existing immutable `wellkit.decline.PLE`, `SEPD` and `Duong` records have three
stable Python methods, besides their stable [parameter constructors](#parameter-constructors). Each accepts finite real scalars representable in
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

## Parameter constructors

`PLE.from_loss_ratio`, `SEPD.from_power_coefficient` and `Duong.from_day_one`
are stable. Each only changes parameters; the record it returns is the stable
curve, which serializes to JSON and reaches `wellkit.call` through
`decline.forecast`.

- PLE. Tan, Zuo and Wang, "Methods of Decline Curve Analysis for Shale Gas
  Reservoirs", Energies 11 (2018) 552, [open access](https://www.mdpi.com/1996-1073/11/3/552),
  equations 7 to 9 (equation 7 prints b on the left; it is read here as the
  decline -d ln q/dt, which is what integrates to equation 8):
  `D = Dinf + D1 t^-(1-n)` integrates to
  `q = qi exp(-Dinf t - Di t^n)` with `Di = D1/n`. This is a review; Ilk et al.
  (SPE 116731) was not read for it. By hand: D1 = 0.2 and n = 0.5 give
  Di = 0.4; with q0 = 100 and Dinf = 0.001, at day 4 the exponent is
  -0.004 - 0.4*2 = -0.804, so q = 100 exp(-0.804) bbl/day.
- SEPD. The same review, equation 12, prints Valkó's `q = qi exp(-(t/tau)^n)`;
  comparing it
  with `q = q0 exp(-C t^n)` gives `tau = C^(-1/n)`. By hand: C = 0.2 and n = 0.5
  give tau = 1/0.2^2 = 25 days; at day 100, (100/25)^0.5 = 2, so q = q0 exp(-2).
- Duong. [Duong (2011)](https://doi.org/10.2118/137748-PA), equation 5:
  `q/q1 = t^-m exp(a/(1-m) (t^(1-m) - 1))`, with q1 the rate at day one. By
  hand: q1 = 500, a = 1, m = 1.5 at day 4: 4^-1.5 = 1/8 and the exponent is
  -2*(1/2 - 1) = 1, so q = 62.5 e bbl/day.

The inputs are taken as exact and the results carry no uncertainty estimate.
Rejections are `invalid_number`, `invalid_model`, `invalid_date`,
`calendar_domain` and `numeric_range`, with `field` naming the argument.

## Published evidence of the age methods

The values are in [the case file](cases/decline-promotion.json) and
[the evaluator](../evaluation/evaluate_decline_promotion.py) states each tolerance.

- Duong. [Duong (2011)](https://doi.org/10.2118/137748-PA), Table 2, prints a, m,
  the day-one rate and the three-month average volume of six type curves. The
  average is one third of the volume from day 0 to day 90. The check recomputes it
  from every corner of the printed rounding of a, m and q1, and the printed volume
  falls inside that range on all six. At the printed inputs the largest difference
  is 1.5 %, so the table confirms the formula to that resolution and no better.
- SEPD. The rate divided by q0 is the survival function of a Weibull life, and
  the volume to infinity divided by q0 is its mean life. [HELM Workbook 46,
  section 46.3, Example 4](https://bathmash.github.io/HELM/46_1_reliability-web/46_1_reliability-webse3.html)
  prints R(8000) = 0.282 and a mean of 10,000 h for alpha = 0.0002 per hour and
  beta = 0.5. It prints 0.335 at 6000 h, a slip for 0.33439, which is not used.
  This is a reliability example with the same mathematics, not a well.
- PLE. With Dinf = 0 it is the SEPD case above. No solved value with its constant
  term was found in print. That term rests on the closed form of the volume at
  n = 1/2, with the complementary error function, on an independent integration
  and on the exponential limits.

[A comparison](../evaluation/compare_decline_promotion.py) runs other open
libraries on these cases. petbox-dca 2.3.1 and pyResToolbox 3.10.3 give the same
Duong volumes to the four decimals shown. petbox-dca and decline-curve 0.7.0 give
the same Weibull values. On the PLE volume with a constant term, petbox-dca
differs from the closed form by 2e-6 and Wellkit by under 1e-15. pyResToolbox has
no SEPD or PLE.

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
