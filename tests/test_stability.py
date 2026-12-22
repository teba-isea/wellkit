"""Check the documented tiers and the import behavior of the installed package."""

import ast
import importlib
import inspect
import re
import subprocess
import sys
from pathlib import Path
from typing import get_args, get_type_hints

import pytest


STABLE = ("production", "decline", "typewell", "series")
EXPERIMENTAL = ("fluids", "reservoir", "spatial", "sweep", "patterns", "multiphase", "ratio_fit",
                "production_clock", "statistical_decline", "statistical_batch")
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
         "numpy", "scipy", *(f"wellkit.{name}" for name in EXPERIMENTAL)],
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
if name == "wellkit.ratio_fit":
    # Ratio fitting imports the experimental multiphase record types.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        importlib.import_module("wellkit.multiphase")
if name == "wellkit.statistical_batch":
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        importlib.import_module("wellkit.statistical_decline")
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    module = importlib.import_module(name)
    assert len(caught) == 1, caught
    if name in ("wellkit.statistical_decline", "wellkit.statistical_batch"):
        assert {"numpy", "scipy"}.isdisjoint(sys.modules)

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
        r"^\| `(wellkit\.\w+\.\w+)` \| (Entire export|With `\w+`(?: or `\w+`)*) \|$",
        POLICY.read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    documented = dict(rows)
    assert len(rows) == len(documented)

    actual = {}
    models = set()
    functions = {}
    for name in STABLE:
        module = importlib.import_module(f"wellkit.{name}")
        for export in module.__all__:
            value = getattr(module, export)
            name = f"{module.__name__}.{export}"
            if getattr(value, "__stability__", None) == "experimental":
                actual[name] = "Entire export"
                if inspect.isclass(value):
                    models.add(value)
            elif inspect.isfunction(value):
                functions[name] = value

    def mentioned(annotation):
        found = {model for model in models if annotation is model}
        return found.union(*(mentioned(arg) for arg in get_args(annotation)))

    def referenced(node, namespace):
        if isinstance(node, ast.Name):
            return namespace.get(node.id)
        if isinstance(node, ast.Attribute):
            return getattr(referenced(node.value, namespace), node.attr, None)
        return None

    for name, function in functions.items():
        hints = get_type_hints(function)
        accepted = set().union(*(mentioned(hints.get(parameter))
                                 for parameter in inspect.signature(function).parameters))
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
            names = sorted(model.__name__ for model in accepted)
            actual[name] = "With " + " or ".join(f"`{name}`" for name in names)

    assert documented == actual
