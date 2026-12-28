"""Public regressions for staged production and cumulative diagnostics."""

from datetime import date, datetime, timedelta
from math import exp, expm1, fsum, hypot
from pathlib import Path

import pytest

from wellkit import WellkitError, call, decline, serialize

from ._classic_evaluator import EvaluatorTimeout, run_classic_evaluator

ORIGIN = date(2024, 1, 1)


def test_independent_classic_production_evaluator(tmp_path):
    script = Path(__file__).resolve().parents[1] / "evaluation" / "classic_production.py"
    result = run_classic_evaluator(script, tmp_path)
    assert result.returncode == 0, result.diagnostics()
    assert "Classic production acceptance passed using " in result.stdout
    print(result.diagnostics())


def test_evaluator_allows_slow_startup_with_a_separate_calculation_budget(tmp_path):
    script = tmp_path / "evaluator.py"
    script.write_text("import sys\nprint('calculation result')\nprint('calculation log', file=sys.stderr)\n")
    result = run_classic_evaluator(
        script, tmp_path, startup_code="from time import sleep\nsleep(2.5)",
        startup_timeout=30, calculation_timeout=2,
    )
    assert result.returncode == 0, result.diagnostics()
    assert result.startup_seconds >= 2.5
    assert result.stdout == "calculation result\n"
    assert result.stderr == "calculation log\n"


@pytest.mark.parametrize("phase", ["startup/imports", "calculation"])
def test_evaluator_kills_hung_child_and_retains_phase_output(tmp_path, phase):
    hang = "import sys, threading\nprint('entered phase', file=sys.stderr)\nthreading.Event().wait()"
    script = tmp_path / "evaluator.py"
    script.write_text(hang if phase == "calculation" else "raise AssertionError('unexpected calculation')")
    with pytest.raises(EvaluatorTimeout, match=f"evaluator {phase} exceeded") as error:
        run_classic_evaluator(
            script, tmp_path, startup_code=hang if phase == "startup/imports" else "",
            # Time enough for a child to start and print while the other workers use every processor.
            startup_timeout=3 if phase == "startup/imports" else 30, calculation_timeout=2,
        )
    run = error.value.run
    assert error.value.phase == phase
    assert run.returncode != 0
    assert run.stderr == "entered phase\n"
    assert (run.calculation_seconds is None) == (phase == "startup/imports")
    assert list(tmp_path.iterdir()) == [script]


@pytest.mark.parametrize("fails_in_startup", [True, False])
def test_evaluator_preserves_child_exit_and_traceback(tmp_path, fails_in_startup):
    failure = "raise RuntimeError('child failed')"
    script = tmp_path / "evaluator.py"
    script.write_text(failure if not fails_in_startup else "raise AssertionError('unexpected calculation')")
    result = run_classic_evaluator(script, tmp_path, startup_code=failure if fails_in_startup else "")
    assert result.returncode == 1
    assert "Traceback (most recent call last)" in result.stderr
    assert result.stderr.endswith("RuntimeError: child failed\n")
    assert (result.calculation_seconds is None) == fails_in_startup


def test_constant_plateau_and_decline_match_an_explicit_date_schedule():
    days = lambda n: ORIGIN + timedelta(days=n)
    schedule = decline.Schedule((
        decline.Segment(ORIGIN, days(30), 0, 0, "reset", 100),
        decline.Segment(days(30), days(91), .02, .5, "continuous"),
    ))
    staged = decline.ProductionCurve(ORIGIN, 100, .02, .5, plateau=decline.Plateau(30))
    forecasts = [decline.forecast(curve, as_of=date(2023, 12, 31), months=3)
                 for curve in (staged, schedule)]
    for actual, expected in zip(*forecasts):
        assert actual.month_end == expected.month_end
        assert actual.volume_bbl == pytest.approx(expected.volume_bbl, rel=1e-13)
        assert actual.rate_bbl_day == pytest.approx(expected.rate_bbl_day, rel=1e-13)


def test_nonzero_ramp_without_plateau_and_fractional_intervals():
    curve = decline.ProductionCurve(ORIGIN, 100, .01, 1, ramp=decline.Ramp(20, 2.5))
    assert curve.rate_at_days(1.25) == 60
    assert curve.rate_at_days(2.5) == 100
    assert curve.volume_between_days(.25, 1.75) == pytest.approx(78)
    assert curve.cumulative_at_days(2.5) == 150
    assert curve.terminal_start_days is None
    assert serialize.loads(serialize.dumps(curve)) == curve
    response = call("decline.forecast", {
        "curve": serialize.to_dict(curve), "as_of": "2024-01-31", "months": 1,
    })
    assert serialize.from_dict(response["result"]) == decline.forecast(
            curve, as_of=date(2024, 1, 31), months=1)


def test_fit_minimizes_noisy_cumulative_volume_residuals_in_bbl():
    # Build a perturbation orthogonal to both columns of the analytic exponential
    # cumulative Jacobian. Small perturbations preserve the known interior optimum.
    dates = (12, 47, 101)
    decline_rate, q0 = .025, 50
    g = [-expm1(-decline_rate * t) / decline_rate for t in dates]
    derivative = [(t * exp(-decline_rate * t) - value) / decline_rate for t, value in zip(dates, g)]
    perturbation = [g[j] * derivative[k] - g[k] * derivative[j]
                    for j, k in ((1, 2), (2, 0), (0, 1))]
    scale = hypot(*perturbation)
    noise = tuple(10 * x / scale for x in perturbation)
    datum = 1000
    for multiplier in (1, 1000):
        points = [
            decline.CumulativeTimePoint(ORIGIN + timedelta(days=t), multiplier * (datum + q0 * v + r))
            for t, v, r in zip(dates, g, noise)
        ]
        fit = decline.fit_cumulative_time(points, origin=ORIGIN,
                                          cumulative_origin_bbl=datum * multiplier,
                                          basis="surface", b=0, decline_bounds_per_day=(0, 1))
        assert fit.model.q0_bbl_day == pytest.approx(q0 * multiplier, rel=2e-8)
        assert fit.model.decline_per_day == pytest.approx(decline_rate, rel=2e-8)
        assert tuple(r / multiplier for r in fit.residuals_bbl) == pytest.approx(noise, abs=2e-5)
        assert fit.rmse_bbl / multiplier == pytest.approx(10 / 3 ** .5)


