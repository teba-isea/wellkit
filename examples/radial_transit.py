"""Ideal advective travel time across a homogeneous annulus."""

from math import pi

from wellkit import sweep

model = sweep.RadialInjector(
    reservoir_rate=12 * pi,
    thickness=6,
    porosity=0.25,
    length_unit="m",
    time_unit="day",
    rate_unit="m3/day",
    rate_basis="reservoir",
)
travel = sweep.radial_travel_time(model, start_radius=1, end_radius=5)
print(f"Travel time from 1 to 5 m: {travel.elapsed_time:g} days")
