# Python API

Petro Methods exposes eight public modules. Each one groups the calculations of one engineering domain behind a small set of functions and typed records. Everything else in the package lives under `petro_methods._kernels` and can change without notice.

| Module | Use it to | Reference |
| --- | --- | --- |
| `petro_methods.decline` | Fit decline curves to monthly volumes or rate data, project them on a calendar, cut them at economic limits | [decline.md](decline.md) |
| `petro_methods.typewell` | Align well histories, compute P10/P50/P90 by month, fill event values, forecast the P50 well | [typewell.md](typewell.md) |
| `petro_methods.series` | Calendar periods, rates from volumes, reductions, comparisons, interpolation, trend fits and discounting | [series.md](series.md) |
| `petro_methods.spatial` | Grid arithmetic, interpolation (IDW, thin plate, kriging), masks, contours, polygon overlay and area integrals | [spatial.md](spatial.md) |
| `petro_methods.patterns` | Pattern membership, monthly allocation and aggregation, pattern geometry | [patterns.md](patterns.md) |
| `petro_methods.sweep` | Streamlines, travel times, fronts and injector–producer allocation from a flow field | [sweep.md](sweep.md) |
| `petro_methods.fluids` | Oil, water and gas properties from correlations or composition | [fluids.md](fluids.md) |
| `petro_methods.reservoir` | Tank material balance, well-geometry productivity, pressure schedules, physical type-curve fits, radial and aquifer responses | [reservoir.md](reservoir.md) |

The technical specification of each method, with sources, derivations and validation cases, is in [`specs/`](../../specs/index.md) (in Spanish).

## Conventions

**Plain Python in, frozen records out.** Inputs are numbers, `datetime.date` values, tuples and frozen dataclasses. Results are frozen dataclasses. `dataclasses.asdict` turns any result into plain data that a caller can store. For JSON, convert `date` fields to ISO strings. The library does no I/O, keeps no state between calls and has no required runtime dependency.

**A model choice is a record.** When an operation supports several models or methods, the caller passes a frozen spec record that names the variant and carries its controls, for example `decline.Exponential(...)` or `spatial.Kriging(...)`. The spec is the recipe: store `type(spec).__name__` with `dataclasses.asdict(spec)`, since a spec without fields such as `series.Sum()` gives an empty dict, and the pair is enough to rerun the calculation. Operations never pick a model, a regime or a fallback for you.

**Units are in the names.** Field and argument names carry their unit (`volume_bbl`, `pressure_psia`, `permeability_m2`). Each method keeps the unit system of its source correlation. Where a method accepts a declared unit, the unit is an explicit argument, never inferred from a label.

**Defaults are explicit.** An argument that changes the physical or statistical meaning of a result has no default. Numerical controls such as tolerances and evaluation budgets have verified defaults, listed in each reference, and can be overridden.

**One exception type.** Every rejected request raises `petro_methods.PetroMethodsError`, a subclass of `ValueError`. Some methods set `error.code` to a stable reason. Insufficient data that a method can report, such as a month with too few wells for a percentile, comes back as an explicit empty or status field in the result, not as an exception and never as a zero.

**Versions.** `petro_methods.__version__` gives the installed version. Record it with any stored result.

## Example

```python
from datetime import date
from petro_methods import decline

history = [
    decline.MonthlyVolume(month=date(2024, 2, 1), volume_bbl=2677.6419958899164),
    decline.MonthlyVolume(month=date(2024, 4, 1), volume_bbl=653.2356053642561),
    decline.MonthlyVolume(month=date(2024, 5, 1), volume_bbl=326.08803467783173),
]
fit = decline.fit_monthly(history, decline.Exponential())
rows = decline.forecast(fit.model, as_of=date(2024, 5, 31), months=1)
```
