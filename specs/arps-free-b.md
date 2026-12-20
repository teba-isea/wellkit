# Monthly hyperbolic Arps: bounded fit of q0, D and b

The public entry point is `wellkit.decline.fit_monthly` with `FreeB`. It fits
three parameters from integrated monthly volumes, without choosing a family.
It reuses `arps_general.Arps.volume` and returns that same Arps for `forecast`.
Standard library only. This change completes «Hyperbolic Arps.» within the
monthly scope defined together with #14 and #20: projection and q0/D/b fitting
with an explicit domain and rejection of unresolved cases. It does not complete
classic rate–time or rate–cumulative fitting, economic cutoffs or other items.
It does not modify TODO or previous APIs. «Harmonic Arps.» was already complete
with b=1 in #20.

## Contract and public entry point

```python
from datetime import date
from wellkit.decline import FreeB, MonthlyVolume, fit_monthly, forecast

# Sintético: meses naturales ausentes, nunca sustituidos por cero.
history = [
    MonthlyVolume(date(2024, 2, 1), 3043.086694516491),
    MonthlyVolume(date(2024, 4, 1), 1536.7541243515234),
    MonthlyVolume(date(2024, 5, 1), 1184.733963792346),
    MonthlyVolume(date(2024, 8, 1), 580.4862815679066),
    MonthlyVolume(date(2024, 11, 1), 325.61714185513426),
    MonthlyVolume(date(2025, 2, 1), 195.50686607368837),
    MonthlyVolume(date(2025, 5, 1), 149.5403800094184),
    MonthlyVolume(date(2025, 9, 1), 94.72443449734643),
]
result = fit_monthly(history, FreeB(b_bounds=(0.05, 0.95), decline_bounds_per_day=(0, 0.1)))
print(result.model, result.sse_bbl2, result.quality, result.profile_interval_b)
print(forecast(result.model, as_of=date(2025, 9, 30), months=1)[-1])
```

`fit(data: Prepared, *, b_bounds, decline_bounds_per_day)` requires both limits:
`0<b_min<b_max<1`, `0<=D_min<D_max` finite. They are pairs of Python int/float,
excluding bool and strings. b=0/1 are not included, and exponential or harmonic
is not selected when data resemble them: the requested domain boundary is
rejected. The caller must decide the domain; it is not silently widened.

`arps_monthly.prepare` is reused: optional month-start selection `[start,stop)`,
explicit anchor or first selected month, chronological order and preservation of
calendar gaps. Each volume in bbl corresponds to the complete calendar month,
with date values without time. The fit revalidates even a manual Prepared, and
requires five distinct positive months. Measured zeros are preserved during
preparation but rejected when fitting. Duplicates, negatives, non-finite values,
partial months and Prepared without valid order are errors. Sorting must happen in
prepare; reversing inputs to prepare produces the same result. This fit's window
is all of Prepared; it is selected before invoking it, without an additional
window API.

q0 is bbl/d at the start of the anchor; D is nominal daily at that same date,
b is dimensionless. Actual calendar days are used, not monthly average rates.
The returned Arps goes directly into forecast: initial rows with zero volume and
cumulative, then complete-month integrals with bbl/bbl/d and close of the last
day understood as the start of the next. No historical volume is included.

Immutable FreeBMonthlyFit declares model, SSE bbl², both domains, number of months,
volume scale, normalized SSE, competitive b interval, SSE increase defining that
interval, `quality` and `context`. The accepted quality is
`resolved_interior_profile`: resolution according to the following criterion,
without claiming physical identification, global uniqueness or goodness of fit.
Normalized SSE and context allow reviewing a noisy result; there is no automatic
acceptance of physical adequacy merely because an interior minimum exists.

## Objective function, scaling and minimizer

For t in days since the anchor and q0>0, D>=0, 0<b<1:

```
q(t) = q0 (1+b D t)^(-1/b)                            [bbl/d]
F(t) = q0/[D(1-b)] [1-(1+b D t)^((b-1)/b)]            [bbl], D>0
F(t) = q0 t                                         [bbl], D=0
A_i(D,b) = integral mensual con q0=1
q0(D,b) = sum(A_i Y_i)/sum(A_i²)
SSE(D,b) = sum((q0(D,b) A_i-Y_i)²)                    [bbl²]
```

The objective is unweighted SSE, without log transformation or division by days.
The general module's integral uses log1p/expm1 locally; it does not subtract
nearly equal cumulatives. Y is scaled by `s=max(Y)` and each vector A by `max(A)`.
Normalized SSE E is minimized; the output is restored to bbl² by multiplying by s².
Normalized energy is `U=sum((Y_i/s)²)`. Scaling changes neither the minimizer nor
the quality criterion. No vendor library or external optimizer is used.

For each b, q0 is profiled analytically and D is minimized on the requested closed
interval. The D grid joins 64 uniform intervals in D, 64 in `log(1+D*T)` where T
is the end of the last month since the anchor, and 40 powers of two from the
lower limit. All sampled local minima (strict in at least one neighbor) are
refined with 70 golden-section iterations; endpoints are compared. Profile P(b)
takes the smallest E found. b is explored with 32 uniform intervals and the same
refinement. Profiled values are cached during a single call.

This is a finite bounded search with local refinements; it does not certify the
global minimum. The tests compare the objective on independent sampling of the
domain edges/interior, and the noisy minimum with a Decimal oracle that uses
another minimizer. The limits are not universal reservoir constraints.

