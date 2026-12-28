# Viscosity at another temperature: `wellkit.viscosity`

The laboratory measured your dead crude at two temperatures. These functions give it at pump, wellhead or line temperature. Every function and record is stable in Python and through [`wellkit.call`](serialization.md#call-with-json-values). The method, domain and sources are in the [specification](../../specs/viscosity.md); [`examples/viscosity.py`](../../examples/viscosity.py) runs it.

The oil is dead, water-free and Newtonian. Solution gas, emulsions and blends are not covered.

## Records and functions

- `ViscosityPoint(temperature_f=, viscosity_cp=, density_lbm_ft3=)`: a measurement, with the density at the same temperature.
- `fit_temperature(points)` returns `ViscosityLine` (`intercept`, `slope`, `points`, `residuals_percent`). Two points give an exact line; more are fitted by least squares.
- `viscosity_at(line, temperature_f=, density_lbm_ft3=, outside=)` returns `ViscosityAtTemperature`: `viscosity_cp`, `kinematic_viscosity_cst`, `position`, `distance_beyond_f`, `measured_error` and `outside_evaluated`.

`outside` has no default. `"refuse"` answers only between the measured temperatures. `"extrapolate"` also answers beyond them, up to 225 °F, if the measurements span at least 36 °F.

## How wrong can it be

`measured_error` gives the median, 90th percentile and worst absolute error found on seven published heavy oils for a prediction on the same side and at a similar distance. It is not a bound for your oil. With three or more points, `residuals` in `outside_evaluated` means one is more than 20 % off the line: check it. Between the measurements the median was 2.3 % and the worst 17 %. Predicting colder is the weak side: 90 to 225 °F colder than the measurements, the median was 37 % and the worst 74 %. So measure at the coldest temperature you care about.

## Rejections

| `code` | When |
| --- | --- |
| `too_few_points`, `invalid_points` | fewer than two, or not `ViscosityPoint` records |
| `invalid_temperature`, `invalid_viscosity`, `invalid_density` | a value outside its domain; a density outside 40 to 75 lbm/ft³ is refused and the message names the likely unit (an API gravity of 40 or more is not detected) |
| `temperatures_too_close` | the points span less than 10 °F |
| `viscosity_not_falling` | the kinematic viscosity does not fall as temperature rises |
| `outside_viscosity_form` | below 2 cSt or above 2e7 cSt, in the points or in the answer |
| `invalid_line`, `inconsistent_line` | not a line, or coefficients that are not those of its points |
| `unknown_outside_choice` | `outside` is not one of the two |
| `outside_measured_temperatures` | beyond the points with `outside="refuse"` |
| `outside_measured_error` | extrapolation where no error was measured |

## Other records

Results and parts of results that the text above does not name.

| Record | What it holds | Fields |
| --- | --- | --- |
| `MeasuredAccuracy` | Errors found on published oils for predictions placed like this one; not a bound. | `position`, `distance_min_f`, `distance_max_f`, `predictions`, `samples`, `median_percent`, `p90_percent`, `worst_percent` |
