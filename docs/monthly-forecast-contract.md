# Monthly oil forecast contract for Python clients

[Español](monthly-forecast-contract.es.md) · **Draft for review**

A client can ask for monthly oil volumes using either measured history or a supplied curve. This proposal specifies three Python calls and their results. Only the linked kernels exist today. All identifiers, dates and measurements in the examples are synthetic. Numerical rows are rounded here for reading.

## Who supplies the evidence

The application adapter selects one well and stream, resolves source identities, permissions, revisions and conversions, and pins an immutable snapshot. It passes typed records, a source reference and the date through which inputs were known. The library validates declarations, fits or evaluates the requested family, and returns inputs used, diagnostics and rows. A source reference is opaque to the library. The adapter owns the audit proving what was available at the close, including publication time and timezone. A day label in these examples means end of day in that declared source calendar.

**Volume basis.** In this synthetic example a complete 31-day reporting month contains 2,000 bbl of oil and 20 operating days. The operating-day average is 100 bbl/d. Pass the reported 2,000 bbl to the monthly fit. A calendar average, if explicitly requested, is 2,000/31 bbl/d. Reject an average-rate-only input to this fit. Multiplying 100 by 31 would fabricate 3,100 bbl. A complete report can contain downtime. Missing, measured zero and partial report are separate states. Require the same declared oil volume basis across inputs and outputs.

## Requests and responses

The proposed module is `wellkit.decline.monthly`. It defines the monthly calls and their immutable input records. The SEPD curve uses an existing Wellkit type. Shared context identifies the stream and unit. Dates are `datetime.date` (here aliased as `d`). Months start on day one. Fit windows include start and exclude stop. Forecast labels are calendar month ends. Row zero carries zero future volume and the rate at the start of the following day. Subsequent rows integrate real calendar days, including leap days. Cumulative volume starts at the forecast close. Relative month offsets require an explicit calendar origin before reaching this interface.

### 1 Fit a reusable model from measured volume

```python
from datetime import date as d

oil = OilSeries(well_id="well-a", volume_unit="bbl", volume_basis="stock_tank_oil")
close = d(2024, 5, 31)
fitted = fit_monthly_oil(
    series=oil, source=Snapshot("history-v1", known_at=close),
    observations=(
        MonthVolume(d(2024, 2, 1), 2677.6419958899164, complete=True),
        MonthVolume(d(2024, 4, 1), 653.2356053642561, complete=True),
        MonthVolume(d(2024, 5, 1), 326.08803467783173, complete=True),
    ),
    options=ExponentialArpsFit(max_decline_per_day=0.1),
    choices_known_at=close,
    fit_start=d(2024, 2, 1), fit_stop=d(2024, 6, 1), as_of=close,
)
```

This option fixes b=0 and the time anchor at fit_start. It estimates q0>0 and D in [0, max_decline_per_day] by unweighted squared monthly volume error. The upper-bound or unidentifiable fit can fail. The bound 0.1/day is an explicit example choice. This option cannot pin arbitrary q0 or D. At least three complete positive months are required in-window. Reject duplicate months, partials, negatives and nonfinite values. Preserve missing months as gaps and fail on an in-window measured zero. Select only observations in the fit window, and require its last day ≤ as_of.

For temporal validation also echo `choices_known_at`, when the family, controls and window were fixed. The effective knowledge date of the fit is the later of this date and the snapshot knowledge date. Replay can run later; the adapter substantiates what was available at the close.

**Fit response.** Return an immutable fit result containing the fitted model, diagnostics and evidence. Record the series, data cutoff (as_of), snapshot, resolved window and options. Record family, operation, installed distribution version, contract revision and build reference when supplied by the host. Keep parameters at full precision, their units, fixed/free status and anchor. Here q0≈128 bbl/d and D≈0.0239016269158602/day. Months used are February, April and May, with March absent. SSE≈0 bbl², lower boundary false, upper bound 0.1/day. Preserve the kernel identification diagnostic (bounded numerical profile without a confidence interval or uniqueness guarantee).

### 2 Project the fitted Arps model and a supplied SEPD curve

```python
from wellkit.decline import SEPD

a = project_monthly_oil(series=oil, model=fitted, as_of=close, months=2)
s = project_monthly_oil(
    series=oil, source=ParameterSet("scenario-v1", known_at=d(2024, 5, 15)),
    model=SEPD(anchor=d(2024, 2, 1), q0_bbl_day=100, tau_days=29, n=0.5),
    as_of=close, months=2,
)
```

**Projection response.** Both projections return series, projection close, horizon, model version trace and monthly rows. For Arps, pass the entire fit result. A client that persists it must reload its full-precision model and bound evidence together, including the original snapshot, fit cutoff, choice dates, effective knowledge date and diagnostics. Projection inherits this evidence and rejects a conflicting series or replacement source. Changing months reuses the same fit. For SEPD the client supplies the curve and its parameter source, including the knowledge date. Echo all four model fields. The anchor defines curve age. Each projection records its family and operation=project. Their rows follow.

| family | month_end | volume_bbl | cumulative_bbl | rate_bbl_day |
| --- | --- | ---: | ---: | ---: |
| Arps | 2024-05-31 | 0 | 0 | 7.098854 |
| Arps | 2024-06-30 | 152.008832 | 152.008832 | 3.465596 |
| Arps | 2024-07-31 | 75.881138 | 227.889971 | 1.651913 |
| SEPD | 2024-05-31 | 0 | 0 | 12.968476 |
| SEPD | 2024-06-30 | 345.257115 | 345.257115 | 10.209388 |
| SEPD | 2024-07-31 | 283.151831 | 628.408946 | 8.166195 |

### 3 Compare projections on the same months

