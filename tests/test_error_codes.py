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
    *(PACKAGE / f"{name}.py" for name in ("production", "decline", "typewell", "series", "sweep", "patterns", "spatial", "serialize",
                                                "_call")),
    *(path for name in ("decline", "typewell", "series", "patterns", "grid")
      for path in (PACKAGE / "_kernels" / name).glob("*.py")),
    *(PACKAGE / "_kernels" / "pvt").glob("fetkovich_*.py"),
    *(PACKAGE / "_kernels" / "pvt" / f"{name}.py"
      for name in ("aquifer_finite_sealed", "aquifer_rate_pressure", "wd_infinite_pressure")),
    PACKAGE / "_frames.py", PACKAGE / "tables.py", *(PACKAGE / "_kernels" / "tables").glob("*.py"),
]

PROMOTED_SOURCES = {
    "_removed.py": {"removed"},
    "multiphase.py": {
        "water_cut", "forecast_oil", "forecast_gas", "_oil_months", "_reported_volumes",
        "_monthly_label", "_primary_volumes", "_ratio_values", "_number", "_rounded", "_gas_standard",
        "PrimaryCurve", "ProjectedMonthlyRatios", "_checked", "forecast_oil_continuous", "forecast_gas_continuous",
    },
    "_kernels/multiphase_continuous.py": None,
    "ratio_fit.py": {
        "derive_monthly_ratios", "_phase_volumes", "_intervals", "RatioFit", "fit_monthly_ratio",
        "_choice", "_validate_history", "_solve", "_feature", "_predict", "_validate_projection_fit",
        "project_monthly_ratios",
    },
    "_kernels/ratio_comparison.py": None,
    "_kernels/comparison.py": None,
    "_kernels/decline/rate_curve_comparison.py": None,
    "reservoir.py": {
        "productivity", "_productivity", "_check_well", "_items", "_number",
        "PressureInterval", "forecast", "_intervals", "_scheduled", "forecast_tabulated",
        "_observed", "_bounds", "fit", "aquifer_response",
        "InfiniteRadialAquifer", "aquifer_influx", "_influx_scale", "_balance_points",
        "_influx_series", "oil_material_balance", "_balance", "_gas_points",
        "gas_material_balance",
    },
    "_kernels/pvt/pss_variable.py": {"ConstitutivePoint", "variable_pss", "_items", "_number", "_exhausted", "_out"},
    "_kernels/production_clock.py": {
        "prepare_interval_history", "prepare_monthly_history", "_reports_at_release",
        "_monthly_through", "_covered_report_data", "_nonnegative", "_divide",
        "ForecastClock", "_availability_segments", "_active_age",
    },
    "_kernels/diagnostics.py": None,
    "_kernels/well_allocation.py": None,
    "well.py": None,
    "tubing.py": {"_records", "Station", "TubingSection", "_check_liquid", "_FluidGrid",
                  "_intervals", "_March", "_boundary", "tubing_pressure", "_check_ends",
                  "OutflowPoint", "PumpPoint", "inflow_corners", "_increasing",
                  "operating_points", "GasLiquidPoint", "_window", "_GasLiquidMarch",
                  "gas_liquid_pressure"},
    "diluent.py": None,
    "rods.py": None,
    "heavy_oil.py": None,
    "pump_choice.py": None,
    "viscosity.py": None,
    "gas_deliverability.py": None,
    "relative_permeability.py": None,
    "finite_aquifer.py": None,
    "changes.py": None,
    "diluent_plan.py": None,
    "_kernels/chosen_test.py": None,
    "pcp.py": {"_finite", "_displacement", "_speed", "displacement_from_geometry", "IntakeFluid",
               "_rates", "_efficiency", "volumetric_efficiency", "CurvePoint", "PumpCurve",
               "_curves", "_inside", "_read", "curve_rate", "_differential", "pump_load",
               "surface_efficiency"},
    "_kernels/pvt/vertical_rectangle_pss.py": {"CenteredRectanglePSS", "_positive_result"},
    "_kernels/pvt/vertical_pss.py": {"VerticalPSS"},
    "_kernels/pvt/horizontal_well_pss.py": None,
    "_kernels/pvt/fractured_linear_pss.py": {"FracturedLinearPSS", "_representable"},
    "_kernels/pvt/fractured_rectangle_pss.py": {"FracturedRectanglePSS", "_representable"},
    "_kernels/pvt/well_rejection.py": {"check_skin", "number"},
    "fluids.py": {
        "water", "water_saturated_volumetrics_mccain", "water_solution_gas_mccain",
        "gas_from_gravity", "gas_pseudocritical_mccain", "gas_z_kareem",
        "gas_volume_factor_from_z", "gas_from_composition", "binary_gas_viscosity", "_co_volumes", "oil", "oil_bubblepoint", "oil_equilibrium", "_temperature", "_finite_ratio", "_public_names",
    },
    "_kernels/pvt/oil_equilibrium.py": {"_number", "_positive", "_fluid", "_pb", "black_oil_fluid"},
    "_kernels/pvt/oil_checked_state.py": None,
    "_kernels/pvt/water.py": None,
    "_kernels/pvt/gas_composition_eos.py": None,
    "_kernels/pvt/gas_composition_state.py": None,
    "_kernels/pvt/dilute_gas_mixture_viscosity.py": None,
    "_kernels/pvt/first_density_gas_viscosity.py": None,
    "_kernels/pvt/water_equilibrium.py": None,
    "_kernels/pvt/water_state.py": None,
    "_kernels/pvt/water_effective_state.py": None,
    "_kernels/pvt/gas_gravity.py": None,
    "_kernels/pvt/gas_state.py": None,
    "_kernels/pvt/gas_z.py": None,
    "_kernels/pvt/gas_transport.py": None,
    "_kernels/statistical_loss.py": None,
    "_kernels/statistical_curve.py": {"number", "vector", "finite", "_exponential"},
}

