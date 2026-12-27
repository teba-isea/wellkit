# Heavy oil with gas from measurements

## Status and scope

`wellkit.heavy_oil`, stable in Python and `wellkit.call`. From a measured dead oil viscosity and a measured solution gas-oil ratio it gives the viscosity, volume factor and density of an oil of 6 to 22.3 degAPI with that gas. Up to 16.5 degAPI it also estimates the bubblepoint or the gas from a correlation the caller names. Not covered: an estimate with no dead viscosity, foamy oil, emulsions, shear-dependent viscosity, asphaltene precipitation and any claim for a particular field.

## Inputs

| Field | Unit | Domain |
| --- | --- | --- |
| `stock_tank_api` | degAPI | 6 to 22.3 |
| `temperature_f` | degF | by gravity class, below |
| `dead_oil_viscosity_cp` | cP at `temperature_f`, atmospheric | by gravity class |
| `solution_gor_scf_stb` | scf/STB, the gas at the bubblepoint | 0 to the class maximum |
| `gas_specific_gravity` | air = 1 | 0.55 to 1.52 |
| `pressure_psia`, `bubblepoint_pressure_psia` | psia | both or neither; 14.65 to the class maximum; at most 2000 above the bubblepoint; Rs at most 0.4 times the bubblepoint |
| `compressibility_per_psi` | 1/psi | 0 to 0.00005, at or above a given bubblepoint |
| `solubility_correlation` | name | `valko_mccain_2003` or none; see below |

| Gravity class, degAPI | degF | Dead viscosity, cP | Rs, scf/STB | Pressure to, psia |
| --- | --- | --- | --- | --- |
| up to 10 | 65.4 to 428 | 7.1 to 113,977 | 487 | 5400 |
| above 10 to 16.5 | 68.5 to 347 | 8.6 to 7600 | 587 | 4300 |
| above 16.5 to 22.3 | 131.4 to 268.7 | 7.7 to 161.3 | 770 | 3725 |

The compressibility limit is above the largest of De Ghetto's oils, 42.9e-6 1/psi. The measured oils hold at most 0.37 scf/STB per psi of bubblepoint.

These are the extremes of the measurements used, each variable alone; a point inside all of them need not be near a measured oil.

To move a dead viscosity to another temperature use [viscosity](viscosity.md). With diluent, blend the dead oil first ([diluent](diluent.md)), give the blend gravity, and give the gas per barrel of blend, which is the crude's Rs times its volume share when no gas enters with the diluent. That chain, blend rule then gas, was not evaluated: the errors in the result are not its errors.

## Equations

    a = 1 / (1 + (Rs / 344.198)^0.855344)
    b = 0.382323 + 0.617677 / (1 + (Rs / 567.953)^0.819326)
    mu_b = a dead^b                                             Bergman and Sutton (2007), eqs. 4 to 6
    mu = mu_b (p / Pb)^m, m = 2.6 p^1.187 exp(-11.513 - 8.98e-5 p)      Vazquez and Beggs, p above Pb
    Rs = Rsb p / Pb                                             p below Pb
    rho = McCain-Hill density at min(p, Pb) and T               McCain and Hill (1995), pressures given
    Bo = (62.368 go + 0.01357 Rs g) / rho                       mass balance
    Bo = 1 + 5.53e-7 Rs (T - 60) + 0.000181 Rs / go + 0.000449 (T - 60) / go
         + 0.000206 Rs g / go                                   Al-Shammasi (1999), no pressures
    rho = (62.368 go + 0.01357 Rs g) / Bo, lbm/ft3              mass balance

with `go = 141.5 / (131.5 + API)`, `g` the gas gravity, T in degF, p in psia and mu in cP. The McCain-Hill density equations are in [oil density](pvt-oil-density.md). Above Pb, `Bo` is multiplied by `exp(-co (p - Pb))`, and the density divided by it, only when you give `co`; without it the compression (0.65 % of density over 1450 psi in the dead bitumens of Motahhari) is left out, as in the evaluation.

`Rs` proportional to pressure is a Henry's law form chosen here on measurements. It is not a published correlation for this oil.

## Choice of methods

Rules were written before the second set of oils was computed. Each oil is either a choosing oil or a confirmation oil. The error of an oil is the mean absolute percent error of its points; the figures are medians and means over oils. Methods were chosen on oils up to 16.5 degAPI.

