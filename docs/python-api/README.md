# Python API

[Documentation](../index.md) · [Getting started](../getting-started.md)

Every public module, by task. Names that start with an underscore are private. The [workflow catalog](../../specs/catalog.toml) lists the same operations for programs.

The [API stability policy](../stability.md) holds the deprecation policy and what was removed or moved.

Modules marked **E** are experimental: a name or a rule can change in any release. [What is released, experimental or measured](../status.md).

## Your wells, from tables

| Module | Use it to |
| --- | --- |
| [`field`](field.md) **E** | Questions about a whole field from tables: rates now, rate changes, forecast, diluent need, suspect tests, job outcomes |
| [`tables`](tables.md) **E** | Spreadsheets and exports into standard tables, with every row and changed cell accounted for |

## One well test or a few

| Module | Use it to |
| --- | --- |
| [`pumped_test`](pumped_test.md) | One record for a well test, used by every calculation that reads tests; the pump constant in force on a date |
| [`quality`](quality.md) **E** | Flag wrong values, outliers, stops and level shifts; robust straight line |
| [`last_test`](last_test.md) **E** | Rate or intake pressure now from the last test, with a learned range and when to test again |
| [`changes`](changes.md) | Change in net crude between two tests, split into factors, and wells ranked by it |
| [`outcome`](outcome.md) **E** | What was measured after a job, against a baseline fixed at the job date |
| [`well_allocation`](well_allocation.md) | Compare well tests with monthly volumes, share a total |

## Production forecasts

| Module | Use it to |
| --- | --- |
| [`production`](production.md) | Forecast monthly oil and compare the fitted curve, a rescaled curve and persistence; forecast wells that stop and restart |
| [`decline`](decline.md) | Fit decline curves to monthly volumes or rate data, project them on a calendar, cut them at economic limits |
| [`forecast_range`](forecast_range.md) | 80 % range of a monthly forecast and of the total of wells, from past forecasts |
| [`typewell`](typewell.md) | Align well histories, compute P10/P50/P90 by month, fill event values, forecast the P50 well |
| [`multiphase`](multiphase.md) | Forecast associated phases from monthly oil or gas volumes |
| [`ratio_fit`](ratio-fit.md) | Derive, fit and project effective associated-phase ratios |
| [`production_clock`](production-clock.md) | Prepare as-of monthly history and select a forecast clock |
| [`statistical_decline`](../statistical-decline.md) | Score a curve against data |
| [`series`](series.md) | Calendar periods, rates from volumes, reductions, comparisons, interpolation, trend fits and discounting |

## Pump, rods, tubing and inflow

| Module | Use it to |
| --- | --- |
| [`pcp`](pcp.md) | Progressing cavity pumps in field units: displacement, volumetric efficiency, your bench curve, efficiency from surface rates and hydraulic torque |
| [`pump_choice`](pump_choice.md) **E** | Your own list of progressing cavity pumps against one rate and two pressures: speeds, margins, broken and unknown limits |
| [`rods`](rods.md) **E** | Rod string of a progressing cavity pump: surface torque, stress and torque margin |
| [`survey`](survey.md) | Deviated and horizontal wells: vertical depth, dogleg, pump seat and rod-tubing contact |
| [`tubing`](tubing.md) | Pressure along the production tubing, liquid or gas and liquid, the rates where well, pump and tubing balance, critical choke flow and the gas rate that lifts liquids |
| [`well`](well.md) | Pumping wells in field units: pressure from a fluid level, static dry gas column and oil inflow from tests |
| [`gas_deliverability`](gas_deliverability.md) | Open flow and rate at a sandface pressure from a multi-rate gas well test |

## Fluids and diluent

| Module | Use it to |
| --- | --- |
| [`fluids`](fluids.md) | Oil, water and gas properties from correlations or composition |
| [`heavy_oil`](heavy_oil.md) | Heavy oil viscosity, volume factor and density with gas, from measured values |
| [`viscosity`](viscosity.md) | Dead oil viscosity at another temperature from two or more measurements |
| [`diluent`](diluent.md) | Crude mixed with diluent: gravity, dead viscosity, diluent for a target, implied crude gravity and net crude |
| [`diluent_plan`](diluent_plan.md) **E** | Diluent of several wells: need against injection, and a total split by need |

## Reservoir and waterflood

| Module | Use it to |
| --- | --- |
| [`reservoir`](reservoir.md) | Tank material balance, well-geometry productivity, pressure schedules, physical type-curve fits, radial and aquifer responses, oil and gas in place by material balance and from volumes |
| [`finite_aquifer`](finite_aquifer.md) | Water influx from a sealed radial aquifer: Fetkovich and Carter-Tracy |
| [`relative_permeability`](relative_permeability.md) | Corey and LET water and oil curves, and their fit to measured rows with uncertainty |
| [`waterflood`](waterflood.md) | How water displaces oil along a line: front, breakthrough, recovery and water cut |
| [`diagnostics`](diagnostics.md) | Water-oil ratio and its derivative, Hall plot of an injector |

## Maps and patterns

| Module | Use it to |
| --- | --- |
| [`spatial`](spatial.md) | Grid arithmetic, interpolation (IDW, thin plate, kriging), masks, contours, polygon overlay and area integrals |
| [`patterns`](patterns.md) | Pattern membership, monthly allocation and aggregation, pattern geometry |
| [`sweep`](sweep.md) | Streamlines, travel times, fronts and injector–producer allocation from a flow field |

## Which one do I need?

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

## More

- [`serialize`](serialization.md): save and restore inputs and results as strict JSON, and `wellkit.call` for JSON requests.
- [Error codes](error-codes.md).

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
