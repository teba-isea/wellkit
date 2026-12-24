"""Check the documented tiers and the import behavior of the installed package."""

import ast
import importlib
import inspect
import re
import subprocess
import sys
import tomllib
from collections.abc import Iterable
from dataclasses import is_dataclass
from pathlib import Path
from types import UnionType
from typing import Union, get_args, get_origin, get_type_hints

import pytest

from wellkit._warnings import _export_stability
from wellkit.serialize import _RECORDS


STABLE = ("production", "decline", "typewell", "series", "sweep", "patterns", "spatial", "fluids")
EXPERIMENTAL = ("reservoir", "multiphase", "ratio_fit",
                "production_clock", "statistical_decline", "statistical_batch", "well", "tubing",
                "pcp", "diagnostics", "diluent", "connectivity", "waterflood")
ROOT = Path(__file__).resolve().parents[1]
POLICY = (ROOT / "docs" / "stability.md").read_text(encoding="utf-8")
CATALOG = tomllib.loads((ROOT / "specs" / "catalog.toml").read_text(encoding="utf-8"))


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
         "numpy", "scipy", *(f"wellkit.{name}" for name in EXPERIMENTAL)],
        capture_output=True,
        text=True,
    )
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


# Every ratio_fit export is stable; the module keeps its tier for names added later.
@pytest.mark.parametrize("name", [name for name in EXPERIMENTAL if name != "ratio_fit"])
def test_experimental_export_warns_once_per_module(name):
    code = """
import importlib
import sys
import warnings

name = sys.argv[1]
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    module = importlib.import_module(name)
    assert not caught, caught
    if name in ("wellkit.statistical_decline", "wellkit.statistical_batch"):
        assert {"numpy", "scipy"}.isdisjoint(sys.modules)

    first = next(export for export in module.__all__
                 if getattr(vars(module)[export], "__stability__", module.__stability__) == "experimental")
    getattr(module, first)
    for export in module.__all__:
        getattr(module, export)
    assert importlib.import_module(name) is module
    getattr(importlib.reload(module), first)
    del sys.modules[name]
    getattr(importlib.import_module(name), first)

from wellkit import ExperimentalWarning

assert issubclass(ExperimentalWarning, UserWarning)
assert len(caught) == 1, caught
warning = caught[0]
assert warning.category is ExperimentalWarning, warning
assert f"{name} still has experimental API" in str(warning.message), warning
assert f"{name}.{first}" in str(warning.message), warning
assert "docs/stability.md" in str(warning.message), warning
"""
    result = subprocess.run(
        [sys.executable, "-I", "-c", code, f"wellkit.{name}"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert result.stderr == ""


def test_stable_operation_in_experimental_module(tmp_path):
    (tmp_path / "mixed_fixture.py").write_text(
        """
from dataclasses import dataclass
from wellkit._warnings import _warn_on_experimental_exports

__stability__ = "experimental"
__all__ = ["Result", "ExperimentalOption", "stable", "neighbour"]

@dataclass(frozen=True)
class Result:
    __stability__ = "stable"
    value: int

@dataclass(frozen=True)
class ExperimentalOption:
    __stability__ = "experimental"
    offset: int = 1

def stable(value: int, *, option: ExperimentalOption | None = ExperimentalOption()) -> Result:
    return Result(value + option.offset if option else value)

stable.__stability__ = "stable"

def neighbour():
    return -1

_warn_on_experimental_exports(__name__)
""",
        encoding="utf-8",
    )
    code = """
import sys
import warnings

from wellkit import ExperimentalWarning, call, from_dict
from wellkit._call import _OPERATIONS
from wellkit.serialize import _NAMES, _RECORDS, _module_records

sys.path.insert(0, sys.argv[1])
with warnings.catch_warnings():
    warnings.simplefilter("error", ExperimentalWarning)
    import mixed_fixture
    from mixed_fixture import Result, stable
    assert stable(3, option=None) == Result(3)

    records = _module_records(mixed_fixture)
    assert records == {"mixed_fixture.Result": Result}
    _RECORDS.update(records)
    _NAMES[Result] = "mixed_fixture.Result"
    _OPERATIONS["mixed_fixture.stable"] = (stable, 1)
    reply = call("mixed_fixture.stable", {"value": 3, "option": None})
    assert from_dict(reply["result"]) == Result(3)
    assert call("mixed_fixture.stable", {"value": 3})["error"]["code"] == "experimental_operation"
    assert call("mixed_fixture.neighbour", {})["error"]["code"] == "unknown_operation"

with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always", ExperimentalWarning)
    from mixed_fixture import neighbour
    assert neighbour() == -1
assert len(caught) == 1 and caught[0].category is ExperimentalWarning, caught
assert "mixed_fixture.neighbour" in str(caught[0].message), caught
"""
    subprocess.run([sys.executable, "-I", "-c", code, str(tmp_path)], check=True)


def test_promoted_operations_match_hand_worked_cases():
    subprocess.run([sys.executable, "-I", str(ROOT / "evaluation/evaluate_stable_operations.py")], check=True)


def test_neighbours_of_promoted_operations_warn():
    code = """
from dataclasses import fields
import warnings
from wellkit import ExperimentalWarning, multiphase, production_clock, reservoir
from wellkit import statistical_decline

warnings.filterwarnings("error", category=ExperimentalWarning)
exports = {
    multiphase: ("PowerRatio",),
    production_clock: ("interpolate_monthly_history", "HistoryInterpolation", "ForecastClock"),
    statistical_decline: ("fit_monthly", "forecast_paths", "Prior"),
    reservoir: ("FracturedRectangle", "HorizontalPartial"),
}
for module, names in exports.items():
    for name in names:
        try:
            getattr(module, name)
        except ExperimentalWarning as exc:
            assert name in str(exc)
        else:
            raise AssertionError(name)

for name in ("HorizontalIsotropic", "HorizontalAnisotropic", "HorizontalPartial",
             "FracturedRectangle"):
    # Exercise dispatch with a previously obtained input, independently of export access.
    record = vars(reservoir)[name]
    well = record(**{field.name: 1 for field in fields(record)})
    try:
        reservoir.productivity(well)
    except ExperimentalWarning as exc:
        assert name in str(exc)
    else:
        raise AssertionError(name)
    for operation, arguments in (
        (reservoir.forecast, ([0],)),
        (reservoir.fit, ()),
    ):
        options = dict(initial_pressure_pa=2, bottomhole_pressure_pa=1)
        if operation is reservoir.forecast:
            options.update(storage_m3_per_pa=1)
            call = (well, *arguments)
        else:
            options.update(well=well, parameters=None, fit_start_s=0, fit_stop_s=1)
            call = ([],)
        try:
            operation(*call, **options)
        except ExperimentalWarning as exc:
            assert name in str(exc) and operation.__name__ in str(exc)
        else:
            raise AssertionError(name)

# The warning names the caller's line, not the library's.
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always", ExperimentalWarning)
    from wellkit import _warnings
    _warnings._warned.clear()
    well = reservoir.HorizontalIsotropic(permeability_m2=1e-13, viscosity_pa_s=0.001,
                                         box_x_m=100, box_y_m=1000, thickness_m=10,
                                         well_length_m=1000, well_radius_m=0.01)
    reservoir.productivity(well)
    reservoir.forecast(well, [0], initial_pressure_pa=2, bottomhole_pressure_pa=1,
                       storage_m3_per_pa=1)
    try:
        reservoir.fit([], well=well, parameters=None, initial_pressure_pa=2,
                      bottomhole_pressure_pa=1, fit_start_s=0, fit_stop_s=1)
    except ValueError:
        pass
calls = [item.filename for item in caught if " with HorizontalIsotropic " in str(item.message)]
assert calls == ["<string>"] * 3, caught
"""
    subprocess.run([sys.executable, "-I", "-c", code], check=True)


def test_fractional_decline_members_warn_on_call():
    code = """
import warnings
from datetime import date
from wellkit import ExperimentalWarning
from wellkit.decline import Duong

with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always", ExperimentalWarning)
    origin = date(2024, 1, 1)
    anchor = date(2024, 1, 2)
    model = Duong(origin, anchor, 10, 1, 2)
    assert model.rate(anchor) == 10
    assert not caught, caught
    assert Duong.from_day_one(origin=origin, q1_bbl_day=10, a=1, m=2) == model
    assert model.rate_at_age(1) == 10
    assert model.rate_at_age(1) == 10
assert [str(item.message).split(" is experimental")[0] for item in caught] == [
    "wellkit.decline.Duong.rate_at_age",
], caught
"""
    subprocess.run([sys.executable, "-I", "-c", code], check=True)


def test_examples_emit_experimental_warnings_at_the_public_boundary(tmp_path):
    code = """
import runpy
import sys
import warnings
from pathlib import Path

import wellkit
from wellkit._warnings import _warned

package_dir = Path(wellkit.__file__).resolve().parent
for script in sorted(Path(sys.argv[1]).glob("*.py")):
    _warned.clear()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", wellkit.ExperimentalWarning)
        runpy.run_path(str(script), run_name="__main__")
    internal = [warning for warning in caught if warning.category is wellkit.ExperimentalWarning
                and Path(warning.filename).resolve().is_relative_to(package_dir)]
    assert not internal, [(script.name, w.filename, w.lineno, str(w.message)) for w in internal]
"""
    result = subprocess.run(
        [sys.executable, "-I", "-c", code, str(ROOT / "examples")],
        cwd=tmp_path, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr


def test_stability_metadata_matches_policy():
    expected = {f"wellkit.{name}": "stable" for name in STABLE}
    expected.update({f"wellkit.{name}": "experimental" for name in EXPERIMENTAL})
    rows = re.findall(
        r"^\| `(wellkit\.\w+)` \| (stable|experimental) \|$",
        POLICY,
        re.MULTILINE,
    )
    assert len(rows) == len(expected)
    assert dict(rows) == expected
    actual = {name: importlib.import_module(name).__stability__ for name in expected}
    assert actual == expected
    assert CATALOG["stability"]["modules"] == {
        name.removeprefix("wellkit."): tier for name, tier in actual.items()
    }


def test_code_catalog_and_policy_agree_for_every_public_name():
    rows = re.findall(
        r"^\| `wellkit\.(\w+\.\w+(?:\.\w+)?)` \| "
        r"(Entire export|Entire member|Stable export|With `\w+`(?: or `\w+`)*) \|$",
        POLICY,
        re.MULTILINE,
    )
    documented = set(rows)
    assert len(rows) == len(documented)

    exports = {}
    members = {}
    options = {}
    models = set()
    functions = {}
    for module_name in (*STABLE, *EXPERIMENTAL):
        module = importlib.import_module(f"wellkit.{module_name}")
        assert len(module.__all__) == len(set(module.__all__))
        for export in module.__all__:
            value = vars(module)[export]
            name = f"{module_name}.{export}"
            tier = _export_stability(module, export)
            assert tier in {"stable", "experimental"}, name
            if tier != module.__stability__:
                exports[name] = tier
            if tier == "experimental" and inspect.isclass(value):
                models.add(value)
            elif tier == "stable" and inspect.isfunction(value):
                functions[name] = value
            elif tier == "stable" and inspect.isclass(value):
                if is_dataclass(value):
                    assert _RECORDS.get(name) is value, name
                for member, method in inspect.getmembers(value):
                    if not member.startswith("_") and getattr(method, "__stability__", None) == "experimental":
                        members[f"{name}.{member}"] = "experimental"

    def mentioned(annotation):
        found = set()
        if isinstance(annotation, type) and (
            annotation in models or getattr(annotation, "__stability__", None) == "experimental"
        ):
            found.add(annotation)
        return found.union(*(mentioned(arg) for arg in get_args(annotation)))

    def requires_experimental(annotation):
        # A list of records requires an experimental one only if every accepted record is.
        if get_origin(annotation) is Iterable:
            return requires_experimental(get_args(annotation)[0])
        if get_origin(annotation) in (Union, UnionType):
            return all(requires_experimental(arg) for arg in get_args(annotation))
        return bool(mentioned(annotation))

    def referenced(node, namespace):
        if isinstance(node, ast.Name):
            return namespace.get(node.id)
        if isinstance(node, ast.Attribute):
            return getattr(referenced(node.value, namespace), node.attr, None)
        return None

    from wellkit.multiphase import _PrimaryCurve as PrimaryCurve

    for name, function in functions.items():
        hints = get_type_hints(function)
        accepted = set()
        for parameter in inspect.signature(function).parameters.values():
            annotation = hints.get(parameter.name)
            if parameter.default is inspect.Parameter.empty:
                assert not requires_experimental(annotation), (name, parameter.name, annotation)
            accepted.update(mentioned(annotation))
            # A record argument can carry an experimental input, as PrimaryCurve does a curve.
            if annotation is PrimaryCurve:
                accepted.update(mentioned(get_type_hints(annotation)["curve"]))
        assert not mentioned(hints.get("return")), (name, hints.get("return"))
        # Older entry points express the accepted types through dispatch.
        for node in ast.walk(ast.parse(inspect.getsource(function))):
            if isinstance(node, ast.Compare) and any(isinstance(op, ast.Is) for op in node.ops):
                candidates = node.comparators
            elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                  and node.func.id == "isinstance" and len(node.args) == 2):
                target = node.args[1]
                candidates = target.elts if isinstance(target, ast.Tuple) else [target]
            else:
                continue
            for candidate in candidates:
                accepted.update(mentioned(referenced(candidate, function.__globals__)))
        if accepted:
            assert all(getattr(model, "__stability__", None) == "experimental"
                       for model in accepted), (name, accepted)
            options[name] = sorted(model.__name__ for model in accepted)

    assert documented == (
        {(name, "Stable export" if tier == "stable" else "Entire export")
         for name, tier in exports.items()}
        | {(name, "Entire member") for name in members}
        | {(name, "With " + " or ".join(f"`{option}`" for option in variants))
           for name, variants in options.items()}
    )
    assert CATALOG["stability"] == {
        "modules": CATALOG["stability"]["modules"],
        "exports": exports,
        "members": members,
        "options": options,
    }


def test_kestin_is_stable_and_experimental_neighbours_still_warn(tmp_path):
    code = """
import json
import warnings
from wellkit import ExperimentalWarning, call, from_dict, dumps, loads, fluids, reservoir

warnings.simplefilter("error", ExperimentalWarning)
request = {"temperature_c": 75, "pressure_mpa": 20, "nacl_molality": 2.5}
viscosity = fluids.water_viscosity_kestin(**request)
assert loads(dumps(viscosity)) == viscosity
response = json.loads(json.dumps(call("fluids.water_viscosity_kestin", request)))
assert response["ok"], response
assert from_dict(response["result"]) == viscosity
for name in ("FracturedRectangle", "HorizontalPartial"):
    try:
        getattr(reservoir, name)
    except ExperimentalWarning as error:
        assert f"wellkit.reservoir.{name}" in str(error)
    else:
        raise AssertionError(f"{name} did not warn")
"""
    result = subprocess.run(
        [sys.executable, "-I", "-c", code], cwd=tmp_path, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
