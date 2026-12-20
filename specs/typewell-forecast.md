# P50 forecast of monthly volumes in bbl

## Scope and traceability

Independent implementation for the capability in TODO.md line 28 at base
`ccf407d892ef1231eb63a18408c25ac2774be57e`:
`- [ ] Forecast of the P50 series with the decline engine.`
TODO and any file from #10 are not modified. Initial scope is P50 of **complete
monthly oil volumes in bbl** and **exponential** Arps.
Daily rates are not forecast as volumes and units are not converted.
There is no duplicate fit: the public APIs of
[typewell.statistics](typewell-statistics.md) and [decline.arps_monthly](arps-monthly.md)
are composed.

Other engines, daily rates, m³, unit mixtures, normalizations with units other
than bbl, partial months, coverage weighting, uncertainty and normality
validation remain open. Forecasting the historical P50 is a deterministic curve
fitted to per-month medians; it is not the probabilistic P50 of a distribution of
individual forecasts. There is no verified parity with third-party tools, new
dependencies or vendor data. Method defined by Wellkit: the monthly median calendar adapter
and deterministic forecast are defined in this contract; the exponential engine
and its public sources are in arps-monthly.md.

## Input and runnable example

```python
from datetime import date
from wellkit.typewell import OffsetValue, forecast_p50

# 10 bbl/d constantes; febrero bisiesto=290, abril=300 y mayo=310 bbl.
rows = [OffsetValue(c, offset, factor * volume)
        for offset, volume in [(1, 290), (3, 300), (4, 310)]
        for c, factor in [('A', 0.8), ('B', 1), ('C', 1.2)]]
result = forecast_p50(
    rows, value_unit='bbl', base_month=date(2024, 1, 1), min_count=3,
    fit_start=date(2024, 2, 1), fit_stop=date(2024, 6, 1),
    as_of=date(2024, 5, 31), months=1,
)
assert [r.month for r in result.fit_data.observations] == [
    date(2024, 2, 1), date(2024, 4, 1), date(2024, 5, 1)]
assert abs(result.projection[-1].volume_bbl - 300) < 1e-10
```

`forecast_p50(observations, *, value_unit, base_month, min_count, fit_start,
fit_stop, as_of, months, max_decline_per_day=1.0)` receives a finite iterable of
`OffsetValue` from the public statistics API. Its rules of unique ID/month,
types, finiteness, non-negativity and absolute coverage `min_count` are kept.
The caller certifies that values represent comparable complete-month volumes.
The label cannot detect incorrectly labeled daily data.

`value_unit` is required and must be exactly the string `'bbl'`. `'bbl/day'`,
`'bbl/month'`, `'m3'` and any other label are rejected to avoid confusing
magnitude and unit: the integration month is defined by the row, its volume unit
is bbl. It is not multiplied or divided by days in the month. Dimensionless
factors are only admissible if their results remain expressed in bbl; factor
dimensions are not inferred nor physical comparability checked.

Required `base_month` is strictly datetime.date on day 1: offset 0 represents
that complete month. Integer offset is added by calendar index, not by approximate
30-day durations. Negative offsets are admitted. This resolves a synthetic
calendar convention for the aggregate series; if different anchors per completion
were used, it does not reconstruct their original dates. The caller explicitly
chooses the calendar to fit. Gaps and actual durations are preserved, including
leap February and year changes.

Required `fit_start` and `fit_stop` are month starts and define a non-empty window
`[fit_start, fit_stop)`. There is no automatic selection of a favorable window,
automatic zero removal or coverage relaxation.
`as_of` is a strict month-end date and must close the entire fit window and all
supplied historical months, even those with insufficient coverage.
Projecting onto months with historical rows is not allowed. A close after the
history may be chosen, without adding intermediate historical rows.
`months` is a non-negative integer (not bool). `max_decline_per_day` is a positive
finite int/float (not bool); it is passed to the engine without altering its
restrictions.

## Rules, outputs and conservation

1. Unit, input dates, window, horizon and decline limit are validated.
2. `monthly_percentiles(observations, min_count=min_count)` is called.
   It counts only completions with a finite value. Zero counts; None, NaN and
   infinities do not. A duplicate ID/offset pair fails even if null. Each P50 is
   the interpolated central quantile of contract #10, not a mean.
