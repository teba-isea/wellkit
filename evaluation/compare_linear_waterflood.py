"""Compare wellkit.waterflood with pywaterflood on the same cases, from pyResToolbox curves.

Run it in an environment that has Wellkit and the two libraries, which Wellkit does not
depend on:

    uv run --with pywaterflood==0.4.0 --with pyrestoolbox==3.10.3 \
        python evaluation/compare_linear_waterflood.py

pyResToolbox is GPL-3.0 and is only called here. It has tables of relative permeability and no
fractional flow. pywaterflood takes no end points, so both curves end at 1. Its front function
returned the connate water saturation in version 0.4.0, also on the example of its own guide,
which shows 0.405. So its slope is also read at the exact front.
"""
from pyrestoolbox import simtools
from pywaterflood.buckleyleverett import Reservoir, breakthrough_sw, water_front_velocity

from evaluate_linear_waterflood import flood, power_law


def exact_front(connate, residual, oil_exponent, water_exponent, ratio):
    """The steepest chord by a fine search, with its own arithmetic."""
    span, best = 1 - connate - residual, (0.0, 0.0)
    for i in range(1, 200001):
        x = i / 200000
        water = x ** water_exponent * ratio
        cut = water / (water + (1 - x) ** oil_exponent)
        best = max(best, (cut / (x * span), connate + x * span))
    return best[1], 1 / best[0]


def main():
    print("ratio  exact Sf / PV   Wellkit Sf / PV   from pyResToolbox table   "
          "pywaterflood Sf, PV at the exact front")
    for ratio in (4.0, 40.0, 400.0):
        exact = exact_front(0.25, 0.30, 2, 2, ratio)
        own = flood(power_law(200, connate_water=0.25, residual_oil=0.30, oil_end_point=1.0,
                              water_end_point=1.0, exponent=2), 0.25, ratio, 1.0, ())
        table = simtools.rel_perm_table(rows=25, krtable="SWOF", krfamily="COR", swc=0.25,
                                        swcr=0.25, sorw=0.30, no=2, nw=2)
        rows = [tuple(row) for row in table[["Sw", "Krwo", "Krow"]].to_numpy().tolist()
                if row[0] <= 0.70 + 1e-9]
        other = flood(rows, 0.25, ratio, 1.0, ())
        reservoir = Reservoir(phi=0.2, viscosity_oil=ratio, viscosity_water=1.0, sat_oil_r=0.30,
                              sat_water_c=0.25, sat_gas_c=0.0, n_oil=2, n_water=2)
        front = breakthrough_sw(reservoir)
        # Velocity for a unit rate, area and porosity is the slope, one over the pore volumes.
        volumes = 1 / (0.2 * water_front_velocity(reservoir, exact[0], 1.0))
        print(f"{ratio:5g}  {exact[0]:.4f} / {exact[1]:.4f}  "
              f"{own.front_water_saturation.value:.4f} / {own.breakthrough_pore_volumes.value:.4f}"
              f"   {other.front_water_saturation.value:.4f} / "
              f"{other.breakthrough_pore_volumes.value:.4f}   {front:.4f} / {volumes:.4f}")


if __name__ == "__main__":
    main()
