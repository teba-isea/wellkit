"""Published and independent cases of the decline curves and options made stable together.

Printed values come from specs/cases/decline-promotion.json. The other expectations are written
here from the equations of the sources, without code of the library. To read all 200 rows of the
THM author's workbook, which Wellkit does not distribute, download it and pass its path:

    uv run --with openpyxl python evaluation/evaluate_decline_promotion.py --workbook "THM Examples.xlsm"
"""

import argparse
import hashlib
import json
import warnings
from datetime import date, timedelta
from decimal import Decimal, localcontext
from itertools import product
from math import erfc, exp, expm1, inf, isclose, log, pi, sqrt
from pathlib import Path

from wellkit import ExperimentalWarning

warnings.filterwarnings("error", category=ExperimentalWarning)

from wellkit import call, decline, dumps, from_dict, loads, to_dict  # noqa: E402
from wellkit.production_clock import MonthlyReport  # noqa: E402

CASES = json.loads((Path(__file__).resolve().parents[1] / "specs/cases/decline-promotion.json")
                   .read_text(encoding="utf-8"))
YEAR = 365.25
START = date(2024, 1, 1)


def close(actual, expected, relative=0.0, absolute=0.0):
    assert isclose(actual, expected, rel_tol=relative, abs_tol=absolute), (actual, expected)


def saved(record):
    """The record after a trip through JSON, which must not change it."""
    assert loads(dumps(record)) == record
    return record


def by_call(operation, **arguments):
    """Run a stable operation from Python and through JSON, and return the common result."""
    request = {key: value if type(value) in (int, float) else to_dict(value)
               for key, value in arguments.items()}
    reply = call(operation, json.loads(json.dumps(request)))
    assert reply["ok"], reply
    direct = getattr(decline, operation.partition(".")[2])(**arguments)
    assert from_dict(reply["result"]) == direct
    return saved(direct)


def exact_thm(days, *, q0, annual_secant, bs, telf, terminal_days, terminal_b):
    """Rate and cumulative of the four Arps segments in 40-digit decimals.

    Knots 0, (e-1) telf and (e+1) telf with exponents bi, bi-(bi-bf)/e and bf, then the
    terminal exponent. Each segment takes the rate and nominal decline where the last one ends.
    """
    with localcontext(prec=40):
        e, telf, days = Decimal(1).exp(), Decimal(telf), Decimal(days)
        first, last = map(Decimal, map(str, bs))
        decline_ = ((1 - Decimal(str(annual_secant)))**-first - 1) / (first * Decimal("365.25"))
        starts = (Decimal(0), (e - 1) * telf, (e + 1) * telf, Decimal(terminal_days), None)
        exponents = first, first - (first - last) / e, last, Decimal(str(terminal_b))
        rate, volume = Decimal(q0), Decimal(0)
        for start, stop, b in zip(starts, starts[1:], exponents, strict=False):
            width = (days if stop is None else min(days, stop)) - start
            growth = 1 + b * decline_ * width
            after = rate * (growth**(-1 / b) if b else (-decline_ * width).exp())
            if b == 0:
                volume += (rate - after) / decline_
            elif b == 1:
                volume += rate / decline_ * growth.ln()
            else:
                volume += rate / (decline_ * (1 - b)) * (1 - growth**(1 - 1 / b))
            rate, decline_ = after, decline_ / growth
            if stop is None or days <= stop:
                return rate, volume


