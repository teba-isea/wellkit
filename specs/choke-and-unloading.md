# Critical choke flow and minimum gas rate to lift liquids

## Status and scope

`wellkit.tubing.critical_flow_choke` and `wellkit.tubing.minimum_unloading_rate`. Both are screening estimates.

## Choke

Gas and liquid through a choke at critical flow, in the form of Gilbert (1954):

q = Pwh S^m / (C R^n), Pwh in psig, q total liquid in STB/d, R producing gas-liquid ratio in scf/STB, S choke size in 64ths of an inch.

| correlation | C | n | m |
| --- | --- | --- | --- |
| gilbert_1954 | 10.0 | 0.546 | 1.89 |
| ros_1960 | 17.4 | 0.5 | 2.00 |
| baxendell_1958 | 9.56 | 0.546 | 1.93 |
| achong_1961 | 3.82 | 0.65 | 1.88 |

Gilbert's C = 10 with R in scf/STB is his 435 with R in Mscf/STB (435 = C 1000^n). Coefficients read from Safar Beiranvand and others (2012), [Mechanical Sciences 3, 43-47](https://ms.copernicus.org/articles/3/43/2012/ms-3-43-2012.pdf), Table 1 and equations 1-2, which give the same values as 1/C; the originals were not opened. The same paper gives the critical condition, downstream over upstream pressure 0.588 or less. The function takes psia and subtracts 14.65.

### Measured error

Dabiri and others (2024), [Scientific Reports 14](https://doi.org/10.1038/s41598-024-54010-2) (CC BY 4.0), supplementary table: 565 rows, 485 distinct (pressure, ratio, size, rate). Its authors did not measure them: they compiled them from eight earlier papers (their references 12, 20 and 23 to 28), which were not opened; wells are not named. None of the four correlations here was fitted to them, as all four are older than those papers; several of the eight fitted newer correlations of their own. Wellkit fitted no coefficient.

The paper heads the pressure range of its sources `psia` (Table 2) and its statistics `psi` (Table 3), while the correlations take psig (Safar Beiranvand). The figures below read the table as psia, as Table 2 says, and subtract 14.65:

| correlation | mean absolute | median absolute | 9 in 10 within | median with sign |
| --- | --- | --- | --- | --- |
| gilbert_1954 | 23.4 % | 21.2 % | 35.8 % | -18.2 % |
| ros_1960 | 21.1 % | 14.5 % | 47.5 % | -1.9 % |
| baxendell_1958 | 20.0 % | 12.2 % | 44.6 % | +0.2 % |
| achong_1961 | 20.1 % | 10.7 % | 49.1 % | +5.3 % |

Read as psig instead, the mean errors are 22.7, 21.1, 20.3 and 21.6 %. Limits: the table names no wells (no interval by wells) and does not say each test was at critical flow. Only 14 tests are under 1000 STB/d, where the correlations read 43-92 % high in the middle (48-100 % read as psig): there the result gives no error figure and is marked `low_rate_tests_read_much_higher`. An alternative outside 205-25878 STB/d is marked `alternative_outside_tested_rates`. The window is the table's: 16-80 64ths (4 tests at 16), 50-4045 psia, 36-5707 scf/STB, 205-25878 STB/d. No viscous or extra-heavy oil is known to be in it.

## Minimum gas rate

Turner, Hubbard and Dukler (1969), J. Pet. Technol. 21, 1475: the gas velocity must exceed that of the largest drop falling in it.

v = K sigma^0.25 (rho_l - rho_g)^0.25 / rho_g^0.5 (ft/s; sigma dyn/cm; densities lbm/ft3)

K = 1.593 from Weber number 30 and drag coefficient 0.44; `turner_1969` multiplies it by 1.2, `coleman_1991` (J. Pet. Technol. 43, 329) does not. q = p v A / (z T) x 519.67/14.65 x 86400 (scf/d). rho_g = 28.964 gravity p / (z 10.7316 T), z as in [gas by gravity](pvt-gas-state.md).

Neither paper was opened. Opened: an [open-access 2024 review](https://pmc.ncbi.nlm.nih.gov/articles/PMC11465381/) that reports the 1.2 factor and Coleman's finding at low pressure. K is rederived in the test from the force balance. No error was measured: no open table of loaded and unloaded wells was obtained. The model is for vertical tubing and water or condensate, not viscous oil.

The tubing diameter must be 0.5 to 13 in; a value that reads as millimetres is refused saying so.

## Rejections

`invalid_option` (unknown name; both or neither of rate and pressure), `outside_measured_range` (choke window; flow not critical), `invalid_fluid`, `invalid_pressure`, `invalid_number`, `invalid_rate`, `invalid_temperature`, and the gas refusals of `fluids.gas_from_gravity`.

## Cases

[Cases](cases/choke-and-unloading.json), [tests](../tests/test_choke_and_unloading.py).
