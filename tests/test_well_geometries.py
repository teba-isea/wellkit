"""Disk and two-slab wells through the public API: published values, errors and JSON."""

import json
from dataclasses import replace
from math import log, pi, sqrt

import pytest

from wellkit import WellkitError, call, dumps, from_dict, loads, reservoir, to_dict

# Ahmed and McKinney, Advanced Reservoir Engineering, Table 1.4, page 1/34,
# reprinting Earlougher (1977). Printed values only.
CIRCLE_HALF_LOG = -1.3224  # 0.5*ln(2.2458/31.62)
FULL_FRACTURE_HALF_LOG = 0.5232  # 0.5*ln(2.2458/0.7887), xf/xe = 1

DISK = reservoir.VerticalDisk(permeability_m2=1e-13, thickness_m=10, viscosity_pa_s=0.001,
                              well_radius_m=0.001, drainage_radius_m=1000, skin=0)
SLABS = reservoir.FracturedSlabs(permeability_m2=1e-15, area_per_side_m2=400 * 10,
                                 half_width_m=200, viscosity_pa_s=0.001)


def resistance(well, thickness_m):
    j = reservoir.productivity(well).productivity_m3_per_pa_s
    return 2 * pi * well.permeability_m2 * thickness_m / (well.viscosity_pa_s * j)


def test_disk_matches_the_printed_circle():
    area = pi * DISK.drainage_radius_m**2
    expected = log(sqrt(area) / DISK.well_radius_m) + CIRCLE_HALF_LOG
    # Half a unit of the last printed digit.
    assert resistance(DISK, DISK.thickness_m) == pytest.approx(expected, abs=5e-5)


def test_slabs_match_the_printed_full_width_fracture():
    # The square's exact linear-flow value is pi/6, 0.08 % above the printed
    # number: more than its rounding, so the tolerance is 0.1 %.
    assert resistance(SLABS, 10) == pytest.approx(FULL_FRACTURE_HALF_LOG, rel=1e-3)
    assert resistance(SLABS, 10) == pytest.approx(pi / 6, rel=1e-14)


@pytest.mark.parametrize("well", [DISK, SLABS], ids=["disk", "slabs"])
def test_three_operations_through_call_and_json(well):
    j = reservoir.productivity(well)
    tank = dict(initial_pressure_pa=3e7, bottomhole_pressure_pa=1e7)
    storage = 1e-3
    times = [0.0, storage / j.productivity_m3_per_pa_s]
    forecast = reservoir.forecast(well, times, storage_m3_per_pa=storage, **tank)
    observations = [reservoir.RateObservation(state.time_s + i, state.rate_m3_per_s)
                    for i, state in enumerate([forecast.states[1]] * 3, 1)]
    parameters = reservoir.FitStorage(storage_bounds_m3_per_pa=(storage / 4, storage * 4))
    window = dict(fit_start_s=0, fit_stop_s=2 * times[1])
    fit = reservoir.fit(observations, well=well, parameters=parameters, **tank, **window)
    requests = (
        ("reservoir.productivity", j, {"well": to_dict(well)}),
        ("reservoir.forecast", forecast, {"well": to_dict(well), "times_s": times,
                                          "storage_m3_per_pa": storage, **tank}),
        ("reservoir.fit", fit, {"observations": [to_dict(row) for row in observations],
                                "well": to_dict(well), "parameters": to_dict(parameters),
                                **tank, **window}),
    )
    assert loads(dumps(well)) == well
    for operation, result, request in requests:
        reply = json.loads(json.dumps(call(operation, request), allow_nan=False))
        assert reply["ok"], reply
        assert from_dict(reply["result"]) == loads(dumps(result)) == result


@pytest.mark.parametrize(("well", "changes", "code", "field", "context"), [
    (DISK, {"permeability_m2": 0}, "invalid_permeability_m2", "permeability_m2",
     {"value": 0.0, "unit": "m2", "limit": 0.0}),
    (DISK, {"thickness_m": "10"}, "invalid_thickness_m", "thickness_m",
     {"unit": "m", "limit": 0.0}),
    (DISK, {"viscosity_pa_s": 10**5000}, "invalid_viscosity_pa_s", "viscosity_pa_s",
     {"unit": "Pa*s", "limit": 0.0}),
    (DISK, {"skin": float("nan")}, "invalid_skin", "skin", {"unit": "dimensionless"}),
    (DISK, {"drainage_radius_m": 0.001}, "invalid_radii", "drainage_radius_m",
     {"value": 0.001, "unit": "m", "limit": 0.001}),
    (DISK, {"permeability_m2": 1e308, "thickness_m": 1e308}, "productivity_range",
     "productivity_m3_per_pa_s", {"unit": "m3/(Pa*s)"}),
    (SLABS, {"half_width_m": None}, "invalid_half_width_m", "half_width_m",
     {"unit": "m", "limit": 0.0}),
    (SLABS, {"area_per_side_m2": float("inf")}, "invalid_area_per_side_m2", "area_per_side_m2",
     {"unit": "m2", "limit": 0.0}),
    (SLABS, {"half_width_m": 1e308, "area_per_side_m2": 1e-308}, "resistance_range",
     "resistance_per_side_pa_s_per_m3", {"unit": "Pa*s/m3"}),
])
def test_rejections_name_field_value_unit_and_limit(well, changes, code, field, context):
    with pytest.raises(WellkitError) as caught:
        reservoir.productivity(replace(well, **changes))
    error = caught.value
    assert (error.code, error.field, error.context) == (code, field, context)
    assert str(error).startswith(f"{code}: {field} ")
    json.dumps(error.to_dict(), allow_nan=False)


BOX = dict(viscosity_pa_s=0.001, box_x_m=100, thickness_m=10, well_radius_m=0.005)
EXPERIMENTAL = {
    "HorizontalIsotropic": dict(permeability_m2=1e-13, box_y_m=200, well_length_m=200, **BOX),
    "HorizontalAnisotropic": dict(permeability_x_m2=1.2e-13, permeability_z_m2=1e-13,
                                  box_y_m=200, well_length_m=200, **BOX),
    "HorizontalPartial": dict(permeability_m2=1e-13, box_y_m=130, well_length_m=90, **BOX),
    "FracturedRectangle": dict(permeability_m2=1e-14, fracture_conductivity_m3=1e-12,
                               half_width_m=100, half_length_m=80, thickness_m=10,
                               viscosity_pa_s=0.001),
}


@pytest.mark.parametrize("name", EXPERIMENTAL)
def test_call_refuses_complete_experimental_wells(name):
    record = getattr(reservoir, name)
    reservoir.productivity(record(**EXPERIMENTAL[name]))  # The fields are valid in Python.
    well = to_dict(DISK) | {"type": f"reservoir.{name}", "data": EXPERIMENTAL[name]}
    tank = dict(initial_pressure_pa=3e7, bottomhole_pressure_pa=1e7)
    requests = {
        "reservoir.productivity": {},
        "reservoir.forecast": {"times_s": [0], "storage_m3_per_pa": 1e-3, **tank},
        "reservoir.fit": {"observations": [], "parameters": to_dict(
            reservoir.FitStorage(storage_bounds_m3_per_pa=(1e-4, 1e-2))),
            "fit_start_s": 0, "fit_stop_s": 1, **tank},
    }
    for operation, request in requests.items():
        reply = call(operation, {"well": well, **request})
        assert not reply["ok"] and reply["error"]["code"] == "invalid_envelope", reply
        assert reply["error"]["field"] == "well", reply
