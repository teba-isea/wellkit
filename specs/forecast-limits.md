# Definitive cutoff by rate, date or cumulative

Completes «Forecast cutoff by rate, time or cumulative limits, as defined by
case» for the existing Arps curves and the finite calendar of #53, in the
declared numeric domain. **Continuous** crossing, including within a day, with
definitive stopping at the first one. There is no restart due to a later reset,
family selection, fitting or economic/operational interpretation of the
threshold. The close convention of #53 and no previous module, TODO,
infrastructure or dependency are changed.

## Minimal API and time observations

```python
from datetime import date
from math import log
from wellkit.decline import Schedule, Segment, forecast_to_limits

schedule = Schedule([
    Segment(date(2024, 2, 1), date(2024, 2, 15), log(2)/14, 0, 'reset', 120),
    Segment(date(2024, 2, 15), date(2024, 3, 1), 1/15, 1, 'continuous'),
    Segment(date(2024, 3, 1), date(2024, 5, 1), 0, 0.5, 'reset', 90),
])
result = forecast_to_limits(schedule, start=date(2024, 2, 1), horizon=date(2024, 5, 1),
                  minimum_rate_bbl_day=40)
print(result.stop, result.causes, result.volume_bbl)
print(result.rows[-1])
```

Returns a `LimitedForecast`. The public entry point accepts `Arps` (0<=b<=1) and
`Schedule`. `start` and `horizon` are `date` without time, start<horizon, within
the source domain. For Schedule all coverage [start,horizon] is required; its
gaps/overlaps are already rejected by #53. Input dates are instants at the
**start of the day**. To cut at the close of 29 February, time_limit is 1 March.
No day is added automatically.

Continuous time is 24 h calendar days, without time zones/DST. stop and row
endpoints are timezone-free datetime, rounded to microseconds.
elapsed_days and duration_days keep the float evaluation before rounding.
Resolution below one microsecond is not claimed: a positive cutoff that rounds
to the start is rejected. A monthly row list is not queried or clipped.

Optional inclusive limits:

| Argument | Cutoff condition |
| --- | --- |
| minimum_rate_bbl_day | First instant q<=threshold, in bbl/d |
| time_limit | First instant t>=explicit date; if already passed at start, cuts there |
| cumulative_limit_bbl | First instant with volume>=target, in bbl, under the explicit basis |

Without a reached limit, production continues to horizon; horizon is a query
bound, not an economic event. q0 must be positive by the Arps contracts.
The rate threshold may be zero: no positive Arps curve reaches it in finite time,
although float arithmetic may underflow. That underflow is not treated as a
crossing: it is rejected if a required rate is not representable.
An initial rate already <=threshold produces immediate stop, zero volume and
empty rows. Zero-initial-rate curves and implicit operational shut-ins are not
admitted.

## Volume basis and result

If cumulative_limit_bbl is declared, cumulative_basis is required:

- `'incremental'`: target from start, without history. historical_bbl must be
  absent, so as not to ignore data the caller might believe included.
- `'total'`: requires finite non-negative historical_bbl, cumulative history **at
  the start of start**. Incremental target=max(0,limit−history). A target already
  covered cuts immediately; the actual history is not reduced to the limit.

Without a cumulative target, basis/history are not accepted. Zero target is
valid and cuts at start. None is absence of a limit, never inferred zero. Numeric
inputs are finite int/float, without bool/strings, and non-negative. The model,
calendar or history are not modified; curves/changes must be declared beforehand.

Immutable Result contains stop, elapsed_days, causes and not_reached, incremental
volume, history/total when declared and a tuple of LimitedRow.
`causes` includes all simultaneous limits in order rate, time, cumulative,
horizon (`rate`, `time`, `cumulative`, `horizon`). not_reached lists configured
limits that were not a cause before stopping; it does not claim they are
impossible for a later extrapolation that is not performed here. `horizon` is a
cause if production ends there, also when it ties with a real limit.

Rows are real [start,stop) windows by calendar month; there is no fictitious
initial row. The last may end within a day. volume_bbl is its integral,
cumulative_bbl is always incremental from start and partial_month indicates
whether it is not a complete month. Neither a reset nor a new month restarts
the cumulative. Monthly volume is not multiplied by the elapsed-day fraction.

## Calendar boundaries and definitive stop

Each local curve is traversed, not Schedule's monthly closing rate. Local models
are obtained with public segment parameters, their starting rate and
`anchoring.reanchor` from #50. D/b and continuity/reset remain those declared by
#53. Both sides of a boundary are examined:

