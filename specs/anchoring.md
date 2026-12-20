# Explicit anchoring and re-anchoring of Arps curves

## Status and scope

Partial delivery of «Anchoring and re-anchoring of a curve to history»: forward
mathematical translation for exponential/hyperbolic/harmonic Arps and rescaling
to a declared positive observation, either instantaneous rate or complete
monthly volume. There is no fitting or selection of observations/family.
Historical series are neither received nor modified. It does not include
piecewise forecasting or limits.

## Pending documentary scope

Only the scope of `dca-schedule-closure/docs/final-history-proof.json` was
requested for consultation. That file was not in the workspace and could not be
recovered from the inferred GitHub location or by name search. An accessible
locator was requested while the independent mathematical core was being
implemented. **The broad item is not considered complete without checking that
document.** Requirements or semantics not read from the document are not
attributed to it, and UI behavior or singular states are not imported. What is
pending is scope validation, not a request for infrastructure changes.

The following contract is Wellkit's own, explicit and limited to the two existing
Arps model types. It does not extend to Duong/SEPD/PLE, nor does it promise
inverse re-anchoring outside the previous domain. No model code, TODO or shared
files are modified, and there are no new dependencies or vendor data/code.

## Sources and decisions

The re-anchoring identity follows algebraically from the decline models of
[J. J. Arps, *Analysis of Decline Curves*](https://doi.org/10.2118/945228-G). See the equations in
[monthly Arps](arps-monthly.md) and [general Arps](arps-general.md). Re-anchoring
requires neither observing nor fitting data. Method defined by Wellkit: the API
allows forward-only re-anchoring and specifies the normalization used for
explicit rescaling. With
original origin/anchor A, qA in bbl/d, nominal D_A in 1/day, b in [0,1] and new
origin B>=A, delta=(B-A).days:

```
q(t) = qA (1+b D_A t)^(-1/b)             b>0
q(t) = qA exp(-D_A t)                   b=0
D(t) = D_A/(1+b D_A t)

qB = q_original(B)
D_B = D_A/(1+b D_A delta)
b_B = b
1+b D_A(delta+s) = (1+b D_A delta)*(1+b D_B s)
```

The last identity proves `q_new(B+s)=q_original(B+s)`. For b=0 it uses
`exp[-D_A(delta+s)]=exp(-D_A delta)*exp(-D_A s)`. By integration, all volumes
[start,stop) with start>=B remain the same, as does the instantaneous decline D
at any future date. b=1 is harmonic; D=0 keeps the curve constant. The operation
does not preserve a historical cumulative as state: forecast always accumulates
from its own explicit reference.

`reanchor(model, *, at)` returns a new model **of the exact same type**
(previous exponential or general). The original model remains intact. at is the
start of a date, not an implicit close. Only at>=model.anchor is allowed: it
does not extrapolate to an earlier origin or cross mathematical poles.
The original model.anchor parameter must be kept by the caller if provenance
is needed; the new model contains only its new origin and parameters.

## Explicit rescaling: changes the curve, does not fit data

`scale_to_rate(model, *, at, rate_bbl_day)` first translates to at, keeps D_B
and b, and replaces qB with the declared positive instantaneous rate Y in bbl/d.
It is equivalent to multiplying the future curve by alpha=Y/q_original(at). The
shape and instantaneous decline are preserved; rates and volumes change by
alpha. fit is not called and the history or input model is not altered.

`scale_to_monthly_volume(model, *, observation)` requires an existing monthly
`MonthlyVolume` from arps_monthly: month first day, positive volume_bbl and
complete=True. It translates to the start of that month M and computes the
monthly integral A_M with q0=1 and the preserved D_M/b:

```
q_new(M) = observed_volume_bbl / A_M
A_M = integral_[M,next_month_start) curve_with_unit_q0
```

It is an explicit normalization of the model to an **integral**, without
silently converting one measurement into another. `V/days` is the average
monthly rate, not the instantaneous rate at the start or close of a month with
decline. They coincide only with D=0. A model is returned whose origin is M,
from which future months can be projected. The observed month can be evaluated
retrospectively, but the observation is not overwritten nor is production added
to the history.

The two functions are distinct, with units in their names/arguments. Passing
MonthlyVolume as a rate, or a scalar as MonthlyVolume, is rejected. It cannot
detect a caller falsely labeling an average rate as instantaneous: the contract
requires the caller to state correctly what was observed. No «last month» is
chosen, absences are not compressed and zeros are not fabricated.

## Inputs

```python
from datetime import date
from wellkit.decline import (
    Arps, MonthlyVolume, forecast, reanchor, scale_to_monthly_volume, scale_to_rate,
)

original = Arps(date(2024, 2, 1), 128, 2/29, 0.5)
shifted = reanchor(original, at=date(2024, 3, 1))
rate_scaled = scale_to_rate(original, at=date(2024, 3, 1), rate_bbl_day=200)
measured = MonthlyVolume(date(2024, 3, 1), 1500)
volume_scaled = scale_to_monthly_volume(original, observation=measured)
print(shifted)
print(volume_scaled.volume(date(2024, 3, 1), date(2024, 4, 1)))
print(forecast(volume_scaled, as_of=date(2024, 3, 31), months=1)[-1])
```

All dates are datetime.date without time and the times are actual calendar days.
Rates are evaluated at the start of the day; to observe the **close of 29
February** one must explicitly pass at=1 March. No day is implicitly added to
the anchoring arguments. In forecast, by its previous contract, labels are
closes: the first as_of row has zero volume/cumulative and rate at as_of+1 day.
Then it integrates complete months with their actual days, leap years and year
change. A model anchored on 1 March cannot be projected from a January
reference. A mid-month anchor does not allow normalizing a complete-month
observation whose start precedes that anchor.

## Validations and precision

Finite int/float numeric inputs, without bool/strings. q0/observations must
be strictly positive; D>=0 and b∈[0,1]. D=0 is valid; a zero observation is
not: operational shut-ins or a null fit are not inferred. None, absence,
partial volume and non-month-start dates are rejected. Months with a
non-representable next exclusive start (December 9999) are also rejected.
Foreign model types, subclasses and objects with a similar API are not
interpreted.

AnchoringError(ValueError) has a stable code:

| code | Condition |
| --- | --- |
| unsupported_model | Type other than the two concrete Arps models |
| invalid_date | Time/string, non-start month or non-representable exclusive end |
| before_anchor | Request outside the original model's time domain |
| invalid_number | Measurement/parameter non-finite, null, negative, absent or wrong type |
| invalid_observation | Monthly observation not explicit or incomplete |
| numeric_range | Non-evaluable source, rate underflowed to zero, lost decline, zero/non-finite unit integral or non-representable new parameters |

An underflowed predicted rate is not turned into a successful fit to a positive
observation. Translation that cannot represent its source curve is rejected.
Monthly rescaling uses the unit integral to avoid dividing the observation by a
huge predicted volume and then multiplying rates. Unit/date changes are not
inferred. Tolerance exercised: 3e-12 relative/1e-10 absolute, not a universal
guarantee for extreme binary64 parameters. Future evaluations and cumulative/
calendar preserve the limits and errors of the original models. No fit or
statistical quality evidence is returned.

## Synthetic cases and acceptance

`cases/anchoring.json` is synthetic and portable. Origin 2024-02-01, new origin
2024-03-01 (29 leap days), q0=128. Cases: exponential D=ln(2)/29,
hyperbolic b=0,5 and D=2/29, harmonic b=1 and D=1/29. The 70-digit Decimal
oracle derives local rate, local D and March integral directly from the
formulas; it does not call the module. It includes rescaling to 200 bbl/d
instantaneous and 1500 bbl monthly, with results different from the monthly
average.

API tests: rate/integral identity and instantaneous D, composition of two
translations, forecast, b→0/b→1, constant, non-mutation, explicit scaling by
integral vs rate, zero/absence/partial/dates and numeric rejection.

Run the checkout suite, build a wheel without deps, install with --no-deps in a
clean venv, copy tests/specs/cases outside the repo and run there
`python -I -m unittest discover -s tests -v`. Also run the previous example
with -I, check site-packages, source/installed hash and empty Requires-Dist.
SHA and wheel hash are recorded in the PR. Other systems/Python and field
series were not verified. Checking the requested scope JSON remains pending.
