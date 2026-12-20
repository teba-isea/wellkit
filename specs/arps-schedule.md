# Arps forecast by calendar segments

## Status and scope

Completes «Arps forecast by calendar segments.» in the explicit domain: finite
and contiguous segments, dates of type `date`, daily Arps parameters per segment, rate
continuity or declared reset, monthly integrals and cumulative. There is no
fitting, automatic change selection, UI states, legacy parity, economic limits
or automatic production cutoff. No previous model, anchoring from #50, TODO or
shared files are modified. No new dependencies.

## Inputs

```python
from datetime import date
from math import log
from wellkit.decline import Schedule, Segment, forecast

schedule = Schedule([
    Segment(date(2024, 2, 1), date(2024, 2, 15), log(2)/14, 0, 'reset', 120),
    Segment(date(2024, 2, 15), date(2024, 3, 1), 1/15, 1, 'continuous'),
    Segment(date(2024, 3, 1), date(2024, 5, 1), 0, 0.5, 'reset', 90),
])
rows = forecast(schedule, as_of=date(2024, 1, 31), months=3)
for row in rows:
    print(row.month_end, row.volume_bbl, row.cumulative_bbl, row.rate_bbl_day)
```

`Segment(start, stop, decline_per_day, b, mode, q0_bbl_day=None)` is immutable.
The interval is [start,stop), with positive duration. start/stop are datetime.date
without time: they can be mid-month days. D is nominal daily **at the start of
the segment**, b∈[0,1] dimensionless, q0 bbl/d instantaneous at the start. D>=0;
q0, if declared, must be strictly positive. Numbers are finite int/float,
excluding bool, strings and unauthorized absences.

mode is required:

- `'reset'`: requires explicit q0, even in the first segment. The rate may change
  discontinuously relative to the previous end. No operational close or event is
  inferred; it is a mathematical reset declared by the caller.
- `'continuous'`: requires q0=None, with no alternative value that could be
  ignored. It inherits the previous segment's rate evaluated at the start
  instant through `anchoring.reanchor`, the public API of #50. It cannot be the
  first segment.

In both cases D and b are declared again and interpreted at that new origin.
Continuity refers **only to rate**, not to D, b or its derivative. Changing D/b
may change the shape from the boundary onward. D/b values are not taken from the
previous segment by default, nor declared against an unknown global origin.

`Schedule(segments)` takes a tuple copy of a non-empty iterable of concrete
Segments, already ordered. It is immutable, as are its internal `Arps` models.
Each stop must match the next start exactly. Gaps, overlaps, duplicates and
out-of-order entries are rejected: they are not sorted, filled or resolved by
precedence. Intervals are never open to infinity.
`start` and `stop` are global coverage properties.

## Local curve, integral and partition of the same curve

The rate of a segment with age u=(date-start).days is that of `Arps`:

```
q(u) = q0 (1+b D u)^(-1/b)           b>0, [bbl/d]
q(u) = q0 exp(-D u)                 b=0, [bbl/d]
V(a,z) = sum_tramos Arps.volume(max(a,start), min(z,stop))   [bbl]
```

Only non-empty intersections are summed. The public integral is called, Arps
mathematics is not duplicated, and accumulation uses fsum. D=0 allows constant
segments; q0=0 is not used to insert silent shut-ins. Gaps are not compressed.

To split **the same curve** without changing it, the new segment's D must be its
local value and b must be preserved. Obtain those parameters with
`anchoring.reanchor(original, at=new_start)` and pass them to the continuous
Segment: the new q is inherited and D/b are the translated ones. #50 guarantees
identity of rates, volumes and instantaneous D from that date onward. Repeating
the original D of a hyperbola unchanged in each segment does **not** represent
that same curve. No additional API is added to compute or infer those parameters.

## Boundaries, closes and cumulative

