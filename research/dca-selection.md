# DCA-005 · When should the forecast defer to the last rate?

[Español](dca-selection.es.md) · [Setup](dca.md) · [Evaluator](../evaluation/dca_selection.py) · [Controls](../tests/test_dca_selection.py)

Run in the trusted checkout against an installed wheel. Choose fresh names for each run.

```sh
"$work/env/bin/python" -I tools/lab.py dca study05 control --selection --pilot
```

For private data substitute `--input "$HOME/oil.csv"` for `--pilot`. Use the [DCA-001 CSV and equations](dca-protocol.md). Keep inputs, decisions, exclusions and results local. The report in `study05/dca/control.json` fingerprints both evaluator files under `wellkit-dca-selection-v1`. The wheel is unchanged.

## Decision at each cutoff

Keep all four DCA-001 records, including the single-block selector. Add two records with a common decision trace. For horizon H and prefix length n, train through n−2H and predict the next H months. Expand through n−H and repeat. Require at least 12 months before the first block. The defaults use H=6, n=24 initially and step=6. Two blocks are the minimum repeated comparison and the first fit spans a calendar year. These are experimental choices. See [rolling-origin evaluation](https://robjhyndman.com/hyndsight/tscv/).

1. Compare the integrated exponential and hyperbolic (b=0.5) against the last calendar daily rate. Use monthly surface oil MAE in bbl. Require both fits and the same positive-decline winner in both blocks. Its MAE must beat each alternative by more than the DCA-001 resolution of 0.01 bbl/month.
2. Refit through n. Require a valid forecast with positive decline. Otherwise `selective` abstains with null scores and the first blocking reason. Inspect both validation blocks. A failed comparison differs from a tie.
3. Score `fallback` on **all** cutoffs. It uses the selected curve when accepted and the last rate otherwise. A last rate of zero after a shutdown may badly miss a restart. Report coverage and [conditional error](https://arxiv.org/abs/2110.15403) alongside full-policy error. Never score an abstention as zero.

Before fitting, fix the cohort and record the decision locally. Compare fallback minus last-rate MAE per cutoff, then average within wells and equally across complete wells. Require full coverage, some acceptance, a mean improvement above 0.01 and no deterioration above 0.01 per cutoff to advance this pilot. Report exclusions, signed cumulative errors, worst loss and separate paired comparisons against each other control. Training sets overlap. Neither the threshold nor the acceptance frequency measures economic value or calibrated confidence.

## Checks and interpretation

Expect exit 1 with 30 records. Five are unscored, including two planned abstentions. The analytical curves recover their families. A flat history lacks an advantage. A zero in month 24 breaks both refits and the original selector. Cutting future hyperbolic volumes by 40% leaves the decision intact and creates a six-month overprediction of 0.4 × [N(912) − N(730)] bbl using the DCA-001 integral. This tests an unseen intervention.

[Okouma et al., SPE 162910](https://doi.org/10.2118/162910-MS) discuss boundary-dominated flow and pressure assumptions. Monthly totals alone cannot establish those conditions. Do not infer a physical regime, reserves or safe extrapolation from acceptance. Pressure, restrictions, operating time and interventions require independent checks.

Implementation references reviewed without importing code or using them as independent numerical oracles include [Equinor train/test splits](https://github.com/equinor/decline-curve-analysis/blob/8da9b97e34a90c9aa9d81bfda28c066eb510afe9/dca/adca/well.py) (MIT), [aRpsDCA least squares](https://github.com/derrickturk/aRpsDCA/blob/12a938a6cedc0f12836a62e9116f94a0796ba5b0/R/bestfit.R) (LGPL-2.1) and [automatedDCA residual filtering](https://github.com/temex12/automatedDCA/blob/014fa2412b08e0c7ffbbda7eb165e1f4d89af531/src/autodca/analysis.py) (MIT). They share decline-curve concepts. This pilot retains observed spikes and tests future error separately from fit quality.
