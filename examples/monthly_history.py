"""Prepare synthetic monthly oil history and inspect measured holdout volumes."""

from datetime import date

from wellkit.production_clock import MonthlyReport, prepare_monthly_history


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

    start, issue, stop = edges[0], edges[-2], edges[-1]
    training = prepare_monthly_history(reports, start=start, cutoff=issue)
    # The closing month, as released one month after the issue date.
    validation = prepare_monthly_history(reports, start=issue, cutoff=stop)

    february = training[1]
    print(f"{february.month:%Y-%m} | {february.exclusion} | {february.active_days:g} measured active days")

    observed = validation[0]
    print(f"{observed.month:%Y-%m} | {observed.volume:g} measured bbl, released after the issue date")


if __name__ == "__main__":
    main()
