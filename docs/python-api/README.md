# Python API

Start with an engineering question in the [workflow catalog](../../specs/catalog.toml). The public modules below expose typed records and functions. Modules with a leading underscore are private.

The [API stability policy](../stability.md) lists each module’s tier, the deprecation policy and how to filter `wellkit.ExperimentalWarning`.

| Module | Use it to | Reference |
| --- | --- | --- |
| `wellkit.production` | Forecast monthly oil and compare the fitted curve, a rescaled curve and persistence | [production.md](production.md) |
| `wellkit.multiphase` | Forecast associated phases from monthly oil or gas volumes | [multiphase.md](multiphase.md) |
| `wellkit.production_clock` | Prepare as-of monthly history (stable), fill short gaps and select a forecast clock | [production-clock.md](production-clock.md) |
| `wellkit.statistical_decline` | Score a curve against data (stable), fit and simulate one well | [statistical-decline.md](../statistical-decline.md) |
| `wellkit.statistical_batch` | Forecast a batch of wells with statistical decline (experimental) | [statistical-decline.md](../statistical-decline.md) |
| `wellkit.ratio_fit` | Derive, fit and project effective associated-phase ratios | [ratio-fit.md](ratio-fit.md) |
| `wellkit.decline` | Fit decline curves to monthly volumes or rate data, project them on a calendar, cut them at economic limits | [decline.md](decline.md) |
| `wellkit.typewell` | Align well histories, compute P10/P50/P90 by month, fill event values, forecast the P50 well | [typewell.md](typewell.md) |
| `wellkit.series` | Calendar periods, rates from volumes, reductions, comparisons, interpolation, trend fits and discounting | [series.md](series.md) |
| `wellkit.spatial` | Grid arithmetic, interpolation (IDW, thin plate, kriging), masks, contours, polygon overlay and area integrals | [spatial.md](spatial.md) |
| `wellkit.patterns` | Pattern membership, monthly allocation and aggregation, pattern geometry | [patterns.md](patterns.md) |
| `wellkit.sweep` | Streamlines, travel times, fronts and injector–producer allocation from a flow field | [sweep.md](sweep.md) |
| `wellkit.fluids` | Oil, water and gas properties from correlations or composition | [fluids.md](fluids.md) |
| `wellkit.diagnostics` | Water-oil ratio and its derivative, Hall plot of an injector | [diagnostics.md](diagnostics.md) |
| `wellkit.reservoir` | Tank material balance, well-geometry productivity, pressure schedules, physical type-curve fits, radial and aquifer responses, oil and gas in place by material balance | [reservoir.md](reservoir.md) |
| `wellkit.well` | Pumping wells in field units: pressure from a fluid level and oil inflow from tests | [well.md](well.md) |
| `wellkit.pcp` | Progressing cavity pumps in field units: displacement, volumetric efficiency, your bench curve, hydraulic torque, and an experimental check of readings against them | [pcp.md](pcp.md) |
| `wellkit.diluent` | Crude mixed with diluent: gravity, dead viscosity, diluent for a target, and net crude | [diluent.md](diluent.md) |
| `wellkit.tubing` | Pressure along the production tubing and the rates where well, pump and tubing balance | [tubing.md](tubing.md) |
| `wellkit.connectivity` | Which injectors support which producers, from rate histories (experimental) | [connectivity.md](connectivity.md) |
| `wellkit.waterflood` | How water displaces oil along a line: front, breakthrough, recovery and water cut | [waterflood.md](waterflood.md) |

The technical specification of each method, with sources, derivations and validation cases, is in [`specs/`](../../specs/index.md).

## Conventions

**Plain Python in, frozen records out.** Inputs include numbers, `datetime.date` values, tuples and frozen dataclasses. Stable operations also take NumPy integers, floats (`float32` included) and booleans, and one-dimensional arrays where a list is expected: the answer is that of the plain number of equal value, and results hold plain Python numbers, with two exceptions: an array given in a record field that takes one number stays as given, and `series.group_observations` returns an observation value that is not a NumPy number, such as an array, as it was given. Text, `Decimal`, a boolean given as a number, an array where one number is expected and a masked array are not converted: in a masked array pass `None` for a missing value, or fill it. Use [the serialization API](serialization.md) to store and restore stable results and specs, including nested records and ISO dates. The library does no I/O and keeps no state between calls. NumPy and SciPy are installed as runtime dependencies. Stable module imports leave them unloaded until a calculation needs them.

**A model choice is a record.** The caller selects a model or method with a frozen spec record such as `decline.Exponential()` or `spatial.Kriging(...)`. The stable codec stores the public record name, such as `series.Sum`, with its fields. The experimental modules document their own records. Select the model, regime and any missing-data policy explicitly.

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
