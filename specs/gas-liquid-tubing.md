# tubing-gas-liquid

## Status and scope

Stable: `tubing.gas_liquid_pressure`, contract `gas-liquid-tubing/v1`. Pressure at the lower end of a production tubing that carries gas and liquid upward, from the wellhead pressure, at one steady rate. For a pumped well the lower end can be the pump discharge. It does not calculate temperature, phase behaviour, a pump, inflow, rods or annular flow.

## Inputs

| Input | Units | Domain |
| --- | --- | --- |
| `stations` (`Station`: `md_ft`, `tvd_ft`, `temperature_degf`) | ft, degF | wellhead first; both depths grow (vertical depth no faster than length, and by more than 0); last vertical depth at most 12500 |
| `sections` (`TubingSection`) | in | inner diameter 1.99 to 4.3; `rod_diameter_in` 0 |
| `fluid` (`GasLiquidPoint`) | per point below | every pair of the chosen temperatures and pressures |
| `liquid_rate_stb_day` | STB/d | 40 to 7000 |
| `gas_liquid_ratio_scf_stb` | scf/STB of liquid, 14.65 psia and 60 degF | 0 to 2800 |
| `gas_specific_gravity` | air = 1 | 0.57 to 1.71 |
| `wellhead_pressure_psia` | psia | 20 to 5200, as every pressure along the pipe |
| `step_tolerance_psi` | psi | above 0, at most 1 |

A `GasLiquidPoint` holds temperature, pressure, the gas that stays dissolved per stock-tank barrel of liquid (`R`), the liquid volume factor `B`, density and viscosity of the liquid as it flows, gas-liquid surface tension, gas Z factor (0.2 to 1.6) and gas viscosity. Surface tension is 1 to 75 dyn/cm: these two ranges are wider than the gases and liquids of this use and catch another unit or quantity. The library reads them bilinearly (viscosity of the liquid in its logarithm) and does not extrapolate.

## Rules

With `q` the stock-tank liquid rate, `A` the pipe area, `T` in degR, `p` in psia and `R(T, p)` the dissolved gas:

- `v_sl = q B 5.614583 / 86400 / A`, `v_sg = q max(GLR - R, 0) Z (14.65 / p) (T / 519.67) / 86400 / A`, `v_m = v_sl + v_sg`, `lambda = v_sl / v_m`.
- Gas density `28.964 gg p / (Z 10.7316 T)`. No-slip density and viscosity weigh liquid and gas by `lambda`.
- With `v_sg = 0` the liquid holdup `H` is 1. Otherwise `Fr = v_m^2 / (g D)`, `N_lv = 1.938 v_sl (rho_l / sigma)^0.25`, `L1 = 316 lambda^0.302`, `L2 = 0.0009252 lambda^-2.4684`, `L3 = 0.10 lambda^-1.4516`, `L4 = 0.5 lambda^-6.738`.
- Pattern: segregated if `lambda < 0.01` and `Fr < L1`, or `lambda >= 0.01` and `Fr < L2`; transition if `lambda >= 0.01` and `L2 <= Fr <= L3`; intermittent if `0.01 <= lambda < 0.4` and `L3 < Fr <= L1`, or `lambda >= 0.4` and `L3 < Fr <= L4`; distributed otherwise.
- Horizontal holdup `H0 = max(a lambda^b / Fr^c, lambda)` with (a, b, c): segregated (0.98, 0.4846, 0.0868), intermittent (0.845, 0.5351, 0.0173), distributed (1.065, 0.5824, 0.0609).
- `C = max((1 - lambda) ln(d lambda^e N_lv^f Fr^g), 0)` with (d, e, f, g): segregated (0.011, -3.768, 3.539, -1.614), intermittent (2.96, 0.305, -0.4473, 0.0978); distributed `C = 0`.
- `H = H0 (1 + C (sin(1.8θ) - sin(1.8θ)^3 / 3))`, `θ` the angle from horizontal, `sin(θ) = dTVD / dMD`. In transition `H = w H_segregated + (1 - w) H_intermittent`, `w = (L3 - Fr) / (L3 - L2)`.
- Friction: `f_n` is the Darcy factor at the no-slip Reynolds number (64/Re to 2100, Colebrook above), `y = lambda / H^2`, `S = ln y / (-0.0523 + 3.182 ln y - 0.8725 ln^2 y + 0.01853 ln^4 y)`, or `ln(2.2 y - 1.2)` for `1 < y < 1.2`; `f = f_n e^S`.
- `dp/dL = (rho_h g sin(θ) / g_c + f rho_n v_m^2 / (2 g_c D)) / (1 - E_k)`, `rho_h = rho_l H + rho_g (1 - H)`, `E_k = rho_n v_m v_sg / (g_c p)`.
- Integration and the two answers in the friction transition are those of [tubing-flow](tubing-flow.md).

