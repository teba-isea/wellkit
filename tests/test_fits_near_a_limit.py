"""A decline fit finds an optimum just inside a search limit and still names one at the limit.

The expected parameters are the ones that generated the data, by closed forms written here,
or those of the same fit with a limit far away.
"""
from datetime import date
from fractions import Fraction
from math import exp, expm1, log, log1p
from random import Random

import pytest

from wellkit import WellkitError, decline, production

START = date(2024, 1, 1)
INSIDE = (1e-2, 3e-3, 1e-3, 1e-5, 1e-6)  # distance to the limit, as a fraction of it


def month_after(month):
    return date(month.year + month.month // 12, month.month % 12 + 1, 1)


def volumes(q0, d, b, count=12, factors=None):
    """Whole-month volumes from the closed-form integrals."""
    def volume(begin, end):
        if d == 0:
            return q0*(end-begin)
        if b == 0:
            return -q0*exp(-d*begin)*expm1(-d*(end-begin))/d
        if b == 1:
            return q0*log1p(d*(end-begin)/(1+d*begin))/d
        first, last = (expm1((b-1)/b*log1p(b*d*days)) for days in (begin, end))
        return q0*(first-last)/(d*(1-b))

    rows, month = [], START
    for index in range(count):
        following = month_after(month)
        amount = volume((month-START).days, (following-START).days)
        rows.append(decline.MonthlyVolume(month, amount*(factors[index] if factors else 1)))
        month = following
    return rows


def family(b, limit):
    if b == 0:
        return decline.Exponential(max_decline_per_day=limit)
    return decline.Hyperbolic(b=b, max_decline_per_day=limit)


def refused(call):
    with pytest.raises(WellkitError) as error:
        call()
    return error.value.code


@pytest.mark.parametrize("b", [0, 0.5, 1])
@pytest.mark.parametrize("inside", INSIDE)
def test_monthly_fit_recovers_a_decline_just_inside_the_limit(b, inside):
    limit = 0.01
    fit = decline.fit_monthly(volumes(100, limit*(1-inside), b), family(b, limit))
    assert fit.model.decline_per_day == pytest.approx(limit*(1-inside), rel=1e-10)
    assert fit.model.q0_bbl_day == pytest.approx(100, rel=1e-10)
    assert not fit.at_zero_boundary


@pytest.mark.parametrize("b", [0, 0.5, 1])
@pytest.mark.parametrize("beyond", [0, 1e-10, 1e-4, 0.5])
def test_monthly_fit_refuses_a_decline_at_or_beyond_the_limit(b, beyond):
    rows = volumes(100, 0.01*(1+beyond), b)
    assert refused(lambda: decline.fit_monthly(rows, family(b, 0.01))) == "upper_boundary"


@pytest.mark.parametrize("inside", INSIDE)
def test_weighted_fit_recovers_a_decline_just_inside_its_limit(inside):
    fit = decline.fit_monthly(volumes(1e4, 1-inside, 0, 6),
                              decline.WeightedExponential(half_life_months=6))
    assert fit.model.decline_per_day == pytest.approx(1-inside, rel=1e-9)


@pytest.mark.parametrize("b", [0, 0.5, 1])
def test_noisy_monthly_fit_does_not_depend_on_a_limit_above_its_optimum(b):
    rng = Random(4)
    for _ in range(5):
        rows = volumes(100, 0.004, b, factors=[exp(rng.gauss(0, 0.05)) for _ in range(12)])
        best = decline.fit_monthly(rows, family(b, 0.05)).model.decline_per_day
        near = decline.fit_monthly(rows, family(b, best*1.0005))
        assert near.model.decline_per_day == pytest.approx(best, rel=1e-6)
        assert refused(lambda: decline.fit_monthly(rows, family(b, best*0.9999))) == "upper_boundary"


@pytest.mark.parametrize("b", [0, 0.5, 1])
def test_production_that_does_not_decline_is_always_flagged_at_zero(b):
    rng = Random(9)
    for case in range(40):
        rows = volumes(100, 0, 0, rng.choice((4, 9, 18)))
        rows = [decline.MonthlyVolume(row.month, row.volume_bbl*(1+0.02*i)*exp(rng.gauss(0, 0.001)))
                for i, row in enumerate(rows)]
        fit = decline.fit_monthly(rows, family(b, rng.choice((1.0, 0.1, 0.0007))))
        assert (fit.model.decline_per_day, fit.at_zero_boundary) == (0, True), case


def weighted_loss_rises_from_zero(rows, half_life):
    """The sign of the exact slope at D = 0 of the least weighted squares over q0."""
    last, following = len(rows)-1, [month_after(row.month) for row in rows]
    weight = [Fraction(exp(-log(2)*(last-i)/half_life)) for i in range(len(rows))]
    days = [(end-row.month).days for row, end in zip(rows, following)]
    # d/dD at zero of the integral of exp(-D*t) over the month.
    change = [-Fraction((end-START).days**2-(row.month-START).days**2, 2)
              for row, end in zip(rows, following)]
    volume = [Fraction(row.volume_bbl) for row in rows]

    def dot(a, b):
        return sum(w*x*y for w, x, y in zip(weight, a, b))

    # The loss is dot(v, v)-dot(a, v)**2/dot(a, a) with a = days at D = 0 and dot(a, v) > 0.
    return dot(days, volume)*dot(days, change) >= dot(change, volume)*dot(days, days)


def test_weighted_fit_of_steady_production_is_flagged_at_zero():
    rng, checked = Random(20), 0
    histories = [((221.4, 207.1, 221.4, 214.3, 221.4, 214.3), 6)]
    for _ in range(300):
        size, half_life = rng.choice((4, 6, 12, 24)), rng.choice((1.5, 6, 24))
        steady, scatter = volumes(rng.choice((7, 5e4)), 0, 0, size), rng.choice((0, 1e-5, 1e-3, 0.03))
        histories.append(([round(row.volume_bbl*(1+rng.gauss(0, scatter)), 1) for row in steady], half_life))
    for amounts, half_life in histories:
        rows = [decline.MonthlyVolume(row.month, amount)
                for row, amount in zip(volumes(1, 0, 0, len(amounts)), amounts)]
        if weighted_loss_rises_from_zero(rows, half_life):
            checked += 1
            fit = decline.fit_monthly(rows, decline.WeightedExponential(half_life_months=half_life))
            assert (fit.model.decline_per_day, fit.at_zero_boundary) == (0, True), (amounts, half_life)
    assert checked > 100


@pytest.mark.parametrize("b", [0, 0.5])
def test_a_flat_profile_is_still_unidentifiable(b):
    rows = volumes(100, 1e-20, b)
    assert refused(lambda: decline.fit_monthly(rows, family(b, 1e-20))) == "unidentifiable"


@pytest.mark.parametrize("b", [0, 0.5])
def test_a_forecast_near_the_limit_does_not_fall_back_to_persistence(b):
    result = production.compare_monthly_or_persistence(
        volumes(100, 0.00999, b), family(b, 0.01), as_of=date(2024, 12, 31), months=3)
    assert isinstance(result, production.MonthlyComparison)


FREE_B = dict(d=0.005, b=0.5)
FREE_BOUNDS = dict(d=(0.0005, 0.05), b=(0.1, 0.9))


def fit_free_b(name, side, distance):
    """Fit exact volumes with one limit moved to a relative distance from the true value."""
    bounds = {**FREE_BOUNDS}
    low, high = bounds[name]
    bounds[name] = ((low, FREE_B[name]*(1+distance)) if side else (FREE_B[name]*(1-distance), high))
    return decline.fit_monthly(volumes(100, FREE_B["d"], FREE_B["b"], 24), decline.FreeB(
        b_bounds=bounds["b"], decline_bounds_per_day=bounds["d"]))


@pytest.mark.parametrize("name", ["d", "b"])
@pytest.mark.parametrize("side", [0, 1])
@pytest.mark.parametrize("distance", [1e-2, 1e-3, 1e-4])
def test_free_b_fit_recovers_parameters_just_inside_a_limit(name, side, distance):
    fit = fit_free_b(name, side, distance)
    assert fit.model.decline_per_day == pytest.approx(FREE_B["d"], rel=1e-7)
    assert fit.model.b == pytest.approx(FREE_B["b"], rel=1e-7)


@pytest.mark.parametrize("name", ["d", "b"])
@pytest.mark.parametrize("side", [0, 1])
def test_free_b_fit_refuses_parameters_at_a_limit(name, side):
    assert refused(lambda: fit_free_b(name, side, 0)) == "boundary"
