"""Which wells get more or less diluent than 16 degAPI needs? Synthetic wells."""
from wellkit import diluent_plan

wells = [
    diluent_plan.WellDiluent(well=name, crude_stb_d=crude, crude_api=api, diluent_api=47.0,
                             diluent_stb_d=injected)
    for name, crude, api, injected in (
        ("A", 120.0, 8.5, 60.0), ("B", 80.0, 9.0, 10.0), ("C", 50.0, 18.0, 5.0))
]

balance = diluent_plan.diluent_balance(wells, target_api=16.0, volume_method="ideal")
for row in balance.wells:
    print(f"{row.well}: needs {row.needed_diluent_stb_d:.1f}, gets "
          f"{row.injected_diluent_stb_d:.1f}, difference {row.difference_stb_d:+.1f} stb/d, "
          f"predicted {row.injected_blend_api:.1f} degAPI")
print(f"group: needs {balance.needed_diluent_stb_d:.1f}, excess {balance.excess_stb_d:.1f}, "
      f"shortfall {balance.shortfall_stb_d:.1f} stb/d, pool {balance.pool_blend_api:.1f} degAPI")

share = diluent_plan.share_diluent(wells, total_diluent_stb_d=45.0, target_api=16.0,
                                   volume_method="ideal")
for row in share.wells:
    print(f"{row.well}: {row.shared_diluent_stb_d:.1f} of 45 stb/d, "
          f"predicted {row.shared_blend_api:.1f} degAPI")
