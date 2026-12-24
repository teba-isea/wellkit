# Surface forecast with instantaneous production ratios

Status: `forecast_oil_continuous` and `forecast_gas_continuous` in
`wellkit.multiphase` are stable in Python and `wellkit.call`, with
`ConstantRatio` or `PowerRatio` ratios, with or without a
[`ForecastClock`](production-clock.md#forecast). A `SmoothTHM`
primary curve is experimental.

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

- `PrimaryCurve(curve, rate_unit, *, anchor=None)` accepts Arps, Schedule,
  SEPD, PLE, Duong, LateBDF, `ArpsProfile`, `ProductionCurve`, `SegmentedTHM`
  and `SmoothTHM` curves from `wellkit.decline`, and refuses anything else when
  it is created. It evaluates each curve at fractional elapsed days. The curve
  field names say `bbl_day` because the curves were written for oil.
  `rate_unit` states what the numbers are: `STB/day` for oil, `scf/day` for
  gas. No conversion is performed. This wrapper is why the curves are not
  passed directly: no curve type says that its rate is gas.
- THM curves count elapsed days and carry no date. For them only, `anchor` is
  the date of elapsed day 0.
- `forecast_oil_continuous(primary, *, start, horizon, gor, wor, gas_basis,
  availability=1, minimum_rate_bbl_day=None, clock=None)` accepts GOR in
  scf/STB and WOR in bbl/bbl. Its limit is in STB/day; `bbl_day` in the name
  is the field convention of the library. `forecast_gas_continuous` takes `cgr` and `wgr`,
  both in bbl/MMscf, and `minimum_rate_scf_day`.
- `gas_basis` is the shared `GasStandard(pressure_psia, temperature_f)` for
  the primary gas curve and associated volumes or ratios that involve gas.
  Inputs must already use those conditions. One MMscf is exactly $10^6$ scf.
  [EIA natural gas reporting basis](https://www.eia.gov/dnav/ng/TblDefs/NG_DataSources.html)
- `ConstantRatio(kind, value)`, the record of the monthly forecasts, is a
  finite nonnegative ratio that holds at every instant.
- `PowerRatio(kind, origin, anchor_days, value, early_slope, late_slope,
  minimum=0, maximum=None)` defines
  $R(t)=\operatorname{clip}(C(t/t_a)^m,R_{\min},R_{\max})$.
  Here $t$ is elapsed calendar days since the date `origin`, $t_a>0$ is the
  anchor age, and $C>0$ is its value within the bounds. The early slope applies
  before the anchor and the late slope after it. Both slopes are finite and
  dimensionless. The minimum is nonnegative, and `None` is an unbounded
  maximum. The forecast start must have strictly positive age on both axes.
- `start` and exclusive `horizon` are first-of-month dates, with
  `start < horizon`. `availability` is a real number in [0, 1]. It scales all
  phase volumes once at each instant and leaves the calendar clock unchanged.
  A zero fraction produces zero volumes in retained rows.
- The optional inclusive limit has the primary rate unit. Production ends at
  the first capacity rate at or below it, irrespective of availability, and
  does not resume if the curve later rises. This follows the continuous
  first-hit rule in the [Arps limit contract](forecast-limits.md). So a limit
  above the opening rate of a ramp, a growing Duong curve or a shut-in ends
  production there. A limit of zero is never reached by a positive curve.
- A curve must cover the window. A date before the curve starts, past the end
  of a Schedule, past `end_days` of an ArpsProfile or before `bdf_since` of a
  LateBDF is rejected.

## Results and numerical domain

Both forecasts return `ContinuousForecast(gas_basis, rows, elapsed_days, causes)`.
`gas_basis` and `rows` are those of the monthly `PhaseForecast`, so code that
reads monthly forecasts reads these rows. `elapsed_days` and `causes` follow
the Arps limit contract. `elapsed_days` is the
stop offset in days from `start` and causes `("rate",)`, `("horizon",)`,
or `("rate", "horizon")`. Both sides of a schedule reset are tested. A later
reset cannot resume production after a hit. A hit at start yields empty rows.
A hit at a month boundary leaves out the following month. A fractional hit
retains the integral up to that instant in the final row. Crossings and ties
at boundaries use a resolution of $10^{-9}$ days.

Rows use `PhaseForecastRow`. Each present phase gives interval volume,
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
basis. It supplies no statistical interval, phase behavior or economics.

| Error code | Condition |
| --- | --- |
| `invalid_primary` | Unsupported curve, missing wrapper, or a wrong `anchor` |
| `invalid_rate_unit` | Rate unit differs from the selected primary phase |
| `invalid_month`, `invalid_interval` | Invalid month label or empty/reversed window |
| `before_anchor`, `outside_schedule`, `outside_profile`, `outside_declared_bdf` | Window outside curve coverage |
| `invalid_gas_basis` | Missing or invalid gas reporting conditions |
| `invalid_ratio`, `incompatible_ratio`, `ratio_domain` | Invalid ratio, incorrect kind, or nonpositive start age |
| `invalid_availability`, `invalid_rate_limit` | Invalid scenario fraction or capacity limit |
| `invalid_clock`, `invalid_clock_age` | Invalid clock |
| `experimental_operation` | `wellkit.call` with a `SmoothTHM` curve |
| `numeric_range`, `integration_limit` | Range or resolution failure |

## Evidence

Constant ratio: the volumes are $R\int q\,dt/S$, a product of a definition and
the decline integral. Against the analytic Arps volume of each month (100 STB/day,
0.01/day, b = 0, 0.5 and 1, ten years from 2024-02-01) the largest measured
relative error is $6\times 10^{-15}$. Two printed cases check the integral and the limit
through both forecasts, in
[tests/test_phase_forecast_published.py](../tests/test_phase_forecast_published.py).

- Rfour Energy, [Arps decline: a practical guide](https://rfourenergy.com/blog/arps-dca-practical-guide),
  worked example 3, Table 5. This is a company's web page, not a reviewed
  article. From 1,000 bbl/d at 0.20 per year to 50 bbl/d it prints 1.735,
  2.836 and 5.47 million bbl for b = 0, 0.5 and 1, and 34.7 and 95 years. The
  page states that its rates can be read as Mscf/d, which gives the gas case.
- M. S. Rahaman, A. Sakib, A. Samad and M. A. Islam,
  [Predicting gas well performance with decline curve analysis: Semutang well 5](https://arxiv.org/abs/2505.12333),
  a conference paper on arXiv. It checks gas only. The paper's rate is
  2.6755 MMscf/d, its limit 0.03 MMscf/d, and the forecast here starts on
  2017-08-01 instead of the paper's 6 August, because the start must be a month
  start. It prints 197.4 MMscf and 335.13 days (D = 0.0134/day, b = 0) and
  3080 MMscf and 22,611 days (Di = 0.0039/day, b = 1). Wellkit gives 197.425,
  335.126, 3080.73 and 22,611.1. The paper truncates 3080.73. Its displayed
  time equation ends in "=2611 days", which contradicts its own formula,
  $(q_i/D_i)(1/q_{ab}-1/q_i)=22{,}611$; its abstract, text and table print
  22,611. The text also gives the rate as 2.7655 once, and its hyperbolic
  case (b = 0.00002) is not used here.

`SegmentedTHM`: [the evaluator](../evaluation/evaluate_thm_phase_forecast.py) runs these cases
through `wellkit.call`. The sources and their limits are in
[the THM options contract](petbox-decline-options.md).

- The printed cases in [decline-promotion.json](cases/decline-promotion.json) give a rate, and the
  volume and time to reach it. With that rate as the limit, the forecast stops at the printed time
  with the printed volume. The author's workbook agrees to a relative $10^{-11}$, plus the
  $10^{-9}$ day of the crossing. The Rfour Energy cases agree within their printed rounding.
- Month by month, oil and gas volumes agree to $10^{-11}$ with the closed integral of each segment
  in 40-digit decimals, with and without a terminal. All segment changes fall inside months, and
  one forecast starts a month after the anchor.
- A GOR that grows with age agrees to $10^{-11}$ with a Gauss-Legendre rule on the decimal rates.
- An outage under each clock gives the volume at the ages that the clock leaves.

The other curves are checked against their
own public `volume` methods.

`PowerRatio`: the ratio is a definition and the volume is the integral of its product with the
primary rate, so the [stability policy](../docs/stability.md#evidence) accepts cases worked by hand
with a source for the definition. The source is the documentation and code of petbox-dca linked
above, which name Fulford (2018). The paper itself was not read. No published case with a
printed answer was found for a ratio that changes with time.
[Eleven cases](cases/power-ratio.json) have their arithmetic written out: slopes of 0.5, 1 and -1,
each limit alone, two slopes, all five parts of the law in one month, zero slopes, a primary rate
that halves, a gas primary with CGR and WGR, and an outage under each clock.
[The evaluator](../evaluation/evaluate_ratio_waterflood_promotion.py) runs them through
`wellkit.call` to a relative $10^{-11}$. Two more integrals, with a constant and an exponential
primary rate, agree with the incomplete gamma function in
[tests/test_multiphase_continuous.py](../tests/test_multiphase_continuous.py).

[A comparison on the same cases](../evaluation/compare_power_ratio.py), run on 2026-12-24:

- petbox-dca 2.3.1 (MIT) has the same law and both limits, and refuses a slope above 1. It
  integrates numerically and differs from the hand values by up to $8\times 10^{-7}$. Wellkit
  differs by less than $2\times 10^{-15}$.
- pyResToolbox 3.10.3 (GPL-3.0, only called) has a power law of time with one slope and no limits.
  It multiplies each step's primary volume by the mean of the ratio at its two ends. The error
  is up to $8\times 10^{-5}$ with steps of one day and $1.2\times 10^{-3}$ with steps of four.
- Neither ages the ratio by days on production.

The forecast does not fit the slopes, does not say whether the ratio will keep its trend, and does
not report when a limit acts. With `maximum=None` a rising ratio has no limit.

## Independent expectations

Run [the evaluator](../evaluation/evaluate_multiphase_continuous.py) through
an installed wheel. Its regular volumes use closed-form integrals with
relative tolerance $3\times 10^{-10}$ and exact expected zeros. Synthetic
cases check leap February, bounds, slopes, availability, continuous cutoffs,
extreme scales, both primary phases, and JSON.
