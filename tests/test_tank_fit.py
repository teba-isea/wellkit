"""reservoir.fit against closed forms and 70-digit oracles, for every signal and free parameter."""
import json
import math
from dataclasses import FrozenInstanceError, asdict
from decimal import Decimal as D, localcontext
from pathlib import Path

import pytest

from wellkit import WellkitError, reservoir
from wellkit.reservoir import CumulativeObservation, PressureObservation, RateObservation

CASES = Path(__file__).resolve().parents[1] / "specs/cases"
HEAD = 1e7
OWN = object()  # the bounds of the fixture; None is a value to refuse


def load(name):
    return json.loads((CASES / f"pvt-physical-typecurve-{name}.json").read_text())


def disk(geometry, **changes):
    fields = {k: v for k, v in geometry.items() if k != "context" and not k.endswith("_unit")}
    return reservoir.VerticalDisk(**fields | changes)


def productivity(well):
    return reservoir.productivity(well).productivity_m3_per_pa_s


class Signal:
    """One published fixture: its rows, its well, its bounds and how to call the fit."""

    def __init__(self, name, kind, rows, well, truth, bounds, data):
        self.name, self.kind, self.rows, self.well = name, kind, [kind(*r) for r in rows], well
        self.j, self.s = truth
        self.productivity, self.storage = bounds
        self.window = {k: data[k] for k in ("initial_pressure_pa", "bottomhole_pressure_pa",
                                            "fit_start_s", "fit_stop_s")}

    def fit(self, rows=None, *, productivity=OWN, storage=OWN, **options):
        storage = self.storage if storage is OWN else storage
        joint = self.productivity is not None or productivity is not OWN
        productivity = self.productivity if productivity is OWN else productivity
        parameters = (reservoir.FitStorage(storage_bounds_m3_per_pa=storage) if not joint
                      else reservoir.FitProductivityAndStorage(
                          productivity_bounds_m3_per_pa_s=productivity, storage_bounds_m3_per_pa=storage))
        return reservoir.fit(self.rows if rows is None else rows, parameters=parameters,
                             **{"well": self.well} | self.window | options)

    def value(self, t, j=None, s=None):
        j, s = self.j if j is None else j, self.s if s is None else s
        return {RateObservation: lambda x: j*HEAD*math.exp(-x),
                PressureObservation: lambda x: HEAD+HEAD*math.exp(-x),
                CumulativeObservation: lambda x: -s*HEAD*math.expm1(-x)}[self.kind](j*t/s)

    def exact(self, times, j=None, s=None):
        return [self.kind(t, self.value(t, j, s)) for t in times]


def signals():
    one, both, other = load("fit"), load("joint-fit"), load("observables")
    truth = (both["true_productivity_m3_per_pa_s"], both["true_storage_m3_per_pa"])
    joint = (both["productivity_bounds"], both["storage_bounds"])
    return {
        "rate S": Signal("rate S", RateObservation, one["observations"], disk(one["geometry"]),
                         (one["expected_productivity"], one["true_storage_m3_per_pa"]),
                         (None, one["bounds_m3_per_pa"]), one),
        "rate JS": Signal("rate JS", RateObservation, both["observations"], disk(both["geometry"]),
                          truth, joint, both),
        "pressure S": Signal("pressure S", PressureObservation, other["pressure_observations"],
                             disk(other["pressure_geometry"]), truth,
                             (None, other["storage_bounds"]), other),
        "cumulative JS": Signal("cumulative JS", CumulativeObservation,
                                other["cumulative_observations"], disk(other["geometry"]), truth,
                                joint, other),
        "cumulative S": Signal("cumulative S", CumulativeObservation,
                               other["cumulative_observations"], disk(other["pressure_geometry"]),
                               truth, (None, other["storage_bounds"]), other),
    }


SIGNALS = signals()
JOINT = [name for name in SIGNALS if name.endswith("JS")]
EVERY = pytest.mark.parametrize("signal", SIGNALS.values(), ids=SIGNALS)


def forecast(fit, times):
    return reservoir.forecast(fit.well, times, initial_pressure_pa=2e7, bottomhole_pressure_pa=1e7,
                              storage_m3_per_pa=fit.storage_m3_per_pa).states


def state(row):
    return row.time_s, row.average_pressure_pa, row.rate_m3_per_s, row.cumulative_m3