- A crossing from the left stops definitively even if the next segment resets to
  a higher rate on the same date.
- A downward jump with q_right<=threshold stops at that boundary, even when
  q_left was greater. It may tie with date or cumulative.
- No instantaneous volume is produced at a jump. Later resets are not evaluated
  as authorization to reactivate production after the first stop.

Result declares rate_before_bbl_day (left, None if immediate stop) and
rate_after_bbl_day (right, from the source calendar, **not reactivated
production**). Each LimitedRow.rate_bbl_day is the left rate of the window that
produced its volume. Thus a later reset rate is not attributed to the previous
segment. This presentation is specific to the cutoff output; `Schedule.rate` and
its monthly close continue using the right side, unchanged. At Schedule's
terminal end the available right rate is its terminal value defined by #53.

## Evaluation, tolerances and range

For each curve the local rate/decline of #50 is used. If q is its initial rate,
D local and b, the time to reach r>0 below q is:

```
t = ln(q/r)/D                                  b=0, D>0
t = ln(q/r)*exprel(b*ln(q/r))/D                  b>0, D>0
exprel(x)=expm1(x)/x, exprel(0)=1
```

ln(q/r) is evaluated with log1p of the relative difference for nearly equal
rates. For D=0 there is no future crossing of a lower rate. Equal/higher
thresholds cut at the start. Complete-day volumes are evaluated with the public
`volume` method; only fractional endpoints (<1 day) are derived from the model
re-anchored to the previous day, using the same analytic Arps identities:
expm1 for exponential, log1p/expm1 for 0<b<=1. Segment intersections are summed,
without proration. Cut endpoints may be fractional and segments remain limited
to explicit whole dates.

For cumulative, the incremental residual within the current segment is sought:
constant uses t=V/q; the others use 80 bisections of the unit integral, with
relative residual test <=1e-10. Normalization by q avoids overflowing the integral
of an uncut horizon when the volume produced up to the cutoff does fit.
The search is bounded to the first date/rate already a candidate. No EUR limit
is computed nor is an asymptotic target turned into a finite crossing.

Time ties: absolute tolerance 1e-9 days (86,4 microseconds). Candidates that
close to a segment endpoint are snapped to that boundary; the set of causes is
reported and the first resulting time is kept. If the unit integral at the
endpoint falls below the target by <=1e-12 relative, that boundary is taken as a
numerically equivalent crossing. The returned volume is not artificially forced
to the target number: the produced integral is returned.

Test tolerances 3e-11 relative/1e-9 bbl absolute for the published cases, not a
universal guarantee. Unresolved small roots, rates/integrals underflowed to zero,
non-representable parameters or cumulatives are rejected with ValueError (prefix
numeric_range when detected by this module) or the public errors of #50/models.
fsum/calendar may also raise OverflowError. Those failures are not silenced as
reached limits. date years: 1–9999. A positive horizon is required, even if
production later stops immediately.

## Acceptance regression and independent evidence

`cases/forecast-limits.json` contains three 70-digit Decimal oracles:
exponential q0=80, D=ln2/10,5, threshold 40 at 10,5 days; constant 10 bbl/d,
incremental target 305 bbl at 30,5 days; and the #53 calendar of the example.

**#53 acceptance:** leap February, change on the 15th to q(u)=60/(1+u/15),
reset to 90 on 1 March. Threshold 40 is crossed after 7,5 days of that segment,
on 22 February at 12:00. Volume=`840/ln(2)+900*ln(1.5)`=**1576,7824316440774 bbl**.
The uncut #53 row publishes closing rate 90 and volume 1835,69629685068; neither
is used to detect the cutoff. A later reset does not reactivate the curve.

The API tests cover this regression, both jump directions, equality from the
left before an upward reset, date/rate/cumulative tie, explicit historical
cumulative, already-covered/unreached limits, zero rate as threshold, integrated
partial windows, leap year/new year, range and invalid inputs.

## Package verification

Checkout suite; build a wheel without deps, install --no-deps in a clean venv
without system-site-packages, copy tests/specs/cases outside and run there
`python -I -m unittest discover -s tests -v`. Run the literal example with -I,
check import from site-packages, source/installed hash and empty Requires-Dist.
Exact SHA and wheel digest are recorded in the PR. Other systems/Python versions,
field data or economic/physical suitability of thresholds are not verified.

## Sources and decisions

Method defined by Wellkit: the continuous cutoff rules, boundary semantics and
tolerances are this contract's own definitions over the existing Arps and
Schedule models; the Arps model is cited in [arps-general.md](arps-general.md).
