# Surface forecast with instantaneous production ratios

Status: experimental Python API in `wellkit.multiphase`.

## Model and sources

For instantaneous primary capacity $q(t)$, constant availability $f$, and
an associated-phase ratio $R(t)$, the delivered primary volume in a window
$[a,b)$ is $f\int_a^b q(t)\,dt$. The associated volume is
$f\int_a^b q(t) R(t)\,dt/S$. Time is in 24-hour Gregorian calendar days.
$S=10^6$ for CGR and WGR and $S=1$ for GOR and WOR. The instantaneous
ratio law follows Fulford's anchored, two-slope power law. Petbox tests the
power law, clipping, and pointwise multiplication and integrates that product
for cumulative volumes. [Fulford (2018)](https://doi.org/10.15530/urtec-2018-2903036)
[Petbox implementation](https://github.com/petbox-dev/dca/blob/a37d1506c175707c7dfdc8cc7505f6a35d37efab/petbox/dca/associated.py#L268-L389)
[Petbox closed-form and clipping tests](https://github.com/petbox-dev/dca/blob/a37d1506c175707c7dfdc8cc7505f6a35d37efab/tests/test_dca.py#L1150-L1194)

pyResToolbox multiplies each primary volume increment by an endpoint ratio
average, scales capacity by uptime, and applies its rate cutoff on a sampled
grid. Its tests cover uptime, simultaneous ratios, and the constant-ratio
balance. Here the integration uses real calendar boundaries and the cutoff is
continuous on the capacity curve. The effective monthly contracts continue
to use the supplied ratio and the realized primary volume for that month.
[pyResToolbox delivery](https://github.com/mwburgoyne/pyResToolbox/blob/575c783bfa78b4eb1beaefa352455a64d76a15d2/pyrestoolbox/dca/dca.py#L1606-L1702)
[Uptime and ratio tests](https://github.com/mwburgoyne/pyResToolbox/blob/575c783bfa78b4eb1beaefa352455a64d76a15d2/pyrestoolbox/tests/test_dca.py#L745-L790)
[Constant-ratio test](https://github.com/mwburgoyne/pyResToolbox/blob/575c783bfa78b4eb1beaefa352455a64d76a15d2/pyrestoolbox/tests/test_dca.py#L1047-L1053)
[Effective monthly delivery](multiphase-monthly.md)
[Effective ratio fits](monthly-ratio-fit.md)

## Inputs

- `PrimaryCurve(curve, rate_unit)` accepts Wellkit Arps, Schedule, SEPD, PLE,
  Duong, and LateBDF curves. It uses each curve's mathematical shape and
  calendar anchor at fractional elapsed days. The caller declares the units of
  the numerical rate scale even when a curve's original API uses oil field
  names. Use `STB/day` for oil and `scf/day` for gas. The wrapper performs
  no conversion. Source calendar and regime coverage must include the
  requested window.
- `forecast_oil_continuous(primary, *, start, horizon, gor, wor, gas_basis,
  availability=1, minimum_primary_rate=None)` accepts independent GOR in
  scf/STB and WOR in bbl/STB. `forecast_gas_continuous` takes `cgr` and
  `wgr` instead, both in bbl/MMscf.
- `gas_basis` is the shared `GasStandard(pressure_psia, temperature_f)` for
  the primary gas curve and associated volumes or ratios that involve gas.
  Inputs must already use those conditions. One MMscf is exactly $10^6$ scf.
  [EIA natural gas reporting basis](https://www.eia.gov/dnav/ng/TblDefs/NG_DataSources.html)
- `InstantaneousConstant(kind, value)` accepts a finite nonnegative ratio.
  `PowerRatio(kind, origin, anchor_days, value, early_slope, late_slope,
  minimum=0, maximum=None)` defines
  $R(t)=\operatorname{clip}(C(t/t_a)^m,R_{\min},R_{\max})$.
  Here $t$ is elapsed calendar days since the date `origin`, $t_a>0$ is the anchor age, and $C>0$ is its
  value within the bounds. The early slope applies before the anchor and the
  late slope after it. Both slopes are finite and dimensionless. The minimum
  is nonnegative, and `None` is an unbounded maximum. Forecast start must
  have strictly positive age on both power-law axes. Use
  `InstantaneousConstant` to declare a zero phase.
- `start` and exclusive `horizon` are first-of-month dates, with
  `start < horizon`. Availability is a real number in [0, 1]. It scales all
  phase volumes once at each instant and leaves the calendar clock unchanged.
  A zero fraction produces zero volumes in retained rows. The optional
  inclusive threshold has the primary rate unit. Production ends at the first
  capacity rate at or below it, irrespective of availability. This follows the
  continuous first-hit rule in the [existing Arps limit contract](forecast-limits.md).
  A threshold of zero cannot stop a positive source curve in finite time.

## Results and numerical domain

`ContinuousForecast(gas_basis, rows, elapsed_days, causes)` gives the
stop offset in days from `start` and causes `("rate",)`, `("horizon",)`,
or `("rate", "horizon")`. Both sides of a schedule reset are tested. A later
reset cannot resume production after a hit. A hit at start yields empty rows.
A hit at a month boundary leaves out the following month. A fractional hit
retains the integral up to that instant in the final row. Crossings and ties
at boundaries use a resolution of $10^{-9}$ days.

Rows use `MonthlyForecastRow`. Each present phase gives interval volume,
volume divided by the month's full calendar day count, and cumulative
forecast-window volume. Phase units are STB for oil, scf for gas, and bbl
for condensate and water. The nonproduced hydrocarbon primary counterpart
uses the same absent-field convention as monthly delivery. A monthly effective
ratio implied by these results is $S V_s/V_p$ when $V_p>0$. In general,
the product of calendar means gives a different value.

The calculation splits at calendar boundaries, source segment boundaries,
ratio anchors and clipping transitions, and primary capacity turning points
where applicable. It integrates the continuous rate products on those
pieces. Finite binary64 numbers are the numerical domain. Positive delivered
volumes or rates outside representable range and unresolved integration fail
with typed errors. The evaluator tolerances verify synthetic balances and
do not bound the error of every input. This deterministic scenario inherits
uncertainty from the primary curve, ratios, availability, cutoff, and gas
basis. It supplies no statistical interval, phase behavior, economics, or
production-time clock. The stable JSON registry is outside this Python API.

| Error code | Condition |
| --- | --- |
| `invalid_primary` | Unsupported curve or missing wrapper |
| `invalid_rate_unit` | Rate unit differs from the selected primary phase |
| `invalid_month`, `invalid_interval` | Invalid month label or empty/reversed window |
| `before_anchor`, `outside_schedule`, `outside_declared_bdf` | Window outside source coverage |
| `invalid_gas_basis` | Missing or invalid gas reporting conditions |
| `invalid_ratio`, `incompatible_ratio`, `ratio_domain` | Invalid law, incorrect kind, or nonpositive start age |
| `invalid_availability`, `invalid_rate_limit` | Invalid scenario fraction or capacity threshold |
| `numeric_range`, `integration_limit` | Range or resolution failure |

## Independent expectations

Run [the evaluator](../evaluation/evaluate_multiphase_continuous.py) through
an installed wheel. Its regular volumes use closed-form integrals with
relative tolerance $3\times 10^{-10}$ and exact expected zeros. Synthetic
cases check leap February, bounds, slopes, availability, continuous cutoffs,
extreme scales, both primary phases, and stable JSON.
