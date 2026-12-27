"""Speed a pump needs for a rate at a declared volumetric efficiency.

``N = q / (V E)``: the definition of volumetric efficiency, rate over displacement times speed,
solved for the speed. Inputs are trusted: ``wellkit.pump_choice`` validates them.
"""


def speed_rpm(intake_rate_with_diluent_bbl_day: float, displacement_bbl_day_per_rpm: float,
              efficiency: float) -> float:
    return intake_rate_with_diluent_bbl_day / (displacement_bbl_day_per_rpm * efficiency)
