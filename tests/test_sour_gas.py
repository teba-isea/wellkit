"""Gas with CO2, H2S and N2: printed adjustments, published measurements, limits and refusals.

Expected numbers are copied from the sources named in specs/cases/pvt-sour-gas.json.
"""
import json
import runpy
from math import exp, inf, log10, nan
from pathlib import Path

import pytest

from wellkit import WellkitError, dumps, fluids, loads
from wellkit._kernels.pvt.gas_sour import _wichert_aziz
from wellkit.fluids import sour_gas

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

def test_public_adjustment_matches_both_printed_examples():
    # Half of the third decimal, plus the double rounding of the lecture.
    for computed, printed in EVALUATION["adjustments"]():
        assert computed == pytest.approx(printed, abs=6e-4)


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
    # A sweet gas has no viscosity here; gas_from_gravity gives it.
    shared -= {"viscosity_cp", "viscosity_model", "viscosity_unavailable_reason"}
    assert len(shared) == 16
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


def test_compressibility_against_the_slope_of_measured_z():
    for other, n, size, low, high in (("co2", 66, 1.06, -3.32, 2.19), ("n2", 14, 1.35, 0.27, 2.32),
                                       ("h2s", 6, 3.51, 0.44, 5.65)):
        result = summary(EVALUATION["compressibility"](other))
        assert result["n"] == n
        assert [result[key] for key in ("mean_absolute", "lowest", "highest")] == pytest.approx(
            [size, low, high], abs=0.0051)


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


def test_viscosity_is_the_published_equation():
    # Methane with 10 % CO2: the Lee form of Elsharkawy (2006) and its CO2 term, by hand.
    state = sour_gas(gas_specific_gravity=0.6503, co2_mole_fraction=0.1, h2s_mole_fraction=0,
                     n2_mole_fraction=0, pressure_psia=6000, temperature_f=200)
    t, mass = 659.67, state.molar_mass_g_mol
    rho = state.density_lbm_ft3 / 62.42796
    k = (9.379 + 0.01607 * mass) * t ** 1.5 / (209.2 + 19.26 * mass + t)
    x = 3.448 + 986.4 / t + 0.01009 * mass
    expected = (1e-4 * k * exp(x * rho ** (2.447 - 0.224 * x))
                + 0.1 * (6.4366e-3 * log10(0.6503) + 6.7255e-3))
    assert state.viscosity_model == "elsharkawy_2006"
    assert state.viscosity_cp == pytest.approx(expected, rel=1e-12)


def test_viscosity_stays_inside_its_measurements():
    data = json.loads((Path(__file__).resolve().parents[1] / "specs/cases/pvt-sour-gas.json")
                      .read_text())["viscosity"]["davani"]["rows"]
    errors = []
    for co2, n2, temperature, pressure, measured in data:
        if pressure > 7026 or temperature > 300:
            continue
        gravity = (co2 * 44.0098 + n2 * 28.01348 + (1 - co2 - n2) * 16.043) / 28.9647
        state = sour_gas(gas_specific_gravity=gravity, co2_mole_fraction=co2,
                         h2s_mole_fraction=0, n2_mole_fraction=n2, pressure_psia=pressure,
                         temperature_f=temperature)
        errors.append(abs(state.viscosity_cp / measured - 1))
    assert len(errors) == 72
    assert sum(errors) / len(errors) == pytest.approx(0.034, abs=0.001)
    assert max(errors) < 0.094


@pytest.mark.parametrize("changes, reason", [
    (dict(h2s_mole_fraction=0.01), "H2S"),
    (dict(co2_mole_fraction=0, n2_mole_fraction=0), "gas_from_gravity"),
    (dict(co2_mole_fraction=0.08, n2_mole_fraction=0.05), "together"),
    (dict(gas_specific_gravity=0.9), "molar mass"),
    (dict(temperature_f=80), "temperature"),
])
def test_no_viscosity_outside_the_measurements(changes, reason):
    base = dict(gas_specific_gravity=0.65, co2_mole_fraction=0.05, h2s_mole_fraction=0,
                n2_mole_fraction=0.02, pressure_psia=3000, temperature_f=200)
    state = sour_gas(**{**base, **changes})
    assert state.viscosity_cp is None and state.viscosity_model is None
    assert reason in state.viscosity_unavailable_reason


def test_stable_and_round_trips():
    assert fluids.sour_gas.__stability__ == fluids.SourGasState.__stability__ == "stable"
    state = sour_gas(**SAMPLE)
    assert loads(dumps(state)) == state


def test_a_sour_gas_viscosity_beyond_the_measurements_says_so():
    """The measured gases were methane with N2 or CO2 at 5000 to 7000 psia."""
    def state(n2, gravity, pressure):
        return fluids.sour_gas(gas_specific_gravity=gravity, co2_mole_fraction=0.0,
                               h2s_mole_fraction=0.0, n2_mole_fraction=n2,
                               pressure_psia=pressure, temperature_f=200.0)

    assert state(0.05, 0.575, 6000.0).viscosity_outside_checked_data == ()
    assert state(0.05, 0.575, 2000.0).viscosity_outside_checked_data == ("pressure_psia",)
    richer = state(0.05, 0.70, 6000.0)
    assert richer.viscosity_cp is not None
    assert richer.viscosity_outside_checked_data == ("hydrocarbon_specific_gravity",)


def test_a_record_saved_by_0_9_0_loads_and_says_viscosity_was_not_recorded():
    # Written by the installed 0.9.0 release, not by this package.
    saved = (Path(__file__).parent / "fixtures/sour-gas-state-saved-by-0.9.0.json").read_text()
    data = json.loads(saved)["data"]

    state = loads(saved)

    assert state.viscosity_cp is None and state.viscosity_model is None
    assert state.viscosity_unavailable_reason == "viscosity was not recorded in this record"
    assert state.viscosity_outside_checked_data == ()
    assert state.z_factor == data["z_factor"]
    assert fluids.SourGasState(**data) == state  # the keywords of 0.9.0
    assert loads(dumps(state)) == state


@pytest.mark.parametrize("release, dropped", [("0.9.0", "z_factor"), ("0.10.0", "viscosity_cp")])
def test_a_saved_record_is_still_refused_when_a_field_is_missing(release, dropped):
    envelope = json.loads((Path(__file__).parent / "fixtures/sour-gas-state-saved-by-0.9.0.json").read_text())
    envelope["wellkit"] = release
    if release == "0.10.0":
        envelope["data"] |= {"viscosity_cp": None, "viscosity_model": None,
                             "viscosity_unavailable_reason": None, "viscosity_outside_checked_data": []}
    del envelope["data"][dropped]
    with pytest.raises(WellkitError, match=dropped):
        loads(json.dumps(envelope))


@pytest.mark.parametrize("dropped", ["viscosity_cp", "viscosity_model", "viscosity_unavailable_reason",
                                     "viscosity_outside_checked_data"])
def test_a_new_record_with_part_of_the_viscosity_fields_is_refused(dropped):
    saved = (Path(__file__).parent / "fixtures/sour-gas-state-saved-by-0.9.0.json").read_text()
    envelope = json.loads(dumps(loads(saved)))
    del envelope["data"][dropped]
    with pytest.raises(WellkitError, match=dropped) as refused:
        loads(json.dumps(envelope))
    assert refused.value.code == "invalid_envelope"