def check_thm(workbook=None):
    case = CASES["thm_workbook"]
    rows = case["rows"]
    if workbook:
        from openpyxl import load_workbook

        assert hashlib.sha256(Path(workbook).read_bytes()).hexdigest() == case["sha256"]
        sheet = load_workbook(workbook, data_only=True).worksheets[0]
        rows = [[sheet.cell(row, column).value for column in (3, 4, 7)] for row in range(33, 233)]
        assert [row for row in rows if row in case["rows"]] == case["rows"]
    terminal_days = case["terminal_years"] * YEAR
    curve = saved(decline.SegmentedTHM.from_annual_secant(
        q0_bbl_day=case["q0_bbl_day"], annual_secant=case["annual_secant"],
        initial_b=case["initial_b"], final_b=case["final_b"], telf_days=case["telf_days"],
        terminal=decline.THMHyperbolicTerminal(at_days=terminal_days, b=case["terminal_b"])))
    assert curve.knots_days[-1] == terminal_days
    worst = {"workbook": 0.0, "decimal": 0.0}
    for days, rate, thousand_bbl in rows:
        ours = curve.rate(days), curve.cumulative(days)
        exact = exact_thm(days, q0=case["q0_bbl_day"], annual_secant=case["annual_secant"],
                          bs=(case["initial_b"], case["final_b"]), telf=case["telf_days"],
                          terminal_days=terminal_days, terminal_b=case["terminal_b"])
        for own, theirs, reference in zip(ours, (rate, 1000 * thousand_bbl), exact, strict=True):
            for name, value in (("workbook", theirs), ("decimal", float(reference))):
                worst[name] = max(worst[name], abs(own / value - 1))
    assert max(worst.values()) <= case["relative_tolerance"], worst
    print(f"SegmentedTHM, {len(rows)} rows: largest relative difference {worst['workbook']:.1e} from "
          f"the author's workbook, {worst['decimal']:.1e} from 40-digit decimals")


def life(curve, limit):
    """Days until the curve reaches a rate, by bisection."""
    low, high = 0.0, 500 * YEAR
    for _ in range(200):
        middle = (low + high) / 2
        low, high = (middle, high) if curve.rate(middle) > limit else (low, middle)
    return low


def check_terminals():
    """With equal exponents the three THM segments are one Arps curve, as in the printed cases."""
    case = CASES["terminal_by_age"]
    curve = saved(decline.SegmentedTHM(
        q0_bbl_day=case["q0_bbl_day"], decline_per_day=case["decline_per_year"] / YEAR,
        initial_b=case["b"], final_b=case["b"], telf_days=30,
        terminal=decline.THMHyperbolicTerminal(at_days=case["terminal_years"] * YEAR,
                                               b=case["terminal_b"])))
    close(curve.rate(case["terminal_years"] * YEAR), case["rate_at_terminal_bbl_day"],
          absolute=case["rate_rounding"])
    close(curve.cumulative(life(curve, case["limit_bbl_day"])), case["eur_bbl"],
          absolute=case["eur_rounding"])

    case = CASES["terminal_by_decline"]
    for b, switch_years, eur, years in case["rows"]:
        curve = saved(decline.SegmentedTHM(
            q0_bbl_day=case["q0_bbl_day"], decline_per_day=case["decline_per_year"] / YEAR,
            initial_b=b, final_b=b, telf_days=30,
            terminal=decline.THMExponentialTerminal(annual_tangent=case["annual_tangent"])))
        end = life(curve, case["limit_bbl_day"])
        close(curve.knots_days[-1] / YEAR, switch_years, absolute=case["years_rounding"])
        close(end / YEAR, years, absolute=case["years_rounding"])
        close(curve.cumulative(end) / 1e6, eur, absolute=case["eur_rounding_mmbbl"])
        # After the switch the rate falls by the declared fraction each year.
        close(1 - curve.rate(end + YEAR) / curve.rate(end), case["annual_tangent"], relative=1e-12)


def check_duong():
    case = CASES["duong_table_2"]
    half, widest = case["rounding"], 0.0
    for _, _, a, m, q1, printed in case["rows"]:
        def monthly(a, m, q1):
            curve = decline.Duong.from_day_one(origin=START, q1_bbl_day=1000 * q1, a=a, m=m)
            volume = curve.cumulative_at_age(90)
            close(curve.volume_between_ages(0, 90), volume, relative=1e-15)
            # Duong's equation 1, q / Gp = a t^-m, ties the rate to the same volume.
            close(curve.rate_at_age(90) / volume, a * 90**-m, relative=1e-13)
            close(curve.volume_between_ages(0.5, 90) + curve.cumulative_at_age(0.5), volume, relative=1e-13)
            return volume / 3e6

        corners = [monthly(a + i * half, m + j * half, q1 + k * half)
                   for i, j, k in product((-1, 1), repeat=3)]
        assert min(corners) - half <= printed <= max(corners) + half, (printed, corners)
        widest = max(widest, abs(monthly(a, m, q1) / printed - 1))
    print(f"Duong Table 2: six curves inside the rounding of the printed inputs, "
          f"at most {100 * widest:.1f} % from the printed volume")