def close(actual, expected, relative):
    assert actual/expected == pytest.approx(1, abs=relative)


@EVERY
def test_recovers_exact_data_and_its_forecast(signal):
    before = asdict(signal.well), list(signal.rows)
    fit = signal.fit(iter(signal.rows))
    precision = 1e-10 if signal.name == "rate S" else 2e-9
    close(fit.storage_m3_per_pa, signal.s, precision)
    close(fit.productivity_m3_per_pa_s, signal.j, precision)
    count = 4 if signal.name == "rate S" else 6
    assert (fit.status, fit.active_bounds, fit.informative) == ("interior", (), True)
    assert (fit.excluded_count, fit.observations) == (4, tuple(signal.rows[:count]))
    assert fit.sse < {"rate S": 1e-25, "rate JS": 1e-23}.get(signal.name, 1e-3)
    assert fit == signal.fit(signal.rows[::-1])
    assert before == (asdict(signal.well), signal.rows)
    rows = forecast(fit, [0, *(row.time_s for row in fit.observations)])
    for i, row in enumerate(rows):
        close(row.rate_m3_per_s, signal.j*HEAD/2**i, 2e-9)
        assert row.average_pressure_pa == pytest.approx(HEAD+HEAD/2**i, abs=.01)
        assert row.cumulative_m3 == pytest.approx(signal.s*HEAD*(1-1/2**i), abs=1e-7)
        assert row.cumulative_m3 == pytest.approx(
            fit.storage_m3_per_pa*(2e7-row.average_pressure_pa), abs=1e-12)
    assert [state(row) for row in rows[1:]] == [state(row) for row in fit.modeled_states]
    with pytest.raises(FrozenInstanceError):
        fit.storage_m3_per_pa = 0


def test_two_exact_samples_give_the_same_parameters():
    signal = SIGNALS["rate JS"]
    a, b = signal.rows[:2]
    decay = math.log(a.rate_m3_per_s/b.rate_m3_per_s)/(b.time_s-a.time_s)
    j = a.rate_m3_per_s*math.exp(decay*a.time_s)/HEAD
    fit = signal.fit()
    close(fit.productivity_m3_per_pa_s, j, 2e-9)
    close(fit.storage_m3_per_pa, j/decay, 2e-9)

    signal = SIGNALS["cumulative JS"]
    a, b = signal.rows[:2]
    kept = b.cumulative_m3/a.cumulative_m3-1
    storage = a.cumulative_m3/(HEAD*(1-kept))
    fit = signal.fit()
    close(fit.storage_m3_per_pa, storage, 2e-9)
    close(fit.productivity_m3_per_pa_s, -storage*math.log(kept)/a.time_s, 2e-9)

    signal = SIGNALS["pressure S"]
    first = signal.rows[0]
    inverse = -signal.j*first.time_s/math.log((first.average_pressure_pa-HEAD)/HEAD)
    close(signal.fit().storage_m3_per_pa, inverse, 2e-9)


@pytest.mark.parametrize("name", JOINT)
def test_a_free_productivity_changes_only_the_permeability(name):
    signal = SIGNALS[name]
    fit = signal.fit()
    close(fit.well.permeability_m2, 2e-13, 2e-9)
    assert asdict(fit.well) == asdict(signal.well) | {"permeability_m2": fit.well.permeability_m2}
    one = reservoir.fit(
        SIGNALS["rate JS"].rows, well=fit.well, **signal.window,
        parameters=reservoir.FitStorage(storage_bounds_m3_per_pa=signal.storage))
    close(one.storage_m3_per_pa, signal.s, 2e-9)


def test_pressure_cannot_tell_a_common_scale_of_productivity_and_storage():
    signal = SIGNALS["pressure S"]
    fit = signal.fit()
    assert fit.well is signal.well and fit.fitted_parameters == ("S",)
    other = signal.fit(well=disk(load("observables")["pressure_geometry"], permeability_m2=4e-13),
                       storage=(signal.s, signal.s*8))
    close(other.storage_m3_per_pa, 2*fit.storage_m3_per_pa, 2e-9)
    for a, b in zip(fit.modeled_states, other.modeled_states):
        assert a.average_pressure_pa == pytest.approx(b.average_pressure_pa, abs=1e-7)
        close(b.cumulative_m3, 2*a.cumulative_m3, 2e-9)
    with pytest.raises(WellkitError) as error:
        signal.fit(productivity=load("observables")["productivity_bounds"])
    assert error.value.code == "unsupported_fit"


