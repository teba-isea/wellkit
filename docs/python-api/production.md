# `wellkit.production`

## How much surface oil will a well produce after the cutoff?

`forecast_monthly(history, model, *, as_of, months, start=None) -> MonthlyForecast`
fits one explicit Arps model and integrates the fitted rate over future calendar months.

```python
from datetime import date
from wellkit import decline, production

history = [
    decline.MonthlyVolume(date(2024, 1, 1), 310),
    decline.MonthlyVolume(date(2024, 2, 1), 290),
    decline.MonthlyVolume(date(2024, 3, 1), 310),
    decline.MonthlyVolume(date(2024, 4, 1), 275),
]
result = production.forecast_monthly(
    history, decline.Exponential(), as_of=date(2024, 3, 31), months=2
)
assert result.excluded_months == (date(2024, 4, 1),)
assert result.forecast[-1].cumulative_bbl == 610
```

The synthetic history through March is exactly 10 bbl/d over 31, 29 and 31 days.
The April observation is held out. At constant rate the projection gives
300 bbl in April and 310 bbl in May. April's observed 275 bbl illustrates
the distinction between a projection and an observation.

- Supply complete calendar-month surface oil volumes in bbl, dated on the first day.
  Choose [Exponential, Hyperbolic or experimental FreeB](decline.md#fit_monthly).
- `as_of` is a calendar month end. `start` is the optional first day of the fit
  window. The fit uses observations from that day through `as_of`, inclusive.
  Outside this window only record shape and month labels are checked. For a
  historical forecast use data and model settings available at that cutoff.
- `used_months` and `excluded_months` list the supplied month labels in chronological
  order. Missing months stay absent. Duplicate dates, partial months and measured
  zeros inside the fit window raise `wellkit.WellkitError`. The fit also enforces
  its model's observation count and identification limits.
- `fit` includes the fitted model and squared error in bbl². Inspect
  `fit.identification` for fixed models or `fit.quality` for FreeB.
- `forecast[0]` marks the cutoff with zero incremental and cumulative production.
  The next `months` rows contain full-month volume and cumulative volume since
  cutoff in bbl, and the instantaneous closing rate in bbl/d. A zero horizon
  returns only the cutoff row. Each interval needs a representable next day.
  The result labels these quantities with `volume_basis="surface"`,
  `volume_unit="bbl"` and `rate_unit="bbl/d"`.

The choice of model is a user assumption. Estimating predictive skill requires
validation on observations withheld from fitting and model selection.
[Rolling forecasting origin](https://otexts.com/fpp3/tscv.html)

The workflow composes the existing [monthly fit](../../specs/arps-monthly.md),
[fixed-b fit](../../specs/arps-general-fit.md), [free-b fit](../../specs/arps-free-b.md)
and [integrated curves](../../specs/arps-general.md).
[Arps (1945), Analysis of Decline Curves](https://doi.org/10.2118/945228-G)
· [Runnable example](../../examples/production_forecast.py)
