# Operating check of a progressing cavity pump

**Not in wellkit because** it is a diagnosis defined by Wellkit that was never compared with a real well. **It would come back with** wells with the pump's own bench curve, speed, rates, water cut, free gas, viscosity, measured intake and discharge pressure, and what was found when the pump was pulled.

`wellkit_preview.pcp.operating_check(...)` takes the intake pressure and its change per foot of level (`pressure_psia` and `psi_per_ft_of_level` of `wellkit.well.annulus_pressure` at the intake depth), the pump constant, speed, rates, a table of `IntakeFluid` rows at two or more pressures, your minimum intake pressure and maximum intake gas fraction, and the error of each reading. It returns `OperatingCheck`:

- `efficiency`, and the margins to your two limits as read and at the worst single error;
- `effects`: the intake pressure and both efficiencies at the ends of the `level`, `speed`, `rate` and `gas_fraction` errors;
- `balance`, when you also give `curves`, `discharge_pressure_psia` and `viscosity_cp`: the shortfall the curve does not explain, which single errors could explain it (`closes_alone`), the rate change or gas fraction that would, and a `status`: `agrees_with_curve` (zero lies between the two neighbouring viscosity curves), `closed_by_one_reading_error`, `closed_by_reading_errors_together` or `open_after_reading_errors`. Only the last says the declared errors are not enough, and it still does not say why.

The rate error is relative to the reading, as in `wellkit.well`. If your meter's error `e` is relative to the true rate, declare `e / (1 - e)`: that covers the truth on both sides.

## How reading errors move the efficiency

A synthetic well: 4 bbl/d/rpm at 200 rpm, 200 STB/d of oil and 200 of water, intake near 257 psia with a gas fraction of 0.29, and an intake efficiency of 72.7 %. Values are changes in points, from [`preview/evaluation/evaluate_operating_check.py`](../evaluation/evaluate_operating_check.py).

| Error | Intake efficiency |
| --- | --- |
| Level 100 ft | -0.7 to +0.7 |
| Speed 5 rpm | -1.8 to +1.9 |
| Rate 10 % | -7.3 to +7.3 |
| Gas fraction 0.05 | -4.8 to +5.5 |

The level reaches the efficiency only through the volume factors and free gas you give against pressure. It moves the surface efficiency not at all, and it moves the slip the curve expects through the differential pressure.

The rules and rejections are in the [pcp specification](../../specs/pcp-performance.md).
Example: [operating_check.py](../examples/operating_check.py).
