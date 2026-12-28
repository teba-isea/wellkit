# Change between two tests: `wellkit.changes`

Split the change in net crude rate between two tests of a well into factors that add up to it, and rank wells. **It is arithmetic, not cause:** an efficiency effect does not show wear, gas or slip, and no effect shows that a rate can be recovered. Formula, proof and limits are in the [contract](../../specs/changes.md).

**For a whole table of tests, use [`field.rate_changes`](field.md) instead.** Use this module for one pair of tests that you built yourself.

Every function and record is stable in Python and through [`wellkit.call`](serialization.md#call-with-json-values). Rates are stock barrels per day, volumes add ideally.

## `explain_change(before, after, *, relative_errors)`

Each test is a `RateState(date=, displacement_bbl_day_per_rpm=, speed_rpm=, liquid_with_diluent_stb_day=, water_fraction=, diluent_rate_stb_day=, diluent_injection=, uptime_fraction=)`. All fields are required. `displacement_bbl_day_per_rpm=None` (constant unknown) merges the pump and efficiency effects into `rate_per_revolution`; `diluent_injection=None` (not recorded) returns both readings in `readings` and their difference. `diluent_injection` is `"below_pump"` (the diluent goes through the pump) or `"above_pump"` (it joins after it and is left out of the pumped liquid, the efficiency and `pumped_liquid`), as in [`pcp.surface_efficiency`](pcp.md). Give `uptime_fraction=None` in both to compare producing-day rates, or a share of calendar time in both to compare calendar-day rates, which adds a `downtime` effect.

`relative_errors` gives one standard deviation, as a fraction, for each field but the date and the place of injection.

`RateChange` has:

| Field | Content |
| --- | --- |
| `before_net_stb_day`, `after_net_stb_day`, `change_stb_day`, `error_stb_day` | Net crude, its change and error |
| `effects` | `Effect(cause, change_stb_day, error_stb_day)` for `pump_displacement`, `speed`, `efficiency`, `water`, `diluent` and, with uptime, `downtime`; they add to the change |
| `pumped_liquid` | The sum of the three pump effects, that is the pumped liquid; with water, diluent and downtime it adds to the change |
| `efficiency_before`, `efficiency_after` | Pumped liquid over pump constant times speed |
| `rate_basis`, `before_date`, `after_date` | Basis and dates |
| `diagnostics` | `within_reading_error`, `efficiency_above_one` (above 1.05), `diluent_injection_changed`, `no_pump_constant`, `diluent_injection_not_recorded` |

## From a test record

`rate_state(test, balance_tolerance=)` converts one test record.

**Downtime.** When both states have `uptime_fraction`, the change is per calendar day and `downtime` is a cause; with neither it is per producing day and cannot see lost running time. Compare wells on one basis. With recorded uptime, `relative_errors` needs `uptime_fraction` too: add it to what `relative_errors(...)` returns.

`rate_state` refuses a test whose liquid balances differ by more than `balance_tolerance` (`unbalanced_test`), while `quality.check_tests` only flags it. A gas-oil ratio that does not agree is no reason to refuse: no gas enters the split. It uses reported rates only; see [computed rates](pumped_test.md#computed-rates).

## Example

[`examples/changes.py`](../../examples/changes.py) ranks three synthetic wells and prints the parts of each change.

## Rejections

`WellkitError` codes: `invalid_state`, `invalid_date`, `dates_out_of_order`, `unbalanced_test`, `missing_value`, `rate_computable_not_reported`, `unknown_water_cut_basis`, `no_recent_test`, `no_earlier_test`, `too_few_pairs`, `invalid_displacement`, `invalid_speed`, `invalid_rate`, `invalid_fraction`, `invalid_option`, `no_net_crude`, `unknown_uptime`, `invalid_error`, `unknown_cause`, `invalid_changes`, `mixed_rate_basis`, `cause_not_assessed`.

## Other records

Results and parts of results that the text above does not name.

| Record | What it holds | Fields |
| --- | --- | --- |
| `InjectionReading` | The split under one assumption about where unrecorded diluent enters. | `before_injection`, `after_injection`, `efficiency_before`, `efficiency_after`, `pumped_liquid`, `effects` |
| `ReadingDifference` | One effect with the diluent below the pump minus the same effect with it above. | `cause`, `below_minus_above_stb_day` |
