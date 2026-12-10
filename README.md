# Wellkit

**English** · [Español](README.es.md)

Use Wellkit in Python to estimate how much oil a well might produce, compare maps and explore fluid travel around an injector, or explore how reservoir pressure changes as fluid is produced. Start with one well and its monthly oil totals.

## Install and run a first forecast

You need Python 3.11 or later, Git and access to this private repository. Configure your Git credential manager for HTTPS before cloning. Keep credentials out of the URL. The base package has no required runtime dependencies.

In a POSIX shell, start in an empty directory. These commands install version `0.3.0` from the fixed tag `v0.3.0` into a virtual environment. They copy the example into your own project so it imports the installed package.

```sh
mkdir mi-pronostico
cd mi-pronostico
python -m venv .venv
. .venv/bin/activate
git clone https://github.com/teba-isea/wellkit.git wellkit-src
git -C wellkit-src checkout --detach v0.3.0
python -m pip install --no-deps ./wellkit-src
cp wellkit-src/examples/arps_monthly.py ./arps_monthly.py
python -I arps_monthly.py
```

We tested the commands above on Linux. For PowerShell, the following substitutions are untested. Use `.\.venv\Scripts\Activate.ps1` to activate the environment and `Copy-Item wellkit-src/examples/arps_monthly.py arps_monthly.py` to copy the example.

## What the numbers mean

The example uses **exponential Arps**, a model in which a well's production rate falls by the same fraction over equal time intervals. A *rate* is how fast oil flows, in barrels per day (`bbl/d`). A *volume* is the amount produced over an interval, in barrels (`bbl`).

The [example script](examples/arps_monthly.py) starts with three synthetic monthly volumes for 2024. Each date is the first day of the month. February has 29 days. March has no observation, so the fit skips its volume and keeps the elapsed time.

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

To assess a forecast for a real well, compare it with measured production. To [forecast with your own data](docs/arps-monthly.md), use at least three complete months with positive volumes in the fit window. Unreported months stay as gaps. A measured zero in the window rules out this fit.

## What can you do with Wellkit?

- **Forecast and compare production.** The example above turns one well’s monthly volumes into forecast barrels and closing rates. To compare that forecast with other wells, choose the group and align its monthly records yourself.
- **Compare maps and explore injection.** Two aligned grids show where mapped values differ. For an isolated injector, a specified injection rate and rock properties give an idealized travel time between two distances from the well.
- **Calculate fluid properties and explore pressure changes.** Estimate gas density at a specified pressure and temperature using a supplied gas correction factor and molar mass. A separate closed-reservoir model estimates pressure and production for a single fluid phase with fixed storage and productivity.

The [guide to these workflows](docs/methods.md) explains their inputs and limits. The next proposed workflow connects a well’s history and forecast to a group you choose for comparison. Today you combine those steps in your own script.

The [Python API reference](docs/python-api/README.md) documents the public modules, operations and results.
