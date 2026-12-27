from dataclasses import replace
from datetime import date, timedelta
from math import exp, sqrt

import numpy as np
import pytest

import wellkit
from wellkit import decline as d
from wellkit.production_clock import MonthlyReport
from wellkit.serialize import from_dict, to_dict


ORIGIN = date(2020, 1, 1)
ANCHOR = ORIGIN + timedelta(days=90)
RATE = (5, 5000)
REQUESTS = [
    ("duong", d.DuongFitOptions(anchor=ANCHOR, rate_bounds_bbl_day=RATE,
                                a_bounds=(.2, 7), m_bounds=(1.05, 2.4)),
     (440, 2.8, 1.32),
     lambda t, q, a, m: q * (t / 90)**(-m) * exp(a / (1 - m) * (t**(1 - m) - 90**(1 - m))),
     ("q_anchor_bbl_day", "a", "m")),
    ("sepd", d.SEPDFitOptions(rate_bounds_bbl_day=RATE, tau_bounds_days=(2, 6000), n_bounds=(.1, 1)),
     (700, 180, .52), lambda t, q, tau, n: q * exp(-(t / tau)**n),
     ("q0_bbl_day", "tau_days", "n")),
    ("ple", d.PLEFitOptions(rate_bounds_bbl_day=RATE, d_hat_bounds_per_day_n=(0, .4),
                            d_infinity_bounds_per_day=(0, .02), n_bounds=(.08, 1)),
     (520, .085, .0007, .48), lambda t, q, power, terminal, n: q * exp(-power*t**n - terminal*t),
     ("q0_bbl_day", "d_hat_per_day_n", "d_infinity_per_day", "n")),
]