def test_the_geometry_of_a_horizontal_well_stays_fixed():
    well = reservoir.HorizontalWell(
        permeability_x_m2=1e-13, permeability_y_m2=1e-13, permeability_z_m2=1e-13, viscosity_pa_s=.001,
        box_x_m=100, box_y_m=1000, thickness_m=10, well_length_m=1000, well_radius_m=.01,
        well_x_m=50, well_y_m=500, well_z_m=5)
    j, storage = productivity(well), 1e-5
    signal = SIGNALS["rate S"]
    times = [storage/j*x for x in (.5, 1, 2, 3)]
    fit = signal.fit(signal.exact(times, j, storage), well=well, storage=(2.5e-6, 4e-5),
                     fit_start_s=0, fit_stop_s=max(times)+1)
    close(fit.storage_m3_per_pa, storage, 1e-10)
    assert fit.well is well


def bisect(derivative, low, high):
    """The sign change of a rising derivative, by 70-digit bisection."""
    assert derivative(low) < 0 < derivative(high)
    for _ in range(130):
        middle = (low+high)/2
        low, high = (middle, high) if derivative(middle) < 0 else (low, middle)
    return (low+high)/2


def noisy(name):
    signal = SIGNALS[name]
    one, both, other = load("fit"), load("joint-fit"), load("observables")
    field = {RateObservation: "rate_m3_per_s", PressureObservation: "average_pressure_pa",
             CumulativeObservation: "cumulative_m3"}[signal.kind]
    if name == "rate S":
        return [RateObservation(*row) for row in one["noisy_observations"]], field
    if name == "rate JS":
        return [RateObservation(row.time_s, row.rate_m3_per_s*factor)
                for row, factor in zip(signal.rows, both["noise_multipliers"])], field
    noise = other["pressure_noise_pa" if name == "pressure S" else "cumulative_noise_m3"]
    return [signal.kind(row.time_s, getattr(row, field)+n) for row, n in zip(signal.rows, noise)], field


@EVERY
def test_noisy_data_match_an_independent_stationary_point(signal):
    rows, field = noisy(signal.name)
    fit = signal.fit(rows)
    with localcontext() as context:
        context.prec = 70
        head = D("1e7")
        fixed = D.from_float(productivity(signal.well))
        t = [D.from_float(row.time_s) for row in rows]
        y = [D.from_float(getattr(row, field)) for row in rows]

        def solve(decay):
            """J, S, the residuals and their slopes in S, or in the decay with J free."""
            e = [(-decay*v).exp() for v in t]
            if signal.kind is PressureObservation:
                j, s = fixed, fixed/decay
                model, slope = [head+head*v for v in e], [head*v*decay*w for v, w in zip(e, t)]
            elif signal.kind is RateObservation:
                j = fixed if signal.productivity is None else (
                    sum(a*b for a, b in zip(y, e))/sum(b*b for b in e)/head)
                s, model = j/decay, [j*head*v for v in e]
                slope = [q*decay*w for q, w in zip(model, t)]
            else:
                g = [1-v for v in e]
                s = fixed/decay if signal.productivity is None else (
                    sum(a*b for a, b in zip(y, g))/sum(b*b for b in g)/head)
                j, model = s*decay, [s*head*v for v in g]
                slope = ([-s*head*v*decay*w for v, w in zip(e, t)] if signal.productivity else
                         [s*head*(1-(1+decay*w)*v) for v, w in zip(e, t)])
            return j, s, [a-b for a, b in zip(model, y)], slope

        def rising(decay):
            _, _, residual, slope = solve(decay)
            return -sum(a*b for a, b in zip(residual, slope))

        true = D.from_float(signal.j)/D.from_float(signal.s)
        j, s, residual, _ = solve(bisect(rising, true*D(".8"), true*D("1.2")))
        sse = sum(v*v for v in residual)
    close(fit.storage_m3_per_pa, float(s), 2e-8 if signal.name == "rate S" else 5e-8)
    close(fit.productivity_m3_per_pa_s, float(j), 5e-8)
    close(fit.sse, float(sse), 2e-12 if signal.kind is RateObservation else 2e-11)
    sse_error, rmse_error = {RateObservation: (1e-22, 1e-18), PressureObservation: (1e-6, 1e-10),
                             CumulativeObservation: (1e-16, 1e-10)}[signal.kind]
    assert fit.sse == pytest.approx(sum(r*r for r in fit.residuals), rel=1e-9, abs=0)
    assert fit.sse == pytest.approx(sum(r*r for r in fit.residuals), rel=0, abs=sse_error)
    assert fit.rmse == pytest.approx(math.sqrt(fit.sse/len(rows)), rel=1e-12, abs=0)
    assert fit.rmse == pytest.approx(math.sqrt(fit.sse/len(rows)), rel=0, abs=rmse_error)
    assert (fit.status, fit.informative) == ("interior", True)


