# Monthly exponential Arps

New, self-contained implementation, Python >=3.11 and standard library. Only
exponential Arps; the cases are synthetic. It requires no external data.

## Status and scope

`prepare(observations, *, start=None, stop=None)` receives `MonthlyVolume(month,
volume_bbl, complete=True)`. `month` is a `datetime.date` for the first day of the
month. Each measured volume covers exactly `[month, next_month_start)`.
The optional window `[start, stop)` also uses month starts. Observations are
ordered and the calendar is preserved: an absent month is not an observation
and is not replaced by zero. Inside the window, duplicates, boolean values,
non-finite values, negatives and any `complete` other than `True` are rejected.
Measured zeros are preserved explicitly. `prepare` requires a non-empty
selection, but does not impose the fit's minimum number of observations. Rows
outside the window do not participate in volume/completeness/duplicate
validation; their dates must still be month starts. An empty or inverted window
is rejected.

The model anchor is `start`, or the start of the first selected month.
`Model(anchor, q0_bbl_day, decline_per_day)` uses elapsed calendar days:

```
q(t) = q0 exp(-D t)                    [bbl/d]
V(a,b) = q0 exp(-D a) (-expm1(-D(b-a))) / D   [bbl], D > 0
V(a,b) = q0 (b-a)                            [bbl], D = 0
```

`D` is nominal daily, not effective or monthly. `expm1` avoids cancellation near
zero. Dates before the anchor are not allowed. The constant model
is exactly `D=0`, with `q0>0`. Operational shut-ins, regime changes or growing
production through a negative D are not modeled.

## Fit and identification

The public entry point is `wellkit.decline.fit_monthly(history, Exponential(max_decline_per_day=...),
start=..., stop=...)`. It returns `MonthlyFit` with an `Arps` model with `b=0`.
The preparation and fit contracts of the `arps_monthly` core are detailed below.

