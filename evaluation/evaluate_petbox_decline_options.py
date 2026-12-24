"""Independent synthetic checks. Run with --petbox from an external source path."""

import argparse
from datetime import date
from math import e, exp, isclose, log
from pathlib import Path

from scipy.integrate import quad

import wellkit
from wellkit import decline


def near(actual, expected, tolerance=3e-8):
    assert isclose(actual, expected, rel_tol=tolerance, abs_tol=1e-12), (actual, expected)


def rejects(code, call, *args):
    try:
        call(*args)
    except wellkit.WellkitError as error:
        assert error.code == code, error.code
    else:
        raise AssertionError(f"expected {code}")


def arps(source=None):
    seg = decline.ArpsSegment
    curve = decline.ArpsProfile(
        date(2024, 1, 1), 100, -0.02, -0.5, end_days=70,
        segments=(seg(12.5, decline_per_day=0.013, b=0.7),
                  seg(31.25, q0_bbl_day=40, decline_per_day=0, b=0),
                  seg(40.5, q0_bbl_day=0),
                  seg(52.25, q0_bbl_day=80, decline_per_day=0.018, b=1.4)),
    )
    peak = 100 * (1 + .01 * 12.5) ** 2

    def expected(t):
        if t < 12.5:
            return 100 * (1 + .01 * t) ** 2
        if t < 31.25:
            return peak * (1 + .013 * .7 * (t - 12.5)) ** (-1 / .7)
        if t < 40.5:
            return 40
        if t < 52.25:
            return 0
        return 80 * (1 + .018 * 1.4 * (t - 52.25)) ** (-1 / 1.4)

    for t in (0, 12.49, 12.5, 14, 31.25, 40.5, 52.25, 65, 70):
        near(curve.rate_at_days(t), expected(t))
        knots = [k for k in (12.5, 31.25, 40.5, 52.25) if k < t]
        near(curve.cumulative_at_days(t), quad(expected, 0, t, points=knots)[0])
    assert curve.time_at_rate(curve.rate_at_days(12.5)) == 12.5
    assert curve.time_at_rate(80) == 52.25
    assert curve.time_at_rate(curve.rate_at_days(70)) == 70
    near(curve.time_at_rate(expected(65)), 65)
    rejects("ambiguous_rate", curve.time_at_rate, 115)
    rejects("flat_rate", curve.time_at_rate, 40)
    rejects("flat_rate", curve.time_at_rate, 0)
    rejects("unreachable_rate", curve.time_at_rate, 42)
    rejects("unreachable_rate", curve.time_at_rate, 135)
    d = .013 / (1 + .013 * .7 * 1.5)
    diag = curve.diagnostics_at_days(14)
    near(diag.decline_per_day, d)
    near(diag.beta, 14 * d)
    assert diag.b == .7 and curve.diagnostics_at_days(40.5).b is None

    if source:
        def annual(d, b):
            return 1 - (1 + b * d * 365.25) ** (-1 / b) if b else 1 - exp(-d * 365.25)

        other = source.GeneralizedHyperbolic(
            100, annual(-.02, -.5), -.5,
            segments=(source.HyperbolicSegment(12.5, D=annual(.013, .7), b=.7),
                      source.HyperbolicSegment(31.25, q=40, D=0, b=0),
                      source.HyperbolicSegment(40.5, q=0),
                      source.HyperbolicSegment(52.25, q=80, D=annual(.018, 1.4), b=1.4)),
        )
        ages = [0, 12.49, 12.5, 14, 31.25, 40.5, 52.25, 65, 70]
        for age, q, cumulative, d, beta in zip(
            ages, other.rate(ages), other.cum(ages), other.D(ages), other.beta(ages), strict=True,
        ):
            near(curve.rate_at_days(age), q)
            near(curve.cumulative_at_days(age), cumulative)
            diag = curve.diagnostics_at_days(age)
            near(diag.decline_per_day, d)
            near(diag.beta, beta)
        earlier = other.time_at_rate([expected(65)])[0]
        assert earlier < 0
        near(other.rate([earlier])[0], expected(65))
        first = other.time_at_rate([115.])[0]
        assert 0 < first < 12.5
        near(other.rate([first])[0], 115.)


