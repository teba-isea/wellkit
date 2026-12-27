# Python API

Start with an engineering question in the [workflow catalog](../../specs/catalog.toml). The public modules below expose typed records and functions. Modules with a leading underscore are private.

The [API stability policy](../stability.md) holds the deprecation policy and what was removed or moved.

| Module | Use it to | Reference |
| --- | --- | --- |
| `wellkit.field` | Questions about a whole field from tables: rates now, rate changes, forecast, diluent need, suspect tests, job outcomes | [field.md](field.md) |
| `wellkit.tables` | Spreadsheets and exports into standard tables, with every row and changed cell accounted for | [tables.md](tables.md) |
| `wellkit.production` | Forecast monthly oil and compare the fitted curve, a rescaled curve and persistence; forecast wells that stop and restart | [production.md](production.md) |
| `wellkit.multiphase` | Forecast associated phases from monthly oil or gas volumes | [multiphase.md](multiphase.md) |
| `wellkit.production_clock` | Prepare as-of monthly history and select a forecast clock | [production-clock.md](production-clock.md) |
| `wellkit.statistical_decline` | Score a curve against data | [statistical-decline.md](../statistical-decline.md) |
| `wellkit.ratio_fit` | Derive, fit and project effective associated-phase ratios | [ratio-fit.md](ratio-fit.md) |
| `wellkit.decline` | Fit decline curves to monthly volumes or rate data, project them on a calendar, cut them at economic limits | [decline.md](decline.md) |
| `wellkit.typewell` | Align well histories, compute P10/P50/P90 by month, fill event values, forecast the P50 well | [typewell.md](typewell.md) |
| `wellkit.series` | Calendar periods, rates from volumes, reductions, comparisons, interpolation, trend fits and discounting | [series.md](series.md) |
| `wellkit.spatial` | Grid arithmetic, interpolation (IDW, thin plate, kriging), masks, contours, polygon overlay and area integrals | [spatial.md](spatial.md) |
| `wellkit.patterns` | Pattern membership, monthly allocation and aggregation, pattern geometry | [patterns.md](patterns.md) |
| `wellkit.sweep` | Streamlines, travel times, fronts and injector–producer allocation from a flow field | [sweep.md](sweep.md) |
| `wellkit.fluids` | Oil, water and gas properties from correlations or composition | [fluids.md](fluids.md) |
| `wellkit.pumped_test` | One record for a well test, used by every calculation that reads tests; the pump constant in force on a date | [pumped_test.md](pumped_test.md) |
| `wellkit.quality` | Flag wrong values, outliers, stops and level shifts; robust straight line | [quality.md](quality.md) |
| `wellkit.well_allocation` | Compare well tests with monthly volumes, share a total | [well_allocation.md](well_allocation.md) |
| `wellkit.diagnostics` | Water-oil ratio and its derivative, Hall plot of an injector | [diagnostics.md](diagnostics.md) |
| `wellkit.reservoir` | Tank material balance, well-geometry productivity, pressure schedules, physical type-curve fits, radial and aquifer responses, oil and gas in place by material balance and from volumes | [reservoir.md](reservoir.md) |
| `wellkit.well` | Pumping wells in field units: pressure from a fluid level, static dry gas column and oil inflow from tests | [well.md](well.md) |
| `wellkit.pcp` | Progressing cavity pumps in field units: displacement, volumetric efficiency, your bench curve, efficiency from surface rates and hydraulic torque | [pcp.md](pcp.md) |
| `wellkit.pump_choice` | Your own list of progressing cavity pumps against one rate and two pressures: speeds, margins, broken and unknown limits | [pump_choice.md](pump_choice.md) |
| `wellkit.survey` | Deviated and horizontal wells: vertical depth, dogleg, pump seat and rod-tubing contact | [survey.md](survey.md) |
| `wellkit.rods` | Rod string of a progressing cavity pump: surface torque, stress and torque margin | [rods.md](rods.md) |
| `wellkit.gas_deliverability` | Open flow and rate at a sandface pressure from a multi-rate gas well test | [gas_deliverability.md](gas_deliverability.md) |
| `wellkit.heavy_oil` | Heavy oil viscosity, volume factor and density with gas, from measured values | [heavy_oil.md](heavy_oil.md) |
| `wellkit.viscosity` | Dead oil viscosity at another temperature from two or more measurements | [viscosity.md](viscosity.md) |
| `wellkit.finite_aquifer` | Water influx from a sealed radial aquifer: Fetkovich and Carter-Tracy | [finite_aquifer.md](finite_aquifer.md) |
| `wellkit.forecast_range` | 80 % range of a monthly forecast and of the total of wells, from past forecasts | [forecast_range.md](forecast_range.md) |
| `wellkit.last_test` | Rate or intake pressure now from the last test, with a learned range and when to test again | [last_test.md](last_test.md) |
| `wellkit.outcome` | What was measured after a job, against a baseline fixed at the job date | [outcome.md](outcome.md) |
| `wellkit.changes` | Change in net crude between two tests, split into factors, and wells ranked by it | [changes.md](changes.md) |
| `wellkit.diluent` | Crude mixed with diluent: gravity, dead viscosity, diluent for a target, implied crude gravity and net crude | [diluent.md](diluent.md) |
| `wellkit.diluent_plan` | Diluent of several wells: need against injection, and a total split by need | [diluent_plan.md](diluent_plan.md) |
| `wellkit.tubing` | Pressure along the production tubing, liquid or gas and liquid, the rates where well, pump and tubing balance, critical choke flow and the gas rate that lifts liquids | [tubing.md](tubing.md) |
| `wellkit.relative_permeability` | Corey and LET water and oil curves, and their fit to measured rows with uncertainty | [relative_permeability.md](relative_permeability.md) |
| `wellkit.waterflood` | How water displaces oil along a line: front, breakthrough, recovery and water cut | [waterflood.md](waterflood.md) |
| You want | Call | Not |
| --- | --- | --- |
| Heavy oil with gas from a measured dead viscosity, 6 to 22.3 degAPI | `heavy_oil.state` | `fluids.oil`, which works from correlations (and can be tuned to a measured Pb and Bo) |
| A measured dead viscosity at another temperature | `viscosity.viscosity_at` | `fluids.oil_dead_viscosity`, which estimates it without a measurement |
| Gas and liquid up the tubing | `tubing.gas_liquid_pressure` | `tubing.tubing_pressure` is liquid only |
| Volumetric efficiency from surface rates | `pcp.surface_efficiency` | `pcp.volumetric_efficiency` needs intake fluid properties |
| Which pump of your list | `pump_choice.check_pumps` | |
| What a well does now, and when to test it again | `last_test` | `quality` flags wrong rows, `changes` splits the difference between two tests |
| Why net crude moved between two tests | `field.rate_changes` for a table of tests, `changes.explain_change` for one pair you built | |
| A forecast, then its range | `production.forecast_monthly_with_fallback`; `forecast_range` ranges the activity forecast | |
| Several horizons of back forecasts | `production.back_forecast_horizons` | `back_forecast_activity` is one horizon |

