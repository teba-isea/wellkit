"""Intake pressure and rate of a progressing cavity pump after a change of speed.

Straight-line inflow ``q = J (Pr - p)`` and pump ``q = C N p / (p + G)``. The pump term is
Boyle's law for a fixed amount of free gas per barrel of liquid, derived by Wellkit and not taken
from a paper; ``G = p0 (1 - E) / E`` comes from the efficiency ``E`` of the test. Ranges follow
split conformal prediction (Lei et al., JASA 2018, https://doi.org/10.1080/01621459.2017.1307116).
Diluent that enters below the pump is lifted too: ``q + D = C N p / (p + G)``, with ``D`` constant.
Pressures are absolute, in psia. Inputs are trusted: ``wellkit_preview.pcp`` validates them.
"""

from math import floor, fsum, log, sqrt


# Candidate effective reservoir pressures, psia: 100 to 5000 in steps of 10.
GRID = tuple(float(value) for value in range(100, 5001, 10))


# A copy of a helper that Wellkit keeps private.
def drawdown_shape_psi(reservoir_psia: float, bubblepoint_psia: float,
                       pressure_psia: float) -> float:
    """``q / J`` at a flowing pressure: straight line above the bubblepoint, Vogel below."""
    knee = min(bubblepoint_psia, reservoir_psia)
    linear = reservoir_psia - max(pressure_psia, knee)
    if pressure_psia >= knee:
        return linear
    ratio = pressure_psia / knee
    return linear + knee / 1.8 * (1.0 - 0.2 * ratio - 0.8 * ratio * ratio)


def respond(rate: float, pressure: float, speed_ratio: float, efficiency: float,
            reservoir: float, diluent: float) -> tuple[float, float]:
    """Rate and intake pressure at the new speed; needs ``reservoir > pressure``.

    ``diluent`` is the diluent rate that goes through the pump, 0 if none. A rate of 0 or less
    says the pump at the new speed does not even lift that diluent.
    """
    filled = min(efficiency, 1.0)
    gas = pressure * (1.0 - filled) / filled
    a = speed_ratio * (reservoir - pressure) * (pressure + gas) / pressure * (1.0 + diluent / rate)
    virtual = reservoir + diluent * (reservoir - pressure) / rate
    b = a + gas - virtual
    root = sqrt(b * b + 4.0 * virtual * gas)
    after = 2.0 * virtual * gas / (b + root) if b > 0 else (-b + root) / 2.0
    return rate * (reservoir - after) / (reservoir - pressure), after


def respond_slip(rate: float, pressure: float, speed_ratio: float, efficiency: float,
                 reservoir: float, diluent: float) -> tuple[float, float]:
    """The same change when the whole shortfall is slip that stays as it was: ``q + D = C N - S``.

    Rate 0 and the reservoir pressure when the pump lifts nothing from the formation; where the
    inflow cannot deliver the rate, the rate at an intake pressure of 0.
    """
    filled = min(efficiency, 1.0)
    lifted = (rate + diluent) * (speed_ratio - (1.0 - filled)) / filled - diluent
    if not lifted > 0:
        return 0.0, reservoir
    after = reservoir - (reservoir - pressure) * lifted / rate
    if after < 0:
        return rate * reservoir / (reservoir - pressure), 0.0
    return lifted, after


def _crossing(difference, high: float) -> float:
    """Where a non-decreasing ``difference`` of pressure turns positive, from 0 to ``high``."""
    if difference(0.0) >= 0:
        return 0.0
    if difference(high) <= 0:
        return high
    low = 0.0
    for _ in range(100):
        middle = (low + high) / 2.0
        low, high = (middle, high) if difference(middle) < 0 else (low, middle)
    return low


def respond_curved(rate: float, pressure: float, speed_ratio: float, efficiency: float,
                   reservoir: float, bubblepoint: float,
                   diluent: float) -> tuple[float, float]:
    """Intake pressures (gas reading, slip reading) with a straight line down to ``bubblepoint``
    and Vogel's curve below it. A bubblepoint at or above the reservoir pressure is Vogel alone.
    """
    filled = min(efficiency, 1.0)
    load = pressure * (1.0 - filled) / filled
    at_test = drawdown_shape_psi(reservoir, bubblepoint, pressure)

    def inflow(p: float) -> float:
        return rate * drawdown_shape_psi(reservoir, bubblepoint, p) / at_test

    swept = speed_ratio * (rate + diluent) * (pressure + load) / pressure

    def gas(p: float) -> float:
        return (swept * p / (p + load) if load > 0 else swept) - diluent - inflow(p)

    lifted = (rate + diluent) * (speed_ratio - (1.0 - filled)) / filled - diluent
    return (_crossing(gas, reservoir),
            _crossing(lambda p: lifted - inflow(p), reservoir) if lifted > 0 else reservoir)


def _predict(change: tuple, reservoir: float) -> tuple[float, float]:
    """``respond`` for one past change; where it cannot apply, proportional rate and no change.

    ``change`` is (well, rate, pressure, speed, efficiency, new speed, measured rate,
    measured pressure, diluent through the pump).
    """
    _, rate, pressure, speed, efficiency, new_speed, _, _, diluent = change
    if reservoir > pressure:
        answer = respond(rate, pressure, new_speed / speed, efficiency, reservoir, diluent)
        if answer[0] > 0:
            return answer
    return rate * new_speed / speed, pressure


def calibrate(changes: tuple) -> tuple[float, dict[str, float]]:
    """The grid value of least mean pressure error, over all changes and with each well left out."""
    errors = [[abs(_predict(change, value)[1] - change[7]) for change in changes]
              for value in GRID]

    def best(keep: list[int]) -> float:
        means = [fsum(row[i] for i in keep) / len(keep) for row in errors]
        return GRID[means.index(min(means))]

    wells = [change[0] for change in changes]
    left_out = {well: best([i for i, other in enumerate(wells) if other != well])
                for well in dict.fromkeys(wells)}
    return best(list(range(len(changes)))), left_out


def residuals(changes: tuple, reservoir: dict[str, float]) -> tuple[tuple, tuple, tuple]:
    """Measured against predicted: proportional and coupled rate (log), intake pressure (psi)."""
    proportional, coupled, pressure = [], [], []
    for change in changes:
        well, rate, _, speed, _, new_speed, measured_rate, measured_pressure, _ = change
        predicted_rate, predicted_pressure = _predict(change, reservoir[well])
        proportional.append(log(measured_rate) - log(rate) - log(new_speed) + log(speed))
        coupled.append(log(measured_rate) - log(predicted_rate))
        pressure.append(measured_pressure - predicted_pressure)
    return tuple(proportional), tuple(coupled), tuple(pressure)


def limits(values: tuple[float, ...], level: float) -> tuple[float, float] | None:
    """Order statistics ``k`` and ``n + 1 - k``, ``k = floor((n + 1)(1 - level) / 2)``."""
    n = len(values)
    k = floor((n + 1) * (1.0 - level) / 2.0 + 1e-9)
    if k < 1:
        return None
    ordered = sorted(values)
    return ordered[k - 1], ordered[n - k]
