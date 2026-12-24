"""Oil material balance through the installed public API: published cases and known answers."""
import json
import runpy
import warnings
from dataclasses import replace
from datetime import datetime
from math import isclose, isfinite, pi
from pathlib import Path

import numpy as np
import pytest

from wellkit import ExperimentalWarning, WellkitError

with warnings.catch_warnings():
    warnings.simplefilter("ignore", ExperimentalWarning)
    from wellkit.reservoir import (InfiniteRadialAquifer, KnownInflux, MaterialBalancePoint,
                                   ScaledInflux, aquifer_influx, oil_material_balance)

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "specs/cases/oil-material-balance.json").read_text(encoding="utf-8"))
GUICO = DATA["guico"]
EVALUATION = runpy.run_path(str(ROOT / "evaluation/evaluate_oil_material_balance.py"))
PSI, ATMOSPHERE, BARREL, CUBIC_FOOT = 6894.757293168, 101325.0, 0.158987294928, 0.028316846592
MILLION = 1e6 * BARREL


def solve(points, **changes):
    arguments = dict(
        water_volume_factor_m3_m3=1.0, connate_water_saturation=0.0,
        water_compressibility_per_pa=0.0, rock_compressibility_per_pa=0.0, gas_cap_ratio=0.0,
        influx=None, pressure_error_pa=10 * PSI, initial_pressure_error_pa=10 * PSI,
        production_relative_error=0.01)
    return oil_material_balance(points, **(arguments | changes))


def seconds(first, last):
    """Time between two dates of the paper, month-day-year."""
    first, last = (datetime.strptime(date, "%m-%d-%y") for date in (first, last))
    return (last - first).total_seconds()


# Virginia Hills: all the gas stayed dissolved.

def virginia_hills(zone, *, printed_bo=False, **changes):
    start = zone["initial_pressure_psig"]
    initial = MaterialBalancePoint(
        time_s=0, pressure_pa=start * PSI + ATMOSPHERE, cumulative_oil_m3=0,
        cumulative_net_gas_m3=None, cumulative_net_water_m3=0,
        oil_volume_factor_m3_m3=zone["initial_bo"],
        solution_gas_ratio_m3_m3=None, gas_volume_factor_m3_m3=None)
    points = [initial]
    for date, pressure, oil, water, bo, _, compressibility, _ in zone["rows"]:
        from_compressibility = zone["initial_bo"] * (
            1 + compressibility * 1e-6 * (start - pressure))
        points.append(replace(
            initial, time_s=seconds(zone["initial_date"], date),
            pressure_pa=pressure * PSI + ATMOSPHERE, cumulative_oil_m3=oil * 1e3 * BARREL,
            cumulative_net_water_m3=water * 1e3 * BARREL,
            oil_volume_factor_m3_m3=bo if printed_bo else from_compressibility))
    saturation = zone["connate_water"]
    water = zone["swcw_per_million_psi"] * 1e-6 / saturation / PSI
    return solve(points, connate_water_saturation=saturation,
                 water_compressibility_per_pa=water,
                 rock_compressibility_per_pa=zone["cf_per_million_psi"] * 1e-6 / PSI, **changes)


@pytest.mark.parametrize("zone", DATA["virginia_hills"]["zones"], ids=lambda zone: zone["name"])
def test_virginia_hills(zone):
    result = virginia_hills(zone)
    million = result.oil_in_place_m3 / MILLION
    assert isclose(million, zone["fitted_million_stb"], abs_tol=0.06)
    # The paper reads its slopes from drawn lines.
    assert isclose(million, zone["printed_million_stb"], rel_tol=0.02)
    low, high = result.oil_in_place_interval_m3
    assert 2 * result.oil_in_place_m3 - high < zone["printed_million_stb"] * MILLION < high
    # An equilibrium aquifer would look the same in an undersaturated reservoir.
    assert low is None
    assert result.status == "conditional"
    assert "missing_drive_not_excluded" in result.reasons
    for row, printed in zip(result.rows, zone["rows"], strict=True):
        assert isclose(row.withdrawal_m3 / BARREL / 1e3, printed[5], rel_tol=2e-3)
        expansion = (row.oil_expansion_m3_m3 + row.rock_water_expansion_m3_m3) / zone["initial_bo"]
        shown = 3772 if printed[7] == 37771 else printed[7]
        assert isclose(expansion * 1e6, shown, rel_tol=2e-3, abs_tol=1)


