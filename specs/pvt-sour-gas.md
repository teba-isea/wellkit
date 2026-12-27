# Gas with carbon dioxide, hydrogen sulfide or nitrogen

## Status and scope

Contract `pvt-sour-gas/v1`, stable through `fluids.sour_gas`, its record `SourGasState` and
`wellkit.call`. It gives Z, and the volume factor, density and compressibility that follow from Z,
of one gas phase from its gravity and its CO₂, H₂S and N₂. `fluids.gas_from_gravity` covers
only dry sweet gas, and `fluids.gas_from_composition` needs a full composition with every
interaction coefficient.

Viscosity is given only inside a narrower window with CO₂ and N₂; see [Viscosity](#viscosity).

The largest set of measurements is probably the one the adjustment was fitted to, and the
independent one with H₂S is small. The errors below keep the two apart.

Out of scope: condensate dropout, water content, sulfur deposition, corrosion, hydrates, CO₂
storage and safety.

## Inputs

| Argument | Unit | Domain |
| --- | --- | --- |
| `gas_specific_gravity` | air = 1, whole gas with its CO₂, H₂S and N₂ | leaves 0.55 to 1.6 for the hydrocarbons |
| `co2_mole_fraction` | fraction | 0 to 0.545 |
| `h2s_mole_fraction` | fraction | 0 to 0.514 |
| `n2_mole_fraction` | fraction | 0 to 0.252 |
| `pressure_psia` | psia, absolute | 154 to 7026, and Ppr 0.2 to 15 |
| `temperature_f` | °F | 40 to 300, and Tpr 1.15 to 3 |
| `standard_pressure_psia`, `standard_temperature_f` | psia, °F | 14.65 and 60 unless given; standard Z is 1 |

CO₂ and H₂S together stay within 0.557, and the three gases within 0.583. No fraction has a
default: pass 0 to state that a gas is absent.

With H₂S, the compressibility rests on only six points, all from the set of measurements that is in
doubt ([Cases and acceptance](#cases-and-acceptance)).

These limits are the extremes of the measurements that the function answers, except for
pressure and CO₂, which are those of Wichert and Aziz as PetroWiki prints them (154 to 7026
psia, CO₂ below 54.4 %). They allow H₂S to 73.8 %, but there the reduced temperature of every
measurement found is below that of the Z equation.

## Rules

With A = yCO₂ + yH₂S and B = yH₂S:

1. Hydrocarbon gravity: the gravity less yᵢMᵢ/28.9647 of each of the three gases, over the
   fraction that is left.
2. Pseudocritical values of the hydrocarbon part: Sutton, as in [gas gravity](pvt-gas-gravity.md).
3. Kay's rule, by moles, joins them with those of CO₂ (304.1282 K, 7377.3 kPa), H₂S (373.1 K,
   8999 kPa) and N₂ (126.192 K, 3395.8 kPa), the constants of the
   [composition evidence](pvt-gas-composition-evidence.md).
4. Wichert and Aziz, in °R: ε = 120 (A^0.9 − A^1.6) + 15 (B^0.5 − B^4), T′ = T − ε and
   p′ = p T′/(T + B (1 − B) ε).
5. Z and its slope: [Kareem](pvt-gas-explicit-z.md) at p/p′ and T/T′.
6. Density and volume factor from the gas law with the molar mass of the whole gas, and
   compressibility 1/p − (dZ/dp)/Z.

Without CO₂, H₂S and N₂ each value is that of `gas_from_gravity`, digit for digit. The only
difference is the domain: Sutton is used down to a gravity of 0.55 because 29 gases of the
measurements, near pure methane, are below his 0.57.

## Outputs

`SourGasState` repeats the inputs and gives the hydrocarbon gravity, ε, the adjusted
pseudocritical values, the reduced state, Z, dZ/dp, the volume factor in rcf/scf and RB/scf,
the density and the compressibility.

## Rejections

`invalid_number` and `invalid_domain`, with the field, value, unit and limit. A sum of
fractions is named as the sum. `numeric_range` when a result cannot be represented.

## Cases and acceptance

[Published measurements](cases/pvt-sour-gas.json), run by `tests/test_sour_gas.py` and
`evaluation/evaluate_sour_gas.py` through the public API.

**The adjustment, and its disputed sign.** A lecture of King Saud University prints 368.64 °R and 630.44 psia for 5 %
CO₂ and 10 % H₂S, and the equation gives them. PetroWiki prints a minus sign before
B (1 − B) ε, and its example, 628.21 psia, follows it. The thesis prints 1.9 for the exponent
1.6, and the ε of both examples, 20.735 and 21.278 °R, confirm 1.6. The lecture, a thesis of Texas Tech and
a lecture of the University of Mosul print a plus sign. The measurements side with plus: above
30 % H₂S the mean absolute error of Z is 1.70 % with plus and 1.93 % with minus, on 84 points.

**The gravity.** PetroWiki also applies the adjustment to Sutton values of the total gravity.
On the same measurements that reading is 8.7 % off on average and up to 91 %, against 2.1 %
for the hydrocarbon part, so it was rejected.

**Z against the table of Wichert.** 952 points of 143 gases and temperatures. 132 of them
differ by over 0.04 from GERG-2008, in two groups:

- 110 are 0.10 ± 0.02 above it. These are typing errors in the table: the page image has the same
  digits, and one of the gases is printed again in Table 4.5 with 0.802 where this table
  has 0.902.
- 22 are far from it without an explanation. Most are 0.04 to 0.07 above, in two gases, and one is
  0.19 above. Disagreeing with another equation does not prove a measurement wrong, so they stay.

Every range below leaves out only the 110. The function answers 805 of the other 842 points:

| Gases | Points | Mean absolute | Mean | 90 % within | Extremes |
| --- | --- | --- | --- | --- | --- |
| All answered | 805 | 1.30 % | +0.47 % | 2.88 % | −22.6 to +6.4 % |
| No H₂S | 166 | 1.37 % | −0.06 % | 3.61 % | −22.6 to +4.9 % |
| H₂S to 5 % | 122 | 1.43 % | +1.04 % | 2.90 % | −2.5 to +6.4 % |
| H₂S 5 to 15 % | 226 | 0.96 % | +0.69 % | 2.08 % | −5.2 to +3.1 % |
| H₂S 15 to 30 % | 207 | 1.36 % | +0.28 % | 2.85 % | −14.8 to +4.8 % |
| H₂S 30 to 51.4 % | 84 | 1.70 % | +0.54 % | 3.63 % | −5.0 to +5.7 % |
| CO₂ 15 to 30 %, no H₂S | 26 | 0.47 % | +0.16 % | 0.70 % | −0.7 to +2.3 % |
| CO₂ 30 to 54.5 %, no H₂S | 6 | 4.32 % | −3.22 % | 22.62 % | −22.6 to +0.9 % |
| Tpr 1.15 to 1.3 | 67 | 2.30 % | +0.19 % | 4.62 % | −14.8 to +5.7 % |
| Up to 1000 psia | 177 | 1.02 % | +0.66 % | 2.17 % | −3.6 to +3.0 % |
| 1000 to 2000 psia | 138 | 1.19 % | −0.31 % | 2.80 % | −22.6 to +4.8 % |
| 2000 to 3500 psia | 194 | 1.59 % | +0.59 % | 3.24 % | −14.8 to +5.7 % |
| 3500 to 7026 psia | 296 | 1.32 % | +0.63 % | 3.04 % | −6.5 to +6.4 % |
| 40 to 100 °F | 251 | 1.79 % | +0.48 % | 3.61 % | −22.6 to +4.9 % |
| 100 to 200 °F | 419 | 1.03 % | +0.51 % | 2.28 % | −3.5 to +5.7 % |
| 200 to 300 °F | 135 | 1.21 % | +0.32 % | 2.98 % | −3.6 to +6.4 % |

Two other counts, for comparison. With the 110 typing errors, 915 points give 2.14 % and the same
extremes. Without the 22 either, 784 points give 1.17 %, 90 % within 2.68 %, and −5.0 to +6.4 %. That
last figure is flattering, because GERG-2008 chose its points. The step from 784 to 805
is 21 and not 22 because the function refuses one of the 22: 49 % H₂S at 77 °F and 3014 psia, below Tpr 1.15.

Only one gas has more than 30 % CO₂ without H₂S. Of the 842 points 36 are refused below Tpr
1.15, among them all 9 above 51.4 % H₂S, and one below Ppr 0.2.

**Z against other measurements.**

| Set | Points | Mean absolute | Extremes |
| --- | --- | --- | --- |
| Sour condensate gas, 27 to 32 % H₂S and 6 to 7 % CO₂, 250 °F | 7 | 2.24 % | −4.6 to −1.4 % |
| Very light gas, 209 °F | 7 | 1.81 % | −2.3 to −1.0 % |
| Four separate gases, H₂S to 17 % | 4 | 0.99 % | −2.4 to +0.8 % |
| Methane with 10, 20 and 40 % CO₂ | 84 | 0.83 % | −2.0 to +0.8 % |
| Methane with 10 and 20 % N₂ | 122 | 1.60 % | −2.6 to +0.1 % |
| Methane with 13, 18 and 29 % H₂S, 68 °F ([NIST ThermoML](https://trc.nist.gov/ThermoML/10.1016/j.fluid.2016.08.002.html)) | 179 | 5.93 % | −1.4 to +13.4 % |

Six more separate gases of Table 4.5 repeat points of the table of Wichert, so they are not counted.

The set with H₂S is in doubt. GERG-2008 is 4.0 % off on it, and it gives a lower Z for 13 % H₂S at
162 psia (0.917) than for 18 % at 208 psia (0.943), which cannot be. The McLeod mixtures of the
table of Wichert, methane with 6, 14 and 23 % H₂S, are met within −0.4 to +4.8 %. No other
independent set settles it, so an error of that size cannot be excluded for that binary.

A gas with 64 to 67 % CO₂ is refused. The same equations would be 1 to 6 % low on its 7 points.

**Compressibility.** Cg against the slope of the measured Z between neighbouring pressures of the two
methane sets: with CO₂, 66 points, mean absolute 1.1 %, −3.3 to +2.2 %; with N₂, 14 points, 1.4 %,
+0.3 to +2.3 %. The set with H₂S, in doubt, gives 6 points: 3.5 %, +0.4 to +5.6 %.
Each slope is a parabola through three neighbouring points at least 100 psi apart and at most 1200 psi
in all.

### Viscosity

Elsharkawy (2006), as printed in A. El-Banbi, A. Alzahabi and A. El-Maraghi (2018), *PVT Property
Correlations*, gas viscosity, method 5; the paper was not opened.

    D1 = (9.379 + 0.01607 M) T^1.5 / (209.2 + 19.26 M + T)
    D2 = 3.448 + 986.4 / T + 0.01009 M
    D3 = 2.447 - 0.224 D2
    mu = 1e-4 D1 exp(D2 rho^D3) + y_CO2 (6.4366e-3 log10 g + 6.7255e-3), cP

with T in °R, M in g/mol, rho in g/cm3 from the Z above and g the gravity of the whole gas. The book
prints `D3 = 2.447 - 0.224 A2`, read here as D2, the form of Lee, Gonzalez and Eakin. It also prints
an H₂S term, y_H2S (-3.2268e-3 log10 g + 2.1479e-3), not used because no measurement was found to
check it, and a C7+ term outside this function. There is no N₂ term.

`viscosity_outside_checked_data` names a given viscosity's pressure below 5000 psia, temperature above 300 °F or hydrocarbon gravity above 0.56 (ethane or heavier): beyond the gases below.

Window: CO₂ and N₂ to 0.10 together, no H₂S, M 16.6 to 22.31 g/mol, 100 to 340 °F, and the pressures
and temperatures of the function. With no CO₂ or N₂ it answers none: `gas_from_gravity` does.

Against methane with N₂ or CO₂ (Davani), the points at 7026 psia or less and 300 °F or less:

| Gas | Points | Elsharkawy, mean and extremes | Lee of `gas_from_gravity`, mean |
| --- | --- | --- | --- |
| 5 % N₂ | 27 | 2.5 %, −5.3 to +0.4 % | 6.8 % |
| 10 % N₂ | 27 | 3.2 %, −5.7 to +0.5 % | 7.5 % |
| 10 % CO₂ | 18 | 5.1 %, −9.3 to +2.4 % | 11.5 % |

Both methods were compared on these points, so they are not a blind test of the choice. Only one
measurement of these gases was found below 5000 psia: a gas of Carr with 15.8 % N₂, at 2012 psia and
150 °F, 0.0172 cP, where this equation gives 0.0168. In methane with 43 and 52 % CO₂ (NIST, outside
the window) it is within 7 % up to 1100 psia and up to 100 % high at high density. No open
measurement of a gas with H₂S, or of one with ethane or heavier and these impurities, was found.

The published Standing (1977) additive terms were not found in any source that could be opened, so
they are not used.

### Other methods and libraries

**Another correction.** Piper, McCain and Corredor (1993) replaces the steps 1 to 4. On the 805
points it gives 1.34 % against 1.30 %, better up to 30 % H₂S, worse above and without H₂S, and on methane with 40 %
CO₂ 4.3 % against 1.1 %. It is better in no range by enough to offer a second choice.

**pyResToolbox 3.10.3**, run in its own environment on the same points. Mean absolute errors:

| Points | Wellkit | DAK with Sutton | DAK with Piper | BNS |
| --- | --- | --- | --- | --- |
| Table of Wichert, 805 points | 1.30 % | 1.24 % | 1.34 % | 1.39 % |
| No H₂S | 1.37 % | 1.33 % | 1.67 % | 1.88 % |
| H₂S 15 to 30 % | 1.36 % | 1.41 % | 1.12 % | 1.45 % |
| H₂S 30 to 51.4 % | 1.70 % | 1.22 % | 2.19 % | 1.29 % |
| Tpr 1.15 to 1.3 | 2.30 % | 2.04 % | 2.58 % | 1.71 % |
| Collected by Elsharkawy, not repeated | 1.79 % | 1.72 % | 1.32 % | 2.62 % |
| Methane with CO₂ | 0.83 % | 0.44 % | 1.90 % | 2.74 % |
| Methane with N₂ | 1.60 % | 1.51 % | 1.04 % | 1.32 % |
| Methane with H₂S, in doubt | 5.93 % | 6.06 % | 4.70 % | 4.08 % |

It is closer above 30 % H₂S and near Tpr 1.15, where the equation for Z matters more than the
correction, and it answers below that Tpr.

**bluebonnet 0.2.2**, with its Sutton and Wichert–Aziz point and its Dranchuk–Abou-Kassem Z, is
10.6 % off on the 805 points and 26.1 % above 30 % H₂S. Its pseudocritical points are close to those
here. Its Z is not: its code multiplies A1 by A2/Tr where the published equation adds them. With
only that line corrected, the median error on every eighth point falls from 7.8 to 1.0 %; a few
points stay far off, where its solver does not converge. [The script](../evaluation/compare_fluids.py) runs both libraries on these points.

## Sources and decisions

Read:

- N. Kumar, *Compressibility Factors for Natural and Sour Reservoir Gases by Correlations and
  Cubic Equations of State*, M.S. thesis, Texas Tech University,
  [archived copy](https://web.archive.org/web/2018/https://ttu-ir.tdl.org/bitstream/handle/2346/15386/NeerajKumarMastersThesis.pdf).
  Equations and Tables 3.3 to 3.6, 4.5, 4.6 and E.1.
- PetroWiki, [Real gases](https://petrowiki.spe.org/Real_gases) and
  [Gas viscosity](https://petrowiki.spe.org/Gas_viscosity), archived copies.
- King Saud University, PGE 362,
  [lecture 6](https://faculty.ksu.edu.sa/sites/default/files/pge_362_lecture6_0.pdf), and a
  lecture of the University of Mosul on natural gas properties.
- NIST ThermoML archive: [CH₄ and CO₂](https://trc.nist.gov/ThermoML/10.1021/acs.jced.8b00433.html),
  [CH₄ and N₂](https://trc.nist.gov/ThermoML/10.1016/j.jct.2005.10.004.html),
  [CH₄ and H₂S](https://trc.nist.gov/ThermoML/10.1016/j.fluid.2016.08.002.html), and viscosity
  of CH₄ and CO₂ ([one](https://trc.nist.gov/ThermoML/10.1021/je500083n.html),
  [two](https://trc.nist.gov/ThermoML/10.1016/j.jct.2015.03.007.html)).
- E. Davani, Ph.D. dissertation, Texas A&M University (2011),
  [Tables 3.1, 3.3 and 3.5](https://oaktrust.library.tamu.edu/bitstream/handle/1969.1/ETD-TAMU-2011-12-10309/DAVANI-DISSERTATION.pdf).

Not read, behind a paywall or not reached: Wichert and Aziz (1972), the thesis of Wichert
(1970), Sutton (1985), Piper, McCain and Corredor (1993), Carr, Kobayashi and Burrows (1954), Elsharkawy (2006).

Decisions of this project: the plus sign, the hydrocarbon part, the screen of 0.04, the limits of
the state and of the viscosity.
