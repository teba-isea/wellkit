"""Fetkovich type curves and the match, through the installed public API."""
import json
import math
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np
import pytest
from scipy.integrate import quad
from scipy.optimize import brentq
from scipy.special import j0, j1, jn_zeros, y0, y1

from wellkit import WellkitError, call, decline, reservoir, serialize
from wellkit.decline import FetkovichReservoir, FetkovichStem, RatePoint, fit_fetkovich

CASES = json.loads((Path(__file__).resolve().parent.parent / "specs" / "cases"
                    / "fetkovich-type-curves.json").read_text())
ORIGIN = date(2000, 1, 1)
# SPE 4629, Table 2: 4000 to 1000 psia, 1 md, 100 ft, r_e 1053 ft, stimulated r_w' 10.53 ft.
TABLE_2 = FetkovichReservoir(
    thickness_ft=100, porosity=.2, viscosity_cp=1, total_compressibility_per_psi=20e-6,
    formation_volume_factor_rb_stb=1.5, initial_pressure_psia=4000, bottomhole_pressure_psia=1000,
    wellbore_radius_ft=.25, water_saturation=.2)
# Its printed rate and time scales: q_i = 345 STB/d and t_Dd = 0.0006967 t/day.
QI, DI = 345.0, 0.0006967


@pytest.mark.parametrize("case", CASES["points"], ids=lambda c: f"{c['re_over_rw']}-{c['t_dd']}")
def test_closed_circle_against_mpmath_inversion(case):
    stem = FetkovichStem(case["re_over_rw"])
    assert math.isclose(stem.rate_dd(case["t_dd"]), case["q_dd"], rel_tol=1e-8)
    assert math.isclose(stem.cumulative_dd(case["t_dd"]), case["cumulative_dd"], rel_tol=1e-8)


# Van Everdingen and Hurst (1949), Table II, p. 315: (t_D, Q_D) of a limited reservoir.
VEH = {
    3.5: ((1, 1.571), (2, 2.427), (4, 3.628), (10, 5.138), (40, 5.625)),
    4: ((2, 2.442), (5, 4.323), (10, 6.035), (20, 7.189), (50, 7.497)),
    5: ((3, 3.195), (5, 4.499), (10, 6.965), (20, 9.731), (100, 12.00)),
    7: ((9, 6.861), (20, 11.85), (50, 19.24), (100, 23.00), (500, 24.00)),
    8: ((10, 7.398), (30, 15.92), (100, 28.11), (500, 31.50)),
    9: ((10, 7.417), (30, 16.35), (100, 32.27), (480, 39.98)),
    10: ((15, 9.965), (30, 16.59), (50, 23.71), (100, 35.48), (480, 49.36)),
}


@pytest.mark.parametrize("ratio", VEH)
def test_published_cumulative_of_van_everdingen_and_hurst(ratio):
    area, size = (ratio**2 - 1) / 2, math.log(ratio) - .5
    for t_d, printed in VEH[ratio]:
        value = FetkovichStem(ratio).cumulative_dd(t_d / (area * size)) * area
        assert math.isclose(value, printed, rel_tol=.0025), (t_d, value)


@pytest.mark.parametrize("ratio, first_root", [(3.5, .4851), (5, .2823), (10, .1104)])
def test_published_late_exponent(ratio, first_root):
    # Table II prints the first root a1; the late decline is exp(-a1^2 t_D).
    area, size = (ratio**2 - 1) / 2, math.log(ratio) - .5
    stem = FetkovichStem(ratio)
    exponent = math.log(stem.rate_dd(2) / stem.rate_dd(3)) / (area * size)
    assert math.isclose(exponent, first_root**2, rel_tol=3e-3)  # a1 is printed to 4 digits


@pytest.mark.parametrize("ratio", (2, 10, 1000, 1e5))
def test_material_balance(ratio):
    stem = FetkovichStem(ratio)
    for start, stop in ((1e-4, .01), (.01, .03), (.03, 1), (1, 10)):
        area = quad(lambda u: stem.rate_dd(math.exp(u)) * math.exp(u), math.log(start),
                    math.log(stop), epsabs=1e-12, limit=200)[0]
        assert math.isclose(stem.cumulative_dd(stop) - stem.cumulative_dd(start), area, rel_tol=1e-8)
    # All the expandable fluid is produced: Q_D = (R^2 - 1) / 2.
    assert math.isclose(stem.cumulative_dd(100), 1, rel_tol=1e-12)


