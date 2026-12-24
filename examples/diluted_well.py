"""Net crude of a well that receives diluent, and the viscosity of what it lifts.

The well is synthetic. The viscosities and densities at 122 F are the 2.5 MPa measurements of
heavy oil WC-HO-S1 and condensate in H. R. Motahhari's thesis (Calgary, 2013), Appendix E.
"""
from wellkit import diluent

CRUDE_API, DILUENT_API = 10.4, 69.8

# The crude is heavier than the data of API MPMS 12.3, so the volumes are added.
well = diluent.net_crude(
    gross_liquid_stb=600, water_sediment_fraction=0.35, water_sediment_basis="blend",
    diluent_stb=60, interval_days=1, crude_api=CRUDE_API, diluent_api=DILUENT_API,
    volume_method="ideal", gross_liquid_relative_error=0.03, water_sediment_error=0.03,
    diluent_relative_error=0.02)
print(f"net crude            {well.net_crude_stb_d:5.0f} +- {well.error_stb_d:.0f} STB/d")
for part in well.error_parts:
    print(f"  from {part.field:24} {part.error_stb_d:4.1f} STB/d")

blend = diluent.blend_density(
    crude_api=CRUDE_API, diluent_api=DILUENT_API, diluent_fraction=well.diluent_volume_fraction,
    fraction_basis="volume", volume_method="ideal")
print(f"blend gravity        {blend.blend_api:5.1f} degAPI")

fluids = dict(temperature_f=122, crude_viscosity_cp=871, diluent_viscosity_cp=0.28,
              crude_density_lbm_ft3=60.84, diluent_density_lbm_ft3=42.01)
viscosity = diluent.blend_viscosity(
    **fluids, diluent_mass_fraction=blend.diluent_mass_fraction, rule="shu")
for item in viscosity.by_rule:
    # A rule without a sound value for these fluids gives None and the reason.
    shown = item.reason or f"{item.viscosity_cp:5.0f} cP dead, at 122 F"
    print(f"  {item.rule:18} {shown}")

dose = diluent.diluent_for_viscosity(**fluids, target_viscosity_cp=100, rule="shu")
volume = diluent.blend_density(
    crude_api=CRUDE_API, diluent_api=DILUENT_API, diluent_fraction=dose.diluent_mass_fraction,
    fraction_basis="mass", volume_method="ideal").diluent_volume_fraction
print(f"diluent for 100 cP   {volume / (1 - volume):5.2f} bbl per bbl of crude")
