"""Errors of the heavy-oil correlations against published laboratory measurements.

Every number comes from the installed public API, so a sample outside the data of a
correlation is refused and counted, not extrapolated. Independent samples and the
samples the correlations were fitted on are kept apart.
Run: python evaluation/evaluate_heavy_oil.py
"""
import json
import statistics
import warnings
from pathlib import Path

from wellkit import ExperimentalWarning, WellkitError, fluids

warnings.simplefilter("ignore", ExperimentalWarning)

DATA = json.loads((Path(__file__).resolve().parents[1] / "specs/cases/pvt-heavy-oil.json")
                  .read_text(encoding="utf-8"))
EXTRA_HEAVY, HEAVY = "de_ghetto_1995_extra_heavy", "de_ghetto_1995_heavy"
SCF_STB = 5.614583  # scf/STB in 1 m3/m3
LBM_FT3 = 62.42796  # lbm/ft3 in 1 g/cm3


def summary(errors):
    """Count, mean, mean absolute, sample standard deviation, lowest and highest, in percent."""
    errors = [100 * error for error in errors]
    if not errors:
        return dict(n=0)
    return dict(n=len(errors), mean=statistics.mean(errors),
                mean_absolute=statistics.mean(map(abs, errors)),
                standard_deviation=statistics.stdev(errors) if len(errors) > 1 else None,
                lowest=min(errors), highest=max(errors))


def error(value, measured):
    return value / measured - 1


def chosen_set(api):
    return EXTRA_HEAVY if api <= 10 else HEAVY


def state(api, temperature, gravity, gor, pressure=None, **options):
    """The state at a pressure, or at the correlated bubble point when none is given."""
    fluid = fluids.BlackOil(temperature_f=temperature, stock_tank_api=api,
                            gas_specific_gravity=gravity, solution_gor_at_bubblepoint_scf_stb=gor)
    first = fluids.heavy_oil(fluid, pressure_psia=pressure or 1000,
                             correlation_set=chosen_set(api), **options)
    if pressure:
        return first
    return fluids.heavy_oil(fluid, pressure_psia=first.bubblepoint_pressure_psia,
                            correlation_set=chosen_set(api), **options)


def solution_gor_error(api, temperature, pb, gor, gravity):
    """Error of Rs at the measured bubble point.

    Rs below Pb does not depend on the Rsb given. A larger Rsb puts the correlated Pb
    above the measured one, so that Rs is read there. None when no Rsb inside the data does.
    """
    for factor in (1, 1.25, 1.5, 2, 2.5, 3, 4):
        try:
            result = state(api, temperature, gravity, gor * factor, pb)
        except WellkitError:
            continue
        if result.phase == "saturated_oil_with_free_gas" and result.solution_gor_scf_stb:
            return error(result.solution_gor_scf_stb, gor)
    return None


def bubblepoint_errors(rows, *, density):
    """Errors at the bubble point; ``rows`` as api, T, Pb, Rs, gravity, Bo or None, density."""
    errors = dict(bubblepoint_pressure=[], solution_gor=[], volume_factor=[], density=[])
    refused = 0
    for api, temperature, pb, gor, gravity, bo, rho in rows:
        try:
            result = state(api, temperature, gravity, gor)
        except WellkitError:
            refused += 1
            continue
        errors["bubblepoint_pressure"].append(error(result.bubblepoint_pressure_psia, pb))
        gor_error = solution_gor_error(api, temperature, pb, gor, gravity)
        if gor_error is not None:
            errors["solution_gor"].append(gor_error)
        if bo is not None:
            errors["volume_factor"].append(error(result.formation_volume_factor_rb_stb, bo))
        if density:
            errors["density"].append(error(result.density_lbm_ft3 / LBM_FT3, rho))
    return dict({name: summary(values) for name, values in errors.items() if values},
                refused=refused)


def mexico(low, high):
    rows = [(api, t, pb, gor, g, None if calculated else bo, rho)
            for _, api, t, pb, gor, g, bo, calculated, rho in DATA["mexico"]["rows"]
            if low <= api < high]
    return bubblepoint_errors(rows, density=True)


def independent_dead(correlation):
    rows = {}
    for oil, api, celsius, measured in DATA["bitumen"]["dead"]:
        try:
            value = fluids.oil_dead_viscosity(
                stock_tank_api=api, temperature_f=celsius * 1.8 + 32, correlation=correlation)
        except WellkitError:
            continue
        rows.setdefault(oil, []).append((celsius, error(value, measured)))
    return rows


