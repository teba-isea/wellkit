"""Run the acceptance cases of the promoted pump and diluent functions on the installed package."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_promoted_functions_reproduce_their_cases_through_json():
    subprocess.run([sys.executable, "-I",
                    str(ROOT / "evaluation/evaluate_pump_diluent_promotion.py")], check=True)