def test_limit_of_the_infinite_radial_branch():
    ratio = 1000.0
    area, size = (ratio**2 - 1) / 2, math.log(ratio) - .5
    for t_dd in (1e-4, 1e-3, 1e-2):
        expected = reservoir.radial_rate(t_dd * area * size).rate_d * size
        assert math.isclose(FetkovichStem(ratio).rate_dd(t_dd), expected, rel_tol=1e-8)


@pytest.mark.parametrize("b", (.3, 1.0))
def test_limit_of_the_late_decline_branch(b):
    stem = FetkovichStem(100, b)
    join = stem.junction_t_dd
    late = decline.late_from_match(
        origin=ORIGIN, bdf_since=ORIGIN, at=ORIGIN + timedelta(1000), rate_bbl_day=1.0,
        t_dd=10.0, q_dd=(1 + 10 * b) ** (-1 / b), b=b, basis="empirical_arps_bdf")
    for days in (100, 500, 3000):
        assert days / 100 > join
        assert math.isclose(stem.rate_dd(days / 100), late.rate(ORIGIN + timedelta(days))
                            / late.rate_scale_bbl_day, rel_tol=1e-12)
    # Continuous at the junction, and the closed circle before it.
    assert math.isclose(stem.rate_dd(join * (1 - 1e-9)), stem.rate_dd(join * (1 + 1e-9)), rel_tol=1e-7)
    assert math.isclose(stem.cumulative_dd(join * (1 - 1e-9)),
                        stem.cumulative_dd(join * (1 + 1e-9)), rel_tol=1e-7)
    assert stem.rate_dd(join / 2) == FetkovichStem(100).rate_dd(join / 2)


def test_published_single_well_example():
    # SPE 4629, Table 2: q_Dd = 2.02 and 697 BOPD at one day, r_e/r_w' = 100.
    value = FetkovichStem(100).rate_dd(DI)
    assert math.isclose(value, 2.02, rel_tol=.005)
    assert math.isclose(QI * value, 697, rel_tol=.006)


@lru_cache
def _roots(ratio):
    def cross(a):
        return j1(a * ratio) * y0(a) - y1(a * ratio) * j0(a)

    grid = np.arange(.05 / ratio, 4.0, math.pi / (8 * ratio))
    values = cross(grid)
    return np.array([brentq(cross, grid[i], grid[i + 1], xtol=1e-15)
                     for i in np.nonzero(np.diff(np.signbit(values)))[0]])


def _terms(t_dd, ratio):
    a = _roots(ratio)
    t_d = t_dd * (ratio**2 - 1) / 2 * (math.log(ratio) - .5)
    weight = 2 * j1(a * ratio) ** 2 / (j0(a) ** 2 - j1(a * ratio) ** 2)
    return a, weight * np.exp(-a * a * t_d)


def truth(t_dd, ratio=100):
    """q_Dd of a closed circle, written apart from the library (VEH eigenvalue series)."""
    size = math.log(ratio) - .5
    if t_dd < .02:  # the boundary is not felt yet
        return reservoir.radial_rate(t_dd * (ratio**2 - 1) / 2 * size).rate_d * size
    return float(_terms(t_dd, ratio)[1].sum() * size)


def truth_cumulative(t_dd, ratio=100):
    a, term = _terms(t_dd, ratio)
    return float(1 - (term / a**2).sum() / ((ratio**2 - 1) / 2))


def observed(days, noise=.02, seed=1, qi=QI, ratio=100):
    random = np.random.default_rng(seed)
    return [RatePoint(ORIGIN + timedelta(int(t)),
                      float(qi * truth(DI * t, ratio) * math.exp(noise * random.standard_normal())))
            for t in days]


FULL = np.unique(np.geomspace(1, 5000, 60).astype(int))


