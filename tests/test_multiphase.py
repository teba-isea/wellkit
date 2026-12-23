"""Public composition, validation, and numeric range checks."""

from datetime import date, datetime
from sys import float_info

import pytest

from wellkit import WellkitError, call, decline, multiphase as mp, production


JAN = date(2024, 1, 1)
FEB = date(2024, 2, 1)
MAR = date(2024, 3, 1)
BASIS = mp.GasStandard(14.73, 60)
GOR = mp.ConstantRatio("GOR", 600)
WOR = mp.ConstantRatio("WOR", 0.5)
CGR = mp.ConstantRatio("CGR", 4)
WGR = mp.ConstantRatio("WGR", 1)


def test_stable_monthly_forecast_supplies_interval_volume_and_excludes_cutoff():
    history = [decline.MonthlyVolume(date(2023, 11, 1), 1200),
               decline.MonthlyVolume(date(2023, 12, 1), 620),
               decline.MonthlyVolume(JAN, 310)]
    primary = production.forecast_monthly(
        history, decline.Exponential(), as_of=date(2024, 1, 31), months=2
    )
    result = mp.forecast_oil(primary, gor=GOR, wor=WOR, gas_basis=BASIS)
    february, march = result.rows
    assert [row.month for row in result.rows] == [FEB, MAR]
    assert result.gas_basis == BASIS
    assert february.oil.volume == primary.forecast[1].volume_bbl
    assert february.oil.cumulative == february.oil.volume
    assert february.oil.average_rate == february.oil.volume / 29
    assert february.oil.average_rate != primary.forecast[1].rate_bbl_day
    assert march.gas.cumulative == pytest.approx(
        600 * (primary.forecast[1].volume_bbl + primary.forecast[2].volume_bbl)
    )


def test_availability_scenario_is_used_once():
    history = [
        production.AvailabilityVolume(decline.MonthlyVolume(date(2023, 11, 1), 150), 360),
        production.AvailabilityVolume(decline.MonthlyVolume(date(2023, 12, 1), 155), 372),
        production.AvailabilityVolume(decline.MonthlyVolume(JAN, 155), 372),
    ]
    primary = production.forecast_monthly_with_availability(
        history, as_of=date(2024, 1, 31), months=1, future_fraction=0.25
    )
    row, = mp.forecast_oil(primary, gor=GOR, wor=WOR, gas_basis=BASIS).rows
    assert row.oil.volume == 72.5
    assert row.gas.volume == 43_500
    assert row.water.average_rate == 1.25


def test_effective_ratios_must_be_present_even_when_primary_is_zero():
    missing = mp.MonthlyRatios("WGR", [mp.MonthlyRatio(JAN, 1)])
    primary = [mp.GasMonthlyVolume(JAN, 1_000_000), mp.GasMonthlyVolume(FEB, 0)]
    with pytest.raises(WellkitError) as caught:
        mp.forecast_gas(primary, cgr=CGR, wgr=missing, gas_basis=BASIS)
    assert caught.value.code == "ratio_coverage"
    january, february = mp.forecast_gas(primary, cgr=CGR, wgr=WGR, gas_basis=BASIS).rows
    assert february.gas.volume == february.condensate.volume == february.water.volume == 0
    assert february.water.cumulative == january.water.cumulative == 1


@pytest.mark.parametrize(("primary", "code"), [
    (None, "invalid_primary"),
    ([], "invalid_primary"),
    ([mp.GasMonthlyVolume(FEB, 123)], "invalid_primary"),
    ([decline.MonthlyVolume(FEB, 123, complete=False)], "invalid_primary"),
    ([decline.MonthlyVolume(date(2024, 2, 2), 123)], "invalid_month"),
    ([decline.MonthlyVolume(datetime(2024, 2, 1), 123)], "invalid_month"),
    ([decline.MonthlyVolume("2024-02-01", 123)], "invalid_month"),
    ([decline.MonthlyVolume(FEB, 123), decline.MonthlyVolume(FEB, 124)], "duplicate_month"),
    ([decline.MonthlyVolume(JAN, 123), decline.MonthlyVolume(MAR, 123)], "missing_month"),
])
def test_primary_schema(primary, code):
    with pytest.raises(WellkitError) as caught:
        mp.forecast_oil(primary, gor=GOR, wor=WOR, gas_basis=BASIS)
    assert caught.value.code == code


@pytest.mark.parametrize(("months", "message"), [
    ((1, 3), "1 month is missing from the primary volumes, 2024-01-01 through 2024-03-01. The first is 2024-02-01"),
    ((6, 1, 3), "3 months are missing from the primary volumes, 2024-01-01 through 2024-06-01. The first is 2024-02-01"),
])
def test_missing_primary_months_are_counted(months, message):
    oil = [decline.MonthlyVolume(date(2024, month, 1), 123) for month in months]
    gas = [mp.GasMonthlyVolume(row.month, 123) for row in oil]
    for refused in (lambda: mp.forecast_oil(oil, gor=GOR, wor=WOR, gas_basis=BASIS),
                    lambda: mp.forecast_gas(gas, cgr=CGR, wgr=WGR, gas_basis=BASIS)):
        with pytest.raises(WellkitError) as caught:
            refused()
        assert caught.value.code == "missing_month"
        assert str(caught.value) == message


