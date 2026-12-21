"""Compare ageing modes at the same on-stream rate and outage scenario."""

from datetime import date

from wellkit import decline, multiphase as mp
from wellkit.production_clock import (
    ForecastClock, Interruption, MonthlyReport, prepare_monthly_history,
)


def main():
    january, february, march = (date(2024, month, 1) for month in (1, 2, 3))
    history = prepare_monthly_history(
        [MonthlyReport(january, february, february, 1500, 15)],
        start=january, cutoff=february,
    )
    last = history[-1]
    print(f"January rates: {last.calendar_rate:.1f} STB/calendar day, "
          f"{last.active_rate:.1f} STB/active day")

    primary = mp.PrimaryCurve(decline.Arps(february, 100, 0.02, 0), "STB/day")
    outages = (Interruption(february, date(2024, 2, 11)),)
    for clock in (ForecastClock("calendar", interruptions=outages),
                  ForecastClock("productive", interruptions=outages, primary_active_days=0)):
        forecast = mp.forecast_oil_continuous(
            primary, start=february, horizon=march, clock=clock,
            gor=mp.InstantaneousConstant("GOR", 600),
            wor=mp.InstantaneousConstant("WOR", 0.2),
            gas_basis=mp.GasStandard(14.7, 60),
        )
        row = forecast.rows[0]
        print(f"{clock.mode}: {row.oil.volume:.1f} STB, {row.gas.volume:.0f} scf")


if __name__ == "__main__":
    main()