@EVERY
def test_the_forecast_of_a_noisy_fit_keeps_the_volume_balance(signal):
    fit = signal.fit(noisy(signal.name)[0])
    decay = fit.productivity_m3_per_pa_s/fit.storage_m3_per_pa
    for row in forecast(fit, [0, 100, 1000, 10000]):
        assert row.cumulative_m3 == pytest.approx(
            -fit.storage_m3_per_pa*HEAD*math.expm1(-decay*row.time_s), rel=0, abs=1e-12)
        assert row.cumulative_m3 == pytest.approx(
            fit.storage_m3_per_pa*(2e7-row.average_pressure_pa), rel=0, abs=1e-12)
        assert row.rate_m3_per_s == pytest.approx(
            fit.productivity_m3_per_pa_s*HEAD*math.exp(-decay*row.time_s), rel=0, abs=1e-17)


@pytest.mark.parametrize("name", JOINT)
def test_no_point_of_a_direct_enumeration_beats_the_fit(name):
    signal = SIGNALS[name]
    rows, field = noisy(name)
    fit = signal.fit(rows)
    steps = [math.exp(math.log(.5)+i*math.log(4)/20) for i in range(21)]
    for a in steps:
        for b in steps:
            cost = sum((signal.value(row.time_s, signal.j*a, signal.s*b)-getattr(row, field))**2
                       for row in rows)
            assert cost+{"rate JS": 1e-20, "cumulative JS": 1e-12}[name] >= fit.sse
            assert cost*(1+1e-9) >= fit.sse


@EVERY
def test_every_active_bound_is_named(signal):
    for free, name, low, high in (("productivity", "J_lower", 1.2, 2), ("productivity", "J_upper", .5, .8),
                                  ("storage", "S_lower", 1.3, 2), ("storage", "S_upper", .5, .8)):
        if free == "productivity" and signal.productivity is None:
            continue
        true = signal.j if free == "productivity" else signal.s
        bounds = (low*true, high*true)
        fit = signal.fit(**{free: bounds})
        assert (fit.active_bounds, fit.status) == ((name,), "active_bounds")
        assert fit.sse > 0
        if free == "storage":
            assert bounds[0] <= fit.storage_m3_per_pa <= bounds[1]
        else:  # J is computed again from the permeability of the returned well
            assert bounds[0]*(1-1e-14) <= fit.productivity_m3_per_pa_s <= bounds[1]*(1+1e-14)


def test_rates_beyond_every_bound_rest_on_a_corner():
    signal = SIGNALS["rate JS"]
    for rate, expected in (1., ("J_upper", "S_upper")), (0., ("J_lower", "S_lower")):
        fit = signal.fit([RateObservation(t, rate) for t in (1, 2, 3, 4)], fit_start_s=0, fit_stop_s=5)
        assert fit.active_bounds == expected
        assert len(fit.observations) == 4  # zero is a measurement


@EVERY
def test_data_without_information_are_labelled(signal):
    narrow = dict(storage=(signal.s*.9, signal.s*1.1))
    if signal.productivity is not None:
        narrow["productivity"] = (signal.j*.9, signal.j*1.1)
    windows = {"early": (1e-10, 2e-10, 3e-10, 4e-10), "late": (30000, 31000, 32000, 33000)}
    if signal.productivity is not None:
        windows["instant"] = (1000, 1000.00001, 1000.00002, 1000.00003)
    if signal.name == "cumulative S":
        del windows["late"]  # the final volume alone gives S
    for times in windows.values():
        fit = signal.fit(signal.exact(times), fit_start_s=0, fit_stop_s=times[-1]+1, **narrow)
        assert (fit.informative, fit.status) == (False, "weak_identification"), times


