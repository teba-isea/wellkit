"""Fit a synthetic Arps decline with outliers and vary b for EUR sensitivity."""

from datetime import date, timedelta

from wellkit import decline


def main():
    start = date(2024, 1, 1)
    as_of = start + timedelta(days=160)
    points = []
    for day in (0, 3, 9, 17, 31, 49, 60, 74, 101, 122, 150):
        rate = 160 / (1 + .5 * .012 * day)**2
        if day in (17, 101):
            rate *= 3
        points.append(decline.RatePoint(start + timedelta(days=day), rate))

    bounds = {"rate_bounds_bbl_day": (1, 600), "decline_bounds_per_day": (0, .2)}
    ordinary = decline.fit_rate_time_window(
        points, start=start, stop=as_of, b=.5, options=decline.RateTimeOptions(**bounds),
    )
    robust = decline.fit_rate_time_window(
        points, start=start, stop=as_of, b=.5,
        options=decline.RateTimeOptions(**bounds, method="soft_l1", loss_scale_bbl_day=2),
    )
    consensus = decline.RateTimeOptions(
        **bounds, method="ransac",
        ransac=decline.RansacControls(seed=42, threshold_bbl_day=1, trials=64),
    )
    sampled = decline.fit_rate_time_window(
        points, start=start, stop=as_of, b_bounds=(0, 1), options=consensus,
    )
    for fitted in (ordinary, robust, sampled):
        print(f"{fitted.options.method}: q0={fitted.model.q0_bbl_day:.2f} bbl/day, "
              f"D={fitted.model.decline_per_day:.5f}/day, b={fitted.model.b:.3f}, "
              f"window RMSE={fitted.rmse_bbl_day:.2f} bbl/day")
    print("Consensus input indices", sampled.consensus_indices)

    band = decline.eur_sensitivity(
        points, start=start, stop=as_of, b_scenarios=(.4, .5, .6), as_of=as_of,
        historical_bbl=13000, minimum_rate_bbl_day=5, options=consensus,
    )
    stable = decline.eur_sensitivity(
        points, start=start, stop=as_of, b_scenarios=(.4, .5, .6), as_of=as_of,
        historical_bbl=13000, minimum_rate_bbl_day=5,
        options=decline.RateTimeOptions(**bounds),
    )
    print(f"Ordinary least squares EUR {stable.eur_min_bbl:.0f} to {stable.eur_max_bbl:.0f} bbl")
    for row in band.scenarios:
        if row.error_code:
            print(f"b={row.b:.1f}: {row.error_code}")
        else:
            print(f"b={row.b:.1f}: {row.remaining_bbl:.0f} bbl remaining, "
                  f"{row.eur_bbl:.0f} bbl EUR")
    if band.eur_min_bbl is not None:
        print(f"EUR sensitivity {band.eur_min_bbl:.0f}–{band.eur_max_bbl:.0f} bbl")


if __name__ == "__main__":
    main()
