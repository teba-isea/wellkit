"""Fixed synthetic checks for an installed Wellkit wheel.

Run this file with the installed wheel's python -I.
The tolerance allows floating-point rounding on these well-scaled examples.
It is not a field uncertainty estimate. A zero reference requires exact zero.
"""

import json
from datetime import date
from fractions import Fraction
from math import isclose, isfinite, log, pi

from wellkit import (
    WellkitError,
    decline,
    fluids,
    patterns,
    production,
    reservoir,
    series,
    spatial,
    sweep,
    typewell,
)

PROTOCOL = "wellkit-public-v2"
REL_TOL = 1e-12


def check(name, inputs, expected, measure):
    """Keep a failing calculation local to its case and omit private exception text."""
    try:
        observed = measure()
        if type(observed) not in (int, float) or not isfinite(observed):
            observed = None
    except Exception:  # noqa: BLE001 - a candidate failure must still produce a report
        observed = None
    return {
        "id": name,
        "inputs": inputs,
        "expected": expected,
        "observed": observed,
        "rel_tol": REL_TOL,
        "abs_tol": 0.0,
        "passed": observed is not None and isclose(observed, expected, rel_tol=REL_TOL),
    }


def april_forecast():
    history = [
        decline.MonthlyVolume(date(2024, month, 1), volume)
        for month, volume in enumerate((310, 290, 310), 1)
    ]
    fit = decline.fit_monthly(history, decline.Exponential(), stop=date(2024, 4, 1))
    return decline.forecast(fit.model, as_of=date(2024, 3, 31), months=1)[-1].volume_bbl


def wape(predicted, observed):
    """Sum absolute errors divided by total observed volume, as a fraction."""
    return sum(abs(p - y) for p, y in zip(predicted, observed, strict=True)) / sum(observed)


def rejection_rate(valid_history, zero_history, controls):
    rejected = 0
    cases = ((valid_history, None), (zero_history, "measured_zero"))
    for history, expected_rejection in cases:
        try:
            production.forecast_monthly(history, decline.Exponential(), **controls)
        except WellkitError as exc:
            if exc.code != expected_rejection:
                raise
            rejected += 1
    return rejected / len(cases)


def monthly_benchmark():
    months = [date(2024, month, 1) for month in (1, 3, 5)]
    measured = [310, 620, 930]
    history = [
        decline.MonthlyVolume(month, volume)
        for month, volume in zip(months, measured, strict=True)
    ]
    zero_history = [decline.MonthlyVolume(months[0], 0), *history[1:]]
    targets = [650, 730]
    controls = {"as_of": date(2024, 5, 31), "months": 2}
    inputs = {
        "months": [month.isoformat() for month in months],
        "as_of": controls["as_of"].isoformat(),
        "history_bbl": measured,
        "observed_bbl": targets,
    }

    def fitted_volumes():
        forecast = production.forecast_monthly(history, decline.Exponential(), **controls)
        return [row.volume_bbl for row in forecast.forecast[1:]]

    def persistence_volumes():
        forecast = production.persist_monthly(history, **controls)
        return [row.persistence_bbl for row in forecast.rows]

    # The 31-day history rises, so a nonincreasing fit minimizes squared
    # error at the mean of 620 bbl per 31 days. June and July give 600, 620.
    yield check(
        "production.fit_wape", inputs, 160 / 1380, lambda: wape(fitted_volumes(), targets)
    )
    # Last observed rate is 930/31 bbl/day. June and July give 900, 930.
    yield check(
        "production.persistence_wape",
        inputs,
        450 / 1380,
        lambda: wape(persistence_volumes(), targets),
    )
    yield check(
        "production.rejection_rate",
        dict(inputs, second_history_bbl=[0, *measured[1:]], expected_code="measured_zero"),
        0.5,
        lambda: rejection_rate(history, zero_history, controls),
    )


def april_median():
    data = [
        typewell.MonthlyValue(well, date(2024, month, 1), days * rate)
        for well, rate in zip("ABC", (8, 10, 12))
        for month, days in enumerate((31, 29, 31), 1)
    ]
    aligned = typewell.align(data, typewell.FirstValid(), factors=None)
    rows = [
        typewell.OffsetValue(row.completion_id, row.offset_months, row.normalized_value)
        for row in aligned
    ]
    forecast = typewell.forecast_p50(
        rows,
        value_unit="bbl",
        base_month=date(2024, 1, 1),
        min_count=3,
        fit_start=date(2024, 1, 1),
        fit_stop=date(2024, 4, 1),
        as_of=date(2024, 3, 31),
        months=1,
    )
    return forecast.projection[-1].volume_bbl


def interpolate(distance, power):
    samples = spatial.SampleSet(
        samples=(
            spatial.Sample(x=1, y=0, value=0),
            spatial.Sample(x=distance, y=0, value=9),
        ),
        crs="LOCAL",
        coordinate_unit="m",
        value_unit="u",
    )
    target = spatial.GridGeometry(x=(0,), y=(0,), crs="LOCAL", coordinate_unit="m")
    return spatial.interpolate(samples, target, spatial.IDW(power=power, max_neighbors=2)).values[0]