def test_constant_zero_and_late_rates_are_labelled():
    signal = SIGNALS["rate S"]
    fit = signal.fit([RateObservation(t, signal.j*HEAD) for t in (1e-20, 2e-20, 3e-20)],
                     fit_start_s=0, fit_stop_s=1)
    assert (fit.informative, fit.status) == (False, "weak_identification")
    fit = signal.fit([RateObservation(t, 0) for t in (1, 2, 3)], initial_pressure_pa=1e7,
                     fit_start_s=0, fit_stop_s=4)
    assert (fit.sse, fit.status) == (0, "weak_identification")
    # Zero is selected as a measured rate, never silently discarded.
    rows = [RateObservation(signal.rows[0].time_s, 0), *signal.rows[1:4]]
    assert signal.fit(rows).observations[0].rate_m3_per_s == 0

    signal = SIGNALS["rate JS"]
    for times in (1e-10, 2e-10, 3e-10, 4e-10), (1000, 1000.00001, 1000.00002, 1000.00003):
        fit = signal.fit(signal.exact(times), fit_start_s=0, fit_stop_s=times[-1]+1)
        assert (fit.informative, fit.status) == (False, "weak_identification")
    times = (18000, 19000, 20000, 21000)
    fit = signal.fit(signal.exact(times), fit_start_s=0, fit_stop_s=22000,
                     productivity=(signal.j*.9, signal.j*1.1), storage=(signal.s*.9, signal.s*1.1))
    assert (fit.informative, fit.status) == (False, "weak_identification")


@pytest.mark.parametrize("name", ["pressure S", "cumulative S", "cumulative JS"])
def test_zero_pressures_and_volumes_are_measurements(name):
    signal = SIGNALS[name]
    fit = signal.fit([signal.kind(t, 0) for t in (1, 2, 3, 4)], fit_start_s=0, fit_stop_s=5)
    assert len(fit.observations) == 4


@EVERY
def test_sensitivities_match_finite_differences(signal):
    """Singular values of the normalized slopes in log J and log S, without the formulas."""
    fit = signal.fit()
    j, s = fit.productivity_m3_per_pa_s, fit.storage_m3_per_pa
    # The largest signal that the bounds allow; these data are below it.
    scale = {"rate S": j*HEAD, "rate JS": load("joint-fit")["productivity_bounds"][1]*HEAD,
             "pressure S": HEAD}.get(signal.name, signal.storage[1]*HEAD)
    step, columns = 1e-5, []
    for free in fit.fitted_parameters:
        up, down = ({"j": j*math.exp(sign*step*(free == "J")), "s": s*math.exp(sign*step*(free == "S"))}
                    for sign in (1, -1))
        columns.append([(signal.value(row.time_s, **up)-signal.value(row.time_s, **down))/(2*step*scale)
                        for row in fit.observations])
    n = len(fit.observations)
    aa = sum(v*v for v in columns[0])/n
    if len(columns) == 1:
        assert fit.relative_sensitivity_min == fit.relative_sensitivity_max
        close(fit.relative_sensitivity_min, math.sqrt(aa), 2e-8)
        return
    bb = sum(v*v for v in columns[1])/n
    ab = sum(v*w for v, w in zip(*columns))/n
    root = math.sqrt((aa-bb)**2+4*ab*ab)
    close(fit.relative_sensitivity_min, math.sqrt((aa+bb-root)/2), 2e-9 if signal.name == "rate JS" else 2e-8)
    close(fit.relative_sensitivity_max, math.sqrt((aa+bb+root)/2), 2e-8)
    assert fit.relative_sensitivity_min/fit.relative_sensitivity_max > 1e-4


@pytest.mark.parametrize("name", JOINT)
@pytest.mark.parametrize(("j", "s"), [(1e-100, 1e-90), (1e100, 1e105)])
def test_extreme_representable_parameters(name, j, s):
    signal = SIGNALS[name]
    times = [s/j*x for x in (.3, .7, 1.2, 2.)]
    fit = signal.fit(signal.exact(times, j, s), productivity=(j/2, j*2), storage=(s/2, s*2),
                     fit_start_s=0, fit_stop_s=times[-1]*1.1)
    close(fit.productivity_m3_per_pa_s, j, 5e-8)
    close(fit.storage_m3_per_pa, s, 5e-8)
    assert math.isfinite(fit.sse) and fit.informative


