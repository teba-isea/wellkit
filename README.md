# Petro Methods

**English** · [Español](README.es.md)

Petro Methods is a Python library for working with oil production data. If you know how many barrels a well produced in each of several months, you can fit a curve to those totals and estimate how much oil it will produce next month. Other methods compare production across wells, work with maps and calculate fluid properties.

## Install and run a first forecast

You need Python 3.11 or later, Git and access to this private repository. Configure your Git credential manager for HTTPS before cloning. Keep credentials out of the URL. The base package has no required runtime dependencies.

In a POSIX shell, start in an empty directory. These commands install version `0.1.0` from the fixed tag `v0.1.0` into a virtual environment. They copy the example into your own project so it imports the installed package.

```sh
mkdir mi-pronostico
cd mi-pronostico
python -m venv .venv
. .venv/bin/activate
git clone https://github.com/teba-isea/petro-methods.git petro-methods-src
git -C petro-methods-src checkout --detach v0.1.0
python -m pip install --no-deps ./petro-methods-src
cp petro-methods-src/examples/arps_monthly.py ./arps_monthly.py
python -I arps_monthly.py
```

In PowerShell, use `.\.venv\Scripts\Activate.ps1` to activate the environment and `Copy-Item petro-methods-src/examples/arps_monthly.py arps_monthly.py` to copy the example.

## What the numbers mean

The example uses **exponential Arps**, a model in which a well's production rate falls by the same fraction over equal time intervals. A *rate* is how fast oil flows, in barrels per day (`bbl/d`). A *volume* is the amount produced over an interval, in barrels (`bbl`).

The [example script](examples/arps_monthly.py) starts with three synthetic monthly volumes for 2024. Each date is the first day of the month. February has 29 days. March has no observation, so the fit skips its volume and keeps the elapsed time.

| Month | Oil produced (bbl, rounded) |
| --- | ---: |
| February | 2677.642 |
| April | 653.236 |
| May | 326.088 |

`prepare` orders the observations. `fit` finds the curve that best matches their monthly volumes. Here the fitted rate starts at 128 bbl/d on February 1 and halves every 29 days. `forecast` starts at the close of May 31 and adds up production over the 30 days of June. The last three lines show both dates.

```text
month_end,volume_bbl,cumulative_bbl,rate_bbl_day
2024-05-31,0.000000000000,0.000000000000,7.098854316124
2024-06-30,152.008832372833,152.008832372833,3.465595916833
```

The May row marks the start of the forecast, when the running total is zero. June contributes **152.01 barrels**, so the forecast total reaches 152.01 barrels. The average rate for June is about 5.07 bbl/d (152.01 ÷ 30). By the close of June 30 the rate has fallen to **3.47 bbl/d**.

These numbers come from data generated for the example. They show how to read the output. Forecast accuracy for a real well needs to be checked against its measured production. The [monthly Arps guide](specs/arps-monthly.md) covers complete months, measured zeros, fit limits and units.

## Other methods

The [method catalog](specs/index.md) links to the inputs, units and limits for each calculation. Most detailed guides are in Spanish.

| To work with… | Start here |
| --- | --- |
| Production forecasts | [Monthly Arps](specs/arps-monthly.md) |
| Production across wells | [Monthly percentiles](specs/typewell-statistics.md) |
| Maps on matching grids | [Cell-by-cell subtraction](specs/grid-subtract-aligned.md) |
| Locations of groups of wells | [Areas and distances from map coordinates](specs/pattern-geometry.md) |
| Dated production records | [Calendar periods and average rates](specs/series-calendar.md) |
| Reservoir pressure and production | [Material balance for a closed, single-phase reservoir](specs/pvt-pss-material-balance.md) |