def square_root_volume(rate_scale, linear, power, days):
    """Integral of exp(-linear t - power sqrt(t)) from 0, by completing the square in sqrt(t)."""
    root, shift = sqrt(linear), power / (2 * sqrt(linear))
    gauss = sqrt(pi) / (2 * root) * exp(shift**2) * (erfc(shift) - erfc(root * sqrt(days) + shift))
    return rate_scale / linear * (-expm1(-linear * days - power * sqrt(days)) - power * gauss)


def check_exponentials():
    case = CASES["weibull"]
    tau, n = 1 / case["alpha_per_day"], case["beta"]
    age = case["age_days"]
    for curve in (decline.SEPD(START, 1, tau, n), decline.PLE(START, 1, tau**-n, 0, n)):
        close(curve.rate_at_age(age), case["survival"], absolute=case["survival_rounding"])
        far = 600 * tau  # The tail beyond is under 1e-9 of the total.
        close(curve.cumulative_at_age(far), case["mean_days"], relative=1e-9)
        for start, stop in ((0, 6000), (6000, 8000), (8000, 8000.25)):
            def tail(t):
                return 2 * tau * (1 + sqrt(t / tau)) * exp(-sqrt(t / tau))
            close(curve.volume_between_ages(start, stop), tail(start) - tail(stop), relative=2e-11)

    # PLE with its constant term. No source prints one, so the checks are exact limits and the
    # closed form for n = 1/2.
    worst = 0.0
    for linear, power, days in product((1e-3, 3e-3, 1e-2), (0.02, 0.1, 0.3), (0.5, 30.25, 1000, 9000)):
        curve = decline.PLE(START, 700, power, linear, 0.5)
        expected = square_root_volume(700, linear, power, days)
        worst = max(worst, abs(curve.cumulative_at_age(days) / expected - 1))
        close(curve.rate_at_age(days), 700 * exp(-linear * days - power * sqrt(days)), relative=1e-13)
    assert worst < 1e-10, worst
    for days in (0.5, 400, 5000):
        exponential = 700 * -expm1(-0.004 * days) / 0.004
        close(decline.PLE(START, 700, 0, 0.004, 0.3).cumulative_at_age(days), exponential, relative=1e-13)
        close(decline.PLE(START, 700, 0.003, 0.001, 1).cumulative_at_age(days), exponential, relative=1e-13)
        close(decline.PLE(START, 700, 0.09, 1e-15, 0.6).cumulative_at_age(days),
              decline.PLE(START, 700, 0.09, 0, 0.6).cumulative_at_age(days), relative=1e-10)
    print(f"PLE with a constant term: at most {worst:.1e} from the closed form at n = 1/2")


