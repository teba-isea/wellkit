"""Public API checks for segmented THM and for the solver behind the fallback forecast."""

from importlib.metadata import requires
from math import e, inf, nextafter, ulp
import re
import subprocess
import sys

import pytest

from wellkit import WellkitError, decline as d, from_dict, to_dict


def test_wheel_requirements_and_deferred_import(tmp_path):
    dependencies = {re.match(r"^[\w-]+", item)[0]: item for item in requires("wellkit")}
    assert {"numpy", "scipy"} <= dependencies.keys()
    assert 'extra ==' not in dependencies["numpy"]
    assert 'extra ==' not in dependencies["scipy"]
    assert 'extra == "geodesy"' in dependencies["geographiclib"]
    assert dependencies.keys().isdisjoint({"petbox-dca", "decline-curve-analysis"})

    source = """
import sys
import wellkit
from wellkit import decline, production
assert not any(name.partition('.')[0] in {'numpy', 'scipy'} for name in sys.modules)
from datetime import date
rows = [decline.MonthlyVolume(date(2024, month, 1), 1000 - 50 * month) for month in range(1, 7)]
result = production.forecast_monthly_with_fallback(rows, as_of=date(2024, 6, 30), months=1,
                                                    method="lease_scaled")
assert result.source == 'fit'
assert {'numpy', 'scipy'} <= sys.modules.keys()
assert result.forecast[0].volume_bbl > 0
"""
    subprocess.run([sys.executable, "-I", "-c", source], cwd=tmp_path,
                   check=True, capture_output=True, text=True)


def test_missing_solver_error_and_standard_library_curve(tmp_path):
    source = """
import sys
sys.modules["numpy"] = None
sys.modules["scipy"] = None
from datetime import date
from wellkit import WellkitError, decline, production
assert decline.SegmentedTHM(q0_bbl_day=2, decline_per_day=.01, final_b=.5, telf_days=10).volume(0, 30) > 0
try:
    production.forecast_monthly_with_fallback(
        [decline.MonthlyVolume(date(2024, month, 1), 1000 - 50 * month) for month in range(1, 7)],
        as_of=date(2024, 6, 30), months=1)
except WellkitError as exc:
    assert exc.code == "missing_dependency"
    assert "NumPy and SciPy" in str(exc)
else:
    raise AssertionError("Missing dependencies must be reported")
"""
    subprocess.run([sys.executable, "-I", "-c", source], cwd=tmp_path,
                   check=True, capture_output=True, text=True)


def test_curve_rejections_and_json_scope():
    params = dict(q0_bbl_day=100, decline_per_day=.002, final_b=1, telf_days=18.25)
    curve = d.SegmentedTHM(**params)
    for name, value in [("q0_bbl_day", False), ("decline_per_day", 0), ("final_b", -ulp(1)),
                        ("final_b", nextafter(2, inf)), ("telf_days", 0), ("telf_days", inf)]:
        with pytest.raises(WellkitError):
            d.SegmentedTHM(**{**params, name: value})
    for day in (True, float("nan"), -1, inf):
        with pytest.raises(WellkitError, match="days = .* 0 or more"):
            curve.rate(day)
    for start, stop in [(2, 2), (2, 1)]:
        with pytest.raises(WellkitError) as error:
            curve.volume(start, stop)
        assert error.value.code == "invalid_interval"

    for b in (nextafter(1, 0), nextafter(1, inf)):
        near = d.SegmentedTHM(**{**params, "final_b": b})
        assert near.volume(100, 130) == pytest.approx(curve.volume(100, 130), rel=2e-14)
    assert curve.knots_days == (0, (e - 1) * 18.25, (e + 1) * 18.25)

    with pytest.raises(WellkitError) as error:
        d.effective_to_nominal(.5, interval=365.25, b=2, convention="secant", effective_unit="fraction")
    assert error.value.code == "invalid_b"
    assert from_dict(to_dict(curve)) == curve