```python
diff = compare_monthly_oil(left=a, right=s, mode=ScenarioDifference())
score = compare_monthly_oil(
    left=a, right=s,
    mode=HeldOutVolumes(
        series=oil, source=Snapshot("actuals-v2", known_at=d(2024, 8, 15)),
        observations=(MonthVolume(d(2024, 6, 1), 150, complete=True),),
        missing="report_coverage",
    ),
)
```

Require identical series, unit, volume basis, as_of and ordered forecast months. Exclude row zero. Return trace references to both inputs and the metric definition. ScenarioDifference returns monthly right-minus-left bbl: June +193.248283, July +207.270693. It needs no observations and has no accuracy score. Later parameter sets are permissible for a retrospective scenario and must be labelled as such.

For a fitted model, HeldOutVolumes rejects missing fit evidence or a projection close earlier than either the original fit cutoff or its effective knowledge date. Reloading the fit or changing the horizon preserves both dates. HeldOutVolumes requires both forecasts and parameter choices to use only evidence available by as_of. The application reconstructs that vintage, pins its input revisions, then separately pins the revision of actuals used for evaluation. Actuals must concern subsequent complete months and be available by their scoring snapshot. Return June observed=150 bbl, signed errors (forecast−observed) +2.008832 and +195.257115 bbl; July observed=None and both errors=None. Each MAE is the absolute June error. Each signed sum equals its June error and describes the covered months only. Coverage=1/2 with July listed missing. Zero counts as measured. For zero covered months return undefined metrics and counts. Also allow missing="raise". Never silently align different windows or impute missing actuals.

## Family capabilities and controls today

| Family and evidence | Verified operation and input | Controls and limits |
| --- | --- | --- |
| [Monthly Arps](../specs/arps-monthly.md) | Fit full-month bbl, evaluate rate and integral, project calendar months. | Exponential fixes b=0. [Fixed b](../specs/arps-general-fit.md) supports 0<b≤1. [Free b](../specs/arps-free-b.md) has its own b/D bounds and identification checks. The proposed first fit option exposes exponential only. |
| [Instantaneous Arps](../specs/decline-rate-time-refinement.md) | Fit time/rate pairs and evaluate rates. Common time unit, D per time, observed and reference rates in the same unit. | Explicit anchor, q0/D/b bounds, missing policy and refinement budget. [Fixed b](../specs/decline-classic-rate-time.md) uses its own loss. No adapter from operating-day averages. |
| [SEPD](../specs/sepd.md) | Evaluate rate, integrate bbl and project calendar months with anchor, q0 in bbl/d, tau in days and dimensionless n. | q0,tau>0, 0<n≤1. Integration has domain and convergence limits. History fitting is absent. |
| [Duong](../specs/duong.md) | Evaluate rate, integrate bbl and project from supplied origin, later anchor, anchor rate in bbl/d and daily-convention a,m. | a>0, m>1, additive rate zero. No history fit or inferred origin. |
| [PLE](../specs/ple.md) | Evaluate rate, integrate bbl and project from anchor, q0 in bbl/d, C in day⁻ⁿ, D∞ in day⁻¹ and n. | C,D∞≥0, q0>0, 0<n≤1. Distinct coefficients and integral limits. No history fit. |

## Configuration and failure contract

The caller chooses the operation and typed options. A host can prefill a named, versioned study preset. Explicit fields override preset fields before the call. The library validates the fully resolved combination and echoes it; missing engineering settings fail. A fixed family convention (exponential b=0) cannot be overridden by a preset. Display precision and translated labels belong to the host. Preserve full numerical precision and the original data basis. The library never selects a family, converts average rates to instantaneous rates or reconstructs revisions.

Proposed failures carry code, field path, offending period when applicable, and the kernel cause. Examples: `wrong_quantity / observations[0].volume_bbl`, `measured_zero / observations[2].volume_bbl`, `insufficient_months / fit_start`, `invalid_bound / options.max_decline_per_day`, `invalid_shape / model.n`, `cutoff_overlap / fit_stop`, `future_evidence / right.source.known_at` (held-out only), `basis_mismatch / right.series.volume_basis`. Distinguish inadmissible inputs from numerical failure; a failed integration or unidentified fit returns no partial forecast. Never fall back to another family.

Use the family table to review supported operations. Defer a runtime catalogue until a client needs version negotiation. Then expose only tested (family, operation, observable, units) combinations. The client controls UI wording and visibility. Other domains can adopt typed requests with domain-specific results: a grid difference retains coordinates and CRS; fluid properties retain pressure, temperature and volume basis. No shared computation object is needed. Public names can evolve independently of the v0.1.0 import layout. Preserve historical inputs, units, expected numerical outcomes and rejection semantics with regression fixtures; document explicit migration for any changed data meaning.

## Acceptance evidence for implementation

1. Install a wheel without dependencies in a clean environment. From outside the checkout, run the linked kernels and the proposed calls with Python -I. Compare every row, fit parameters and diagnostics before rounding (ordinary fixture row tolerances: 2e-12 relative, 1e-10 absolute). Include leap February, zero horizon and month-end boundary tests. Record distribution/build version, wheel digest and test results.

2. Append June volume to the same synthetic input and repeat the May fit. Selected months, parameters and SSE must match. Reload the May fit and project one month, then two: June must match in both, including the evidence reference. Scoring an April-close projection with the May fit must fail even after reloading. Reject an explicit window extending beyond the reference close. In the adapter backtest, a later correction to May must not replace the original snapshot. A June-known parameter set can be compared as a retrospective scenario but must fail held-out scoring at May close.

3. Replay the synthetic 31-day example and verify the exact period total alongside operating duration and rate semantics. Test a missing month, measured zero, partial report, duplicate month, different series/bases, no covered months and a zero observed month in the score. Both language examples must produce identical numerical outputs.
