# DCA-003 · Interruptions and recent production

[Español](dca-operations.es.md) · [Environment and CSV](dca.md) · [Engine](../evaluation/dca_operations.py) · [Controls](../tests/test_dca_operations.py)

Use a trusted evaluator checkout and the installed wheel's Python. After [setting up the environment](dca.md), run from the project root with fresh study and run names.

```sh
"$work/env/bin/python" -I tools/lab.py dca study03 control --operations --pilot --first 24 --horizon 6 --step 6
```

For private data replace `--pilot` with `--input "$HOME/oil.csv"`. The CSV requires consecutive complete monthly surface oil volumes in bbl. A true zero remains an observation even when the fit cannot use it. Gaps invalidate the input. Keep raw reports in the local lab. The command saves `study03/dca/control.json` and prints counts. Protocol `wellkit-dca-operations-v1` fingerprints the three evaluator modules. The initial fit needs at least twelve months and a full target horizon.

## Synthetic decision checks

With `--pilot --first 24 --horizon 6 --step 6`, expect **exit 1**, 48 records and six failed forecasts. The four 36-month series start in January 2022. Constant production at 100 bbl/day and the [integrated exponential](dca-protocol.md) are negative controls for artificial breaks. A [step](dca-windows.md) to 60 bbl/day in July 2023 should be detected by December 2023. In the fourth series May and June 2023 are zero, then production resumes at 100 bbl/day. At both cutoffs the full fit, weighted fit and blend lack a valid fit. The restart projects 2,900 bbl in February 2024. A missing forecast is recorded with null scores. Inspect the statuses even on a completed run.

## A · What can be inferred from the prefix?

- `naive` preserves the last calendar-day rate. `exp` fits all known [calendar volumes](../specs/arps-monthly.md).
- `restart` records contiguous zero runs and the first subsequent positive observation in `interruptions`. Fit the final positive suffix only if it contains at least three months. A null return date means production has not yet been observed again. This rule follows the last-nonzero-segment idea in [Whitson](https://manual.whitson.com/modules/well-performance/decline-curve-analysis/).
- `segment` screens that same suffix for at most one statistical break. Each piece must span at least six months, one pilot horizon and twice the fit minimum. For n ≥ 12, minimize the sum S₂ of the two integrated exponential residual sums of squares over all admissible dates. Let S₁ be the unsplit loss and F = 10⁻²⁰ ΣVᵢ², all in bbl². Keep one fit if S₁ ≤ F. Otherwise split when n ln(S₁ / max(S₂,F)) > 3 ln(n), using the earliest minimizing date on a tie. Forecast from the latter fit. `break_month` labels its first month. A failed screen abstains.

The pilot penalty counts an extra rate, decline and split date under a shared Gaussian residual variance approximation. The floor suppresses numerical residuals at relative L2 scale 10⁻¹⁰. This BIC-style heuristic gives no calibrated false-alarm rate. Breakpoint penalties depend on the model. See [segmented regression model selection](https://pmc.ncbi.nlm.nih.gov/articles/PMC4742379/). Calendar totals alone cannot identify a physical flow regime. Check operating hours, missing daily records and intervention logs separately. Compare the distinction between calendar and active time in the [Bakken study](https://doi.org/10.1007/s11053-018-9389-0). No operational metadata enter the forecasts.

## B · Weight observations or combine forecasts?

- `weighted` uses the [experimental fit](../evaluation/dca_weighted.py). For observation i through latest month m, wᵢ = 2^((i−m)/12). A year-old observation has half the weight. Twelve months is a fixed sensitivity aligned with the previous annual window. With unit-rate integral Aᵢ(D), profile q₀ = ΣwᵢAᵢVᵢ / ΣwᵢAᵢ² and minimize Σwᵢ(q₀Aᵢ−Vᵢ)² over nominal D in [0,1] per day. The bounded grid and golden-section refinement do not guarantee uniqueness. The [independent test](../tests/test_dca_weighted.py) solves the normal equations on a noisy fixture. The [Equinor report](https://equinor.github.io/decline-curve-analysis/dca_report.html) motivates the half-life, while this loss uses integrated volume in bbl.
- `blend` averages predictions from the full, twelve-month and six-month exponential fits for each target month before scoring. All three must succeed. This tests the [combination of estimation windows](https://pure.eur.nl/ws/files/47040439/DC761D14d01.pdf) on the [previous pilot's windows](dca-windows.md).

Use the same target months across policies. Report coverage before paired errors. For the 36-month study, average each series' two six-month MAEs. Divide candidate minus baseline by the first twelve months' mean volume when positive, then report the median across series. Count wins using unscaled differences at 0.01 bbl/month resolution. Compare restart availability against full history, segmentation against restart, and the blend and weighting against full history. Keep the last-rate reference. Score recovered origins separately. Record every exclusion and the worst regression. No claim of universal replacement without complete coverage, a negative median, more wins than losses and no series regression above that resolution. Keep field aggregates and wells separate.
