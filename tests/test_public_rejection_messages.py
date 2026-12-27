"""Public fluid, spatial and aquifer range rejections with their physical limits."""

import ast
import importlib
import inspect
import multiprocessing
import pickle
import pkgutil
import re
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import pytest

import wellkit
from wellkit import _removed, WellkitError, call, decline, fluids, multiphase, reservoir, series, spatial
from wellkit._errors import _ValueRejection


def oil():
    return fluids.BlackOil(temperature_f=150, stock_tank_api=35, gas_specific_gravity=0.75,
                           solution_gor_at_bubblepoint_scf_stb=600)


def interpolate(method):
    samples = spatial.SampleSet(samples=(spatial.Sample(x=0, y=0, value=1),),
                                crs="synthetic", coordinate_unit="m", value_unit="u")
    target = spatial.GridGeometry(x=(1,), y=(1,), crs="synthetic", coordinate_unit="m")
    return spatial.interpolate(samples, target, method)


def coverage():
    grid = spatial.Grid(x=(1,), y=(1,), values=(1,), crs="synthetic",
                        coordinate_unit="m", value_unit="u")
    polygon = spatial.Polygon(exterior=((0, 0), (2, 0), (2, 2), (0, 2), (0, 0)),
                              crs="synthetic", coordinate_unit="m")
    return spatial.coverage_integral(grid, polygon, x_edges=(0,), y_edges=(0, 2))


REJECTIONS = [
    (lambda: fluids.oil_bubblepoint(replace(oil(), stock_tank_api=45)),
     "stock_tank_api", ("45.0", "°API", "excluding 45")),
    (lambda: fluids.oil(oil(), pressure_psia=100),
     "pressure_psia", ("100.0", "psia", "130 to 7000")),
    (lambda: fluids.oil(oil(), pressure_psia=8000),
     "pressure_psia", ("8000.0", "psia", "130 to 7000")),
    (lambda: fluids.water(temperature_f=220, pressure_psia=3000,
                          salinity_weight_percent=4, bubblepoint_pressure_psia=5001),
     "bubblepoint_pressure_psia", ("5001.0", "psia", "5000")),
    (lambda: fluids.water_saturated_volumetrics_mccain(
        temperature_f=300, pressure_psia=2000, salinity_weight_percent=0),
     "temperature_f", ("300.0", "°F", "100 to 260")),
    (lambda: fluids.water_solution_gas_mccain(
        temperature_f=150, pressure_psia=2000, salinity_weight_percent=31, bubblepoint_pressure_psia=2000),
     "salinity_weight_percent", ("31.0", "wt%", "0 to 30")),
    (lambda: fluids.gas_pseudocritical_mccain(gas_specific_gravity=0.5),
     "gas_specific_gravity", ("0.5", "0.553 to 1.68")),
    (lambda: fluids.gas_z_kareem(pressure_reduced=16, temperature_reduced=1.5),
     "pressure_reduced", ("16", "above 0 up to 15")),
    (lambda: fluids.gas_volume_factor_from_z(
        pressure_psia=-1, temperature_f=140, z_factor=1, standard_z_factor=1),
     "pressure_psia", ("-1.0", "psia", "greater than 0")),
    (lambda: fluids.gas_from_gravity(
        gas_specific_gravity=0.75, pressure_psia=2000, temperature_f=1000,
        standard_z_factor=1),
     "temperature_reduced", ("absolute temperature 1459.67", "1.15 to 3")),
    (lambda: fluids.gas_from_composition(
        (), interactions=(), molar_masses=(), pressure_kpa=-1, temperature_k=300,
        standard_pressure_kpa=100, standard_temperature_k=300),
     "reservoir.pressure_kpa", ("-1.0", "kPa", "greater than 0")),
    (lambda: fluids.binary_gas_viscosity(
        (), interaction_viscosity_pa_s=1e-5, cross_section_ratio=1, temperature_k=300,
        model=fluids.FirstDensity(contact_diameters_m=(1e-10, 1e-10),
                                  pure_co_volumes_m3_per_mol=(1e-5, 1e-5),
                                  cross_co_volume_m3_per_mol=1e-5,
                                  molar_density_mol_m3=671)),
     "molar_density_mol_m3", ("671.0", "mol/m³", "0 to 670")),
    (lambda: interpolate(spatial.IDW(power=2, radius=-1, max_neighbors=1)),
     "radius", ("-1.0 m", "at least 0")),
    (lambda: interpolate(spatial.ThinPlate(max_neighbors=2)),
     "max_neighbors", ("2", "3 to 12")),
    (coverage,
     "x_edges", ("[0]", "m", "exactly 2 cell edges")),
    (lambda: reservoir.aquifer_response(
        [1e7], inner_boundary="pressure_step", exterior=reservoir.InfiniteAquifer()),
     "times_d", ("10000000.0", "dimensionless", "1e-8 to 1e6")),
    (lambda: reservoir.aquifer_response(
        [1e4], inner_boundary="constant_rate", exterior=reservoir.InfiniteAquifer()),
     "times_d", ("10000.0", "dimensionless", "0.0001 to 1000")),
    (lambda: reservoir.aquifer_response(
        [1], inner_boundary="pressure_step", exterior=reservoir.SealedAquifer(radius_ratio=5)),
     "radius_ratio", ("5.0", "dimensionless", "1.5 to 3")),
    (lambda: reservoir.aquifer_response(
        [200], inner_boundary="constant_rate", exterior=reservoir.SealedAquifer(radius_ratio=2)),
     "times_d", ("200.0", "dimensionless", "0.001 to 100")),
]