@pytest.mark.parametrize("zone", DATA["virginia_hills"]["zones"], ids=lambda zone: zone["name"])
def test_virginia_hills_printed_volume_factors(zone):
    # Four decimals of Bo are coarse for so small an expansion, and disagree with the printed co.
    result = virginia_hills(zone, printed_bo=True)
    assert isclose(result.oil_in_place_m3 / MILLION, zone["fitted_from_printed_bo_million_stb"],
                   abs_tol=0.06)
    assert result.status == "conditional"


def test_hope_creek_is_refused_when_the_pressures_are_declared_better():
    # Its apparent oil in place climbs from 57 to 72 million STB as it is produced.
    zone = DATA["virginia_hills"]["zones"][1]
    result = virginia_hills(zone, pressure_error_pa=5 * PSI, initial_pressure_error_pa=5 * PSI)
    assert result.status == "not_determined"
    assert result.reasons == ("residual_trend", "scatter_above_errors")


# Guico: gas cap, influx and injection. Table 1 gives Bt, so Rs is held at Rsi.

def guico(corrected=True, **changes):
    fixes = {(c["date"], c["column"]): c["used"] for c in GUICO["corrections"]}
    points = []
    for values in GUICO["rows"]:
        row = dict(zip(GUICO["columns"], values, strict=True))
        if corrected:
            row |= {key: fixes[row["date"], key] for key in row if (row["date"], key) in fixes}
        ratio = CUBIC_FOOT / BARREL
        points.append(MaterialBalancePoint(
            time_s=seconds(GUICO["rows"][0][0], row["date"]),
            pressure_pa=row["pressure_psig"] * PSI + ATMOSPHERE,
            cumulative_oil_m3=row["np_million_stb"] * MILLION,
            cumulative_net_gas_m3=row["np_million_stb"] * MILLION * row["rp_scf_stb"] * ratio,
            cumulative_net_water_m3=(row["wp_million_bbl"] - row["wi_million_bbl"]) * MILLION,
            oil_volume_factor_m3_m3=row["bt"],
            solution_gas_ratio_m3_m3=GUICO["rsi_scf_stb"] * ratio,
            gas_volume_factor_m3_m3=row["bg_thousandths_rb_scf"] / 1e3 / ratio))
    first = GUICO["table_2_first_row"]
    arguments = dict(gas_cap_ratio=GUICO["gas_cap_ratio"], influx=guico_influx(3)) | changes
    return solve([points[0], *points[first:]], **arguments)


def guico_influx(column):
    """Printed sums of dp Q(tD), in 1e4 psi, times the printed Et."""
    return ScaledInflux(cumulative_shape=(0, *(row[0] * row[column] for row in GUICO["table_2"])))