Viscosity with gas, from the measured dead oil, above the bubblepoint with the Vazquez-Beggs step:

| Method | Choosing: 23 oils, 105 points | Confirmation: 21 oils, 72 points |
| --- | --- | --- |
| Gas ignored | 141.6 / 193.7 | 117.3 / 265.0 |
| Beggs-Robinson (1975) | 34.7 / 34.0 | 25.6 / 29.4 |
| Kartoatmodjo-Schmidt (1991) | 9.1 / 27.4 | 11.8 / 26.1 |
| **Bergman-Sutton (2007)** | **9.1 / 20.4** | **11.3 / 16.9** |

Gas left below the bubblepoint, median percent: proportional to pressure 13.7 (2 oils) and 9.6 (1 oil); `(p/Pb)^1.2048` 24.5 and 22.6; Velarde 23.3 and 16.9.

Volume factor and density, median percent over oils up to 16.5 degAPI:

| Method | Choosing Bo (19), density (17) | Confirmation Bo (22), density (15) |
| --- | --- | --- |
| **Al-Shammasi** | **1.2, 1.2** | 1.3, 1.6 |
| McCain-Hill | 1.0, 1.9 | 1.0, 1.0 |
| Standing | 1.5, 1.4 | 1.7, 1.8 |

One Bo gives both outputs, so the two were judged together. Al-Shammasi was chosen on the choosing oils; McCain-Hill was as good or better on confirmation. Before release McCain-Hill became the method whenever pressures are given, a change decided after seeing the confirmation oils, so its errors are not a blind test. Without a pressure McCain-Hill cannot be evaluated and Al-Shammasi remains.

After the confirmation run the stated errors gained points that had no part in any choice: live points near 68 degF, whose dead viscosity is read from a two-point [viscosity](viscosity.md) line, reservoir-pressure viscosities of De Ghetto and of Mexican sample 3. They also showed that the Vazquez-Beggs step is within a median 5 % up to 2000 psi above the bubblepoint and 21 to 32 % beyond, so the function refuses beyond.

`compare choose` and `compare confirm` of [`evaluate_heavy_oil.py`](../evaluation/evaluate_heavy_oil.py) reproduce the tables of this section.

## Measured error

`viscosity_error` and `volume_factor_error` give the row of the case asked for: gravity class, temperature up to or above 160 degF, gas up to or above 150 scf/STB. Each row counts all oils; `held_out` counts the confirmation oils. Percent.

Viscosity with gas, saturated or above the bubblepoint:

| degAPI | degF | scf/STB | Oils | Points | Median | Worst oil | Held-out oils, median |
| --- | --- | --- | --- | --- | --- | --- | --- |
| up to 10 | up to 160 | up to 150 | 4 | 32 | 8.1 | 13.7 | 3, 9.7 |
| up to 10 | up to 160 | above 150 | 3 | 6 | 17.8 | 38.3 | 1, 1.8 |
| up to 10 | above 160 | up to 150 | 16 | 64 | 8.8 | 39.4 | 10, 9.5 |
| up to 10 | above 160 | above 150 | 2 | 3 | 32.6 | 33.6 | 1, 31.6 |
| 10 to 16.5 | up to 160 | up to 150 | 3 | 24 | 16.5 | 17.2 | 0 |
| 10 to 16.5 | up to 160 | above 150 | 6 | 11 | 10.9 | 29.1 | 4, 13.4 |
| 10 to 16.5 | above 160 | up to 150 | 12 | 66 | 27.3 | 82.8 | 4, 27.3 |
| 10 to 16.5 | above 160 | above 150 | 5 | 7 | 13.9 | 16.0 | 1, 13.9 |
| 16.5 to 22.3 | up to 160 | up to 150 | 3 | 6 | 6.1 | 22.8 | 2, 3.6 |
| 16.5 to 22.3 | up to 160 | above 150 | 3 | 5 | 15.1 | 34.0 | 1, 15.1 |
| 16.5 to 22.3 | above 160 | up to 150 | 12 | 14 | 11.3 | 32.1 | 7, 10.5 |
| 16.5 to 22.3 | above 160 | above 150 | 10 | 16 | 16.4 | 53.7 | 4, 12.9 |

