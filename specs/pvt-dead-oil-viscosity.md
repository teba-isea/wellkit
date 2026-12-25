# Dead-oil viscosity

## Status and scope

Contract `pvt-dead-oil-viscosity/v1`, stable through `wellkit.fluids.oil_dead_viscosity` and
`wellkit.call`. It gives the viscosity of tank oil without gas from its gravity and temperature,
with the equation of Beggs and Robinson (1975). This page also holds the evidence for the stable
option `dead_oil_viscosity_cp` of [`fluids.oil`](pvt-oil-checked-state.md#dead-oil-viscosity-from-the-caller).

Not covered: oil below 16 °API (see [heavy oil](../preview/docs/heavy-oil.md)), dissolved gas, water,
emulsions, diluent, wax, and oil that does not flow as a Newtonian liquid.

## Sources

Opened:

- pengtools, [Beggs and Robinson](https://wiki.pengtools.com/index.php?title=Beggs_and_Robinson_correlation),
  web page and equation images: the equations and a worked case, credited to Beggs (1987),
  Petroleum Engineering Handbook, chapter 22.
- A. El-Banbi, A. Alzahabi and A. El-Maraghi (2018), PVT Property Correlations, in the
  [public course archive](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_24A/P324_24A_Web_Reference/Refs_PVT_%28v20230618%29.zip):
  equation and data ranges. The table prints no limit on viscosity.
- D. F. Bergman and R. P. Sutton (2007), SPE 110195, Table 1, page image, same archive: 2073
  points of live oil, average error −1.83 %, standard deviation 27.25 %, and "na" as the range of
  dead and live viscosity.
- S&P Global, [Harmony documentation](https://www.ihsenergy.ca/support/documentation_ca/Harmony_Enterprise/latest/content/html_files/ref_materials/calculations/oil_correlations.htm):
  equation, 460 points of dead oil, and the note that it overstates viscosity below 100 to 150 °F.
- M. A. K. Amat Jupri (2013), dissertation, Universiti Teknologi PETRONAS,
  [PDF](https://utpedia.utp.edu.my/id/eprint/10724/1/Final%20Final%20Report%20%28FYP%20II%29.pdf),
  Table 6: the 195 laboratory samples of De Ghetto.

Not opened, because no open lawful copy was found: Beggs and Robinson (1975), Beggs (1987) and
De Ghetto, Paone and Villa (1995). The equation rests on copies that agree, which shows careful
copying and not that the original is right.

## Equation and units

```text
mu_dead = 10^X - 1        X = 10^(3.0324 - 0.02023*API) * T^-1.163
```

T in °F, tank gravity in °API, viscosity in cP, logarithms of base 10. The domain is that of the
data: 70 to 295 °F and 16 to 58 °API, both ends included. Outside it the call is refused.

`correlation` has no default and one value, `"beggs_robinson_1975"`. The name stays because a dead
viscosity without its correlation cannot be judged.

## Published case

22 °API, 137 °F and 90 scf/STB. The page prints 17.44 cP for the dead oil and 8.24 cP at the
bubblepoint. The public API gives 17.4378 and 8.2378. The tolerance is 0.005 cP, half of the last
printed digit. The second value checks `oil` with a dead viscosity from the caller.

## Measured error

Percent, calculated minus measured over measured. The samples are the 138 of De Ghetto from
16.5 to under 45 °API, at 70 to 295 °F. They were published twenty years after the
equation. [The case file](cases/pvt-dead-oil-viscosity.json) holds them and
[the script](../evaluation/evaluate_dead_oil.py) computes every number through `wellkit.call`.

| Dead oil | Samples | Mean | Mean absolute | Lowest, highest |
| --- | --- | --- | --- | --- |
| All | 138 | −7.0 | 45.6 | −76.6, +522.5 |
| 16.5 to 22.3 °API | 29 | −60.0 | 60.0 | −76.6, −9.3 |
| 22.3 to 31.1 °API | 33 | +28.0 | 69.8 | |
| 31.1 to 45 °API | 76 | −2.1 | 29.6 | |
| 70 to 131 °F | 13 | +68.4 | 124.1 | |
| 131 to 176 °F | 47 | −2.3 | 43.9 | |
| 176 to 295 °F | 78 | −22.4 | 33.5 | −76.6, +70.4 |

The standard deviation over all is 76.9 %. A measured value at the right temperature is better than
any of these.

### Viscosity with gas from a measured dead oil

`fluids.oil` was given the measured dead viscosity and Rs of the same samples. Nine get no viscosity: outside
its domain or outside the data of Beggs–Robinson. The table is the error at the bubblepoint.

| Measured dead oil | Samples | Mean |
| --- | --- | --- |
| Up to 2 cP | 58 | +4.7 |
| 2 to 5 cP | 28 | −19.7 |
| 5 to 10 cP | 5 | −22.3 |
| 10 to 20 cP | 14 | −18.6 |
| 20 to 50 cP | 18 | −30.1 |
| 50 to 200 cP | 6 | −37.7 |

Up to 20 cP (105 samples) the mean is −6.2, the mean absolute 22.8 and the standard deviation 41.2.
Above 20 cP all 24 samples read low: mean −32.0, standard deviation 16.5, from −68.7 to −1.2.

### The code `viscous_oil_may_read_low`

`OilState.diagnostics` holds this code when a viscosity with gas is returned and the dead oil,
measured or correlated, is above 20 cP. It applies at every pressure, because the value above the
bubblepoint starts from the one at the bubblepoint. It changes no number.

The rule reads the dead oil the call uses, so a correlated one can trigger it, also in a call
without the option. On the same samples:

| Dead oil used | Marked | Read low | Mean | Lowest, highest |
| --- | --- | --- | --- | --- |
| Measured | 24 | 24 | −32.0 | −68.7, −1.2 |
| Ng–Egbogah, computed by `oil` | 9 | 9 | −64.2 | −79.7, −31.7 |
| Beggs–Robinson, passed in | 4 | 3 | +46.2 | −80.7, +408.2 |

The sample that reads high is at 81 °F, where Beggs–Robinson gives 142.6 cP of dead oil and the
laboratory 22.9. There the error of the dead oil is larger than that of the live-oil equation, and
the code does not describe it.

No source prints a limit of viscosity for the live-oil equation, so the limit is Wellkit's choice,
made on the measured dead oils: above 20 cP none reads high, and their mean error is larger than the 27.25 %
standard deviation that SPE 110195 prints for the fit. It was chosen on the same
24 samples that describe it, so on other oils the error can differ. The absence of the code does
not make a value accurate: from 2 to 20 cP the mean is already about 20 % low.

## Comparison with other open libraries

[The script](../evaluation/compare_fluids.py) gives the same samples to pyResToolbox 3.10.3 and
bluebonnet 0.2.2, in their own environment. Neither accepts a measured dead viscosity.

| Viscosity at the bubblepoint | Dead oil to 20 cP, 105 samples: mean, mean absolute | Above 20 cP, 24 samples |
| --- | --- | --- |
| Wellkit, measured dead oil | −6.2, 22.8 | −32.0, 32.0 |
| Wellkit, Beggs–Robinson dead oil | −8.4, 34.1 | −47.4, 81.5 |
| pyResToolbox | −8.4, 34.1 | −47.4, 81.5 |
| bluebonnet | −8.4, 34.1 | −47.4, 81.5 |

The three agree on the equations: they give 8.238, 8.237 and 8.237 cP on the published case. What
improves the result is the measured dead oil. Above 20 cP the values from Beggs–Robinson go from
−88.3 to +408.2 %.

## What it does not tell

The number carries no error of its own, and nothing marks a poor sample. The function cannot know
that a crude is waxy, carries water or diluent, or was measured at another temperature.

## Correlations left out

Three others were offered before the first release and were removed, because no printed solved case
inside their data was found in a source that could be opened:

- `ng_egbogah_1983`. The only solved case found is at 220 °F, above its 176 °F. `fluids.oil` still
  uses the equation, unchanged, from 100 to 176 °F and returns it in `dead_oil_viscosity_cp`.
- The heavy and extra-heavy equations of De Ghetto (1995). `wellkit_preview.fluids.heavy_oil` still
  uses them and returns the value in `dead_oil_viscosity_cp`.

## Rejections

`WellkitError` with `code` and `field`: `invalid_option` for the correlation, and `invalid_number`
and `invalid_domain` for the gravity and temperature, with value, unit and limit.
