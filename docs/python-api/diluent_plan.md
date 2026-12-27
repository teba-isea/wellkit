# wellkit.diluent_plan

**Experimental:** not validated against measurements. Names, rules and defaults may change in any release. See [API stability](../stability.md#experimental).

Diluent of several wells, by volume. Field units at 60 °F. Contract: [diluent-plan](../../specs/diluent-plan.md). Example: [examples/diluent_plan.py](../../examples/diluent_plan.py).

```python
from wellkit import diluent_plan

wells = [diluent_plan.WellDiluent(well="A", crude_stb_d=120, crude_api=8.5, diluent_api=47,
                                  diluent_stb_d=60)]
balance = diluent_plan.diluent_balance(wells, target_api=16, volume_method="ideal")
share = diluent_plan.share_diluent(wells, total_diluent_stb_d=40, target_api=16,
                                   volume_method="ideal")
```

- `WellDiluent(well, crude_stb_d, crude_api, diluent_api, diluent_stb_d)`: one well. `diluent_stb_d=None` means unknown.
- `diluent_balance(wells, *, target_api, volume_method)` returns `DiluentBalance`: `wells` of `WellDiluentBalance` (`needed_diluent_stb_d`, `injected_diluent_stb_d`, `difference_stb_d`, `needed_diluent_per_crude`, `injected_blend_api`), then `crude_stb_d`, `needed_diluent_stb_d`, `injected_diluent_stb_d`, `difference_stb_d`, `excess_stb_d`, `shortfall_stb_d`, `pool_blend_api`, `diagnostics`.
- `share_diluent(wells, *, total_diluent_stb_d, target_api, volume_method)` returns `DiluentShare`: `wells` of `WellDiluentShare` (`needed_diluent_stb_d`, `shared_diluent_stb_d`, `shared_blend_api`), then `needed_diluent_stb_d`, `share_of_need`, `pool_blend_api`, `diagnostics`.


## From test records

For every well of a table of tests, use [`field.diluent_need`](field.md).
## What you must supply

- The crude of each well without diluent, its gravity and the gravity of its diluent. `diluent.net_crude(...).net_crude_stb_d` gives the crude rate from a gross volume.
- `volume_method`. Use `"ideal"` for crude below 13 °API: `"api_12_3"` has no data there.

## What it does not tell you

How much oil more diluent would bring, what it costs, or whether a pipe or pump can take the rate. Every blend gravity is predicted from your inputs. A small error in the crude gravity moves the need a lot, and a meter gravity derived from its own diluent figure does not check it.
