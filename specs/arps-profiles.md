# Experimental Arps profiles and stable period conversions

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

### Single profile

`ArpsProfile(anchor, q0_bbl_day, decline_per_day, b, *, end_days=None,
transitions=(), terminal_decline_per_day=None)` is immutable. Its initial
segment has q0 > 0 and either D >= 0 with b >= 0, or D < 0 with b < 0.
D = 0 describes a constant rate. A growing profile needs a finite positive
`end_days` or a declared splice to decline. An end applies to the entire
profile. Reads at the end are inclusive. A volume outside the domain is
rejected even if its requested width is zero.

For local age u since the start of a segment, write qi and Di for the inherited
initial state. The rate-time law is Arps as reproduced by Dou et al., equations
1, 2, 4 and 6, with the continuous exponential limit:

```text
q(u) = qi (1 + b Di u)^(-1/b)
q(u) = qi exp(-Di u)                      b = 0
D(u) = -d log(q)/du = Di/(1 + b Di u)
beta(t) = t D(u)                         t = global age from anchor
b = d(1/D)/du                            D != 0
```

`rate_at_days(t)`, `cumulative_at_days(t)`, and
`volume_between_days(start, stop)` return rate or the corresponding integral.
Intervals are half-open and equal valid endpoints give zero volume. The
calendar methods `rate(at)` and `volume(start, stop)` compose with monthly
`forecast`. `diagnostics_at_days(t)` returns an immutable
`ArpsDiagnostics(decline_per_day, beta, b)` with beta zero at the origin and
b=None on flat segments. For an interval starting at local state (qa, Da) and
width h, the volume is the integral of the same rate law, equivalently

```text
L = log(1 + b Da h)/b                    L = Da h at b = 0
V = qa [exp((b - 1)L) - 1]/[(b - 1) Da]
V = qa log(1 + Da h)/Da                  b = 1 and Da != 0
V = qa h                                 Da = 0
```

`time_at_rate(q)` returns the elapsed day of a positive rate for strictly
monotone profiles. Set L = log(qi/q) and replace D by the local Di in the
secant inverse equation to recover age u. The anchor, knots and bounded endpoint
are included. A rate outside the range raises `unreachable_rate`. A constant
or growth-to-decline profile raises `nonmonotone_rate` for inversion. The model
does not select a crossing on a profile with a peak or plateau.

### Transitions

`ArpsTransition(at_days, b, *, decline_per_day=None)` declares the start of a
new segment. Pass a tuple of strictly increasing positive knots inside the
profile (strictly before end_days when bounded). A hyperbolic-to-hyperbolic
transition inherits both q and D and requires 0 <= new b <= old b, permitting
b=0 or equal b. For the single allowed growth splice, declare a nonnegative
new D and b. The splice inherits positive q and can change D discontinuously,
including a plateau with D=0. A declining profile cannot use an explicit D
reset. Standalone growth has no terminal tail. The constructor checks the
state at every splice and at the endpoint of standalone growth.

An optional positive terminal decline applies to the last declining segment.
Let Df be the terminal value. For 0 < Df < Di and b > 0, the switch age
u = (1/Df - 1/Di)/b is the unique solution of D(u) = Df. The tail inherits q
and uses Df and b=0. Df = Di starts the exponential at the same knot, including
an already exponential segment. Larger or unreachable targets are rejected.
A bounded profile requires the terminal switch to occur before its endpoint.
`knots_days` returns the segment starts including 0 and any terminal start.
At a knot the right-hand segment supplies diagnostics. Rate and cumulative
are continuous at every knot. Nominal decline and the rate derivative are
continuous at inherited-D knots. b may jump. Integrals split at knots and add.

### Rejections and numerical limits

Physical parameters and elapsed inputs accept finite int or float excluding
bool, and normalize to binary64. `WellkitError` uses `invalid_number`,
`invalid_interval`, `invalid_unit`, `invalid_convention`,
`invalid_effective` and `invalid_b` for conversion. Profile errors include
`invalid_model`, `invalid_time`, `invalid_interval`,
`invalid_transition`, `invalid_terminal_decline`, `invalid_date`,
`before_anchor`, `outside_profile`, `invalid_rate`,
`unreachable_rate` and `nonmonotone_rate`. A nonrepresentable result,
exposure, or splice uses `numeric_range`. A strictly positive decline
forecast can underflow to zero at readout. Such a value cannot seed another
segment. Exact zero at the anchor or for a zero-width interval is cumulative
volume, independent of any rate underflow. Effective decline rounding to full
loss is rejected. Float rounding near saturation can limit round-trip
accuracy. No arbitrary threshold changes the family near b=0 or b=1.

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
  inverse here requires strict monotonicity over the profile.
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
  and rate inversion. The existing stable Arps, Schedule, decline
  conversions, fitting, defaults, and versioned JSON contracts retain their
  existing domain. The new profile API is experimental and Python-only; the period
  conversion is stable and has a `wellkit.call` route.

## Acceptance

Run `python -I evaluation/arps_profiles.py` with the script copied outside
the checkout and Wellkit installed from the normal wheel. Run independently
for each Python version under test. The three groups use synthetic rate
values, endpoint ratios and piecewise numerical integration of an independent
rate law. Compare ordinary results at 3e-11 relative tolerance with 1e-12
absolute tolerance for zero-scale comparisons. The integral reference is
converged by doubling the quadrature subdivisions. This is a check of the
specified equations, with no inference about real wells or extreme precision.