`Schedule.rate(at)` returns the rate of the segment containing at. At an internal
boundary at=previous_stop=next_start it uses the **new segment**: continuity
from the right, including any explicit reset. The left rate is not returned if
there is a jump. The volume [a,boundary) contains only prior production;
the jump point adds no volume by itself.

`Schedule.volume(start,stop)` requires positive duration and complete coverage
within the calendar. It does not extrapolate before schedule.start or after
schedule.stop. To label the final close, `rate(schedule.stop)` is also allowed:
it is the terminal value of the last model evaluated at that instant, its left
limit. That read exception does not enable production after stop. There is no
implicit new segment, reset or operational state at the end of the calendar.

ForecastRow and forecast are reused from the previous monthly module. as_of must
be month-end and months a non-negative integer, without bool. The first row has
zero volume and cumulative; its rate is that at the start of the day after as_of.
Then it integrates each complete calendar month, subdividing it at all segment
boundaries. Actual days, leap February and year changes are not approximated to
constant-length months. Historical cumulative is not included and cumulative is
not reset by a reset; it starts only at the forecast reference.

**Closing boundary example:** if production is reset to 90 bbl/d on 1 March,
the row for 29 February integrates the previous February curve, but its closing
rate shows 90 (the instant 1 March). The forecast started at as_of=29 February
has an initial row with rate 90 and zero volume. The reset does not re-integrate
any February day. In the last row of the calendar the special terminal value
described above is used. months=0 can read that terminal reference; a later month
is rejected. A partially covered final month is not prorated: if coverage is
missing up to its next start, the entire request is rejected.

## Validation and limits

Dates with time/strings, empty/inverted intervals, non-finite parameters,
negative D, b outside [0,1], null/absent q0 in reset and parameters contradictory
with the mode are rejected. Validations raise ValueError. Continuity reuses the
errors and limits of `reanchor`: if the previous rate underflows to zero or
cannot be represented, a positive rate is not invented. A reset is indeed
independent of that evaluation because it declares its own rate.

Each integral preserves the limits of the public Arps evaluator. Non-finite sums
are rejected with ValueError; model or calendar overflows/errors may produce
ValueError/OverflowError. Binary64 may produce underflow in very small rates/
volumes; it is not an economic limit. Precision is not guaranteed for every
extreme finite parameter. Years allowed by date: 1–9999. The constructor validates
coverage, not physical suitability of the production calendar. The tolerance of
the exercised cases is 3e-12 relative/1e-10 absolute, not a universal bound.

## Synthetic cases and acceptance

`cases/arps-schedule.json`: February 2024 with 14 exponential days
(q0=120, D=ln2/14), 15 continuous harmonic days (inherited q0=60, D=1/15),
and reset to constant 90 bbl/d on 1 March until 1 May. The 70-digit Decimal
oracle computes February as `840/ln(2)+900*ln(2)` bbl; March is 2790 bbl and
April 2700. The left rate at 1 March is 30, the right rate is 90. Schedule or
the production integral is not called to create the fixture.

The API tests exercise forecast, cumulative, leap month, mid-month change,
continuity with new D/b, internal/closing reset, terminal read, partition of the
same curve for b=0, near 0, 0,5, near 1 and 1, constant, new year, immutable
snapshot and rejection of gaps/overlaps/range.

From the checkout run `PYTHONPATH=src python -m unittest discover -s tests -v`.
Build a wheel without deps and install it --no-deps in a clean venv without
system-site-packages. Copy tests/specs/cases outside the repo and run there
`python -I -m unittest discover -s tests -v`. Also run the previous example with
-I; verify import from site-packages, source/installed hash and empty Requires-Dist.
Exact SHA, wheel hash and results are recorded in the PR. Other systems/Python,
field data and UI/legacy semantics are not verified.

## Sources and decisions

Method defined by Wellkit: the piecewise calendar schedule, its boundary
semantics and accumulation rules are Wellkit's own explicit contract; the local
rate–time curve is the Arps model cited in [arps-general.md](arps-general.md).