## Resolution criterion, boundaries and ambiguity

Any best b at distance <=1e-6 of its domain width from an endpoint, or best D at
distance <=1e-8 of its width, is rejected. A sampled b profile with variation
<=1e-12 U is rejected as flat. A parameter is not called identified just because
the search happened to terminate.

With n months and normalized E_min, a competitive band is defined:

```
delta = max(1e-12 U, 4 E_min/(n-3))
P(b) <= E_min + delta
```

The first term is a numerical resolution floor; the second uses the residual
scale with n-3 degrees of freedom and a conservative factor 4. It is a
sensitivity/noise heuristic, **not a confidence interval**, nor does it assume
that real noise is independent or homoscedastic. No probabilistic uncertainty
is obtained.

It is rejected if a D endpoint is competitive while holding b at the best value,
or if there are competitive D minima separated by more than 1/64 of the D width.
Competitive b minima separated by more than 1/32 of the b width are rejected.
A competitive b endpoint indicates lack of information; other separated minima
indicate ambiguity. In addition, the band is evaluated on the b grid plus the
candidates: several disconnected components are rejected. Its two outer
crossings are refined with 35 bisections. The band is required not to reach b
limits and to span at most half of the requested domain. Only then is the model
returned.

Failing cases: D=0, decline so small/window so short that it does not inform
curvature, nearly flat profiles, noise that makes a wide domain competitive, a
best solution on a boundary, or separated competitive minima. The result does
not ensure that no other minima exist between nodes, nor does it detect every
local ill-conditioning or parameter dependence. On rejection, review the data,
widen the informative window or use fixed b explicitly with the API of #20;
never turn rejection automatically into selection of another family.

`FitError` inherits from `WellkitError`. It exposes `code` and `context` with
candidate b and D, normalized SSE and domains when available.

| code | Reason |
| --- | --- |
| insufficient_data | Fewer than five positive months |
| measured_zero | Measured zero in Prepared |
| boundary | Best b or D at/as close to a boundary as the preceding tolerances |
| weak_curvature | Flat profile, competitive boundary or overly wide band |
| ambiguous | Separated competitive minima or disconnected competitive regions |
| numeric_range | Objective, grid, q0, SSE or delta not representable |

Preparation uses the [common monthly codes](arps-monthly.md#códigos-de-rechazo).
Invalid limits produce `invalid_model` and months without a representable
exclusive end produce `calendar_domain`. In binary64, remote anchors, underflow
and extreme parameters may lose precision or cause rejection. Covering every
finite float is not promised. No successful model is returned together with a
rejection. The interface remains marked experimental so as not to promise a
universal quality policy.

## Bibliography and synthetic oracles

J. J. Arps (1945), *Analysis of Decline Curves*,
[DOI 10.2118/945228-G](https://doi.org/10.2118/945228-G),
[public AIME abstract](https://onetunnel.org/documents/petroleum-economics-analysis-of-decline-curves-t-p-1758-petr-tech-sept-1944-).
The rate–time equation is accessible in H. Dou et al. (2009), *Analysis and
Comparison of Decline Models*, [DOI 10.2118/106440-PA](https://doi.org/10.2118/106440-PA),
[public text deposited by the author](https://www.researchgate.net/publication/250089911_Analysis_and_Comparison_of_Decline_Models_A_Field_Case_Study_for_the_Intercampo_Oil_Field_Venezuela),
equations 1/6. No reading of the complete 1945 Arps text is claimed, nor are data
from the article used. The q0 profile, search and resolution criterion are those
described here, not a statistical criterion attributed to those sources.

`cases/arps-free-b.json` is portable. Two independent triplets: (128, 0,015,
0,42) and (82, 0,007, 0,72), anchor 2024-02-01, observations February/April/May/
August/November 2024 and February/May/September 2025. They are computed by
70-digit Decimal antiderivatives, without the production kernel. Noise adds
`[0.7,-1.1,0.4,1.3,-0.6,0.9,-0.8,0.2]` bbl to the published decimal values.

The noisy oracle profiles q0 with those antiderivatives and solves in (D,b) by
70-digit Decimal damped Newton. It starts from (1,05 D, 0,95 b), uses gradient
and Hessian from symmetric differences with steps h_D=1e-12 and h_b=1e-10, 20
steps, and halves each step until staying in the domain and not increasing SSE.
It is independent of the production grid/golden section. Test tolerances:
2e-10 relative for exact parameters, 2e-7 with noise, 2e-10 for noisy SSE.

The API tests cover recovery, fit→forecast, noise, objective in the domain,
ordering, lack of curvature, boundaries, b=0/1 without family selection,
validation and range. The ambiguous-rejection test uses an analytic two-basin
kernel as a test double for the searcher; it is not presented as an Arps well
series. The recovery and objective tests always use the real integral.

## Package verification

Build a wheel without dependencies and create a clean venv. Copy tests and
fixtures outside the checkout, run there with `python -I -m unittest discover -s tests -v`
and also run the preceding public entry-point block with Python -I. Confirm
import from site-packages, empty Requires-Dist and installed module hash equal to
source. Exact SHA and wheel hash are recorded in the PR. Windows/macOS, other
Python versions and suitability for field data are not verified here. No merge
is performed and CI is not retried.
