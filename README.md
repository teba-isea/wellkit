# Petro Methods

**English** · [Español](README.es.md)

Petro Methods is a Python library for forecasting oil production. Give it a well’s monthly totals in barrels to estimate production for the next month. Other methods compare production across wells, work with maps and calculate fluid properties.

## Install and run a first forecast

You need Python 3.11 or later, Git and access to this private repository. Configure your Git credential manager for HTTPS before cloning. Keep credentials out of the URL. The base package has no required runtime dependencies.

In a POSIX shell, start in an empty directory. These commands install version `0.2.0` from the fixed tag `v0.2.0` into a virtual environment. They copy the example into your own project so it imports the installed package.

```sh
mkdir mi-pronostico
cd mi-pronostico
python -m venv .venv
. .venv/bin/activate
git clone https://github.com/teba-isea/petro-methods.git petro-methods-src
git -C petro-methods-src checkout --detach v0.2.0
python -m pip install --no-deps ./petro-methods-src
cp petro-methods-src/examples/arps_monthly.py ./arps_monthly.py
python -I arps_monthly.py
```

We tested the commands above on Linux. For PowerShell, the following substitutions are untested. Use `.\.venv\Scripts\Activate.ps1` to activate the environment and `Copy-Item petro-methods-src/examples/arps_monthly.py arps_monthly.py` to copy the example.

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

## Other methods

The [methods by task](docs/methods.md) guide explains what data each calculation needs and what it returns. The [Python API reference](docs/python-api/README.md) documents every public module, operation and result. The technical references below are in Spanish.

| To work with… | Start here |
| --- | --- |
| Production forecasts | [Monthly Arps](specs/arps-monthly.md) |
| Production across wells | [Monthly percentiles](specs/typewell-statistics.md) |
| Maps on matching grids | [Cell-by-cell subtraction](specs/grid-subtract-aligned.md) |
| Locations of groups of wells | [Areas and distances from projected coordinates](specs/pattern-geometry.md) |
| Dated production records | [Calendar periods and average rates](specs/series-calendar.md) |
| Reservoir pressure and production | [Material balance for a closed, single-phase reservoir](specs/pvt-pss-material-balance.md) |
