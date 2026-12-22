"""Check an installed wheel against analytic exposure and decline cases."""

from datetime import date
from math import exp, isclose


def close(actual, expected):
    assert isclose(actual, expected, rel_tol=2e-11, abs_tol=1e-10), (actual, expected)


def run():
    from wellkit import WellkitError, decline, multiphase as mp
    from wellkit.production_clock import (
        ForecastClock, Interruption, MonthlyAvailability, MonthlyReport,
        prepare_monthly_history,
    )

    jan, feb, mar, apr, may = (date(2024, month, 1) for month in range(1, 6))
    cutoff = date(2024, 4, 11)
    history = prepare_monthly_history([
        MonthlyReport(jan, feb, feb, 310, 15.5),
        MonthlyReport(jan, feb, may, 9000, 31),
        MonthlyReport(feb, mar, mar, 0, 0),
        MonthlyReport(apr, cutoff, cutoff, 0, 5),
        MonthlyReport(apr, may, may, 600, 30),
    ], start=jan, cutoff=cutoff)
    assert [row.elapsed_days for row in history] == [31, 60, 91, 101]
    assert [row.cumulative_active_days for row in history] == [15.5, 15.5, None, None]
    assert [row.calendar_rate for row in history] == [10, 0, None, 0]
    assert [row.active_rate for row in history] == [20, None, None, 0]
    assert [row.availability for row in history] == [0.5, 0, None, 0.5]
    assert history[1].closed and history[1].measured_zero
    assert history[2].missing_volume and history[2].missing_exposure
    assert history[3].reported_through == cutoff and history[3].measured_zero
    assert not history[3].closed

    daily_decline = 0.04
    q0 = 100
    primary = mp.PrimaryCurve(decline.Arps(feb, q0, daily_decline, 0), "STB/day")
    gas = mp.GasStandard(14.7, 60)
    # R(x) = 2 + x in calendar age; the productive start age is one day.
    gor = mp.PowerRatio("GOR", date(2024, 1, 30), 1, 1, 1, 1)
    wor = mp.InstantaneousConstant("WOR", 0.25)

    def oil(clock=None, *, threshold=None, availability=1, horizon=mar):
        return mp.forecast_oil_continuous(
            primary, start=feb, horizon=horizon, gor=gor, wor=wor,
            gas_basis=gas, availability=availability, minimum_primary_rate=threshold, clock=clock,
        )

    def volume(a, b):
        return q0 / daily_decline * (exp(-daily_decline * a) - exp(-daily_decline * b))

    def gas_volume(a, b, age):
        def primitive(t):
            return -q0 / daily_decline * exp(-daily_decline * t) * (age + t + 1 / daily_decline)
        return primitive(b) - primitive(a)

    def productive(**kwargs):
        ages = dict(primary_active_days=0, hydrocarbon_active_days=1)
        return ForecastClock("productive", **(ages | kwargs))

    def check(row, oil_volume, gas_total, prior=0):
        assert row.days == 29
        close(row.oil.volume, oil_volume)
        close(row.oil.average_rate, oil_volume / 29)
        close(row.oil.cumulative, prior + oil_volume)
        close(row.gas.volume, gas_total)
        close(row.water.volume, oil_volume / 4)

    base = oil()
    assert base == oil(ForecastClock("calendar"))
    assert base == oil(productive(hydrocarbon_active_days=2))
    check(base.rows[0], volume(0, 29), gas_volume(0, 29, 2))

    for fraction in (0, 0.5, 1):
        monthly = (MonthlyAvailability(feb, fraction),)
        cal = oil(ForecastClock("calendar", monthly=monthly))
        prod = oil(productive(monthly=monthly))
        assert cal.causes == prod.causes == ("horizon",)
        check(cal.rows[0], fraction * volume(0, 29), fraction * gas_volume(0, 29, 2))
        check(prod.rows[0], volume(0, 29 * fraction), gas_volume(0, 29 * fraction, 1))

    early = (Interruption(feb, date(2024, 2, 11)),)
    late = (Interruption(date(2024, 2, 20), mar),)
    for outage, a, b in ((early, 10, 29), (late, 0, 19)):
        check(oil(ForecastClock("calendar", interruptions=outage)).rows[0],
              volume(a, b), gas_volume(a, b, 2))
        check(oil(productive(interruptions=outage)).rows[0],
              volume(0, 19), gas_volume(0, 19, 1))

    threshold = q0 * exp(-daily_decline * 19)
    result = oil(productive(interruptions=late), threshold=threshold)
    assert result.causes == ("rate",)
    close(result.elapsed_days, 19)
    calendar_result = oil(ForecastClock("calendar", interruptions=late),
                          threshold=q0 * exp(-daily_decline * 24))
    assert calendar_result.causes == ("rate",)
    close(calendar_result.elapsed_days, 24)
    check(calendar_result.rows[0], volume(0, 19), gas_volume(0, 19, 2))

    half = (MonthlyAvailability(feb, 0.5),)
    mid = oil(productive(monthly=half), threshold=q0 * exp(-daily_decline * 7.25))
    close(mid.elapsed_days, 14.5)
    check(mid.rows[0], volume(0, 7.25), gas_volume(0, 7.25, 1))

    restart = oil(productive(interruptions=(Interruption(feb, mar),)), horizon=apr)
    assert [row.month for row in restart.rows] == [feb, mar]
    check(restart.rows[0], 0, 0)
    for phase, expected in (("oil", volume(0, 31)), ("gas", gas_volume(0, 31, 1)),
                            ("water", volume(0, 31) / 4)):
        actual = getattr(restart.rows[1], phase)
        close(actual.volume, expected)
        close(actual.cumulative, expected)

    schedule = decline.Schedule((
        decline.Segment(feb, date(2024, 2, 11), 0, 0, "reset", 1_000_000),
        decline.Segment(date(2024, 2, 11), mar, 0, 0, "reset", 500_000),
    ))
    gas_curve = mp.PrimaryCurve(schedule, "scf/day")
    gas_result = mp.forecast_gas_continuous(
        gas_curve, start=feb, horizon=apr,
        cgr=mp.InstantaneousConstant("CGR", 4), wgr=mp.InstantaneousConstant("WGR", 2),
        gas_basis=gas, clock=ForecastClock("productive", primary_active_days=0,
            monthly=(MonthlyAvailability(feb, 0.5), MonthlyAvailability(mar, 0))),
        minimum_primary_rate=500_000,
    )
    assert gas_result.causes == ("rate",)
    close(gas_result.elapsed_days, 20)
    assert [row.month for row in gas_result.rows] == [feb]
    row = gas_result.rows[0]
    close(row.gas.volume, 10_000_000)
    close(row.condensate.volume, 40)
    close(row.water.cumulative, 20)

    def rejects(code, call):
        try:
            call()
        except WellkitError as error:
            assert error.code == code, (error.code, code)
        else:
            raise AssertionError(f"expected {code}")

    rejects("conflicting_history", lambda: prepare_monthly_history(
        [MonthlyReport(jan, feb, feb, 310, 0)], start=jan, cutoff=feb))
    rejects("conflicting_history", lambda: prepare_monthly_history(
        [MonthlyReport(jan, feb, feb, 0, 0)] * 2, start=jan, cutoff=feb))
    rejects("invalid_history", lambda: prepare_monthly_history(
        [MonthlyReport(jan, date(2024, 1, 11), date(2024, 1, 10), 20, 5)],
        start=jan, cutoff=feb))
    rejects("invalid_availability", lambda: oil(productive(monthly=half), availability=0.5))
    rejects("invalid_availability", lambda: oil(productive(monthly=half, interruptions=early)))
    rejects("invalid_availability", lambda: oil(productive(monthly=half), horizon=apr))
    rejects("invalid_interruption", lambda: oil(productive(interruptions=early * 2)))
    rejects("invalid_clock_age", lambda: oil(ForecastClock("productive")))
    rejects("invalid_clock_age", lambda: oil(productive(hydrocarbon_active_days=3)))


if __name__ == "__main__":
    run()
    print("Production clock analytic checks passed.")