The stable JSON call for `decline.fit_monthly` accepts a boolean `diagnostics`
flag. When true, the response includes a
[monthly decision audit](../docs/python-api/decline.md#monthly-decisions-in-json)
with the measured rows, calendar gaps, fit inputs, and rejection or fit result.
The audit uses the same calendar and validation rules as the fit. It reports
volumes in bbl and month bounds in elapsed calendar days. It describes the
inputs and decisions of the fit and gives no uncertainty estimate.

`fit(prepared, *, start=None, stop=None, max_decline_per_day=1.0)` selects
its own optional month-start window `[start, stop)` over the prepared data. If
`start` is specified, it becomes the fit anchor; otherwise the prepared anchor
is kept. Observations excluded during preparation cannot be recovered. The fit
rejects any explicit zero inside its window, even if there are three or more
positive observations. It requires at least three positive observations after
selecting the window. Zeros outside this window do not prevent the fit. It then
minimizes the **unweighted** sum of squared residuals between observed monthly
volumes and their integrals. It does not transform volumes to average rates for
fitting or perform logarithmic regression.
For each D, if `A_i(D)` is the integral with unit q0:

```
q0(D) = sum(A_i V_i) / sum(A_i A_i)
SSE(D) = sum((q0(D) A_i - V_i)^2)
```

Internally volumes are scaled and the profile is shifted in time to the first
measured month to reduce overflow; q0 is returned at the original anchor.
`[0, max_decline_per_day]` is explored with a uniform grid of 256 intervals
plus powers of two down to 2^-52 of the limit. All detected minima are
refined with 100 golden-section iterations, including the interval beside each
endpoint, and the endpoints are compared. A candidate beside an endpoint and
better only by rounding gives way to it, by the
[rule of the fit with declared b](arps-general-fit.md#answer-at-an-endpoint): D=0
is then flagged and the upper limit rejected.

`FitResult` declares SSE in bbl², the limit used, whether D=0 and limited
identification. `FitError` declares failure if the optimum reaches the upper
limit (relative tolerance 1e-8), if the profile varies by less than 1e-14 of the
normalized energy, if the profile cannot be evaluated or if q0/SSE are not
finite. A limit must be widened explicitly and reviewed. The upper endpoint is
not returned as a successful fit.

Three observations allow attempting the fit, but do not guarantee enough
information with noise or a short window. The grid and finite precision do not
certify uniqueness or a global minimum, and confidence intervals are not
computed. The upper limit is numeric and configurable; it is not a universal
physical constraint. D=0 may be a constrained optimum for growing data and does
not prove that the reservoir has constant production. The zero-boundary flag
allows that situation to be recognized. A measured zero is not inferred from an
absent observation.

<a id="proyección-y-cierres"></a>
## Projection and closes

`forecast(model, as_of=month_end_date, months=N)` returns a tuple of rows
with label `month_end`, incremental volume `volume_bbl`, cumulative volume from
`as_of` `cumulative_bbl` and instantaneous rate `rate_bbl_day`.
The first row is the reference close with zero increment and cumulative.
The following rows integrate complete months, with their actual durations and
leap years. A day's close represents the instant immediately after that day:
close of 31 January = start of 1 February; close of February = start of March.
The cumulative is from the projection, not historical production.
`months=0` returns only the initial row. Each close requires the next first day
to be representable, including the reference close.
The last complete projectable month is November 9999.

In the exponential limit, the product of D times days is evaluated in floating
point, also when D was supplied as an integer. For very large positive D,
the rate may round to zero and the integral from the anchor tends to q0/D.
With q0 = 100 bbl/d, D = 10³⁰⁸ d⁻¹ and two days, the integral is approximately
10⁻³⁰⁶ bbl. It is a binary arithmetic control, with no field interpretation.
The [regression case](../tests/test_dca_rejections.py) uses relative tolerance
10⁻¹⁴ and absolute zero to distinguish this integral from zero. In contrast, any
row whose rate, volume or cumulative is non-finite is rejected, even if the
overflow occurs only when summing months.
When the decay or the rate at the start is subnormal, the product is computed
in extended precision before rounding. Constant integration uses an exact ratio
at that extreme. In the control with q0 = 100 bbl/d, D = 0,5 d⁻¹ and anchor in
January 2024, the February 2028 integral is approximately 2,08 × 10⁻³²² bbl.
The Decimal oracle of [the availability test](../tests/test_monthly_forecast_methods.py)
requires absolute error up to one subnormal ULP. The scale corresponds to a
numerical extrapolation control.

## Synthetic cases and acceptance

From the checkout root:

```sh
PYTHONPATH=src python -m unittest discover -s tests -p test_arps_monthly.py -v
PYTHONPATH=src python examples/arps_monthly.py
```

- `cases/arps-monthly-forecast.json`: q0=80 at the close of 2025-01-31,
  D=ln(2)/28. February integrates 1615.818445795639 bbl and closes at 40 bbl/d.
- `cases/arps-monthly-fit.json`: anchor 2024-02-01, q0=128,
  D=ln(2)/29. February=2677.6419958899164, March absent,
  April=653.2356053642561 and May=326.08803467783173 bbl.
  May closes at 7.098854316124155 bbl/d; June integrates
  152.00883237283335 bbl and closes at 3.4655959168331627 bbl/d.
- `cases/arps-monthly-constant.json`: D=0, q0=10 bbl/d, with months
  of 29, 30 and 31 days and March absent.
- `cases/arps-monthly-measured-zero.json`: March is a measured zero;
  `prepare` preserves it and `fit` rejects it inside its window.

The tests also cover duplicate/partial months, negatives and non-finite values,
windows, minimum of three observations, identification limits, unweighted SSE
with noise, year change and projection date validation.
The example contains the three synthetic February/April/May values in the
script itself; it does not read fixtures or depend on `specs`. The interoperable
JSON fixture is kept separately. It shows the May/June rows with units. After
installing the wheel it can be copied outside the checkout and run with
`python -I arps_monthly.py`, without `PYTHONPATH`.

<a id="códigos-de-rechazo"></a>
## Rejections

`decline.fit_monthly`, `decline.forecast` and `production.forecast_monthly`
report rejections through `WellkitError`, a subclass of `ValueError`.
The `code` attribute allows acting without depending on the message text.

| Condition | Code |
| --- | --- |
| Incompatible history or record | `invalid_observation` |
| Invalid monthly date or empty window due to its bounds | `invalid_month` or `invalid_window` |
| Repeated or incomplete month in the window | `duplicate_month` or `partial_month` |
| Negative, boolean, non-numeric or non-finite volume | `invalid_volume` |
| Measured zero inside the fit window | `measured_zero` |
| Selection with no rows or fit with fewer than three positive months | `insufficient_data` |
| Model or parameters outside domain, including booleans | `invalid_model` |
| Optimum at the upper D limit or numerically flat profile | `upper_boundary` or `unidentifiable` |
| Invalid horizon or month without representable close | `invalid_horizon` or `calendar_domain` |
| Projection before the Arps anchor | `before_anchor` |
| Profile, fit or projection outside numeric range | `numeric_range` |

Preparation preserves the measured zero. The fit rejects it before counting
positive observations. The [admission cases](cases/arps-monthly-rejections.json)
also apply to the fixed-b fit and the free-b fit.
The latter requires five months and keeps its [identification criteria](arps-free-b.md).
The code identifies the detected condition without attributing operational causes.

## Sources and decisions

Method defined by Wellkit: the monthly calendar-integrated contract, its fit
profile, grid refinement and rejection codes in this specification are Wellkit's
own explicit engineering decisions; the exponential rate–time relation is the
existing Arps model cited in [general Arps](arps-general.md#sources-and-decisions).
