# Integrated monthly Arps fit with declared b

This specification is self-contained. The new API fits q0 and D by least
squares on calendar-month volumes, for a fixed b chosen by the caller:
hyperbolic `0<b<1` or harmonic `b=1`. It returns a `MonthlyFit` whose `Arps` model
can be passed to `wellkit.decline.forecast`.
It uses only the standard library. It does not modify the existing exponential
preparation, fit, import or projection. It does not select a family or estimate b.

## Status and scope

| Item | Status when combining this change with #14 | Reason |
| --- | --- | --- |
| Harmonic Arps. | Complete in the integrated monthly scope | b=1 defines the family; rate, volume, projection and fitting of its two parameters q0 and D are available, with boundary diagnostics and limits. |
| Hyperbolic Arps. | Fixed-b fit in this contract | Any b in (0,1) is projected and q0/D are fitted with known b. The bounded fit with free b is described in [Arps with free b](arps-free-b.md). |

This diagnosis does not change TODO, the index or other coordination files.
«Classic rate–time fit» and «Classic rate–cumulative fit» are separate
capabilities and are not completed here. Economic cutoffs, terminal transitions,
uncertainty or physical validation on real wells are not implemented either.

## Inputs

```python
from datetime import date
from wellkit.decline import Hyperbolic, MonthlyVolume, fit_monthly, forecast

# Synthetic harmonic case: March and June are missing rather than measured as zero.
history = [
    MonthlyVolume(date(2024, 2, 1), 2364.0909322134125),
    MonthlyVolume(date(2024, 4, 1), 1504.5118561955974),
    MonthlyVolume(date(2024, 5, 1), 1302.5776511891786),
    MonthlyVolume(date(2024, 7, 1), 983.5848277669351),
]
result = fit_monthly(history, Hyperbolic(b=1, max_decline_per_day=0.1))
rows = forecast(result.model, as_of=date(2024, 7, 31), months=1)
print(result.model, result.sse_bbl2, result.identification)
print(rows[-1])
```

`fit(data: Prepared, *, b, start=None, stop=None, max_decline_per_day=1.0)`:

- `Prepared`, `MonthlyVolume` and `prepare` are the structures already existing in
  `arps_monthly`. Each observation is the volume in bbl of a complete month,
  with a `datetime.date` for its first day. Times, partial months, duplicates,
  negatives or non-finite values are not accepted. It is revalidated even for a
  manual Prepared. It must be ordered and its anchor cannot exclude stored
  observations.
- The optional selection `[start,stop)` uses month starts. The prepared anchor
  is kept unless `start` is explicit, which becomes the fitted model's anchor.
  Months previously excluded by `prepare` are not recovered.
  Each month keeps its actual duration and separation. There is no interpolation.
- `prepare` preserves measured zeros; `fit` rejects any zero inside its window.
  Zeros outside it do not participate. At least three positive months are
  required after selection, without requiring contiguity. An empty window is a
  validation error. Three months do not guarantee physical identification.
- b is a finite int/float in `(0,1]`, without bool or strings. b=0 is rejected:
  the exponential fit remains in its previous API. The D limit must be a
  positive finite int/float, without bool. Percentages are not converted to fractions.
- D is nominal **per day at the anchor**, q0 is instantaneous rate in bbl/d at the
  start of the anchor. Average rates or logarithms are not fitted. The result
  contains `model`, `sse_bbl2` in bbl², `max_decline_per_day`,
  `at_zero_boundary` and `identification`. It is an immutable dataclass.
- `identification='zero_boundary'` and `at_zero_boundary=True` declare D=0.
  This constrained optimum may appear with growing rate data: it does not prove
  constant reservoir production. For an interior minimum,
  `'interior_bounded_profile'` is returned; it does not certify uniqueness or
  confidence.

forecast returns an initial row with zero volume/cumulative and then the complete
months, in bbl and bbl/d. The label for the last day of the month represents the
instant at the start of the next day. The cumulative starts from the projection,
not from history. In the example q0=95 bbl/d and D=0,012/d are recovered; August
integrates 874,7762265503791 bbl and closes at 26,71541057367829 bbl/d.

## Formula and numerical method

For actual days t since the anchor:

```
q(t) = q0 (1+b D t)^(-1/b)                     [bbl/d]
F(t) = q0/[D(1-b)] [1-(1+b D t)^((b-1)/b)]    0<b<1, D>0
F(t) = q0/D ln(1+D t)                        b=1, D>0
F(t) = q0 t                                 D=0
V_i(q0,D) = F(t_fin_i)-F(t_inicio_i)           [bbl]
A_i(D) = V_i(1,D)
q0(D) = sum(A_i Y_i)/sum(A_i²)
SSE(D) = sum((q0(D) A_i-Y_i)²)                 [bbl²]
```

The integrals are evaluated through `Arps.volume`, which integrates locally
with log1p/expm1 and avoids subtracting nearby cumulatives. The objective
function is unweighted SSE: there are no duration weights or observation
transformations. For stability Y is scaled by its maximum and A by its maximum.
q0 and SSE are recovered in the original units at the end. For positive data,
the profiled q0 is positive; no arbitrary upper bound on q0 is needed.

D is explored on `[0,max_decline_per_day]`: 256 uniform intervals plus
`upper*2^-i`, i=1..52, and both endpoints. All strict local minima in at least
one neighbor are refined with 100 golden-section iterations between their
neighbors; an endpoint that is the lowest of its interval is refined inside that
interval, so an optimum between the last inner node and the limit is found.

