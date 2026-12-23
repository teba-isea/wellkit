# Arps profiles with segments and period conversions

## Data and domain

All entry points are scalar Python APIs in `wellkit.decline`. Time is finite,
nonnegative elapsed days. Calendar dates, when supplied, denote the start of the
day. Rates are surface oil in bbl/day and volumes are in bbl. Decline is signed
nominal fractional inverse time, positive for declining production. This is a
deterministic model of one production stream. Parameters and transition times
are supplied by the caller. The model provides no inference or uncertainty
intervals. Super-hyperbolic and growing regimes are descriptions over the
chosen time span. An unbounded decline with b >= 1 has no finite infinite-time
cumulative.

### Period conversion

`convert_decline(value, *, from_period_days, to_period_days,
from_convention, to_convention, b, from_unit, to_unit)` returns a float. Every
argument is required because each one changes the result. A period is a
strictly positive fixed duration in days. Both conventions accept
`"nominal"`, `"secant"` and `"tangent"`. Units are `"fraction"` or
`"percent"` for each side, including nominal values. Nominal values are
instantaneous per declared period. Effective values are losses over the
declared period with a shared starting instant. For example a fixed year can be
365.25 days and a fixed month 30.4375 days. Calendar-month volumes still use
actual month lengths. To express production rate per a new period, multiply by
the ratio of period lengths. An elapsed period count uses the reciprocal ratio.

With D the nominal fractional exposure over the declared period, the SPEE REP
6 tangent equation is e = 1 - exp(-D). The secant equation is
e = 1 - exp(-log(1 + b D)/b), with the exponential limit at b = 0.
Writing L = -log(1-e), the inverse is D = L for tangent and
D = (exp(b L)-1)/b for secant. Rescale D by to_period_days/from_period_days
between decoding and encoding. Use the input/output unit only at its own
boundary. Tangent and nominal ignore finite b. For participating secants b=0
accepts either sign, and nonzero b must share the sign of nonzero D or e. A
finite b > 1 is valid. Effective input must be strictly less than full loss.
Growth can have effective loss less than -100%. Zero converts exactly.

