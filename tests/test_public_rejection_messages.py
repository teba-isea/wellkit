"""Public fluid, spatial and aquifer range rejections with their physical limits."""

import ast
import inspect
import re
from dataclasses import replace
from pathlib import Path

import pytest

from wellkit import WellkitError, call, fluids, reservoir, spatial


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


@pytest.mark.parametrize(("operation", "field", "details"), [
    (lambda: fluids.oil_bubblepoint(replace(oil(), stock_tank_api=45)),
     "stock_tank_api", ("45.0", "°API", "excluding 45")),
    (lambda: fluids.oil(oil(), pressure_psia=100),
     "pressure_psia", ("100.0", "psia", "130 to 5000")),
    (lambda: fluids.oil_equilibrium(oil(), pressure_psia=8000),
     "pressure_psia", ("8000.0", "psia", "130 to 7000")),
    (lambda: fluids.water(temperature_f=220, pressure_psia=3000,
                          salinity_weight_percent=4, bubble_point_psia=5000),
     "bubble_point_psia", ("5000.0", "psia", "4351")),
    (lambda: fluids.water_saturated_volumetrics_mccain(
        temperature_f=300, pressure_psia=2000, salinity_weight_percent=0),
     "temperature_f", ("300.0", "°F", "100 to 260")),
    (lambda: fluids.water_solution_gas_mccain(
        temperature_f=150, pressure_psia=2000, salinity_weight_percent=31, bubble_point_psia=2000),
     "salinity_weight_percent", ("31.0", "wt%", "0 to 30")),
    (lambda: fluids.gas_pseudocritical_mccain(gas_specific_gravity_air=0.5),
     "gas_specific_gravity_air", ("0.5", "0.6 to 1.6")),
    (lambda: fluids.gas_z_kareem(pressure_reduced=0.1, temperature_reduced=1.5),
     "pressure_reduced", ("0.1", "0.2 to 15")),
    (lambda: fluids.gas_volume_factor_from_z(
        pressure_psia=-1, temperature_rankine=600, z_factor=1,
        standard_pressure_psia=14.65, standard_temperature_rankine=519.67, standard_z_factor=1),
     "pressure_psia", ("-1.0", "psia", "greater than 0")),
    (lambda: fluids.gas_from_gravity(
        gas_specific_gravity_air=0.75, air_molar_mass_g_mol=28.97, pressure_psia=2000,
        temperature_rankine=900, standard_pressure_psia=14.65,
        standard_temperature_rankine=519.67, standard_z_factor=1),
     "temperature_rankine", ("900.0", "°R", "559.67 to 799.67")),
    (lambda: fluids.gas_from_composition(
        (), interactions=(), molar_masses=(), pressure_kpa=-1, temperature_k=300,
        reference_pressure_kpa=100, reference_temperature_k=300),
     "reservoir.state", ("-1.0", "kPa", "positive pressure")),
    (lambda: fluids.binary_gas_viscosity(
        (), interaction_viscosity_pa_s=1e-5, cross_section_ratio=1, temperature_k=300,
        model=fluids.FirstDensity(contact_diameters_m=(1e-10, 1e-10),
                                  co_volumes_m3_per_mol=(1e-5, 1e-5, 1e-5),
                                  molar_density_mol_m3=301)),
     "molar_density_mol_m3", ("301.0", "mol/m³", "0 to 300")),
    (lambda: interpolate(spatial.IDW(power=2, radius=-1)),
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
])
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
    ("pressure_mpa", 31, "MPa", "1 to 30"),
    ("nacl_molality", 6, "mol/kg", "0 to 5.4"),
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
