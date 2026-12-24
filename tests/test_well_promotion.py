"""Run the acceptance cases of wellkit.well and tubing.inflow_corners against the installed package."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_well_functions_reproduce_their_cases_through_json():
    subprocess.run([sys.executable, "-I", str(ROOT / "evaluation/evaluate_well_promotion.py")],
                   check=True)
