"""Run the acceptance cases of the monthly forecast with fallback against the installed package."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_forecast_reproduces_its_acceptance_cases():
    subprocess.run([sys.executable, "-I", str(ROOT / "evaluation/evaluate_monthly_fallback_promotion.py")],
                   check=True)
