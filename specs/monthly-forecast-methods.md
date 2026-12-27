# Explicit methods for forecasting monthly oil

## Status and scope

Five deterministic operations, chosen by the user. They cover point projections and
intervals of surface oil in barrels. Choosing window, weights, exposure and
coefficients requires judgment and out-of-sample validation.
The operations return volumes by calendar month, with close as label
and exclusive upper integration endpoint.

## Persistence without fitting

`production.persist_monthly(history, *, as_of, months, start=None)` selects
the full history in the same window as [the comparison](monthly-comparison.md).
Let V be the last observed total, L the days of its month and Lⱼ those of the
projected month. Vⱼ = V × (Lⱼ / L). The [naive forecast](https://otexts.com/fpp3/simple-methods.html)
is applied here to the average calendar rate. It preserves measured zeros and
data age. `PersistenceForecast` carries the last record, cutoff,
`months_since_last_observation`, units and `PersistenceRow` rows. With zero
horizon it keeps metadata with empty rows.

<a id="arps-exponencial-ponderado-por-recencia"></a>
## Recency-weighted exponential Arps

`decline.WeightedExponential(half_life_months=H)`, positive finite H, is admitted
in `decline.fit_monthly` and in monthly production workflows. It keeps the
exponential curve and the same integrated totals of the
[Arps fit](arps-monthly.md). With mᵢ calendar months between each observation
and the last included one, it minimizes

```text
Σ 2^(−mᵢ/H) [Vᵢ − q₀ Aᵢ(D)]²
Aᵢ(D) = ∫ᵢ exp(−Dt) dt
```

D is in [0, 1] d⁻¹ and t are calendar days since the anchor. The fit profiles
q₀ at each D by linear least squares, searches a bounded grid and
refines sampled local minima, including boundary points. An explicit anchor
before the first observation keeps elapsed time. Gaps widen the weighting and
integration distance. H is chosen before evaluating. It represents recency
emphasis, without an assumption about measurement variance. The method combines
[Arps (1945)](https://doi.org/10.2118/945228-G) with the
[NIST weighted criterion](https://www.itl.nist.gov/div898/handbook/pmd/section4/pmd432.htm).
Half-life and domain are Wellkit decisions.

Returns `WeightedMonthlyFit` with the model, `half_life_months`,
`weighted_sse_bbl2` and identification indicator. A constant solution within
rounding tolerance uses D=0: a candidate beside zero, or beside the upper limit,
gives way to that limit unless its root of the weighted sum, r, is lower by more
than `4e-15*Σ|eᵢ|vᵢ/r`, with eᵢ and vᵢ the weighted residual and volume at the
limit in units of the largest volume. The factor, some 18 ULP of each volume, is a
Wellkit decision. Identification is numeric and the search does not
guarantee a global minimum. The weighted sum is not directly comparable with the
SSE of another weight set.

## Availability scenario

`production.forecast_monthly_with_availability(history, *, as_of, months,
future_fraction, start=None)` fits an exponential. Each `AvailabilityVolume`
contains a `MonthlyVolume` and `on_stream_hours` of the same month. With L days
and h hours, u = h/(24L). For each usable month it fits the equivalent V/u and
keeps the original dates. It omits months with unknown hours or h=0 with V=0.
It leaves them identified in `omitted_months`. A positive volume with h=0 is
incompatible. The value `None` represents unknown hours.
With positive u, a zero volume receives the same rejection as in Arps.

The result `AvailabilityForecast` keeps the fit of equivalents in
`full_availability` and the volume rows obtained by multiplying each integral by
`future_fraction`, an explicit fraction in [0,1]. That same fraction is applied
to the whole horizon. With zero horizon the fit remains available. At the
subnormal extreme the fraction is applied before rounding the integral to the
final volume. Historical division computes the ratio V × 24L / h before rounding
exposure. The division assumes representative average production during on-stream
hours and the scenario assumes proportional exposure in the future. The downtime
calendar, potential rate and regime changes are outside these hypotheses.

## Projection with recent rates and user coefficients

`production.project_monthly_from_recent_rates(previous, latest, *,
last_on_stream_fraction, coefficients)` evaluates the linear combination shown
below. The two observations are complete consecutive months. The cutoff is the
end of `latest`. Let r₀ be the daily mean of `latest`, r₋₁ that of the previous
month, f the active fraction of `latest` and Lⱼ the days of future month j.

```text
Vⱼ = Lⱼ [aⱼ r₀ + bⱼ r₋₁ f + cⱼ r₋₁ (1 − f)]
```

The three dimensionless coefficients are supplied for each future month, in order.
They are finite and non-negative. The length determines the horizon. Each output
is a `ScenarioVolume`. f=0 requires zero final volume. The equation is obtained
by linear combination of a recent rate and the previous one separated by active
and inactive fraction. With a=1 and b=c=0 it coincides algebraically with
persistence. With two null observations all projections are null.
Volume is computed with exact ratios of the represented input values and rounded
at the end. If a positive volume rounds to zero, `numeric_range` is reported.
The user supplies the coefficients and determines their application domain.

## Interval from expired forecast errors

`production.volume_prediction_interval(calibration, *, forecast_bbl, scale_bbl,
coverage)` computes an interval for the volume of a period or the total of a
horizon. The caller supplies `VolumeCalibration` records with forecast,
observation and scale in bbl. Forecasts and observations are finite and
non-negative. Scale is finite and strictly positive, chosen with information
available at the cutoff date. The same target, horizon, method and scale
criterion are required in calibration and application. If the target is a total,
the corresponding volumes of each history are summed first.
Marginal monthly quantiles are not summed.

For n signed errors (observed − forecast)/scale, values are sorted. Let
k = floor((n + 1)(1 − coverage)/2), computed from the decimal representation of
`coverage`. k ≥ 1 is required. The two bounds use ranks k and n+1−k, counting
from one. Each bound is max(0, f + s × rⱼ), where rⱼ is the error of the
corresponding rank, f the new forecast and s its scale. `VolumeInterval` keeps
both bounds in bbl, nominal coverage, n and k. The original forecast may lie
outside.

With exchangeable residuals and no ties, before clipping to the support the
marginal coverage is 1 − 2k/(n+1). Scale adaptation follows
[Lei et al., §5.2](https://arxiv.org/abs/1604.04173). Using the tails separately
is inspired by [Romano et al., theorem 2](https://arxiv.org/abs/1905.03222).
Temporal dependence, grouping and drift may alter coverage. The calculation does
not verify those assumptions or estimate a probability for each well. Check
out of sample, including by scale and operation.

## Rejections

Calendar, window and volume rejections of [monthly fitting](arps-monthly.md)
apply. An invalid half-life gives `invalid_model`.
Fewer than three positive months gives `insufficient_data`, a measured zero in
the fit gives `measured_zero`, a profile without identification gives
`unidentifiable` and a minimum at the upper limit gives `upper_boundary`. An
incompatible exposure gives `invalid_availability`, invalid coefficients
`invalid_coefficients` and non-consecutive months `invalid_window`.
The interval rejects `invalid_coverage` outside (0,1), `invalid_scale`
for non-positive or non-finite scales and `insufficient_data` if k=0.
In the weighted fit a minimum at eight units in the last place (ULP) of D=1 or
closer is considered upper. Positive weighted data lost during normalization are
rejected. Interval bounds are rounded after projection onto non-negative support.
A projection with positive future availability is rejected if its positive volume
falls below the representable range.
Out of numeric range is reported as `numeric_range`. Identification and tolerance
controls are applied in normalized volume.

[Synthetic cases](cases/monthly-forecast-methods.json). Persistence and recent
projection are checked with exact ratios and calendar days. The availability
scenario uses a known constant rate. The weighted fit uses the root of the normal
equations obtained separately and a known decline curve near the upper limit.
For its parameters and volumes relative tolerance 1e−7 is used, with relative
tolerance 1e−10 for the weighted SSE of the noisy case. The availability
scenario uses relative tolerance 1e−12 for volumes. Persistence, recent-rate and
interval cases compare exact values on the chosen synthetic scale.
