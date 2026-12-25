# Monthly associated-phase forecast

The monthly oil and gas forecasts and water cut are stable in Python and JSON.

## Method and sources

A production ratio relates associated and primary volumes on a common surface
reporting basis. For a full calendar month $m$, the associated volume is the
primary interval volume times the effective ratio, with a factor for the stated
units. Petbox DCA's pinned PLYield computes the instantaneous product
$q_s(t)=q_p(t)R(t)$ and integrates it for cumulative production. Its tests
compare the product with the power-law ratio formula. pyResToolbox DCA's pinned
delivery uses primary volume increments times an endpoint-ratio approximation. Its constant-ratio test checks proportional cumulative volumes.
[Petbox PLYield and product](https://github.com/petbox-dev/dca/blob/a37d1506c175707c7dfdc8cc7505f6a35d37efab/petbox/dca/associated.py#L268-L389)
[Petbox closed-form test](https://github.com/petbox-dev/dca/blob/a37d1506c175707c7dfdc8cc7505f6a35d37efab/tests/test_dca.py#L1150-L1173)
[pyResToolbox ratio and delivery](https://github.com/mwburgoyne/pyResToolbox/blob/575c783bfa78b4eb1beaefa352455a64d76a15d2/pyrestoolbox/dca/dca.py#L1520-L1710)
[pyResToolbox constant-ratio test](https://github.com/mwburgoyne/pyResToolbox/blob/575c783bfa78b4eb1beaefa352455a64d76a15d2/pyrestoolbox/tests/test_dca.py#L1047-L1053)

For day count $D_m$ and interval volume $V_{i,m}$ of phase $i$, the three
delivered phases follow these equations. Wellkit defines the calendar-month
delivery convention from the effective interval ratios.

| Primary | Associated phase | Supplied ratio | Interval volume |
| --- | --- | --- | --- |
| Crude oil, STB | Gas, scf | GOR, scf/STB | $V_{g,m}=V_{o,m}GOR_m$ |
| Crude oil, STB | Water, bbl | WOR, bbl/bbl | $V_{w,m}=V_{o,m}WOR_m$ |
| Gas, scf | Condensate, bbl | CGR, bbl/MMscf | $V_{c,m}=V_{g,m}CGR_m/10^6$ |
| Gas, scf | Water, bbl | WGR, bbl/MMscf | $V_{w,m}=V_{g,m}WGR_m/10^6$ |

For each phase, the mean calendar-day rate is $V_{i,m}/D_m$ and cumulative
volume is $\sum_{j=1}^{m}V_{i,j}$ in the supplied forecast window. A month runs
from its first day up to the first day of the next month using the Gregorian
calendar. Oil and condensate are separate surface phases even though both are
reported in barrels. Gas is in standard cubic feet and one MMscf is exactly
1,000,000 scf. The caller declares absolute pressure in psia and temperature in
°F for all gas inputs and ratios and uses the same basis throughout. The model
performs no pressure or temperature conversion. One reporting example is
14.73 psia at 60 °F. [EIA natural gas reporting basis](https://www.eia.gov/dnav/ng/TblDefs/NG_DataSources.html)

For positive primary volume, the effective monthly ratio (before unit
conversion) is

```text
R_eff = integral(q_primary(t) * R(t), month) / integral(q_primary(t), month)
```

A supplied varying schedule contains these interval ratios, or scenario
assumptions directly representing them. A ratio sampled at month-end or an
unweighted time average generally gives a different volume. A continuous ratio
law would need integration with the primary rate over the same interval.
This method makes no inference from histories, fits no ratio law and reports
deterministic scenario arithmetic. The predictions inherit uncertainty in
the primary volumes, ratios and reporting basis. There is no confidence
interval or reservoir, separation, flow or reserves model.

## Water cut

Water cut is the fraction of total produced liquid volume attributable to water.
For oil and water in barrels on the same surface basis and over the same
interval, $f_w=V_w/(V_o+V_w)$. With positive oil volume, this is equivalent to
$WOR/(1+WOR)$. The fraction is dimensionless and ranges from zero to one.
It is undefined at zero total liquid. The calculation inherits uncertainty from
both volume measurements and supplies no uncertainty interval. Low total liquid
volumes can make the fraction sensitive to errors in either measurement.
[SLB Oilfield Glossary, water cut](https://glossary.slb.com/terms/w/water_cut)

## Python contract

- `wellkit.multiphase.forecast_oil(primary, *, gor, wor, gas_basis)` accepts an
  iterable of complete `decline.MonthlyVolume` records in stock-tank barrels or a
  `production.MonthlyForecast`, `production.AvailabilityForecast` or
  `production.MonthlyFallbackForecast` result.
  The monthly forecast contributes future interval volumes after its cutoff
  marker. The availability result contributes realized scenario volumes from
  its `rows`. Bare decline forecasts can be converted explicitly from future
  rows using each row's closing date and interval volume.
- `wellkit.multiphase.forecast_gas(primary, *, cgr, wgr, gas_basis)` accepts an
  iterable of `GasMonthlyVolume(month, volume_scf)` records. An oil record
  cannot be supplied as gas.
- `GasStandard(pressure_psia, temperature_f)` is required for both entry points.
  Pressure must be positive and temperature above absolute zero.
- Each argument is independently a `ConstantRatio(kind, value)` or
  `MonthlyRatios(kind, values)` with a tuple or list of `MonthlyRatio(month, value)` records.
  The kind must be the corresponding uppercase `GOR`, `WOR`, `CGR` or
  `WGR`. Both ratio arguments are required. A zero value represents an
  explicitly zero associated phase. Zero primary volume yields exact zero
  associated volumes and still requires both ratio values.
- Primary intervals use exact `date` values on the first day of each month,
  with one record per month and no gaps. Inputs may be unsorted. A monthly
  ratio schedule must cover exactly the primary months with unique labels.
  There is no gap filling or extrapolation. Inputs represent full calendar-month
  realized volumes. Apply any uptime assumption upstream once.
- The returned `PhaseForecast(gas_basis, rows)` has time-ordered
  `PhaseForecastRow` records with `month`, `days`, `oil`, `gas`,
  `condensate` and `water`. Each present phase has `PhaseVolume` fields
  `volume`, `average_rate`, `cumulative`, and `volume_unit` (`STB`, `scf`
  or `bbl`, with rates in the listed unit per day). Oil-primary rows have
  `condensate=None` and gas-primary rows have `oil=None`. Cumulative volumes
  start at zero for this projection and exclude upstream cumulative balances.
- `wellkit.multiphase.water_cut(*, oil_bbl, water_bbl)` accepts finite,
  nonnegative Python integers or floats, excluding booleans. It returns the
  water fraction or `None` when both volumes are zero. Its input rejection
  code is `invalid_liquid_volume`. Numeric range failures use `numeric_range`.
- The method raises `WellkitError` with the codes below on rejected inputs.
  Volumes and ratios must be finite, nonnegative Python integers or floats,
  excluding booleans. Positive values rounding to zero or outputs exceeding
  binary64 range are rejected. Finite subnormal values can be represented.
  The [JSON API](../docs/python-api/serialization.md#call-with-json-values)
  uses those same operation and parameter names and accepts registered records.

| Code | Condition |
| --- | --- |
| `invalid_primary` | Empty or invalid primary records or invalid volumes |
| `invalid_month` | The label is not a first-of-month date |
| `duplicate_month` | Repeated primary or ratio month |
| `missing_month` | Gap in the primary calendar. The message states how many months are missing and which is the first |
| `invalid_ratio` | Missing selection, malformed ratio records or invalid values |
| `incompatible_ratio` | Ratio kind does not match the argument |
| `ratio_coverage` | Missing or extra months in the ratio schedule |
| `invalid_gas_basis` | Invalid or absent standard-condition declaration |
| `numeric_range` | Numeric input, interval, rate or cumulative outside representable range |

## Independent expectations

The installed-wheel evaluator uses synthetic hand balances. It checks leap
February, oil and gas primary paths, independent ratio selections, zero
primary volume, and the absence of an implicit conversion from liquid
barrels to standard cubic feet. The [water-cut cases](cases/monthly-ratio-window.json)
check hand-calculated liquid fractions to relative tolerance 10⁻¹² for nonzero
fractions and exact equality for zero or undefined fractions. See [evaluation/evaluate_multiphase.py](../evaluation/evaluate_multiphase.py).
