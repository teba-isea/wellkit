"""What Wellkit no longer has, and what to use instead.

``wellkit.call``, the JSON codec, the Python functions and the attributes of ``wellkit.decline``,
``wellkit.production`` and ``wellkit.reservoir`` read these tables, so a removed name is refused in the same words
everywhere. A removed argument or field with its empty value asks for nothing: it is dropped,
because requests and files of earlier versions wrote it.
"""

from collections.abc import Callable
from functools import wraps
from typing import Any, NoReturn, ParamSpec, TypeVar

from ._errors import WellkitError

_P = ParamSpec("_P")
_R = TypeVar("_R")

_FALLBACK = "production.forecast_monthly_with_fallback"
_SOFT_L1 = "method='soft_l1' with a declared b"
_START = "start, the first month to fit"
_BOUNDS = "b_bounds with RateTimeOptions(method='ordinary')"
_DECLARED = "a declared b, or fit b on rates with decline.fit_interval_rate or decline.fit_rate_time"
_INTERVAL = "production.volume_prediction_interval"
_STATISTICAL = (*(f"statistical_decline.{name}" for name in (
    "Curve", "Fit", "FitOptions", "PathForecast", "PathMonth", "Prior", "VolumeSummary", "fit_monthly",
    "forecast_paths")),
    *(f"statistical_batch.{name}" for name in (
        "BatchResult", "Group", "GroupMonth", "GroupResult", "MedianPrior", "WellInput", "WellResult",
        "forecast_batch")))
# Public functions and records that moved to the wellkit-preview package, under the same names.
MOVED = (
    *(f"decline.{name}" for name in ("DuongRateCandidate", "DuongRateFit", "DuongRateOptions",
                                     "fit_monthly_rate_duong")),
    "fluids.HeavyOilState", "fluids.heavy_oil",
    *(f"pcp.{name}" for name in ("CurveBalance", "OperatingCheck", "ReadingEffect", "operating_check")),
    *(f"pcp.{name}" for name in (
        "DatedSpeedTest", "ExcludedSpeedPair", "LimitCheck", "PastSpeedChange", "SpeedCalibration",
        "SpeedChange", "SpeedChangePairs", "SpeedTest", "calibrate_speed_change",
        "pair_speed_changes", "speed_change", "speed_test")),
    *(f"production_clock.{name}" for name in ("HistoryEstimate", "HistoryInterpolation", "InterpolatedHistoryRow",
                                              "interpolate_monthly_history")),
    "sweep.Anisotropic",
    *(f"tubing.{name}" for name in ("GasFluidPoint", "GasProfilePoint", "GasTubingPressure",
                                    "gas_tubing_pressure")),
)
# Modules that only say where their content went. Importing one raises ImportError.
MODULES = ("connectivity", "statistical_batch")
_CONNECTIVITY = tuple(f"connectivity.{name}" for name in (
    "ConnectivityFit", "HoldoutError", "Injector", "PairConnectivity", "Producer", "ProducerFit",
    "fit_connectivity"))
MOVED += _CONNECTIVITY
_CONSENSUS = dict.fromkeys(("consensus_indices", "trials_attempted", "hypotheses_solved"), _SOFT_L1)

# Full name of a public function or record -> its replacement.
NAMES = {
    **dict.fromkeys(_STATISTICAL, _INTERVAL),
    **dict.fromkeys((
        "production.forecast_monthly_modular", "production.forecast_monthly_assumed_decline",
        "production.AssumedDeclineForecast", "production.ModularMonthlyForecast",
        "production.MonthlyExponential", "production.MonthlyFitDiagnostics",
        "production.MonthlyObjective", "production.MonthlyTHM", "production.MonthlyWindow",
        "production.THMRecipeP"), _FALLBACK),
    "production.AverageParts": f"{_FALLBACK} with method='lease_scaled'",
    "decline.SmoothTHM": "decline.SegmentedTHM",
    "decline.RansacControls": _SOFT_L1,
    **dict.fromkeys(("reservoir.HorizontalAnisotropic", "reservoir.HorizontalIsotropic",
                     "reservoir.HorizontalPartial"), "reservoir.HorizontalWell"),
}

# Removed with nothing to use instead: full name -> the whole refusal.
GONE = {
    "field.speed_change": "wellkit.field.speed_change was removed and has no replacement: "
        "wellkit_preview, the separate wellkit-preview package, has no field question for it, only "
        "the one-well functions of wellkit_preview.pcp",
}

# Full name of a function or record -> {argument or field: its replacement}.
ARGUMENTS = {
    _FALLBACK: {"starting_rate_range": "method='lease_scaled'"},
    "decline.fit_monthly_rate_window": {"b_grid": _BOUNDS, "start_rule": _START},
    "decline.compare_monthly_rate_curves": {"start_rule": _START},
    "decline.ArpsRateCandidate": {"b_grid": _BOUNDS},
    "decline.RateTimeOptions": {"ransac": _SOFT_L1},
    "decline.MonthlyRateFit": {"b_grid": _BOUNDS, "proposed_start": _START},
    "decline.CumulativeTimeFit": {"free_b": _DECLARED},
    "decline.WindowedRateTimeFit": _CONSENSUS,
    "decline.RateTimeResidualFit": _CONSENSUS,
    "decline.TransformedRateTrial": {"tied": _BOUNDS},
    "statistical_decline.objective": {"prior": _INTERVAL},
}
# The value of a removed argument or field that was not in use, where it is not None.
_EMPTY = {"trials_attempted": 0, "hypotheses_solved": 0, "tied": False}