@pytest.mark.parametrize(("operation", "field", "details"), REJECTIONS)
def test_public_rejection_reports_value_units_and_limit(operation, field, details):
    with pytest.raises(WellkitError) as caught:
        operation()
    error = caught.value.to_dict()
    assert error["code"].islower()
    assert error["field"] == field
    for detail in details:
        assert detail in error["message"]


@pytest.mark.parametrize(("field", "value", "unit", "limit"), [
    ("temperature_c", 19, "°C", "20 to 150"),
    ("pressure_mpa", 36, "MPa", "to 35"),
    ("nacl_molality", 7, "mol/kg", "0 to 6"),
])
def test_kestin_python_and_json_report_same_rejection(field, value, unit, limit):
    request = {"temperature_c": 75, "pressure_mpa": 20, "nacl_molality": 2.5}
    request[field] = value
    with pytest.raises(WellkitError) as caught:
        fluids.water_viscosity_kestin(**request)
    response = call("fluids.water_viscosity_kestin", request)
    assert not response["ok"]
    assert response["error"] == caught.value.to_dict()
    assert response["error"]["code"] == "invalid_domain"
    assert response["error"]["field"] == field
    assert f"{value}.0 {unit}" in response["error"]["message"]
    assert limit in response["error"]["message"]


def test_all_rejection_sites_supply_code_field_value_and_constraint():
    package = Path(inspect.getfile(fluids)).parent
    pvt = package / "_kernels" / "pvt"
    modules = [*pvt.glob("water*.py"), *pvt.glob("gas_*.py"), *pvt.glob("oil_*.py"),
               pvt / "dilute_gas_mixture_viscosity.py", pvt / "first_density_gas_viscosity.py",
               pvt / "aquifer_rate_pressure.py", pvt / "aquifer_finite_sealed.py",
               pvt / "wd_infinite_pressure.py", *(package / "_kernels" / "grid").glob("*.py"),
               package / "fluids.py", package / "spatial.py"]
    sources = [(path.name, ast.parse(path.read_text())) for path in modules]
    sources.append(("reservoir.aquifer_response", ast.parse(inspect.getsource(reservoir.aquifer_response))))

    for source, tree in sources:
        for node in ast.walk(tree):
            if not isinstance(node, ast.Raise) or node.exc is None:
                continue
            location = f"{source}:{node.lineno}"
            assert isinstance(node.exc, ast.Call), location
            assert len(node.exc.args) >= 4, location
            code, field, _, constraint = node.exc.args[:4]
            if isinstance(code, ast.Constant):
                assert re.fullmatch(r"[a-z][a-z0-9_]*", code.value), location
            if isinstance(field, ast.Constant):
                assert isinstance(field.value, str) and field.value, location
            if isinstance(constraint, ast.Constant):
                assert isinstance(constraint.value, str) and constraint.value, location


