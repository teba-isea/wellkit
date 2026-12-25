# Wellkit

**English** · [Español](https://github.com/teba-isea/wellkit/blob/main/README.es.md)

A Python library for production forecasts, fluid properties and reservoir analysis. Each example states its assumptions and uses synthetic data.

## First forecast: how much oil might this well produce next month?

Use Python 3.11 or later.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install wellkit
```

On Windows PowerShell, activate the environment with `.\.venv\Scripts\Activate.ps1`. For WGS84 geometry install `"wellkit[geodesy]"`. NumPy and SciPy are required; installing without them is unsupported. Wellkit imports them when a calculation needs them.

Save this as `forecast.py` and run `python forecast.py`:

```python
from datetime import date
from wellkit import decline, production

history = [
    decline.MonthlyVolume(month=date(2024, 2, 1), volume_bbl=2677.642),
    decline.MonthlyVolume(month=date(2024, 4, 1), volume_bbl=653.236),
    decline.MonthlyVolume(month=date(2024, 5, 1), volume_bbl=326.088),
]
result = production.forecast_monthly(
    history, decline.Exponential(), as_of=date(2024, 5, 31), months=1
)
june = result.forecast[-1]
print(f"{june.volume_bbl:.2f} bbl; {june.rate_bbl_day:.2f} bbl/d at month end")
```

```text
152.01 bbl; 3.47 bbl/d at month end
```

**152.01 barrels** is the estimated total for June. **3.47 barrels per day** is the rate at the end of June, not the average rate for the month.

These synthetic volumes follow an exponential decline. The model assumes that the rate falls by the same fraction over equal time intervals. March has no report, so the calendar advances without adding an observation. The fit uses data through May 31 and the projection starts June 1. [Adapt `forecast.py` to your monthly oil data](https://github.com/teba-isea/wellkit/blob/main/docs/arps-monthly.md).

Compare declared exponential, harmonic and hyperbolic curves on the same reserved months with `decline.compare_monthly_rate_curves`. The Duong fit is in the separate `wellkit-preview` package. The example reports fit error, reserved-month errors and fit failures, without ranking the curves. [Run the synthetic comparison](https://github.com/teba-isea/wellkit/blob/main/examples/compare_rate_curves.py).

## What's new in 0.8.0

- **The default monthly forecast changes** in `production.forecast_monthly_with_fallback`: it is now `"blended_decline"`, the mean of the fitted decline curve and the recent rate. In one sealed test of Wellkit Lab on Texas oil leases (data and runner not public), the median error per lease was 29.1%, 34.6% and 40.6% at 6, 12 and 24 months, and **totals came out low**: 2.5%, 9.0% and 10.5% too little. The 6 and 12 month figures used a table that declines up to 2.2 points a year faster than the one shipped. Beyond 24 months, histories under 24 reported months, gas and offshore were not tested, and no range of error is offered. [What was measured and where it is weak](https://github.com/teba-isea/wellkit/blob/main/docs/production-methods.md#which-monthly-forecast-to-use)
- `method="lease_scaled"` is still available and gives the numbers of 0.7.0's `starting_rate_range="lease_scaled"`. **The results of the 0.7.0 default, `starting_rate_range="auto"`, cannot be reproduced in 0.8.0**: on 30 synthetic histories, six-month totals with `"lease_scaled"` differed from them by up to 32%. If you need the old numbers, stay on `wellkit==0.7.0`.
- Everything Wellkit exports is stable. Experimental names were removed or moved to `wellkit-preview`, which is not published.
- New: oil and gas material balance, horizontal wells, sour gas, waterflood, tubing pressure, pumping wells, progressing cavity pumps, diluent and water diagnostics. Stable operations accept NumPy numbers.
- Upgrading from 0.7.0? [Read the breaking changes first](https://github.com/teba-isea/wellkit/blob/main/CHANGELOG.md#080): each says what to write instead.

## API stability

Everything Wellkit exports is stable: names receive at least one minor release of deprecation
notice. Methods without enough evidence are in a separate package,
[`wellkit-preview`](https://github.com/teba-isea/wellkit/blob/main/preview/README.md), which is not published.

A function enters Wellkit with its input and result types. Promotion requires both a ready API and evidence suited
to the method. Use the original source, unit review, limit cases and a published
solved case. A simple definition can use a hand-worked case and either cite a
source or say that Wellkit defines it. Correlations also need the data range
and out-of-range behavior. If the original is paywalled, cite a published
worked example and two independent reprints that agree, and state that the
original was not read. Numerical methods need a measured error against an
analytic solution or a published table. Only project-defined rules need field
data. Project-defined options and defaults are judged on their own.

See the [API stability policy](https://github.com/teba-isea/wellkit/blob/main/docs/stability.md).

See the [Python module references](https://github.com/teba-isea/wellkit/blob/main/docs/python-api/README.md) and
[JSON operations](https://github.com/teba-isea/wellkit/blob/main/docs/python-api/serialization.md#call-with-json-values).

Use the [serialization API](https://github.com/teba-isea/wellkit/blob/main/docs/python-api/serialization.md) to store and restore stable inputs and results as strict JSON.

## Where to go next

- **Use it.** Start from a question in the [engineering guides](https://github.com/teba-isea/wellkit/blob/main/docs/methods.md), or run the [forecast workflow example](https://github.com/teba-isea/wellkit/blob/main/examples/production_forecast.py) to inspect fit diagnostics and monthly rows.
- **Look up a calculation.** The [Python API reference](https://github.com/teba-isea/wellkit/blob/main/docs/python-api/README.md) covers the public modules, model options, units, and limits.
- **Improve it.** Show a confusing input, a missing capability, or an unexpected result with a small synthetic case. The [contribution guide](https://github.com/teba-isea/wellkit/blob/main/CONTRIBUTING.md#from-a-use-case-to-a-library-change) explains how to test an idea before adding it to the public API.
- **Verify the wheel.** See the [public benchmark and evaluation results](https://github.com/teba-isea/wellkit/blob/main/docs/benchmark.md).

## Contributing

Read the [contribution guide](https://github.com/teba-isea/wellkit/blob/main/CONTRIBUTING.md) for contribution requirements and commit sign-off. See the [code of conduct](https://github.com/teba-isea/wellkit/blob/main/CODE_OF_CONDUCT.md) and report vulnerabilities through the [security policy](https://github.com/teba-isea/wellkit/blob/main/SECURITY.md).

## License

Wellkit is licensed under the [Apache License 2.0](https://github.com/teba-isea/wellkit/blob/main/LICENSE).

See the [closed-tank example](https://github.com/teba-isea/wellkit/blob/main/examples/closed_tank.py) and [workflow catalog](https://github.com/teba-isea/wellkit/blob/main/specs/catalog.toml).
