from pathlib import Path
from runpy import run_path


def test_synthetic_ratio_comparison():
    root = Path(__file__).resolve().parents[1]
    run_path(str(root / "evaluation/evaluate_ratio_comparison.py"))["evaluate"]()
