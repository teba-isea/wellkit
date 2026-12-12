# Backtest monthly oil forecasts

[Español](dca.es.md) · [Protocol and sources](dca-protocol.md)

For a new study, [define what the engineer needs to predict](production-forecasting.md). This pilot scores realized monthly oil. Assessing well potential requires a separate reference under specified operating conditions.

Use a trusted checkout for the evaluator. Run its script with the Python environment containing the wheel under study. From the project root, build a fresh installation and reproduce the synthetic pilot.

```sh
work=$(mktemp -d)
uv venv --python 3.11 "$work/env"
uv build --wheel --out-dir "$work/dist"
uv pip install --python "$work/env/bin/python" "$work"/dist/*.whl
"$work/env/bin/python" -I tools/lab.py dca study01 control --pilot
```

Expect 3 series, 24 records and 0 failed forecasts. In the last record the selector chooses the hyperbolic model. Its mean absolute error (MAE) rises to about 366.81 bbl per month after a sudden drop, versus 272.64 for the exponential. A successful run can reject a hypothesis.

For delayed or revised reports and missing months, use the
[dated comparison](dca-comparison.md). It retains every requested issuance
and separates unscored forecasts from failed fits.

## Use your own observations with the default protocol

Provide a UTF-8 CSV with the exact header `well,month,volume_bbl`. Each row contains a stable pseudonym, a month start such as `2022-01-01` and a complete surface oil total in barrels. Convert rates to actual measured totals upstream. A recorded zero remains zero. Missing months, duplicates, negative or nonfinite values and short series invalidate the entire input. Quality, reporting lags and complete coverage require upstream verification. Keep well and field studies separate.

```sh
"$work/env/bin/python" -I tools/lab.py dca study01 observed --input "$HOME/oil.csv" --first 18 --horizon 6 --step 6
```

The default requires at least 24 consecutive months per series. Choose new run labels for repeats. Exit 0 means all forecasts were scored, 1 means a saved report includes failures and 2 indicates a usage or input error. Unexpected software errors produce a traceback.

## Read the local report

Open `${WELLKIT_LAB_HOME:-$HOME/.wellkit/lab}/study01/dca/control.json`. Each record identifies a series, cutoff, policy and fitted model. The first array element covers the month after the cutoff. Compare policies on the same series and cutoff. Check failures and the fit diagnostic before ranking. Positive `bias_bbl` means overprediction across the horizon.

For `fit_failed`, check `error_code` before changing a window or model.
For example, `measured_zero` records an observed zero in the selected history.
Its cause requires independent evidence. A failed inner comparison reports
`validation_error_codes` by policy, inside the relevant validation block for
DCA-005. DCA-003 uses `component_error_codes` for the failed windows of a blend.
The selector's `reason` explains its decision. A successful fallback
retains its own model and score. [Monthly rejection codes](../docs/python-api/decline.md#monthly-rejection-codes)

Older reports may omit these fields. A missing or null code leaves the cause
unknown. Keep the failed record and its null scores in the coverage count.

Reports contain identifiers and measurements. The general Lab export command cannot publish DCA records. Keep raw inputs, study design, data rights, source vintage, wheel digest and environment lock locally. Reproduce a selected result with an approved protocol before sharing sanitized evidence. Changing the input, evaluator or split requires a new baseline.

[Compare fitting windows at the same cutoff (DCA-002)](dca-windows.md)

[Study interruptions, segmentation and recency (DCA-003)](dca-operations.md)

[Evaluate operating time and calendar oil (DCA-004)](dca-uptime.md)

[Evaluate selection and abstention (DCA-005)](dca-selection.md)

[Compare sealed and infinite radial depletion (DCA-007)](dca-boundary.md)

[Separate pressure steps from boundary effects (DCA-008)](dca-superposition.md)
