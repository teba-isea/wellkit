"""Run the acceptance cases of the promoted decline curves and options on the installed package."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_promoted_curves_and_options_reproduce_their_cases():
    subprocess.run([sys.executable, "-I", str(ROOT / "evaluation/evaluate_decline_promotion.py")], check=True)