def test_guico_terms_and_answer():
    result = guico()
    for row, printed in zip(result.rows, GUICO["table_2"], strict=True):
        assert isclose(row.oil_expansion_m3_m3
                       + GUICO["gas_cap_ratio"] * row.gas_cap_expansion_m3_m3, printed[0],
                       abs_tol=6e-5)
        assert isclose(row.withdrawal_m3 / MILLION, printed[1], rel_tol=2e-4)
    # The paper itself shows that N depends on the aquifer chosen.
    assert result.status == "conditional"
    assert result.reasons[0] == "missing_drive_not_excluded"
    assert isclose(result.oil_in_place_m3 / MILLION, GUICO["fitted_million_stb"], abs_tol=0.06)
    low, high = result.oil_in_place_interval_m3
    assert low is None
    assert 2 * result.oil_in_place_m3 - high < GUICO["printed_million_stb"] * MILLION < high
    # Uncorrected, the two rows miss the printed F, and the answer barely moves.
    raw = guico(corrected=False)
    missed = [index for index, (row, printed) in enumerate(zip(raw.rows, GUICO["table_2"]))
              if not isclose(row.withdrawal_m3 / MILLION, printed[1], rel_tol=2e-4)]
    assert missed == [3, 12]
    assert isclose(raw.oil_in_place_m3, result.oil_in_place_m3, rel_tol=0.01)


def test_guico_refuses_the_wrong_drives():
    alone = guico(influx=None)
    assert alone.status == "not_determined" and "residual_trend" in alone.reasons
    # The gas cap cannot stand in for the aquifer, and both cannot be fitted together.
    assert "unphysical_estimate" in guico(influx=None, gas_cap_ratio=None).reasons
    both = guico(gas_cap_ratio=None)
    assert both.status == "not_determined" and "unphysical_estimate" in both.reasons
    assert both.oil_in_place_m3 is both.gas_cap_ratio is both.influx_multiplier is None


@pytest.mark.parametrize("column", [4, 5])
def test_guico_refuses_the_aquifers_whose_plots_bend(column):
    # Fig. 1 of the paper bends up for re/rw = 15 with tD = 0.3t and down for re/rw = 75.
    result = guico(influx=guico_influx(column))
    assert result.status == "not_determined" and "residual_trend" in result.reasons


def test_guico_influx_from_aquifer_influx():
    # re/rw = 75 is not reached by tD = 0.3 per day, so an infinite aquifer gives the same sums.
    aquifer = InfiniteRadialAquifer(
        permeability_m2=1e-13, porosity=0.25, viscosity_pa_s=3e-4,
        total_compressibility_per_pa=1e-9, thickness_m=10, inner_radius_m=1000, circle_fraction=1)
    per_day = 0.3 * 0.25 * 3e-4 * 1e-9 * 1000**2 / 1e-13
    pressures = [row[1] * PSI for row in GUICO["rows"]]
    result = aquifer_influx([seconds(GUICO["rows"][0][0], row[0]) / 86400 * per_day
                             for row in GUICO["rows"]], pressures,
                            initial_pressure_pa=pressures[0], aquifer=aquifer)
    first = GUICO["table_2_first_row"]
    shape = [sample.cumulative_influx_m3 for sample in result.samples[first:]]
    unit = 2 * pi * 0.25 * 1e-9 * 10 * 1000**2 * PSI * 1e4
    for index, (volume, printed) in enumerate(zip(shape, GUICO["table_2"], strict=True)):
        if index != 3:  # 4-30-48: the printed sum is that of 30 November 1948.
            assert isclose(volume / unit / printed[0], printed[5], rel_tol=5e-3)
    # With wide errors the bend is not clear enough to refuse, and both sums agree.
    wide = dict(pressure_error_pa=20 * PSI, initial_pressure_error_pa=20 * PSI)
    answer = guico(influx=ScaledInflux(cumulative_shape=(0, *shape)), **wide)
    printed = guico(influx=guico_influx(5), **wide)
    assert isclose(answer.oil_in_place_m3, printed.oil_in_place_m3, rel_tol=0.06)


# Known answers, made here from the balance itself.

N, M, CONSTANT = 5e6, 0.35, 0.4
PRESSURES = (25e6, 24.2e6, 23.1e6, 22.4e6, 21e6, 20.3e6, 19e6, 18.2e6, 17e6)
INFLUX = tuple(2.5e4 * index**1.7 for index in range(9))
ROCK_WATER = dict(connate_water_saturation=0.2, water_compressibility_per_pa=4.4e-10,
                  rock_compressibility_per_pa=6e-10)


