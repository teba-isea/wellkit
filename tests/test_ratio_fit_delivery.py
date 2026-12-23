"""Validate projection metadata at the point of three-phase delivery."""

from dataclasses import replace
from datetime import date, datetime
from math import inf, nan

import pytest

from wellkit import WellkitError, decline, multiphase as mp, ratio_fit as rf


BASIS = mp.GasStandard(14.65, 60)
OTHER_BASIS = mp.GasStandard(14.73, 60)
HISTORY = tuple(date(2024, month, 1) for month in (1, 2, 3))
FUTURE = tuple(date(2024, month, 1) for month in (4, 5, 6, 7))


def oil_future(volumes=(800, 700, 600, 500)):
    return [decline.MonthlyVolume(month, volume)
            for month, volume in zip(FUTURE, volumes, strict=True)]


def fitted(kind="GOR", *, domain="time"):
    oil = [decline.MonthlyVolume(month, 100) for month in HISTORY]
    gas = [mp.GasMonthlyVolume(month, 1_000_000) for month in HISTORY]
    liquid = [decline.MonthlyVolume(month, volume)
              for month, volume in zip(HISTORY, (50, 100, 150), strict=True)]
    if kind == "GOR":
        primary = oil
        associated = [mp.GasMonthlyVolume(month, volume)
                      for month, volume in zip(HISTORY, (5000, 10000, 15000), strict=True)]
    else:
        primary, associated = (oil if kind == "WOR" else gas), liquid
    history = rf.derive_monthly_ratios(kind, primary, associated, gas_basis=BASIS)
    return rf.fit_monthly_ratio(history, method="linear", domain=domain)


def project(fit, primary, *, basis=BASIS):
    return rf.project_monthly_ratios(fit, primary, gas_basis=basis, extrapolate=True)


def oil_delivery(primary, gor, *, wor=mp.ConstantRatio("WOR", 1), basis=BASIS):
    return mp.forecast_oil(primary, gor=gor, wor=wor, gas_basis=basis)


def test_projected_gor_cannot_be_relabelled_at_a_different_gas_pressure():
    primary = oil_future()
    gor = project(fitted(), primary)
    with pytest.raises(WellkitError) as error:
        oil_delivery(primary, gor, basis=OTHER_BASIS)
    assert error.value.code == "gas_basis_mismatch"


def test_cumulative_projection_cannot_be_delivered_against_other_volumes():
    gor = project(fitted(domain="cumulative"), oil_future())
    with pytest.raises(WellkitError) as error:
        oil_delivery(oil_future((1, 1, 1, 1)), gor)
    assert error.value.code == "primary_mismatch"


def test_replaced_fit_cannot_select_an_unrecognized_method():
    with pytest.raises(WellkitError) as error:
        project(replace(fitted(), method="cubic"), oil_future())
    assert error.value.code == "invalid_method"


@pytest.mark.parametrize("volumes", [(700, 800, 600, 500), (800, 700, 600, 501)])
def test_cumulative_projection_compares_each_month_even_with_same_total(volumes):
    gor = project(fitted(domain="cumulative"), oil_future())
    with pytest.raises(WellkitError) as error:
        oil_delivery(oil_future(volumes), gor)
    assert error.value.code == "primary_mismatch"


def test_equivalent_inputs_and_manual_ratios_deliver_identical_results():
    primary = oil_future()
    gor = project(fitted(domain="cumulative"), primary)
    equivalent = reversed(oil_future((800.0, 700.0, 600.0, 500.0)))
    manual = mp.MonthlyRatios(gor.kind, gor.values)
    assert oil_delivery(equivalent, gor, basis=mp.GasStandard(14.65, 60.0)) == oil_delivery(
        primary, manual
    )
    assert oil_delivery(oil_future((1, 1, 1, 1)), manual, basis=OTHER_BASIS).gas_basis == OTHER_BASIS


def test_time_projection_can_be_delivered_with_new_volume_values():
    gor = project(fitted(), oil_future())
    changed_primary = oil_future((1, 2, 0, 4))
    assert oil_delivery(changed_primary, gor) == oil_delivery(
        changed_primary, mp.MonthlyRatios(gor.kind, gor.values)
    )


@pytest.mark.parametrize("domain", ["time", "cumulative"])
def test_wor_is_independent_of_gas_basis(domain):
    primary = oil_future()
    fit = fitted("WOR", domain=domain)
    wor = project(fit, primary, basis=OTHER_BASIS)
    gor = mp.ConstantRatio("GOR", 1)
    assert oil_delivery(primary, gor, wor=wor, basis=OTHER_BASIS).rows == oil_delivery(
        primary, gor, wor=wor
    ).rows


@pytest.mark.parametrize("kind", ["CGR", "WGR"])
def test_gas_primary_ratio_checks_temperature_and_volumes(kind):
    primary = [mp.GasMonthlyVolume(month, 1_000_000) for month in FUTURE]
    schedule = project(fitted(kind, domain="cumulative"), primary)
    ratios = {"cgr": mp.ConstantRatio("CGR", 1), "wgr": mp.ConstantRatio("WGR", 1)}
    ratios[kind.lower()] = schedule
    with pytest.raises(WellkitError) as error:
        mp.forecast_gas(primary, **ratios, gas_basis=mp.GasStandard(14.65, 61))
    assert error.value.code == "gas_basis_mismatch"
    assert mp.forecast_gas(primary, **ratios, gas_basis=BASIS).gas_basis == BASIS
    different = [replace(primary[0], volume_scf=2_000_000), *primary[1:]]
    with pytest.raises(WellkitError) as error:
        mp.forecast_gas(different, **ratios, gas_basis=BASIS)
    assert error.value.code == "primary_mismatch"


@pytest.mark.parametrize(("changes", "code"), [
    ({"domain": "volume"}, "invalid_domain"),
    ({"kind": "GLR"}, "invalid_kind"),
    ({"reference": 0}, "invalid_fit"),
    ({"reference": 1000}, "invalid_fit"),
    ({"intercept": nan}, "invalid_fit"),
    ({"intercept": -1}, "invalid_fit"),
    ({"slope": inf}, "invalid_fit"),
    ({"slope": True}, "invalid_fit"),
    ({"coordinate_min": -1}, "invalid_fit"),
    ({"coordinate_max": inf}, "invalid_fit"),
    ({"origin": date(2024, 1, 2)}, "invalid_fit"),
    ({"through": datetime(2024, 3, 1)}, "invalid_fit"),
    ({"origin": date(2024, 4, 1)}, "invalid_fit"),
    ({"closing_primary_volume": -1}, "invalid_fit"),
    ({"gas_basis": mp.GasStandard(0, 60)}, "invalid_gas_basis"),
])
def test_projection_rejects_invalid_replaced_fit_fields(changes, code):
    with pytest.raises(WellkitError) as error:
        project(replace(fitted(), **changes), oil_future())
    assert error.value.code == code
