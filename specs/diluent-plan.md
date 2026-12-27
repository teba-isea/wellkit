# diluent-plan

## Status and scope

**Experimental** (see [API stability](../docs/stability.md#experimental)): not validated against measurements.

`wellkit.diluent_plan`, in Python and `wellkit.call`. It compares the diluent injected into each well of a group with the diluent that a target gravity needs, and splits a declared total in proportion to those needs. It uses `wellkit.diluent` for every gravity.

Not covered: the extra oil a barrel of diluent brings (that needs a measured response), prices and contract terms, optimisation, pump or line capacity, viscosity, the diluent's effect on the pump, allocation of production between wells, and any measured blend gravity.

## Inputs

One `WellDiluent` per well, all volumes at 60 °F over the same period:

- `well`: a name, unique in the group.
- `crude_stb_d`: crude without diluent, water or sediment, above 0.
- `crude_api`: gravity of that crude without diluent.
- `diluent_api`: gravity of the diluent this well receives, above that of the crude.
- `diluent_stb_d`: injected diluent, 0 or more. None means unknown.

The group takes `target_api` and `volume_method` (`ideal` or `api_12_3`, see [diluent](diluent.md)), and `share_diluent` also takes `total_diluent_stb_d`. No argument has a default. Gravities are from 0 to 150 °API.

## Rules

For crude volume c, the need of a well is c times the diluent per crude of `diluent.diluent_for_api`. With ideal volumes this is the closed mass balance, with densities rho of crude, diluent and target:

```text
need  = c * (rho_crude - rho_target) / (rho_target - rho_diluent)
share = total * need / sum of needs
rho_pool = sum(mass_i) / sum(mass_i / rho_i)
```

Decisions that no source makes:

- A crude already at or above the target needs 0 and is flagged. It is not refused, so that one light well does not stop a group.
- `difference` is injected minus needed. The wells above need and those below are summed apart as `excess` and `shortfall`.
- The pool gravity mixes the wells' own blends by adding their volumes. Each blend carries its own shrinkage with `api_12_3`, and no further shrinkage between blends is applied.
- With every well at its need the pool has the target gravity. Wells above the target make it lighter.
- Sharing in proportion to need gives every well the same share of its need. It is a stated rule, not the best use of the diluent.
- Wells keep the order given. Nothing is ranked.

## From test records

For a table of tests, [`field.diluent_need`](field.md) takes each well from its latest valid test with an oil rate up to `as_of`, at most `maximum_test_age_days` old: crude from the oil rate, diluent from the diluent rate, not known when not reported. The gravities are declared. A well without such a test has `status` `no_recent_test`.

## Outputs

`DiluentBalance` holds a `WellDiluentBalance` per well (needed, injected, difference, diluent per crude, predicted blend gravity, diagnostics), the group sums, excess, shortfall, pool gravity, target and method. `DiluentShare` holds a `WellDiluentShare` per well (needed, shared, predicted blend gravity, diagnostics), the total, the sum of needs, total over need, pool gravity, target and method. Diagnostics: `predicted_not_measured` on every result, `shrinkage_ignored` with `ideal`, `already_above_target` on a well.

## Uncertainty

No uncertainty is computed. The result is exact arithmetic on the inputs, and no field accuracy is claimed. The need is sensitive to the crude gravity: for crude of 8.5 °API, diluent of 47 and a target of 16, reading the crude as 9.5 lowers the need by 14 %. Errors in the crude rate and in the diluent gravity pass to the need as well. If `crude_stb_d` was derived by subtracting the diluent from a gross volume, an error in the diluent figure moves both sides of the difference. A blend gravity that a meter derived from its own diluent figure does not check that figure.

`ideal` volumes ignore the shrinkage. For what that does to a blend see `blend_density` in [diluent](diluent.md).

## Rejections

| Code | When |
| --- | --- |
| `invalid_wells` | No wells, or an item that is not a `WellDiluent` |
| `duplicate_well` | A name given twice |
| `invalid_well` | A name that is not text or is blank |
| `invalid_rate` | A rate that is not finite, negative, or a crude of 0 |
| `missing_gravity` | Crude or diluent gravity is None |
| `invalid_gravity` | A gravity or target outside 0 to 150 °API or not a number |
| `diluent_not_lighter` | Diluent not lighter than the crude |
| `missing_diluent` | `diluent_balance` with an unknown injected diluent |
| `target_unreachable` | Target at or above the gravity of a well's diluent |
| `unknown_volume_method` | A method other than the two |
| `outside_shrinkage_data` | `api_12_3` outside its data, which excludes crude below 13 °API |
| `no_diluent_needed` | `share_diluent` when the sum of needs is 0 |

## Cases and acceptance

[Cases](cases/diluent-plan.json). Three inverse cases printed by James, taken as three wells, with their sum, within 0.15 m³ each. The blend of the solved case of AER Directive 017 as the predicted and pool gravity. A group of three wells computed from the closed mass balance in decimal arithmetic. `evaluation/evaluate_diluent_plan.py` repeats that balance on random groups. No measured field balance has checked the group sums.

## Sources and decisions

- H. James, Shrinkage Loses Resulting from Liquid Hydrocarbon Blending, [PDF](https://nfogm.no/wp-content/uploads/2014/04/Shrinkage-Loses-Resulting-from-Liquid-Hydrocarbon-Blending-by-James.pdf), cited through [diluent](diluent.md).
- Alberta Energy Regulator, Directive 017, [PDF](https://static.aer.ca/prd/documents/directives/Directive017.pdf), cited through [diluent](diluent.md).

The sources give blend and inverse cases for one stream. The group sums, the sharing rule and the pool gravity are Wellkit's.
