# Wellkit

**English** · [Español](https://github.com/teba-isea/wellkit/blob/main/README.es.md)

A Python library for production forecasts, fluid properties and reservoir analysis. Each example states its assumptions and uses synthetic data.

**Running pumped heavy oil wells?** [Start here: from your workbook to seven answers](https://github.com/teba-isea/wellkit/blob/main/docs/getting-started.md).

## From a field workbook to questions about each well

`wellkit[tables]` is **not on PyPI yet**: the released 0.9.0 has no `tables` or `field`. Install from a copy of this repository:

```sh
git clone https://github.com/teba-isea/wellkit
cd wellkit
python -m pip install ".[tables]"
```

```python
from datetime import date
from wellkit import field, tables

raw = tables.read_raw("field.xlsx", sheet="Pruebas", header_rows=3)
print(tables.match_columns(raw, "tests"))  # how each header was understood; doubts are listed, never guessed
tests = tables.clean(raw, "tests", columns={"Bruta (BPD)": "liquid_with_diluent_stb_day"},
                     constants={"water_cut_basis": "with_diluent", "diluent_injection": "below_pump"})
print(tests)                               # rows accepted, rows set aside with the reason, cells changed
today = date(2025, 1, 10)
print(field.rates_now(tests.rows, as_of=today, compute_missing_rates=True))     # oil today, 80 % range
print(field.rate_changes(tests.rows, as_of=today, compute_missing_rates=True))  # who lost oil, and why
```

Change the file, sheet, header row, column and constants to what your workbook says. When a header, date or number could mean two things, the library stops and names the argument that settles it. Have a pandas table with the standard column names? Pass it straight to `field`.

See [cleaning a workbook](https://github.com/teba-isea/wellkit/blob/main/docs/python-api/tables.md), [the field questions](https://github.com/teba-isea/wellkit/blob/main/docs/python-api/field.md) and [the step-by-step guide](https://github.com/teba-isea/wellkit/blob/main/docs/getting-started.md).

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

Fit Arps, Duong, SEPD or PLE to dated rates or monthly production, then compare
their errors on the same reserved months with `decline.compare_monthly_rate_curves`.
The example reports the scores and fit statuses in request order.
[Run the synthetic comparison](https://github.com/teba-isea/wellkit/blob/main/examples/non_arps_rate_fits.py).

## Released and unreleased

`pip install wellkit` gives 0.9.0. This page and the other pages of the `main` branch also describe work
that is **not released**: the modules `changes`, `diluent_plan`, `field`, `finite_aquifer`,
`forecast_range`, `gas_deliverability`, `heavy_oil`, `last_test`, `outcome`, `pump_choice`,
`pumped_test`, `quality`, `relative_permeability`, `rods`, `survey`, `tables`, `viscosity` and
`well_allocation`, the Duong, SEPD and PLE rate fits, the Fetkovich type-curve match and other new
functions and options. The [changelog](https://github.com/teba-isea/wellkit/blob/main/CHANGELOG.md) lists them
under Unreleased.

## What's new in 0.9.0

- New: `production.monthly_volumes_from_daily` sums daily volumes by calendar month and gives the forecast only the months in which every day is known. **A missing day is never estimated.** [Daily volumes to months](https://github.com/teba-isea/wellkit/blob/main/docs/python-api/production.md#daily-volumes-to-months)
- `fluids.oil` answers more oils: gas gravity to 1.7, tank gravity to 57 °API and Rsb to 2200 scf/STB. Results for inputs that 0.8.0 accepted are unchanged. **With gas gravity above 0.95 the bubblepoint is about 20 % off**, and oils under 16.5 °API are refused. [Measured errors](https://github.com/teba-isea/wellkit/blob/main/specs/pvt-oil-checked-state.md#measured-error)
- Upgrading from 0.8.0? [Read what can surprise you](https://github.com/teba-isea/wellkit/blob/main/CHANGELOG.md#090). From 0.7.0, read also the [breaking changes of 0.8.0](https://github.com/teba-isea/wellkit/blob/main/CHANGELOG.md#080).

## API stability

Everything Wellkit exports is stable, except what the stability policy lists as **experimental**
(not validated against measurements, on `main` only): stable names receive at least one minor release of
deprecation notice. Methods without enough evidence are in a separate package,
[`wellkit-preview`](https://github.com/teba-isea/wellkit/blob/main/preview/README.md), which is not published.
The experimental calculations are the exception: they are in Wellkit and do not yet meet the rule below.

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
