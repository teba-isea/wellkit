"""The whole range of Kestin's tables, against printed values.

Viscosities: Kestin, Khalifa & Correia (1981), J. Phys. Chem. Ref. Data 10, 71-87,
Tables 1, 3, 12 and 13 (pp. 75, 76, 80, 81), printed in microPa s to 0.1.
Vapour pressures: Haas (1976), USGS Bulletin 1421-A, Tables 1, 9 and 18,
printed in bar to 0.001.
"""

import json
import warnings

import pytest

from wellkit import WellkitError, call, fluids
from wellkit import from_dict


def viscosity(temperature_c, pressure_mpa, nacl_molality, **options):
    return fluids.water_viscosity_kestin(
        temperature_c=temperature_c, pressure_mpa=pressure_mpa,
        nacl_molality=nacl_molality, **options)


# (t C, p MPa, m mol/kg, printed microPa s). The p* column is at 0.1 MPa below
# the boiling point and at the vapour pressure above it.
MEASURED = [
    (20, 0.1, 0, 1002.0),
    (100, 0.10133, 0, 282.1),
    (150, 0.4761, 0, 181.8),
]
EXTRAPOLATED = [
    (20, 35, 0, 988.2),
    (150, 35, 0, 190.7),
    (20, 35, 1, 1088.8),
    (20, 35, 5.5, 1866.4),
    (20, 0.1, 6, 1950.8),
    (75, 0.1, 6, 752.9),
    (150, 0.372, 6, 367.5),
    (20, 35, 6, 1991.7),
    (150, 30, 6, 378.1),
    (150, 35, 6, 379.9),
]


def tolerance(t, p):
    """Half of the last printed digit, except for p* above 100 C.

    There the printed values agree with the equations at 0.1 MPa, not at the
    vapour pressure their footnote names; the difference is below 0.15.
    """
    return 0.15 if t > 100 and p < 1 else 0.05


@pytest.mark.parametrize(("t", "p", "m", "printed"), MEASURED)
def test_low_pressure_edge_needs_no_keyword(t, p, m, printed):
    assert viscosity(t, p, m) * 1000 == pytest.approx(printed, abs=tolerance(t, p))


@pytest.mark.parametrize(("t", "p", "m", "printed"), EXTRAPOLATED)
def test_extrapolated_edges_match_the_tables(t, p, m, printed):
    value = viscosity(t, p, m, extrapolate_beyond_measurements=True)
    assert value * 1000 == pytest.approx(printed, abs=tolerance(t, p))
    with pytest.raises(WellkitError) as caught:
        viscosity(t, p, m)
    assert caught.value.code == "extrapolation_required"
    for part in ("extrapolate_beyond_measurements=True", "where the measurements end"):
        assert part in str(caught.value)


@pytest.mark.parametrize(("field", "value", "measured", "tabulated"), [
    ("pressure_mpa", 30.5, "30 MPa", "35 MPa"),
    ("nacl_molality", 5.5, "5.4 mol/kg", "6 mol/kg"),
])
def test_refusal_names_value_limits_and_keyword(field, value, measured, tabulated):
    request = {"temperature_c": 75, "pressure_mpa": 20, "nacl_molality": 2.5, field: value}
    with pytest.raises(WellkitError) as caught:
        fluids.water_viscosity_kestin(**request)
    error = caught.value.to_dict()
    assert error["code"] == "extrapolation_required" and error["field"] == field
    for part in (str(value), measured, tabulated, "extrapolate_beyond_measurements=True"):
        assert part in error["message"]
    assert call("fluids.water_viscosity_kestin", request)["error"] == error


@pytest.mark.parametrize("flag", [False, True])
@pytest.mark.parametrize(("field", "value"), [
    ("pressure_mpa", 35.001), ("nacl_molality", 6.001), ("temperature_c", 150.001),
    ("temperature_c", 19.999), ("pressure_mpa", 0.0999),
])
def test_outside_the_tables_is_refused_either_way(flag, field, value):
    request = {"temperature_c": 75, "pressure_mpa": 20, "nacl_molality": 2.5, field: value}
    with pytest.raises(WellkitError) as caught:
        fluids.water_viscosity_kestin(**request, extrapolate_beyond_measurements=flag)
    assert caught.value.code == "invalid_domain" and caught.value.field == field


# Printed vapour pressure in bar at 150 C.
@pytest.mark.parametrize(("m", "bar"), [(0, 4.760), (3, 4.257), (6, 3.719)])
def test_below_the_printed_vapour_pressure_is_refused(m, bar):
    assert viscosity(150, (bar + 0.001) / 10, m, extrapolate_beyond_measurements=True) > 0
    with pytest.raises(WellkitError) as caught:
        viscosity(150, (bar - 0.001) / 10, m, extrapolate_beyond_measurements=True)
    assert caught.value.field == "pressure_mpa" and "vapour pressure" in str(caught.value)


def test_pure_water_at_100_c_boils_just_above_a_tenth_of_a_megapascal():
    with pytest.raises(WellkitError):
        viscosity(100, 0.1013, 0)
    assert viscosity(100, 0.10133, 0) > 0
    # Salt lowers the vapour pressure below 0.1 MPa (0.783 bar at 6 mol/kg).
    assert viscosity(100, 0.1, 6, extrapolate_beyond_measurements=True) > 0


@pytest.mark.parametrize("flag", [1, 0, None, "true"])
def test_the_keyword_is_a_strict_boolean(flag):
    request = {"temperature_c": 75, "pressure_mpa": 20, "nacl_molality": 2.5,
               "extrapolate_beyond_measurements": flag}
    with pytest.raises(WellkitError) as caught:
        fluids.water_viscosity_kestin(**request)
    assert caught.value.code == "invalid_option"
    assert caught.value.field == "extrapolate_beyond_measurements"
    assert not call("fluids.water_viscosity_kestin", request)["ok"]


def test_the_keyword_changes_nothing_inside_the_measured_range():
    assert viscosity(75, 20, 2.5) == viscosity(75, 20, 2.5, extrapolate_beyond_measurements=True)
    assert viscosity(150, 30, 5.4) == viscosity(150, 30, 5.4, extrapolate_beyond_measurements=True)


def test_extrapolation_through_the_json_operation():
    request = {"temperature_c": 150, "pressure_mpa": 35, "nacl_molality": 6,
               "extrapolate_beyond_measurements": True}
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        direct = fluids.water_viscosity_kestin(**request)
        response = json.loads(json.dumps(call("fluids.water_viscosity_kestin", request)))
    assert response["ok"] and from_dict(response["result"]) == direct