Dissolved gas above the produced ratio. Where `R(T, p) > GLR` the liquid cannot hold that gas: it is above its bubblepoint. All its properties are then read at the lowest pressure of the grid where `R(T, p_b) = GLR`, and the diagnostic says so. This gives the answer of a table capped at `GLR`, without the compression or the rise of viscosity of the liquid above its bubblepoint. To include them, give the capped table. If the grid holds no such pressure the call is refused.

Decisions not made by the source: the holdup is capped at 1 (the equations pass it in slow, liquid-rich flow); the later holdup factor of Payne is not applied; friction between Re 2100 and 4000 is given both ways.

## The fluid table from correlations (`gas_liquid_fluid`)

One point per pair of `temperatures_degf` and `pressures_psia`. The gas oil ratio is all the produced gas per stock-tank barrel of oil and is taken as the gas at the bubblepoint.

| Column | black_oil | heavy_oil |
| --- | --- | --- |
| Dissolved gas, volume factor, density, oil viscosity | [`fluids.oil`](pvt-oil-checked-state.md), with its limits (130-7000 psia, 100-325 degF) | [`heavy_oil.state`](heavy-oil.md) with a measured dead oil, with its limits |
| Gas Z | [McCain/Sutton and Kareem](pvt-gas-state.md) | same |
| Gas viscosity | Lee et al. (1966); pressure, temperature and molar mass held at the edge of their data when outside, marked `gas_viscosity_held_at_edge_of_lee_data` | same |
| Surface tension | the caller's, one value | same |

With water fraction fw, per stock-tank barrel of liquid: Rs = (1-fw) Rso; B = (1-fw) Bo + fw Bw; density and viscosity are the in-situ volume averages of oil and water. Water Bw, density and viscosity are the caller's and constant; gas dissolved in water is neglected; emulsion is not modelled. The produced gas-liquid ratio is (1-fw) times the gas oil ratio. Heavy oil with water is refused.

`spread` holds, for each other correlation that answers, the largest relative difference in volume factor, oil viscosity or bubblepoint. Choices are never made by the function except: Standing Pb and Rs, the live oil viscosity of `fluids.oil` (named in `correlations`), and the gas correlations above.

Check: the Rs and Bo of a black_oil point equal the printed Standing equations evaluated in the test, and Z agrees with a reference equation of state ([cases](cases/pvt-gas-low-pressure.json)).

## Outputs

`GasLiquidPressure`: the inputs, `bottom_pressure_psia` and `bottom_pressure_low_psia`, `gravity_psi`, `friction_psi`, `acceleration_psi`, `gas_length_ft`, `step_ft`, `step_error_psi`, `profile` (`GasLiquidProfilePoint`: depths, temperature, pressure, `liquid_holdup`, `flow_pattern`) and `diagnostics`: `transition_zone`, `deviated_not_checked` (some interval with `sin(θ) < 0.999`), `viscous_liquid_with_free_gas` (liquid above 50 cP where gas is free), `dissolved_gas_capped_at_ratio`, `shallower_than_measured_wells` (last vertical depth under 3890 ft).

## Rejections

| Code | When |
| --- | --- |
| `outside_measured_range` | a value outside the table of inputs; a rod string; liquid above 50 cP with gas filling more than 25 % of the pipe; `E_k` above 0.6, which is an acceleration term above 0.6 of the total gradient |
| `invalid_station` | the stations of tubing-flow, or an interval that does not go down |
| `invalid_fluid`, `incomplete_fluid_grid`, `fluid_outside_grid` (also a bubblepoint below the grid), `invalid_section`, `invalid_rate`, `invalid_tolerance`, `invalid_pressure`, `step_not_converged` | as in tubing-flow |

