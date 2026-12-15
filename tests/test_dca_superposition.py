"""Independent step arithmetic and observability controls for DCA-008."""

from math import exp, expm1
from pathlib import Path
from runpy import run_path

import pytest

engine = run_path(
    str(Path(__file__).resolve().parents[1] / "evaluation/dca_superposition.py")
)
transform = engine["transform"]


def test_three_exact_volume_steps_with_signed_reversal():
    # K = (8, 4, 2, 1), increments = (2, 0, -2, 1).
    unit = [8, 4, 2, 1]
    drawdown = [2, 2, 0, 1]
    daily = [16, 8, -12, 2]
    assert transform(unit, drawdown) == daily
    assert transform(daily, drawdown, inverse=True) == unit


def test_pressure_response_matches_direct_storage_evolution():
    # Dimensionless stirred tank: S' = d - S. Hold each input for one day.
    unit = [exp(-i) * (-expm1(-1)) for i in range(6)]
    drawdown = [1, 1, 0.5, 0.5, 1, 0]
    stored = 0
    daily = []
    for d in drawdown:
        delta = (d - stored) * (-expm1(-1))
        daily.append(delta)
        stored += delta
    assert transform(unit, drawdown) == pytest.approx(daily, rel=1e-10)
    assert transform(daily, drawdown, inverse=True) == pytest.approx(unit, rel=1e-10)


@pytest.mark.parametrize("kind", ["pressure", "volume"])
def test_missing_history_is_not_a_measured_zero(kind):
    daily: list[int | None] = [2, 1, 0, 5]
    pressure: list[int | None] = [1, 1, 0, 1]
    (pressure if kind == "pressure" else daily)[2] = None
    assert transform(daily, pressure, inverse=True) == [2, 1, None, None]
    assert transform([1, 2], [0, 1], inverse=True) == [None, None]


def test_causality_and_monthly_aliasing():
    early, late = (
        engine["pressures"](engine["SCHEDULES"][k]) for k in ("pulse", "shifted")
    )
    monthly = engine["monthly"]
    assert monthly(early) == monthly(late) == [27.5, 29, 31]
    unit = [1 / (1 + i) for i in range(91)]
    a, b = transform(unit, early), transform(unit, late)
    assert a[:12] == b[:12] == unit[:12]
    assert monthly(a)[0] != pytest.approx(monthly(b)[0])
    assert transform(a, early, inverse=True) == pytest.approx(unit, rel=1e-10)
    assert transform(a[:22], early[:22], inverse=True) == pytest.approx(
        unit[:22], rel=1e-10
    )
    with pytest.raises(ValueError):
        monthly(a[:-1])


def test_control_day_numbers_and_insufficient_pressure():
    u = [1.0] * 91
    pulse = engine["evaluate"](
        u, u, "pulse", engine["pressures"](engine["SCHEDULES"]["pulse"])
    )
    assert pulse["raw_day"] == 13
    assert pulse["recovered_day"] is None
    assert pulse["masked_usable_days"] == 12
    shut = engine["evaluate"](u, u, "shut", u[:12] + [0] * 7 + u[19:])
    assert shut["usable_days"] == 12
    assert shut["recovered"][12:] == [None] * 79


def test_invalid_histories_are_rejected():
    with pytest.raises(ValueError):
        transform([1, 2], [None])
    with pytest.raises(ValueError):
        transform([1, float("nan")], [1, 1])