def exact(gas_cap, constant):
    """Points that satisfy the balance with Bo, Rs and Bg given by simple formulas."""
    points = []
    for index, pressure in enumerate(PRESSURES):
        x = pressure / PRESSURES[0]
        rs, bo, bg = 110 * x, 1.05 + 0.28 * x, 0.0045 / x
        expansion = (bo - 1.33 + (110 - rs) * bg + gas_cap * 1.33 * (1 / x - 1)
                     + (1 + gas_cap) * 1.33 * (0.2 * 4.4e-10 + 6e-10) / 0.8
                     * (PRESSURES[0] - pressure))
        water = 2e3 * index
        withdrawal = N * expansion + constant * INFLUX[index] - 1.03 * water
        producing = 110 + 9 * index
        oil = withdrawal / (bo + (producing - rs) * bg)
        points.append(MaterialBalancePoint(
            time_s=3e7 * index, pressure_pa=pressure, cumulative_oil_m3=oil,
            cumulative_net_gas_m3=producing * oil, cumulative_net_water_m3=water,
            oil_volume_factor_m3_m3=bo,
            solution_gas_ratio_m3_m3=rs, gas_volume_factor_m3_m3=bg))
    return points


def known(points, **changes):
    small = dict(pressure_error_pa=100, initial_pressure_error_pa=100,
                 production_relative_error=1e-4, water_volume_factor_m3_m3=1.03)
    return solve(points, **(ROCK_WATER | small | changes))


@pytest.mark.parametrize(("gas_cap", "constant", "ratio", "influx"), [
    (0, 0, 0, None),
    (M, 0, M, None),
    (M, 0, None, None),
    (M, 1, M, KnownInflux(cumulative_m3=INFLUX, relative_error=0.001)),
    (M, CONSTANT, M, ScaledInflux(cumulative_shape=INFLUX)),
    (M, CONSTANT, None, ScaledInflux(cumulative_shape=INFLUX)),
])
def test_exact_histories_return_what_made_them(gas_cap, constant, ratio, influx):
    result = known(exact(gas_cap, constant), gas_cap_ratio=ratio, influx=influx)
    assert result.status != "not_determined", result.reasons
    assert isclose(result.oil_in_place_m3, N, rel_tol=1e-6)
    assert isclose(result.gas_cap_ratio, gas_cap, rel_tol=1e-5, abs_tol=1e-12)
    assert (result.gas_cap_ratio_interval is None) == (ratio is not None)
    if type(influx) is ScaledInflux:
        assert isclose(result.influx_multiplier, constant, rel_tol=1e-5)
        low, high = result.influx_multiplier_interval
        assert low < constant < high
    else:
        assert result.influx_multiplier is None
    for row in result.rows:
        assert isclose(row.oil_share + row.gas_cap_share + row.rock_water_share
                       + row.influx_share, 1, rel_tol=1e-5)


def test_shared_errors_move_the_interval_by_hand():
    # Only the shared production error matters here, and N follows it one to one.
    result = known(exact(0, 0), pressure_error_pa=10, initial_pressure_error_pa=0,
                   production_relative_error=0.03)
    low, high = result.oil_in_place_interval_m3
    assert isclose((high - low) / 2 / N, 2.3646 * 0.03, rel_tol=1e-3)  # t at 97.5 %, 7 degrees
    # A known influx passes on its share of the withdrawal, taken at the fitted slope.
    influx = KnownInflux(cumulative_m3=INFLUX, relative_error=0.1)
    wide = known(exact(0, 1), influx=influx, pressure_error_pa=10, initial_pressure_error_pa=0,
                 production_relative_error=0)
    total = [row.oil_expansion_m3_m3 + row.rock_water_expansion_m3_m3 for row in wide.rows]
    slope = (sum(t * w for t, w in zip(total, INFLUX[1:])) / sum(t * t for t in total))
    low, high = wide.oil_in_place_interval_m3
    assert isclose((high - low) / 2, 2.3646 * 0.1 * slope, rel_tol=1e-3)