FORMATTED_CODES = {
    "multiphase.py": {"f'invalid_{phase}'": {"invalid_primary", "invalid_associated"}},
    "well_rejection.py": {
        "f'invalid_{name}'": {
            "invalid_drainage_radius_m", "invalid_area_per_side_m2", "invalid_half_width_m",
            "invalid_permeability_m2", "invalid_thickness_m", "invalid_viscosity_pa_s",
            "invalid_well_radius_m", "invalid_side_x_m", "invalid_side_y_m", "invalid_skin",
            "invalid_permeability_x_m2", "invalid_permeability_y_m2", "invalid_permeability_z_m2",
            "invalid_box_x_m", "invalid_box_y_m", "invalid_well_length_m", "invalid_well_x_m",
            "invalid_well_y_m", "invalid_well_z_m", "invalid_fracture_conductivity_m3",
            "invalid_half_length_m",
        },
    },
}
# Grid kernels name a label mismatch after the label that differs.
_LABELS = {"crs", "coordinate_unit", "value_unit"}
_PLANE = {"crs", "coordinate_unit"}
for _name, _variable, _keys in (
        ("subtract_aligned.py", "key", _LABELS | {"shape", "x", "y"}),
        ("resample.py", "key", _LABELS), ("idw.py", "key", _LABELS),
        ("kriging.py", "key", _LABELS), ("thin_plate.py", "key", _LABELS),
        ("coverage.py", "key", _PLANE), ("polygon_mask.py", "key", _PLANE),
        ("overlay.py", "label", _PLANE)):
    FORMATTED_CODES[_name] = {f"{_variable} + '_mismatch'": {f"{key}_mismatch" for key in _keys}}
WELL_KERNEL_SETUP = {"unsupported_context", "unsupported_units"}
TABULATED_KERNEL_SETUP = {"unsupported_units_or_basis"}
# The public water and gas functions fix these arguments or choose the branch.
WATER_GAS_KERNEL_SETUP = {
    "unsupported_gas", "unsupported_phase", "unsupported_salinity_basis",
    "unsupported_viscosity_basis", "unsupported_regime", "below_bubble_point",
    "not_below_bubble_point",
}

# black_oil_fluid builds the mapping, so its declaration and units cannot be wrong.
OIL_KERNEL_SETUP = {"unsupported_fluid", "unit_mismatch"}

# These helpers forward their code argument. Check defaults and callers below.
FORWARDING = {
    **{f"{name}.py": {"_fail": 0} for name in (
        "aggregation", "allocation", "anisotropic_fronts", "anisotropy", "fronts", "geodesic",
        "geometry", "multiwell_time", "streamlines", "sweep_allocation", "travel_time",
        "weighted_allocation")},
    "sweep.py": {"_reject": 0},
    **{f"{name}.py": {"refuse": 0} for name in ("_frames", "read", "match", "options", "clean", "join", "wells")},
    "patterns.py": {"_reject": 0},
    "alignment.py": {"_fail": 0},
    "events.py": {"_fail": 0},
    "forecast.py": {"_fail": 0},
    "statistics.py": {"_fail": 0},
    "classic_rate_time.py": {"_float": 1},
    "discount.py": {"_label": 1, "_number": 1},
    "log_time.py": {"_number": 1},
    "multiphase.py": {"_number": 2, "_checked": 2},
    "multiphase_continuous.py": {"_checked": 2},
    "numerics.py": {"_number": 1},
    "production_clock.py": {"_nonnegative": 2},
    "diagnostics.py": {"_finite": 2},
    "changes.py": {"_number": 1, "_rejection": 0, "positive": 1, "latest": 0},
    "chosen_test.py": {"_rejection": 0},
    "diluent.py": {"_number": 1, "_rejection": 0, "_choice": 2},
    "rods.py": {"_number": 1, "_rejection": 0},
    "heavy_oil.py": {"_number": 1, "_rejection": 0},
    "pump_choice.py": {"_number": 1, "_rejection": 0},
    "viscosity.py": {"_number": 1, "_rejection": 0},
    "diluent_plan.py": {"_number": 1, "_rejection": 0, "latest": 0},
    "gas_deliverability.py": {"_number": 1, "_rejection": 0, "_distinct": 1, "_nonnegative": 3},
    "relative_permeability.py": {"_number": 1, "_rejection": 0},
    "finite_aquifer.py": {"_number": 1, "_rejection": 0},
    "pcp.py": {"_number": 1, "_rejection": 0, "_inside": 3},
    "well.py": {"_number": 1, "_rejection": 0, "_absolute": 3},
    "tubing.py": {"_number": 1, "_rejection": 0, "_records": 3},
    "pss_variable.py": {"_rejection": 0, "_items": 1},
    "reservoir.py": {"_rejection": 0, "_number": 1, "_items": 1},
    "ratio_fit.py": {"_number": 2, "_checked": 2, "_choice": 3},
    "vertical_rectangle_pss.py": {"_positive_result": 1},
    "fractured_linear_pss.py": {"_representable": 1},
    "fractured_rectangle_pss.py": {"_representable": 1},
    "horizontal_well_pss.py": {"_refuse": 0, "_within": 0},
    "well_allocation.py": {"_reject": 0},
}