def month(index):
    return date(2024 + index // 12, index % 12 + 1, 1)


def check_transformed_soft_l1():
    """Against SciPy's own soft_l1 loss on the straight line that the transform makes."""
    import numpy as np
    from scipy.optimize import least_squares

    scale, worst = 0.05, 0.0
    for b, weighted in product((0, 0.5, 1), (False, True)):
        days = [(month(i + 1) - month(i)).days for i in range(14)]
        ages = [sum(days[:i]) + days[i] / 2 for i in range(14)]
        rates = [600 * (exp(-0.004 * t) if not b else (1 + b * 0.004 * t)**(-1 / b))
                 * (1 + 0.03 * (-1)**i) * (2.5 if i in (4, 9) else 1) for i, t in enumerate(ages)]
        reports = [MonthlyReport(month(i), month(i + 1), month(i + 1), rates[i] * days[i], days[i])
                   for i in range(14)]
        weights = [(month(i), 1.0 + (i % 3)) for i in range(14)] if weighted else None
        arguments = dict(reports=reports, history_start=month(0), cutoff=month(14), b=b, weights=weights)
        fit = by_call("decline.fit_monthly_rate_window", **arguments,
                      options=decline.TransformedRateOptions(
                          rate_bounds_bbl_day=(1, 1e5), decline_bounds_per_day=(0, 1), method="soft_l1",
                          transform_scale=scale, loss_scale_bbl_day=5))
        assert (fit.status, fit.active_constraints) == ("solved", ())

        middle = float(np.median(rates))
        logs = np.log(np.array(rates) / middle)
        z, t = (-np.expm1(-b * logs) / b if b else logs), np.array(ages) / 400
        w = np.array([pair[1] for pair in weights] if weights else [1.0] * 14)
        # A whole-number weight is a repeated month, so SciPy needs no weights of its own.
        z, t = np.repeat(z, w.astype(int)), np.repeat(t, w.astype(int))
        best = least_squares(lambda p: p[0] - p[1] * t - z, (0.0, 1.0), loss="soft_l1", f_scale=scale,
                             xtol=1e-15, ftol=1e-15, gtol=1e-15)
        alpha, beta = best.x[0], best.x[1] / 400
        vertex = 1 - b * alpha
        q0 = middle * (vertex**(-1 / b) if b else exp(alpha))
        # The library's reference is the median of the used months, which the weights do not move.
        worst = max(worst, abs(fit.model.q0_bbl_day / q0 - 1), abs(fit.model.decline_per_day * vertex / beta - 1))
        close(fit.loss, 2 * best.cost, relative=1e-9)
        ordinary = decline.fit_monthly_rate_window(**arguments, options=decline.TransformedRateOptions(
            rate_bounds_bbl_day=(1, 1e5), decline_bounds_per_day=(0, 1), method="ordinary"))
        # Two months were multiplied by 2.5. The robust fit has to stay closer to the true rate.
        assert abs(fit.model.q0_bbl_day / 600 - 1) < abs(ordinary.model.q0_bbl_day / 600 - 1)
    assert worst < 1e-6, worst
    print(f"transformed soft_l1 with b fixed: at most {worst:.1e} from SciPy's optimum")


def check_eur_sensitivity():
    """The robust fit of each b is that of fit_rate_time, and the tail its closed form."""
    points = [decline.RatePoint(START + timedelta(days=day), 160 / (1 + 0.006 * day)**2
                                * (3 if day in (17, 101) else 1))
              for day in (0, 3, 9, 17, 31, 49, 60, 74, 101, 122, 150)]
    as_of, limit, history = START + timedelta(days=160), 5, 13000
    options = decline.RateTimeOptions(rate_bounds_bbl_day=(1, 600), decline_bounds_per_day=(0, 0.2),
                                      method="soft_l1", loss_scale_bbl_day=2)
    result = by_call("decline.eur_sensitivity", points=points, start=START, stop=as_of,
                     b_scenarios=(0, 0.4, 0.5, 1), as_of=as_of, historical_bbl=history,
                     minimum_rate_bbl_day=limit, options=options)
    for row in result.scenarios:
        model = decline.fit_rate_time(points, options, origin=START, start=START, stop=as_of, b=row.b).model
        fitted = row.fit.model
        assert (fitted.decline_per_day, fitted.b) == (model.decline_per_day, model.b)
        b, d = model.b, model.decline_per_day
        rate = model.q0_bbl_day * (exp(-160 * d) if not b else (1 + 160 * b * d)**(-1 / b))
        now = d / (1 + 160 * b * d)
        remaining = ((rate - limit) / now if not b else rate / now * log(rate / limit) if b == 1 else
                     rate**b / ((1 - b) * now) * (rate**(1 - b) - limit**(1 - b)))
        close(row.eur_bbl, history + remaining, relative=1e-9)
    # The rates that were not multiplied follow b = 0.5 exactly, and the robust loss finds them.
    true = result.scenarios[2].fit.model
    close(true.q0_bbl_day, 160, relative=0.02)
    assert result.eur_max_bbl < inf


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbook", help="path of THM Examples.xlsm")
    check_thm(parser.parse_args().workbook)
    check_terminals()
    check_duong()
    check_exponentials()
    check_transformed_soft_l1()
    check_eur_sensitivity()


if __name__ == "__main__":
    main()