def assert_round_trips(error):
    for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
        copy = pickle.loads(pickle.dumps(error, protocol))
        assert type(copy) is type(error)
        assert str(copy) == str(error)
        assert copy.args == error.args
        assert copy.to_dict() == error.to_dict()
        # code, field, value, limit and unit
        assert repr(sorted(vars(copy).items())) == repr(sorted(vars(error).items()))


@pytest.mark.parametrize("operation", [case[0] for case in REJECTIONS] + [
    lambda: fluids.water_viscosity_kestin(temperature_c=19, pressure_mpa=20, nacl_molality=1),
    lambda: spatial.subtract(1, 2),
])
def test_public_rejection_survives_pickle(operation):
    with pytest.raises(WellkitError) as caught:
        operation()
    assert_round_trips(caught.value)


def library_errors(cls=WellkitError):
    yield cls
    for subclass in cls.__subclasses__():
        if subclass.__module__.startswith("wellkit."):
            yield from library_errors(subclass)


def test_every_library_error_class_survives_pickle():
    for module in pkgutil.walk_packages(wellkit.__path__, "wellkit."):
        if module.name.removeprefix("wellkit.") not in _removed.MODULES:
            importlib.import_module(module.name)
    classes = set(library_errors())
    assert len(classes) > 40
    for cls in classes:
        # The constructors differ, so fill the shared state directly.
        error = cls.__new__(cls)
        WellkitError.__init__(error, "rejected", code="invalid_domain", field="pressure_mpa",
                              context={"month": "2024-01-01"})
        assert_round_trips(error)


@pytest.mark.parametrize("operation", [
    lambda: series.log_time_grid(start=0, stop=1, count=3),
    lambda: reservoir.productivity(reservoir.VerticalRectangle(
        permeability_m2=-1, thickness_m=10, viscosity_pa_s=0.001, well_radius_m=0.1,
        side_x_m=100, side_y_m=100, skin=0)),
    lambda: decline.convert_decline(
        0.1, from_period_days=30, to_period_days=365, from_convention="other",
        to_convention="nominal", b=0, from_unit="fraction", to_unit="fraction"),
    lambda: multiphase.water_cut(oil_bbl=-1, water_bbl=1),
])
def test_promoted_operation_rejection_survives_pickle(operation):
    with pytest.raises(WellkitError) as caught:
        operation()
    assert_round_trips(caught.value)


def test_unpicklable_rejected_value_keeps_the_rest_of_the_error():
    with pytest.raises(WellkitError) as caught:
        spatial.subtract(lambda: None, None)
    copy = pickle.loads(pickle.dumps(caught.value))
    assert (str(copy), copy.code, copy.field) == (str(caught.value), "invalid_grid", "grid")
    assert copy.expected == "a Grid"
    assert copy.value.startswith("<function")


def test_rejected_job_returns_its_error_and_the_other_job_finishes():
    grid = spatial.Grid(x=(1,), y=(1,), values=(3,), crs="synthetic",
                        coordinate_unit="m", value_unit="u")
    other = replace(grid, crs="elsewhere")
    with ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn")) as pool:
        rejected = pool.submit(spatial.subtract, grid, other)
        accepted = pool.submit(spatial.subtract, grid, grid)
        with pytest.raises(WellkitError) as caught:
            rejected.result(timeout=60)
        assert accepted.result(timeout=60).values == (0.0,)
    assert (type(caught.value).__name__, caught.value.code) == ("GridError", "crs_mismatch")


@pytest.mark.parametrize(("field", "unit"), [
    ("cg_per_kpa", "1/kPa"),
    ("dz_dp_per_kpa", "1/kPa"),
    ("cg_per_psi", "1/psi"),
    ("first_density_coefficient_pa_s_m3_per_mol", "Pa·s·m³/mol"),
    ("co_volumes_m3_per_mol", "m³/mol"),
    ("viscosity_pa_s", "Pa·s"),
    ("pressure_kpa", "kPa"),
])
def test_unit_follows_the_longest_field_suffix(field, unit):
    assert _ValueRejection("numeric_range", field, 1.0, "a finite result").unit == unit


@pytest.mark.parametrize("operation", [
    lambda grid: spatial.subtract(1, grid),
    lambda grid: spatial.contours(1, levels=(1,), saddle="high"),
])
def test_spatial_has_one_code_for_an_object_that_is_not_a_grid(operation):
    with pytest.raises(WellkitError) as caught:
        operation(None)
    assert caught.value.code == "invalid_grid"