Below the bubblepoint, pooled: viscosity 3 oils, 25 points, median 6.8, worst oil 101.6 (held out 1 oil, 6.8); gas left 3 oils, median 9.6, worst 18.9 (held out 1, 9.6).

Volume factor and density with pressures given (McCain-Hill):

| degAPI | degF | scf/STB | Oils | Points | Median | Worst oil | Held-out oils, median |
| --- | --- | --- | --- | --- | --- | --- | --- |
| up to 10 | up to 160 | up to 150 | 2 | 12 | 1.0 | 1.2 | 2, 1.0 |
| up to 10 | up to 160 | above 150 | 3 | 3 | 0.5 | 1.4 | 1, 1.4 |
| up to 10 | above 160 | up to 150 | 11 | 43 | 0.9 | 2.9 | 7, 0.8 |
| up to 10 | above 160 | above 150 | 3 | 3 | 0.3 | 2.6 | 1, 0.3 |
| 10 to 16.5 | up to 160 | up to 150 | 3 | 24 | 0.2 | 0.3 | 0 |
| 10 to 16.5 | up to 160 | above 150 | 6 | 6 | 1.7 | 3.1 | 4, 1.7 |
| 10 to 16.5 | above 160 | up to 150 | 16 | 78 | 0.7 | 2.0 | 8, 0.8 |
| 10 to 16.5 | above 160 | above 150 | 23 | 29 | 1.9 | 8.8 | 10, 1.7 |
| 16.5 to 22.3 | up to 160 | up to 150 | 3 | 3 | 0.7 | 1.0 | 2, 0.8 |
| 16.5 to 22.3 | up to 160 | above 150 | 3 | 3 | 1.0 | 2.7 | 1, 0.9 |
| 16.5 to 22.3 | above 160 | up to 150 | 11 | 11 | 0.4 | 1.2 | 7, 0.3 |
| 16.5 to 22.3 | above 160 | above 150 | 25 | 26 | 2.3 | 5.2 | 12, 2.4 |

Without pressures (Al-Shammasi):

| degAPI | degF | scf/STB | Oils | Points | Median | Worst oil | Held-out oils, median |
| --- | --- | --- | --- | --- | --- | --- | --- |
| up to 10 | up to 160 | up to 150 | 2 | 12 | 1.8 | 2.1 | 2, 1.8 |
| up to 10 | up to 160 | above 150 | 3 | 3 | 1.3 | 3.7 | 1, 3.7 |
| up to 10 | above 160 | up to 150 | 11 | 43 | 3.0 | 6.2 | 7, 2.7 |
| up to 10 | above 160 | above 150 | 3 | 3 | 1.6 | 1.7 | 1, 1.7 |
| 10 to 16.5 | up to 160 | up to 150 | 3 | 24 | 0.6 | 0.8 | 0 |
| 10 to 16.5 | up to 160 | above 150 | 6 | 6 | 0.5 | 2.3 | 4, 0.8 |
| 10 to 16.5 | above 160 | up to 150 | 16 | 78 | 1.0 | 2.2 | 8, 1.0 |
| 10 to 16.5 | above 160 | above 150 | 23 | 29 | 1.3 | 6.1 | 10, 1.6 |
| 16.5 to 22.3 | up to 160 | up to 150 | 3 | 3 | 2.8 | 3.1 | 2, 1.6 |
| 16.5 to 22.3 | up to 160 | above 150 | 3 | 3 | 3.8 | 6.2 | 1, 3.8 |
| 16.5 to 22.3 | above 160 | up to 150 | 11 | 11 | 2.1 | 3.7 | 7, 2.1 |
| 16.5 to 22.3 | above 160 | above 150 | 25 | 26 | 1.2 | 6.5 | 12, 1.1 |

The errors are not bounds. They do not include the error of your dead viscosity, gas ratio or bubblepoint.

## Bubblepoint and gas from a correlation

`solubility` and `state(solubility_correlation=...)`, for oils of 6 to 16.5 degAPI. The correlation is Valko and McCain (2003), as printed in El-Banbi, Alzahabi and El-Maraghi (2018), PVT Property Correlations; the paper was not opened.

    z = sum over i of (c0 + c1 x_i + c2 x_i^2 + c3 x_i^3),  x = (ln Rs, API, g, T)
    Pb = exp(7.475 + 0.713 z + 0.0075 z^2), psia

