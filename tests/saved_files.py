"""Write the JSON that this version of Wellkit saves, to check that later versions read it.

``python -m tests.saved_files COMMIT`` wrote ``fixtures/saved-by-0.7.0.json`` at the commit the
file names, before the registry existed. ``fixtures/saved-by-main-cafe6a2.json`` holds the ``well`` and
``tubing`` part of the same output at cafe6a2, an unreleased main that still stamps its files 0.7.0.
Release 0.7.0 cannot write those. Do not regenerate either file with a later version.
"""

import json
import sys
import warnings

from wellkit import (
    call, decline as d, dumps, sweep as sw, to_dict,
)

from .test_call import BLACK_OIL, JAN, REQUESTS, _wire


def envelope(name, data):
    """A record or plain value as JSON, also for records that the codec does not write."""
    return {"data": data, "type": name, "wellkit": "0.7.0"}


def _spec(method, **changes):
    return to_dict(d.RateTimeOptions(rate_bounds_bbl_day=(1, 1000), decline_bounds_per_day=(0, .1),
                                     method=method, **changes))


SOFT = {"method": "soft_l1", "loss_scale_bbl_day": 5}
TRANSFORMED = to_dict(d.TransformedRateOptions(
    rate_bounds_bbl_day=(1, 1000), decline_bounds_per_day=(0, .1), method="soft_l1",
    transform_scale=.1, loss_scale_bbl_day=5))
RANSAC = _spec("ransac", ransac=d.RansacControls(seed=1, threshold_bbl_day=5, trials=16))
RATIO = envelope("multiphase.PowerRatio", {
    "kind": "GOR", "origin": "2024-01-01", "anchor_days": 1, "value": 1, "early_slope": 0,
    "late_slope": 0, "minimum": 0, "maximum": None})


def _curve(name):
    return envelope("multiphase.PrimaryCurve", {
        "curve": envelope(name, {}), "rate_unit": "STB/day", "anchor": "2024-01-01"})


def _candidate(**changes):
    data = {"label": "x", "b": .5, "b_bounds": None, "b_grid": None, "options": _spec("ordinary")}
    return [envelope("decline.ArpsRateCandidate", data | changes)]


_WELL = {"permeability_m2": 1e-12, "thickness_m": 10, "viscosity_pa_s": .001, "well_radius_m": .1}
_POINTS = {"points": REQUESTS["decline.eur_sensitivity"]["points"], "origin": JAN}
# (operation, changes to its accepted request): each selects one experimental option.
REFUSED = [
    ("decline.compare_monthly_rate_curves", {"start_rule": "latest_peak"}),
    ("decline.compare_monthly_rate_curves", {"candidates": [envelope("decline.DuongRateCandidate", {})]}),
    ("decline.compare_monthly_rate_curves", {"candidates": _candidate(
        b=None, b_grid=[0, .5], options=TRANSFORMED | {"data": TRANSFORMED["data"] | {
            "method": "ordinary", "loss_scale_bbl_day": None}})}),
    ("decline.compare_monthly_rate_curves", {"candidates": _candidate(options=TRANSFORMED)}),
    ("decline.compare_monthly_rate_curves", {"candidates": _candidate(
        b=None, b_bounds=[0, 1], options=_spec(**SOFT))}),
    ("decline.eur_sensitivity", {"options": _spec(**SOFT)}),
    ("decline.eur_sensitivity", {"options": RANSAC}),
    ("decline.fit_cumulative_time", {"b": None}),
    ("decline.fit_interval_rate", {"b": None, "b_bounds": [0, 1], "options": _spec(**SOFT)}),
    ("decline.fit_interval_rate", {"options": TRANSFORMED}),
    ("decline.fit_monthly_rate_window", {"start_rule": "latest_peak"}),
    ("decline.fit_monthly_rate_window", {"b": None, "b_grid": [0, .5, 1], "options": TRANSFORMED}),
    ("decline.fit_monthly_rate_window", {"options": TRANSFORMED}),
    ("decline.fit_monthly_rate_window", {"b": None, "b_bounds": [0, 1], "options": _spec(**SOFT)}),
    ("decline.fit_rate_time", {**_POINTS, "b": .5, "spec": RANSAC}),
    ("decline.fit_rate_time", {**_POINTS, "b_bounds": [0, 1], "spec": _spec(**SOFT)}),
    ("fluids.oil", {"dead_oil_viscosity_cp": 5}),
    ("multiphase.forecast_oil_continuous", {"gor": RATIO}),
    ("multiphase.forecast_oil_continuous", {"wor": RATIO}),
    ("multiphase.forecast_oil_continuous", {"primary": _curve("decline.SegmentedTHM")}),
    ("multiphase.forecast_oil_continuous", {"primary": _curve("decline.SmoothTHM")}),
    ("multiphase.forecast_gas_continuous", {"cgr": RATIO}),
    ("multiphase.forecast_gas_continuous", {"wgr": RATIO}),
    ("multiphase.forecast_gas_continuous", {"primary": _curve("decline.SmoothTHM")}),
    *((name, {"well": envelope(f"reservoir.{well}", _WELL)})
      for name in ("reservoir.fit", "reservoir.forecast", "reservoir.productivity")
      for well in ("FracturedRectangle", "HorizontalAnisotropic", "HorizontalIsotropic",
                   "HorizontalPartial")),
    ("statistical_decline.objective", {"prior": envelope("statistical_decline.Prior", {})}),
    *((name, {"permeability": sw.Anisotropic(
        tensor=sw.PermeabilityTensor(4, 0, 1, tensor_unit="relative"), origin=(0, 0))})
      for name in ("sweep.fronts", "sweep.trace")),
]
# Options of operations promoted after both files were written. They have no saved reply.
REFUSED_SINCE = [
    *(("production.forecast_monthly_with_fallback", {"method": method}) for method in ("average", "auto", "fixed")),
    *(("production.forecast_monthly_with_fallback", {"starting_rate_range": value})
      for value in ("lease_scaled", "auto")),
]


def refused_requests(options=REFUSED):
    return [(name, _wire(REQUESTS[name] | changes)) for name, changes in options]


def saved():
    from .test_serialization import SAMPLES

    requests = {name: _wire(arguments, tagged_dates=name == "series.pearson")
                for name, arguments in REQUESTS.items()}
    return {
        "records": {json.loads(text)["type"]: text for text in map(dumps, SAMPLES)},
        "calls": {name: {"request": request, "reply": call(name, request)}
                  for name, request in requests.items()},
        "refused": [{"operation": name, "request": request, "reply": call(name, request)}
                    for name, request in refused_requests()],
    }


if __name__ == "__main__":
    warnings.simplefilter("ignore")
    print(json.dumps({"commit": sys.argv[1], **saved()}, sort_keys=True, indent=0, allow_nan=False))
