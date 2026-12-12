# Compare monthly forecasts using only data available at issuance

[Español](dca-comparison.es.md) · [Setup](dca.md) · [Evaluator](../evaluation/dca_comparison.py) · [Controls](../tests/test_dca_comparison.py)

**Question.** At a given decision date, how much does matching the last monthly oil total change the error relative to the original exponential fit and persistence? Freeze the wells, issuance dates, lag, horizon and source versions before inspecting the errors. Lab records all three forecasts. It makes no policy choice.

## Run the synthetic check

Use the [installed wheel](dca.md) with `production.compare_monthly` and run from the trusted checkout. Choose a fresh run name on repetition.

```sh
"$work/env/bin/python" -I tools/lab.py dca dated control --pilot \
  --compare-at 2023-12-31 --compare-at 2024-06-30 --lag-months 2 --horizon 6
```

Expect **4 series, 24 records, 0 failed and 3 unscored**. The command saves the report and exits 1 because of deliberate missing data. In the `incomplete` series the second horizon has only September's 3,000 bbl. In `step`, the rate remains 60 bbl/d after an earlier drop. Persistence reproduces both test horizons. This synthetic construction does not establish predictive skill in the field.

## Set the information boundary

Repeat `--compare-at` for distinct month ends. Each is an `issued_on` decision at the end of that day. Supply a nonnegative integer `--lag-months`, including zero for no imposed delay. `as_of` in this report is the last **eligible production month end**, computed by stepping back that many calendar months. The last available measurement can be older. The library receives only eligible observations and projects from the issuance date. `--first`, `--step` and other DCA modes are incompatible with this schedule.

For issuance on 2024-06-30 with two months of lag, the history stops in April. May and June elapse without observations. July through December are the six targets, steps 3–8 after April. Missing dates never move the schedule. Every supplied series gets all requested origins, including those without training data or follow-up. The default horizon is six months.

Substitute `--input "$HOME/oil.csv"` for `--pilot`. Use UTF-8 with a stable pseudonym and one of these exact headers.

- `well,month,volume_bbl` is a single snapshot. One row per well and month. The imposed lag simulates availability. Later revisions in the file can still bias this reconstruction.
- `well,month,volume_bbl,available_on` records dated versions. Supply the actual availability date for every version, on or after that production month's end. For each eligible month the latest version available by issuance wins, including one published on that date. Duplicate publication dates for the same well and month are ambiguous and rejected. Scoring uses the latest version of each target in the frozen input, even if it was published later.

Use ISO dates, with the first of the month for `month`. Enter finite, nonnegative, complete calendar-month surface oil totals in bbl. Omit an unknown month or leave the volume empty. A later blank withdraws the earlier value. A reported zero is a measurement. Verify the supply of historical versions upstream. The program cannot authenticate publication dates.

```csv
well,month,volume_bbl,available_on
A,2024-01-01,310,2024-02-20
A,2024-02-01,290,2024-03-05
A,2024-03-01,310,2024-04-30
A,2024-03-01,620,2024-05-01
A,2024-05-01,275,2024-06-10
A,2024-06-01,310,2024-07-01
```

Save this synthetic CSV as `$work/oil.csv` and run the April decision.

```sh
"$work/env/bin/python" -I tools/lab.py dca dated april --input "$work/oil.csv" \
  --compare-at 2024-04-30 --lag-months 1 --horizon 2
```

With `--compare-at 2024-04-30 --lag-months 1 --horizon 2` the fit sees March's 310 bbl. The correction to 620 bbl arrives the next day. All three forecasts give 310 and 300 bbl for May and June. The observed totals give a mean absolute error (MAE) of 22.5 bbl/month and a cumulative overprediction of 25 bbl.

## Read the report

Open `${WELLKIT_LAB_HOME:-$HOME/.wellkit/lab}/dated/dca/control.json`. The protocol `wellkit-dca-comparison-v1` records the split, Python version and fingerprints for the installation, both evaluator files and any CSV. Keep identifiers, dates, measurements and raw records local.

- `exp` fits all eligible totals with [exponential Arps](../specs/arps-monthly.md), D between 0 and 1/day. `rescaled` matches its last observed monthly integral. `naive` holds that month's average calendar-day rate constant. Check [equations and limits](../specs/monthly-comparison.md). `last_available_on` dates the version of `last_observed_month` when supplied. The rescaled fit records the in-sample residual, observed minus fitted.
- A measured zero in the history rejects the fit. Persistence can still use a last total of zero. If only normalization fails, Lab tries the original forecast separately. `fit_failed` retains the rejection code and null predictions. `invalid_score` records an arithmetic failure. Report failures and coverage before comparing errors.
- For H observed targets and errors eⱼ = predicted − observed, `mae_bbl` = Σ|eⱼ|/H and `bias_bbl` = Σeⱼ in bbl. An issued forecast with any unknown target keeps all H predictions, marks the missing observations `null`, sets both scores to `null` and counts as `incomplete_target` in `unscored`.
- `mae_delta_vs_naive_bbl` compares each curve with persistence. For the rescaled curve, `mae_delta_vs_exp_bbl` isolates the change from adjusting its level. Each field is null when the pair is unavailable or inapplicable.

### How much could the missing months change the result?

For predictions p and reference n, each pair gives lower and upper bounds on MAE(p) − MAE(n) in bbl/month. For a known total y use |p − y| − |n − y| at both ends. For an unknown total the reverse triangle inequality bounds the difference by ±|p − n|. Nonnegative y = 0 and y ≥ max(p,n) attain the two endpoints. Allow each missing month to take any nonnegative total independently. Sum each endpoint over calendar months and divide by H. These bounds concern missing outcomes, with no probability attached.

For complete targets the endpoints coincide. A negative upper bound favors the curve at that origin. Treat rounding-scale differences as inconclusive. The [test with an unknown March](../tests/test_dca_comparison.py) shows why the direct comparison matters. Each curve could beat or lose to persistence. Yet rescaling increases the error by more than 1 bbl/month for every possible March total.

Exit 0 means all scores are available. Exit 1 signals a saved report with failures or missing scores. Exit 2 signals a usage, input or storage error. Compare the same series and issuance dates and disclose the denominator. Overlapping horizons and repeated wells create dependence.

## Basis

Hyndman and Athanasopoulos, *Forecasting: Principles and Practice*, 3rd ed., [section 5.8](https://otexts.com/fpptr/accuracy.html) and [section 5.10](https://otexts.com/fpptr/tscv.html), cover errors and rolling origins. [Hewamalage et al.](https://link.springer.com/article/10.1007/s10618-022-00894-5) discuss information leakage. [ALFRED real-time periods](https://fred.stlouisfed.org/docs/api/fred/realtime_period.html) motivate separating the observation period from when a version was known. Wellkit specifies the calendar gap, final-snapshot scoring, error sign and handling of missing outcomes.
