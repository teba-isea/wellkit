# DCA-004 · Does operating time improve monthly oil forecasts?

[Español](dca-uptime.es.md) · [Environment](dca.md) · [Evaluator](../evaluation/dca_uptime.py) · [Independent controls](../tests/test_dca_uptime.py)

Run from the trusted checkout against the installed wheel. Use fresh local run names.

```sh
"$work/env/bin/python" -I tools/lab.py dca study04 control --uptime --pilot --first 24 --step 6 --horizon 6
```

Expect exit 1 with 32 records saved under `study04/dca/control.json`. Unknown hours prevent both paired fits twice. The interruption prevents two full-history exponential fits. Check all six failures. For private data replace `--pilot` with `--input "$HOME/oil.csv"`. Use exactly this header.

```csv
well,month,volume_bbl,on_stream_hours
A,2022-01-01,1550,372
A,2022-02-01,1400,
A,2022-03-01,0,0
```

Supply consecutive complete calendar months of surface oil (at least 30 rows per well for this command). Blank hours are unknown. Zero hours require zero oil. Reject durations outside [0, 24 × calendar days]. Audit missing days and clock changes before aggregation. Keep measured hours and producing-day proxies in separate studies. Store source vintage, rights, selection, exclusions and reports locally. Protocol `wellkit-dca-uptime-v1` fingerprints both evaluator modules.

## What the comparison identifies

At each cutoff predict the next six observed monthly volumes. Use only information available at cutoff. Advance six months and expand the training set. Compare the last calendar daily rate (`naive`) and the [integrated exponential](dca-protocol.md) over all months (`exp`) with two fits on exactly the same dates.

* Keep at least three months with measured positive hours. Preserve elapsed calendar time across gaps. A zero oil volume while online still invalidates this fit. Fit observed monthly volumes for `matched`.
* For `uptime`, let uᵢ = hᵢ/(24 dᵢ), with hours hᵢ and calendar days dᵢ. Fit the same exponential to Vᵢ/uᵢ using unweighted squared volume errors. Store integrated future volumes Fⱼ as `full_uptime_bbl`. Score only Fⱼ × Σhᵢ/Σ(24 dᵢ), summing over known months in the last twelve calendar months, including measured stops. Abstain below six known months. This annual window and half-window minimum are fixed experimental choices without calibrated optimality.

At 100 bbl per flowing day and half availability, February 2024 gives 2,900 bbl at full operation and 1,450 bbl expected. If availability doubles right after December 2023, forecasts at that cutoff must stay unchanged. The six-month signed error becomes −9,100 bbl.

[Equinor AutoDCA](https://equinor.github.io/decline-curve-analysis/dca_report.html) distinguishes calendar and producing clocks. Here decline continues on calendar time. [Harmony](https://www.ihsenergy.ca/support/documentation_ca/Harmony_Enterprise/2023_3/content/html_files/ref_materials/general_concepts/uptime%20factor.htm) describes applying availability to forecasts. Neither validates this estimator. See also the [Volve zero-hour check](https://github.com/Nhiento/volve-production-analytics/blob/ba9d11ea9ae57598b913d98f6dcf1473c194ffce/dbt/tests/assert_no_volume_with_zero_hours.sql). Normalization assumes representative operating periods within each month. Brief exposure amplifies noise. Missingness may be selective. Full operation is a scenario without a causal interpretation.

## Decision before fitting

Pair by well and cutoff. Report coverage, failures, signed total error and the difference in monthly MAE (uptime minus matched, then separately against exp and naive). Count ties within ±0.01 bbl/month, show the worst loss, average within wells and separately across complete wells with equal weight. Report incomplete wells separately. Repeated cutoffs share histories. The conservative pilot requires complete pairs, lower mean error per well and no cutoff worse by more than 0.01 against all three references for universal replacement. This tolerance has no economic interpretation.
