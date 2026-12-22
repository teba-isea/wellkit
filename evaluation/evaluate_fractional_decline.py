"""Independent synthetic expectations for an installed Wellkit wheel."""

from datetime import date, timedelta
from decimal import Decimal, localcontext
from math import exp, factorial, isclose, nextafter
from pathlib import Path

import wellkit
from wellkit import WellkitError, decline
from wellkit.serialize import dumps, loads


ORIGIN = date(2024, 2, 1)


def close(actual, expected, rel=3e-10):
    assert isclose(actual, float(expected), rel_tol=rel, abs_tol=0), (actual, expected)


def rejects(code, fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except WellkitError as error:
        assert error.code == code, (error.code, code)
    else:
        raise AssertionError(f"{fn} accepted arguments expected to raise {code}")


def power_series(q0, coefficient, linear, n, t):
    # Integrate the product of the two exponential Taylor series term by term.
    # Inputs here keep both dimensionless arguments below one.
    power = -coefficient * t**n
    constant = -linear * t
    return q0 * t * sum(
        power**j * (constant**k if k else 1) / (factorial(j) * factorial(k) * (1 + n*j + k))
        for j in range(28) for k in range(28)
    )


def se_half(q0, tau, t):
    x = (t / tau).sqrt()
    return 2 * q0 * tau * (1 - (1 + x) * (-x).exp())


def duong_ref(q1, a, m, t):
    factor = (a * (t**(1-m) - 1) / (1-m)).exp()
    return q1 * factor / t**m, q1 * factor / a


def check_power():
    model = decline.PLE(ORIGIN, 80, .18, .012, .4)
    q0, c, linear, n = map(Decimal, ("80", ".18", ".012", ".4"))
    assert hasattr(model, "rate_at_age"), "base lacks PLE.rate_at_age"
    for left, middle, right in ((0, 2.375, 7.75), (2.375, 5.125, 11.5)):
        start, stop = Decimal(left), Decimal(right)
        close(model.rate_at_age(right), q0 * (-c*stop**n - linear*stop).exp())
        cumulative = power_series(q0, c, linear, n, stop)
        close(model.cumulative_at_age(right), cumulative)
        expected = cumulative if not left else cumulative - power_series(q0, c, linear, n, start)
        close(model.volume_between_ages(left, right), expected)
        close(model.volume_between_ages(left, middle) + model.volume_between_ages(middle, right),
              expected)
    close(decline.PLE.from_loss_ratio(anchor=ORIGIN, q0_bbl_day=80, d1_per_day_n=.072,
                                     d_infinity_per_day=.012, n=.4).rate_at_age(7.75),
          model.rate_at_age(7.75))
    rejects("numeric_range", decline.PLE.from_loss_ratio, anchor=ORIGIN, q0_bbl_day=80,
            d1_per_day_n=1e308, d_infinity_per_day=.012, n=.4)

    se = decline.SEPD.from_power_coefficient(anchor=ORIGIN, q0_bbl_day=80,
                                            coefficient_per_day_n=.25, n=.5)
    ple = decline.PLE(ORIGIN, 80, .25, 0, .5)
    assert se.tau_days == 16
    for start, stop in ((0, 7.875), (16, 41.25), (4e6, nextafter(4e6, float("inf")))):
        first, last = map(Decimal, (start, stop))
        # The direct primitive differences here need guard digits in the late case.
        x, y = (first / 16).sqrt(), (last / 16).sqrt()
        expected = 2560 * ((1 + x) * (-x).exp() - (1 + y) * (-y).exp())
        for curve in (se, ple):
            close(curve.volume_between_ages(start, stop), expected)
            close(curve.cumulative_at_age(stop), se_half(Decimal(80), Decimal(16), last))
    for model in (decline.PLE(ORIGIN, 80, .01, .02, 1),
                  decline.PLE(ORIGIN, 80, 0, .03, .5),
                  decline.SEPD(ORIGIN, 80, 1/.03, 1)):
        close(model.cumulative_at_age(12.5), 80 * (1 - exp(-.03 * 12.5)) / .03)
    close(decline.PLE(ORIGIN, 80, 0, 0, .5).volume_between_ages(.125, 1.25), 90)

    small_n = 1e-8
    for curve in (decline.PLE(ORIGIN, 80, .95, 0, small_n),
                  decline.SEPD(ORIGIN, 80, 25, small_n)):
        coeff = .95 if isinstance(curve, decline.PLE) else 25**-small_n
        expected = power_series(Decimal(80), Decimal(coeff), Decimal(0), Decimal(small_n),
                                Decimal("29.5"))
        close(curve.cumulative_at_age(29.5), expected)
        rejects("numeric_range", curve.volume, ORIGIN, ORIGIN + timedelta(days=30))

    for curve in (decline.PLE(ORIGIN, 80, 1, 0, .5), decline.SEPD(ORIGIN, 80, 1, .5)):
        right = ORIGIN + timedelta(days=700**2)
        close(curve.volume(ORIGIN, right), 160)
        rejects("numeric_range", curve.volume, ORIGIN, right + timedelta(days=1))
        close(curve.cumulative_at_age(701**2), 160)
        assert curve.rate_at_age(0) == 80

    extreme = decline.SEPD(ORIGIN, 1e305, 1e-310, .5)
    close(extreme.cumulative_at_age(3.25), 2e-5)
    wide = decline.PLE(ORIGIN, 1e308, 1e308, 1e308, 1)
    close(wide.cumulative_at_age(2.5), .5)
    rejects("numeric_range", decline.PLE(ORIGIN, 1e308, 0, 0, .5).cumulative_at_age, 2)


def check_duong():
    q1, a, m = map(Decimal, ("80", "1.5", "1.25"))
    day_one = decline.Duong.from_day_one(origin=ORIGIN, q1_bbl_day=80, a=1.5, m=1.25)
    assert day_one.anchor == ORIGIN + timedelta(days=1)
    assert day_one.rate_at_age(1) == 80
    close(day_one.cumulative_at_age(1), q1/a)
    for left, split, right in (
        (0, .25, 1.125), (.5, 1.125, 29.625),
        (1e12, 1e12 + .0005, 1e12 + .001),
    ):
        stop_rate, stop_cumulative = duong_ref(q1, a, m, Decimal(right))
        start_cumulative = duong_ref(q1, a, m, Decimal(left))[1] if left else 0
        volume = stop_cumulative - start_cumulative
        close(day_one.rate_at_age(right), stop_rate)
        close(day_one.cumulative_at_age(right), stop_cumulative)
        close(day_one.volume_between_ages(left, right), volume)
        close(day_one.volume_between_ages(left, split) +
              day_one.volume_between_ages(split, right), volume)
    anchor = ORIGIN + timedelta(days=30)
    later = decline.Duong(ORIGIN, anchor, day_one.rate_at_age(30), 1.5, 1.25)
    close(later.rate_at_age(.5), day_one.rate_at_age(.5))
    close(later.cumulative_at_age(31.25), day_one.cumulative_at_age(31.25))
    rejects("before_anchor", later.rate, ORIGIN + timedelta(days=29))
    rejects("invalid_time", later.rate_at_age, 0)
    rejects("calendar_domain", decline.Duong.from_day_one, origin=date.max,
            q1_bbl_day=80, a=1.5, m=1.25)

    almost_one = nextafter(1.0, 2.0)
    near = decline.Duong(ORIGIN, anchor, 80, .4, almost_one)
    close(near.rate_at_age(60), 80 * 2**(-.6))
    close(near.volume_between_ages(30, 60), 80 * 30 * (2**.4 - 1) / .4)
    tiny = decline.Duong(ORIGIN, anchor, 80, 1e-310, 2)
    close(tiny.volume_between_ages(.5, .75), 80 * 30**2 * (1/.5 - 1/.75))
    rejects("numeric_range", tiny.cumulative_at_age, 30)

    # A very large rate multiplier is offset by the small day-one rate.
    growth = decline.Duong.from_day_one(origin=ORIGIN, q1_bbl_day=1e-300, a=1500, m=2)
    rate, cumulative = duong_ref(Decimal(1e-300), Decimal(1500), Decimal(2), Decimal(2))
    close(growth.rate_at_age(2), rate)
    close(growth.cumulative_at_age(2), cumulative)
    close(growth.volume_between_ages(1, 2), cumulative)
    rejects("numeric_range", growth.rate_at_age, 30)


def check_compatibility():
    for model, anchor_age in (
        (decline.PLE(ORIGIN, 80, .18, .012, .4), 0),
        (decline.SEPD(ORIGIN, 80, 16, .5), 0),
        (decline.Duong(ORIGIN - timedelta(days=30), ORIGIN, 80, 1.5, 1.25), 30),
    ):
        assert loads(dumps(model)) == model
        assert model.cumulative_at_age(0) == 0
        rows = decline.forecast(model, as_of=ORIGIN - timedelta(days=1), months=1)
        assert rows[0].volume_bbl == rows[0].cumulative_bbl == 0
        close(rows[1].volume_bbl, model.volume_between_ages(anchor_age, anchor_age + 29))
        close(model.rate(ORIGIN + timedelta(days=29)), model.rate_at_age(anchor_age + 29))
        for invalid in (-1, float("inf"), float("nan"), True, "1", 10**400):
            rejects("invalid_time", model.rate_at_age, invalid)
            rejects("invalid_time", model.cumulative_at_age, invalid)
            rejects("invalid_time", model.volume_between_ages, 0, invalid)
        for start, stop in ((1.25, 1.25), (2.5, 1.25)):
            rejects("invalid_interval", model.volume_between_ages, start, stop)


if __name__ == "__main__":
    path = Path(wellkit.__file__).resolve()
    assert "site-packages" in path.parts, path
    print(f"Installed Wellkit: {path}", flush=True)
    with localcontext() as ctx:
        ctx.prec = 80
        check_power()
        check_duong()
        check_compatibility()
    print("Fractional-age decline checks passed")