def test_a_missing_drive_is_refused_and_a_hidden_one_is_marked():
    ignored = known(exact(0, 1), pressure_error_pa=5e4)
    assert ignored.status == "not_determined" and "residual_trend" in ignored.reasons
    assert ignored.oil_in_place_m3 is None and ignored.rows[0].residual_m3 is None
    assert known(exact(M, 0), pressure_error_pa=5e4).status == "not_determined"


def test_small_drop_and_few_points():
    points = exact(0, 0)
    vague = known(points, pressure_error_pa=2e6)
    assert vague.status == "not_determined" and "small_pressure_drop" in vague.reasons
    with pytest.raises(WellkitError) as caught:
        known(points[:4])
    assert caught.value.code == "insufficient_observations"
    known(points[:5])


def test_gas_cap_that_expands_like_the_aquifer_is_inseparable():
    points = exact(M, 0)
    shape = [0, *(row.gas_cap_expansion_m3_m3 + row.rock_water_expansion_m3_m3
                  for row in known(points, gas_cap_ratio=M).rows)]
    result = known(points, gas_cap_ratio=None, influx=ScaledInflux(cumulative_shape=shape))
    assert result.status == "not_determined" and result.reasons == ("inseparable_terms",)
    assert result.error_probability is None and len(result.rows) == 8


def test_a_hidden_aquifer_with_a_steady_decline_is_never_a_confident_answer():
    # The pressures fall so evenly that the influx follows the expansion of the oil: the line
    # looks straight and its N is over half too high.
    estimate = EVALUATION["balance"]
    for seed in range(5):
        points, _, *errors = EVALUATION["history"](
            np.random.default_rng(seed), saturated=True, drop=4e6, count=7, water=0.6,
            aquifer="linear", curve=0.95, noise=1)
        result = estimate(points, None, *errors)
        assert result.status != "estimated"
        if result.status == "conditional":
            assert result.oil_in_place_m3 > 1.3 * EVALUATION["OIL"]
            low, _ = result.oil_in_place_interval_m3
            assert low is None or low < EVALUATION["OIL"]


@pytest.mark.parametrize("hidden", ["linear", "radial", "sealed", "radial and gas cap"])
def test_the_lower_limit_allows_for_drives_left_out(hidden):
    rng, answers = np.random.default_rng(31), 0
    for _ in range(40):
        points, _, *errors = EVALUATION["history"](rng, **EVALUATION["random_world"](rng, hidden))
        result = EVALUATION["balance"](points, None, *errors)
        assert result.status != "estimated"
        if result.status == "conditional":
            answers += 1
            low, _ = result.oil_in_place_interval_m3
            assert low is None or low < EVALUATION["OIL"]
    assert answers


def test_an_accurate_history_gives_a_lower_limit_and_an_estimate():
    result = known(exact(0, 0))
    low, high = result.oil_in_place_interval_m3
    assert result.status == "estimated" and result.reasons == ()
    assert N / 1.25 < low < N < high


def test_synthetic_histories_with_errors():
    rows = EVALUATION["measure"](20, seed=7)
    for name, row in rows.items():
        # A confident answer that misses the truth and is off by more than 10 %.
        assert row["wrong"] <= 0.1, name
    for name in ("solution gas", "known gas cap 0.4", "scaled influx"):
        assert rows[name]["answered"] >= 0.95 and rows[name]["covered"] >= 0.85, name
    for name in ("influx 0.5 ignored", "influx 1.0 ignored", "gas cap 0.4 ignored"):
        assert rows[name]["answered"] <= 0.1, name
    hidden = rows["equilibrium aquifer 0.5 ignored, undersaturated"]
    assert hidden["conditional"] == hidden["answered"]