def covered_volume():
    grid = spatial.Grid(
        x=(0.5, 1.5),
        y=(0.5,),
        values=(8, None),
        crs="LOCAL",
        coordinate_unit="m",
        value_unit="m",
    )
    shape = spatial.Polygon(
        exterior=((0.25, 0), (1.75, 0), (1.75, 1), (0.25, 1), (0.25, 0)),
        crs="LOCAL",
        coordinate_unit="m",
    )
    return spatial.coverage_integral(
        grid, shape, x_edges=(0, 1, 2), y_edges=(0, 1)
    ).integral


def assigned_injection():
    month = date(2025, 1, 1)
    rows = patterns.allocate_monthly(
        [patterns.CompletionVolume(month, "C", 100, 200)],
        [
            patterns.Membership("C", key, month, None, factor, 0.1)
            for key, factor in (("A", 0.25), ("B", 0.75))
        ],
        volume_unit="m3",
    )
    total = 0.0
    for row in rows:
        if row.injection is None:
            raise ValueError("missing allocated injection")
        total += row.injection
    return total


def radial_days():
    model = sweep.RadialInjector(
        reservoir_rate=12 * pi,
        thickness=6,
        porosity=0.25,
        length_unit="m",
        time_unit="day",
        rate_unit="m3/day",
        rate_basis="reservoir",
    )
    return sweep.radial_travel_time(model, start_radius=1, end_radius=5).elapsed_time


def checks():
    yield check(
        "series.february_bbl_day",
        {"year": 2024, "month": 2, "bbl": 290},
        10,
        lambda: (
            series.average_daily_rate(
                290,
                period=series.Period(date(2024, 2, 1), date(2024, 3, 1)),
                volume_unit="bbl",
            ).average_rate
        ),
    )
    # Constant 10 bbl/day over a leap-year quarter gives 300 bbl in April.
    yield check(
        "decline.april_bbl", {"year": 2024, "bbl": [310, 290, 310]}, 300, april_forecast
    )
    yield from monthly_benchmark()
    yield check(
        "typewell.april_bbl", {"year": 2024, "bbl_day": [8, 10, 12]}, 300, april_median
    )
    # With distances 1 and 2**k and exponent n/k, the weight ratio is exactly 2**n.
    for k in (1, 2, 4, 8):
        for n in range(k, 2 * k + 1):
            yield check(
                f"spatial.idw.{k}.{n}",
                {"distances_m": [1, 2**k], "values": [0, 9], "power": n / k},
                float(Fraction(9, 1 + 2**n)),
                lambda k=k, n=n: interpolate(2**k, n / k),
            )
    yield check(
        "spatial.covered_m3", {"covered_m2": 0.75, "thickness_m": 8}, 6, covered_volume
    )
    yield check(
        "patterns.injection_m3",
        {"injection_m3": 200, "factors": [0.25, 0.75], "loss": 0.1},
        180,
        assigned_injection,
    )
    # The annular pore volume is pi*(25-1)*6*0.25 = 36*pi m3.
    yield check(
        "sweep.radial_days",
        {"radii_m": [1, 5], "thickness_m": 6, "porosity": 0.25, "m3_day": 12 * pi},
        3,
        radial_days,
    )
    gas = {
        "pressure_psia": 1465,
        "temperature_f": 140.33,  # 600 degR
        "z_factor": 0.9,
        "standard_pressure_psia": 14.65,
        "standard_temperature_f": 60,
        "standard_z_factor": 1,
    }
    # Bg = (Z/Zsc) * (T/Tsc) * (Psc/P) in cubic feet per standard cubic foot.
    yield check(
        "fluids.formation_volume_factor_rcf_scf",
        gas,
        float(Fraction(9, 10) * Fraction(60000, 51967) / 100),
        lambda: fluids.gas_volume_factor_from_z(**gas).formation_volume_factor_rcf_scf,
    )
    # Closed tank: each (S/J)*ln(2) halves drawdown. Withdrawal is S*(pi-p).
    controls = {
        "initial_pressure_pa": 2e7,
        "bottomhole_pressure_pa": 1e7,
        "storage_m3_per_pa": 1e-5,
    }
    for j in (0, 1, 2, 4):
        elapsed = j * 1e4 * log(2)
        inputs = dict(controls, productivity_m3_per_pa_s=1e-9, elapsed_s=elapsed)
        fraction = 2 ** (-j)
        for field, expected in (
            ("average_pressure_pa", 1e7 * (1 + fraction)),
            ("rate_m3_per_s", 0.01 * fraction),
            ("cumulative_m3", 100 * (1 - fraction)),
        ):

            def measure(elapsed=elapsed, field=field):
                well = reservoir.ConstantProductivity(productivity_m3_per_pa_s=1e-9)
                state = reservoir.forecast(well, [elapsed], **controls).states[0]
                return getattr(state, field)

            yield check(f"reservoir.{field}.{j}", inputs, expected, measure)


if __name__ == "__main__":
    results = list(checks())
    passed = all(result["passed"] for result in results)
    print(
        json.dumps(
            {"protocol": PROTOCOL, "passed": passed, "checks": results}, allow_nan=False
        )
    )
    raise SystemExit(0 if passed else 1)