def _symbol(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def _literals(node, formatted):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return {node.value}
    if isinstance(node, ast.IfExp):
        return _literals(node.body, formatted) | _literals(node.orelse, formatted)
    if isinstance(node, ast.Name) and node.id == "code":
        return set()
    # A rejection rethrown with its argument or month added keeps the code it had.
    if isinstance(node, ast.Attribute) and ast.unparse(node) in ("exc.code", "error.code"):
        return set()
    if isinstance(node, (ast.JoinedStr, ast.BinOp)) and ast.unparse(node) in formatted:
        return formatted[ast.unparse(node)]
    raise AssertionError(f"expected a literal code or forwarded code, got {ast.dump(node)}")


def _source_codes(path, symbols=None):
    forwarding = FORWARDING.get(path.name, {})
    formatted = FORMATTED_CODES.get(path.name, {})
    tree = ast.parse(path.read_text(encoding="utf-8"))
    roots = [tree]
    if symbols is not None:
        roots = [node for node in tree.body if getattr(node, "name", None) in symbols]
        assert {node.name for node in roots} == symbols, path
    codes = set()
    for node in (node for root in roots for node in ast.walk(root)):
        if isinstance(node, ast.Assign) and any(_symbol(target) == "code" for target in node.targets):
            codes.update(_literals(node.value, formatted))
        if isinstance(node, ast.FunctionDef) and node.name in forwarding:
            names = [arg.arg for arg in node.args.args]
            for name, default in zip(reversed(names), reversed(node.args.defaults)):
                if name == "code":
                    codes.update(_literals(default, formatted))
        if not isinstance(node, ast.Call):
            continue
        name = _symbol(node.func)
        keyword = next((kw.value for kw in node.keywords if kw.arg == "code"), None)
        if name == "WellkitError" and isinstance(keyword, ast.Subscript):
            # Reconstitution of an existing error envelope.
            assert path.name == "serialize.py"
        elif name in ("WellkitError", "_iterable", "_pairs"):
            assert keyword is not None, f"missing code in {path}:{node.lineno}"
            codes.update(_literals(keyword, formatted))
        elif name == "FitError" and path.name in ("arps_monthly.py", "arps_weighted.py"):
            assert keyword is not None, f"missing code in {path}:{node.lineno}"
            codes.update(_literals(keyword, formatted))
        elif name in ("_ValueRejection", "refused"):
            codes.update(_literals(node.args[0], formatted))
        elif name == "AssertionError":
            # One unreachable invariant; any other bare assertion is still a failure.
            assert [ast.literal_eval(arg) for arg in node.args] == ["capacity stop outside exposure"]
            assert path.name == "multiphase_continuous.py"
        elif name.endswith("Error") and name != "OverflowError":
            codes.update(_literals(node.args[0], formatted))
        elif name in forwarding and len(node.args) > forwarding[name]:
            codes.update(_literals(node.args[forwarding[name]], formatted))
    return codes


def test_stable_error_codes_match_documentation():
    actual = set().union(*(_source_codes(path) for path in SOURCES))
    for path, symbols in PROMOTED_SOURCES.items():
        codes = _source_codes(PACKAGE / path, symbols)
        if path.endswith(("vertical_rectangle_pss.py", "vertical_pss.py", "fractured_linear_pss.py",
                          "fractured_rectangle_pss.py")):
            # The public adapter supplies fixed units and context to the kernel.
            codes -= WELL_KERNEL_SETUP
        if path.endswith("pss_variable.py"):
            codes -= TABULATED_KERNEL_SETUP
        if path.startswith("_kernels/pvt/oil_"):
            codes -= OIL_KERNEL_SETUP
        if path.startswith(("_kernels/pvt/water", "_kernels/pvt/gas_")):
            codes -= WATER_GAS_KERNEL_SETUP
        actual.update(codes)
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