def saturated(gor_m3_m3, dead):
    """Viscosity with this much dissolved gas and a measured dead oil.

    Bergman-Sutton uses nothing else, so the gravity, temperature and gas gravity
    given here only place the call inside the window and do not change the value.
    """
    return state(8, 200, 0.8, gor_m3_m3 * SCF_STB, 1000,
                 dead_oil_viscosity_cp=dead).bubblepoint_viscosity_cp


def independent_live():
    report = DATA["mexico_sample_3"]
    rows = {"Mexico, sample 3": [
        error(saturated(gor, report["dead_oil_viscosity_cp"]), measured)
        for gor, measured in report["saturated"]]}
    for oil, _, dead, gor, measured in DATA["bitumen"]["live"]:
        rows.setdefault(oil, []).append(error(saturated(gor, dead), measured))
    return rows


def independent_default():
    """Viscosity at the bubble point when no dead viscosity is given, by sample."""
    result = {}
    for sample, api, _, gor, measured, temperature in DATA["mexico_at_bubblepoint"]["rows"]:
        try:
            # The gas gravity is not printed there and does not enter this value.
            value = state(api, temperature, 0.9, gor).bubblepoint_viscosity_cp
        except WellkitError:
            continue
        result[sample] = [error(value, measured)]
    return result


def fitting_data(low, high):
    """The samples of the fit, low < api <= high."""
    rows = [row for row in DATA["agip"]["rows"] if low < row[1] <= high]
    result = bubblepoint_errors(
        [(api, t, pb, gor, g, bo, None) for _, api, t, _, gor, pb, g, bo, *_ in rows if g],
        density=False)
    dead, bubble, default, live, none = [], [], [], [], 0
    for _, api, t, p, gor, _, g, _, dead_cp, bubble_cp, live_cp in rows:
        dead.append(error(fluids.oil_dead_viscosity(
            stock_tank_api=api, temperature_f=t, correlation=chosen_set(api)), dead_cp))
        if not g:
            continue
        try:
            value = state(api, t, g, gor, p, dead_oil_viscosity_cp=dead_cp)
        except WellkitError:
            continue
        bubble.append(error(value.bubblepoint_viscosity_cp, bubble_cp))
        default.append(error(state(api, t, g, gor).bubblepoint_viscosity_cp, bubble_cp))
        if value.viscosity_cp is None:
            none += 1
        else:
            live.append(error(value.viscosity_cp, live_cp))
    return result | dict(dead_viscosity=summary(dead), bubblepoint_viscosity=summary(bubble),
                         bubblepoint_viscosity_all_correlated=summary(default),
                         reservoir_viscosity=summary(live), reservoir_viscosity_none=none)


def hot_dead(correlation, low, high):
    """Dead oil above 176 degF, low <= api < high."""
    return summary([error(fluids.oil_dead_viscosity(
        stock_tank_api=api, temperature_f=t, correlation=correlation), measured)
        for _, api, t, measured, *_ in DATA["agip_hot"]["rows"] if low <= api < high])


def show(title, result):
    print(title)
    for name, value in result.items():
        if isinstance(value, dict):
            value = "  ".join(f"{key} {number if key == 'n' else format(number, '+.1f')}"
                              for key, number in value.items() if number is not None)
        elif isinstance(value, list):
            value = "  ".join(f"{100 * item:+.0f}" for item in value)
        print(f"  {name}: {value}")


def main():
    print("Percent, calculated minus measured over measured\n\nINDEPENDENT OF THE FIT")
    show("Mexican PVT reports, up to 10 degAPI", mexico(0, 10.001))
    show("Mexican PVT reports, above 10 to under 16.5 degAPI", mexico(10.001, 16.5))
    show("Mexican PVT reports, 16.5 to 22.3 degAPI", mexico(16.5, 22.3))
    for correlation in (EXTRA_HEAVY, HEAVY, "ng_egbogah_1983"):
        rows = independent_dead(correlation)
        show(f"Dead viscosity, {correlation}: degC and error of each point",
             {oil: ", ".join(f"{celsius}: {100 * value:+.0f}" for celsius, value in points)
              for oil, points in rows.items()})
    show("Viscosity at the bubble point, all correlated, each oil", independent_default())
    show("Viscosity with dissolved gas and a measured dead oil, each point", independent_live())
    for low, high in ((16.5, 22.3), (22.3, 45), (16.5, 45)):
        show(f"Dead viscosity at 176 to 295 degF, {low} to {high} degAPI",
             {"beggs_robinson_1975": hot_dead("beggs_robinson_1975", low, high)})
    print("\nTHE DATA OF THE FIT, NOT INDEPENDENT")
    show("6 to 10 degAPI", fitting_data(0, 10))
    show("above 10 to 16.5 degAPI", fitting_data(10, 16.5))
    show("above 10 to 22.3 degAPI", fitting_data(10, 22.3))


if __name__ == "__main__":
    main()
