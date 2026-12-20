# Flow discounting with explicit effective rate and period

## Scope and traceability

Independent implementation of TODO.md line 81 at base
`aaf6e71455a3768a92cb11e83cc201fc4d083246`:
`- [ ] Flow discounting with explicit period and rate.`
It performs arithmetic on synthetic flows, with standard library. It does not
compute a financial decision, recommendation, rate of return, ranking, taxes,
inflation, portfolio total or risk treatment. It does not modify TODO or shared
modules. It does not assume currency, dates or annual rate.

## API and example

```python
from wellkit.series import CashFlow, discount_flows

result = discount_flows(
    [CashFlow(0, -100), CashFlow(1, 110), CashFlow(2, 121),
     CashFlow(3, None), CashFlow(4, 0)],
    effective_rate=0.1, period_unit='synthetic-period', value_unit='synthetic-currency',
)
assert result.period_unit == 'synthetic-period'
assert abs(result.flows[1].present_value - 100) < 1e-12
assert abs(result.flows[2].present_value - 100) < 1e-12
assert result.flows[0].present_value == -100
assert result.flows[3].present_value is None
assert result.flows[4].present_value == 0
```

`discount_flows(flows, *, effective_rate, period_unit, value_unit)` receives a
finite iterable of `CashFlow(time, amount)` and returns immutable
`DiscountedSeries`. All rate, period and unit arguments are explicit, without
defaults. Pairs without a CashFlow type are not accepted as implicit substitutes.

- `effective_rate`: finite Python int/float, strictly greater than -1. It is an
  **effective fraction per one period**, not nominal, continuous or a percentage.
  0.1 means 10% per period; 10 means 1000%, and is valid. It is not silently
  divided by 100 nor is an annual rate converted to monthly. Negative rates in
  (-1,0) are allowed, besides zero and positive; r=-1 is outside.
- `period_unit`: non-empty, non-whitespace-only Python str label, preserved
  exactly. It identifies the period of the rate and of time. There is no calendar
  or special interpretation of month/year: changing only the label does not change
  the numbers.
- `value_unit`: non-empty, non-whitespace-only Python str label, preserved
  exactly. It identifies the common unit of all flows, for example a synthetic
  currency. No automatic conversion or dimensional validation is performed.
- `time`: finite non-negative Python int/float. It is the explicit number of
  periods from valuation origin t=0, including zero and fractional times.
  It is not a row index, datetime.date, timestamp or duration inferred from a date.
- `amount`: finite Python int/float or None. Negative and zero flows are allowed.
  None is an unknown flow and produces None present value. It is never interpreted
  as zero. All numbers exclude bool, subclasses and integers outside float.

The caller declares comparable time basis and unit. For an effective annual rate
and monthly flows, the caller must supply times in fractions of the defined year,
or explicitly convert to another equivalent effective rate outside this function.
No day-count rule is deduced nor is a date converted using 30/360, calendar days
or another implicit convention.

## Formula, order and results

With constant rate r and time t:

`PV = amount / (1+r)**t = amount * exp(-t * log1p(r))`.

Present value has the same unit as amount and refers to origin t=0.
The flow sign is preserved. At zero time, zero rate or zero flow, the validated
amount is returned without arithmetic changes; even the sign of -0.0 is kept.
A null keeps amount=None and present_value=None, but its time is validated equally.

There is no sorting or grouping: output `flows` is a tuple in input order of
`DiscountedFlow(time, amount, present_value)`. Repeated times are valid separate
flows, not ambiguous duplicates to be removed. A time gap does not create a row.
Empty input returns flows=(), with validated metadata.
`DiscountedSeries` keeps effective_rate (float), period_unit and value_unit.
Dataclass constructors are containers; discount_flows validates input.

Input list and flows are not modified. A failure prevents returning partial
output. Broken iterators and non-iterable arguments keep their Python error.

## Precision and limits

For non-null amount and r,t non-zero, the final magnitude is evaluated as
`exp(log(abs(amount)) - t*log1p(r))` and the sign is restored. This avoids
requiring an isolated discount factor to be representable: for example, 1e300
with r=1e200 and t=2 gives approximately 1e-100, although the isolated factor is
of order 1e-400. It also allows a very large isolated factor multiplied by a
small flow. `log1p` preserves small rates that would be lost by first computing 1+r.

Binary float and platform math functions are used; it is not exact decimal
arithmetic. Rounding and representable subnormals are allowed. If the present
value of a non-null flow overflows or rounds to zero, it is rejected with
result_out_of_range, instead of inventing a zero. No fallback adjusts rate, time
or amount to avoid failure. Zero and None do not need to evaluate a potentially
overflowed factor, although rate and time must be valid.

## Rejections

| SeriesError (stable message) | Condition |
| --- | --- |
| invalid_period | Invalid period label |
| invalid_unit | Invalid unit label |
| invalid_rate | Non-finite rate, invalid type or r <= -1 |
| invalid_flow | Row is not CashFlow |
| invalid_time | Non-finite, negative time or invalid type (including date) |
| invalid_amount | Non-finite amount or invalid type |
| result_out_of_range | Non-finite present value or non-zero value rounding to zero |

Validation order: period_unit, value_unit, effective_rate; then each row in
input order: type, time, amount, result. NaN and infinities are not equivalent to
null. There is no coercion of percentages/numeric strings or dates.

## Manual cases and invariances

[cases/series-discount.json](cases/series-discount.json) contains only new
synthetic inputs and expectations: 110/1.1=100; 121/1.1²=100; negative sign;
20/√4=10 for r=3 and t=0.5; rate -0.5 with 5/0.5=10; zero rate; null and zero.
Expectations are not generated by the tested method.

`tests/test_series_discount.py` checks the fixture through the public API with
absolute tolerance 1e-12, linearity in amounts, explicit equivalent period change
(21% annual at t=1 and 10% semiannual at t=2), permutation invariance and absence
of mutation. It also tests r=10 without percentage reinterpretation, repeated/
fractional times, signs, null, zero, r=-1, types, rejected dates, subnormals,
small rates and extremes whose final product is representable. Extreme cases have
relative tolerance 2e-12 and do not claim decimal financial precision. The case
r=1e-16,t=1e16 compares with exp(-1) at 1e-15 absolute.

The PR records exact SHA, wheel SHA256 and full suite with installed API in a
clean venv, Python -I outside the checkout. Other Python versions/platforms and
equivalence with external software are not verified. No new dependencies.

## Sources and decisions

Method defined by Wellkit: discounting by an explicit constant effective rate and
explicit period count, its log-space evaluation and rejection rules are Wellkit's
own explicit arithmetic contract; no external financial standard or vendor code
is attributed.
