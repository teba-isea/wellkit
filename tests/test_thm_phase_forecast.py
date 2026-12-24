"""Run the acceptance cases of SegmentedTHM in the continuous forecasts on the installed package."""

import subprocess
import sys
import warnings
from datetime import date
from pathlib import Path

import pytest

from wellkit import ExperimentalWarning, decline, multiphase

ROOT = Path(__file__).resolve().parents[1]


def test_segmented_thm_forecasts_reproduce_their_cases_through_json():
    subprocess.run([sys.executable, "-I",
                    str(ROOT / "evaluation/evaluate_thm_phase_forecast.py")], check=True)


@pytest.mark.parametrize("forecast, unit, kinds", [
    (multiphase.forecast_oil_continuous, "STB/day", ("gor", "wor")),
    (multiphase.forecast_gas_continuous, "scf/day", ("cgr", "wgr")),
])
def test_only_the_smooth_curve_warns_in_python(forecast, unit, kinds, monkeypatch):
    monkeypatch.setattr("wellkit._warnings._warned", set())
    shape = dict(q0_bbl_day=100, decline_per_day=0.01, final_b=0.8, telf_days=40)

    def run(curve):
        return forecast(multiphase.PrimaryCurve(curve, unit, anchor=date(2024, 2, 1)),
                        start=date(2024, 2, 1), horizon=date(2024, 5, 1),
                        gas_basis=multiphase.GasStandard(14.73, 60),
                        **{kind: multiphase.ConstantRatio(kind.upper(), 1) for kind in kinds})

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert len(run(decline.SegmentedTHM(**shape)).rows) == 3
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        smooth = decline.SmoothTHM(**shape)
    with pytest.warns(ExperimentalWarning, match="with a SmoothTHM curve is experimental"):
        run(smooth)