The coefficients are those of [oil density](pvt-oil-density.md)'s comparison, in `_kernels/heavy_oil.py`. The gas at a pressure is the Rs that gives that Pb, found by bisection. With the gas estimated and a given bubblepoint or pressure, the state is that of an oil saturated there, unless both pressures are given.

A value the caller measured is never replaced: the correlation supplies only a missing gas or bubblepoint and is refused (`invalid_option`) when both are given. An estimate is refused (`outside_measured_error`) outside 6 to 16.5 degAPI, 147.9 to 269.6 degF, gas gravity 0.675 to 1.491, 17.31 to 586.67 scf/STB and 208.86 to 4021.96 psia, the extremes of the oils below. With both values measured, `solubility` compares them within 5 to 30 degAPI, 40 to 450 degF, gas gravity 0.55 to 2 and 1.1 to 5000 scf/STB, and lists what lies outside the checked oils.

Choice. Six equations on 57 oils (De Ghetto and Mexican rows of the case file), choosing on the choosing half. Median / mean absolute percent, bubblepoint:

| Equation | Choosing, 28 oils | Confirmation, 29 oils |
| --- | --- | --- |
| Standing (1947) | 14.4 / 18.4 | 19.0 / 21.1 |
| De Ghetto et al. (1995) | 11.3 / 16.7 | 10.7 / 17.4 |
| Vazquez-Beggs (1980) | 26.8 / 25.2 | 22.0 / 27.2 |
| Al-Shammasi (1999) | 14.2 / 16.0 | 15.0 / 19.4 |
| Al-Marhoun (1988) | 14.8 / 18.5 | 18.2 / 23.1 |
| **Valko-McCain (2003)** | **11.8 / 14.1** | 12.3 / 18.4 |

De Ghetto and Valko-McCain are tied by median. Valko-McCain was taken for its lower mean and because De Ghetto's equation was fitted on half of these oils: on the choosing Mexican oils, which it was not, it gave 19.1 against 13.5. El-Banbi prints 0.00169 for the API term of De Ghetto's extra-heavy equation and 0.01694 in its inverse; the second fits and was used.

Errors of the chosen equation (percent, over oils; `held_out` are the confirmation oils) and the measured over computed value at the first and ninth tenth:

| degAPI | Quantity | Oils | Median | Worst | Held-out oils, median | 8 in 10 |
| --- | --- | --- | --- | --- | --- | --- |
| up to 10 | bubblepoint | 15 | 11.9 | 38.2 | 7, 12.3 | 1.00 to 1.45 |
| above 10 | bubblepoint | 42 | 13.0 | 75.6 | 22, 13.5 | 0.78 to 1.41 |
| up to 10 | gas | 15 | 15.8 | 83.8 | 7, 18.4 | 0.66 to 0.99 |
| above 10 | gas | 42 | 15.9 | 432.3 | 22, 15.9 | 0.63 to 1.34 |

At up to 10 degAPI the gas range lies wholly below the estimate, so the viscosity range runs from the estimate upwards. The viscosity range always contains the value: it is taken over both ends of the estimate's range, the value itself and, above and below the bubblepoint, the bubblepoint equal to the pressure, where the viscosity is lowest. A computed gas or bubblepoint outside the checked oils is named in `outside_checked_data` (`solubility_outside_checked_data` in `state`) and has no range. The range is over all the oils, so it is not a tested prediction interval. The viscosity range covers only this uncertainty, not the error of the viscosity method.

Bitumen saturated with one gas (methane in Coates) or with the gases of Motahhari, 8 oils and saturation states down to 68 degF, is far off for every equation tried: median gas error 48 to 79 %, Valko-McCain 59 %. That is why an estimate is refused for gas lighter than 0.675 and below 147.9 degF. `evaluate_heavy_oil.py solubility choose` and `solubility confirm` reproduce these comparisons.

## Methane in bitumen

`correlation="coates_2005_methane_bitumen"`, also in `state(solubility_correlation=...)`. This is an empirical fit, not a published law used as published.

    s = -0.018931 - 0.085048 P + 827.26 P/T - 635.26 (P/T)^2

s is standard m3 of methane per m3 of bitumen (1 m3/m3 = 5.614583 scf/STB), P is MPa absolute and T is K. The bubblepoint is the P that gives the measured s, found by bisection. The equation does not use the gravity of the oil or of the gas.

