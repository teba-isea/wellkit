# Wellkit

**English** · [Español](https://github.com/teba-isea/wellkit/blob/main/README.es.md)

A Python library for production forecasts, fluid properties and reservoir analysis. Each example states its assumptions and uses synthetic data.

## First forecast: how much oil might this well produce next month?

Use Python 3.11 or later. Install the development version from the root of this checkout.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install .
```

On Windows PowerShell, activate the environment with `.\.venv\Scripts\Activate.ps1`. For WGS84 geometry use `python -m pip install ".[geodesy]"`. To install the published release from PyPI, run `python -m pip install wellkit`.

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

Compare declared exponential, harmonic, hyperbolic and Duong curves on the same reserved months with `decline.compare_monthly_rate_curves`; its Duong candidate is experimental. The example reports fit error, reserved-month errors and fit failures, without ranking the curves. [Run the synthetic comparison](examples/compare_rate_curves.py).

## API stability

| Tier | Modules | Compatibility |
| --- | --- | --- |
| Stable | `production`, `decline`, `typewell`, `series`, `sweep`, `patterns`, `spatial`, `fluids` | Stable names receive at least one minor release of deprecation notice. The policy lists experimental exceptions. |
| Experimental | `reservoir`, `multiphase`, `ratio_fit`, `production_clock`, `statistical_decline`, `statistical_batch` | Experimental exports may change in any minor release. First access to one warns once per module per Python process. |

[Black-oil properties](docs/python-api/fluids.md#oil),
[gas from composition](docs/python-api/fluids.md#gas_from_composition),
[binary gas viscosity](docs/python-api/fluids.md#binary_gas_viscosity),
[water properties](docs/python-api/fluids.md#water),
[dry gas from specific gravity](docs/python-api/fluids.md#gas_from_gravity),
[gas volume factor from Z](docs/python-api/fluids.md#gas_volume_factor_from_z) and
[Kestin brine viscosity](docs/python-api/fluids.md#water-correlations) are stable
exports of `fluids`, available through `wellkit.call`.

Functions can become stable with their input and result types inside an
experimental module. Promotion requires both a ready API and evidence suited
to the method. Use the original source, unit review, limit cases and a published
solved case. A simple definition can use a hand-worked case and either cite a
source or say that Wellkit defines it. Correlations also need the data range
and out-of-range behavior. If the original is paywalled, cite a published
worked example and two independent reprints that agree, and state that the
original was not read. Numerical methods need a measured error against an
analytic solution or a published table. Only project-defined rules need field
data. Mark project-defined options and defaults separately.

See the [API stability policy](https://github.com/teba-isea/wellkit/blob/main/docs/stability.md).

Stable operations include monthly phase forecasts and water cut, monthly
ratio derivation, declared interval and monthly history, geometric time grids,
the statistical curve objective, and constant-property productivity for
centered vertical wells in rectangles and disks, and full-width fractures between two slabs.
See the [Python module references](docs/python-api/README.md) and
[JSON operations](docs/python-api/serialization.md#call-with-json-values).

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

See the [closed-tank example](examples/closed_tank.py) and [workflow catalog](specs/catalog.toml).
