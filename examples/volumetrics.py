"""Oil in place from rock volume, with the range of its inputs. Synthetic numbers."""
from wellkit.reservoir import volumetric_oil_in_place

result = volumetric_oil_in_place(
    area_acres=(320, 400, 520), net_thickness_ft=(30, 40, 45), porosity=(0.22, 0.25, 0.28),
    water_saturation=(0.20, 0.25, 0.35), oil_volume_factor_rb_stb=1.2)
print(f"{result.volume / 1e6:.1f} MMSTB, from {result.low_volume / 1e6:.1f} "
      f"to {result.high_volume / 1e6:.1f}")
for item in result.sensitivity:
    print(f"  {item.input}: {item.low_input_volume / 1e6:.1f} / {item.high_input_volume / 1e6:.1f}")
