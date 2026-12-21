"""Independent synthetic 5X expectations through the installed Python API."""

from dataclasses import replace
from datetime import date
from math import fsum, isclose, log
from statistics import quantiles

from wellkit import WellkitError
from wellkit.production_clock import Interruption, MonthlyReport
from wellkit.statistical_decline import FitOptions, fit_monthly, forecast_paths
from wellkit.statistical_batch import Group, MedianPrior, WellInput, forecast_batch


NOV, DEC, JAN, FEB, MAR, APR = (date(y, m, 1) for y, m in
                                ((2023, 11), (2023, 12), (2024, 1),
                                 (2024, 2), (2024, 3), (2024, 4)))
NO_POOL = Group("active", ("A", "B"))


def well(well_id, rate, *, sigma=.3, phi=.3, availability=1., interruptions=None):
    reports = tuple(MonthlyReport(a, b, b, rate * (b-a).days, (b-a).days)
                    for a, b in ((NOV, DEC), (DEC, JAN)))
    # q(t) = rate / (1+t/200)^2.
    params = (log(rate * 200.), log(200.), 0., sigma, phi, 2.)
    opts = FitOptions(prior=None, bounds=tuple((x, x) for x in params))
    return WellInput(well_id, NOV, reports, options=opts, availability=availability,
                     interruptions=interruptions)


def batch(wells, groups=(NO_POOL,), **changes):
    args = dict(cutoff=JAN, horizon=APR, clock="calendar", time_unit="day",
                seed=91, simulations=101)
    return forecast_batch(wells, groups, **(args | changes))


def near(actual, expected, *, rel=2e-12, abs_=2e-12):
    assert isclose(actual, expected, rel_tol=rel, abs_tol=abs_), (actual, expected)


def near_summary(summary, draws):
    bounds = quantiles(draws, n=10, method="inclusive")
    for actual, expected in zip((summary.mean, summary.p90, summary.p50, summary.p10),
                                (fsum(draws)/len(draws), bounds[0], bounds[4], bounds[8]),
                                strict=True):
        near(actual, expected)


def balances():
    a = well("A", 100., sigma=.35, interruptions=(Interruption(FEB, MAR),))
    b = well("B", 130., sigma=.35)
    result = batch((b, a), (NO_POOL, Group("empty", ())))
    group, empty = result.groups
    assert group.included_ids == ("A", "B")
    assert [(r.month, r.start, r.stop) for r in group.months] == [
        (JAN, JAN, FEB), (FEB, FEB, MAR), (MAR, MAR, APR)]
    assert empty.name == "empty" and empty.wells == empty.included_ids == empty.months == ()
    seeds = [r.seed for r in group.wells]
    assert len(set(seeds)) == 2
    paths = []
    for item, seed in zip((a, b), seeds, strict=True):
        fit = fit_monthly(item.reports, start=NOV, cutoff=JAN, clock="calendar",
                          time_unit="day", options=item.options)
        paths.append(forecast_paths(fit, horizon=APR, seed=seed, simulations=101,
                                    interruptions=item.interruptions))
    assert (paths[0].monthly_paths[:, 1] == 0).all()
    running = [0.] * 101
    for i, row in enumerate(group.months):
        sums = [fsum(float(p.monthly_paths[j, i]) for p in paths) for j in range(101)]
        running = [x + y for x, y in zip(running, sums, strict=True)]
        near_summary(row.monthly, sums)
        near_summary(row.cumulative, running)
    assert abs(group.months[0].monthly.p90 -
               sum(p.months[0].monthly.p90 for p in paths)) > 1.
    assert batch((a, b), (Group("empty", ()), replace(NO_POOL, well_ids=("B", "A")))) == result
    identical = batch((a, replace(a, well_id="B"))).groups[0]
    single = batch((a,), (Group("active", ("A",)),)).groups[0]
    assert identical.months[0].monthly.p90 != 2 * single.months[0].monthly.p90


