"""Floating-point and API boundary regressions for the experimental routes."""

from math import log, nextafter, ulp
from sys import float_info

import pytest

from wellkit import WellkitError, decline, series
from wellkit.serialize import dumps


def test_smooth_model_is_python_only():
    curve = decline.SmoothTHM(q0_bbl_day=1, decline_per_day=0.01, final_b=1, telf_days=10)
    with pytest.raises(WellkitError) as error:
        dumps(curve)
    assert error.value.code == "unsupported_serialization"


@pytest.mark.parametrize(("count", "code"), [
    pytest.param(-(10**5000), "invalid_count", id="huge-negative"),
    pytest.param(10**5000, "numeric_range", id="huge-positive"),
])
def test_log_time_grid_reports_unrepresentable_counts(count, code):
    with pytest.raises(WellkitError, match="count must be from 2 through") as error:
        series.log_time_grid(1, 2, count=count)
    assert error.value.code == code and error.value.field == "count"


def test_unrepresentable_smooth_interval_raises_typed_error():
    curve = decline.SmoothTHM(q0_bbl_day=float_info.max, decline_per_day=0.001,
                              final_b=1, telf_days=10)
    with pytest.raises(WellkitError) as error:
        curve.volume(0, 2)
    assert error.value.code == "numeric_range"


def test_bourdet_preserves_adjacent_times_and_small_values():
    start = 1e100
    middle, stop = nextafter(start, float("inf")), start + 2 * ulp(start)
    y = ulp(0.0)
    result = series.bourdet_derivative((start, middle, stop), (0, y, y), smoothing_decades=0)
    expected = y / (ulp(start) / start)
    assert result == pytest.approx((expected, expected / 2, 0.0), rel=1e-14, abs=0)


def test_bourdet_distinguishes_intermediate_overflow_from_unrepresentable_slope():
    large = float_info.max
    result = series.bourdet_derivative((1, 100), (-large, large), smoothing_decades=0)
    expected = large * (2 / log(100))
    assert result == pytest.approx((expected, expected))
    with pytest.raises(WellkitError) as error:
        series.bourdet_derivative((1, 2), (-large, large), smoothing_decades=0)
    assert error.value.code == "numeric_range"
