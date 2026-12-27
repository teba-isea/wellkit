"""A closed-tank fit finds an optimum just inside a bound and still names one at the bound.

The observations are the closed forms of the tank at constant pressure, written here.
"""
from math import exp, expm1

import pytest

from wellkit import reservoir

INSIDE = (1e-2, 3e-3, 1e-3, 1e-5, 1e-6)  # distance to the bound, as a fraction of it
J, TAU, HEAD, BOTTOM = 1e-9, 700.0, 1e7, 1e7
S = J*TAU
TIMES = [150.0*i for i in range(1, 9)]
OBSERVED = {
    "rate": lambda t: reservoir.RateObservation(t, J*HEAD*exp(-t/TAU)),
    "pressure": lambda t: reservoir.PressureObservation(t, BOTTOM+HEAD*exp(-t/TAU)),
    "cumulative": lambda t: reservoir.CumulativeObservation(t, -S*HEAD*expm1(-t/TAU)),
}


def fit_tank(observed, *, storage, productivity=None, rows=None):
    parameters = (reservoir.FitStorage(storage_bounds_m3_per_pa=storage) if productivity is None else
                  reservoir.FitProductivityAndStorage(productivity_bounds_m3_per_pa_s=productivity,
                                                      storage_bounds_m3_per_pa=storage))
    return reservoir.fit(rows or [OBSERVED[observed](t) for t in TIMES], parameters=parameters,
                         well=reservoir.ConstantProductivity(productivity_m3_per_pa_s=J),
                         initial_pressure_pa=BOTTOM+HEAD, bottomhole_pressure_pa=BOTTOM,
                         fit_start_s=0, fit_stop_s=1e6)


def around(value, side, distance, span=100):
    """A pair of bounds a given ratio apart with one of them at a distance from value."""
    if side:
        return value*(1+distance)/span, value*(1+distance)
    return value/(1+distance), value/(1+distance)*span


@pytest.mark.parametrize("observed", OBSERVED)
@pytest.mark.parametrize("side", [0, 1])
@pytest.mark.parametrize("distance", INSIDE)
def test_tank_fit_recovers_storage_just_inside_a_bound(observed, side, distance):
    fit = fit_tank(observed, storage=around(S, side, distance))
    assert fit.storage_m3_per_pa == pytest.approx(S, rel=1e-9)
    assert (fit.status, fit.active_bounds) == ("interior", ())


@pytest.mark.parametrize("observed", OBSERVED)
@pytest.mark.parametrize("side", [0, 1])
@pytest.mark.parametrize("beyond", [0, 0.01, 0.5])
def test_tank_fit_reports_a_storage_bound_that_holds_it(observed, side, beyond):
    bounds = around(S, side, -beyond)
    fit = fit_tank(observed, storage=bounds)
    assert fit.storage_m3_per_pa == bounds[side]
    assert (fit.status, fit.active_bounds) == ("active_bounds", (("S_lower", "S_upper")[side],))


@pytest.mark.parametrize("observed", ["rate", "cumulative"])
@pytest.mark.parametrize("j_side", [0, 1])
@pytest.mark.parametrize("s_side", [0, 1])
@pytest.mark.parametrize("distance", [1e-2, 1e-3, 1e-5])
def test_tank_fit_recovers_both_parameters_just_inside_a_corner(observed, j_side, s_side, distance):
    fit = fit_tank(observed, productivity=around(J, j_side, distance),
                   storage=around(S, s_side, 2*distance))
    assert fit.productivity_m3_per_pa_s == pytest.approx(J, rel=1e-8)
    assert fit.storage_m3_per_pa == pytest.approx(S, rel=1e-8)
    assert (fit.status, fit.active_bounds) == ("interior", ())


@pytest.mark.parametrize("observed", ["rate", "cumulative"])
@pytest.mark.parametrize("j_side", [0, 1])
@pytest.mark.parametrize("s_side", [0, 1])
def test_tank_fit_names_both_bounds_of_a_corner(observed, j_side, s_side):
    fit = fit_tank(observed, productivity=around(J, j_side, 0), storage=around(S, s_side, 0))
    assert fit.status == "active_bounds"
    assert set(fit.active_bounds) == {("J_lower", "J_upper")[j_side], ("S_lower", "S_upper")[s_side]}
    assert fit.storage_m3_per_pa == pytest.approx(S, rel=1e-9)


@pytest.mark.parametrize("observed", ["rate", "cumulative"])
def test_tank_fit_is_not_stopped_by_corners_that_coincide(observed):
    """Equal J and S ratios put two corners, J_low/S_low and J_high/S_high, on one J/S."""
    for shift in (0.999, 0.9999, 1.0001, 1.001):
        for span in (7, 10, 30, 50):
            bounds = dict(productivity=(J*shift/span, J*shift*span), storage=(S/span, S*span))
            fit = fit_tank(observed, **bounds)
            assert fit.productivity_m3_per_pa_s == pytest.approx(J, rel=1e-8), (shift, span)
            assert fit.storage_m3_per_pa == pytest.approx(S, rel=1e-8), (shift, span)