def analytic_delivery():
    a = well("A", 120., sigma=1.e-9, interruptions=(Interruption(FEB, MAR),))
    b = well("B", 80., sigma=1.e-9, availability=0.)
    group = batch((a, b)).groups[0]
    assert group.included_ids == ("A", "B")
    age = (JAN - NOV).days
    total = 0.
    for row in group.months:
        days = (row.stop - row.start).days
        v = 120. * days / ((1 + age/200) * (1 + (age + days)/200))
        if row.month == FEB:
            v = 0.
        age += days
        total += v
        near(row.monthly.mean, v, rel=1.e-8)
        near(row.cumulative.mean, total, rel=1.e-8)


def pooling_and_leakage():
    a, b = well("A", 100.), well("B", 400.)
    pooled = replace(NO_POOL, pooling=MedianPrior(3., (2., 1., .5), 2))
    original = batch((a, b), (pooled,))
    group = original.groups[0]
    center = (log(200. * 200.), log(200.), 0.)
    for actual, expected in zip(group.median_theta, center, strict=True):
        near(actual, expected)
    for item in group.wells:
        for actual, expected in zip(item.fit.options.prior.theta_mean, center, strict=True):
            near(actual, expected)
        prior = item.fit.options.prior
        near(prior.theta_strength, 3.)
        assert prior.sigma_gamma is prior.phi_beta is prior.p_beta is None
        # Evaluate the normal prior independently at each fixed pilot coordinate.
        expected = 3. * sum((x-m)**2/(2*s*s) + log(s) + log(2*3.141592653589793)/2
                            for x, m, s in zip(item.pilot.theta, center, (2., 1., .5), strict=True))
        near(item.fit.objective.penalty, expected)
    late = (MonthlyReport(DEC, JAN, FEB, 1.e12, 1.),
            MonthlyReport(JAN, FEB, FEB, 1.e15, 31.))
    assert batch((b, replace(a, reports=late + a.reports[::-1])), (pooled,)) == original
    bad = replace(b, reports=())
    incomplete = batch((a, bad)).groups[0]
    assert incomplete.included_ids == ("A",)
    assert incomplete.wells[1].error_code == "insufficient_history"
    assert all(row.incomplete_coverage for row in incomplete.wells[1].history)
    missing_pool = batch((a, bad), (pooled,)).groups[0]
    assert missing_pool.error_code == "insufficient_pool"
    assert missing_pool.months == missing_pool.included_ids == ()
    assert missing_pool.wells[0].pilot.success and missing_pool.wells[0].fit is None


def reject(code, action):
    try:
        action()
    except WellkitError as exc:
        assert exc.code == code, (code, exc.code, str(exc))
    else:
        raise AssertionError(f"expected {code}")


def errors():
    a, b = well("A", 100.), well("B", 400.)
    reject("invalid_batch", lambda: batch((a, a)))
    reject("invalid_batch", lambda: batch((a, b), (Group("wrong", ("A",)),)))
    reject("invalid_batch", lambda: batch((a, b), (NO_POOL, Group("other", ("B",)))))
    reject("invalid_batch", lambda: batch((a, b), (NO_POOL, Group("active", ()))))
    for change in ({"phase": "gas"}, {"volume_unit": "m3"}, {"calendar": "360_day"}):
        reject("incompatible_batch", lambda: batch((a, replace(b, **change))))
    reject("path_limit", lambda: batch((a, b), simulations=100_001))
    reject("invalid_paths", lambda: batch((a, b), horizon=JAN))
    reject("invalid_batch", lambda: MedianPrior(0.))
    invalid = batch((a, replace(b, availability=-1.))).groups[0]
    assert invalid.included_ids == ("A",)
    assert invalid.wells[1].error_code == "invalid_availability"


if __name__ == "__main__":
    balances()
    analytic_delivery()
    pooling_and_leakage()
    errors()
    print("5X statistical batch acceptance passed")