**The second constant.** The form is that of Mehrotra and Svrcek (1982) and the four constants are those printed in Table 1 of Coates, Pierce and Fung (2005). The 1982 paper was not opened and no second print of the constants was found. The second constant appears to be misprinted: -0.85048, ten times larger, reproduces the values that report computes itself (its Figure 10) and its statement that the law reads about 30 percent low, and fits the 1982 Athabasca data within 6 percent, where the printed constant reads 34 percent high. That is an inference, not a reading of the original. With -0.85048 (and the gas taken from 0 to 60 degF) the law reads about a third low on the modern bitumens below. The printed constants are kept because they are closer on those, which has no physical basis: do not extrapolate them.

It is refused (`outside_measured_error`) outside 7 to 10 degAPI, 80 to 500 degF, gas gravity 0.55 to 0.60 and 60 to 1500 psia. Only oils of 7.2 to 8.4 degAPI, pure methane and pressures up to 1418 psia were measured: `outside_checked_data` names an input beyond them. Ethane and CO2 dissolve more than methane (WC-B-B3 held about five times more ethane than the fit gives for methane), so with them the fit reads low in gas and high in bubblepoint. Gas above 0.56 is named and above 0.60 refused.

**Choice.** Laws with no constant fitted here, on the points of [`cases/methane-solubility.json`](cases/methane-solubility.json), whole oils apart: chosen on MacKay River and JACOS, reported on Surmont and Christina Lake. Athabasca (the 1982 data, weight percent of at least 0.5 as tabulated by Richardson) and WC-B-B3 (Richardson's own measurement) were not used to choose, because Richardson's Henry law was fitted to them. Mean absolute percent of the gas dissolved, per oil and then over oils:

| Law | Choosing | Reporting | Athabasca and WC-B-B3 |
| --- | --- | --- | --- |
| **This fit** | **8.0** | 11.1 | 28.1 |
| Mehrotra-Svrcek with -0.85048 | 35.7 | 37.8 | 13.4 |
| Richardson (2017), Henry law on the 1982 data | 28.1 | 29.8 | 10.7 |
| Richardson (2017), Henry law on all data | 25.1 | 26.5 | 8.8 |
| Standing (1947) | 41.2 | 46.1 | 17.8 |
| Al-Shammasi (1999) | 38.6 | 45.5 | 17.6 |
| Valko-McCain (2003) | 48.9 | 57.4 | 20.2 |

**Error, oil by oil.** One value for each bitumen, percent; bias is computed over measured minus one:

| Bitumen | Gas, bias | Bubblepoint, bias |
| --- | --- | --- |
| Athabasca | +34 | -25 |
| WC-B-B3 | +23 | -17 |
| Surmont | -14 | +17 |
| JACOS | -5 | +6 |
| MacKay River | 0 | +1 |
| Christina Lake | +5 | -4 |

| Quantity | Median over oils, mean absolute | Worst oil | Held-out oils, median | Lowest to highest oil, measured over computed |
| --- | --- | --- | --- | --- |
| bubblepoint | 14.0 | 25.0 | 12.5 | 0.88 to 1.34 |
| gas | 12.1 | 33.5 | 11.1 | 0.75 to 1.14 |

The range of a result is that span of six oils (each oil's median ratio). It is not a coverage for a point or for a new oil: take a new oil to be uncertain by 25 percent in gas and 30 percent in bubblepoint or more, and use a measured value.

**Orinoco live oils.** Gas is the fit's error against each published value; none enters the errors above.

| Sample | Read | degAPI, degF | Gas | Fit, gas and bubblepoint |
| --- | --- | --- | --- | --- |
| Recombined, Sci. Rep. (2018) | opened | not reported, 130 | 11 % CO2 | -21 and +26 |
| MPE3, ACS Omega (2022) | opened | not reported, 129 | 13 % CO2 | -22 and +28 |
| Junin, Li et al. (2021) | second hand | 7.2, 114 | unknown | +1 and -1 |
| Carabobo, Li et al. (2021) | second hand | 7.8, 128 | unknown | -23 and +30 |
| Hamaca average | second hand | 9, 125 | unknown | -1 and +1 |
| Cerro Negro, SPE 39031 | second hand | 8, 133 | unknown | -16 and +19 |

The two opened samples are laboratory recombinations whose CO2 puts them outside the gas window; they show the direction. The others are search excerpts whose sources were not opened, and excerpts of Cerro Negro disagree.

**One measurement.** Scaling the fit by one measured gas ratio near 122 degF and 580 psia did not improve it on the four bitumens first used (mean 10.2 percent before, 10.8 after). One ratio is therefore a test of the oil, not a calibration: a difference above about 15 percent says the fit does not suit it. `evaluate_heavy_oil.py methane` reproduces these numbers.

## Limits of the evidence

- The extra-heavy live oils at low gas ratios are two Athabasca bitumens with methane, one Peace River bitumen and one heavy oil with synthetic gas mixtures, their condensate blends and one more bitumen with methane. Blends of one oil are counted as separate oils in the table but are not independent.
- Between 10 and 16.5 degAPI, up to 160 degF and up to 150 scf/STB the only oil is one heavy oil and its two blends, all used to choose.
- Bergman and Sutton's paper cites De Ghetto's data, so those oils may not be independent of that correlation.
- The Motahhari live oils were saturated near 68 degF at 2100 kPa. Their bubblepoint at higher temperature was not measured and is taken as that value. Their gas holds much CO2 (WC-HO-S1) or heavier hydrocarbons; the gas-oil ratio is converted here from the measured mass fraction.
- The volume factor of a bitumen with gas has no direct measurement below 160 degF: densities and De Ghetto's values stand in.
- No Venezuelan oil is among the live oils of the Valko-McCain errors; the methane fit has only the Orinoco values of its section.

## Rejections

`invalid_gravity`, `invalid_temperature`, `invalid_viscosity`, `invalid_fluid` (gas-oil ratio), `invalid_gas_gravity`, `invalid_pressure`, `invalid_number`, `invalid_option` (one pressure without the other, an unknown correlation, or a correlation with nothing to estimate), `outside_measured_error` and `unused_compressibility`.

## Cases and sources

[`cases/heavy-oil.json`](cases/heavy-oil.json) holds every measurement used, transcribed from:

- H. R. Motahhari (2013), PhD thesis, University of Calgary, Tables 3.1, 3.6 and E.1 to E.29, [PDF](https://www.ucalgary.ca/ENCH/AER/theses/2013%20PhD%20Thesis%20Hamed%20reza%20Motahhari.pdf). Its list of tables calls E.6 a WC-B-B1 condensate; it is read here as the solvent WC-C-B1.
- R. Coates, G. Pierce and H. Fung (2005), Impact of Methane Loss on Bitumen Viscosity, Alberta Research Council, Tables 4 to 9, [report](https://open.alberta.ca/dataset/db5e04f8-5ee4-4918-8c48-a7598ab1b131/resource/4494d93e-5101-426a-86c5-c0bf7af77a5f/download/viscosity-study-report.pdf). The column marked undersaturated holds the gas of the 1500 kPa state at 150 degC.
- [Condensate and live bitumen measurements (2024)](https://pmc.ncbi.nlm.nih.gov/articles/PMC11137701/), Table 4 and the methane viscosities.
- M. A. K. Amat Jupri (2013), dissertation, Universiti Teknologi PETRONAS, Table 6, a reprint of De Ghetto, Paone and Villa's samples, [PDF](https://utpedia.utp.edu.my/id/eprint/10724/1/Final%20Final%20Report%20%28FYP%20II%29.pdf).
- Y. L. González Maya (2014), master's thesis, UNAM, Tables A.1, A.2, A.3, A.5, A.7 and A.8, [PDF](https://tesiunamdocumentos.dgb.unam.mx/ptd2014/febrero/0709375/0709375.pdf).

Methane points: W. D. L. Richardson (2017), M. Kariznovi (2013), M. A. Khan (2023), M. Zirrahi and A. Haddadnia (2023), theses of the University of Calgary, and Coates; the case file gives tables and links.

Equations: Bergman and Sutton (2007), SPE 110195; Al-Shammasi (1999), not opened, its form taken from copies that agree (A. El-Banbi, A. Alzahabi and A. El-Maraghi (2018), PVT Property Correlations); Vazquez-Beggs as in McCain (1991) equations 18 and 19.