3. Each offset is mapped to the supplied calendar. `history` keeps all returned
   rows and their coverage; completely absent months are not invented.
4. Only P50 values other than None are converted to `arps_monthly.Observation`.
   `prepare(..., start=fit_start, stop=fit_stop)` selects the window.
   An insufficiently covered P50 remains None in history and absent from the fit.
   A zero P50 remains zero: if inside, `fit` rejects it; if outside, history keeps
   it and it does not participate in the fit.
5. `fit(prepared, max_decline_per_day=...)` performs the single fit; its anchor is
   fit_start, even if the first selected observation is later.
6. `forecast(model, as_of=as_of, months=months)` produces the projection.

Returns immutable `P50Forecast(history, fit_data, fit_result, projection)`:

- `history`: chronological tuple of `P50History(month, offset_months, count,
  volume_bbl)`. `volume_bbl=None` indicates insufficient coverage; not zero or a
  volume observation. It also keeps months outside the window.
- `fit_data`: public Arps `Prepared` with complete selected observations and
  fit_start anchor. It does not compress the calendar.
- `fit_result`: `FitResult` of the exponential core, with parameters, SSE in bbl²
  and engine identification warnings, without reinterpreting them.
- `projection`: tuple of public `ForecastRow`: month_end close, incremental
  volume in bbl, cumulative from as_of in bbl and instantaneous rate in bbl/d.
  It includes the initial zero-increment/cumulative row by forecast contract;
  that row is not a historical zero. With months=0 only that row is returned.

All historical months are checked to be integrable completely with datetime.date;
December 9999 falls outside that domain. The final integration limit and initial
projection instant must be representable, even with zero horizon. Input is not
modified. Output constructors are dataclass containers; the function applies
validations.

## Errors and inherited limits

`ForecastError(ValueError)` exposes a stable `.code` for the adapter:

| Code | Condition |
| --- | --- |
| unsupported_unit | Unit other than the string bbl |
| invalid_month | base_month/fit_start/fit_stop is not a month-start date |
| invalid_window | fit_start >= fit_stop |
| invalid_as_of | as_of is not a month-end date |
| invalid_months | Horizon not a non-negative integer or bool |
| invalid_decline_limit | Limit not positive/finite or invalid type |
| calendar_domain | Historical month or projection limit not representable |
| projection_overlap | Close before window end or before a historical month |

Public statistics errors (`StatisticsError`, including empty, duplicates and
invalid min_count) and Arps errors (`ValueError`, `FitError`) propagate.
There is no silent recovery, partial results or retry with other parameters.
A failing iterator keeps its Python exception.
A window without valid P50 values fails in prepare. Fewer than three positive
volumes, any zero inside the window, an upper limit or an unidentifiable profile
fail in fit. The numerical search limitations and absence of confidence intervals
documented by Arps are kept.

## Analytic cases and acceptance

[cases/typewell-forecast.json](cases/typewell-forecast.json) fixes synthetic
inputs and results with units. Median of 0.8V,V,1.2V is V; for constant rate
10 bbl/d, V=10×days. Zero December falls outside the window, January with only
null keeps count=0, March is completely absent. February, April and May are
290,300,310 bbl. The fit recovers q0=10 and D=0 and June projects 300 bbl.
These results are not generated with the tested method.

Another case uses q0=128 and half-life 29 days from 2024-02-01, building volumes
with the independent formula `128 / D * (2**(-a/29) - 2**(-b/29))`, D=ln(2)/29.
The test also fixes June=152.00883237283335 bbl and final rate
3.4655959168331627 bbl/d. It checks fit and projection through the public API
with gaps, never through a rate treated as volume. Tolerances: constant
1e-10 bbl; declining 1e-6 bbl, 1e-7 bbl/d, D 1e-9/day, q0 1e-6 bbl/d.

`tests/test_typewell_forecast.py` checks end to end, insufficient coverage inside
the window, zero inside/outside, exclusive stop, required units, propagated
errors, dates, calendar domain, iterators, permutation, immutability, zero
horizon and year crossing. The PR records exact tested SHA, wheel and full suite
using the installed API with Python -I outside the checkout. Other versions/
platforms and vendor data are not verified.