The technical specification of each method, with sources, derivations and validation cases, is in [`specs/`](../../specs/index.md).

## Conventions

**Plain Python in, frozen records out.** Inputs include numbers, `datetime.date` values, tuples and frozen dataclasses. Stable operations also take NumPy integers, floats (`float32` included) and booleans, and one-dimensional arrays where a list is expected: the answer is that of the plain number of equal value, and results hold plain Python numbers, with two exceptions: an array given in a record field that takes one number stays as given, and `series.group_observations` returns an observation value that is not a NumPy number, such as an array, as it was given. Text, `Decimal`, a boolean given as a number, an array where one number is expected and a masked array are not converted: in a masked array pass `None` for a missing value, or fill it. Use [the serialization API](serialization.md) to store and restore stable results and specs, including nested records and ISO dates. The library does no I/O and keeps no state between calls. NumPy and SciPy are installed as runtime dependencies. Stable module imports leave them unloaded until a calculation needs them.

**A model choice is a record.** The caller selects a model or method with a frozen spec record such as `decline.Exponential()` or `spatial.Kriging(...)`. The stable codec stores the public record name, such as `series.Sum`, with its fields. Select the model, regime and any missing-data policy explicitly.

**Units are in the names.** Field and argument names carry their unit (`volume_bbl`, `pressure_psia`, `permeability_m2`). Each method keeps the unit system of its source correlation. Where a method accepts a declared unit, the unit is an explicit argument, never inferred from a label.

**Defaults are explicit.** An argument that changes the physical or statistical meaning of a result has no default. Numerical controls such as tolerances and evaluation budgets have verified defaults, listed in each reference, and can be overridden.

**One exception type.** Every rejected request raises `wellkit.WellkitError`, a subclass of `ValueError`. Stable modules supply a reason from the [error-code catalog](error-codes.md). Insufficient data that a method can report, such as a month with too few wells for a percentile, comes back as an explicit empty or status field in the result, not as an exception and never as a zero.

**JSON calls.** Use [`wellkit.call`](serialization.md#call-with-json-values) to send JSON requests to stable functions and receive an operation version with each response.

**Versions.** `wellkit.__version__` gives the installed version. Record it with any stored result.

## Example

```python
from datetime import date
from wellkit import decline, dumps

history = [
    decline.MonthlyVolume(month=date(2024, 2, 1), volume_bbl=2677.6419958899164),
    decline.MonthlyVolume(month=date(2024, 4, 1), volume_bbl=653.2356053642561),
    decline.MonthlyVolume(month=date(2024, 5, 1), volume_bbl=326.08803467783173),
]
fit = decline.fit_monthly(history, decline.Exponential())
rows = decline.forecast(fit.model, as_of=date(2024, 5, 31), months=1)
payload = dumps(rows[1:])
```

`rows[0]` marks the cutoff. The payload contains only future months. Store the
fit window, cutoff, horizon, units, model settings, input revision and Wellkit
version alongside it to reproduce the forecast.
