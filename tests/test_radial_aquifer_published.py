"""Printed radial and aquifer values, through the installed public API."""
import json
import math
from pathlib import Path
import subprocess
import sys

import pytest

import wellkit
from wellkit import reservoir

DATA = json.loads((Path(__file__).resolve().parents[1] / "specs" / "cases"
                   / "radial-aquifer-published.json").read_text(encoding="utf-8"))


def _infinite(times, boundary):
    result = reservoir.aquifer_response(times, inner_boundary=boundary,
                                        exterior=reservoir.InfiniteAquifer())
    return [sample.response_d for sample in result.samples]


@pytest.mark.parametrize("boundary", ["pressure_step", "constant_rate"])
def test_veh_table_1_infinite(boundary):
    table = DATA["veh_table_1"]
    rows = table[boundary]
    for (time, printed), value in zip(rows, _infinite([t for t, _ in rows], boundary), strict=True):
        assert math.isclose(value, printed, rel_tol=table["relative_tolerance"]), (time, value)


@pytest.mark.parametrize("row", DATA["veh_table_1_not_used"],
                         ids=lambda row: f"{row['inner_boundary']}-{row['time_d']}")
def test_veh_table_1_rows_not_used_are_errors_of_the_print(row):
    value, = _infinite([row["time_d"]], row["inner_boundary"])
    assert math.isclose(value, row["inversion"], rel_tol=5e-5)
    # More than half a unit of the last printed digit, so rounding cannot explain it.
    assert abs(row["printed"] - row["inversion"]) > 0.0005


@pytest.mark.parametrize("name", ["veh_table_2", "veh_table_3"])
def test_veh_sealed_tables(name):
    table = DATA[name]
    for radius, time, printed in table["rows"]:
        result = reservoir.aquifer_response(
            [time], inner_boundary=table["inner_boundary"],
            exterior=reservoir.SealedAquifer(radius_ratio=radius))
        value = result.samples[0].response_d
        assert abs(value - printed) <= table["absolute_tolerance"], (radius, time, value)


def test_lohman_table_7():
    table = DATA["lohman_table_7"]
    for alpha, printed in table["rows"]:
        value = reservoir.radial_rate(alpha).rate_d
        assert math.isclose(value, printed, rel_tol=table["relative_tolerance"]), (alpha, value)


def test_veh_table_1_mean_rate_over_the_whole_span():
    influx = dict(DATA["veh_table_1"]["pressure_step"])
    printed = (influx[20] - influx[1]) / (20 - 1)
    assert math.isclose(reservoir.radial_mean_rate(1, 20).mean_rate_d, printed, rel_tol=0.005)


def test_artesia_heights_units_and_scale():
    """Field measurements against T and S taken from the same test: not a decimal check."""
    case = DATA["artesia_heights"]
    foot, gallon, weight = 0.3048, 0.003785411784, 9806.65  # m, m3, Pa per m of water
    thickness, viscosity, porosity = 10.0, 0.001, 0.2  # cancel between the two groups
    transmissivity = case["transmissivity_ft2_per_day"] * foot**2 / 86400
    scales = reservoir.RadialScales(
        permeability_m2=transmissivity * viscosity / (weight * thickness),
        thickness_m=thickness, viscosity_pa_s=viscosity, porosity=porosity,
        total_compressibility_per_pa=case["storage_coefficient"] / (weight * thickness * porosity),
        well_radius_m=case["well_radius_ft"] * foot, initial_pressure_pa=2e6,
        bottomhole_pressure_pa=2e6 - case["drawdown_ft"] * foot * weight,
        formation_volume_factor_m3_m3=1.0)
    for minutes, measured in case["rows"]:
        rate = reservoir.radial_surface_rate(60.0 * minutes, scales=scales).surface_rate_m3_s
        assert math.isclose(rate * 60 / gallon, measured,
                            rel_tol=case["relative_tolerance"]), minutes


