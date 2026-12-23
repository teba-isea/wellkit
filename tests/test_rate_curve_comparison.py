from dataclasses import replace
from datetime import date, timedelta
from json import loads
from math import exp
from pathlib import Path
from types import SimpleNamespace

import pytest

from wellkit import WellkitError, decline
from wellkit._kernels.decline import rate_curve_comparison as comparison
from wellkit._kernels.decline.duong_rate_fit import DuongRateOptions
from wellkit.decline import Arps, FitStart, RateTimeOptions
from wellkit._kernels.decline.historical_rate_window import fit as fit_monthly_rate_window
from wellkit.production_clock import MonthlyReport


def month(index):
    return date(2024 + index // 12, index % 12 + 1, 1)


def report(index, rate, *, delay=0):
    begin, end = month(index), month(index + 1)
    days = (end - begin).days if rate is not None else 0
    return MonthlyReport(begin, end, end + timedelta(days=delay), (rate or 0) * days, days)


OPTIONS = RateTimeOptions(method="ordinary", rate_bounds_bbl_day=(1, 6000),
                          decline_bounds_per_day=(0, 0.1))
RAW = comparison.ArpsRateCandidate(label="raw", b=0, options=OPTIONS)
TRANSFORMED = comparison.TransformedRateCandidate(
    label="transformed", b=0, options=SimpleNamespace(method="ordinary", loss_scale_bbl_day=None),
)


def compare(reports, candidates=(RAW, TRANSFORMED), **kwargs):
    return comparison.compare(
        iter(reports), history_start=month(0), holdout_start=month(7),
        cutoff=month(12), candidates=candidates, **{"include_refit": False, **kwargs},
    )


def _compare_bounded_exponentials(rates, holdout_index, *, include_refit=False, weights=None):
    candidates = tuple(
        decline.ArpsRateCandidate(
            label=label, b=0,
            options=RateTimeOptions(method="ordinary", rate_bounds_bbl_day=bounds,
                                    decline_bounds_per_day=(0, 1e-5)),
        )
        for label, bounds in (("narrow", (90, 110)), ("wide", (80, 120)))
    )
    return decline.compare_monthly_rate_curves(
        [report(i, rate) for i, rate in enumerate(rates)],
        history_start=month(0), holdout_start=month(holdout_index), cutoff=month(len(rates)),
        candidates=candidates, include_refit=include_refit, weights=weights,
    ).outcomes[0]


def test_far_from_training_rates_uses_training_weights():
    rates = [100] * 14 + [1000] * 14 + [100] * 3
    weights = {month(i): 1.0 if i < 14 else 0.01 for i in range(28)}

    # The high-rate months contribute ten times as much volume at equal
    # weights and one tenth as much when downweighted.
    equal = _compare_bounded_exponentials(rates, 28)
    downweighted = _compare_bounded_exponentials(rates, 28, weights=weights)
    assert equal.warnings == ("far_from_training_rates",)
    assert downweighted.status == "fitted"
    assert downweighted.warnings == ()


def test_far_from_training_rates_uses_evaluated_fit_with_refit_enabled():
    rates = [100] * 12 + [10000] * 6

    # The bounded curve is close to the 12 training months. The six high
    # months dominate the refit's volume and would trigger the warning.
    outcome = _compare_bounded_exponentials(rates, 12, include_refit=True)
    assert outcome.status == "fitted"
    assert outcome.refit is not None
    assert outcome.warnings == ()


def test_far_from_training_rates_is_absent_after_prediction_failure(monkeypatch):
    rates = [1000] * 15
    fitted = _compare_bounded_exponentials(rates, 12)
    assert fitted.warnings == ("far_from_training_rates",)

    def prediction_out_of_range(*args):
        raise WellkitError("synthetic prediction failure", code="numeric_range")

    monkeypatch.setattr(comparison, "_prediction", prediction_out_of_range)
    failed = _compare_bounded_exponentials(rates, 12)
    assert failed.status == "failed"
    assert failed.fit is not None
    assert failed.failure.stage == "prediction"
    assert failed.warnings == ()


def raw_backed_stub(*, options, b, b_grid, **kwargs):
    fit = fit_monthly_rate_window(options=OPTIONS, b=b if b_grid is None else b_grid[0], **kwargs)
    return SimpleNamespace(**vars(fit), weighted_rmse_bbl_day=0, weighted_mean_error_bbl_day=0)


def test_prediction_and_refit_failures_are_independent(monkeypatch):
    def stub(**kwargs):
        if kwargs["cutoff"] == month(12):
            raise WellkitError("synthetic refit failure", code="fit_failed", context={"detail": [2, 1]})
        fit = raw_backed_stub(**kwargs)
        # b*D*t remains finite in July through October. D*t first
        # overflows in the final scored month, November.
        fit.model = Arps(month(0), 1, 6e305, 1)
        return fit

    monkeypatch.setattr(comparison, "_transformed_fit", stub)
    reports = [report(i, 900 * exp(-i / 10)) for i in range(11)]
    result = compare(reports, include_refit=True)
    raw, transformed = result.outcomes
    assert result.scored_months == 4
    assert result.order_status == "insufficient_curves"
    assert raw.evaluation.rmse_bbl_day is not None and raw.rank is None
    assert transformed.status == "failed" and transformed.fit is not None
    assert transformed.evaluation is None and transformed.rank is None
    assert transformed.failure.stage == "prediction"
    assert transformed.failure.code == "prediction_out_of_range"
    assert "2024-11-01" in str(transformed.failure.context)
    assert "2024-10-01" not in str(transformed.failure.context)
    assert transformed.refit is None and transformed.refit_failure.stage == "fit"
    assert transformed.refit_failure.context == (("detail", "[2,1]"),)
    plain = compare(reports).outcomes[0]
    assert replace(raw, refit=None) == plain


@pytest.mark.parametrize("code", ["insufficient_data", "fit_failed", "numeric_range", "invalid_origin",
                                "invalid_window", "invalid_weights", "invalid_options", "invalid_b",
                                "invalid_history", "missing_dependency", "nonpositive_rate", "other"])
def test_candidate_error_boundary(monkeypatch, code):
    failure = WellkitError("synthetic", code=code, context={"b": [1, 2], "a": None})

    def stub(**kwargs):
        raise failure

    monkeypatch.setattr(comparison, "_transformed_fit", stub)
    reports = [report(i, 900 * exp(-i / 10)) for i in range(12)]
    if code in ("insufficient_data", "fit_failed", "numeric_range", "invalid_origin"):
        result = compare(reports)
        raw, failed = result.outcomes
        assert raw.rank is None and raw.evaluation.rmse_bbl_day is not None
        assert failed.failure == comparison.RateCurveFailure(
            "fit", code, "synthetic", (("a", "null"), ("b", "[1,2]")),
        )
    else:
        with pytest.raises(WellkitError) as raised:
            compare(reports)
        assert raised.value is failure


def test_thirty_day_reporting_delay_and_shared_sample(monkeypatch):
    monkeypatch.setattr(comparison, "_transformed_fit", raw_backed_stub)
    reports = [report(i, 900 * exp(-i / 10), delay=30) for i in range(12)]
    result = compare(reports, include_refit=True, half_life_months=3)
    assert result.training_months == tuple(map(month, range(6)))
    assert sum(result.training_weights) == pytest.approx(6)
    assert result.scored_months == 4
    assert result.evaluation_months[-1].exclusion == "missing_report"
    for outcome in result.outcomes:
        assert (month(6), "missing_report") in outcome.fit.exclusions
        assert outcome.refit.observations[-1].month == month(10)
        assert (month(11), "missing_report") in outcome.refit.exclusions
        assert tuple(o.effective_weight for o in outcome.fit.observations) == result.training_weights


def test_sample_mismatch_is_a_programming_error(monkeypatch):
    def stub(**kwargs):
        result = raw_backed_stub(**kwargs)
        first, *rest = result.observations
        result.observations = (replace(first, effective_weight=2), *rest)
        return result

    monkeypatch.setattr(comparison, "_transformed_fit", stub)
    with pytest.raises(RuntimeError):
        compare([report(i, 900 * exp(-i / 10)) for i in range(12)])


@pytest.mark.parametrize("start", [
    FitStart(initial=(5000, 0.005)),
    FitStart(method="dogbox", initial=(900 * exp(1.55), 0.1)),
    FitStart(method="dogbox", initial=(5000, 0.1), max_nfev=1),
])
def test_h5_h9_vanishing_plateau_is_never_accepted(start):
    reports = [report(0, 900), *(report(i, None) for i in range(1, 49)),
               report(49, 700), report(50, 540), report(51, 420)]
    candidate = replace(RAW, primary=start)
    result = comparison.compare(
        reports, history_start=month(0), holdout_start=month(52), cutoff=month(55),
        candidates=(candidate, replace(candidate, label="duplicate")), include_refit=False,
    )
    for outcome in result.outcomes:
        if outcome.fit is None:
            assert outcome.failure.code == "fit_failed"
            if start.method == "dogbox" and start.max_nfev is None:
                attempt, = loads(dict(outcome.failure.context)["attempts"])
                assert attempt["status"] > 0
                assert attempt["reference_objectives_bbl_day2"]
            continue
        # D=0, q0=640 is a feasible witness with J=129600.
        assert outcome.fit.objective_bbl_day2 <= 129600 * (1 + 4e-6)


def test_h12_transformed_witness_is_diagnostic_only(monkeypatch):
    path = Path(__file__).resolve().parents[1] / "specs/cases/rate-curve-comparison.json"
    case = next(case for case in loads(path.read_text())["cases"] if case["id"] == "P-CMP-H12")
    check = case["checks"][0]
    reports = []
    for text, rate in check["series"]:
        begin = date.fromisoformat(text)
        end = date(begin.year + begin.month // 12, begin.month % 12 + 1, 1)
        days = (end - begin).days
        reports.append(MonthlyReport(begin, end, end, days * rate, days))
    options = replace(OPTIONS, method="soft_l1", loss_scale_bbl_day=0.42,
                      rate_bounds_bbl_day=(1, 20000))
    local = comparison.ArpsRateCandidate(
        label="local", b_bounds=(0, 1), options=options,
        primary=FitStart(initial=(68.79, 0.0148, 0.936)),
    )
    transformed = replace(TRANSFORMED, b=None, b_grid=(0, 0.63846, 1),
                          options=SimpleNamespace(method="soft_l1", loss_scale_bbl_day=0.42))

    def stub(*, options, b, b_grid, **kwargs):
        # Use the existing second start as the feasible witness carried by
        # the stub. This exercises transport, not transformed optimization.
        result = fit_monthly_rate_window(
            **kwargs, b_bounds=(0, 1), options=local.options,
            primary=FitStart(initial=(30, 0.003, 0.5)),
        )
        return SimpleNamespace(**vars(result), weighted_rmse_bbl_day=0,
                               weighted_mean_error_bbl_day=0)

    monkeypatch.setattr(comparison, "_transformed_fit", stub)
    prefix = dict(history_start=date(2010, 1, 1), holdout_start=date(2015, 1, 1),
                  cutoff=date(2016, 1, 1), include_refit=False)
    worse, better = comparison.compare(reports, candidates=(local, transformed), **prefix).outcomes
    assert worse.lower_objective_labels == ("transformed",)
    assert better.lower_objective_labels == ()
    assert worse.fit.objective_bbl_day2 == pytest.approx(105.125933, rel=1e-6)
    assert better.fit.objective_bbl_day2 == pytest.approx(104.312357, rel=1e-6)
    assert (worse.rank, better.rank) == (2, 1)


@pytest.mark.parametrize("window", [{"start_rule": "latest_peak"}, {"last_n": 5}])
def test_release_boundaries_with_negative_controls(monkeypatch, window):
    monkeypatch.setattr(comparison, "_transformed_fit", raw_backed_stub)
    robust = replace(RAW, options=replace(OPTIONS, method="soft_l1", loss_scale_bbl_day=25))
    duong = comparison.DuongRateCandidate(label="duong", options=DuongRateOptions(
        origin=month(0), anchor=month(2), rate_bounds_bbl_day=(1, 4000),
        a_bounds=(0.05, 15), m_bounds=(1.01, 3), method="ordinary",
    ))
    grid = replace(TRANSFORMED, b=None, b_grid=(0, 0.5, 1))
    candidates = (robust, duong, grid)
    rates = [900, 810, 730, 640, 600, 551, 522, 440, 421, 387, 355, 328]
    original = tuple(report(i, rate) for i, rate in enumerate(rates))
    args = dict(candidates=candidates, include_refit=True, half_life_months=4, **window)
    baseline = compare(original, **args)
    fits = tuple(o.fit for o in baseline.outcomes)
    assert all(fit is not None for fit in fits)
    late_issue = month(12) + timedelta(days=1)
    restated_training = replace(report(3, 790), available_on=late_issue)
    restated_reserve = replace(report(9, 200), available_on=late_issue)
    future = tuple(report(i, 100) for i in range(12, 15))
    assert compare((*original, restated_training, restated_reserve, *future), **args) == baseline
    # The last_n refit excludes the revised training month.
    visible_reserve = replace(restated_reserve, available_on=month(12))
    assert compare((*original, visible_reserve), **args) != baseline
    if "last_n" not in window:
        visible_training = replace(restated_training, available_on=month(12))
        assert compare((*original, visible_training), **args) != baseline
    extended = comparison.compare(
        (*original, *future), history_start=month(0), holdout_start=month(7),
        cutoff=month(15), **args,
    )
    assert extended.scored_months == baseline.scored_months + 3

    restatement = replace(restated_training, available_on=month(7) + timedelta(days=1))
    changes = (*original[:7], *(report(i, rates[i] * 3) for i in range(7, 12)), restatement)
    changes = (*changes[:10], report(10, None), *changes[11:])
    shifted = compare(changes, **args)
    assert tuple(o.fit for o in shifted.outcomes) == fits
    assert all(a.evaluation != b.evaluation for a, b in zip(shifted.outcomes, baseline.outcomes))
    assert all(a.refit != b.refit for a, b in zip(shifted.outcomes, baseline.outcomes))
    timely = replace(restatement, available_on=month(7))
    assert all(o.fit != f for o, f in zip(compare((*original, timely), **args).outcomes, fits))

    original_run = comparison._run_fit

    def leaky_run(candidate, common, cutoff, weights):
        return original_run(candidate, common, month(12), weights)

    monkeypatch.setattr(comparison, "_run_fit", leaky_run)
    assert all(o.fit != f for o, f in zip(compare(changes, **args).outcomes, fits))
