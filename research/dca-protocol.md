# DCA retrospective protocol v1

[Run in English](dca.md) · [Ejecutar en español](dca.es.md) · [Engine](../evaluation/dca.py) · [Regression tests](../tests/test_dca.py)

## Decision and sampling

Can a choice between two fixed Arps families based on recent predictive error beat always using exponential decline? Freeze the cohort, availability dates, operating context, splits, model choices, acceptable regression and failure rule before running. Keep another set of wells or later periods untouched if using the results to tune a policy. A later cutoff may use earlier observed targets once available. It cannot use future volumes. A revised historical extract cannot reconstruct the exact information available at the original date.

For N contiguous calendar months, take n = first, first + step, … while n + H ≤ N. H is the horizon. The outer fit uses months 1…n. Score months n+1…n+H. Ignore an incomplete final horizon. Require first ≥ H+3 for the inner fit. Defaults reproduce the original pilot with 12 initial fitting months plus 6 validation months and a 6-month forecast, advancing 6 months. They are study settings with no claim of optimality.

- `naive` holds the last observed calendar-day rate constant. Divide its monthly total by the number of calendar days, then multiply by each target month's day count.
- `exp` and `hyp` use [integrated exponential](../specs/arps-monthly.md) and [fixed-b hyperbolic](../specs/arps-general-fit.md) least squares on monthly totals. The nominal decline bound is 1/day. Both use the installed [production API](../docs/python-api/production.md). At D=0 the two families reduce to constant rates.
- `select` fits both families on 1…n−H, scores the next H known months, then uses the winner's full-prefix refit. Exact ties go to exponential. Missing inner scores cause abstention. The inner window matches the forecast horizon. One validation block can be sensitive to interventions.

For month j, eⱼ = predicted volume − observed volume. Report `mae_bbl` = Σ|eⱼ|/H and `bias_bbl` = Σeⱼ. The latter is signed cumulative error, not a population bias estimate. Retain both arrays to inspect individual leads. Absolute errors remain defined at zero. Compare within series to avoid weighting large producers by accident. Record the denominator, missing forecasts and paired results separately. Fit errors, invalid forecasts, invalid scores and failed selection remain visible with null metrics. Never score failures as zero. Training prefixes overlap and step < H also overlaps targets. Repeated cutoffs are dependent. This protocol estimates neither reserve distributions nor calibrated prediction intervals.

## Failure diagnostics for DCA-001 through DCA-005

The v1 record format permits optional diagnostic fields. The split, model
choice, failure statuses and scoring rules are unchanged. Compare runs with
matching evaluator fingerprints. Never backfill a cause into an older report.

- A failed fit or segment screen carries `error_code` from the rejected
  operation. Arithmetic exceptions use `numeric_range`. If the operation
  supplies no code, the value is null. Omit exception text.
- For `selection_failed`, `validation_error_codes` maps each failed inner
  policy to its code or null. In DCA-005 each failed validation block carries
  its own map. When validation succeeds but a refit fails, inspect the
  winning model's outer record at that origin.
- A composite policy keeps its own status. In DCA-003, a failed blend lists
  the failed windows in `component_error_codes` alongside `component_statuses`.
  A successful restart or fallback never inherits a failed component's code.

## Synthetic decision

From January 2022 use 30 complete months. With t in calendar days, integrate q = 100 exp(−t/500) or q = 100/(1+t/1000)² bbl/day to get N = 50000(1−exp(−t/500)) or N = 100000t/(1000+t) bbl. Difference endpoints for each month. The second curve uses b=0.5 to give a simple rational integral. Scale its last six volumes by 0.6 in the stress case. This arbitrary discontinuity tests an unseen event. It is not a field estimate. The two hyperbolic histories are identical through month 24 and share the first test block.

Require at least one MAE improvement above 0.01 bbl/month and no regression above that reporting resolution, with complete coverage. The selector fails on the final stress block. A 1e−7 bbl numerical tolerance on the reproduced pilot scores is far below the decision resolution. Tests also check the analytical lost volume and invariance to changes beyond the cutoff. Matching the generating family on noiseless inputs demonstrates arithmetic consistency only.

## Evidence behind the design

- [Arps (1945)](https://doi.org/10.2118/945228-G) supplies historical context. The [equation notes](../specs/arps-general.md) identify the accessible equations and their limits. [aRpsDCA, LGPL-2.1](https://github.com/derrickturk/aRpsDCA/blob/12a938a6cedc0f12836a62e9116f94a0796ba5b0/R/bestfit.R#L306-L444) also fits interval totals. Shared equations limit independence.
- [Hyndman on rolling origins](https://robjhyndman.com/hyndsight/tscv/) and [forecast::tsCV](https://github.com/robjhyndman/forecast/blob/b90de83eec14764af7d6672ab833a86b32370610/R/tscv.R) motivate refitting and retaining errors by lead. Wellkit uses the opposite error sign and an inner selection block.
- [Equinor, MIT](https://github.com/equinor/decline-curve-analysis/blob/8da9b97e34a90c9aa9d81bfda28c066eb510afe9/dca/decline_curve_analysis.py#L36-L90) describes loss and prior tuning. [Workollab, MIT](https://github.com/workollab/auto-dca/blob/0b81fa12ea210c3e51554217cc59ddf379db0612/engine/src/auto.ts#L1-L60) builds on Equinor and ranks curves by expanding-window log-rate RMSE. This pilot keeps the existing volume objective, including zeros. These implementations informed the design. No code was copied.
- [Tadjer et al. (2021), table 1 and figure 5](https://journals.sagepub.com/doi/10.1177/01445987211011784) illustrate a withheld tail on selected histories. Removing zeros or selecting smooth histories changes the target population. [Male (2019)](https://pure.psu.edu/en/publications/assessing-impact-of-uncertainties-in-decline-curve-analysis-throu/) motivates stratifying by age and flow regime. Its shale gas results do not establish oil forecast uncertainty.
