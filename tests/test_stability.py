"""Check the documented tiers and the import behavior of the installed package."""

import importlib
import re
import subprocess
import sys
from pathlib import Path

import pytest


STABLE = ("production", "decline", "typewell", "series")
EXPERIMENTAL = ("fluids", "reservoir", "spatial", "sweep", "patterns")
POLICY = Path(__file__).resolve().parents[1] / "docs" / "stability.md"


@pytest.mark.parametrize("name", ["wellkit", *(f"wellkit.{name}" for name in STABLE)])
def test_stable_imports_are_silent(name):
    code = """
import importlib
import sys

importlib.import_module(sys.argv[1])
assert set(sys.argv[2:]).isdisjoint(sys.modules), sys.argv
"""
    result = subprocess.run(
        [sys.executable, "-I", "-W", "error", "-c", code, name,
         *(f"wellkit.{name}" for name in EXPERIMENTAL)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""


@pytest.mark.parametrize("name", EXPERIMENTAL)
def test_experimental_import_warns_once_per_process(name):
    code = """
import importlib
import sys
import warnings

name = sys.argv[1]
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    module = importlib.import_module(name)
    assert len(caught) == 1, caught

    assert importlib.import_module(name) is module
    importlib.reload(module)
    del sys.modules[name]
    importlib.import_module(name)

from wellkit import ExperimentalWarning

assert issubclass(ExperimentalWarning, UserWarning)
assert len(caught) == 1, caught
warning = caught[0]
assert warning.category is ExperimentalWarning, warning
assert name in str(warning.message), warning
assert "docs/stability.md" in str(warning.message), warning
"""
    result = subprocess.run(
        [sys.executable, "-I", "-c", code, f"wellkit.{name}"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""


def test_stability_metadata_matches_policy():
    expected = {f"wellkit.{name}": "stable" for name in STABLE}
    expected.update({f"wellkit.{name}": "experimental" for name in EXPERIMENTAL})
    rows = re.findall(
        r"^\| `(wellkit\.\w+)` \| (stable|experimental) \|$",
        POLICY.read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    assert len(rows) == len(expected)
    assert dict(rows) == expected
    actual = {name: importlib.import_module(name).__stability__ for name in expected}
    assert actual == expected


def test_documented_free_b_exceptions_match_public_exports():
    rows = re.findall(
        r"^\| `(wellkit\.(?:decline|production)\.\w+)` \| (Entire export|With `\w+`) \|$",
        POLICY.read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    documented = dict(rows)
    assert len(rows) == len(documented)

    actual = {}
    for name in STABLE:
        module = importlib.import_module(f"wellkit.{name}")
        for export in module.__all__:
            if getattr(getattr(module, export), "__stability__", None) == "experimental":
                actual[f"{module.__name__}.{export}"] = "Entire export"

    shared = {
        "wellkit.decline.fit_monthly": "FreeB",
        "wellkit.decline.fit_rate_time": "RateTimeFreeB",
        "wellkit.decline.fit_late": "LateFreeB",
        "wellkit.production.forecast_monthly": "FreeB",
        "wellkit.production.compare_monthly": "FreeB",
        "wellkit.production.compare_monthly_or_persistence": "FreeB",
    }
    for qualified_name, model in shared.items():
        module_name, export = qualified_name.rsplit(".", 1)
        module = importlib.import_module(module_name)
        assert export in module.__all__
        assert callable(getattr(module, export))
        assert actual[f"wellkit.decline.{model}"] == "Entire export"

    assert len(actual) == 5
    assert documented == actual | {name: f"With `{model}`" for name, model in shared.items()}