@pytest.mark.parametrize(("gor", "code"), [
    (None, "invalid_ratio"),
    (CGR, "incompatible_ratio"),
    (mp.MonthlyRatios("GOR", [("2024-02-01", 10)]), "invalid_ratio"),
    (mp.MonthlyRatios("GOR", None), "invalid_ratio"),
    (mp.MonthlyRatios("GOR", [mp.MonthlyRatio(date(2024, 2, 29), 600)]), "invalid_month"),
    (mp.MonthlyRatios("GOR", [mp.MonthlyRatio(FEB, 1)] * 2), "duplicate_month"),
    (mp.MonthlyRatios("GOR", [mp.MonthlyRatio(FEB, 1), mp.MonthlyRatio(MAR, 1)]),
     "ratio_coverage"),
])
def test_ratio_schema(gor, code):
    with pytest.raises(WellkitError) as caught:
        mp.forecast_oil([decline.MonthlyVolume(FEB, 290)], gor=gor, wor=WOR, gas_basis=BASIS)
    assert caught.value.code == code


@pytest.mark.parametrize("value", [-1, float("inf"), float("-inf"), float("nan"), True, "5"])
def test_volume_and_ratio_require_finite_nonnegative_numbers(value):
    with pytest.raises(WellkitError) as primary:
        mp.forecast_gas([mp.GasMonthlyVolume(FEB, value)], cgr=CGR, wgr=WGR, gas_basis=BASIS)
    assert primary.value.code == "invalid_primary"
    with pytest.raises(WellkitError) as ratio:
        mp.forecast_gas([mp.GasMonthlyVolume(FEB, 0)],
                       cgr=mp.ConstantRatio("CGR", value), wgr=WGR, gas_basis=BASIS)
    assert ratio.value.code == "invalid_ratio"


@pytest.mark.parametrize("basis", [
    None, mp.GasStandard(0, 60), mp.GasStandard(14.73, -459.67),
    mp.GasStandard(14.73, float("nan")),
])
def test_explicit_gas_reporting_conditions(basis):
    with pytest.raises(WellkitError) as caught:
        mp.forecast_gas([mp.GasMonthlyVolume(FEB, 0)], cgr=CGR, wgr=WGR, gas_basis=basis)
    assert caught.value.code == "invalid_gas_basis"


def test_scf_scaling_avoids_intermediate_overflow_and_underflow():
    primary = [mp.GasMonthlyVolume(JAN, 1e308), mp.GasMonthlyVolume(FEB, 1e-310)]
    big, small = mp.forecast_gas(
        primary, gas_basis=BASIS, wgr=mp.ConstantRatio("WGR", 0),
        cgr=mp.MonthlyRatios("CGR", [mp.MonthlyRatio(JAN, 1e6), mp.MonthlyRatio(FEB, 1e308)]),
    ).rows
    assert big.condensate.volume == 1e308
    assert small.condensate.volume == pytest.approx(1e-8, rel=1e-13, abs=0)
    assert small.water.volume == 0


def test_cumulative_preserves_small_intervals():
    primary = [decline.MonthlyVolume(JAN, 10**16), decline.MonthlyVolume(FEB, 1),
               decline.MonthlyVolume(MAR, 1)]
    result = mp.forecast_oil(primary, gor=mp.ConstantRatio("GOR", 1), wor=WOR, gas_basis=BASIS)
    assert result.rows[-1].oil.cumulative == result.rows[-1].gas.cumulative == 10**16 + 2


@pytest.mark.parametrize(("primary", "gor"), [
    ([decline.MonthlyVolume(FEB, 10**400)], GOR),
    ([decline.MonthlyVolume(FEB, float_info.max)], GOR),
    ([decline.MonthlyVolume(JAN, 1e308), decline.MonthlyVolume(FEB, 1e308)],
     mp.ConstantRatio("GOR", 0)),
    ([decline.MonthlyVolume(FEB, 1e-300)], mp.ConstantRatio("GOR", 1e-50)),
    ([decline.MonthlyVolume(FEB, 5e-324)], mp.ConstantRatio("GOR", 0)),
])
def test_numeric_range_errors_for_inputs_intervals_rates_and_cumulative(primary, gor):
    with pytest.raises(WellkitError) as caught:
        mp.forecast_oil(primary, gor=gor, wor=mp.ConstantRatio("WOR", 0), gas_basis=BASIS)
    assert caught.value.code == "numeric_range"


@pytest.mark.parametrize("request_part,field", [
    ({"gor": {"wellkit": "0", "type": "multiphase.PowerRatio", "data": {}}}, "gor"),
    ({"clock": {}}, "clock"),
    ({"primary": {"wellkit": "0", "type": "multiphase.PrimaryCurve", "data": {
        "curve": {"wellkit": "0", "type": "decline.SmoothTHM", "data": {}}}}}, "primary.curve"),
])
def test_experimental_continuous_options_are_refused_by_call(request_part, field):
    error = call("multiphase.forecast_oil_continuous", request_part)["error"]
    assert (error["code"], error["field"]) == ("experimental_operation", field)