POINTS = exact(0, 0)
NO_GAS = [replace(point, cumulative_net_gas_m3=None, solution_gas_ratio_m3_m3=None,
                  gas_volume_factor_m3_m3=None) for point in POINTS]


def swap(index, **values):
    return [*POINTS[:index], replace(POINTS[index], **values), *POINTS[index + 1:]]


@pytest.mark.parametrize(("points", "changes", "code", "field"), [
    (5, {}, "invalid_observation", "points"),
    ([*POINTS[:4], None, *POINTS[5:]], {}, "invalid_observation", "points[4]"),
    ([replace(POINTS[0], time_s=index) for index in range(1025)], {}, "history_limit", "points"),
    (swap(2, pressure_pa=0), {}, "invalid_observation", "points[2].pressure_pa"),
    (swap(2, pressure_pa=float("nan")), {}, "invalid_observation", "points[2].pressure_pa"),
    (swap(0, time_s=1), {}, "invalid_observation", "points[0].time_s"),
    (swap(4, time_s=9e7), {}, "invalid_time", "points[4].time_s"),
    (swap(3, gas_volume_factor_m3_m3=None), {}, "invalid_observation", "points[3]"),
    ([NO_GAS[0], *POINTS[1:]], {}, "invalid_observation", "points[1]"),
    (swap(0, cumulative_oil_m3=1), {}, "invalid_observation", "points[0].cumulative_oil_m3"),
    (swap(4, cumulative_oil_m3=1), {}, "invalid_observation", "points[4].cumulative_oil_m3"),
    ([replace(point, cumulative_oil_m3=0) for point in POINTS], {}, "invalid_observation",
     "points[8].cumulative_oil_m3"),
    (NO_GAS, dict(gas_cap_ratio=0.1), "invalid_gas_cap", "gas_cap_ratio"),
    (POINTS, dict(gas_cap_ratio=-0.1), "invalid_gas_cap", "gas_cap_ratio"),
    (POINTS, dict(connate_water_saturation=1), "invalid_rock_water", "connate_water_saturation"),
    (POINTS, dict(rock_compressibility_per_pa=-1), "invalid_rock_water",
     "rock_compressibility_per_pa"),
    (POINTS, dict(water_volume_factor_m3_m3=0), "invalid_rock_water", "water_volume_factor_m3_m3"),
    (POINTS, dict(pressure_error_pa=0), "invalid_error", "pressure_error_pa"),
    (POINTS, dict(production_relative_error=None), "invalid_error", "production_relative_error"),
    (POINTS, dict(influx=INFLUX), "invalid_influx", "influx"),
    (POINTS, dict(influx=ScaledInflux(cumulative_shape=INFLUX[1:])), "invalid_influx",
     "influx.cumulative_shape"),
    (POINTS, dict(influx=KnownInflux(cumulative_m3=(1, *INFLUX[1:]), relative_error=0)),
     "invalid_influx", "influx.cumulative_m3"),
    (POINTS, dict(influx=KnownInflux(cumulative_m3=INFLUX, relative_error=-1)),
     "invalid_influx", "influx.relative_error"),
    (swap(8, cumulative_net_gas_m3=1.7e308, gas_volume_factor_m3_m3=1e9), {}, "model_range",
     "points"),
])
def test_rejections(points, changes, code, field):
    with pytest.raises(WellkitError) as caught:
        known(points, **changes)
    assert (caught.value.code, caught.value.field) == (code, field)
    assert str(caught.value).startswith(f"{code}: ")


def test_flat_history_gives_a_reason_and_no_number():
    flat = [replace(point, pressure_pa=25e6, oil_volume_factor_m3_m3=1.33,
                    solution_gas_ratio_m3_m3=110, gas_volume_factor_m3_m3=0.0045)
            for point in POINTS]
    result = known(flat)
    assert result.status == "not_determined"
    assert set(result.reasons) == {"small_pressure_drop", "inseparable_terms"}
    assert all(isfinite(row.withdrawal_m3) for row in result.rows)
