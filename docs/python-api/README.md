# Python API

Start with an engineering question in the [workflow catalog](../../specs/catalog.toml). The public modules below expose typed records and functions. Modules with a leading underscore are private.

The [API stability policy](../stability.md) lists each module’s tier, the deprecation policy and how to filter `wellkit.ExperimentalWarning`.

| Module | Use it to | Reference |
| --- | --- | --- |
| `wellkit.production` | Forecast monthly oil and compare the fitted curve, a rescaled curve and persistence | [production.md](production.md) |
| `wellkit.decline` | Fit decline curves to monthly volumes or rate data, project them on a calendar, cut them at economic limits | [decline.md](decline.md) |
| `wellkit.typewell` | Align well histories, compute P10/P50/P90 by month, fill event values, forecast the P50 well | [typewell.md](typewell.md) |
| `wellkit.series` | Calendar periods, rates from volumes, reductions, comparisons, interpolation, trend fits and discounting | [series.md](series.md) |
| `wellkit.spatial` | Grid arithmetic, interpolation (IDW, thin plate, kriging), masks, contours, polygon overlay and area integrals | [spatial.md](spatial.md) |
| `wellkit.patterns` | Pattern membership, monthly allocation and aggregation, pattern geometry | [patterns.md](patterns.md) |
| `wellkit.sweep` | Streamlines, travel times, fronts and injector–producer allocation from a flow field | [sweep.md](sweep.md) |
| `wellkit.fluids` | Oil, water and gas properties from correlations or composition | [fluids.md](fluids.md) |
| `wellkit.reservoir` | Tank material balance, well-geometry productivity, pressure schedules, physical type-curve fits, radial and aquifer responses | [reservoir.md](reservoir.md) |

The technical specification of each method, with sources, derivations and validation cases, is in [`specs/`](../../specs/index.md) (in Spanish).

## Conventions

**Plain Python in, frozen records out.** Inputs include numbers, `datetime.date` values, tuples and frozen dataclasses. Apply [`dataclasses.asdict`](https://docs.python.org/3.11/library/dataclasses.html#dataclasses.asdict) to a dataclass instance. For a tuple of records, convert each record separately. Encode dates as ISO strings for JSON. The library does no I/O, keeps no state between calls and has no required runtime dependency.

**A model choice is a record.** The caller selects a model or method with a frozen spec record such as `decline.Exponential()` or `spatial.Kriging(...)`. Store `f"{type(spec).__module__}.{type(spec).__qualname__}"` alongside `dataclasses.asdict(spec)`. The qualified name distinguishes `wellkit.patterns.Sum` from `wellkit.series.Sum` even though both have empty fields. Select the model, regime and any missing-data policy explicitly.

**Units are in the names.** Field and argument names carry their unit (`volume_bbl`, `pressure_psia`, `permeability_m2`). Each method keeps the unit system of its source correlation. Where a method accepts a declared unit, the unit is an explicit argument, never inferred from a label.

**Defaults are explicit.** An argument that changes the physical or statistical meaning of a result has no default. Numerical controls such as tolerances and evaluation budgets have verified defaults, listed in each reference, and can be overridden.

**One exception type.** Every rejected request raises `wellkit.WellkitError`, a subclass of `ValueError`. Some methods set `error.code` to a stable reason. Insufficient data that a method can report, such as a month with too few wells for a percentile, comes back as an explicit empty or status field in the result, not as an exception and never as a zero.

**Versions.** `wellkit.__version__` gives the installed version. Record it with any stored result.

## Example

```python
import json
from dataclasses import asdict
from datetime import date
from wellkit import decline

history = [
    decline.MonthlyVolume(month=date(2024, 2, 1), volume_bbl=2677.6419958899164),
    decline.MonthlyVolume(month=date(2024, 4, 1), volume_bbl=653.2356053642561),
    decline.MonthlyVolume(month=date(2024, 5, 1), volume_bbl=326.08803467783173),
]
fit = decline.fit_monthly(history, decline.Exponential())
rows = decline.forecast(fit.model, as_of=date(2024, 5, 31), months=1)
months = [asdict(row) | {"month_end": row.month_end.isoformat()} for row in rows[1:]]
payload = json.dumps(months, allow_nan=False)
```

`rows[0]` marks the cutoff. The payload contains only future months. Store the
fit window, cutoff, horizon, units, model settings, input revision and Wellkit
version alongside it to reproduce the forecast.