def near(estimate, expected, rel):
    assert estimate.low < estimate.high
    assert estimate.low <= expected <= estimate.high
    assert math.isclose(estimate.value, expected, rel_tol=rel)


def test_recovery_of_the_reservoir_from_noisy_rates():
    fit = fit_fetkovich(observed(FULL), origin=ORIGIN, reservoir=TABLE_2)
    assert (fit.status, fit.coverage) == ("converged", "transient_and_depletion")
    assert fit.undetermined == ()
    near(fit.re_over_rw, 100, .08)
    assert fit.b.value == 0 and fit.b.high >= .01 and fit.stem.b == 0
    assert math.isclose(fit.stem.re_over_rw, 100, rel_tol=.08)
    near(fit.rate_match_bbl_day, QI, .02)
    near(fit.time_match_days, 1 / DI, .02)
    near(fit.permeability_md, 1.0, .06)
    near(fit.effective_wellbore_radius_ft, 10.53, .1)
    assert math.isclose(fit.skin.value, math.log(.25 / 10.53), abs_tol=.1)
    near(fit.drainage_radius_ft, 1053, .02)
    near(fit.drainage_area_acres, math.pi * 1053**2 / 43560, .04)
    near(fit.oil_in_place_stb, math.pi * 1053**2 * 100 * .2 * .8 / (5.614583 * 1.5), .04)


def test_cumulative_narrows_the_match():
    totals = tuple((ORIGIN + timedelta(int(t)), float(QI / DI * truth_cumulative(DI * t)))
                   for t in FULL if DI * t >= .02)
    alone = fit_fetkovich(observed(FULL, noise=.05), origin=ORIGIN, reservoir=TABLE_2)
    both = fit_fetkovich(observed(FULL, noise=.05), origin=ORIGIN, reservoir=TABLE_2,
                         cumulative=totals)
    near(both.permeability_md, 1.0, .06)
    assert (both.permeability_md.high - both.permeability_md.low
            < alone.permeability_md.high - alone.permeability_md.low)


def test_transient_data_give_permeability_and_nothing_about_the_boundary():
    fit = fit_fetkovich(observed(np.unique(np.geomspace(1, 100, 40).astype(int))),
                        origin=ORIGIN, reservoir=TABLE_2)
    assert fit.coverage == "transient_only"
    for name in ("re_over_rw", "b", "rate_match_bbl_day", "time_match_days", "drainage_radius_ft",
                 "drainage_area_acres", "oil_in_place_stb"):
        assert getattr(fit, name) is None and name in fit.undetermined
    assert fit.stem is None
    assert fit.permeability_md.low <= 1 <= fit.permeability_md.high
    assert math.isclose(fit.permeability_md.value, 1, rel_tol=.08)


def test_depletion_data_give_the_volume_and_nothing_about_the_transient():
    fit = fit_fetkovich(observed(np.arange(600, 5000, 100)), origin=ORIGIN, reservoir=TABLE_2)
    assert fit.coverage == "depletion_only"
    for name in ("re_over_rw", "permeability_md", "skin", "effective_wellbore_radius_ft"):
        assert getattr(fit, name) is None and name in fit.undetermined
    near(fit.drainage_radius_ft, 1053, .03)
    near(fit.rate_match_bbl_day, QI, .06)
    assert fit.b.value < .02 and "volume_assumes_single_phase" in fit.diagnostics


@pytest.mark.parametrize("b, decline_per_day", ((.5, .002), (1, .01)))
def test_hyperbolic_from_the_first_day_is_read_as_arps(b, decline_per_day):
    days = (1, 3, 10, 30, 60, 100, 200, 400, 700, 1000, 1500, 2000)
    rows = [RatePoint(ORIGIN + timedelta(t), 500 * (1 + b * decline_per_day * t) ** (-1 / b))
            for t in days]
    fit = fit_fetkovich(rows, origin=ORIGIN, rate_noise_fraction=.005)
    assert fit.coverage == "depletion_only"
    assert "no_closed_circle_curve_matches" in fit.diagnostics
    assert math.isclose(fit.b.value, b, abs_tol=.02)
    assert math.isclose(fit.time_match_days.value, 1 / decline_per_day, rel_tol=.02)


