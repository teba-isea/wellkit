# Engineering workflow controls · v2

## Status and scope

The [catalog](catalog.toml) identifies the active contracts. The [evaluator](../evaluation/evaluate.py) and the tests check the installed API. The data are synthetic. Conservation relations and calendar arithmetic are derived here. No field reserves or uncertainty are inferred.

<a id="producción-por-fecha-de-corte"></a>
## Production by cutoff date

For [monthly Arps](arps-monthly.md), only complete months inside [start, day after cutoff) are fitted. The cutoff is month-end. The initial row has zero volume and the horizon counts subsequent months. The fit origin may precede the cutoff. The integral of 10 bbl/d over January, February and March 2024 produces 310, 290 and 310 bbl. The projection gives 300 and 310 bbl in April and May. The April observation must remain outside the fit. For b=1 the integral between a and b days of 100/(1+0,01t) is 10000 ln((100+b)/(100+a)). [Arps derivation](arps-general.md) · [Tests](../tests/test_production.py)

The evaluator also compares fit and persistence with the same synthetic
June and July volumes, 650 and 730 bbl. With 310, 620 and 930 bbl in January,
March and May (31 days each), the best nonincreasing least-squares fit is
constant, 20 bbl/d. Persistence extends 30 bbl/d, the mean of the last observed
month. Applying calendar days gives (600, 620) and (900, 930) bbl,
respectively. WAPE, the sum of absolute errors divided by total observed
volume, gives 160/1380 and 450/1380. Replacing the first volume with zero must
give `measured_zero`, for a rejection proportion of 1/2 across the two
histories. These metrics describe only the evaluator's synthetic cases.

## Monthly cohorts

[Alignment](typewell-alignment.md) is applied to complete-month volumes before building the [percentile](typewell-statistics.md) series. The anchor is computed on the supplied observations. For a retrospective evaluation, each well's history is clipped to the cutoff before searching for its peak. The cohort and the criterion for including wells belong to the researcher.

For a volume V in a month of d days and a target month of D days, preserving volume gives V and preserving calendar rate gives V×D/d. This second expression comes from requiring the mean rate to be the same in both months. Active days are not inferred. Gaps and zeros are preserved. Rows are re-dated when [projecting the median](typewell-forecast.md) with the same base month. With rates 8, 10 and 12 bbl/d, moving January–March 2024 to February–April gives medians 290, 310 and 300 bbl when preserving rate. The May forecast is 310 bbl. The monthly median describes the observed group; by itself it does not quantify uncertainty for a future well.

## Reconciliation by completion and month

Let P and I be gross volumes, f the factors and L the losses per pattern. [The allocation rule](pattern-allocation.md) is preserved. By definition, the production residual is P−Σ(Pf) and the injection residual is I−Σ(If), before losses. V×(1−Σf) is evaluated by first summing the factors with `fsum` to avoid a spurious residual from rounding individual products when the sum equals one. The injection balance is reconstructed by summing residual, losses Σ(IfL) and net injection Σ(If(1−L)). A negative residual quantifies overlap. Each result that depends on an unknown factor is undetermined. An unknown loss still leaves the gross share computable.

With P=100, I=200 m³ and two factors of 0,8, the residuals are −60 and −120 m³. With 10 % losses in both patterns, allocated loss totals 32 m³. With factors 0,25 and 0,75, the net is 180 m³. [Reconciliation and calendar tests](../tests/test_workflows.py)

## Synthetic cases and acceptance

| Control | Expectation and conditions |
| --- | --- |
| [Closed balance](pvt-pss-material-balance.md) | From S dp/dt = −J(p−pwf) it follows that every (S/J) ln 2 seconds halves the drawdown. With S=10⁻⁵ m³/Pa and initial drawdown 10 MPa, the cumulative volumes at 0, 1, 2 and 4 half-lives are 0, 50, 75 and 93,75 m³ at reservoir conditions. |
| [Gas](pvt-gas-explicit-z.md) | At fixed amount, pV=ZnRT gives Bg=(Z/Zsc)(T/Tsc)(psc/p). Z is supplied and volumes in cubic feet are compared with absolute pressures and temperatures. |
| [IDW](grid-idw.md) | Values 0 and 9 at distances 1 and 2ᵏ, exponent n/k. The weighted average is 9/(1+2ⁿ). The exact rational detects rounding to integers, halves and quarters via k=2,4,8. |
| [Spatial integration](grid-coverage-integral.md) | A constant thickness of 8 m over 0,75 m² contributes 6 m³ of rock. The other half of the requested area is unknown. |
| [Radial transit](pattern-travel-time.md) | An annulus between 1 and 5 m, thickness 6 m and porosity 0,25 contains 36π m³ of pore volume. Dividing by 12π m³/d gives 3 days under uniform angular flow, single-phase and incompressible. |

The relative tolerance 10⁻¹² with zero absolute floor is a numerical verification decision for these regular binary64 cases. It is a margin larger than rounding from the few operations in the references and allows differences between platforms. It does not represent a general bound for the algorithms. Reference zeros require exact zero. A change of criterion requires re-measurement with the revised protocol.

## Sources and decisions

The flow controls apply standard conservation and calendar arithmetic. The
decline controls use the model of [J. J. Arps, *Analysis of Decline Curves*](https://doi.org/10.2118/945228-G).
Method defined by Wellkit: the synthetic fixtures, expected values, evaluator
protocol and verification tolerances are chosen for this contract.

## Stability and evidence

`patterns.reconcile_monthly` is a stable method defined by Wellkit: residual =
volume x (1 - sum of factors). Hand case: factors 0.6 and 0.4 leave a residual
of 0, and factors 0.8 and 0.8 leave -0.6 of the volume.
