# Serialization for public records

Use `wellkit.to_dict` and `wellkit.from_dict` to store and restore public
records from stable operations. Those functions continue to accept Python values and return their documented
Python types. The codec also handles tuples, lists, string-keyed dictionaries,
JSON scalars, dates, datetimes, decimals and fractions.
`SegmentedTHM` and its terminals can be stored.

```python
from datetime import date

from wellkit import decline, dumps, from_dict, to_dict

row = decline.MonthlyVolume(date(2024, 1, 1), 900)
stored = to_dict(row)
assert from_dict(stored) == row
payload = dumps(row)
```

An envelope has three keys. `wellkit` is the installed package version,
`type` names a supported public type and `data` contains its encoded value.
Public record names use the module and qualified name, such as
`decline.MonthlyVolume`. The reader uses the registered type and validates the
shape. It can read an envelope from another version:

- **A field added after the file was written** takes the value that older files mean, when the record
  declares the version that added it. A field missing without that declaration, or missing from a file
  of that version or later, is refused by name with `invalid_envelope`. Versions compare as numbers:
  0.9 is older than 0.10, which equals 0.10.0. A pre-release of 0.10.0 counts as 0.10.0.
- **A field this version does not know**, as in a file from a newer Wellkit, is refused by name with
  `invalid_envelope`, never dropped. Read the file with the version in its `wellkit` key or a later one.

```json
{"data":{"complete":true,"month":"2024-01-01","volume_bbl":900},"type":"decline.MonthlyVolume","wellkit":"0.5.0"}
```

Nested records carry their own envelopes, preserving the exact type in unions.
Tuple fields use JSON arrays and restore to tuples. In untyped positions,
tuples use a `tuple` envelope to distinguish them from lists. A dictionary
shaped like an envelope is itself wrapped as a `dict` value.

Dates use ISO calendar strings and datetimes use ISO 8601 with any fractional seconds
and any UTC offset. The format stores offsets and the public methods use
naive datetimes where specified. Finite decimals use their decimal string
and fractions use `numerator/denominator` strings. An untyped date, datetime,
decimal or fraction carries a type envelope to distinguish it from an
ordinary string. Exact diagnostics that are already strings remain strings.

`typewell.P50Forecast` stores `history`, `fit_result`, `projection` and
the fit start in `fit_start` and the selected public monthly volumes in
`fit_observations`. On load, the codec rebuilds `fit_data` from these two
fields. The prepared kernel record stays out of the payload and loading does
not refit the curve. For `decline.Schedule`, the constructor rebuilds
the derived models from the stored segments.

NumPy integers, floats and booleans are saved as plain JSON numbers and booleans with the same value,
and load as Python values. NumPy arrays, durations and `longdouble` are refused with `unsupported_serialization`.

The codec rejects NaN and infinities with `non_finite_value`, including
nonfinite decimals. Missing values remain JSON `null`. `dumps` writes sorted
keys, compact separators and ASCII escapes using strict JSON. For the same
input and installed version it produces byte-identical output. `loads`
restores the corresponding Python value. The codec accepts supported values
in acyclic containers. Arbitrary Python objects in opaque payloads, such as
values passed through by `series.group_observations`, are outside the codec.

## Errors

Stable modules raise `wellkit.WellkitError` for rejected inputs and
calculations. Its `code` is a documented lowercase reason.
`WellkitError.to_dict()` returns a JSON object with `code` and `message`, plus
`field` and `context` when supplied. `field` identifies the input or encoded
value. `context` holds structured details. The codec also accepts
`WellkitError` through the envelope API and restores it as the public base
error type.

## Call with JSON values