def test_a_short_window_is_undetermined():
    fit = fit_fetkovich(observed(np.arange(100, 130, 3)), origin=ORIGIN, reservoir=TABLE_2)
    assert fit.coverage == "undetermined"
    assert len(fit.undetermined) == 10 and fit.permeability_md is None


def test_rising_rates_are_not_matched():
    rows = [RatePoint(ORIGIN + timedelta(30 * i), 10.0 * 1.5**i) for i in range(1, 12)]
    fit = fit_fetkovich(rows, origin=ORIGIN)
    assert fit.status == "poor_match" and fit.re_over_rw is None and fit.b is None


def test_published_match_of_a_field():
    # SPE 4629, Table 1 and Fig. 13, East Side Coalinga from year 8.5: exponential stem,
    # D = 0.200 per year and q_i = 58,824 bbl per year.
    table = ((8.5, 10500), (9.5, 8500), (10.5, 6900), (11.5, 5600), (12.5, 4550), (13.5, 3800),
             (14.5, 3200), (15.5, 2750))
    rows = [RatePoint(ORIGIN + timedelta(round(t * 365.25)), q / 365.25) for t, q in table]
    fit = fit_fetkovich(rows, origin=ORIGIN, rate_noise_fraction=.05)
    assert fit.coverage == "depletion_only" and fit.re_over_rw is None
    assert fit.b.low == 0 and fit.b.value is None
    assert fit.time_match_days.low <= 365.25 / .200 <= fit.time_match_days.high
    assert fit.rate_match_bbl_day.low <= 58824 / 365.25 <= fit.rate_match_bbl_day.high
    # The printed curve reproduces the table it was matched to.
    for t, q in table:
        assert math.isclose(58824 * math.exp(-.2 * t), q, rel_tol=.07)


def test_published_permeability_of_well_13():
    # SPE 4629, Table 3, well 13: r_e/r_w' = 50, q_Dd = 0.54 at 10,000 bbl/month,
    # (p_i - p_wf)/(mu B) = 7259 and kh = 40.5 md-ft.
    drop, qi = 3600.0, 10000 / (365.25 / 12) / .54
    well = FetkovichReservoir(
        thickness_ft=121, porosity=.101, viscosity_cp=drop / 7259, total_compressibility_per_psi=2e-5,
        formation_volume_factor_rb_stb=1.0, initial_pressure_psia=4500,
        bottomhole_pressure_psia=4500 - drop, wellbore_radius_ft=.25, water_saturation=.188)
    fit = fit_fetkovich(observed(FULL, noise=0, qi=qi, ratio=50), origin=ORIGIN, reservoir=well)
    assert math.isclose(fit.permeability_md.value * 121, 40.5, rel_tol=.01)


def test_call_and_serialization():
    rows = observed(FULL)
    fit = fit_fetkovich(rows, origin=ORIGIN, reservoir=TABLE_2)
    assert serialize.loads(serialize.dumps(fit)) == fit
    result = call("decline.fit_fetkovich", {
        "points": [serialize.to_dict(p) for p in rows], "origin": ORIGIN.isoformat(),
        "reservoir": serialize.to_dict(TABLE_2)})
    assert result["ok"], result["error"]
    assert serialize.from_dict(result["result"]) == fit


ROWS = [RatePoint(ORIGIN + timedelta(30 * i), 100.0 / i) for i in range(1, 9)]


