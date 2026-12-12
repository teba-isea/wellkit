"""Independent checks of the research fit through the public decline model."""

from datetime import date
from decimal import Decimal
from itertools import accumulate, pairwise
from math import exp
from pathlib import Path
from runpy import run_path

import pytest

from wellkit import WellkitError, decline

weighted_model = run_path(
    str(Path(__file__).resolve().parents[1] / "evaluation" / "dca_weighted.py")
)["weighted_model"]

# January through June 2024, including leap February.
DAYS = [31, 29, 31, 30, 31, 30]
EDGES = list(accumulate(DAYS, initial=0))


def _history(volumes: list[float]) -> list[decline.MonthlyVolume]:
    return [
        decline.MonthlyVolume(date(2024, i, 1), value)
        for i, value in enumerate(volumes, 1)
    ]


def _exponential(d: float) -> list[decline.MonthlyVolume]:
    # Use high precision to difference endpoints even for small declines.
    decline_per_day = Decimal(str(d))
    endpoints = [(-decline_per_day * t).exp() for t in EDGES]
    return _history(
        [float(80 / decline_per_day * (a - b)) for a, b in pairwise(endpoints)]
    )


@pytest.mark.parametrize("d", [0.004, 2e-8, 0.999])
def test_known_exponential_and_calendar_forecast(d: float):
    model = weighted_model(_exponential(d)[:-1])
    assert isinstance(model, decline.Arps)
    assert model.anchor == date(2024, 1, 1)
    assert model.b == 0
    assert model.decline_per_day == pytest.approx(d, rel=1e-5, abs=0)
    assert model.q0_bbl_day == pytest.approx(80, rel=1e-8)
    actual = decline.forecast(model, as_of=date(2024, 5, 31), months=1)[1]
    assert actual.month_end == date(2024, 6, 30)
    assert actual.volume_bbl == pytest.approx(_exponential(d)[-1].volume_bbl, rel=1e-8)


def test_constant_uses_exact_zero_decline():
    model = weighted_model(_history([10 * days for days in DAYS]))
    assert model.decline_per_day == 0
    assert model.q0_bbl_day == pytest.approx(10)


@pytest.mark.parametrize("volume", [0, -1, float("inf"), float("nan")])
def test_rejects_invalid_monthly_volume(volume: float):
    with pytest.raises(WellkitError) as error:
        weighted_model(_history([300, 290, volume, 270]))
    assert error.value.code == ("measured_zero" if volume == 0 else "invalid_volume")


@pytest.mark.parametrize("half_life", [0, -1, float("inf"), float("nan"), True])
def test_rejects_invalid_half_life(half_life: float):
    with pytest.raises(WellkitError) as error:
        weighted_model(_exponential(0.004), half_life)
    assert error.value.code == "invalid_model"


def test_rejects_short_unidentifiable_and_upper_bound_fits():
    rows = _exponential(0.004)
    with pytest.raises(WellkitError) as error:
        weighted_model(rows[:2])
    assert error.value.code == "insufficient_data"
    with pytest.raises(WellkitError) as error:
        weighted_model(rows, half_life=0.001)
    assert error.value.code == "unidentifiable"
    with pytest.raises(WellkitError) as error:
        weighted_model(_exponential(1.02))
    assert error.value.code == "upper_boundary"


def test_shorter_half_life_follows_recent_lower_production():
    rows = _history([days * rate for days, rate in zip(DAYS, [100] * 3 + [60] * 3)])
    slow = weighted_model(rows)
    fast = weighted_model(rows, half_life=1)
    cutoff = date(2024, 6, 30)
    slow_error = abs(
        decline.forecast(slow, as_of=cutoff, months=1)[1].volume_bbl - 31 * 60
    )
    fast_error = abs(
        decline.forecast(fast, as_of=cutoff, months=1)[1].volume_bbl - 31 * 60
    )
    assert fast_error < slow_error


def test_noisy_fit_matches_weighted_normal_equations():
    volumes = [2800.0, 2360.0, 2280.0, 1950.0, 1700.0, 1530.0]
    weights = [2 ** ((i - 5) / 3) for i in range(6)]

    def normal_equation(d: float) -> tuple[float, float]:
        # Write monthly production as (q0 / D) times the difference between
        # endpoint exponentials. Solve the two first-order conditions.
        endpoints = [exp(-d * t) for t in EDGES]
        basis = [a - b for a, b in pairwise(endpoints)]
        slopes = [
            a - b for a, b in pairwise([-t * e for t, e in zip(EDGES, endpoints)])
        ]
        c = sum(w * a * y for w, a, y in zip(weights, basis, volumes)) / sum(
            w * a**2 for w, a in zip(weights, basis)
        )
        slope = sum(
            w * (c * a - y) * s for w, a, y, s in zip(weights, basis, volumes, slopes)
        )
        return slope, c * d

    lo, hi = 0.001, 0.01
    assert normal_equation(lo)[0] < 0 < normal_equation(hi)[0]
    for _ in range(50):
        mid = (lo + hi) / 2
        if normal_equation(mid)[0] < 0:
            lo = mid
        else:
            hi = mid
    expected_d = (lo + hi) / 2
    model = weighted_model(_history(volumes), half_life=3)
    assert model.decline_per_day == pytest.approx(expected_d, rel=1e-7)
    assert model.q0_bbl_day == pytest.approx(normal_equation(expected_d)[1], rel=1e-7)
