"""Run explicit production methods on synthetic monthly oil volumes."""

from datetime import date

from wellkit import decline, production


def main():
    cutoff = date(2024, 3, 31)
    history = [
        decline.MonthlyVolume(date(2024, 1, 1), 155),
        decline.MonthlyVolume(date(2024, 2, 1), 290),
        decline.MonthlyVolume(date(2024, 3, 1), 232.5),
    ]
    persistence = production.persist_monthly(history, as_of=cutoff, months=1)
    print("Persistence", f"{persistence.rows[0].persistence_bbl:.2f} bbl")
    weighted = production.forecast_monthly(
        history, decline.WeightedExponential(half_life_months=3), as_of=cutoff, months=1
    )
    print("Weighted exponential", f"{weighted.forecast[1].volume_bbl:.2f} bbl")

    exposure = [
        production.AvailabilityVolume(observation, hours)
        for observation, hours in zip(history, (372, 696, 558), strict=True)
    ]
    audit = production.audit_monthly_history(
        exposure, as_of=cutoff, volume_basis="surface", volume_unit="bbl"
    )
    assert audit.last_observed == persistence.last_observed
    assert audit.months_since_last_observation == persistence.months_since_last_observation
    for row in audit.rows:
        print("Audit", row.month, row.exposure, row.review_reasons)

    scenario = production.forecast_monthly_with_availability(
        exposure, as_of=cutoff, months=1, future_fraction=0.8
    )
    volume = scenario.rows[0].volume_bbl
    print("80% availability scenario", f"{volume:.2f} bbl")

    recent = production.project_monthly_from_recent_rates(
        history[-2],
        history[-1],
        last_on_stream_fraction=0.75,
        coefficients=[(0.8, 0.2, 0.2)],
    )
    print("Example recent-rate coefficients", f"{recent[0].volume_bbl:.2f} bbl")

    expired = [
        production.VolumeCalibration(240, actual, 10) for actual in range(220, 261, 5)
    ]
    interval = production.volume_prediction_interval(
        expired, forecast_bbl=volume, scale_bbl=10, coverage=0.8
    )
    print(
        "Illustrative interval",
        f"{interval.lower_bbl:.2f} to {interval.upper_bbl:.2f} bbl",
    )


if __name__ == "__main__":
    main()
