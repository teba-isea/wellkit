"""Acceptance of ``fluids.oil_dead_viscosity`` and of a dead-oil viscosity given to ``fluids.oil``.

Every number goes through ``wellkit.call`` of the installed package and is compared with a printed
example or with laboratory measurements.
Run: python evaluation/evaluate_dead_oil.py
"""
import json
import statistics
from pathlib import Path

from wellkit import call, fluids, from_dict, to_dict

DATA = json.loads((Path(__file__).resolve().parents[1] / "specs/cases/pvt-dead-oil-viscosity.json")
                  .read_text(encoding="utf-8"))
CODE = "viscous_oil_may_read_low"


def answer(operation, **request):
    reply = json.loads(json.dumps(call(operation, request), allow_nan=False))
    return from_dict(reply["result"]) if reply["ok"] else None


def dead(api, temperature):
    return answer("fluids.oil_dead_viscosity", stock_tank_api=api, temperature_f=temperature,
                  correlation="beggs_robinson_1975")


def with_gas(viscosity, gor, *, pressure=1000, api=30, temperature=200):
    """State of an oil with this measured dead viscosity and gas in solution.

    Beggs and Robinson use nothing else for the viscosity with gas. The gravities and the
    temperature only place the call inside the window of ``oil``.
    """
    fluid = fluids.BlackOil(temperature_f=temperature, stock_tank_api=api,
                            gas_specific_gravity=0.75 if gor < 500 else 0.95,
                            solution_gor_at_bubblepoint_scf_stb=gor)
    return answer("fluids.oil", fluid=to_dict(fluid), pressure_psia=pressure,
                  dead_oil_viscosity_cp=viscosity)


def summary(errors):
    """Count, mean, mean absolute, sample standard deviation, lowest and highest, in percent."""
    errors = [100 * error for error in errors]
    return dict(n=len(errors), mean=statistics.mean(errors),
                mean_absolute=statistics.mean(map(abs, errors)),
                standard_deviation=statistics.stdev(errors), lowest=min(errors),
                highest=max(errors))


def dead_errors():
    """Rows of API gravity, temperature and error of the dead-oil viscosity."""
    return [(api, t, dead(api, t) / measured - 1)
            for _, api, t, measured, *_ in DATA["samples"]["rows"]]


def live_errors():
    """Rows of measured dead viscosity, error at the bubblepoint and codes, and what is refused."""
    rows, refused = [], []
    for sample, _, _, viscosity, gor, measured in DATA["samples"]["rows"]:
        state = with_gas(viscosity, gor)
        if state is None or state.bubblepoint_viscosity_cp is None:
            refused.append(sample)
        else:
            rows.append((viscosity, state.bubblepoint_viscosity_cp / measured - 1,
                         state.diagnostics))
    return rows, refused


def marked_from_correlation(name):
    """Errors at the bubblepoint of the samples marked when the dead oil is not the measured one.

    ``beggs_robinson_1975`` is passed to ``oil``; ``ng_egbogah_1983`` is what ``oil`` uses itself.
    """
    errors = []
    for _, api, t, _, gor, measured in DATA["samples"]["rows"]:
        if name == "beggs_robinson_1975":
            viscosity = dead(api, t)
        else:
            # Gas does not enter the dead oil; 300 scf/STB only keeps the call inside the window.
            own = with_gas(None, 300, api=api, temperature=t)
            viscosity = own and own.dead_oil_viscosity_cp
        state = None if viscosity is None else with_gas(viscosity, gor)
        if state is not None and CODE in state.diagnostics:
            errors.append(state.bubblepoint_viscosity_cp / measured - 1)
    return errors


def worked_example():
    case = DATA["worked_example"]
    api, t = case["stock_tank_api"], case["temperature_f"]
    computed = dead(api, t)
    state = with_gas(case["dead_oil_viscosity_cp"], case["solution_gor_scf_stb"], api=api,
                     temperature=t)
    return (computed, case["dead_oil_viscosity_cp"]), (
        state.bubblepoint_viscosity_cp, case["bubblepoint_viscosity_cp"])


def main():
    for name, (computed, printed) in zip(("dead oil", "oil at bubblepoint"), worked_example()):
        # Half of the last digit printed.
        assert abs(computed - printed) <= 0.005, (name, computed, printed)
        print(f"{name}: {computed:.4f} cP, printed {printed}")

    def show(name, errors):
        print(f"  {name}: " + "  ".join(f"{key} {value:.0f}" if key == "n" else f"{key} {value:+.1f}"
                                        for key, value in summary(errors).items()))

    print("Dead oil, percent, calculated minus measured over measured")
    rows = dead_errors()
    show("all", [error for *_, error in rows])
    for low, high in ((16.5, 22.3), (22.3, 31.1), (31.1, 45)):
        show(f"{low} to {high} degAPI", [error for api, _, error in rows
                                         if low < api <= high or api == low == 16.5])
    for low, high in ((70, 131), (131, 176), (176, 295)):
        show(f"{low} to {high} degF", [error for _, t, error in rows if low < t <= high])

    print("Oil at bubblepoint from the measured dead oil and gas in solution")
    rows, refused = live_errors()
    print(f"  no viscosity at these, outside a data range or the window of oil: samples {refused}")
    for low, high in ((0, 2), (2, 5), (5, 10), (10, 20), (20, 50), (50, 200)):
        show(f"dead oil {low} to {high} cP", [error for viscosity, error, _ in rows
                                              if low < viscosity <= high])
    marked = [error for _, error, codes in rows if CODE in codes]
    assert all((viscosity > 20) == (CODE in codes) for viscosity, _, codes in rows)
    assert len(marked) == 24 and max(marked) < 0
    show(CODE, marked)
    for name in ("ng_egbogah_1983", "beggs_robinson_1975"):
        show(f"{CODE}, dead oil from {name}", marked_from_correlation(name))
    show("not marked", [error for _, error, codes in rows if CODE not in codes])


if __name__ == "__main__":
    main()
