"""The Duong checks of the rate-curve evaluator, run on the installed preview.

The cases, the expected values and the checking code are those of
``evaluation/evaluate_rate_curves.py``; this script gives it the Duong fit and candidate.
"""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

from wellkit_preview import decline
from wellkit_preview._kernels import duong

SOURCE = Path(__file__).resolve().parents[2] / "evaluation/evaluate_rate_curves.py"
spec = spec_from_file_location("evaluate_rate_curves", SOURCE)
checks = module_from_spec(spec)
spec.loader.exec_module(checks)


class Api(checks.Api):
    def __init__(self, public_only):
        super().__init__(public_only)
        self.routes["duong"] = (
            checks.with_public(duong.fit, decline.fit_monthly_rate_duong),
            {"DuongRateOptions": decline.DuongRateOptions},
            "wellkit_preview kernel and wellkit_preview.decline.fit_monthly_rate_duong")
        arps = super().load("comparison")[1]["ArpsRateCandidate"]
        self.routes["comparison"] = (
            decline.compare_monthly_rate_curves,
            {"ArpsRateCandidate": arps, "DuongRateCandidate": decline.DuongRateCandidate},
            "wellkit_preview.decline.compare_monthly_rate_curves")


def fit_start(values):
    values = dict(values)
    if "initial" in values:
        values["initial"] = tuple(values["initial"])
    return duong.FitStart(**values)


checks.PREVIEW, checks.Api, checks.fit_start = True, Api, fit_start
sys.exit(checks.main([]))
