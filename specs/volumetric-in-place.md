# Volumetric oil and gas in place

`wellkit.reservoir.volumetric_oil_in_place` and `volumetric_gas_in_place`.

N = 7758 A h phi (1 - Sw) / Bo (STB); G = 43560 A h phi (1 - Sw) / Bg (scf), with A in acres, h net thickness in ft, phi and Sw as fractions, Bo in RB/STB, Bg in rcf/scf. 7758 = 43560 ft3 per acre-ft over 5.6146 ft3 per barrel. Source: L. Dean (2007), "Reservoir engineering for geologists, part 3: volumetric estimation", CSPG Reservoir 34(11), [archived copy](https://web.archive.org/web/20131228154637if_/http://discoverygeo.com/Papers/Reservoir%20Eng%20for%20Geos%203.pdf), read.

Each input is a number or (low, best, high). `low_volume` and `high_volume` set every input at its unfavourable or favourable end together: bounds of the declared inputs, not percentiles. `sensitivity` moves one input at a time. Without ranges the result has `no_range_given`. No recovery factor, no dissolved gas, one set of average values.

Limits: area and thickness positive, porosity to 0.6, Sw 0 to 0.999, Bo 0.9 to 5, Bg above 0 to 2. Rejections: `invalid_number`, `model_range`.

Unit of Bg: a small value is not refused as RB/scf. `fluids.gas_from_gravity` returns Bg = (Z T / p) (ps / (Zs Ts)), with T and Ts absolute. The reservoir part Z T / p is bounded below by the range of the Z method, but the reference part is not: any positive standard pressure ps is taken, and the standard temperature Ts and standard Z factor Zs have no upper limit. The lowest Bg it can return therefore has no positive bound, and no floor can mean that the gas law cannot give the value. A Bg (or its low end) under 0.005 is accepted with `gas_volume_factor_may_be_rb_scf` in `diagnostics`; 0.005 is a judgement, and a value in RB/scf of 0.005 or more is not detected.

[Tests](../tests/test_basics.py).