@pytest.mark.parametrize("call_it, code", [
    (lambda: FetkovichStem(1.5), "invalid_domain"),
    (lambda: FetkovichStem(10, 1.2), "invalid_domain"),
    (lambda: FetkovichStem(10).rate_dd(1e-5), "invalid_domain"),
    (lambda: FetkovichStem(10).rate_dd(True), "invalid_number"),
    (lambda: fit_fetkovich(ROWS[:5], origin=ORIGIN), "insufficient_points"),
    (lambda: fit_fetkovich(ROWS + ROWS[:1], origin=ORIGIN), "duplicate_date"),
    (lambda: fit_fetkovich(ROWS, origin=ROWS[0].at), "invalid_observation"),
    (lambda: fit_fetkovich(ROWS, origin=None), "date_required"),
    (lambda: fit_fetkovich([1], origin=ORIGIN), "invalid_observation"),
    (lambda: fit_fetkovich(ROWS, origin=ORIGIN, reservoir={}), "invalid_reservoir"),
    (lambda: fit_fetkovich(ROWS, origin=ORIGIN, rate_noise_fraction=0), "invalid_domain"),
    (lambda: fit_fetkovich(ROWS, origin=ORIGIN, cumulative=((ROWS[0].at, 5.0), (ROWS[1].at, 4.0))),
     "invalid_observation"),
    (lambda: FetkovichReservoir(**{**serialize.to_dict(TABLE_2)["data"],
                                   "bottomhole_pressure_psia": 4000}), "invalid_domain"),
])
def test_rejections(call_it, code):
    with pytest.raises(WellkitError) as caught:
        call_it()
    assert caught.value.code == code


# The rest reproduce the defects an independent check found in 6a7b459.

# r_e/r_w = j(1,2)/j(0,1): J0(a) and J1(aR) vanish at the same eigenvalue a.
def test_closed_circle_where_the_bessel_zeros_coincide():
    stem = FetkovichStem(2.9172954551172228)
    # Independent Laplace inversion and a radially normalised eigenfunction series.
    assert math.isclose(stem.rate_dd(.02), 1.826299919, rel_tol=1e-8)
    assert math.isclose(stem.cumulative_dd(.02), .067716511, rel_tol=1e-7)


# Every j(1,m)/j(0,n) in the domain up to the eighth and third zero, and a spread of other ratios.
COINCIDENT = [float(jn_zeros(1, m)[m - 1] / jn_zeros(0, n)[n - 1])
              for m in range(1, 9) for n in range(1, 4)]
RATIOS = sorted({r * (1 + d) for r in COINCIDENT for d in (-1e-9, 0, 1e-9) if r >= 2}
                | {float(r) for r in np.geomspace(2, 1e5, 150)})


def test_no_step_and_no_rise_over_the_whole_domain():
    times = sorted([float(t) for t in np.geomspace(1e-4, 100, 60)] + [.02 * (1 - 1e-7), .02 * (1 + 1e-7)])
    for ratio in RATIOS:
        stem = FetkovichStem(ratio)
        rates = [stem.rate_dd(t) for t in times]
        totals = [stem.cumulative_dd(t) for t in times]
        assert all(b <= a * (1 + 1e-9) for a, b in zip(rates, rates[1:])), ratio
        assert all(b >= a * (1 - 1e-12) for a, b in zip(totals, totals[1:])), ratio
        low, high = .02 * (1 - 1e-7), .02 * (1 + 1e-7)
        assert math.isclose(stem.rate_dd(low), stem.rate_dd(high), rel_tol=1e-6), ratio
        step = stem.cumulative_dd(high) - stem.cumulative_dd(low)
        assert math.isclose(step, stem.rate_dd(.02) * (high - low), rel_tol=1e-2), ratio


IRREGULAR = (1, 2, 4, 7, 13, 26, 45, 72, 111, 167, 238, 359, 508, 733, 1049, 1541, 2011, 2899,
             3991, 5231, 7014)


def arps_rows(b, decline, days=IRREGULAR, qi=800):
    return [RatePoint(ORIGIN + timedelta(t), qi * (1 + b * decline * t) ** (-1 / b)) for t in days]


@pytest.mark.parametrize("b", (.075, .33, .62, .975))
def test_b_between_the_search_nodes(b):
    fit = fit_fetkovich(arps_rows(b, .008), origin=ORIGIN)
    near(fit.b, b, .01)
    near(fit.time_match_days, 125, .01)
    for name in ("b", "rate_match_bbl_day", "time_match_days"):
        estimate = getattr(fit, name)
        assert estimate.high > estimate.low


def test_off_grid_circle_from_data_without_noise():
    fit = fit_fetkovich(observed(FULL, noise=0, ratio=112.2), origin=ORIGIN, reservoir=TABLE_2,
                        rate_noise_fraction=.001)
    near(fit.re_over_rw, 112.2, .01)
    near(fit.permeability_md, QI * 1.5 * (math.log(112.2) - .5) / (0.00708188 * 100 * 3000), .01)
    for name in ("re_over_rw", "b", "permeability_md", "skin", "oil_in_place_stb"):
        estimate = getattr(fit, name)
        assert estimate.high > estimate.low, name


