"""Independent synthetic checks. Run with --petbox from an external source path."""

import argparse
from datetime import date
from math import e, exp, isclose, log, nextafter
from pathlib import Path

from scipy.integrate import quad, solve_ivp
from scipy.optimize import brentq

import wellkit
from wellkit import decline, production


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


def smooth(source=None):
    for mode in ("none", "hyperbolic", "floor", "never"):
        bi, bf, telf, annual, q0 = 1.7, .65, 38., .74, 540.
        if mode == "never":
            bf = 0.
        d0 = ((1 - annual) ** -bi - 1) / (bi * 365.25)
        c = exp(.5772156649015329) / (1.5 * telf)

        def b(t):
            return bi - (bi - bf) * exp(-exp(c * (2.5 * telf - t)))

        def integrate(lo, hi, initial, exponent):
            def rhs(t, y):
                reciprocal, logq, _ = y
                return exponent(t), -1 / reciprocal, exp(logq)
            solution = solve_ivp(rhs, (lo, hi), initial, method="DOP853",
                                 dense_output=True, rtol=2e-12, atol=1e-12)
            assert solution.success
            return solution.sol

        initial = (1 / d0, log(q0), 0)
        transient = integrate(0, 2400, initial, b)
        if mode == "hyperbolic":
            knot, terminal_b = 120.25, .2
            term = decline.THMHyperbolicTerminal(at_days=knot, b=terminal_b)
            source_args = (terminal_b, knot / 365.25)
        elif mode in ("floor", "never"):
            sec = .24 if mode == "floor" else .01
            floor = -log(1 - sec) / 365.25
            knot = brentq(lambda t: transient(t)[0] - 1/floor, 0, 2400) if mode == "floor" else None
            terminal_b = 0.
            term = decline.THMExponentialTerminal(annual_tangent=sec)
            source_args = (sec, 0.)
        else:
            knot = term = None
            source_args = (0., 0.)
        if knot is not None:
            tail = integrate(knot, 2400, transient(knot), lambda t: terminal_b)
        curve = decline.SmoothTHM.from_annual_secant(
            q0_bbl_day=q0, annual_secant=annual, initial_b=bi, final_b=bf,
            telf_days=telf, terminal=term,
        )
        if knot is None:
            assert curve.terminal_start_days is None
        else:
            near(curve.terminal_start_days, knot)
            assert curve.b(curve.terminal_start_days) == terminal_b
            assert curve.b(nextafter(curve.terminal_start_days, 0)) > terminal_b
        ages = sorted({0., 1.25, 75., 160., 360., 2100.,
                       *((knot - .05, knot + .05) if knot is not None else ())})
        for t in ages:
            after = knot is not None and t >= knot
            reciprocal, logq, cum = (tail if after else transient)(t)
            for method, val in (("rate", exp(logq)), ("D", 1/reciprocal),
                                ("beta", t/reciprocal), ("b", terminal_b if after else b(t)),
                                ("cumulative", cum)):
                near(getattr(curve, method)(t), val)
        if knot is not None:
            s, t = knot - 1.25, knot + 15.5
            near(curve.volume(s, t), tail(t)[2] - transient(s)[2])
        else:
            s, t = 20.25, 150.75
        if source:
            other = source.THM(q0, annual, bi, bf, telf, *source_args)
            for method, ref in (("rate", "rate"), ("cumulative", "cum"),
                                ("D", "D"), ("beta", "beta"), ("b", "b")):
                options = {"n_grid": 30000} if ref in ("rate", "cum") else {}
                for t, value in zip(ages, getattr(other, f"transient_{ref}")(ages, **options), strict=True):
                    near(getattr(curve, method)(t), value, 2e-6 if options else 3e-8)
            values = other.transient_cum([s, t], n_grid=30000)
            near(curve.volume(s, t), values[1] - values[0], 2e-6)


def gaps():
    months = (date(2024, 1, 1), date(2024, 2, 1), date(2024, 4, 1),
              date(2024, 5, 1), date(2024, 7, 1), date(2024, 8, 1))
    days = (31, 29, 30, 31, 31, 31)
    ages = tuple((m - months[0]).days + (n - days[0]) / 2 for m, n in zip(months, days, strict=True))
    q0, annual, b, telf = 430., .76, .85, 28.
    boundaries = (0., (e - 1) * telf, (e + 1) * telf)
    bs = (2., 2 - (2 - b) / e, b)

    def rate(t):
        q, reciprocal = q0, 2 * 365.25 / ((1 - annual)**-2 - 1)
        for i, (start, exponent) in enumerate(zip(boundaries, bs, strict=True)):
            if start >= t:
                break
            width = min(t, boundaries[i+1]) - start if i < 2 else t - start
            q *= (1 + exponent * width / reciprocal) ** (-1 / exponent)
            reciprocal += exponent * width
        return q

    history = tuple(decline.MonthlyVolume(m, rate(t) * n) for m, n, t in zip(months, days, ages, strict=True))
    opts = dict(q0_bounds_bbl_day=(350, 500), annual_secant_bounds=(.65, .85),
                final_b_bounds=(.6, 1.4), telf_bounds_days=(20, 42))
    wf = production.forecast_monthly_modular
    kwargs = dict(as_of=date(2024, 9, 30), months=1)
    for model in (production.MonthlyTHM(**opts), production.THMRecipeP(seed=0, perturbation_stddev=0)):
        rejects("missing_month", lambda: wf(history, model, **kwargs))
    result = wf(history, production.MonthlyTHM(**opts, gaps="skip"), **kwargs)
    assert result.used_months == months and result.midpoint_days == ages and result.zero_months == ()
    assert result.fit.cost < 1e-12, result.fit
    a = (date(2024, 10, 1) - months[0]).days - 15.5
    near(result.forecast[0].volume_bbl, quad(rate, a, a + 31)[0], 5e-8)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--petbox", action="store_true")
    args = parser.parse_args()
    source = None
    if args.petbox:
        from petbox import dca as source
        print(f"Petbox source: {source.__file__}")
    print(f"Wellkit: {Path(wellkit.__file__).resolve()}")
    checks = [("P.arps", lambda: arps(source)), ("P.thm curve", lambda: segmented(source)),
              ("P.thm gaps", gaps), ("P.smooth", lambda: smooth(source))]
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
