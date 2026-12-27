# Monthly forecast with well activity

## Status and scope

**Experimental** (see [API stability](../docs/stability.md#experimental)): it ties with the default on public data and its constants are choices of Wellkit.

`production.forecast_monthly_with_activity` mixes the `blended_decline` forecast with the recent producing rate times the expected share of producing months. `production.tune_activity_weight` learns the mix for one horizon from past forecasts, and `production.back_forecast_activity` builds those past forecasts from histories. Surface oil of one well or lease, in bbl per calendar month.

`forecast_monthly_with_fallback` does not change and stays the recommended forecast. On public data the two tie (see Evidence). Wellkit defines the method: it is its own derivation, and no source states its constants.

## Inputs

- `history`: `decline.MonthlyVolume` rows. A volume is finite and nonnegative. Zero is a month without production. A month without a row is unknown.
- `as_of`: a month end. `months`: a nonnegative integer.
- `weight`: a number in [0, 1], 0.25 by default.
- `past`: `PastActivityForecast(well, curve_bbl, path_bbl, observed_bbl, issued, last_target_month, last_rate_bbl=None, three_month_bbl=None)`; `last_rate_bbl`, the daily rate of the month of `issued` times the days of the target months, is used by the [forecast range](forecast-range.md) and not by the weight. The volumes are totals in bbl over every month after `issued` (a month end) up to `last_target_month` (the first day of a month). The horizon is the number of those months.
- `histories`: a mapping from a non-empty well name to its `history`.

## Equations

Volumes are in bbl per calendar month, `d` is the number of days of a month, `r = V / d` is in bbl per calendar day and `j = 1..H` counts months after `as_of`.

1. Curve `C_j`: `forecast_monthly_with_fallback(method="blended_decline")`, unchanged.
2. Level while producing `L`: mean of `r` over the last three producing months. Months at zero are skipped.
3. Chain of producing (1) and not producing (0) months, over the last 60 months and no earlier than the first production. With `n` counting consecutive month pairs:
   - `p = (stops + 48 × 0.03) / (n from producing + 48)`
   - `m = (restarts + 3 × 0.15) / (n from stopped + 3)`
4. Share of producing months, `s = m / (p + m)` and `S_j = s + (S_0 − s)(1 − p − m)^j`, with `S_0 = 1` if the month of `as_of` produced and 0 otherwise. `S_j` lies in [0, 1] and tends to `s`.
5. Activity path `P_j = L S_j d_j`.
6. Age `a`: months from the last producing month to the month of `as_of`. Applied weight `w_a = w max(0, 1 − p − m)^a`, and `w_a = 0` if `a ≥ 60`. `1 − p − m` is the factor by which the chain forgets a known state each month, so `w_a = w` for a well that produced in the month of `as_of`.
7. Forecast `F_j = (1 − w_a) C_j + w_a P_j`.

## Weight from past forecasts

For records of one horizon, all of whose target months have ended by `as_of`:

- `w*` is the value in 0, 0.05, …, 1 with the least `Σ |(1 − w) C + w P − V|`; the smallest one wins a tie.
- `w = (n w* + 10 × 0.25) / (n + 10)`, where `n` counts distinct wells.
- Without records `w = 0.25`.

Tune each horizon by itself and use each weight for forecasts of that many months. The evidence below learned the weight of one well from other wells; filter the records by `well` to do the same.

`back_forecast_activity` takes cutoffs every `step_months` months (3 by default, a whole number of 1 or more, else `invalid_horizon`), going back from `months` before `as_of`. It uses a cutoff whose month produced, with at least 12 producing months up to it, with every target month reported, and with a history that the forecast accepts. `dropped` counts the cutoffs that meet the first two conditions and fail one of the others (`missing_month` and `insufficient_data`; any other refusal is raised). Dropping them favours wells that kept producing: report a shut-in month as zero. A well without a row up to `as_of` adds nothing. Each forecast receives only the months up to its cutoff, and no month after `as_of` is read. The histories must hold the values that were known then: a later revision or allocation is leakage that the function cannot see.

## Several horizons and scores

`back_forecast_horizons` gives the records of `back_forecast_activity` for each horizon; a cutoff used by several has its curve computed once, for the longest, and the shorter ones read its first months. Each record also holds two rivals over the same target months: the daily rate of the cutoff month held (`last_rate_bbl`) and the mean daily rate of the last three calendar months held (`three_month_bbl`, None if one is not reported).

`score_back_forecast` takes the records of one horizon. The weight of a well's forecasts is that of `tune_activity_weight` on all other wells; it needs two wells. For the curve, the weighted forecast, the default weight and both rivals, over the same cases: the median of |f − o|/o over cases with o > 0, the total error Σ|f − o|/Σo and the bias Σf/Σo − 1. No interval is given.

## Assumptions and limits

- The activity path keeps the last producing level, however old. The applied weight, not the path, fades. A well stopped for a few years still gets a small volume above the curve: 48 months producing 3000 bbl and then 48 at zero leave under 100 bbl above the curve in 12 months. `back_forecast_activity` scores only producing cutoffs, so no tuned weight was checked on stopped wells, and the fading was not fitted or scored.
- A stop does not depend on the rate of the well, and the chance of a stop is constant. A restarted well returns to its last producing level.
- Stops shared by many wells (a field shutdown, a power or export failure) break both assumptions. No method that reads the history of one well foresees them, and one well cannot show that they are shared. Records of many wells with the same stops are not independent cases.
- `P_j` is an expected value. The median month of a well that keeps producing is higher.
- The curve leg declines the recent rate. For a well that does not decline, the result can be low.
- No range of error is given. For a planned stop use `forecast_monthly_with_availability`.

## Evidence

Public data only. The constants 0.25, 0.03, 48, 0.15 and 3 were chosen on half of a set of Texas leases and Brazilian wells. On the other half, total absolute error in percent of observed oil, leaving out wells stopped at the cutoff:

| Data, horizon | `blended_decline` | weight 0.25 |
| --- | ---: | ---: |
| Brazil, 6 months | 17.9 | 17.8 |
| Brazil, 12 months | 17.0 | 16.5 |
| Texas, 6 months | 24.2 | 24.3 |
| Texas, 12 months | 33.8 | 34.1 |

On 2,073 Texas leases at 12 months, stopped leases included and with the weight not yet fading for them, the change in total error was +0.44 points with a 95 % interval of [−0.42, +1.40] resampling operators; for leases under 1 bbl/d it was worse, +2.8 [+0.6, +8.7]. This sample had been used by earlier studies, so it is development evidence, not proof. A weight learned on Brazilian wells at 6 months made no difference, 0.0 [−1.1, +1.3] points against `blended_decline`.

This is a tie with the default. Compare both on your own wells before you use this forecast.

## Outputs

`ActivityForecast` holds `as_of`, `forecast`, `curve`, `activity_path` (all `ScenarioVolume`), `producing_share`, `active_rate_bbl_day`, `stop_probability`, `restart_probability`, `weight`, `applied_weight`, `diagnostics`, `volume_unit`, `volume_basis` and `last_rate_bbl_day` (the daily rate of the month of `as_of`). `diagnostics` holds the codes of the curve (`last_report_zero` means that the well is stopped at the cutoff), then `under_twelve_months` (fewer than 12 months read), `activity_horizon_over_12` and `no_production_in_12_months` (`a ≥ 12`).

`BackForecast` holds `records` and `dropped`, the number of cutoffs whose month produced, after 12 producing months, that could not be scored.

`ActivityWeight` holds `as_of`, `weight`, `months` (the horizon), `wells`, `cases` and `best_unshrunk`. Without records `months` and `best_unshrunk` are `None`.

## Rejections

| Code | Condition |
| --- | --- |
| `invalid_weight` | `weight` is not a number in [0, 1] |
| `insufficient_data` | fewer than three producing months up to `as_of` |
| `missing_month` | a month without a row from the start of the 60-month window or the first production, or from the third last producing month if earlier, to `as_of` |
| `invalid_volume` | a volume is negative or not finite |
| `invalid_month` | `as_of` or `issued` is not a month end, or `last_target_month` is not a first day |
| `invalid_date` | a target month of a record had not ended at `as_of` |
| `invalid_horizon` | records have different horizons, a record has no month, or `back_forecast_activity` gets `months` below 1 |
| `invalid_well` | a well name is not a non-empty string |
| `invalid_observation` | a row or record has another type, or `histories` is not a mapping |
| `date_required` | a date is not a `datetime.date` |
| `numeric_range` | a result leaves floating-point range |

Every refusal of `blended_decline` also applies. Rows dated after `as_of` are not used.

## Cases and acceptance

[The cases](cases/monthly-activity-forecast.json) hold the activity path and the weights in exact rational arithmetic, to 1e-9 relative. [The independent check](../evaluation/evaluate_monthly_activity.py) runs synthetic wells through the installed public API: it steps the chain month by month, repeats the weight search and checks that later months change nothing. Weight 0 gives the curve and, for a well producing at `as_of`, weight 1 the activity path to 1e-12 relative.

## Sources and decisions

No external source. Decisions of this contract: an unknown month is refused; a month at zero is a stop whatever its cause; the three rules of `back_forecast_activity` above.
