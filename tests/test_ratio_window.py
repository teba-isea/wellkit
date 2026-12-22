"""Public contract for monthly ratio selection and water cut."""

import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

import pytest

from wellkit import WellkitError, call, decline, multiphase as mp, ratio_fit as rf


MONTHS = tuple(date(2024, month, 1) for month in range(1, 7))
BASIS = mp.GasStandard(14.73, 60)


def records(volumes):
    return [decline.MonthlyVolume(month, volume)
            for month, volume in zip(MONTHS, volumes, strict=True)]


def derive(oil, water, **options):
    return rf.derive_monthly_ratios("WOR", oil, water, gas_basis=BASIS, **options)


def test_two_exclusions_keep_their_primary_coordinates():
    oil = records([100, 100, 0, 100, 100, 100])
    water = records([10, 20, 30, 40, 50, 60])
    missing = [*water[:1], *water[2:]]
    with pytest.raises(WellkitError) as caught:
        derive(oil, missing)
    assert caught.value.code == "missing_month"
    with pytest.raises(WellkitError) as caught:
        derive(oil, water)
    assert caught.value.code == "zero_primary"

    history = derive(oil, reversed(missing), allow_missing_associated=True, allow_zero_primary=True)
    assert [(x.month, x.reason) for x in history.exclusions] == [
        (MONTHS[1], "missing_associated"),
        (MONTHS[2], "zero_primary"),
    ]
    assert [o.cumulative_primary for o in history.observations] == [50, 150, 200, 250, 350, 450]
    assert [o.value for o in history.observations] == [0.1, None, None, 0.4, 0.5, 0.6]

    fit = rf.fit_monthly_ratio(history, domain="cumulative", method="linear", stop=MONTHS[5])
    assert fit.fit_months == (MONTHS[0], *MONTHS[3:5])
    assert fit.skipped_months == (*MONTHS[1:3], MONTHS[5])
    assert [(x.month, x.reason) for x in fit.exclusions] == [
        (MONTHS[1], "missing_associated"), (MONTHS[2], "zero_primary"),
        (MONTHS[5], "outside_window"),
    ]
    assert fit.through == MONTHS[-1]
    assert fit.slope == pytest.approx(0.475)
    future = [decline.MonthlyVolume(date(2024, 7, 1), 100)]
    projection = rf.project_monthly_ratios(fit, future, gas_basis=BASIS, extrapolate=True)
    assert projection.values[0].value == pytest.approx(11 / 14)

    with pytest.raises(WellkitError) as caught:
        derive([*oil[:1], *oil[2:]], missing, allow_missing_associated=True, allow_zero_primary=True)
    assert caught.value.code == "missing_month"


def test_missing_associated_option_does_not_allow_extra_months():
    oil = records([100] * 6)
    extra = decline.MonthlyVolume(date(2024, 7, 1), 20)
    with pytest.raises(WellkitError) as caught:
        derive(oil, [*oil[1:], extra], allow_missing_associated=True)
    assert caught.value.code == "ratio_coverage"


def test_empty_associated_series_keeps_primary_history():
    history = derive(records([100] * 6), [], allow_missing_associated=True)
    assert [item.month for item in history.exclusions] == list(MONTHS)
    assert {item.reason for item in history.exclusions} == {"missing_associated"}
    with pytest.raises(WellkitError) as caught:
        rf.fit_monthly_ratio(history, domain="time", method="linear")
    assert caught.value.code == "insufficient_history"


@pytest.mark.parametrize(("options", "code"), [
    ({"start": date(2024, 1, 2)}, "invalid_month"),
    ({"stop": datetime(2024, 6, 1)}, "invalid_month"),
    ({"start": MONTHS[2], "stop": MONTHS[2]}, "invalid_window"),
    ({"start": MONTHS[4]}, "insufficient_history"),
    ({"exclude_zero_ratios": 1}, "invalid_exclusion"),
])
def test_invalid_fit_selection(options, code):
    oil = records([100] * 6)
    with pytest.raises(WellkitError) as caught:
        rf.fit_monthly_ratio(derive(oil, oil), domain="time", method="linear", **options)
    assert caught.value.code == code


@pytest.mark.parametrize("operation", [
    "ratio_fit.derive_monthly_ratios", "ratio_fit.fit_monthly_ratio", "multiphase.water_cut",
])
def test_operations_are_python_only(operation):
    assert call(operation, {})["error"]["code"] == "unknown_operation"


@pytest.mark.parametrize("name", ["evaluate_ratio_fit.py", "evaluate_multiphase.py"])
def test_installed_public_api_expectations(name, tmp_path):
    evaluator = Path(__file__).resolve().parents[1] / "evaluation" / name
    result = subprocess.run([sys.executable, "-I", str(evaluator)], cwd=tmp_path,
                            capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
