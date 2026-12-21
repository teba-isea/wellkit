"""Check error constructors and code-forwarding helpers in stable source."""

import ast
import re
from pathlib import Path

import pytest

from wellkit import WellkitError, decline, production, series, typewell


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src" / "wellkit"
CATALOG = ROOT / "docs" / "python-api" / "error-codes.md"
SOURCES = [
    *(PACKAGE / f"{name}.py" for name in ("production", "decline", "typewell", "series", "serialize", "_call")),
    *(path for name in ("decline", "typewell", "series")
      for path in (PACKAGE / "_kernels" / name).glob("*.py")),
    *(PACKAGE / "_kernels" / "pvt").glob("fetkovich_late*.py"),
]

# These helpers forward their code argument. Check defaults and callers below.
FORWARDING = {
    "alignment.py": {"_fail": 0},
    "events.py": {"_fail": 0},
    "forecast.py": {"_fail": 0},
    "statistics.py": {"_fail": 0},
    "classic_rate_time.py": {"_float": 1},
    "discount.py": {"_label": 1, "_number": 1},
    "log_time.py": {"_number": 1},
    "numerics.py": {"_number": 1},
}


def _symbol(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def _literals(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return {node.value}
    if isinstance(node, ast.IfExp):
        return _literals(node.body) | _literals(node.orelse)
    if isinstance(node, ast.Name) and node.id == "code":
        return set()
    raise AssertionError(f"expected a literal code or forwarded code, got {ast.dump(node)}")


def _source_codes(path):
    forwarding = FORWARDING.get(path.name, {})
    tree = ast.parse(path.read_text(encoding="utf-8"))
    codes = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(_symbol(target) == "code" for target in node.targets):
            codes.update(_literals(node.value))
        if isinstance(node, ast.FunctionDef) and node.name in forwarding:
            names = [arg.arg for arg in node.args.args]
            for name, default in zip(reversed(names), reversed(node.args.defaults)):
                if name == "code":
                    codes.update(_literals(default))
        if not isinstance(node, ast.Call):
            continue
        name = _symbol(node.func)
        keyword = next((kw.value for kw in node.keywords if kw.arg == "code"), None)
        if name == "WellkitError" and isinstance(keyword, ast.Subscript):
            # Reconstitution of an existing error envelope.
            assert path.name == "serialize.py"
        elif name in ("WellkitError", "_iterable", "_pairs"):
            assert keyword is not None, f"missing code in {path}:{node.lineno}"
            codes.update(_literals(keyword))
        elif name == "FitError" and path.name in ("arps_monthly.py", "arps_weighted.py"):
            assert keyword is not None, f"missing code in {path}:{node.lineno}"
            codes.update(_literals(keyword))
        elif name.endswith("Error") and name not in ("OverflowError",):
            codes.update(_literals(node.args[0]))
        elif name in forwarding and len(node.args) > forwarding[name]:
            codes.update(_literals(node.args[forwarding[name]]))
    return codes


def test_stable_error_codes_match_documentation():
    actual = set().union(*(_source_codes(path) for path in SOURCES))
    text = CATALOG.read_text(encoding="utf-8")
    documented = re.findall(r"^\| `([a-z][a-z0-9_]*)` \|", text, re.MULTILINE)
    assert len(documented) == len(set(documented))
    assert actual == set(documented)


@pytest.mark.parametrize(("reject", "code"), [
    (lambda: production.volume_prediction_interval(None, forecast_bbl=1, scale_bbl=1,
                                                     coverage=0.5), "invalid_observation"),
    (lambda: decline.fit_rate_time([], None, origin=None), "invalid_date"),
    (lambda: decline.fit_rate_cumulative([], cumulative_origin_bbl=0, b=0), "invalid_pairs"),
    (lambda: series.group_observations([0], periods=[]), "invalid_pairs"),
    (lambda: typewell.empirical_cdf(None), "invalid_iterable"),
])
def test_public_error_codes_are_serializable(reject, code):
    with pytest.raises(WellkitError) as caught:
        reject()
    assert caught.value.code == code
    assert caught.value.to_dict() == {"code": code, "message": str(caught.value)}
