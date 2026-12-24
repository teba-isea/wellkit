"""Gas with CO2, H2S and N2: printed adjustments, published measurements, limits and refusals.

Expected numbers are copied from the sources named in specs/cases/pvt-sour-gas.json.
"""
import json
import runpy
import statistics
import warnings
from math import inf, nan
from pathlib import Path

import pytest

from wellkit import ExperimentalWarning, WellkitError, call, fluids
from wellkit._kernels.pvt.gas_sour import _wichert_aziz

with warnings.catch_warnings():
    warnings.simplefilter("ignore", ExperimentalWarning)
    from wellkit.fluids import sour_gas

pytestmark = pytest.mark.filterwarnings("ignore::wellkit.ExperimentalWarning")

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "specs/cases/pvt-sour-gas.json").read_text(encoding="utf-8"))
EVALUATION = runpy.run_path(str(ROOT / "evaluation/evaluate_sour_gas.py"))
summary = EVALUATION["summary"]
SAMPLE = dict(gas_specific_gravity=0.75, co2_mole_fraction=0.04, h2s_mole_fraction=0.06,
              n2_mole_fraction=0.01, pressure_psia=2000, temperature_f=180)
SWEET = dict(co2_mole_fraction=0, h2s_mole_fraction=0, n2_mole_fraction=0)


def rejected(**changes):
    with pytest.raises(WellkitError) as caught:
        sour_gas(**SAMPLE | changes)
    return caught.value


# Printed values.

def test_adjustment_printed_by_the_lecture():
    _, _, tpc, ppc, co2, h2s, epsilon, temperature, pressure = DATA["adjustment"]["rows"][0]
    result = _wichert_aziz(tpc, ppc, co2, h2s)
    assert result[0] == pytest.approx(epsilon, abs=6e-4)
    # The lecture rounds ppc to a decimal and prints the result with two.
    assert result[1:] == pytest.approx((temperature, pressure), abs=0.05 + 0.005)


def test_petrowiki_agrees_except_in_the_sign_the_spec_rejects():
    _, _, tpc, ppc, co2, h2s, epsilon, temperature, pressure = DATA["adjustment"]["rows"][1]
    result = _wichert_aziz(tpc, ppc, co2, h2s)
    assert result[:2] == pytest.approx((epsilon, temperature), abs=0.0055)
    with_minus = ppc * result[1] / (tpc - h2s * (1 - h2s) * result[0])
    # Its Tpc has two decimals and its inputs three figures.
    assert with_minus == pytest.approx(pressure, abs=0.06)


def test_without_impurities_it_is_the_sweet_gas():
    given = dict(gas_specific_gravity=0.7, pressure_psia=2000, temperature_f=180)
    sour, sweet = sour_gas(**given, **SWEET), fluids.gas_from_gravity(**given)
    shared = set(sour.__dataclass_fields__) & set(sweet.__dataclass_fields__)
    assert len(shared) == 19 and sour.viscosity_cp is not None
    assert {name: getattr(sour, name) for name in shared} == {
        name: getattr(sweet, name) for name in shared}
    assert sour.hydrocarbon_specific_gravity == 0.7 and sour.wichert_aziz_adjustment_r == 0


# Measured errors, as the spec states them.

def close(result, n, mean_absolute, mean, ninety, lowest, highest):
    assert result["n"] == n
    assert [result[key] for key in ("mean_absolute", "mean", "ninety_percent")] == pytest.approx(
        [mean_absolute, mean, ninety], abs=0.0051)
    assert [result["lowest"], result["highest"]] == pytest.approx([lowest, highest], abs=0.051)


@pytest.fixture(scope="module")
def wichert():
    return EVALUATION["wichert"]()


