"""Recover a synthetic Arps curve from independently generated midpoint rates."""

from datetime import date, timedelta
from math import isclose

from wellkit.decline import RateTimeOptions, fit_interval_rate
from wellkit.production_clock import IntervalReport
from wellkit.series import Period


def main():
    origin = date(2024, 1, 17)
    q0, decline, b = 900, 0.004, 0.6
    options = RateTimeOptions(rate_bounds_bbl_day=(1, 5000), decline_bounds_per_day=(1e-6, 0.1))
    for name, lengths in (("daily", [1] * 540), ("weekly", [7] * 78),
                          ("irregular", [1, 3, 7, 10, 19, 31, 45] * 5)):
        age = 0
        periods, reports = [], []
        for length in lengths:
            start, stop = origin + timedelta(days=age), origin + timedelta(days=age + length)
            midpoint = age + length / 2
            rate = q0 / (1 + b * decline * midpoint) ** (1 / b)
            periods.append(Period(start, stop))
            reports.append(IntervalReport(start, stop, stop, rate * length, length))
            age += length
        fit = fit_interval_rate(reports, periods=periods, history_start=origin, cutoff=stop,
                                options=options, b_bounds=(0, 1), base_weight="uniform")
        observed = (fit.model.q0_bbl_day, fit.model.decline_per_day, fit.model.b)
        assert all(isclose(actual, expected, rel_tol=0, abs_tol=1e-6)
                   for actual, expected in zip(observed, (q0, decline, b), strict=True)), observed
        print(f"{name}: q0={observed[0]:.9g} bbl/day, D={observed[1]:.9g}/day, b={observed[2]:.9g}")


if __name__ == "__main__":
    main()