The upper ends, and the lower ends of rate, diameter, gas gravity and pressure, are those of the wells of the check, rounded outward. Depth and gas-liquid ratio have no lower limit: the wells start at 3890 ft and 128 scf/STB, and a shallower well is named in `diagnostics`. It is a range of single variables: a combination inside it may still have no measured well.

## Cases and acceptance

[`cases/gas-liquid-tubing.json`](cases/gas-liquid-tubing.json) holds one state of each flow pattern and one inclined, computed with `fluids` 1.3.1 (MIT), not with Wellkit. `tests/test_gas_liquid_pressure.py` compares them within 0.3 %, and checks the liquid limit against `tubing_pressure` and every rejection.

## Measured error

[`evaluation/gas_liquid_tubing.py`](../evaluation/gas_liquid_tubing.py) runs the public function on two published tables of flowing oil wells: Aziz et al. (1972), Table 1, and Chierici et al. (1974), Tables 1 and 2. They were read from a third-party transcription; the two papers were not opened here. The tables are not copied into this repository. Left out: the four wells that Aziz et al. doubt and the four annulus cases of Chierici et al. One well is refused (its calculated pressure passes 5200 psia).

The method was chosen, among Beggs and Brill, Hagedorn and Brown (charts as tabulated by Carroll, 1990), a no-slip mixture and the drift flux holdup of Woldesemayat and Ghajar (2007), on half of the wells or fields. Error of the pressure drop, with 95 % intervals by resampling whole wells (Aziz) or fields (Chierici):

| Wells | Cases / groups | Mean absolute | Median | Signed mean |
| --- | --- | --- | --- | --- |
| Held out from the choice | 37 / 27 | 10.4 % [7.0, 14.1] | 6.7 % | +3.6 % |
| All | 70 / 53 | 9.6 % [7.5, 11.9] | 7.6 % | +2.2 % |
| 20 degAPI or less | 14 / 6 | 11.6 % [4.3, 17.3] | 6.1 % | +9.5 % |
| 8 to 13 degAPI | 8 / 4 | 5.1 % [1.9, 7.9] | 5.1 % | +3.7 % |

On the held-out half, with the same fluid recipe: the drift flux holdup 10.2 % [7.3, 13.2] (not distinguishable), Hagedorn and Brown 17.5 % [12.1, 24.3], no slip 24.6 % [17.2, 34.1]. pyResToolbox 3.10.3 with its own fluid correlations: Beggs and Brill 9.1 % [6.2, 12.3] (better than this function by 1.4 points [0.3, 2.5]), Hagedorn and Brown 15.0 %, Woldesemayat and Ghajar 11.9 %. psapy 0.5 Beggs and Brill, its gradient marched here, 19.0 % on 36 of the 37.

What the numbers do not show:

- The fluid properties were correlations, assumed for Aziz et al. (gas gravity 0.75, 100 degF at the wellhead, 1.2 degF per 100 ft) and anchored to the measured bubblepoint data of Chierici et al. Your fluid table changes the error.
- The 8 to 13 degAPI wells are almost liquid columns: free gas fills at most 22 % of the pipe and only in its upper part, and friction is 27 to 285 psi of about 4500. Their small error says little about viscous gas-liquid flow.
- Every well was taken as vertical, without pump or rods. No deviated well was checked.

## Sources and decisions

- Beggs, H.D. and Brill, J.P. (1973). J. Pet. Technol. 25(5), 607-617, doi:10.2118/4007-PA. The equations are those also implemented in `fluids` (MIT).
- Aziz, K., Govier, G.W. and Fogarasi, M. (1972). J. Can. Pet. Technol. 11(3), 38-48, doi:10.2118/72-03-04.
- Chierici, G.L., Ciucci, G.M. and Sclocchi, G. (1974). J. Pet. Technol. 26(8), 927-938, doi:10.2118/4316-PA.
- Carroll, J.A. (1990). Multivariate production systems optimization, MS report, Stanford University, Table 3.1.
- Woldesemayat, M.A. and Ghajar, A.J. (2007). Int. J. Multiphase Flow 33, 347-370.
- Fluid recipe of the check: Standing (1947), Beggs and Robinson (1975), Lee, Gonzalez and Eakin (1966), Kareem et al. (2016), Baker and Swerdloff (1955).
