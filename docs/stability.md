# API stability

Each public module declares its tier in `__stability__`.

| Module | Tier |
| --- | --- |
| `wellkit.production` | stable |
| `wellkit.decline` | stable |
| `wellkit.typewell` | stable |
| `wellkit.series` | stable |
| `wellkit.fluids` | experimental |
| `wellkit.reservoir` | experimental |
| `wellkit.spatial` | stable |
| `wellkit.sweep` | stable |
| `wellkit.patterns` | stable |
| `wellkit.multiphase` | experimental |
| `wellkit.ratio_fit` | experimental |
| `wellkit.production_clock` | experimental |
| `wellkit.statistical_decline` | experimental |
| `wellkit.statistical_batch` | experimental |

The public API of these modules consists of the names they export through
`__all__`. Names beginning with an underscore and everything under
`wellkit._kernels` are private. At the package root, `wellkit.WellkitError`
is the error type, `wellkit.ExperimentalWarning` is the warning category,
and `wellkit.__version__` reports the installed package version. The
[serialization API](python-api/serialization.md) covers registered public records, including the inputs and results of stable operations. [`wellkit.call`](python-api/serialization.md#call-with-json-values)
returns a versioned result or error for every stable operation.
For `decline.fit_monthly`, the optional `diagnostics` flag selects the
[monthly decision audit](python-api/decline.md#monthly-decisions-in-json).

## Stable API

Starting with the 0.x series, Wellkit issues a `DeprecationWarning` for at
least one minor release before removing stable public API or changing it
incompatibly. For example, an API deprecated in 0.5.0 can be removed in
0.6.0 at the earliest.

<a id="experimental-free-b-api-in-stable-modules"></a>

### Experimental API in stable modules

The following exports may change in any minor release. Fully experimental
exports declare `__stability__ = "experimental"`. Shared entry points are
experimental only when called with the listed model. These export and
option marks describe compatibility in the stable modules.

| Export | Experimental scope |
| --- | --- |
| `wellkit.decline.CumulativeTimeFit` | Entire export |
| `wellkit.decline.CumulativeTimePoint` | Entire export |
| `wellkit.decline.fit_cumulative_time` | Entire export |
| `wellkit.decline.FreeB` | Entire export |
| `wellkit.decline.FreeBMonthlyFit` | Entire export |
| `wellkit.decline.RateTimeFreeB` | Entire export |
| `wellkit.decline.LateFreeB` | Entire export |
| `wellkit.decline.RefinementControls` | Entire export |
| `wellkit.decline.fit_monthly` | With `FreeB` |
| `wellkit.decline.fit_rate_time` | With `RateTimeFreeB` |
| `wellkit.decline.fit_late` | With `LateFreeB` |
| `wellkit.production.forecast_monthly` | With `FreeB` |
| `wellkit.production.compare_monthly` | With `FreeB` |
| `wellkit.production.compare_monthly_or_persistence` | With `FreeB` |
| `wellkit.sweep.Anisotropic` | Entire export |
| `wellkit.sweep.fronts` | With `Anisotropic` |
| `wellkit.sweep.trace` | With `Anisotropic` |

`sweep.trace` and `sweep.fronts` are stable with `Isotropic()` permeability.
`Anisotropic` warns when first accessed and on its first call, and
`wellkit.call` rejects it with `experimental_operation`. No published solved case
was found for anisotropic streamlines.

`wellkit.decline.eur_sensitivity` is stable with `RateTimeOptions(method="ordinary")`.
Its `"soft_l1"` and `"ransac"` methods, with `loss_scale_bbl_day` and
`RansacControls`, remain experimental and `wellkit.call` rejects them with
`experimental_operation`. Used directly from Python they emit no warning.

### Experimental decline and modular monthly fitting

These exports are available through Python and may change in any minor
release. Importing them emits no stability warnings.

| Export | Experimental scope |
| --- | --- |
| `wellkit.decline.SegmentedTHM` | Entire export |
| `wellkit.decline.SmoothTHM` | Entire export |
| `wellkit.decline.THMExponentialTerminal` | Entire export |
| `wellkit.decline.THMHyperbolicTerminal` | Entire export |
| `wellkit.decline.RansacControls` | Entire export |
| `wellkit.decline.fit_rate_time_window` | Entire export |
| `wellkit.decline.FitStart` | Entire export |
| `wellkit.decline.HistoricalRateAttempt` | Entire export |
| `wellkit.decline.HistoricalRateFit` | Entire export |
| `wellkit.decline.HistoricalRateObservation` | Entire export |
| `wellkit.decline.fit_interval_rate` | Entire export |
| `wellkit.decline.IntervalRateFit` | Entire export |
| `wellkit.decline.IntervalRateObservation` | Entire export |
| `wellkit.decline.fit_monthly_rate_window` | Entire export |
| `wellkit.decline.ArpsRateCandidate` | Entire export |
| `wellkit.decline.DuongRateCandidate` | Entire export |
| `wellkit.decline.DuongRateFit` | Entire export |
| `wellkit.decline.DuongRateOptions` | Entire export |
| `wellkit.decline.RateCurveComparison` | Entire export |
| `wellkit.decline.RateCurveEvaluation` | Entire export |
| `wellkit.decline.RateCurveFailure` | Entire export |
| `wellkit.decline.RateCurveOutcome` | Entire export |
| `wellkit.decline.RateEvaluationMonth` | Entire export |
| `wellkit.decline.TransformedRateCandidate` | Entire export |
| `wellkit.decline.TransformedRateFit` | Entire export |
| `wellkit.decline.TransformedRateObservation` | Entire export |
| `wellkit.decline.TransformedRateOptions` | Entire export |
| `wellkit.decline.TransformedRateTrial` | Entire export |
| `wellkit.decline.compare_monthly_rate_curves` | Entire export |
| `wellkit.decline.fit_monthly_rate_duong` | Entire export |
| `wellkit.decline.fit_monthly_rate_transformed` | Entire export |
| `wellkit.production.MonthlyExponential` | Entire export |
| `wellkit.production.MonthlyTHM` | Entire export |
| `wellkit.production.THMRecipeP` | Entire export |
| `wellkit.production.MonthlyObjective` | Entire export |
| `wellkit.production.MonthlyWindow` | Entire export |
| `wellkit.production.MonthlyFitDiagnostics` | Entire export |
| `wellkit.production.ModularMonthlyForecast` | Entire export |
| `wellkit.production.forecast_monthly_modular` | Entire export |
| `wellkit.production.AssumedDeclineForecast` | Entire export |
| `wellkit.production.forecast_monthly_assumed_decline` | Entire export |
| `wellkit.production.forecast_monthly_with_fallback` | Entire export |
| `wellkit.production.MonthlyFallbackForecast` | Entire export |

### Experimental members of stable records

These fractional-age methods warn on first call. The parameter constructors
`PLE.from_loss_ratio`, `SEPD.from_power_coefficient` and `Duong.from_day_one`
are stable.
See the [decline API](python-api/decline.md#fractional-decline-ages).

| Member | Experimental scope |
| --- | --- |
| `wellkit.decline.PLE.cumulative_at_age` | Entire member |
| `wellkit.decline.PLE.rate_at_age` | Entire member |
| `wellkit.decline.PLE.volume_between_ages` | Entire member |
| `wellkit.decline.SEPD.cumulative_at_age` | Entire member |
| `wellkit.decline.SEPD.rate_at_age` | Entire member |
| `wellkit.decline.SEPD.volume_between_ages` | Entire member |
| `wellkit.decline.Duong.cumulative_at_age` | Entire member |
| `wellkit.decline.Duong.rate_at_age` | Entire member |
| `wellkit.decline.Duong.volume_between_ages` | Entire member |

## Experimental modules

Each export inherits its module tier unless it declares its own
`__stability__`. Stable overrides are listed as `Stable export`. A stable export in an experimental module has the same
deprecation policy as any other stable API.

| Export | Scope |
| --- | --- |
| `wellkit.fluids.BlackOil` | Stable export |
| `wellkit.fluids.ComponentMolarMass` | Stable export |
| `wellkit.fluids.CompositionGasState` | Stable export |
| `wellkit.fluids.FreeGasVolumeFactor` | Stable export |
| `wellkit.fluids.GasFormationVolumeFactor` | Stable export |
| `wellkit.fluids.GravityGasState` | Stable export |
| `wellkit.fluids.OilState` | Stable export |
| `wellkit.fluids.PRComponent` | Stable export |
| `wellkit.fluids.PRGasVolume` | Stable export |
| `wellkit.fluids.PRInteraction` | Stable export |
| `wellkit.fluids.PseudocriticalProperties` | Stable export |
| `wellkit.fluids.WaterEquilibrium` | Stable export |
| `wellkit.fluids.WaterState` | Stable export |
| `wellkit.fluids.WaterVolumetrics` | Stable export |
| `wellkit.fluids.gas_from_composition` | Stable export |
| `wellkit.fluids.gas_from_gravity` | Stable export |
| `wellkit.fluids.gas_pseudocritical_mccain` | Stable export |
| `wellkit.fluids.gas_volume_factor_from_z` | Stable export |
| `wellkit.fluids.gas_z_kareem` | Stable export |
| `wellkit.fluids.oil` | Stable export |
| `wellkit.fluids.oil_bubblepoint` | Stable export |
| `wellkit.fluids.water` | Stable export |
| `wellkit.fluids.water_saturated_volumetrics_mccain` | Stable export |
| `wellkit.fluids.water_solution_gas_mccain` | Stable export |
| `wellkit.fluids.water_viscosity_kestin` | Stable export |
| `wellkit.multiphase.ConstantRatio` | Stable export |
| `wellkit.multiphase.ContinuousForecast` | Stable export |
| `wellkit.multiphase.GasMonthlyVolume` | Stable export |
| `wellkit.multiphase.GasStandard` | Stable export |
| `wellkit.multiphase.MonthlyRatio` | Stable export |
| `wellkit.multiphase.MonthlyRatios` | Stable export |
| `wellkit.multiphase.PhaseForecastRow` | Stable export |
| `wellkit.multiphase.PhaseForecast` | Stable export |
| `wellkit.multiphase.PhaseVolume` | Stable export |
| `wellkit.multiphase.PrimaryCurve` | Stable export |
| `wellkit.multiphase.forecast_gas` | Stable export |
| `wellkit.multiphase.forecast_gas_continuous` | Stable export |
| `wellkit.multiphase.forecast_oil` | Stable export |
| `wellkit.multiphase.forecast_oil_continuous` | Stable export |
| `wellkit.multiphase.water_cut` | Stable export |
| `wellkit.production_clock.IntervalHistoryRow` | Stable export |
| `wellkit.production_clock.IntervalReport` | Stable export |
| `wellkit.production_clock.MonthlyHistoryRow` | Stable export |
| `wellkit.production_clock.MonthlyReport` | Stable export |
| `wellkit.production_clock.prepare_interval_history` | Stable export |
| `wellkit.production_clock.prepare_monthly_history` | Stable export |
| `wellkit.ratio_fit.ProjectedMonthlyRatios` | Stable export |
| `wellkit.ratio_fit.RatioExclusion` | Stable export |
| `wellkit.ratio_fit.RatioFit` | Stable export |
| `wellkit.ratio_fit.RatioHistory` | Stable export |
| `wellkit.ratio_fit.RatioObservation` | Stable export |
| `wellkit.ratio_fit.derive_monthly_ratios` | Stable export |
| `wellkit.ratio_fit.fit_monthly_ratio` | Stable export |
| `wellkit.ratio_fit.project_monthly_ratios` | Stable export |
| `wellkit.reservoir.AquiferResponse` | Stable export |
| `wellkit.reservoir.AquiferSample` | Stable export |
| `wellkit.reservoir.ConstantProductivity` | Stable export |
| `wellkit.reservoir.ConstitutivePoint` | Stable export |
| `wellkit.reservoir.CumulativeObservation` | Stable export |
| `wellkit.reservoir.FitProductivityAndStorage` | Stable export |
| `wellkit.reservoir.FitStorage` | Stable export |
| `wellkit.reservoir.Forecast` | Stable export |
| `wellkit.reservoir.ForecastState` | Stable export |
| `wellkit.reservoir.FracturedSlabs` | Stable export |
| `wellkit.reservoir.InfiniteAquifer` | Stable export |
| `wellkit.reservoir.PSSState` | Stable export |
| `wellkit.reservoir.PhysicalFit` | Stable export |
| `wellkit.reservoir.PressureInterval` | Stable export |
| `wellkit.reservoir.PressureObservation` | Stable export |
| `wellkit.reservoir.Productivity` | Stable export |
| `wellkit.reservoir.RadialMeanRate` | Stable export |
| `wellkit.reservoir.RadialRate` | Stable export |
| `wellkit.reservoir.RadialScales` | Stable export |
| `wellkit.reservoir.RadialSurfaceRate` | Stable export |
| `wellkit.reservoir.RateObservation` | Stable export |
| `wellkit.reservoir.SealedAquifer` | Stable export |
| `wellkit.reservoir.TabulatedOptions` | Stable export |
| `wellkit.reservoir.VariablePSSResult` | Stable export |
| `wellkit.reservoir.VariablePSSState` | Stable export |
| `wellkit.reservoir.VerticalDisk` | Stable export |
| `wellkit.reservoir.VerticalRectangle` | Stable export |
| `wellkit.reservoir.aquifer_response` | Stable export |
| `wellkit.reservoir.fit` | Stable export |
| `wellkit.reservoir.forecast` | Stable export |
| `wellkit.reservoir.forecast_tabulated` | Stable export |
| `wellkit.reservoir.productivity` | Stable export |
| `wellkit.reservoir.radial_mean_rate` | Stable export |
| `wellkit.reservoir.radial_rate` | Stable export |
| `wellkit.reservoir.radial_surface_rate` | Stable export |
| `wellkit.multiphase.forecast_gas_continuous` | With `ForecastClock` or `PowerRatio` or `SegmentedTHM` or `SmoothTHM` |
| `wellkit.multiphase.forecast_oil_continuous` | With `ForecastClock` or `PowerRatio` or `SegmentedTHM` or `SmoothTHM` |
| `wellkit.reservoir.fit` | With `FracturedRectangle` or `HorizontalAnisotropic` or `HorizontalIsotropic` or `HorizontalPartial` |
| `wellkit.reservoir.forecast` | With `FracturedRectangle` or `HorizontalAnisotropic` or `HorizontalIsotropic` or `HorizontalPartial` |
| `wellkit.reservoir.productivity` | With `FracturedRectangle` or `HorizontalAnisotropic` or `HorizontalIsotropic` or `HorizontalPartial` |
| `wellkit.statistical_decline.Loss` | Stable export |
| `wellkit.statistical_decline.Noise` | Stable export |
| `wellkit.statistical_decline.Observation` | Stable export |
| `wellkit.statistical_decline.PowerLoss` | Stable export |
| `wellkit.statistical_decline.Weights` | Stable export |
| `wellkit.statistical_decline.objective` | Stable export |
| `wellkit.statistical_decline.objective` | With `Prior` |

`reservoir.productivity`, `reservoir.forecast` and `reservoir.fit` are stable
with a `VerticalRectangle`, `VerticalDisk`, `FracturedSlabs` or
`ConstantProductivity` well. The other listed
well models warn on their first call to each of these functions, even when the
caller already holds the well record. `reservoir.forecast_tabulated` takes no
well and is stable.

`multiphase.forecast_oil_continuous` and `forecast_gas_continuous` are stable
with `ConstantRatio` ratios and an Arps, Schedule, SEPD, PLE, Duong, LateBDF,
ArpsProfile or ProductionCurve primary. A `PowerRatio`, a `ForecastClock` or a
THM primary curve (`SegmentedTHM` or `SmoothTHM`) warns on the first call that
uses it, and `wellkit.call` rejects it with `experimental_operation`.

`statistical_decline.objective` is stable without a prior. Passing a `Prior`
warns on its first call, even when the caller already holds the record.

Importing a module is silent. The first access to an experimental export
in a module with experimental API emits `wellkit.ExperimentalWarning` once per
Python process. It says the module still has experimental API and names
the export that triggered the warning. Accessing stable exports is silent.
Use Python’s standard warnings filter to silence the category.

```python
import warnings

from wellkit import ExperimentalWarning

warnings.filterwarnings("ignore", category=ExperimentalWarning)
```

## Promotion to stable

A function, method or option can become stable independently. Promote its
public input and result types with it. Both evidence and API readiness must
pass.

### Evidence

| Kind | Required evidence |
| --- | --- |
| Exact method | Original source, unit review, limit cases and one published solved case. For a simple definition such as a ratio, sum or calendar rule, a hand-worked case is enough with a source or a statement that Wellkit defines the method. |
| Correlation | The exact-method evidence plus the original data range and the behavior outside it. If the original is paywalled, use one published worked example and two independent reprints that agree, and state that the original was not read. |
| Numerical method | The exact-method evidence plus agreement with an analytic solution or a published table, with the measured error. |
| Project-defined rule | Field data. Only this kind of method may remain experimental for lack of evidence. |

Standard methods do not require large datasets. Mark a project-defined
option or default in a standard method experimental on its own so the
supported modes can qualify separately.

### API readiness

The English specification cites the evidence and documents units,
assumptions, limits and uncertainty. The stable route accepts plain data
and returns deterministic, serializable results with diagnostics and a
versioned method contract. Record the scope in code, the catalog and this
policy. Register stable functions in `wellkit.call` and their public
records in the serialization API. Methods are covered by their record's
Python API contract.
