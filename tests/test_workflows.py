"""Public workflows exercise calendar, balance and reporting conventions."""

from dataclasses import replace
from datetime import date
from math import log

import pytest

from wellkit import WellkitError, patterns, reservoir, typewell


def test_closed_tank_half_times_conserve_reservoir_volume():
    half_time = log(2) * 1e4
    result = reservoir.forecast(
        reservoir.ConstantProductivity(productivity_m3_per_pa_s=1e-9),
        [0, half_time, 2 * half_time],
        initial_pressure_pa=20e6,
        bottomhole_pressure_pa=10e6,
        storage_m3_per_pa=1e-5,
    )
    for row, fraction in zip(result.states, (1, 0.5, 0.25), strict=True):
        assert row.average_pressure_pa == pytest.approx(1e7 * (1 + fraction), rel=1e-12)
        assert row.rate_m3_per_s == pytest.approx(0.01 * fraction, rel=1e-12)
        assert row.cumulative_m3 == pytest.approx(100 * (1 - fraction), rel=1e-12)


def test_rebased_cohort_preserves_calendar_day_rate_by_choice():
    data = [
        typewell.MonthlyValue(w, date(2024, m, 1), days * q)
        for w, q in zip("abc", (8, 10, 12))
        for m, days in enumerate([31, 29, 31], 1)
    ]
    base = date(2024, 2, 1)
    fixed = typewell.cohort_volumes(
        data, typewell.FirstValid(), base_month=base, preserve="volume"
    )
    assert [row.p50 for row in typewell.monthly_percentiles(fixed, min_count=3)] == [
        310,
        290,
        310,
    ]
    rates = typewell.cohort_volumes(
        data, typewell.FirstValid(), base_month=base, preserve="daily_rate"
    )
    result = typewell.forecast_p50(
        rates,
        value_unit="bbl",
        base_month=base,
        min_count=3,
        fit_start=base,
        fit_stop=date(2024, 5, 1),
        as_of=date(2024, 4, 30),
        months=1,
    )
    assert [row.volume_bbl for row in result.history] == pytest.approx([290, 310, 300])
    assert result.projection[-1].volume_bbl == pytest.approx(310, rel=1e-12)


def test_rebasing_preserves_zero_and_missing_and_rejects_implicit_policy():
    rows = [
        typewell.MonthlyValue("a", date(2024, m, 1), value)
        for m, value in [(1, 0), (3, None)]
    ]
    base = date(2024, 2, 1)
    result = typewell.cohort_volumes(
        rows, typewell.FirstValid(), base_month=base, preserve="daily_rate"
    )
    assert [(row.offset_months, row.value) for row in result] == [(0, 0), (2, None)]
    with pytest.raises(WellkitError):
        typewell.cohort_volumes(
            rows, typewell.FirstValid(), base_month=base, preserve="auto"
        )


@pytest.mark.parametrize(
    "factors,loss,residual,lost",
    [
        ((0.8, 0.8), 0.1, -60, 32),
        ((0.5, 0.5), None, 0, None),
        ((0.25, 0.5), 0, 25, 0),
        ((0.5, None), 0, None, None),
    ],
)
def test_allocation_balance_accounts_for_loss_and_overlap(
    factors, loss, residual, lost
):
    month = date(2025, 1, 1)
    volumes = [patterns.CompletionVolume(month, "A", 100, 200)]
    members = [
        patterns.Membership("A", name, month, None, f, loss)
        for name, f in zip("XY", factors)
    ]
    (balance,) = patterns.reconcile_monthly(
        iter(volumes), iter(members), volume_unit="m3"
    )
    assert balance.production_residual == pytest.approx(residual)
    assert balance.injection_residual == pytest.approx(
        2 * residual if residual is not None else None
    )
    assert balance.injection_loss == lost
    if lost is not None:
        assert sum(
            a.injection for a in balance.allocations
        ) + lost + balance.injection_residual == pytest.approx(200)


def test_radial_surface_rate_scales_inversely_with_formation_volume_factor():
    scales = reservoir.RadialScales(
        permeability_m2=1e-13,
        thickness_m=10,
        viscosity_pa_s=0.001,
        porosity=0.2,
        total_compressibility_per_pa=1e-9,
        well_radius_m=0.1,
        initial_pressure_pa=2e7,
        bottomhole_pressure_pa=1e7,
        formation_volume_factor_m3_m3=1.2,
    )
    surface = reservoir.radial_surface_rate(3600, scales=scales)
    unity = reservoir.radial_surface_rate(
        3600, scales=replace(scales, formation_volume_factor_m3_m3=1)
    )
    assert surface.surface_rate_m3_s * 1.2 == pytest.approx(
        unity.surface_rate_m3_s, rel=1e-12
    )


def test_full_partition_has_zero_residual_despite_product_rounding():
    month = date(2025, 1, 1)
    source = patterns.CompletionVolume(month, "C", 3, 3)
    partitions = [
        patterns.Membership("C", name, month, None, factor, 0)
        for name, factor in zip("AB", (0.2, 0.8))
    ]
    (balance,) = patterns.reconcile_monthly([source], partitions, volume_unit="m3")
    assert balance.production_residual == balance.injection_residual == 0


def test_unrepresentable_residual_is_rejected():
    month = date(2025, 1, 1)
    source = patterns.CompletionVolume(month, "C", 1e308, None)
    memberships = [patterns.Membership("C", name, month, None, 1, 0) for name in "ABC"]
    with pytest.raises(WellkitError, match="nonfinite_result"):
        patterns.reconcile_monthly([source], memberships, volume_unit="m3")
