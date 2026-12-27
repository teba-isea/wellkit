"""Independent check of ``wellkit_preview.pcp.speed_change`` through the installed public API.

The expected intake pressure is found by bisection on the balance of pump and inflow in 50-digit
Decimal arithmetic, not with the quadratic the library solves. Synthetic inputs only.
"""

from decimal import Decimal, getcontext
from itertools import product

from wellkit import WellkitError
from wellkit_preview import pcp

getcontext().prec = 50


def expected(q0, p0, n0, n1, efficiency, reservoir, diluent):
    q0, p0, n0, n1, e, pr, d = map(
        Decimal, map(str, (q0, p0, n0, n1, efficiency, reservoir, diluent)))
    e = min(e, Decimal(1))
    gas = p0 * (1 - e) / e
    index = q0 / (pr - p0)
    constant = (q0 + d) * (p0 + gas) / (n0 * p0)    # diluent below the pump is pumped too

    def excess(p):
        filled = Decimal(1) if gas == 0 else p / (p + gas)
        return constant * n1 * filled - index * (pr - p) - d

    low, high = Decimal(0), pr
    if excess(low) >= 0:        # a full pump that outruns the inflow ends at zero pressure
        return float(index * pr), 0.0
    if excess(pr) <= 0:        # the pump does not lift more than the diluent
        return None
    for _ in range(170):
        middle = (low + high) / 2
        low, high = (middle, high) if excess(middle) < 0 else (low, middle)
    return float(index * (pr - low)), float(low)


def main():
    worst, count, refused = 0.0, 0, 0
    for q0, p0, ratio, e, over, share in product(
            (5, 120, 900), (60, 200, 900), (0.4, 0.9, 1.0, 1.1, 2.5),
            (0.05, 0.3, 0.7, 0.98, 1.0, 1.3), (1.05, 2, 8), (0, 0.6, 2)):
        n0, n1, pr, diluent = 120.0, 120.0 * ratio, p0 * over, q0 * share
        test = pcp.SpeedTest(n0, q0, p0, e, diluent, "below_pump")
        truth = expected(q0, p0, n0, n1, e, pr, diluent)
        if truth is None:
            try:
                pcp.speed_change(test, new_speed_rpm=n1, reservoir_pressure_psia=pr)
            except WellkitError as error:
                assert error.code == "no_inflow_at_speed"
                refused += 1
                continue
            raise AssertionError("a speed that lifts only diluent was answered")
        answer = pcp.speed_change(test, new_speed_rpm=n1, reservoir_pressure_psia=pr)
        rate, pressure = truth
        gap = max(abs(answer.coupled_liquid_without_diluent_stb_day - rate) / (q0 + diluent),
                  abs(answer.intake_pressure_psia - pressure) / pr)
        worst, count = max(worst, gap), count + 1
    assert worst < 1e-9, worst
    print(f"speed_change: {count} synthetic points, {refused} refused, largest relative gap {worst:.1e}")


if __name__ == "__main__":
    main()
