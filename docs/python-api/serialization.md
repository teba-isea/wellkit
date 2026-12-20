# Serialization for stable modules

Use `wellkit.to_dict` and `wellkit.from_dict` to store and restore public
records from `production`, `decline`, `typewell` and `series`. Functions
in those modules continue to accept Python values and return their documented
Python types. The codec also handles tuples, lists, string-keyed dictionaries,
JSON scalars, dates, datetimes, decimals and fractions.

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
shape. It can read an envelope from another version when that shape still matches.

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
