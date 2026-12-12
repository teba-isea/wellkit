# DCA-002 · How much history should a forecast use?

[Español](dca-windows.es.md) · [Input and environment](dca.md) · [Evaluator](../evaluation/dca.py)

Use the same wheel and trusted Lab checkout throughout a comparison. After [installing the wheel](dca.md), run the synthetic control before using private data. Each run needs a fresh label.

```sh
"$work/env/bin/python" -I tools/lab.py dca study02 control --windows --pilot
"$work/env/bin/python" -I tools/lab.py dca study02 observed --windows --input "$HOME/oil.csv"
```

Expect 45 control records from three series, three cutoffs and five policies. Inspect `${WELLKIT_LAB_HOME:-$HOME/.wellkit/lab}/study02/dca/control.json`. The report uses `wellkit-dca-windows-v1`. Omit `--windows` to reproduce [DCA-001](dca-protocol.md).

## What changes

Fix the [integrated exponential fit](../specs/arps-monthly.md), its bounds, the target dates and the scoring rule. Change only the history. At each month end n, forecast H complete months. Defaults use H = 6 and n = 18, 24, 30 for 36 consecutive observations. Use at least H + 12 months before the first cutoff and at least H further months to score it.

- `naive` projects the last calendar-day rate. It controls for the value of fitting a decline curve.
- `exp`, `exp12` and `exp6` use all available history, the latest twelve months and the latest six months. These are the original pilot's initial calibration span and forecast horizon. They are experimental choices.
- `select_window` ends each inner fit at n−H, compares MAE over the last H **known** months and refits the winning rule through n. Exact ties favor full history, then twelve, then six months. At n = 18 and H = 6 the first two inner fits are identical, but refitting them at n uses different histories. Any missing inner score blocks selection.

Inspect `fit_start`, `train_months`, `validation_mae_bbl`, `status` and the monthly arrays. A zero inside an exponential fit causes a failure. A measured zero in the target contributes to the error. Retain failures in coverage. Compare [paired errors](dca-protocol.md) on identical targets. Never select a window from its outer scores and report those same scores as independent evidence.

## Reproduction checks

For January 2022 through December 2024 use constant 100 bbl/day, the [smooth exponential control](dca-protocol.md), and a step from 100 to 60 bbl/day in July 2023. All five forecasts made in June 2023 overshoot the step by 40 × 184 = 7,360 bbl. At the next cutoff the six-month window has only post-step data. It should recover 60 bbl/day, while the selector still has a tie on its pre-step fits. The event is synthetic and cannot establish its physical cause.

## Study design and limits

For the balanced 36-month pilot, average each series' three monthly MAEs before comparing policies. Divide each paired difference (candidate minus reference) by that series' first-year mean monthly volume, then take the median across series. Report counts of wins, ties and losses on the unscaled differences at 0.01 bbl/month arithmetic resolution. Exclude zero denominators from the normalized median. Disclose every incomplete pair. Changing the horizon or weights defines another study.

The pilot requires a negative median, more wins than losses, complete coverage and no series regression above that resolution before considering universal replacement. This strict screen has no economic interpretation. State the cohort rule and report invalid histories before fitting. Keep field and well populations separate. Correlated cutoffs do not provide independent replications.

## Sources and implementation choices

- [Pesaran and Timmermann (2007)](https://doi.org/10.1016/j.jeconom.2006.03.010) motivate testing the tradeoff between estimation variance and bias after a break. Their regression results do not prescribe a petroleum window.
- [Nixtla utilsforecast, Apache-2.0](https://github.com/Nixtla/utilsforecast/blob/b169a929ac0bb13f675ed359eb94de996478b69d/utilsforecast/processing.py#L991-L1021) separates training size, horizon and step. We keep the existing Wellkit calendar and volume checks.
- [Equinor AutoDCA](https://equinor.github.io/decline-curve-analysis/dca_report.html) describes exponential recency weights. They change the fitting objective. [Forecast combination across estimation windows](https://pure.eur.nl/ws/files/47040439/DC761D14d01.pdf) motivates a separate forecast-averaging control. Averaging predictions and weighting observations are different operations.
- [Whitson](https://manual.whitson.com/modules/well-performance/decline-curve-analysis/) describes fitting the latest nonzero segment. [ruptures, BSD-2-Clause](https://github.com/deepcharles/ruptures/blob/ee1c8ff8a548d54c641b2bb471562165931f31c7/src/ruptures/detection/window.py#L126-L170) illustrates a two-sided change detector. Even its right-hand window must end before the forecast origin. Neither convention proves that a well changed flow regime. Keep these sensitivities separate from the five policies above.
- The abstracts of [Harris (2013)](https://oaktrust.library.tamu.edu/items/af3818a7-5aa8-46b1-93cc-4ca3cc46f27d) and [Egbe (2022)](https://scholarworks.alaska.edu/uaf_grad_engineering/479/) address early production and available history. Removing startup or changing well age differs from comparing windows at a fixed cutoff. [The Bakken study](https://doi.org/10.1007/s11053-018-9389-0) also illustrates the distinction between producing time and calendar time.
