"""From a few laboratory rows to curves and a waterflood. The rows are synthetic."""
from wellkit import relative_permeability as rp, waterflood

ends = dict(connate_water_saturation=0.2, residual_oil_saturation=0.25, water_end_point=0.3,
            oil_end_point=0.85)
rows = tuple(waterflood.RelativePermeabilityPoint(*row) for row in (
    (0.30, 0.004, 0.62), (0.40, 0.022, 0.41), (0.50, 0.075, 0.22), (0.60, 0.150, 0.09),
    (0.70, 0.245, 0.01)))

fit = rp.fit_curve(rows, model="corey", **ends)
for name, phase in (("water", fit.water), ("oil", fit.oil)):
    n = phase.parameters[0]
    print(f"{name} exponent {n.value:.2f} (95 %: {n.low:.2f} to {n.high:.2f})")

# A fine table of the central curves for the flood: heavy oil puts the front between rows.
table = rp.corey(water_saturations=tuple(0.2 + 0.55 * i / 500 for i in range(501)),
                 water_exponent=fit.water.parameters[0].value,
                 oil_exponent=fit.oil.parameters[0].value, **ends)
flood = waterflood.linear_waterflood(
    table, relative_permeability_source="measured", initial_water_saturation=0.2,
    free_gas_saturation=0, oil_viscosity_cp=300, water_viscosity_cp=0.6,
    oil_volume_factor_bbl_per_stb=1.05, water_volume_factor_bbl_per_stb=1.01,
    oil_viscosity_relative_error=0.2, water_viscosity_relative_error=0.05,
    relative_permeability_ratio_relative_error=0.5, pore_volumes_injected=(0.5,))
found = flood.points[0].oil_recovered_fraction
print(f"oil recovered at 0.5 pore volumes: {found.low:.3f} to {found.high:.3f} "
      f"({flood.recovery_reading})")
