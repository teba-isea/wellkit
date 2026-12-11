# Wellkit

**English** · [Español](https://github.com/teba-isea/wellkit/blob/main/README.es.md)

Use Wellkit in Python to estimate how much oil a well might produce, compare maps and explore fluid travel around an injector, or explore how reservoir pressure changes as fluid is produced. Start with one well and its monthly oil totals.

## Install and run a first forecast

You need Python 3.11 or later. Wellkit has no runtime dependencies.

Once Wellkit is available on PyPI, install it in a virtual environment and run the synthetic monthly Arps example.

```sh
python -m venv .venv
. .venv/bin/activate
pip install wellkit
curl -fsSLO https://raw.githubusercontent.com/teba-isea/wellkit/v0.3.1/examples/arps_monthly.py
python -I arps_monthly.py
```

In PowerShell, activate the environment with `.\.venv\Scripts\Activate.ps1` and download the example with `curl.exe`.

In a uv project, install with `uv add wellkit` and run the downloaded example with `uv run python -I arps_monthly.py`.

To install from the public repository at the pinned tag `v0.3.1`, use `pip install "git+https://github.com/teba-isea/wellkit.git@v0.3.1"`. This option requires Git.

## What the numbers mean

The example uses **exponential Arps**, a model in which a well's production rate falls by the same fraction over equal time intervals. A *rate* is how fast oil flows, in barrels per day (`bbl/d`). A *volume* is the amount produced over an interval, in barrels (`bbl`).

The [example script](https://github.com/teba-isea/wellkit/blob/main/examples/arps_monthly.py) starts with three synthetic monthly volumes for 2024. Each date is the first day of the month. February has 29 days. March has no observation, so the fit skips its volume and keeps the elapsed time.

| Month | Oil produced (bbl, rounded) |
| --- | ---: |
| February | 2677.642 |
| April | 653.236 |
| May | 326.088 |

`decline.fit_monthly` with `decline.Exponential()` finds the curve that best matches the monthly volumes. Here the fitted rate starts at 128 bbl/d on February 1 and halves every 29 days. `decline.forecast` starts at the close of May 31 and adds up production over the 30 days of June. The last three lines show both dates.

```text
month_end,volume_bbl,cumulative_bbl,rate_bbl_day
2024-05-31,0.000000000000,0.000000000000,7.098854316124
2024-06-30,152.008832372833,152.008832372833,3.465595916833
```

The forecast total starts at zero at the close of May. June is the first forecast month, so its **152.01 barrels** are also the cumulative volume. Dividing that volume by 30 days gives an average rate of about 5.07 bbl/d. By the close of June 30 the rate has fallen to **3.47 bbl/d**.

To assess a forecast for a real well, compare it with measured production. To [forecast with your own data](https://github.com/teba-isea/wellkit/blob/main/docs/arps-monthly.md), use at least three complete months with positive volumes in the fit window. Unreported months stay as gaps. A measured zero in the window rules out this fit.

## What can you do with Wellkit?

- **Forecast and compare production.** The example above turns one well’s monthly volumes into forecast barrels and closing rates. To compare that forecast with other wells, choose the group and align its monthly records yourself.
- **Compare maps and explore injection.** Two aligned grids show where mapped values differ. For an isolated injector, a specified injection rate and rock properties give an idealized travel time between two distances from the well.
- **Calculate fluid properties and explore pressure changes.** Estimate gas density at a specified pressure and temperature using a supplied gas correction factor and molar mass. A separate closed-reservoir model estimates pressure and production for a single fluid phase with fixed storage and productivity.

The [guide to these workflows](https://github.com/teba-isea/wellkit/blob/main/docs/methods.md) explains their inputs and limits. In your own script, you can compare a well’s history and forecast with a group you choose.

The [Python API reference](https://github.com/teba-isea/wellkit/blob/main/docs/python-api/README.md) documents the public modules, operations and results.

## Contributing

Read the [contribution guide](https://github.com/teba-isea/wellkit/blob/main/CONTRIBUTING.md) for contribution requirements and commit sign-off. See the [code of conduct](https://github.com/teba-isea/wellkit/blob/main/CODE_OF_CONDUCT.md) and report vulnerabilities through the [security policy](https://github.com/teba-isea/wellkit/blob/main/SECURITY.md).

## License

Wellkit is licensed under the [Apache License 2.0](https://github.com/teba-isea/wellkit/blob/main/LICENSE).
