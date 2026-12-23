from dataclasses import replace
from datetime import date
from math import exp
from warnings import catch_warnings, simplefilter

import pytest

from wellkit import ExperimentalWarning, WellkitError
from wellkit._kernels.decline.duong_rate_fit import DuongRateOptions, fit
from wellkit._warnings import _warned
from wellkit.decline import FitStart, fit_monthly_rate_duong
from wellkit.production_clock import MonthlyReport


START = date(2024, 1, 1)
ANCHOR = date(2024, 4, 10)
OPTIONS = DuongRateOptions(
    origin=START, anchor=ANCHOR, rate_bounds_bbl_day=(1, 900),
    a_bounds=(0.1, 8), m_bounds=(1.01, 2), method="ordinary",
)


def test_exact_bound_and_fractional_midpoints(monkeypatch):
    monkeypatch.setattr("wellkit._warnings._warned", _warned - {"wellkit.decline.Duong.rate_at_age"})
    reports = []
    for month in range(1, 9):
        begin, end = date(2024, month, 1), date(2024, month + 1, 1)
        days = (end - begin).days
        age = (begin - START).days + days / 2
        rate = 900 * (age / 100)**-1.25 * exp(1.5 / -0.25 * (age**-0.25 - 100**-0.25))
        reports.append(MonthlyReport(begin, end, end, days * rate, days))
    with catch_warnings():
        simplefilter("error", ExperimentalWarning)
        result = fit_monthly_rate_duong(
            reports, history_start=START, cutoff=end, options=OPTIONS,
            primary=FitStart(method="dogbox", initial=(900, 1.5, 1.25)),
        )
    assert result.model.q_anchor_bbl_day == pytest.approx(900)
    assert result.model.a == pytest.approx(1.5)
    assert result.model.m == pytest.approx(1.25)
    assert result.observations[0].age_days == 15.5
    assert ("q_anchor_bbl_day", "upper") in result.attempts[-1].active_bounds
    assert result.weighted_rmse_bbl_day < 1e-7
    with pytest.warns(ExperimentalWarning, match=r"Duong\.rate_at_age"):
        assert result.model.rate_at_age(15.5) == result.observations[0].predicted_rate_bbl_day


def test_late_window_and_tiny_first_weight_preserve_the_two_age_origins():
    history_start = date(2014, 1, 1)
    origin = date(2023, 12, 10)
    anchor_age = (ANCHOR - origin).days
    options = replace(OPTIONS, origin=origin)
    reports = []
    for month in range(1, 11):
        begin, end = date(2024, month, 1), date(2024, month + 1, 1)
        days = (end - begin).days
        age = (begin - origin).days + days / 2
        rate = 500 * (age / anchor_age)**-1.3 * exp(2 / -0.3 * (age**-0.3 - anchor_age**-0.3))
        reports.append(MonthlyReport(begin, end, end, days * rate, days))
    weights = {row.month: 1e-12 if row.month == START else 1 for row in reports}
    result = fit(reports, history_start=history_start, cutoff=end, window_start=START,
                 options=options, weights=weights)
    first = result.observations[0]
    assert first.age_days == (START - history_start).days + 15.5
    assert first.effective_weight == pytest.approx(10e-12 / (9 + 1e-12), rel=1e-12, abs=0)
    assert first.predicted_rate_bbl_day == pytest.approx(first.observed_rate_bbl_day, rel=1e-6)
    assert result.weighted_rmse_bbl_day < 1e-6


def test_budget_exhaustion_and_declared_alternative():
    reports = []
    for month, rate in enumerate((900, 520, 480, 355, 271, 220), 1):
        begin, end = date(2024, month, 1), date(2024, month + 1, 1)
        days = (end - begin).days
        reports.append(MonthlyReport(begin, end, end, days * rate, days))
    args = dict(history_start=START, cutoff=end, options=OPTIONS,
                primary=FitStart(method="dogbox", initial=(500, 1.5, 1.25), max_nfev=1))
    with pytest.raises(WellkitError) as error:
        fit(reports, **args)
    assert error.value.code == "fit_failed"
    attempt, = error.value.context["attempts"]
    assert attempt["evaluations"] == 1
    assert attempt["success"] is False
    result = fit(reports, alternatives=(FitStart(),), **args)
    assert [attempt.success for attempt in result.attempts] == [False, True]


def test_dogbox_success_on_a_vanishing_plateau_is_screened():
    options = replace(OPTIONS, anchor=date(2025, 1, 1), a_bounds=(0.1, 10000))
    reports = []
    for month, rate in enumerate((900, 520, 480, 355, 271, 220), 1):
        begin, end = date(2024, month, 1), date(2024, month + 1, 1)
        days = (end - begin).days
        reports.append(MonthlyReport(begin, end, end, days * rate, days))
    with pytest.raises(WellkitError) as error:
        fit(reports, history_start=START, cutoff=end, options=options,
            primary=FitStart(method="dogbox", initial=(500, 10000, 1.01)))
    assert error.value.code == "fit_failed"
    attempt, = error.value.context["attempts"]
    assert attempt["status"] > 0 and not attempt["success"]
    assert attempt["message"] == "materially better feasible Duong reference found"
    assert set(dict(attempt["reference_objectives_bbl_day2"])) == {"grid", "candidate_trf", "grid_trf"}


def test_invalid_dates_distinguish_options_and_retained_sample():
    reports = []
    for month in range(1, 5):
        begin, end = date(2024, month, 1), date(2024, month + 1, 1)
        days = (end - begin).days
        reports.append(MonthlyReport(begin, end, end, days * 100, days))
    for origin, code in ((ANCHOR, "invalid_options"), (date(2024, 1, 20), "invalid_origin")):
        with pytest.raises(WellkitError) as error:
            fit(reports, history_start=START, cutoff=end, options=replace(OPTIONS, origin=origin))
        assert error.value.code == code
        if code == "invalid_origin":
            assert error.value.context["origin"] == origin.isoformat()
