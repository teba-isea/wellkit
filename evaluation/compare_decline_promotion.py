"""Compare the decline curves made stable together with open libraries on the same published cases.

Run it in an environment that has Wellkit and the other libraries, which Wellkit does not depend on:

    uv run --python 3.12 --with petbox-dca==2.3.1 --with pyrestoolbox==3.10.3 \
        --with decline-curve==0.7.0 python evaluation/compare_decline_promotion.py

pyResToolbox is GPL-3.0 and is only imported here. Each column is one library, "-" where it has no
such calculation. The printed values are the reference, not Wellkit.
"""

import json
import sys
from datetime import date, timedelta
from math import erfc, exp, expm1, inf, log1p, pi, sqrt
from pathlib import Path

import numpy as np
from decline_curve import decline_variants as dc
from decline_curve.fitting import FitSpec, RobustLeastSquaresFitter
from decline_curve.models import PLEParams, SEPDParams
from decline_curve.models_arps import HyperbolicArps
from petbox import dca as petbox
from pyrestoolbox import dca as prt
from scipy.optimize import brentq

from wellkit import decline

CASES = json.loads((Path(__file__).resolve().parents[1] / "specs/cases/decline-promotion.json")
                   .read_text(encoding="utf-8"))
YEAR = 365.25
START = date(2024, 1, 1)
NAMES = ("printed", "Wellkit", "petbox-dca", "pyResToolbox", "decline-curve")


def at(function, day):
    return float(function(np.array([float(day)]))[0])


def show(label, *values, digits=4):
    print(f"  {label:32}", *(f"{'-' if v is None else format(v, f'.{digits}f'):>14}" for v in values))


def heading(title):
    print(f"\n{title}\n  {'':32}", *(f"{name:>14}" for name in NAMES))


def duong():
    heading("Duong 2011, Table 2: volume of the first 90 days / 3, million m3")
    for well, percentile, a, m, q1, printed in CASES["duong_table_2"]["rows"]:
        curve = decline.Duong.from_day_one(origin=START, q1_bbl_day=1000 * q1, a=a, m=m)
        show(f"{well} {percentile}", printed, curve.cumulative_at_age(90) / 3e6,
             at(petbox.Duong(1000 * q1, a, m).cum, 90) / 3e6,
             prt.duong_cum(1000 * q1, a, m, 90) / 3e6, None)


def exponentials():
    case = CASES["weibull"]
    tau, n = 1 / case["alpha_per_day"], case["beta"]
    curve = decline.SEPD(anchor=START, q0_bbl_day=1, tau_days=tau, n=n)
    other = petbox.SE(1.0, tau, n)
    ours = SEPDParams(qi=1.0, tau=tau, n=n)
    heading("HELM Workbook 46, Example 4, as SEPD")
    show("rate / q0 at 8000 days", case["survival"], curve.rate_at_age(case["age_days"]),
         at(other.rate, case["age_days"]), None,
         float(dc.predict_sepd(np.array([float(case["age_days"])]), ours)[0]))
    show("volume / q0 to 1e8 days", case["mean_days"], curve.cumulative_at_age(1e8),
         at(other.cum, 1e8), None, dc.eur_sepd(ours))

    q0, linear, power, days = 1000.0, 1e-3, 0.05, 3650.0
    root, shift = sqrt(linear), power / (2 * sqrt(linear))
    gauss = sqrt(pi) / (2 * root) * exp(shift**2) * (erfc(shift) - erfc(root * sqrt(days) + shift))
    exact = q0 / linear * (-expm1(-linear * days - power * sqrt(days)) - power * gauss)
    ple = decline.PLE(anchor=START, q0_bbl_day=q0, d_hat_per_day_n=power, d_infinity_per_day=linear, n=0.5)
    # decline-curve writes the power term as (D1 - Dinf) / n.
    theirs = PLEParams(qi=q0, D_inf=linear, D1=power * 0.5 + linear, n=0.5)
    print("\nPLE with a constant term, n = 1/2. The reference is the closed form, not a printed value")
    show("rate at 3650 days", q0 * exp(-linear * days - power * sqrt(days)), ple.rate_at_age(days),
         at(petbox.PLE(q0, power, linear, 0.5).rate, days), None,
         float(dc.predict_ple(np.array([days]), theirs)[0]))
    volume, petbox_volume = ple.cumulative_at_age(days), at(petbox.PLE(q0, power, linear, 0.5).cum, days)
    show("volume to 3650 days", exact, volume, petbox_volume, None, None)
    print(f"  relative difference from it: Wellkit {volume / exact - 1:.1e}, petbox-dca {petbox_volume / exact - 1:.1e}")


def life(rate, limit):
    return brentq(lambda day: rate(day) - limit, 1, 1e6, xtol=1e-9)


def thm():
    case = CASES["thm_workbook"]
    q0, di, bi, bf, telf = (case[k] for k in ("q0_bbl_day", "annual_secant", "initial_b", "final_b", "telf_days"))
    end = case["terminal_years"] * YEAR
    curve = decline.SegmentedTHM.from_annual_secant(
        q0_bbl_day=q0, annual_secant=di, initial_b=bi, final_b=bf, telf_days=telf,
        terminal=decline.THMHyperbolicTerminal(at_days=end, b=case["terminal_b"]))
    other = petbox.THM(q0, di, bi, bf, telf, case["terminal_b"], case["terminal_years"])
    nominal = expm1(-bi * log1p(-di)) / (bi * YEAR)
    heading("THM author's workbook, rate in bbl/d. pyResToolbox has two segments, not the author's three")
    worst = [0.0, 0.0]
    for day, rate, volume in case["rows"]:
        # Its terminal is a decline, so it is given the decline of the curve at the terminal age.
        two = float(prt.hyp2_rate(q0, nominal, day, telf, b1=bi, b2=bf, dterm=curve.D(end)))
        show(f"day {day:.1f}", rate, curve.rate(day), at(other.rate, day), two, None)
        for i, found in enumerate(((curve.rate(day), curve.cumulative(day)),
                                   (at(other.rate, day), at(other.cum, day)))):
            worst[i] = max(worst[i], abs(found[0] / rate - 1), abs(found[1] / 1000 / volume - 1))
    print(f"  largest relative difference, rate and volume: Wellkit {worst[0]:.1e}, petbox-dca {worst[1]:.1e}")


