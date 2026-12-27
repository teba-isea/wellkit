# Static dry gas column

`wellkit.well.static_gas_column`: bottom pressure under dry sweet gas at rest.

dp/dz = 28.964 gravity p / (144 Z 10.7316 T), T = degF + 459.67 linear in vertical depth, Z of Kareem and others with Sutton's pseudocriticals as in [gas by gravity](pvt-gas-state.md), integrated from the surface pressure by fourth-order Runge-Kutta. The same column as `annulus_pressure`, without that function's limit for unknown casing gas, because here the caller states the gas is dry and sweet.

Window: gravity 0.553-0.81, surface pressure to 5000 psia, reduced pressure to 15, 60-300 degF, depth to 12000 ft.

## Measured error

Against the density of CoolProp (MIT, HEOS) for methane and methane to n-butane mixtures, on a grid of surface pressures 100-5000 psia, surface and bottom temperatures 60-300 degF (bottom not below surface) and depths 3000, 8000 and 12000 ft, where that reference gave one phase:

| gravity | without `may_condense` | with `may_condense` |
| --- | --- | --- |
| 0.55 to 0.60 | 0.5 % | none flagged |
| 0.69 | 2.1 % | 2.8 % |
| 0.81 | 2.9 % | 7.5 % |

Each figure is the largest error of the bottom pressure found on the grid, not a proven bound; other compositions of the same gravity were not tried. The worst were long cold columns near 1500-2000 psia, reading low. The error of the gas column alone (bottom less surface pressure) reached 9 % without the flag and 18 % with it. It is a comparison of models, not with well measurements. `may_condense` marks the dew point line of [well inflow](well-inflow.md).

Rejections: `invalid_pressure`, `invalid_gas`, `invalid_temperature`, `invalid_depth`. [Cases](cases/static-gas-column.json), [tests](../tests/test_basics.py).