def test_z_against_the_table_of_wichert(wichert):
    kept = [row for row in wichert if not row["shifted"]]
    near = [row for row in wichert if not row["screened"]]
    assert (len(wichert), len(kept), len(near)) == (952, 842, 820)
    close(summary([row["error"] for row in kept]), 805, 1.30, 0.47, 2.88, -22.6, 6.4)
    close(summary([row["error"] for row in near]), 784, 1.17, 0.63, 2.68, -5.0, 6.4)
    # Of the 22 unexplained points one is refused, so 805 is 784 and 21.
    unexplained = [row for row in kept if row["screened"]]
    refused = [row for row in unexplained if row["state"] is None]
    assert (len(unexplained), len(refused)) == (22, 1)
    assert (refused[0]["temperature"], refused[0]["pressure"]) == (77, 3014)
    every = summary([row["error"] for row in wichert])
    assert every["n"] == 915 and every["mean_absolute"] == pytest.approx(2.14, abs=0.0051)
    by_h2s = EVALUATION["ranges"](kept, lambda row: row["h2s"], (-1, 0, .05, .15, .3, .514))
    for result, expected in zip(by_h2s.values(), (
            (166, 1.37, -0.06, 3.61, -22.6, 4.9), (122, 1.43, 1.04, 2.90, -2.5, 6.4),
            (226, 0.96, 0.69, 2.08, -5.2, 3.1), (207, 1.36, 0.28, 2.85, -14.8, 4.8),
            (84, 1.70, 0.54, 3.63, -5.0, 5.7)), strict=True):
        close(result, *expected)


def test_the_typing_errors_are_one_group():
    gaps = [z - reference for *_, points in DATA["wichert"]["sets"]
            for _, z, reference in points if abs(z - reference) > 0.04]
    assert (len(gaps), sum(abs(gap - 0.1) < 0.02 for gap in gaps)) == (132, 110)


def test_a_typing_error_is_shown_by_a_second_print():
    again = {row[1]: row for row in DATA["elsharkawy"]["repeated_in_wichert"]}
    first = next(z for gas, temperature, *_, points in DATA["wichert"]["sets"]
                 if (gas, temperature) == ("R&J-Mixture-20", 120)
                 for pressure, z, _ in points if pressure == 1000)
    assert (first, again[1714][-1]) == (0.902, 0.802)


def test_z_against_other_measurements():
    groups = {}
    for row in EVALUATION["elsharkawy"]():
        groups.setdefault(row["group"], []).append(row["error"])
    assert set(groups["CO2-rich gas"]) == {None}
    for name, n, size, low, high in (
            ("sour gas condensate", 7, 2.24, -4.6, -1.4), ("very light gas", 7, 1.81, -2.3, -1.0),
            ("separate gases", 4, 0.99, -2.4, 0.8)):
        result = summary(groups[name])
        assert result["n"] == n
        assert result["mean_absolute"] == pytest.approx(size, abs=0.0051)
        assert (result["lowest"], result["highest"]) == pytest.approx((low, high), abs=0.051)
    for other, n, size, low, high in (("co2", 84, 0.83, -2.0, 0.8), ("n2", 122, 1.60, -2.6, 0.1),
                                      ("h2s", 179, 5.93, -1.4, 13.4)):
        result = summary([row["error"] for row in EVALUATION["binary"](other)])
        assert result["n"] == n
        assert result["mean_absolute"] == pytest.approx(size, abs=0.0051)
        assert (result["lowest"], result["highest"]) == pytest.approx((low, high), abs=0.051)


def test_viscosity_against_davani():
    errors = EVALUATION["viscosity"]()
    for gas, n, mean, low, high in (((0, 0.05), 27, -6.8, -11.3, -2.3),
                                    ((0, 0.1), 27, -7.5, -11.9, -2.3),
                                    ((0.1, 0), 18, -11.5, -15.8, -3.1)):
        assert len(errors[gas]) == n
        assert (statistics.mean(errors[gas]), min(errors[gas]), max(errors[gas])) == (
            pytest.approx((mean, low, high), abs=0.051))


# Physical identities.