def test_a_hyperbolic_cumulative_is_not_a_material_balance():
    stem = FetkovichStem(100, 1)
    assert stem.cumulative_dd(1) < 1
    for t_dd in (10, 100):
        with pytest.raises(WellkitError) as caught:
            stem.cumulative_dd(t_dd)
        assert caught.value.code == "beyond_reservoir_volume"
        assert stem.rate_dd(t_dd) > 0
    assert FetkovichStem(100).cumulative_dd(100) <= 1 + 1e-12


@pytest.mark.parametrize("b", (.3, .7))
def test_no_volume_from_a_stem_with_b(b):
    rows = [RatePoint(ORIGIN + timedelta(int(t)), QI * FetkovichStem(100, b).rate_dd(float(DI * t)))
            for t in FULL]
    fit = fit_fetkovich(rows, origin=ORIGIN, reservoir=TABLE_2)
    near(fit.b, b, .1)
    for name in ("drainage_radius_ft", "drainage_area_acres", "oil_in_place_stb"):
        assert getattr(fit, name) is None and name in fit.undetermined
    assert "no_volume_unless_b_is_zero" in fit.diagnostics
    assert "volume_assumes_single_phase" not in fit.diagnostics
    near(fit.permeability_md, 1.0, .03)


def test_no_volume_from_a_hyperbolic_decline():
    fit = fit_fetkovich(arps_rows(1, .003), origin=ORIGIN, reservoir=TABLE_2)
    assert fit.oil_in_place_stb is None and fit.drainage_area_acres is None
    assert "no_volume_unless_b_is_zero" in fit.diagnostics


@pytest.mark.parametrize("b", (1e-2, 1e-4, 1e-6, 1e-9, 1e-12, 1e-300, 5e-324))
def test_small_b_tends_to_the_exponential(b):
    stem, limit = FetkovichStem(100, b), FetkovichStem(100, 1e-13)
    for t_dd in (.25, 1, 2):
        assert math.isclose(stem.rate_dd(t_dd), limit.rate_dd(t_dd), rel_tol=max(2 * b, 1e-11))
        assert math.isclose(stem.cumulative_dd(t_dd), limit.cumulative_dd(t_dd),
                            rel_tol=max(2 * b, 1e-11))
    # Past the junction the limit is the exponential itself; before it, the closed circle.
    assert math.isclose(limit.rate_dd(2), math.exp(-2), rel_tol=1e-11)
    assert math.isclose(stem.cumulative_dd(.25), FetkovichStem(100).cumulative_dd(.25), rel_tol=1e-12)
    assert math.isclose(stem.cumulative_dd(.25), .239344458501, rel_tol=1e-9)


@pytest.mark.parametrize("seed", range(6))
def test_ranges_hold_off_grid_truth(seed):
    random = np.random.default_rng(seed)
    ratio = float(math.exp(random.uniform(math.log(20), math.log(3000))))
    days = sorted({int(t) for t in np.exp(random.uniform(0, math.log(6000), 45))})
    noise = (0, .02, .05)[seed % 3]
    fit = fit_fetkovich(observed(days, noise=noise, seed=seed, ratio=ratio), origin=ORIGIN,
                        reservoir=TABLE_2)
    size = math.log(ratio) - .5
    permeability = QI * 1.5 * size / (0.00708188 * 100 * 3000)
    well = math.sqrt(0.00632829 * permeability / (.2 * 20e-6 * DI * (ratio**2 - 1) / 2 * size))
    truths = {"re_over_rw": ratio, "b": 0, "rate_match_bbl_day": QI, "time_match_days": 1 / DI,
              "permeability_md": permeability, "effective_wellbore_radius_ft": well}
    for name, value in truths.items():
        estimate = getattr(fit, name)
        if estimate is not None:
            assert estimate.low < estimate.high and estimate.low <= value <= estimate.high, name
