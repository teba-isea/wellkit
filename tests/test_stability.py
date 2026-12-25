"""Every public name of the installed package is stable, and importing it is silent."""

import importlib
import inspect
import pkgutil
import subprocess
import sys
from pathlib import Path

import pytest

import wellkit
from wellkit._removed import MODULES as REMOVED_MODULES


PUBLIC = sorted(module.name for module in pkgutil.iter_modules(wellkit.__path__)
                if not module.name.startswith("_") and module.name not in REMOVED_MODULES)
ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("name", PUBLIC)
def test_every_public_name_is_stable(name):
    module = importlib.import_module(f"wellkit.{name}")
    if name == "serialize":  # The codec functions, exported at the root too.
        assert module.__all__ == ["to_dict", "from_dict", "dumps", "loads"]
        return
    assert module.__stability__ == "stable"
    for export in module.__all__:
        value = getattr(module, export)
        if inspect.isclass(value) or inspect.isfunction(value):
            assert value.__stability__ == "stable", export
        if inspect.isclass(value):
            members = [member for member in vars(value).values() if isinstance(member, property)]
            assert not [m for m in members if getattr(m, "__stability__", "stable") != "stable"], export


def test_nothing_experimental_is_left_at_the_root():
    assert wellkit.__all__ == ["WellkitError", "__version__", "call", "dumps", "from_dict", "loads",
                               "to_dict"]
    with pytest.raises(ImportError, match="ExperimentalWarning was removed"):
        from wellkit import ExperimentalWarning  # noqa: F401


@pytest.mark.parametrize("name", ["wellkit", *(f"wellkit.{name}" for name in PUBLIC)])
def test_stable_imports_are_silent(name):
    code = """
import importlib
import sys

importlib.import_module(sys.argv[1])
assert {"numpy", "scipy"}.isdisjoint(sys.modules)
"""
    result = subprocess.run([sys.executable, "-I", "-W", "error", "-c", code, name],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""


def test_original_root_module_attributes_resolve():
    code = """
import importlib
import wellkit

for name in ("decline", "production", "series", "serialize", "typewell"):
    assert name in dir(wellkit)
    assert getattr(wellkit, name) is importlib.import_module("wellkit." + name)
"""
    subprocess.run([sys.executable, "-I", "-W", "error", "-c", code], check=True)


def test_promoted_operations_match_hand_worked_cases():
    subprocess.run([sys.executable, "-I", str(ROOT / "evaluation/evaluate_stable_operations.py")], check=True)


def test_fractional_decline_members_are_silent_and_stable():
    code = """
import warnings
from datetime import date
from wellkit.decline import Duong

with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always", UserWarning)
    origin = date(2024, 1, 1)
    anchor = date(2024, 1, 2)
    model = Duong(origin, anchor, 10, 1, 2)
    assert model.rate(anchor) == 10
    assert Duong.from_day_one(origin=origin, q1_bbl_day=10, a=1, m=2) == model
    assert model.rate_at_age(1) == 10
    assert model.cumulative_at_age(1) == model.volume_between_ages(0, 1)
assert not caught, caught
"""
    subprocess.run([sys.executable, "-I", "-c", code], check=True)


def test_kestin_is_stable(tmp_path):
    code = """
import json
import warnings
from wellkit import call, from_dict, dumps, loads, fluids

warnings.simplefilter("error", UserWarning)
request = {"temperature_c": 75, "pressure_mpa": 20, "nacl_molality": 2.5}
viscosity = fluids.water_viscosity_kestin(**request)
assert loads(dumps(viscosity)) == viscosity
response = json.loads(json.dumps(call("fluids.water_viscosity_kestin", request)))
assert response["ok"], response
assert from_dict(response["result"]) == viscosity
"""
    result = subprocess.run(
        [sys.executable, "-I", "-c", code], cwd=tmp_path, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
