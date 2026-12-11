"""After installing wellkit: python -I arps_monthly.py."""
from datetime import date, timedelta

from wellkit import decline


def main():
    history = [
        decline.MonthlyVolume(month=date(2024, 2, 1), volume_bbl=2677.6419958899164),
        decline.MonthlyVolume(month=date(2024, 4, 1), volume_bbl=653.2356053642561),
        decline.MonthlyVolume(month=date(2024, 5, 1), volume_bbl=326.08803467783173),
    ]
    as_of = date(2024, 5, 31)
    # Do not fit observations from the month being forecast.
    result = decline.fit_monthly(
        history, decline.Exponential(), stop=as_of + timedelta(days=1)
    )
    print(f"q0={result.model.q0_bbl_day:.12f} bbl/d; D={result.model.decline_per_day:.15f} /d")
    print(f"SSE={result.sse_bbl2:.6g} bbl^2; {result.identification}")
    print("month_end,volume_bbl,cumulative_bbl,rate_bbl_day")
    for row in decline.forecast(result.model, as_of=as_of, months=1):
        print(f"{row.month_end},{row.volume_bbl:.12f},{row.cumulative_bbl:.12f},{row.rate_bbl_day:.12f}")


if __name__ == "__main__":
    main()
