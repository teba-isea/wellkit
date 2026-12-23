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
    window = {"origin": start, "start": start, "stop": as_of}
    ordinary = decline.fit_rate_time(points, decline.RateTimeOptions(**bounds), b=.5, **window)
    robust = decline.fit_rate_time(
        points, decline.RateTimeOptions(**bounds, method="soft_l1", loss_scale_bbl_day=2),
        b=.5, **window,
    )
    # Weights are explicit: one per selected date. Here the two spikes are set aside.
    weighted = decline.fit_rate_time(
        points, decline.RateTimeOptions(**bounds), b=.5, **window,
        weights=[(point.at, 0 if (point.at - start).days in (17, 101) else 1) for point in points],
    )
    print(f"weighted: q0={weighted.model.q0_bbl_day:.2f} bbl/day, "
          f"window RMSE={weighted.rmse_bbl_day:.2f} bbl/day")
    consensus = decline.RateTimeOptions(
        **bounds, method="ransac",
        ransac=decline.RansacControls(seed=42, threshold_bbl_day=1, trials=64),
    )
    sampled = decline.fit_rate_time(points, consensus, b_bounds=(0, 1), **window)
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
