"""Independent synthetic controls for the installed experimental Arps API."""

import argparse
from datetime import date
from math import exp, fsum, isclose, log
from pathlib import Path
import sys
import sysconfig

import wellkit
from wellkit import WellkitError, decline


def close(got, expected, *, rel=3e-11, absolute=1e-12):
    if not isclose(got, expected, rel_tol=rel, abs_tol=absolute):
        raise AssertionError(f"{got!r} differs from {expected!r}")


def reject(code, call):
    try:
        call()
    except WellkitError as error:
        if error.code != code:
            raise AssertionError(f"{error.code!r} differs from {code!r}") from error
    else:
        raise AssertionError(f"expected {code}")


def rate(q, d, b, t):
    return q * (1 + b * d * t) ** (-1 / b) if b else q * exp(-d * t)


def integrate(fn, left, right):
    def simpson(panels):
        width = (right - left) / panels
        interior = fsum((4 if k % 2 else 2) * fn(left + k * width)
                        for k in range(1, panels))
        return width * (fn(left) + interior + fn(right)) / 3

    coarse, fine = simpson(2048), simpson(4096)
    close(coarse, fine)
    return fine


ORIGIN = date(2024, 2, 1)


def conversions():
    def convert(value, **options):
        explicit = dict(from_convention="nominal", to_convention="nominal", b=0,
                        from_unit="fraction", to_unit="fraction")
        return decline.convert_decline(value, **(explicit | options))

    specs = dict(from_period_days=1, to_period_days=30, b=2)
    expected = 100 * (1 - rate(1, 0.015, 2, 30))
    effective = convert(0.015, **specs, to_convention="secant", to_unit="percent")
    close(effective, expected)
    close(convert(effective, from_period_days=30, to_period_days=1,
                  from_convention="secant", from_unit="percent", b=2), 0.015)
    close(convert(effective, from_period_days=30, to_period_days=365.25,
                  from_convention="secant", from_unit="percent",
                  to_convention="tangent", b=2), 1 - exp(-0.015 * 365.25))
    close(convert(-0.01, from_period_days=1, to_period_days=40,
                  to_convention="secant", b=-2), 1 - rate(1, -0.01, -2, 40))
    close(convert(50, from_period_days=365.25, to_period_days=30.4375,
                  from_convention="tangent", from_unit="percent"), log(2) / 12)
    reject("invalid_effective", lambda: convert(
        1, from_period_days=1, to_period_days=1, from_convention="secant"))


def profile():
    cls = decline.ArpsProfile
    for b in (0, 0.25, 1, 1.0000001, 2.5):
        curve = cls(ORIGIN, 120, 0.03, b)
        q = lambda t: rate(120, 0.03, b, t)
        close(curve.rate_at_days(19.25), q(19.25))
        close(curve.volume_between_days(8.5, 39.25), integrate(q, 8.5, 39.25))
        close(curve.cumulative_at_days(39.25), integrate(q, 0, 39.25))
        close(curve.time_at_rate(q(19.25)), 19.25)
        diagnostic = curve.diagnostics_at_days(19.25)
        h = 0.001
        slope = (log(q(19.25 - h)) - log(q(19.25 + h))) / (2 * h)
        close(diagnostic.decline_per_day, slope, rel=1e-8)
        close(diagnostic.beta, 19.25 * diagnostic.decline_per_day)
        close(diagnostic.b, b)
        row = decline.forecast(curve, as_of=date(2024, 1, 31), months=1)[1]
        close(row.volume_bbl, integrate(q, 0, 29))
        close(row.rate_bbl_day, q(29))
    flat = cls(ORIGIN, 80, 0, 3)
    close(flat.cumulative_at_days(10), 800)
    assert flat.diagnostics_at_days(10).b is None
    reject("nonmonotone_rate", lambda: flat.time_at_rate(80))
    reject("invalid_time", lambda: flat.rate_at_days(float("nan")))


def transitions():
    cls, knot = decline.ArpsProfile, decline.ArpsTransition
    model = cls(ORIGIN, 140, 0.04, 2.2, transitions=(knot(12.5, 0.6),),
                terminal_decline_per_day=0.01)
    q1 = lambda t: rate(140, 0.04, 2.2, t)
    d2 = 0.04 / 2.1
    q2 = lambda t: rate(q1(12.5), d2, 0.6, t - 12.5)
    tail_start = 12.5 + (100 - 1 / d2) / 0.6
    q3 = lambda t: q2(tail_start) * exp(-0.01 * (t - tail_start))
    close(model.knots_days[2], tail_start)
    close(model.diagnostics_at_days(12.5).decline_per_day, d2)
    close(model.diagnostics_at_days(12.5).b, 0.6)
    close(model.diagnostics_at_days(model.knots_days[2]).b, 0)
    close(model.rate_at_days(114), q3(114))
    expected = (integrate(q1, 4, 12.5) + integrate(q2, 12.5, tail_start)
                + integrate(q3, tail_start, 114))
    close(model.volume_between_days(4, 114), expected)
    close(model.time_at_rate(q1(12.5)), 12.5)
    close(model.time_at_rate(q3(114)), 114)

    grow = lambda t: rate(20, -0.06, -0.8, t)
    bounded = cls(ORIGIN, 20, -0.06, -0.8, end_days=11)
    endpoint = bounded.rate_at_days(11)
    close(endpoint, grow(11))
    close(bounded.time_at_rate(endpoint), 11)
    reject("outside_profile", lambda: bounded.rate_at_days(12))
    model = cls(ORIGIN, 20, -0.06, -0.8,
                transitions=(knot(11, 1.2, decline_per_day=0.05),))
    shrink = lambda t: rate(grow(11), 0.05, 1.2, t - 11)
    close(model.rate_at_days(11), grow(11))
    close(model.diagnostics_at_days(11).decline_per_day, 0.05)
    close(model.volume_between_days(5, 29), integrate(grow, 5, 11) + integrate(shrink, 11, 29))
    reject("nonmonotone_rate", lambda: model.time_at_rate(25))


GROUPS = {"conversions": conversions, "profile": profile, "transitions": transitions}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("groups", nargs="*", metavar="GROUP", help=", ".join(GROUPS))
    groups = parser.parse_args().groups or GROUPS
    install_root = Path(sysconfig.get_path("purelib")).resolve()
    install_path = Path(wellkit.__file__).resolve()
    if not install_path.is_relative_to(install_root):
        raise SystemExit(f"expected wheel installation in {install_root}, observed {install_path}")
    print(f"Python {sys.version.split()[0]}, {install_path}")
    failures = 0
    for name in groups:
        if name not in GROUPS:
            parser.error(f"unknown group {name!r}")
        try:
            GROUPS[name]()
        except (AssertionError, AttributeError, WellkitError) as error:
            failures += 1
            print(f"{name}: FAIL ({error})")
        else:
            print(f"{name}: PASS")
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