def months(count):
    return [date(2020 + i // 12, i % 12 + 1, 1) for i in range(count)]


def reports_for(equation, values):
    dates = months(38)
    return [MonthlyReport(left, right, right, 19 * equation((left - ORIGIN).days + (right - left).days / 2,
                                                           *values), 19)
            for left, right in zip(dates, dates[1:])]


@pytest.mark.parametrize("family,options,values,equation,names", REQUESTS)
def test_dated_recovery(family, options, values, equation, names):
    ages = (4, 8, 16, 28, 46, 90, 148, 210, 300, 400, 610, 800, 1000, 1600)
    points = [d.RatePoint(ORIGIN + timedelta(days=t), equation(t, *values)) for t in ages]
    weights = [(point.at, 1 + i % 3) for i, point in enumerate(points)]
    weights[4] = (points[4].at, 0)
    points[4] = replace(points[4], rate_bbl_day=999)
    start, stop = points[1].at, points[-1].at
    fitted = d.fit_rate_time(points, options, origin=ORIGIN, start=start, stop=stop, weights=weights[1:-1])
    assert fitted.status == "converged"
    assert [getattr(fitted.model, name) for name in names] == pytest.approx(values, rel=5e-5)
    assert fitted.selected_indices == tuple(range(1, len(ages) - 1))
    assert 4 not in fitted.fit_indices
    assert fitted.predicted_rates_bbl_day[3] == pytest.approx(equation(ages[4], *values), rel=1e-5)
    assert from_dict(to_dict(fitted)) == fitted
    reply = wellkit.call("decline.fit_rate_time", dict(
        points=[to_dict(pt) for pt in points], spec=to_dict(options), origin=ORIGIN.isoformat(),
        start=start.isoformat(), stop=stop.isoformat(),
        weights=[[at.isoformat(), w] for at, w in weights[1:-1]]))
    assert from_dict(reply["result"]) == fitted


@pytest.mark.parametrize("family,options,values,equation,names", REQUESTS)
def test_monthly_recovery_and_weighted_release_sample(family, options, values, equation, names):
    reports = reports_for(equation, values)
    start, cutoff = reports[1].month, reports[32].month
    weights = [(item.month, float(i % 3)) for i, item in enumerate(reports[:32]) if item.month >= start]
    late = replace(reports[2], available_on=reports[-1].available_on, volume=99999)
    fitted = d.fit_monthly_rate_window(
        [*reports, late], history_start=ORIGIN, cutoff=cutoff, start=start, options=options, weights=weights)
    assert fitted.status == "converged"
    assert [getattr(fitted.model, name) for name in names] == pytest.approx(values, rel=1e-4)
    assert (reports[0].month, "outside_window") in fitted.exclusions
    assert (reports[3].month, "zero_weight") in fitted.exclusions
    assert len(fitted.attempts) == 3
    reply = wellkit.call("decline.fit_monthly_rate_window", dict(
        reports=[to_dict(r) for r in reports], history_start=ORIGIN.isoformat(), cutoff=cutoff.isoformat(),
        start=start.isoformat(), options=to_dict(options), weights=[[at.isoformat(), w] for at, w in weights]))
    assert from_dict(reply["result"]) == fitted


def test_robust_weighted_loss_and_flat_weak_information():
    options = replace(REQUESTS[2][1], method="soft_l1", loss_scale_bbl_day=1.5)
    points = [d.RatePoint(ORIGIN + timedelta(days=day), 90 + (day == 5)*20) for day in range(20)]
    weights = [(p.at, 1 + i % 3) for i, p in enumerate(points)]
    fit = d.fit_rate_time(points, options, origin=ORIGIN, weights=weights)
    assert fit.status == "parameters_unidentified"
    assert fit.model.rate(ORIGIN) == pytest.approx(90, abs=.5)
    expected = sum(w * 2 * 1.5**2 * (sqrt(1 + (e/1.5)**2) - 1)
                   for (_, w), e in zip(weights, fit.residuals_bbl_day, strict=True))
    assert fit.loss == pytest.approx(expected, rel=1e-9)


def test_comparison_reuses_same_held_out_months():
    _, options, values, equation, _ = REQUESTS[1]
    reports = reports_for(equation, values)
    test_start, test_stop = months(38)[30], months(38)[36]
    candidates = [d.ArpsRateCandidate(label="Arps", b=.5, options=d.RateTimeOptions(
        rate_bounds_bbl_day=RATE, decline_bounds_per_day=(0, .08)))]
    candidates.extend(d.DeclineRateCandidate(label=family, options=opts) for family, opts, *_ in REQUESTS)
    args = dict(history_start=ORIGIN, test_start=test_start, test_stop=test_stop, candidates=candidates)
    result = d.compare_monthly_rate_curves(reports, **args)
    hidden = [replace(r, volume=r.volume*2) if r.month >= test_start else r for r in reports]
    other = d.compare_monthly_rate_curves(hidden, **args)
    assert [row.family for row in result.outcomes] == ["hyperbolic", "duong", "sepd", "ple"]
    assert result.families_not_requested == ("exponential", "harmonic")
    assert all(row.status == "fitted" and len(row.test_months) == 6 for row in result.outcomes)
    assert all(row.fit_months == result.outcomes[0].fit_months for row in result.outcomes)
    assert result.outcomes[2].errors[0].rmse < 1e-5
    assert [row.fit for row in result.outcomes] == [row.fit for row in other.outcomes]
    assert result.outcomes[2].errors != other.outcomes[2].errors
    assert from_dict(to_dict(result)) == result
    reply = wellkit.call("decline.compare_monthly_rate_curves", dict(
        reports=[to_dict(r) for r in reports], history_start=ORIGIN.isoformat(),
        test_start=test_start.isoformat(), test_stop=test_stop.isoformat(),
        candidates=[to_dict(c) for c in candidates]))
    assert from_dict(reply["result"]) == result


def test_duong_refuses_origin_day():
    with pytest.raises(wellkit.WellkitError, match="positive days") as caught:
        d.fit_rate_time([d.RatePoint(ORIGIN + timedelta(days=i), 100-i) for i in range(6)],
                        REQUESTS[0][1], origin=ORIGIN)
    assert caught.value.code == "invalid_origin"


def test_comparison_scores_a_weak_ple_curve():
    def flat(_age, q):
        return q

    reports = reports_for(flat, (90,))
    options = REQUESTS[2][1]
    result = d.compare_monthly_rate_curves(
        reports, history_start=ORIGIN, test_start=months(38)[30], test_stop=months(38)[36],
        candidates=[d.DeclineRateCandidate(label="PLE", options=options)])
    outcome, = result.outcomes
    assert outcome.fit.status == "parameters_unidentified"
    assert outcome.status == "fitted"
    assert outcome.errors[0].rmse < .001


@pytest.mark.parametrize("stop,noise", [(290, 0), (290, .002), (900, .002)])
def test_default_ple_fit_on_late_dated_windows(stop, noise):
    ages = np.unique(np.round(np.geomspace(200, stop, 12))).astype(int)
    exact = 22.069296 * np.exp(-.092703 * ages**.550172 - .001041 * ages)
    observed = exact * (1 + noise * np.sin(ages))
    peak = float(max(observed))
    options = d.PLEFitOptions(rate_bounds_bbl_day=(peak * 1e-4, peak * 30),
                              d_hat_bounds_per_day_n=(0, 1.2),
                              d_infinity_bounds_per_day=(0, .04), n_bounds=(.07, 1))
    points = [d.RatePoint(ORIGIN + timedelta(days=int(age)), float(rate))
              for age, rate in zip(ages, observed, strict=True)]
    fit = d.fit_rate_time(points, options, origin=ORIGIN)
    assert fit.predicted_rates_bbl_day == pytest.approx(exact, rel=3 * noise + 1e-7)
    assert fit.status in {"converged", "parameters_unidentified", "bound_limited"}
    if noise == 0:
        near_exact = [replace(point, rate_bbl_day=point.rate_bbl_day * (1 + 1e-6 * np.sin(age)))
                      for point, age in zip(points, ages, strict=True)]
        limited = d.fit_rate_time(near_exact, replace(options, max_nfev=1), origin=ORIGIN)
        assert limited.status == "evaluation_limit"
        assert "max_nfev_exhausted" in limited.diagnostics
        assert limited.predicted_rates_bbl_day == pytest.approx(exact, rel=3e-6)


@pytest.mark.parametrize("family,options,values,equation,names", REQUESTS[:2])
def test_rate_fit_budget_refusal_names_option(family, options, values, equation, names):
    points = [d.RatePoint(ORIGIN + timedelta(days=t), equation(t, *values))
              for t in range(200, 291, 5)]
    with pytest.raises(wellkit.WellkitError, match="options.max_nfev"):
        d.fit_rate_time(points, replace(options, max_nfev=1), origin=ORIGIN)