<a id="answer-at-an-endpoint"></a>
Endpoints are compared. A candidate beside an endpoint, up to its next node or
1e-8 of the range, gives way to it unless it is lower than the endpoint's
normalized SSE f by more than `4e-15*sqrt(f)`, the rounding of a sum of squares of
order-one residuals; both factors are Wellkit decisions. If the normalized SSE at
zero is <=1e-28 and the candidate only improves it, D=0 is kept exactly.
Variation of the sampled profile <=1e-14 of the normalized energy of Y is
declared numerically flat.
An optimum >=`upper*(1-1e-8)` is rejected as an upper boundary, even if the true
synthetic parameter coincides with the limit. Widening it requires the caller
to supply another explicit limit.

It is a finite numerical search; the grid does not prove a global minimum or
uniqueness. The flat-profile diagnostic detects global numerical insensitivity
in the chosen interval, not all forms of local or statistical poor
identification with noise. Covariances, confidence intervals or adequacy tests
are not computed. A good SSE is not returned as physical certification.

## Rejections

`FitError` inherits from `WellkitError` and reports the reason in `code`.
Preparation uses the [common monthly codes](arps-monthly.md#códigos-de-rechazo).

| code / error | Condition |
| --- | --- |
| `measured_zero` | Any measured zero volume in the fit window |
| `insufficient_data` | Fewer than three positive months in a non-empty window |
| `unidentifiable` | Numerically flat profile within the limits |
| `upper_boundary` | Optimum at/as close to the upper limit as 1e-8 relative |
| `numeric_range` | Zero/non-finite unit profile, non-evaluable integral or non-representable final q0/SSE |
| `invalid_model` | Invalid b or D limit |
| `calendar_domain` | Month without a representable exclusive end |

binary64 is used, with no guarantee for every extreme finite parameter. An anchor
far before the first observation may underflow all unit integrals at some search
point: `numeric_range` is returned, not an apparently successful fit or a silent
domain reduction. Partial underflows and SSE may lose precision; there is no
arbitrary-precision arithmetic in production. Only months with an exclusive end
representable by datetime.date are admitted (for example, December 9999 has none).

## Sources and decisions

The rate–time relation is that of J. J. Arps (1945), *Analysis of Decline Curves*,
[DOI 10.2118/945228-G](https://doi.org/10.2118/945228-G);
[public AIME abstract](https://onetunnel.org/documents/petroleum-economics-analysis-of-decline-curves-t-p-1758-petr-tech-sept-1944-).
The equations can be consulted in H. Dou et al. (2009), *Analysis and
Comparison of Decline Models*, SPE RE&E 12(1), 68–78,
[DOI 10.2118/106440-PA](https://doi.org/10.2118/106440-PA),
[public text deposited by the author](https://www.researchgate.net/publication/250089911_Analysis_and_Comparison_of_Decline_Models_A_Field_Case_Study_for_the_Intercampo_Oil_Field_Venezuela),
equations 1, 2, 4 and 6. No reading of the original 1945 full text is claimed,
nor are field data or vendor code copied. The integral and the linear profile
of q0 are derived here; the search is a standard in-house implementation.

`cases/arps-general-fit.json` is portable, with no absolute paths or external
data. It uses anchor 2024-02-01, months February/April/May/July (March and June
missing), q0=128, D=0,02, b=0,5 and q0=95, D=0,012, b=1. The volumes and the
projected August are generated with the preceding antiderivatives in 70-digit
Decimal from those exact decimal parameters, without calling the fitted API.

The noisy case adds `[12,-17,9,-3]` bbl to the published decimal volumes.
Its oracle uses bisection on the analytic derivative of the profiled SSE: 220
steps on `[0.001,0.1]`, with 70-digit Decimal. To reproduce it, use:

```
b=0.5: A=h/[(1+D a/2)(1+D z/2)]
       A'=-A/2 [a/(1+D a/2)+z/(1+D z/2)]
b=1:   L=ln[(1+D z)/(1+D a)], A=L/D
       A'=[z/(1+D z)-a/(1+D a)]/D-L/D²
SSE'(D)=2 q0(D) sum[(q0(D) A_i-Y_i) A'_i]
```

The derivative has opposite signs at the bracket endpoints in those two cases;
it is not a general claim for any series. The oracle does not use golden section
or the module's production integrals. Relative recovery tolerances without noise
are 2e-12; with noise 2e-7 for parameters and 1e-11 for SSE, due to the finite
resolution of the binary64 minimum.

The tests exercise fit→forecast, recovery, unweighted SSE with noise,
zero/upper boundaries, flat profile, numeric limits, selection and zeros in
windows, revalidation, missing months, leap year and the b→0 limit against the
existing exponential fit. They are not validation with field data.

## Verification reproduction

From the checkout:

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
python -m pip wheel --no-deps --wheel-dir /tmp/arps-fit-wheel .
python -m venv /tmp/arps-fit-venv
/tmp/arps-fit-venv/bin/python -m pip install --no-deps /tmp/arps-fit-wheel/wellkit-0.3.0-py3-none-any.whl
```

Copy tests and specs/cases outside the checkout to `/tmp/arps-fit-installed`,
run from there with `/tmp/arps-fit-venv/bin/python -I -m unittest discover
-s tests -v`. Also run the complete example of this specification there with
Python -I, confirm import from site-packages and absence of Requires-Dist.
The exact SHA of the tested code, wheel hash and actual results are recorded
in the PR. Linux and the Python available in Cloud are verified. Other systems,
other versions and suitability for real data remain unverified.
