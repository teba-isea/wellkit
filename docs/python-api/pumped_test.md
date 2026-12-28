# wellkit.pumped_test

One record for a test of a pumped well, used by every calculation that reads tests. **If your tests are in a table, you don't need it**: pass the table to [`field`](field.md). Contract: [pumped-test](../../specs/pumped-test.md). Example: [well_review.py](../../examples/well_review.py), from a table of tests and months to a data review, current rates, causes of change and a forecast.

## Records

`PumpedWellTest(well=, date=, ...)` takes what you have; the rest stays None. A liquid rate name always says whether injected diluent is in it: `liquid_without_diluent_stb_day` is oil plus water, `liquid_with_diluent_stb_day` adds the diluent. `diluent_injection=None` means the entry is not recorded. A pressure needs `pressure_basis`. `water_cut` is a fraction. Say what it is a fraction of with `water_cut_basis`: `"without_diluent"` (water over oil plus water) or `"with_diluent"` (water over all the liquid at surface, what a sample of a diluted stream shows). From a liquid rate and a water cut, `rates()` computes water and oil, so a sheet without an oil column works with `compute_missing_rates=True`. With diluent and no basis nothing is computed and the answer is `unknown_water_cut_basis`. `uptime_fraction` is the share of calendar time the well produced; give it and `field.rate_changes` shows downtime as a cause.

```python
tests = pumped_test.PumpedWellTest(**row)          # one row of your table, your column names mapped once
wells = pumped_test.by_well(all_tests)             # {well: tests in date order}
tests = pumped_test.with_pump_displacement(all_tests, installations)
```

## Where a table of tests goes

| Calculation | Call |
| --- | --- |
| Data review | `quality.check_tests(tests, ...)`, `quality.repeatability(wells, ...)` |
| Current rate and next test | `last_test.suggest_age_limits`, `learn_misses`, `rate_now`, `next_test_due`, `compare_new_test` |
| Causes of a change | `changes.rate_state(test, ...)`, then `changes.explain_change` |
| Tests against monthly volumes | `well_allocation.test_rates(tests, ...)` |
| Diluent plan | `diluent_plan.WellDiluent`, then `diluent_balance` |

`pump_choice.check_pumps` is not fed from a test: it asks for the rate at intake conditions, which surface rates do not give without fluid properties.

## Functions

- `by_well(tests)` groups by well and sorts by date.
- `displacement_in_force(installations, well=, on=)` and `with_pump_displacement(tests, installations)` give the pump constant of the installation in force on a date.
- `test.rates()` fills a missing rate from the others, or from the water cut, and names it in `filled`; `test.balance_failures(tolerance)` names identities that do not hold.

## Two records of one date

When a well has two records on one date, one that is not rejected stands over one with `valid=False`. If those left still disagree, nothing picks by list order. `last_test.rate_now` and the `field` functions answer `conflicting_tests` when they would need that date. Records disagree only in what the question reads: a different casing pressure is no conflict for a rate, and a different speed is one for `rates_now` and `rate_changes` but not for `diluent_need`. `learn_misses` leaves an older such date out and counts it in `dates_conflicting`; `quality.repeatability` leaves it out; `wellkit_preview.pcp.pair_speed_changes` excludes it as `same_date`; `well_allocation.theoretical_volumes` answers `duplicate_date`.

## Computed rates

The operations of `last_test`, `changes`, `pcp`, `well_allocation`, `diluent_plan` and `quality.repeatability` use only reported rates. A test with a blank they need is left out, and the status or `reason` of its row is, or names, `rate_computable_not_reported` when the other rates would give it. Pass `compute_missing_rates=True` to allow computing it. Result rows (for `last_test`, the `RateNow` and `NewTest` inside them) then list the computed rates in `computed_rates`.

The mark does not travel with a record you pass on: `RateState`, `TestRate`, `WellDiluent` and learned `PastMisses` hold plain numbers.

## Other records

Results and parts of results that the text above does not name.

| Record | What it holds | Fields |
| --- | --- | --- |
| `Rates` | Surface rates of one test, stock barrels per day, None where neither read nor derivable. | `oil_rate_stb_day`, `water_rate_stb_day`, `diluent_rate_stb_day`, `liquid_without_diluent_stb_day`, `liquid_with_diluent_stb_day`, `filled` |
| `PumpInstallation` | A pump run into a well. None says its constant is not known. | `well`, `installed_on`, `displacement_bbl_day_per_rpm` |