def segmented(source=None):
    # Petbox moves these terminals or lowers their decline. Wellkit refuses them.
    for terminal, code in ((decline.THMHyperbolicTerminal(at_days=45.5, b=.2), "invalid_terminal"),
                           (decline.THMExponentialTerminal(annual_tangent=.9), "invalid_terminal_decline")):
        rejects(code, lambda terminal=terminal: decline.SegmentedTHM.from_annual_secant(
            q0_bbl_day=420, annual_secant=.72, initial_b=1.65, final_b=.7, telf_days=25, terminal=terminal))
    for final_b, style, setting in ((.7, "none", 0), (.7, "late", 365.25), (.7, "floor", .04),
                                     (0, "unreached", .04)):
        bi, telf, q0, annual = 1.65, 25, 420, .72
        d0 = ((1 - annual) ** -bi - 1) / (bi * 365.25)
        knots = [0, (e - 1) * telf, (e + 1) * telf]
        bs = [bi, bi - (bi - final_b) / e, final_b]
        terminal = None
        if style == "late":
            terminal = decline.THMHyperbolicTerminal(at_days=setting, b=.2)
            knots.append(setting)
            bs.append(.2)
        if style in ("floor", "unreached"):
            terminal = decline.THMExponentialTerminal(annual_tangent=setting)
            d3_inverse = 1 / d0 + bs[0] * knots[1] + bs[1] * (knots[2] - knots[1])
            if style == "floor":
                knots.append(knots[2] + (365.25 / -log(1 - setting) - d3_inverse) / final_b)
                bs.append(0)
        curve = decline.SegmentedTHM.from_annual_secant(
            q0_bbl_day=q0, annual_secant=annual, initial_b=bi, final_b=final_b,
            telf_days=telf, terminal=terminal,
        )
        assert len(curve.knots_days) == len(knots)
        for actual, expected in zip(curve.knots_days, knots, strict=True):
            near(actual, expected)

        def state(t):
            q, reciprocal = q0, 1 / d0
            for i, start in enumerate(knots):
                if t < start:
                    break
                width = min(t, knots[i+1]) - start if i + 1 < len(knots) else t - start
                b = bs[i]
                q *= (1 + b * width / reciprocal) ** (-1 / b) if b else exp(-width / reciprocal)
                reciprocal += b * width
            return q, 1 / reciprocal

        active = curve.knots_days[-1]
        times = sorted({0., 10.25, 130.5, 3000., *(v + s for v in knots[1:] for s in (-.01, 0, .01))})
        for t in times:
            q, d = state(t)
            near(curve.rate(t), q)
            near(curve.D(t), d)
            near(curve.beta(t), t * d)
            if t:
                near(curve.cumulative(t), quad(lambda day: state(day)[0], 0, t,
                                              points=[k for k in knots if k < t])[0])
        assert curve.b(active) == bs[-1]
        near(curve.volume(active - .25, active + .75),
             quad(lambda day: state(day)[0], active - .25, active + .75, points=[active])[0])
        if source:
            args = ((.2, setting / 365.25) if style == "late" else (setting, 0))
            other = source.THM(q0, annual, bi, final_b, telf, *args)
            for method in ("rate", "cum", "D", "beta", "b"):
                points = [t for t in times if all(abs(t-k) > 1e-8 for k in knots[1:])] if method == "b" else times
                ours = getattr(curve, "cumulative" if method == "cum" else method)
                for t, value in zip(points, getattr(other, method)(points), strict=True):
                    near(ours(t), value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--petbox", action="store_true")
    args = parser.parse_args()
    source = None
    if args.petbox:
        from petbox import dca as source
        print(f"Petbox source: {source.__file__}")
    print(f"Wellkit: {Path(wellkit.__file__).resolve()}")
    checks = [("P.arps", lambda: arps(source)), ("P.thm curve", lambda: segmented(source))]
    failures = []
    for label, check in checks:
        try:
            check()
        except Exception as exc:
            failures.append((label, exc))
            print(f"FAIL {label}: {type(exc).__name__}: {exc}")
        else:
            print(f"PASS {label}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
