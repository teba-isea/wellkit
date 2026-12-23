from datetime import date, datetime, timedelta
from math import exp, nextafter

import pytest

from wellkit import WellkitError, decline


START = date(2024, 1, 1)
STOP = START + timedelta(days=61)


def at(days):
    return START + timedelta(days=days)


def points():
    return [decline.RatePoint(at(t), 120 * exp(-.02 * t)) for t in (2, 5, 13, 22, 36, 60)]


def options(**overrides):
    fields = {"rate_bounds_bbl_day": (1, 200), "decline_bounds_per_day": (0, .1)}
    fields.update(overrides)
    return decline.RateTimeOptions(**fields)


def fit(rows, *, options, **kwargs):
    return decline.fit_rate_time(rows, options, origin=START, start=START, stop=STOP, **kwargs)


def test_fit_uses_declared_anchor_and_original_indices():
    rows = [decline.RatePoint(at(-1), -1), *points(), decline.RatePoint(STOP, "excluded")]
    result = fit(iter(rows), options=options(), b=0)
    assert result.model.anchor == START
    assert result.model.q0_bbl_day == pytest.approx(120)
    assert result.model.decline_per_day == pytest.approx(.02)
    assert result.selected_indices == result.fit_indices == (1, 2, 3, 4, 5, 6)
    assert result.consensus_indices is None
    assert result.predicted_rates_bbl_day == pytest.approx([row.rate_bbl_day for row in points()])
    assert result.trials_attempted == result.hypotheses_solved == 0


def test_declared_active_bounds_and_free_b_domain():
    result = fit(points(), b=0, options=options(rate_bounds_bbl_day=(10, 100)))
    assert result.model.q0_bbl_day == pytest.approx(100)
    assert "rate_upper" in result.active_constraints
    result = fit(points(), b_bounds=(.2, .8), options=options())
    assert result.status == "bound_limited" and result.model is None
    assert "b_lower" in result.active_constraints


@pytest.mark.parametrize("rows", [
    [*points(), decline.RatePoint(at(60), 10)],
    [*points(), decline.RatePoint(at(30), 10)],
    [*points(), decline.RatePoint(at(60), float("inf"))],
    [*points(), decline.RatePoint(datetime(2025, 1, 1), 10)],
])
def test_invalid_observations(rows):
    with pytest.raises(WellkitError) as error:
        fit(rows, b=0, options=options())
    assert error.value.code == "invalid_observation"


@pytest.mark.parametrize(("spec", "settings", "code"), [
    ({}, options(), "invalid_b"),
    ({"b": False}, options(), "invalid_b"),
    ({"b": .5, "b_bounds": (0, 1)}, options(), "invalid_b"),
    ({"b_bounds": (0, 1.1)}, options(), "invalid_b"),
    ({"b": 0}, options(rate_bounds_bbl_day=(0, 200)), "invalid_options"),
    ({"b": 0}, options(method="soft_l1"), "invalid_options"),
    ({"b": 0}, options(method="ordinary", loss_scale_bbl_day=1), "invalid_options"),
    ({"b": 0}, options(method="ransac", ransac=decline.RansacControls(
        seed=0, threshold_bbl_day=0, trials=10)), "invalid_options"),
    ({"b": 0}, options(max_nfev=0), "invalid_options"),
])
def test_rejects_invalid_controls(spec, settings, code):
    with pytest.raises(WellkitError) as error:
        fit(points(), options=settings, **spec)
    assert error.value.code == code


def test_ransac_rejects_inadequate_consensus():
    rows = [decline.RatePoint(at(day), rate)
            for day, rate in enumerate((143, 138, 126, 101, 98, 60, 36, 33, 15))]
    settings = options(method="ransac", ransac=decline.RansacControls(
        seed=3, threshold_bbl_day=1e-6, trials=20))
    with pytest.raises(WellkitError) as error:
        fit(rows, b=0, options=settings)
    assert error.value.code == "no_consensus"


def sensitivity(threshold, **overrides):
    fields = {"start": START, "stop": STOP, "as_of": STOP, "b_scenarios": (0, 1),
              "historical_bbl": 1500, "options": options()}
    fields.update(overrides)
    return decline.eur_sensitivity(iter(points()), minimum_rate_bbl_day=threshold, **fields)


def test_eur_cutoff_equal_to_current_rate_and_next_float_below():
    q = fit(points(), b=0, options=options()).model.rate(STOP)
    exact = sensitivity(q, b_scenarios=(0,))
    assert exact.scenarios[0].remaining_days == exact.scenarios[0].remaining_bbl == 0
    assert exact.eur_min_bbl == exact.eur_max_bbl == 1500

    below = sensitivity(nextafter(q, 0), b_scenarios=(0,))
    assert below.scenarios[0].remaining_days > 0
    assert below.scenarios[0].remaining_bbl > 0


def test_eur_range_keeps_projection_failure_and_its_fit():
    band = sensitivity(nextafter(0, 1))
    valid, failed = band.scenarios
    assert valid.error_code is None and valid.eur_bbl > band.historical_bbl
    assert failed.error_code == "numeric_range" and failed.fit.model.b == 1
    assert failed.eur_bbl is failed.remaining_days is failed.remaining_bbl is None
    assert band.eur_min_bbl == band.eur_max_bbl == valid.eur_bbl


@pytest.mark.parametrize(("overrides", "code"), [
    ({"as_of": at(60)}, "invalid_eur"),
    ({"historical_bbl": -1}, "invalid_eur"),
    ({"b_scenarios": ()}, "invalid_scenarios"),
    ({"b_scenarios": (0, 0)}, "invalid_scenarios"),
    ({"b_scenarios": (float("nan"),)}, "invalid_scenarios"),
])
def test_rejects_invalid_eur_request(overrides, code):
    with pytest.raises(WellkitError) as error:
        sensitivity(10, **overrides)
    assert error.value.code == code