def test_fit_keeps_measured_zeros_and_reports_decline_bound():
    points = tuple(decline.CumulativeTimePoint(ORIGIN + timedelta(days=t), n)
                   for t, n in ((0, 0), (1, 0), (2, 0), (3, 100), (5, 400)))
    fit = decline.fit_cumulative_time(points, origin=ORIGIN, cumulative_origin_bbl=0,
                                      basis="surface", b=.5, decline_bounds_per_day=(0, 1))
    assert fit.active_constraints == ("decline_lower",)
    assert len(fit.residuals_bbl) == len(points)
    assert fit.residuals_bbl[0] == 0 and fit.residuals_bbl[1] < 0


@pytest.mark.parametrize("points, code", [
    (None, "invalid_observations"),
    ([None], "invalid_observations"),
    ([decline.CumulativeTimePoint(datetime(2024, 1, 1), 0)], "invalid_date"),
    ([decline.CumulativeTimePoint(ORIGIN, 1)], "invalid_cumulative"),
    ([decline.CumulativeTimePoint(ORIGIN, 0)] * 2, "invalid_times"),
])
def test_fit_rejects_invalid_observations(points, code):
    with pytest.raises(WellkitError) as error:
        decline.fit_cumulative_time(points, origin=ORIGIN, cumulative_origin_bbl=0,
                                    basis="surface", b=1, decline_bounds_per_day=(0, 1))
    assert error.value.code == code


def test_target_on_decline_bound_and_close_to_harmonic():
    result = decline.solve_target_eur(
        anchor=ORIGIN, historical_bbl=0, target_total_bbl=6000, q0_bbl_day=80,
        b=0, minimum_rate_bbl_day=20, decline_bounds_per_day=(.01, 1),
    )
    assert result.model.decline_per_day == .01
    for b in (0, 1e-12, 1 - 1e-12, 1):
        result = decline.solve_target_eur(
            anchor=ORIGIN, historical_bbl=1000, target_total_bbl=5000, q0_bbl_day=70,
            b=b, minimum_rate_bbl_day=11, decline_bounds_per_day=(0, 1),
        )
        assert result.remaining_bbl == pytest.approx(4000, rel=1e-13)
        assert result.end_rate_bbl_day == pytest.approx(11, rel=1e-13)


def test_cumulative_fit_passes_controls_to_bounded_solver(monkeypatch):
    from scipy import optimize

    calls = []
    original = optimize.minimize_scalar

    def minimize(score, **kwargs):
        calls.append(kwargs)
        return original(score, **kwargs)

    monkeypatch.setattr(optimize, "minimize_scalar", minimize)
    points = [decline.CumulativeTimePoint(ORIGIN + timedelta(days=t), -8000 * expm1(-.01 * t))
              for t in (20, 45, 90, 150)]
    options = dict(origin=ORIGIN, cumulative_origin_bbl=0, basis="surface", b=0,
                   decline_bounds_per_day=(0, .05))
    fit = decline.fit_cumulative_time(points, **options, max_iterations=64)
    assert fit.model.decline_per_day == pytest.approx(.01, rel=2e-8)
    assert calls
    for call_options in calls:
        assert call_options["method"] == "bounded"
        left, right = call_options["bounds"]
        assert 0 <= left < right <= 1
        assert call_options["options"] == {"xatol": 1e-11, "maxiter": 64}

    with pytest.raises(WellkitError) as error:
        decline.fit_cumulative_time(points, **options, max_iterations=1)
    assert error.value.code == "fit_not_converged"


def test_cumulative_fit_explicitly_compares_upper_bound_on_near_saturation():
    days = (10, 100, 1000, 5000)
    observed = (100, 100.0001, 100.0002, 100.0003)
    points = [decline.CumulativeTimePoint(ORIGIN + timedelta(days=t), n)
              for t, n in zip(days, observed)]
    fit = decline.fit_cumulative_time(points, origin=ORIGIN, cumulative_origin_bbl=0,
                                      basis="surface", b=.5, decline_bounds_per_day=(0, 100))

    # Independent fixed-D half-b primitive and linear least-squares amplitude.
    shape = tuple(t / (1 + 50 * t) for t in days)
    expected_rate = fsum(n * g for n, g in zip(observed, shape)) / fsum(g ** 2 for g in shape)
    residuals = tuple(n - expected_rate * g for n, g in zip(observed, shape))
    assert fit.active_constraints == ("decline_upper",)
    assert fit.model.decline_per_day == 100
    assert fit.model.q0_bbl_day == pytest.approx(expected_rate, rel=2e-13)
    assert fit.residuals_bbl == pytest.approx(residuals, abs=2e-11)
    assert fit.rmse_bbl == pytest.approx(hypot(*residuals) / 2, abs=2e-11)
    assert (fit.status, fit.identification) == ("converged", "identified")