`wellkit.call(operation_id, request)` takes a JSON object. Use the operation's
Python parameter names for its arguments. Use JSON arrays for iterables, ISO strings
for date parameters and [envelopes](#serialization-for-public-records) for
record arguments. To distinguish a date from a literal string in an argument
that accepts both, such as a Pearson key, send `to_dict(my_date)`. Omitted
optional keys use the Python defaults.

Functions that take tables are not operations: `call` answers their names with
`table_function`.

A record inside a request may leave out a field that has a Python default, and
takes that default, when its envelope is stamped `0.9` or later. This applies to
`call` only: `from_dict` and `loads` read stored files and still require every
field, as does `call` for an envelope stamped with an earlier release.

A request that lacks arguments or record fields without a default is refused and
`error.context.missing` lists all of them, each with `name` (the path, such as
`fluid.free_gas_bbl_per_stb_oil`), `type` and `unit`; the message lists them too.
The code is `invalid_request` when an argument is missing and `invalid_envelope`,
with the argument in `field`, when only record fields are. A unit is the one the
name or the documentation states, `dimensionless`, `count`, `as supplied` (your
own data's unit), `not stated`, or null for a value that is not a number. Only
absent names are listed: a null is judged by the operation. A request that also
has a name that is not an argument is refused for that, without the list.

```python
reply = call("series.shift_date", {})
assert reply["error"]["code"] == "invalid_request"
assert [item["name"] for item in reply["error"]["context"]["missing"]] == ["at", "month_end"]
```

The JSON operation `decline.fit_monthly` also accepts the optional boolean
`diagnostics` key. Set it to `true` to request the
[monthly decision audit](decline.md#monthly-decisions-in-json).
Omit it or set it to `false` for the ordinary response.

```python
from wellkit import call

reply = call("series.shift_date", {
    "at": "2024-01-31",
    "months": 1,
    "month_end": "clip",
})
assert reply["ok"]
assert reply["result"]["data"] == "2024-02-29"
```

```json
{"ok":true,"result":{"data":"2024-02-29","type":"date","wellkit":"0.7.0"},"operation":{"id":"series.shift_date","contract":1},"wellkit":"0.7.0"}
```

On failure, `ok` is false and `error` holds the structured error above.
The response still carries the installed Wellkit version, operation ID and
contract version. An unknown operation has a null contract. A non-string
operation ID is reported as null. Successful calls preserve result status
fields, nulls and persistence-only forecasts inside the result envelope.

The [operation catalog](../../specs/catalog.toml) lists the stable function
IDs with their integer contract versions. A contract version starts at 1
and is bumped when the operation's behaviour or result shape changes. The
package version identifies the Wellkit release. The operation version
identifies the contract of the named function within that release.

An opt-in addition that leaves existing requests and their responses unchanged
keeps the same contract version: the `diagnostics` flag of `decline.fit_monthly`
did not raise its number. A correction that changes a result does raise it.
The audit reports its own version in `schema_version`.

`production.forecast_monthly_with_fallback` takes `method` as `"recommended"`, the default,
`"blended_decline"` or `"lease_scaled"`.

A request or a file that names something [removed](../stability.md#removed-api) is refused with
`removed_api`, and the message says what to use. A removed argument that is null is accepted and
ignored, so requests written by earlier versions still run. Results saved with a stable option load.

The `patterns` and `sweep` operations are stable module functions. Their
records are registered under the same names, for example `sweep.WellField` or
`patterns.Selection`. A `Fraction` boundary travels as its envelope or as a
`"numerator/denominator"` string. `patterns.geodesic_geometry` requests omit
`backend`, and `sweep.trace` and `sweep.fronts` requests omit `cancel`.

The `spatial` operations are stable module functions too, with records such as
`spatial.Grid` or `spatial.IDW`. `interpolate` takes `method` as an envelope,
and every field of a record envelope must be present unless it was added later, `max_neighbors` included.

The `diagnostics` operations are stable module functions, with records such as `diagnostics.HallPlot`, and so are the `well` operations, with records such as `well.FluidLevel` and `well.Inflow`.
`chan_diagnostic` and `hall_plot` take the prepared history rows of `production_clock` as
envelopes, and `hall_slope` takes the `plot` envelope that `hall_plot` returns.

The `diluent` operations take plain values. So do the stable `pcp` operations, except that `curve_rate` takes a list of `pcp.PumpCurve` and `volumetric_efficiency` a `pcp.IntakeFluid`.

The `tubing` operations take lists of its records, such as `tubing.Station` and `tubing.FluidPoint`, and `well.Inflow` or `well.WellTest`.

`waterflood.linear_waterflood` takes a list of `waterflood.RelativePermeabilityPoint` envelopes and plain values.

The JSON boundary also covers these stable operations.

| Operation | Registered inputs and results |
| --- | --- |
| `multiphase.forecast_oil`, `multiphase.forecast_gas`, `multiphase.water_cut` | `GasStandard`, `GasMonthlyVolume`, `ConstantRatio`, `MonthlyRatio`, `MonthlyRatios`, `PhaseForecast`, `PhaseForecastRow`, `PhaseVolume` and plain values |
| `multiphase.forecast_oil_continuous`, `multiphase.forecast_gas_continuous` | `PrimaryCurve`, the `decline` curve records, `ConstantRatio`, `GasStandard`, `ContinuousForecast`, `PowerRatio`, `production_clock.ForecastClock`, `MonthlyAvailability`, `Interruption`; `SegmentedTHM` is accepted with its terminals |
| `ratio_fit.fit_monthly_ratio`, `ratio_fit.project_monthly_ratios` | `RatioHistory`, `RatioFit`, `ProjectedMonthlyRatios`, monthly volumes and `GasStandard` |
| `ratio_fit.derive_monthly_ratios` | `MonthlyVolume`, `GasMonthlyVolume`, `GasStandard`, `RatioHistory`, `RatioObservation`, `RatioExclusion` |
| `decline.compare_monthly_rate_curves` | `MonthlyReport`, `ArpsRateCandidate`, `RateTimeOptions`, `TransformedRateOptions`, `RateCurveComparison`, `RateEvaluationMonth`, `RateCurveOutcome`, `RatePrediction`, `MonthlyRateFit`, `ErrorMeasures`, `ComparisonFailure` |
| `ratio_fit.compare_monthly_ratio_fits` | `MonthlyReport`, `GasStandard`, `RatioCandidate`, `RatioComparison`, `RatioEvaluationMonth`, `RatioCurveOutcome`, `RatioPrediction`, `RatioFit`, `decline.ErrorMeasures`, `decline.ComparisonFailure` |
| `production_clock.prepare_interval_history` | `Period`, `IntervalReport`, `IntervalHistoryRow` |
| `production_clock.prepare_monthly_history` | `MonthlyReport`, `MonthlyHistoryRow` |
| `reservoir.productivity` | `VerticalDisk`, `HorizontalWell`, `FracturedSlabs`, `FracturedRectangle`, `VerticalRectangle`, `ConstantProductivity`, `Productivity` |
| `reservoir.forecast` | `VerticalDisk`, `HorizontalWell`, `FracturedSlabs`, `FracturedRectangle`, `VerticalRectangle`, `ConstantProductivity`, `PressureInterval`, `Forecast`, `ForecastState` |
| `reservoir.forecast_tabulated` | `ConstitutivePoint`, `TabulatedOptions`, `VariablePSSResult`, `VariablePSSState` |
| `reservoir.radial_surface_rate` | `RadialScales`, `RadialSurfaceRate`, `RadialRate` |
| `reservoir.radial_rate`, `reservoir.radial_mean_rate` | `RadialRate`, `RadialMeanRate` |
| `reservoir.aquifer_influx` | `InfiniteRadialAquifer`, `AquiferInflux`, `AquiferInfluxSample` |
| `reservoir.oil_material_balance` | `MaterialBalancePoint`, `KnownInflux`, `ScaledInflux`, `OilMaterialBalance`, `MaterialBalanceRow` |
| `reservoir.gas_material_balance` | `GasMaterialBalancePoint`, `GasMaterialBalance`, `GasMaterialBalanceRow` |
| `reservoir.aquifer_response` | `InfiniteAquifer`, `SealedAquifer`, `AquiferResponse`, `AquiferSample` |
| `reservoir.fit` | `VerticalDisk`, `HorizontalWell`, `FracturedSlabs`, `FracturedRectangle`, `VerticalRectangle`, `ConstantProductivity`, `RateObservation`, `PressureObservation`, `CumulativeObservation`, `FitStorage`, `FitProductivityAndStorage`, `PhysicalFit`, `PSSState` |
| `statistical_decline.objective` | `Observation`, `Noise`, `PowerLoss`, `Weights`, `Loss` |
| `fluids.oil` | `BlackOil`, `OilState`; `gas_volume_factor` takes `FreeGasVolumeFactor`, `GasFormationVolumeFactor` or `GravityGasState` |
| `fluids.oil_bubblepoint` | `BlackOil` and plain values |
| `fluids.gas_volume_factor_from_z` | `GasFormationVolumeFactor` and plain values |
| `fluids.gas_from_gravity` | `GravityGasState` and plain values |
| `fluids.gas_pseudocritical_mccain` | `PseudocriticalProperties` and plain values |
| `fluids.gas_z_kareem`, `fluids.water_solution_gas_mccain` | plain values |
| `fluids.water_saturated_volumetrics_mccain` | `WaterVolumetrics` and plain values |
| `fluids.water` | `WaterState`, `WaterEquilibrium`; `gas_volume_factor` takes `FreeGasVolumeFactor`, `GasFormationVolumeFactor` or `GravityGasState` |
| `fluids.water_viscosity_kestin` | plain values |
| `fluids.binary_gas_viscosity` | `DiluteComponent`, `DiluteLimit`, `FirstDensity`, `DiluteViscosity`, `FirstDensityViscosity` |
| `fluids.gas_from_composition` | `PRComponent`, `PRInteraction`, `ComponentMolarMass`, `CompositionGasState`, `PRGasVolume` |

For Kestin, pass `temperature_c` in °C, `pressure_mpa` in absolute MPa and
`nacl_molality` in mol/kg as JSON numbers. `extrapolate_beyond_measurements` is an
optional JSON boolean, `false` by default. The result envelope has
`"type": "float"` and its `data` is the viscosity in cP. For the input
ranges, see [Water correlations](fluids.md#water-correlations).

`decline.forecast` accepts every stable curve, including `ArpsProfile` with its
`ArpsSegment` records and `ProductionCurve` with `Ramp` and `Plateau`.
[Arps profiles](decline.md#arps-profiles-with-segments) ·
[Staged production](decline.md#classic-production-scenarios)

[Decline API](decline.md#comparison-on-reserved-months)