This conversion is stable. Its relations are exact. Published cases:
PetroWiki, "Production forecasting decline curve analysis" (a web encyclopedia
page, [archived copy](https://web.archive.org/web/2023id_/https://petrowiki.spe.org/Production_forecasting_decline_curve_analysis)),
prints that an effective 10% per year equals a nominal 10.54% per year. Rfour
Energy, ["Arps decline: a practical guide"](https://rfourenergy.com/blog/arps-dca-practical-guide),
Table 2 (a company technical page with the author's own worked values, not a
peer-reviewed source), prints tangent 55.1% and secant 55.1%, 49.0% and 44.4%
for a nominal 0.80 per year with b = 0, 0.5 and 1. Both print rounded values.
Period changes, b above 1 and growth are checked by hand-worked cases.

The inputs are taken as exact. The result carries no uncertainty estimate, and
binary64 rounding is the only numerical error. An effective loss close to 100%
loses precision on the way back. Every rejection has `code` and, when one
argument is at fault, `field`: `invalid_number`, `invalid_interval`,
`invalid_convention`, `invalid_unit`, `invalid_b`, `invalid_effective` and
`numeric_range`. `wellkit.call("decline.convert_decline", request)` takes the
same argument names; the method contract is version 1.

### Profile and segments

`ArpsProfile(anchor, q0_bbl_day, decline_per_day, b, *, segments=(),
end_days=None, terminal_decline_per_day=None)` is immutable and stable. It has
one or more segments. The first starts at day zero with `q0 >= 0`; `q0 = 0`
requires `D = 0` and `b = 0`. A positive `b` requires `D >= 0`, a negative `b`
requires `D < 0`, and `b = 0` accepts any sign of D. D = 0 is a constant rate.
A last segment with negative D grows and requires `end_days`. An end applies to
the entire profile and reads at it are inclusive. A volume outside the domain is
rejected even if its width is zero.

`ArpsSegment(at_days, *, q0_bbl_day=None, decline_per_day=None, b=None)` starts
at a positive day, strictly after the previous one and before any endpoint.
An absent rate or decline takes the value the previous segment reaches there,
and an absent b takes the previous exponent. A zero rate shuts the well in and
sets D = b = 0, rejecting other explicit values. A restart from zero requires an
explicit D. An explicit rate or decline resets that value. The sign rules above
apply to every segment.

For local age u since the start of a segment, write qi and Di for its initial
state. The rate-time law is Arps as reproduced by Dou et al., equations
1, 2, 4 and 6, with the continuous exponential limit:

```text
q(u) = qi (1 + b Di u)^(-1/b)
q(u) = qi exp(-Di u)                      b = 0
D(u) = -d log(q)/du = Di/(1 + b Di u)
beta(t) = t D(u)                         t = global age from anchor
b = d(1/D)/du                            D != 0
```

`rate_at_days(t)`, `cumulative_at_days(t)`, and
`volume_between_days(start, stop)` return the rate in bbl/day or its integral
in bbl. Intervals are half-open and equal valid endpoints give zero. The
calendar methods `rate(at)` and `volume(start, stop)` compose with
`decline.forecast`. `diagnostics_at_days(t)` returns an immutable
`ArpsDiagnostics(decline_per_day, beta, b)` with beta zero at the origin and
b=None on flat segments. For an interval starting at local state (qa, Da) and
width h, the volume is the integral of the same rate law, equivalently

```text
L = log(1 + b Da h)/b                    L = Da h at b = 0
V = qa [exp((b - 1)L) - 1]/[(b - 1) Da]
V = qa log(1 + Da h)/Da                  b = 1 and Da != 0
V = qa h                                 Da = 0
```

At a knot the right-hand segment supplies rate and diagnostics. Cumulative
volume is continuous everywhere, including across rate resets. Integrals split
at knots and add. `knots_days` returns the segment starts, including 0 and any
terminal start.

An optional positive terminal decline Df applies to the last segment. For
0 < Df < Di and b > 0 the switch age u = (1/Df - 1/Di)/b is the unique solution
of D(u) = Df. The tail inherits q and uses Df with b=0. Df = Di starts the
exponential at the same knot. Larger or unreachable values are rejected. With
`end_days`, the switch must come before it.

`time_at_rate(q)` returns the elapsed day with that rate. It searches every
segment, includes a segment's left edge, excludes its right edge at a splice and
includes an explicit endpoint. It returns the only hit. A rate held over a flat
segment raises `flat_rate`, several hits raise `ambiguous_rate` and none,
including an asymptote or a rate skipped at a jump, raises `unreachable_rate`.
Flat takes precedence. An answer that cannot be resolved on the elapsed-day
clock, including one that rounds onto a jump in rate, raises `numeric_range`.

### Which curve

`Arps` is the one-segment curve with b in [0, 1] on calendar dates. `Schedule`
joins `Arps` segments on calendar dates. `ArpsProfile` adds fractional days,
growth, b above 1, shut-ins and the terminal decline.
[`ProductionCurve`](classic-production.md) adds a linear ramp and a plateau
before the decline.

### Rejections and numerical limits

Physical parameters and elapsed inputs accept finite int or float excluding
bool, and normalize to binary64. `WellkitError` carries `code`, and `field` when
one argument is at fault: `invalid_model`, `invalid_time`, `invalid_interval`,
`invalid_transition`, `invalid_terminal_decline`, `invalid_date`,
`before_anchor`, `outside_profile`, `invalid_rate`, `unreachable_rate`,
`ambiguous_rate`, `flat_rate` and, for a nonrepresentable result, exposure or
splice, `numeric_range`. A positive rate can underflow to zero at readout; such
a value cannot seed another segment. Float rounding near saturation can limit
round-trip accuracy. No arbitrary threshold changes the family near b=0 or b=1.

The inputs are taken as exact. The result has no parameter or forecast
uncertainty, and describes no reservoir behaviour beyond the declared curve. An
unbounded decline with b >= 1 has no finite infinite-time cumulative.

## Evidence

- Rfour Energy, ["Arps decline: a practical guide"](https://rfourenergy.com/blog/arps-dca-practical-guide)
  is a company web page with its author's own worked values, not a reviewed
  article. Example 2 (b = 2 and 3.0 per year for one year, then b = 0.5) prints
  378 bbl/day at one year and 0.696 million bbl to 20 bbl/day. Example 4, Table 6
  (1000 bbl/day, 0.80 per year, 8 % per year effective terminal decline, limit
  10 bbl/day) prints 0.822, 1.326 and 1.768 million bbl over 22.5, 37.0 and 42.6
  years for b = 0.5, 0.9 and 1.3, switching at 21.5, 11.9 and 8.3 years. A year
  is read as 365.25 days.
- Rahaman et al., [conference paper on arXiv](https://arxiv.org/abs/2505.12333),
  Semutang Well 5, pages 4 and 5: 2.6755 to 0.03 MMscf/day gives 197.4 MMscf in
  335.13 days at 0.0134 per day (b = 0), and 3080 MMscf in 22,611 days at 0.0039
  per day (b = 1). Its equation prints 2611 days; the formula and its text give
  22,611.
- Shut-in, restart, growth followed by decline and constant rate are checked by
  hand-worked cases in [the tests](../tests/test_stable_curves.py).
- petbox-dca 2.3.1 agrees on a shut-in, restart and reset case
  ([petbox-decline-options](petbox-decline-options.md)). It is another library,
  so it is a cross-check and not evidence.

## Sources and differences

- [Arps (1945), SPE-945228-G](https://doi.org/10.2118/945228-G) and
  [Dou et al. (2009), SPE-106440-PA](https://doi.org/10.2118/106440-PA),
  equations 1, 2, 4 and 6 for rate-time. [SPEE REP 6](https://spee.org/recommended-evaluation-practices/),
  pages 1–4 for nominal, secant and tangent. The local integral, local D,
  inverse and terminal age follow by integration, differentiation or solving
  those equations.
- [Petbox 2.3.1 at a37d150](https://github.com/petbox-dev/dca/tree/a37d1506c175707c7dfdc8cc7505f6a35d37efab),
  `primary.py` (multisegment Arps, conversions and IncliningHyperbolic),
  `base.py` (diagnostics), and `tests/test_dca.py` (signed growth, mixed
  regimes and conversions). Actual beta evaluation is tD. Its growth is
  expressed in annual secant decline and can run indefinitely. Here growth
  uses nominal daily decline and has an explicit endpoint or splice. The
  inverse here requires a single forward solution.
- [pyResToolbox 3.10.3 at 575c783](https://github.com/mwburgoyne/pyResToolbox/tree/575c783bfa78b4eb1beaefa352455a64d76a15d2),
  `pyrestoolbox/dca/dca.py` (arps, mh, hyp2) and
  `pyrestoolbox/tests/test_dca.py` (b > 1, slope and integrated continuities).
  It takes consistent caller units and supplies family defaults. This API
  fixes the profile clock to days and requires q0, D, b and explicit knots.
- [aRpsDCA at 5120098](https://github.com/cran/aRpsDCA/tree/5120098359dc523463e3c018411a796837246a0b),
  `R/arps.R`, `R/s3.R` and `tests/fit_and_plot_with_buildup.R`.
  The R tangent conversion has named fixed periods using 365.25 days/year.
  Here every period length is explicit and either effective convention is
  available. R's startup behavior differs from the signed Arps growth law.
- The read-only 5K inventory at a71c58a identifies the comparison rows
  P arps/units/ramp, T arps and R arps/units. This is an independent Wellkit
  implementation. 5L at 4e4e7b2 addresses correlated THM knots and modular
  monthly fitting. 5M at c6618f9 handles linear startup, plateau, a terminal
  tail in that scenario, cumulative fitting and a target-EUR solve. 5P adds
  explicit changes of exponent and bounded nonlinear growth with diagnostics
  and rate inversion. The existing Arps, Schedule, decline conversions,
  fitting, defaults and versioned JSON contracts retain their domain. The
  profile records serialize to JSON and reach `wellkit.call` through
  `decline.forecast`; the period conversion has its own operation.



## Acceptance

Run `python -I evaluation/arps_profiles.py` with the script copied outside
the checkout and Wellkit installed from the normal wheel. Run independently
for each Python version under test. The three groups use synthetic rate
values, endpoint ratios and piecewise numerical integration of an independent
rate law. Compare ordinary results at 3e-11 relative tolerance with 1e-12
absolute tolerance for zero-scale comparisons. The integral reference is
converged by doubling the quadrature subdivisions. This is a check of the
specified equations, with no inference about real wells or extreme precision.
