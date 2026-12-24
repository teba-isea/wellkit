"""Each deprecated decline option names its replacement at the caller's line, and stable paths stay silent."""

import re
import warnings
from datetime import date, timedelta
from math import e, nextafter
from random import Random

import pytest

from wellkit import WellkitError, call, decline, to_dict
from wellkit.production_clock import IntervalReport, MonthlyReport
from wellkit.series import Period

START = date(2024, 1, 1)
MONTHS = [date(2024 + i // 12, i % 12 + 1, 1) for i in range(15)]
CURVE = decline.Arps(START, 900, 0.004, 0.5)
VOLUMES = [CURVE.volume(a, b) * (1 + 0.01 * (-1)**i) for i, (a, b) in enumerate(zip(MONTHS, MONTHS[1:]))]
MONTHLY = [MonthlyReport(a, b, b, volume, (b - a).days) for a, b, volume in zip(MONTHS, MONTHS[1:], VOLUMES)]
INTERVALS = [IntervalReport(r.month, r.through, r.available_on, r.volume, r.active_days) for r in MONTHLY]
PERIODS = [Period(a, b) for a, b in zip(MONTHS, MONTHS[1:])]
RATES = [decline.RatePoint(START + timedelta(days=day), CURVE.rate(START + timedelta(days=day)))
         for day in range(0, 400, 40)]
TOTALS = [decline.CumulativeTimePoint(point.at, CURVE.volume(START, point.at) if i else 0)
          for i, point in enumerate(RATES)]
BOUNDS = dict(rate_bounds_bbl_day=(1, 5000), decline_bounds_per_day=(0, 0.1))
ORDINARY = decline.RateTimeOptions(**BOUNDS)
SOFT = decline.RateTimeOptions(**BOUNDS, method="soft_l1", loss_scale_bbl_day=20)
RANSAC = decline.RateTimeOptions(**BOUNDS, method="ransac", ransac=decline.RansacControls(
    seed=1, threshold_bbl_day=20, trials=8))
TRANSFORMED = decline.TransformedRateOptions(**BOUNDS, method="ordinary")
WINDOW = dict(history_start=START, cutoff=MONTHS[-1])
THM = dict(q0_bbl_day=500, final_b=0.75, telf_days=25)


def monthly(**options):
    return decline.fit_monthly_rate_window(MONTHLY, **WINDOW, **options)


def compare(start_rule=None, **candidate):
    return decline.compare_monthly_rate_curves(
        MONTHLY, history_start=START, test_start=MONTHS[11], test_stop=MONTHS[14], start_rule=start_rule,
        candidates=[decline.ArpsRateCandidate(label="one", **candidate)])


def sensitivity(options):
    return decline.eur_sensitivity(RATES, start=START, stop=MONTHS[-1], b_scenarios=(0.4, 0.6), as_of=MONTHS[-1],
                                   historical_bbl=1e5, minimum_rate_bbl_day=5, options=options)


def cumulative(b):
    return decline.fit_cumulative_time(TOTALS, origin=START, cumulative_origin_bbl=0, basis="surface", b=b,
                                       decline_bounds_per_day=(0, 0.1))


def messages(run):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        run()
    return [item for item in seen if item.category is DeprecationWarning]


@pytest.mark.parametrize("old, replacement, run", [
    ("SmoothTHM", "use SegmentedTHM", lambda: decline.SmoothTHM(decline_per_day=0.01, **THM)),
    ("SmoothTHM", "use SegmentedTHM", lambda: decline.SmoothTHM.from_annual_secant(annual_secant=0.6, **THM)),
    ("ransac", "'soft_l1' with a declared b",
     lambda: decline.fit_rate_time(RATES, RANSAC, origin=START, b=0.5)),
    ("ransac", "'soft_l1' with a declared b", lambda: sensitivity(RANSAC)),
    ("soft_l1", "a declared b, or method='ordinary'",
     lambda: decline.fit_rate_time(RATES, SOFT, origin=START, b_bounds=(0, 1))),
    ("soft_l1", "a declared b, or method='ordinary'", lambda: monthly(options=SOFT, b_bounds=(0, 1))),
    ("soft_l1", "a declared b, or method='ordinary'", lambda: decline.fit_interval_rate(
        INTERVALS, periods=PERIODS, options=SOFT, b_bounds=(0, 1), **WINDOW)),
    ("soft_l1", "a declared b, or method='ordinary'", lambda: compare(options=SOFT, b_bounds=(0, 1))),
    ("b_grid", "use b_bounds", lambda: monthly(options=TRANSFORMED, b_grid=(0, 0.5, 1))),
    ("b_grid", "use b_bounds", lambda: compare(options=TRANSFORMED, b_grid=(0, 0.5, 1))),
    ("b=None", "use a declared b", lambda: cumulative(None)),
    ("start_rule", "use start", lambda: monthly(options=ORDINARY, b=0.5, start_rule="latest_peak")),
    ("start_rule", "use start", lambda: compare(options=ORDINARY, b=0.5, start_rule="latest_peak")),
])
def test_a_deprecated_option_names_its_replacement_and_the_callers_line(old, replacement, run):
    seen = messages(run)
    assert seen and {item.filename for item in seen} == {__file__}, seen
    (text,) = {str(item.message) for item in seen}
    assert old in text.partition(" is deprecated")[0] and replacement in text


def test_a_comparison_gives_each_notice_once():
    candidates = [decline.ArpsRateCandidate(label=label, **options) for label, options in (
        ("a", dict(options=SOFT, b_bounds=(0, 1))), ("b", dict(options=SOFT, b_bounds=(0, 0.9))),
        ("c", dict(options=TRANSFORMED, b_grid=(0, 1))), ("d", dict(options=TRANSFORMED, b_grid=(0, 0.5))))]
    for _ in range(2):  # A second call tells again.
        seen = messages(lambda: decline.compare_monthly_rate_curves(
            MONTHLY, history_start=START, test_start=MONTHS[11], test_stop=MONTHS[14], start_rule="latest_peak",
            candidates=candidates))
        assert sorted(str(item.message).partition(" is ")[0] for item in seen) == [
            "b_grid", "method='soft_l1' and free b", "start_rule"]
        assert {item.filename for item in seen} == {__file__}


@pytest.mark.parametrize("run", [
    lambda: decline.SegmentedTHM.from_annual_secant(annual_secant=0.6, **THM).volume(1, 900),
    lambda: decline.fit_rate_time(RATES, SOFT, origin=START, b=0.5),
    lambda: decline.fit_rate_time(RATES, ORDINARY, origin=START, b_bounds=(0, 1)),
    lambda: sensitivity(SOFT), lambda: cumulative(0.5), lambda: monthly(options=SOFT, b=0.5),
    lambda: monthly(options=ORDINARY, b_bounds=(0, 1), start=MONTHS[2]),
    lambda: compare(options=SOFT, b=0.5),
    # It stays experimental, with its own rule for the start, until a solved case is found.
    lambda: decline.fit_monthly_rate_duong(MONTHLY, start_rule="latest_peak", **WINDOW, options=decline.DuongRateOptions(
        origin=date(2023, 12, 1), anchor=START, rate_bounds_bbl_day=(1, 5000), a_bounds=(0.05, 15),
        m_bounds=(1.01, 3), method="ordinary")),
])
def test_the_replacements_are_silent(run):
    assert messages(run) == []


def test_the_interval_fit_refuses_transformed_rates_by_name():
    options = decline.TransformedRateOptions(**BOUNDS, method="soft_l1", transform_scale=0.1, loss_scale_bbl_day=5)
    reply = call("decline.fit_interval_rate", {
        "reports": [to_dict(row) for row in INTERVALS], "periods": [to_dict(row) for row in PERIODS],
        "history_start": START.isoformat(), "cutoff": MONTHS[-1].isoformat(), "b": 0.5, "options": to_dict(options)})
    assert reply["error"]["code"] == "invalid_options"


@pytest.mark.parametrize("terminal, code, field, limit", [
    (decline.THMHyperbolicTerminal(at_days=92.9, b=0.2), "invalid_terminal", "terminal.at_days", (e + 1) * 25),
    (decline.THMHyperbolicTerminal(at_days=24, b=0.2), "invalid_terminal", "terminal.at_days", (e + 1) * 25),
    (decline.THMHyperbolicTerminal(at_days=400, b=0.8), "invalid_terminal", "terminal.b", 0.75),
    (decline.THMExponentialTerminal(annual_tangent=0.95), "invalid_terminal_decline", "terminal.annual_tangent",
     0.75072466),
])
def test_a_terminal_that_cannot_start_is_refused_with_its_limit(terminal, code, field, limit):
    with pytest.raises(WellkitError) as caught:
        decline.SegmentedTHM(decline_per_day=0.01, terminal=terminal, **THM)
    assert (caught.value.code, caught.value.field) == (code, field)
    assert repr(limit) in str(caught.value)


def test_the_limit_that_a_refusal_prints_is_accepted():
    rng = Random(3)
    for _ in range(400):
        final_b = rng.choice((0, rng.uniform(0, 2)))
        curve = dict(q0_bbl_day=500, decline_per_day=10**rng.uniform(-5, -2), telf_days=rng.uniform(2, 400),
                     final_b=final_b, initial_b=rng.uniform(final_b, 2))
        plain = decline.SegmentedTHM(**curve)
        knot = plain.knots_days[-1]
        with pytest.raises(WellkitError) as caught:
            decline.SegmentedTHM(**curve, terminal=decline.THMExponentialTerminal(annual_tangent=1 - 1e-15))
        limit = float(re.search(r"at most (\S+),", str(caught.value))[1])
        for tangent in (limit, nextafter(limit, 0)):
            tail = decline.SegmentedTHM(**curve, terminal=decline.THMExponentialTerminal(annual_tangent=tangent))
            assert tail.knots_days[-1] == pytest.approx(knot, rel=1e-9)
            assert tail.D(3 * knot) == pytest.approx(plain.D(knot), rel=1e-9)


def test_a_terminal_on_the_last_knot_is_accepted():
    knot = (e + 1) * 25
    curve = decline.SegmentedTHM(decline_per_day=0.01, terminal=decline.THMHyperbolicTerminal(at_days=knot, b=0.2), **THM)
    assert (curve.knots_days[-1], curve.b(knot)) == (knot, 0.2)