def test_spatial_has_one_code_for_a_boolean_given_as_a_number():
    grid = spatial.Grid(x=(1,), y=(1,), values=(1,), crs="synthetic",
                        coordinate_unit="m", value_unit="u")
    boolean = replace(grid, values=(True,))
    square_grid = replace(grid, x=(1, 2), y=(1, 2), values=(1, 1, 1, 1))
    square = ((0, 0), (2, 0), (2, 2), (0, 2), (0, 0))
    polygon = spatial.Polygon(exterior=square, crs="synthetic", coordinate_unit="m")
    linear = spatial.LinearVariogram(nugget=0, slope=1)
    operations = [
        lambda: spatial.subtract(boolean, grid),
        lambda: spatial.contours(replace(square_grid, values=(True, 1, 1, 1)), levels=(1,), saddle="high"),
        lambda: spatial.contours(square_grid, levels=(True,), saddle="high"),
        lambda: spatial.polygon_area(replace(polygon, exterior=((True, 0),) + square[1:])),
        lambda: spatial.coverage_integral(grid, polygon, x_edges=(True, 2), y_edges=(0, 2)),
        lambda: interpolate(spatial.IDW(power=True, max_neighbors=1)),
        lambda: interpolate(spatial.IDW(power=2, radius=True, max_neighbors=1)),
        lambda: interpolate(spatial.IDW(power=2, min_neighbors=True, max_neighbors=1)),
        lambda: interpolate(spatial.IDW(power=2, max_neighbors=True)),
        lambda: interpolate(spatial.ThinPlate(max_neighbors=True)),
        lambda: interpolate(spatial.Kriging(variogram=linear, min_neighbors=True, max_neighbors=4)),
        lambda: interpolate(spatial.Kriging(variogram=linear, max_neighbors="4")),
    ]
    for operation in operations:
        with pytest.raises(WellkitError) as caught:
            operation()
        assert caught.value.code == "invalid_number"


def test_rational_values_and_limits_are_written_as_short_decimals():
    grid = spatial.Grid(x=(1, 2), y=(1,), values=(1, 1), crs="synthetic",
                        coordinate_unit="m", value_unit="u")
    square = ((0, 0), (1e200, 0), (1e200, 1e200), (0, 1e200), (0, 0))
    polygon = spatial.Polygon(exterior=square, crs="synthetic", coordinate_unit="m")
    for operation, text in [
        (lambda: spatial.coverage_integral(grid, polygon, x_edges=(0.5, 1.6, 2.5), y_edges=(0.5, 1.5)),
         "within about "),
        (lambda: spatial.polygon_area(polygon), "area = about 1.0e+400"),
    ]:
        with pytest.raises(WellkitError) as caught:
            operation()
        assert text in str(caught.value)
        assert len(str(caught.value)) < 200


def test_mismatched_gas_state_limit_carries_its_unit():
    bg = fluids.FreeGasVolumeFactor(formation_volume_factor_rb_scf=0.001, pressure_psia=1999.5,
                                    temperature_f=150)
    with pytest.raises(WellkitError) as caught:
        fluids.water(temperature_f=220, pressure_psia=2000, salinity_weight_percent=4,
                     bubblepoint_pressure_psia=3000, gas_volume_factor=bg)
    assert caught.value.code == "gas_state_mismatch"
    assert str(caught.value) == (
        "gas_state_mismatch: gas_volume_factor.temperature_f = 150.0 °F. Expected 220 °F")


@pytest.mark.parametrize(("variogram", "field", "unit"), [
    (spatial.LinearVariogram(nugget=True, slope=1), "variogram.nugget", "u²"),
    (spatial.LinearVariogram(nugget=0, slope=True), "variogram.slope", "u²/m"),
    (spatial.SphericalVariogram(nugget=0, partial_sill=True, correlation_range=1),
     "variogram.partial_sill", "u²"),
    (spatial.SphericalVariogram(nugget=0, partial_sill=1, correlation_range=True),
     "variogram.correlation_range", "m"),
])
def test_variogram_rejection_carries_its_unit(variogram, field, unit):
    with pytest.raises(WellkitError) as caught:
        interpolate(spatial.Kriging(variogram=variogram, max_neighbors=4))
    assert f"{field} = True {unit}. " in str(caught.value)