def test_state_is_consistent():
    state = sour_gas(**SAMPLE)
    rankine = 180 + 459.67
    assert state.density_lbm_ft3 == pytest.approx(
        2000 * 0.75 * 28.9647 / (state.z_factor * 10.732 * rankine), rel=1e-12)
    assert state.formation_volume_factor_rcf_scf == pytest.approx(
        14.65 / 519.67 * state.z_factor * rankine / 2000, rel=1e-12)
    step = 0.01
    above, below = (sour_gas(**SAMPLE | {"pressure_psia": 2000 + d}).z_factor
                    for d in (step, -step))
    assert state.dz_dp_per_psi == pytest.approx((above - below) / (2 * step), rel=1e-6)
    assert state.compressibility_per_psi == pytest.approx(
        1 / 2000 - state.dz_dp_per_psi / state.z_factor, rel=1e-12)


# Viscosity only where it was measured.

@pytest.mark.parametrize("changes, reason", [
    (dict(h2s_mole_fraction=1e-6), "h2s_mole_fraction above 0"),
    (dict(co2_mole_fraction=0.101), "co2_mole_fraction above 0.1"),
    (dict(n2_mole_fraction=0.101), "n2_mole_fraction above 0.1"),
    (dict(temperature_f=99), "temperature_f = 99 degF"),
    (dict(gas_specific_gravity=0.8), "molar_mass_g_mol")])
def test_viscosity_reasons(changes, reason):
    base = SAMPLE | SWEET | dict(gas_specific_gravity=0.7)
    assert sour_gas(**base).viscosity_unavailable_reason is None
    state = sour_gas(**base | changes)
    assert state.viscosity_cp is None and reason in state.viscosity_unavailable_reason


# Limits.

@pytest.mark.parametrize("changes, field", [
    (dict(co2_mole_fraction=0.546, h2s_mole_fraction=0, gas_specific_gravity=1.2),
     "co2_mole_fraction"),
    (dict(h2s_mole_fraction=0.515, gas_specific_gravity=1.2), "h2s_mole_fraction"),
    (dict(n2_mole_fraction=0.253), "n2_mole_fraction"),
    (dict(h2s_mole_fraction=-1e-9), "h2s_mole_fraction"),
    (dict(co2_mole_fraction=0.3, h2s_mole_fraction=0.26, gas_specific_gravity=1.2),
     "co2_mole_fraction + h2s_mole_fraction"),
    (dict(co2_mole_fraction=0.2, h2s_mole_fraction=0.2, n2_mole_fraction=0.2,
          gas_specific_gravity=1.2),
     "co2_mole_fraction + h2s_mole_fraction + n2_mole_fraction"),
    (dict(pressure_psia=153.9), "pressure_psia"), (dict(pressure_psia=7026.1), "pressure_psia"),
    (dict(temperature_f=39.9), "temperature_f"), (dict(temperature_f=300.1), "temperature_f"),
    (dict(gas_specific_gravity=0.6), "hydrocarbon_specific_gravity"),
    (dict(gas_specific_gravity=1.65), "hydrocarbon_specific_gravity"),
    (dict(h2s_mole_fraction=0.45, gas_specific_gravity=1.1, temperature_f=50),
     "temperature_reduced"),
    (dict(standard_pressure_psia=0), "standard_pressure_psia")])
def test_outside_the_measurements(changes, field):
    error = rejected(**changes)
    assert (error.code, error.field) == ("invalid_domain", field)


def test_temperature_limit_is_told_in_fahrenheit():
    assert "from 40 to 300" in str(rejected(temperature_f=320))


@pytest.mark.parametrize("name", [*SAMPLE, "standard_pressure_psia", "standard_temperature_f"])
@pytest.mark.parametrize("value", [nan, inf, True, "1", None, 10**400])
def test_not_a_number(name, value):
    error = rejected(**{name: value})
    assert (error.code, error.field) == ("invalid_number", name)


def test_experimental():
    assert fluids.sour_gas.__stability__ == "experimental"
    assert call("fluids.sour_gas", {})["ok"] is False