# Members of production.MonthlyFallbackForecast -> what replaces them.
_FORECAST_MEMBERS = {
    "detail": "curve_parameters, parameters_at_bound and diagnostics",
    "fitted": "source",
    "notice": "source and diagnostics",
    "starting_rate_range": "method",
    "kept_fixed_fit_reason": "diagnostics, which has 'kept_fixed_fit' when the recommended curve was kept",
}


def removed(what: str, replacement: str, *, field: str | None = None) -> WellkitError:
    return WellkitError(f"{what} was removed. Use {replacement}", code="removed_api", field=field)


def _moved(full: str) -> str:
    return f"wellkit.{full} moved to wellkit_preview.{full}, in the separate wellkit-preview package"


def refuse_moved_duong_candidate(field: str) -> NoReturn:
    raise WellkitError(f"{_moved('decline.DuongRateCandidate')}. Compare it with "
                       "wellkit_preview.decline.compare_monthly_rate_curves", code="removed_api", field=field)


def refuse_removed_name(name: object) -> None:
    if type(name) is str and name in MOVED:
        raise WellkitError(_moved(name), code="removed_api")
    if type(name) is str and name in NAMES:
        raise removed(name, NAMES[name])
    if type(name) is str and name in GONE:
        raise WellkitError(GONE[name], code="removed_api")


def without_removed_arguments(owner: str, given: dict[str, Any], read: Callable[[Any], Any] = lambda value: value,
                              ) -> dict[str, Any]:
    """The arguments without the removed ones that are empty. ``read`` opens a value sent as JSON."""
    gone = ARGUMENTS.get(owner, {})
    for name in gone.keys() & given.keys():
        value, empty = read(given[name]), _EMPTY.get(name)
        if type(value) is not type(empty) or value != empty:
            raise removed(f"{name} of {owner}", gone[name], field=name)
    return {name: value for name, value in given.items() if name not in gone}


def refuses_removed_arguments(owner: str) -> Callable[[Callable[_P, _R]], Callable[_P, _R]]:
    """Refuse removed keywords by name. The visible signature does not have them."""
    def decorate(function: Callable[_P, _R]) -> Callable[_P, _R]:
        @wraps(function)
        def wrapped(*args: _P.args, **kwargs: _P.kwargs) -> _R:
            return function(*args, **without_removed_arguments(owner, kwargs))  # type: ignore[arg-type]
        return wrapped
    return decorate


def refuse_removed_attribute(module: str, name: str) -> NoReturn:
    """The ``__getattr__`` of a module with removed or moved exports.

    A moved name raises ImportError: ``from module import name`` replaces an AttributeError
    with a message of its own, which would not say where the name went.
    """
    full = f"{module.rpartition('.')[2]}.{name}"
    if full in MOVED:
        raise ImportError(_moved(full), name=module)
    if full in NAMES:
        raise ImportError(f"wellkit.{full} was removed. Use {NAMES[full]}", name=module)
    if full in GONE:
        raise ImportError(GONE[full], name=module)
    raise AttributeError(f"module {module!r} has no attribute {name!r}")


def refuse_removed_member(name: str) -> NoReturn:
    """The ``__getattr__`` of ``production.MonthlyFallbackForecast``."""
    if name in _FORECAST_MEMBERS:
        raise AttributeError(f"{name} of production.MonthlyFallbackForecast was removed. "
                             f"Use {_FORECAST_MEMBERS[name]}")
    raise AttributeError(f"'MonthlyFallbackForecast' object has no attribute {name!r}")


def refuse_ransac(method: object) -> None:
    if type(method) is str and method == "ransac":
        raise removed("method='ransac'", _SOFT_L1, field="options.method")


def refuse_soft_free_b(options: object, b_bounds: object) -> None:
    if b_bounds is not None and getattr(options, "method", None) == "soft_l1":
        raise removed("method='soft_l1' with b_bounds", "a declared b, or method='ordinary' with b_bounds",
                      field="options.method")


def refuse_free_cumulative_b() -> NoReturn:
    raise removed("b=None of decline.fit_cumulative_time", _DECLARED, field="b")


def refuse_removed_method(method: object) -> None:
    if type(method) is str and method in ("average", "auto", "fixed"):
        raise removed(f"method={method!r}", "method='lease_scaled'", field="method")


def refuse_removed_record(name: str, values: dict[str, Any]) -> None:
    """Refuse a record that only a removed option could have written. A request may omit the method."""
    if name == "decline.RateTimeOptions":
        refuse_ransac(values.get("method"))
    elif name == "production.MonthlyFallbackForecast":
        refuse_removed_method(values.get("method"))
    elif "options" in values and "b_bounds" in values:
        refuse_soft_free_b(values["options"], values["b_bounds"])