def refused(signal, code, rows=None, **options):
    with pytest.raises(WellkitError) as error:
        signal.fit(rows, **options)
    assert error.value.code == code, options


@EVERY
def test_selection_uses_a_half_open_window(signal):
    rows = signal.rows
    if signal.name == "rate S":
        assert signal.fit(fit_start_s=rows[0].time_s, fit_stop_s=rows[3].time_s).observations == tuple(rows[:3])
    else:
        assert signal.fit(fit_start_s=rows[0].time_s, fit_stop_s=rows[4].time_s).observations == tuple(rows[:4])


@EVERY
def test_requests_are_refused_by_code(signal):
    kind = signal.kind
    refused(signal, "unsupported_well", well=object())
    refused(signal, "invalid_pressure", bottomhole_pressure_pa=-1)
    refused(signal, "invalid_pressure", initial_pressure_pa=0)
    if signal.name != "rate S":
        refused(signal, "invalid_pressure", initial_pressure_pa=1e7)
    for window in (dict(fit_start_s=-1), dict(fit_start_s=400, fit_stop_s=400), dict(fit_stop_s=math.nan)):
        refused(signal, "invalid_window", **window)
    for free in ("storage", *(["productivity"] if signal.productivity is not None else [])):
        for bounds in (None, "", [], [1], (0, 1), (-1, 2), (1, 1), (2, 1), (True, 2), (1, math.inf), ("1", 2)):
            refused(signal, "invalid_bounds", **{free: bounds})
    for time in (0, -1, True, None, "1", math.inf):
        refused(signal, "invalid_time", [kind(time, 1, False)])
    for value in (-1, True, "1", math.nan, math.inf):
        refused(signal, "invalid_rate" if kind is RateObservation else "invalid_value", [kind(1, value, False)])
    refused(signal, "invalid_selection", [kind(1, 1, 1)])
    refused(signal, "invalid_observation", [None])
    other = PressureObservation if kind is not PressureObservation else RateObservation
    refused(signal, "invalid_observation", [*signal.rows, other(1, 1)])
    refused(signal, "duplicate_time", [*signal.rows, kind(signal.rows[0].time_s, None, False)])
    fewest = 3 if signal.productivity is None else 4
    for rows in ([], signal.rows[:fewest-1], [kind(1000, None)]):
        refused(signal, "insufficient_observations", rows)
    refused(signal, "history_limit", [kind(t, 0) for t in range(1, 1026)], fit_start_s=0, fit_stop_s=2000)


@EVERY
def test_numbers_outside_the_floating_point_range_are_refused(signal):
    huge = [signal.kind(t, 1e308) for t in (1000, 2000, 3000, 4000)]
    if signal.name == "rate S":
        refused(signal, "metric_range", huge)
        return
    refused(signal, "numerical_domain", huge)
    refused(signal, "numerical_domain", storage=(1e-300, 1e-299))
    if signal.kind is PressureObservation:
        refused(signal, "numerical_domain", initial_pressure_pa=1e7+.000001)
    if signal.productivity is not None:
        refused(signal, "numerical_domain", productivity=(1e-300, 1e300))
        refused(signal, "numerical_domain", productivity=(1e-200, 2e-200), storage=(1e200, 2e200))


def test_a_sum_of_squares_that_cannot_be_represented_is_refused():
    signal = SIGNALS["cumulative JS"]
    for volume in (1e200, 1e-200):
        storage = j = volume/1e7
        refused(signal, "metric_range", [CumulativeObservation(t, volume) for t in (.5, 1, 1.5, 2)],
                productivity=(j/2, j*2), storage=(storage/2, storage*2), fit_start_s=0, fit_stop_s=3)
    refused(SIGNALS["rate JS"], "metric_range",
            [RateObservation(t, 1e160) for t in (1e-160, 2e-160, 3e-160, 4e-160)],
            well=disk(load("joint-fit")["geometry"], permeability_m2=1e150),
            productivity=(1e150, 2e150), storage=(1, 2), fit_start_s=0, fit_stop_s=1e-159)