def terminals():
    case = CASES["terminal_by_age"]
    b, year_end, limit = case["b"], case["terminal_years"] * YEAR, case["limit_bbl_day"]
    d = case["decline_per_year"] / YEAR
    secant = -expm1(-log1p(b * d * YEAR) / b)
    curve = decline.SegmentedTHM(q0_bbl_day=1000, decline_per_day=d, initial_b=b, final_b=b, telf_days=30,
                                 terminal=decline.THMHyperbolicTerminal(at_days=year_end, b=case["terminal_b"]))
    other = petbox.THM(1000, secant, b, b, 30, case["terminal_b"], case["terminal_years"])
    heading("Rfour Energy, Example 2: b = 2 to 0.5 at one year")
    show("rate at one year, bbl/d", case["rate_at_terminal_bbl_day"], curve.rate(year_end),
         at(other.rate, year_end), float(prt.hyp2_rate(1000, d, year_end, year_end, b1=b, b2=0.5)), None, digits=2)
    show("EUR to 20 bbl/d, bbl", case["eur_bbl"], curve.cumulative(life(curve.rate, limit)),
         at(other.cum, life(lambda day: at(other.rate, day), limit)),
         prt.hyp2_eur(1000, d, limit, year_end, b1=b, b2=0.5), None, digits=0)

    case = CASES["terminal_by_decline"]
    d, tail, limit = case["decline_per_year"] / YEAR, case["annual_tangent"], case["limit_bbl_day"]
    heading("Rfour Energy, Table 6: hyperbolic to 8 % per year, EUR to 10 bbl/d in million bbl")
    for b, _, eur, _ in case["rows"]:
        curve = decline.SegmentedTHM(q0_bbl_day=1000, decline_per_day=d, initial_b=b, final_b=b, telf_days=30,
                                     terminal=decline.THMExponentialTerminal(annual_tangent=tail))
        other = petbox.THM(1000, -expm1(-log1p(b * d * YEAR) / b), b, b, 30, tail, 0.0)
        show(f"b = {b}", eur, curve.cumulative(life(curve.rate, limit)) / 1e6,
             at(other.cum, life(lambda day, other=other: at(other.rate, day), limit)) / 1e6,
             prt.mh_eur(1000, d, limit, b=b, dterm=-log1p(-tail) / YEAR) / 1e6, None)


def early_terminals():
    print("\nTerminals before the last segment, telf = 25 days, so it starts at day 93")
    for label, ours, theirs in (
            ("b = 0.2 from day 45.5", decline.THMHyperbolicTerminal(at_days=45.5, b=0.2), (0.2, 45.5 / YEAR)),
            ("a floor of 90 % per year", decline.THMExponentialTerminal(annual_tangent=0.9), (0.9, 0.0))):
        try:
            decline.SegmentedTHM.from_annual_secant(q0_bbl_day=420, annual_secant=0.72, initial_b=1.65,
                                                    final_b=0.7, telf_days=25, terminal=ours)
            result = "accepted"
        except ValueError as error:
            result = error.code
        other = petbox.THM(420, 0.72, 1.65, 0.7, 25, *theirs)
        print(f"  {label}: Wellkit {result}; petbox-dca starts it on day {other.segment_params[-1, 0]:.1f}"
              f" and declines {100 * -expm1(-at(other.D, 200) * YEAR):.0f} % per year on day 200")


def robust():
    days = (0, 3, 9, 17, 31, 49, 60, 74, 101, 122, 150)
    rates = [160 / (1 + 0.006 * day)**2 * (3 if day in (17, 101) else 1) for day in days]
    points = [decline.RatePoint(START + timedelta(days=day), rate) for day, rate in zip(days, rates, strict=True)]
    fit = decline.fit_rate_time(points, decline.RateTimeOptions(
        rate_bounds_bbl_day=(1, 600), decline_bounds_per_day=(0, 0.2), method="soft_l1", loss_scale_bbl_day=2),
        origin=START, b=0.5).model
    t, q = np.array(days, dtype=float), np.array(rates)
    ransac = prt.fit_decline(t, q, method="hyperbolic")
    loss = RobustLeastSquaresFitter().fit(t, q, FitSpec(model=HyperbolicArps(), loss="soft_l1",
                                                        fixed_params={"b": 0.5})).params
    print("\nRobust fit: q0 = 160, D = 0.012, b = 0.5, with 2 of 11 rates multiplied by 3 (synthetic)")
    print(f"  Wellkit soft_l1, b declared, scale 2 bbl/d: q0 {fit.q0_bbl_day:.2f}, D {fit.decline_per_day:.5f}")
    print(f"  pyResToolbox hyperbolic, RANSAC, b fitted:  q0 {ransac.qi:.2f}, D {ransac.di:.5f}, b {ransac.b:.2f}")
    print(f"  decline-curve soft_l1, its own scale:       q0 {loss['qi']:.2f}, D {loss['di']:.5f}, b {loss['b']:.2f}")


if __name__ == "__main__":
    for part in (duong, exponentials, thm, terminals, early_terminals, robust):
        part()
