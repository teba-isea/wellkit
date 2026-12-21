"""Prepare synthetic monthly oil history and inspect measured holdout volumes."""

from datetime import date

from wellkit.production_clock import HistoryInterpolation, MonthlyReport, prepare_monthly_windows
from wellkit.statistical_decline import FitOptions, fit_monthly, forecast_paths


def main():
    edges = [date(2024, month, 1) for month in range(1, 11)]
    # February has measured on-stream days but no volume. September is a
    # measured closure. The September result is released in October.
    rates = (117, None, 97, 93, 84, 80, 74, 71, 0)
    reports = []
    for start, stop, rate in zip(edges[:-1], edges[1:], rates, strict=True):
        active_days = 0 if rate == 0 else (stop - start).days / 2
        volume = None if rate is None else rate * active_days
        reports.append(MonthlyReport(start, stop, stop, volume, active_days))

    windows = prepare_monthly_windows(
        reports, start=edges[0], cutoff=edges[-2], validation_end=edges[-1],
        validation_as_of=edges[-1], interpolation=HistoryInterpolation(max_gap_months=1),
    )
    february = windows.training.rows[1]
    estimate = february.estimate
    print(f"{february.observed.month:%Y-%m} | {estimate.volume:g} estimated bbl | "
          f"{february.observed.active_days:g} measured active days | "
          f"anchors {estimate.anchor_months[0]:%Y-%m}, {estimate.anchor_months[1]:%Y-%m}")

    # Fit the original measurements at issue. Use a scenario of full future
    # availability chosen at issue. The validation closure is a later result.
    issue = windows.training
    options = FitOptions(bounds=((-20., 20.),) * 3 + ((.1, .1), (.2, .2), (1.9, 1.9)))
    fit = fit_monthly(reports, start=issue.start, cutoff=issue.as_of, clock="productive",
                      time_unit="day", options=options)
    forecast = forecast_paths(fit, horizon=windows.validation.stop, seed=42, simulations=128)
    observed = windows.validation.rows[0].observed
    print(f"{observed.month:%Y-%m} | {forecast.months[0].central_volume:.2f} forecast bbl "
          f"| {observed.volume:g} measured bbl")
    print(f"Productive age at issue: {fit.cutoff_age:g} measured active days")


if __name__ == "__main__":
    main()