def test_stable_without_experimental_warnings():
    """Direct, through wellkit.call and through a JSON round trip, in a fresh process."""
    code = """
import json
import warnings
import wellkit
warnings.filterwarnings("error", category=wellkit.ExperimentalWarning)
from wellkit import reservoir, serialize

scales = reservoir.RadialScales(
    permeability_m2=1e-13, thickness_m=10, viscosity_pa_s=0.001, porosity=0.2,
    total_compressibility_per_pa=1e-9, well_radius_m=0.1, initial_pressure_pa=2e7,
    bottomhole_pressure_pa=1e7, formation_volume_factor_m3_m3=1.2)
requests = [
    ("radial_rate", (0.5,), {}),
    ("radial_surface_rate", (3600.0,), {"scales": scales}),
    ("radial_mean_rate", (1.0, 20.0), {}),
]
for exterior in (reservoir.InfiniteAquifer(), reservoir.SealedAquifer(radius_ratio=2)):
    for boundary in ("pressure_step", "constant_rate"):
        requests.append(("aquifer_response", ((0.1, 1.0),),
                         {"inner_boundary": boundary, "exterior": exterior}))
names = {"radial_rate": ("time_d",), "radial_surface_rate": ("elapsed_s",),
         "radial_mean_rate": ("start_time_d", "stop_time_d"), "aquifer_response": ("times_d",)}
for name, args, options in requests:
    direct = getattr(reservoir, name)(*args, **options)
    assert serialize.loads(serialize.dumps(direct)) == direct, name
    request = dict(zip(names[name], args)) | {
        key: value if type(value) is str else serialize.to_dict(value)
        for key, value in options.items()}
    reply = wellkit.call("reservoir." + name, json.loads(json.dumps(request)))
    assert reply["ok"], reply
    assert serialize.from_dict(reply["result"]) == direct, name
for neighbour in ("FracturedRectangle", "HorizontalPartial"):
    try:
        getattr(reservoir, neighbour)
    except wellkit.ExperimentalWarning:
        pass
    else:
        raise AssertionError(neighbour)
    break
"""
    subprocess.run([sys.executable, "-I", "-c", code], check=True)


def test_surface_range_message_shows_the_exact_limit():
    scales = reservoir.RadialScales(
        permeability_m2=1e-13, thickness_m=10, viscosity_pa_s=0.001, porosity=0.2,
        total_compressibility_per_pa=1e-9, well_radius_m=0.1, initial_pressure_pa=2e7,
        bottomhole_pressure_pa=1e7, formation_volume_factor_m3_m3=1.2)
    low = 0.01 * scales.time_scale_s
    with pytest.raises(wellkit.WellkitError) as caught:
        reservoir.radial_surface_rate(0.0002, scales=scales)
    assert low > 0.0002
    assert f"from {low!r} to" in str(caught.value) and "this time gives t_D = 0.00999" in str(caught.value)
    assert reservoir.radial_surface_rate(low, scales=scales).radial.time_d == pytest.approx(0.01)


@pytest.mark.parametrize(("call", "code", "field"), [
    (lambda: reservoir.radial_rate("1"), "invalid_number", "time_d"),
    (lambda: reservoir.radial_rate(10**5000), "invalid_number", "time_d"),
    (lambda: reservoir.radial_mean_rate(2, 1), "invalid_interval", "stop_time_d"),
    (lambda: reservoir.radial_surface_rate(1, scales=None), "invalid_scales", "scales"),
    (lambda: reservoir.radial_surface_rate(float("nan"), scales=None), "invalid_scales", "scales"),
    (lambda: reservoir.radial_rate(1, max_evaluations=10**5000), "invalid_budget",
     "max_evaluations"),
    (lambda: reservoir.aquifer_response(1, inner_boundary="pressure_step",
                                        exterior=reservoir.InfiniteAquifer()),
     "invalid_iterable", "times_d"),
    (lambda: reservoir.aquifer_response([1], inner_boundary="pressure_step",
                                        exterior=reservoir.SealedAquifer(
                                            radius_ratio=2, absolute_tolerance=1)),
     "invalid_tolerance", "absolute_tolerance"),
])
def test_absurd_input_is_a_wellkit_error(call, code, field):
    with pytest.raises(wellkit.WellkitError) as caught:
        call()
    assert (caught.value.code, caught.value.field) == (code, field)
    assert str(caught.value).startswith(f"{code}: {field} = ")
