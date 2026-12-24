# Heavy and extra-heavy oil

## Status and scope

Contract `pvt-heavy-oil/v1`, experimental, through `wellkit.fluids.heavy_oil`,
`fluids.oil_dead_viscosity` and the record `HeavyOilState`. `wellkit.call` does not
offer them. They are experimental because independent evidence for viscosity comes
from few oils, none for bubblepoint exists below 10 °API, and the original paper of
De Ghetto was not opened.

`heavy_oil` gives Pb, Rs, Bo, density, compressibility and dead, bubblepoint and live
viscosity of a black oil of 6 to 22.3 °API at one pressure. `fluids.oil` keeps its own
limit of 16.5 °API and its own correlations. From 16.5 to 22.3 °API both answer, so
they can be compared.

Not covered: diluent, emulsions, foamy oil, non-Newtonian flow, sour gas,
compressibility below Pb, and separator corrections.

## Sources

Opened:

- Y. L. González Maya (2014), master's thesis, UNAM,
  [PDF](https://tesiunamdocumentos.dgb.unam.mx/ptd2014/febrero/0709375/0709375.pdf).
  Tables 1.3 and 1.4 print De Ghetto's Pb and Rs and Al-Shammasi's Bo. Table A.1 has 64
  Mexican PVT reports, Table A.8 their densities, Tables B.3 and B.5 the errors.
- D. F. Bergman and R. P. Sutton (2007), SPE 110195, equations 4 to 6 as corrected on
  19 April 2009, and its table of data ranges, page images in the
  [public course archive](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_24A/P324_24A_Web_Reference/Refs_PVT_%28v20230618%29.zip).
- A. El-Banbi, A. Alzahabi and A. El-Maraghi (2018), PVT Property Correlations, same
  archive: De Ghetto, Al-Shammasi and Beggs–Robinson equations and data ranges.
- Granados and González (2014), bachelor's thesis, UNAM,
  [PDF](https://tesiunamdocumentos.dgb.unam.mx/ptd2014/febrero/0709287/0709287.pdf),
  appendix B: De Ghetto's extra-heavy equations and the data ranges of Table B.4.
- Y. Antonio Arzápalo et al. (2019), Ingeniería Petrolera 59(2),
  [PDF](https://biblat.unam.mx/hevila/Ingenieriapetrolera/2019/vol59/no2/3.pdf):
  De Ghetto's heavy viscosity equations and a test on 7 oils of 10.9 to 15.4 °API.
- S&P Global, [Harmony documentation](https://www.ihsenergy.ca/support/documentation_ca/Harmony_Enterprise/latest/content/html_files/ref_materials/calculations/oil_correlations.htm).
- M. A. K. Amat Jupri (2013), dissertation, Universiti Teknologi PETRONAS,
  [PDF](https://utpedia.utp.edu.my/id/eprint/10724/1/Final%20Final%20Report%20%28FYP%20II%29.pdf),
  Table 6: De Ghetto's own 195 samples.
- R. Coates, G. Pierce and H. Fung (2005), Impact of Methane Loss on Bitumen Viscosity,
  Alberta Research Council, published at [open.alberta.ca](https://open.alberta.ca).
- H. Motahhari (2013), PhD thesis, University of Calgary, Tables E.1 to E.4.
- [Condensate and live bitumen measurements (2024)](https://pmc.ncbi.nlm.nih.gov/articles/PMC11137701/).

Not opened, because no open lawful copy was found: De Ghetto, Paone and Villa (1995),
SPE 30316; Al-Shammasi (1999); Beggs and Robinson (1975). Their equations rest on
copies that agree, which shows careful copying and not that the original is right.

Two copies differ. El-Banbi prints 0.01694 in the extra-heavy Rs and 0.00169 in the
extra-heavy Pb, where three other copies print 0.0169 in both; 0.0169 is used. Some
copies write 460 and others 459.67 for the absolute temperature; 459.67 is used, and
Pb changes by less than 0.1 %.

## Equations and units

T in °F, p and Pb in psia, Rs in scf/STB, gas gravity g with air = 1, tank gravity in
°API, viscosity in cP, Bo in RB/STB, compressibility in 1/psi. Standard conditions are
14.65 psia and 60 °F; the sources do not state theirs. `log` is base 10.

Extra-heavy set:

```text
correlation_set = de_ghetto_1995_extra_heavy
Rs = g * [p/10.7025 * 10^(0.0169*API - 0.00156*T)]^1.1128
log(log(mu_dead + 1)) = 1.90296 - 0.012619*API - 0.61748*log(T)
mu(p) = mu_b - (1 - p/Pb) * 10^-2.19 * mu_dead^1.055 * Pb^0.3132 / 10^(0.0099*API)
co = (-889.6 + 3.1374*Rsb + 20*T - 627.3*g - 81.4476*API) / (100000*p)
```

Heavy set:

```text
correlation_set = de_ghetto_1995_heavy
Rs = g * p^1.2057/56.434 * 10^(10.9267*API/(T + 459.67))
log(log(mu_dead + 1)) = 2.06492 - 0.0179*API - 0.70226*log(T)
mu(p) = 0.9886*mu_b + 0.002763*(p - Pb)*(-0.01153*mu_b^1.7933 + 0.0316*mu_b^1.5939)
co = (-2841.8 + 2.9646*Rsb + 25.5439*T - 1230.5*g + 41.91*API) / (100000*p)
```

Both sets:

```text
Pb = the Rs equation solved for p at Rs = Rsb
Bo = 1 + 5.53e-7*Rs*(T - 60) + 0.000181*Rs/go + 0.000449*(T - 60)/go + 0.000206*Rs*g/go
mu_b, and mu below Pb = A * mu_dead^B
A = 1/(1 + (Rs/344.198)^0.855344)
B = 0.382323 + 0.617677/(1 + (Rs/567.953)^0.819326)
density = (62.368*go + 0.01357*Rs*g)/Bo        go = 141.5/(131.5 + API)
```

Bo is Al-Shammasi's, live viscosity is Bergman and Sutton's, and density is the mass
balance of [the black-oil state](pvt-oil-checked-state.md#density). Above Pb,
Bo = Bob*(Pb/p)^K with co = K/p, or Bob*exp(-co*(p - Pb)) with a co you give.

### Decisions

- **You choose the set.** Each answers only in its own gravity class: 6 to 10 °API, and
  above 10 to 22.3 °API. At 10 °API and 150 to 220 °F the heavy set gives a dead viscosity
  60 to 63 % lower and a Pb from 13 % lower to 20 % higher. A sweep across 10 °API is
  refused, so the step cannot pass unseen. Nothing is blended.
- **Pb comes from the Rs equation.** The heavy class also has a separate, Standing-type
  Pb equation. It does not return Rsb when put into the Rs equation, and its error on the
  42 Mexican samples is larger (49.7 % mean absolute). It is left out.
- **De Ghetto's live viscosity is left out.** The heavy form is a parabola that turns down
  and becomes negative for dead viscosities inside its own data at low Rs. The extra-heavy
  one can exceed the dead viscosity. Bergman–Sutton is positive, falls with gas and equals
  the dead oil at Rs = 0. It was chosen for that behaviour, not for accuracy on heavy oil:
  its data go from 6 to 61.7 °API and to 4277 cP of dead oil. On Mexican sample 3 De Ghetto's
  form is closer, +78 % against +85 % at Pb and +12 to +67 % against +57 to +86 % below it.
- **Undersaturated viscosity of the heavy set** starts at 0.9886 of the bubblepoint value,
  so viscosity drops 1.1 % just above Pb. That is the published equation.
- **Gas gravity** is used as given. The authors correct it to separator conditions when
  these are known.

## Data and what happens outside

The ranges are the extremes of the measured samples in each class; the compressibility
range is printed for both classes together.

| Field | Extra-heavy | Heavy | Outside |
| --- | --- | --- | --- |
| Tank gravity, °API | 6–10 | above 10–22.3 | refused |
| Temperature, °F | 147.9–221.7 | 131.4–250.7 | refused |
| Gas gravity | 0.675–1.491 | 0.714–1.517 | refused |
| Rs, scf/STB | 18.82–486.9 | 17.31–640.25 | Rsb refused; below Pb, `None` |
| Pb, psia | 249.47–4021.96 | 208.86–3769.59 | refused |
| Pressure, psia | 249.47–5519 | 208.86–7412 | refused |
| Bubblepoint viscosity, cP | 12.2–295.9 | 2.1–87.7 | viscosity above Pb is `None` |
| Dead viscosity, cP | 116.3–1386.9 | 7.7–438.1 | extra-heavy viscosity above Pb is `None` |
| Undersaturated viscosity, cP | 12.6–354.6 | 2.4–126.3 | `None` |
| Compressibility at p and at Pb, 1/psi | 3.02e-6–42.9e-6 | the same | Bo and density above Pb are `None` |

Bo above Pb integrates co from Pb, where K/p is largest, so both ends must be inside. With
little gas and a low Pb it is not, and Bo and density above Pb are `None` unless you give a
co. The compressibility field itself needs only the value at p.

The samples of the heavy class start at 10.5 °API and end at 22 °API. Reservoir pressures
of the samples start at 2850 psia (extra-heavy) and 1038 psia (heavy). The undersaturated
viscosity is used below them because it is tied to the value at Pb. The lower limit of
pressure here is that of the measured bubblepoints.

Bergman–Sutton: 6–61.7 °API, 63–342 °F, Rs 3–6525 scf/STB, dead oil 0.21–4277 cP, saturated
oil 0.045–3285 cP. Al-Shammasi: 6–63.7 °API, 74–342 °F, Rs 6–3299 scf/STB, gas gravity
0.51–3.44. A measured dead viscosity above 4277 cP is kept, and the live values are `None`.

`oil_dead_viscosity` offers four correlations by name and refuses outside their data:
Ng–Egbogah (59–176 °F, 5–58 °API), Beggs–Robinson (70–295 °F, 16–58 °API) and the two of
De Ghetto. Beggs–Robinson is

```text
mu_dead = 10^X - 1        X = 10^(3.0324 - 0.02023*API) * T^-1.163
```

No solved case with printed inputs was found for the dead-oil equations of De Ghetto and
Beggs–Robinson. They are compared with measurements only.

## Measured error

Percent, calculated minus measured over measured. SD is the sample standard deviation.
[The script](../evaluation/evaluate_heavy_oil.py) computes every number below through the
public API, except where the text says otherwise.

### Independent of the fit

The Mexican reports are later than De Ghetto's paper and from other fields. Bergman and
Sutton do not list their samples, so for live viscosity independence is likely, not certain.

| Property | Samples | Mean | Mean absolute | SD | Lowest, highest |
| --- | --- | --- | --- | --- | --- |
| Pb, 6 to 10 °API | **0** | | | | |
| Pb, 10.9 to 16.0 °API | 21 | +14.7 | 18.9 | 17.4 | −36.7, +35.6 |
| Rs at the measured Pb, the same | 21 | −11.9 | 19.8 | 22.7 | −30.7, +73.6 |
| Bo at Pb, the same | 8 measured | +1.2 | 1.2 | 0.3 | +0.7, +1.5 |
| Density at Pb, the same | 21 | −0.5 | 1.5 | 1.9 | −3.2, +6.1 |
| Pb, 16.5 to 22.3 °API | 10 | +18.3 | 20.7 | 23.3 | −11.9, +62.5 |
| Rs at the measured Pb, the same | 10 | −14.9 | 18.2 | 18.0 | −44.3, +16.4 |

Of the 27 Mexican samples below 16.5 °API, 6 are outside the data and refused: the only
one below 10 °API (8.76 °API, at 269.6 °F), four hotter than 250.7 °F, and one with a gas
gravity of 0.685.

Rs falls further behind below Pb. On Mexican sample 3 the heavy equation, computed outside
the public API, gives 95, 66, 41 and 18 scf/STB at 783, 578, 393 and 195 psia; the report
has 122, 96, 73 and 46. That is −22, −32, −43 and −61 %.

**Viscosity has too few independent oils for a general accuracy figure.** These are the
points themselves. B1 to B3 are one reservoir, so the dead-oil table has four sources.

With no measured dead oil, the viscosity at Pb was low on all six oils inside the data:

| Oil of Arzápalo et al. | M1 | M3 | M4 | M5 | M6 | M7 |
| --- | --- | --- | --- | --- | --- | --- |
| °API | 10.9 | 11.4 | 12.9 | 13.6 | 14.0 | 15.4 |
| Error | −55 | −78 | −35 | −37 | −44 | −50 |

| Dead viscosity | °API | Error at each temperature |
| --- | --- | --- |
| MacKay River bitumen | 8.33 | 158 °F −54, 176 °F −39, 194 °F −19, 212 °F +3 |
| Christina Lake bitumen | 7.24 | 158 °F −64, 176 °F −52, 194 °F −37, 212 °F −19 |
| WC-B-B1 bitumen | 7.4 | 167 °F +28, 176 °F +65, 212 °F +134 |
| WC-B-B2 bitumen, same reservoir | 7.4 | 167 °F +18, 212 °F +89 |
| WC-B-B3 bitumen, same reservoir | 7.2 | 167 °F +5, 212 °F +66 |
| WC-HO-S1 heavy oil | 10.4 | 167 °F −36, 212 °F −8 |
| Mexican sample 3, computed outside the public API: 2 °F above the data | 11.1 | 253 °F −79 |

Arzápalo et al. report the heavy dead-oil equation 65 % low on average on 7 Mexican oils
of 10.9 to 15.4 °API at 219 to 253 °F. That is their figure. At least five of those oils
are also in the table of 64 reports.

| Viscosity with gas, from a measured dead oil | Error of each point |
| --- | --- |
| Mexican sample 3, 11.1 °API, at Pb and four lower pressures | +85, +83, +86, +85, +57 |
| MacKay River with methane, 158, 158, 212 °F | +1, 0, −4 |
| Christina Lake with methane, 158, 158, 212 °F | +2, +13, −3 |
| Bitumen of the 2024 study with methane, 212 °F, three pressures | −19, −15, −12 |

These use the measured Rs. Bergman–Sutton depends only on Rs and dead viscosity, so the
script places the calls inside the window with nominal gravity and temperature.
Sample 3 is at 253 °F, 2 °F above the data of the heavy set, so `heavy_oil` refuses the oil
itself. With its measured bubblepoint viscosity, the undersaturated equation is within
−0.6 to +6.0 % at five pressures, and the correlated compressibility is 2 to 5 times the
measured one; both were computed outside the public API. A co that high makes Bo up to
1.6 % low at 1700 psia. Pass a measured co if you have one.

Below 131 °F no set answers. At 68 to 104 °F the extra-heavy equation would be up to 90 %
low on the bitumens above. Ng–Egbogah does answer there through `oil_dead_viscosity`,
because its published data are 5 to 58 °API from 59 °F, and it is no better:

| Ng–Egbogah | °API | Error |
| --- | --- | --- |
| MacKay River | 8.33 | 68 °F −95, 86 °F −93, 104 °F −90, 122 °F −85, 140 °F −78, 158 °F −68, 176 °F −54 |
| Christina Lake | 7.24 | 68 °F −96, 86 °F −94, 104 °F −91, 122 °F −87, 140 °F −80, 158 °F −70, 176 °F −58 |
| WC-B-B1 | 7.4 | 69 °F −64, 77 °F −68, 104 °F −59, 122 °F −44, 131 °F −37, 167 °F +8, 176 °F +42 |
| WC-B-B2 | 7.4 | 67 °F −68, 95 °F −65, 122 °F −49, 167 °F 0 |
| WC-B-B3 | 7.2 | 68 °F −75, 122 °F −55, 167 °F −9 |
| WC-HO-S1 | 10.4 | 77 °F −42, 122 °F −42, 167 °F −8 |

### On the data of the fit

These are De Ghetto's own samples. The numbers show how well the equations follow them, not
how they predict another oil. Bergman and Sutton also cite De Ghetto's data. Where the
row does not say otherwise, viscosity with gas uses the measured dead oil and the correlated Pb.

| Property | 6 to 10 °API | Above 10 to 16.5 °API |
| --- | --- | --- |
| Pb | n 12, mean −0.5, absolute 7.7, SD 11.5, −31 to +14 | n 12, mean −7.9, absolute 15.4, SD 24.2, −73 to +14 |
| Bo at Pb | n 12, mean +2.9, absolute 2.9, SD 1.6 | n 12, mean +1.1, absolute 1.2, SD 1.3 |
| Dead viscosity | n 16, mean +14.6, absolute 34.5, SD 76.1, −34 to +291 | n 19, mean −31.6, absolute 44.6, SD 42.6, −82 to +43 |
| Rs at the measured Pb | n 11, mean +2.3, absolute 10.3, SD 17.7 | n 10, mean +0.2, absolute 10.2, SD 13.2 |
| Bubblepoint viscosity, nothing measured | n 12, mean −4.6, absolute 40.9, SD 60.0, −54 to +170 | n 12, mean −15.8, absolute 30.2, SD 37.4, −73 to +42 |
| Bubblepoint viscosity | n 12, mean −16.1, absolute 18.4, SD 16.3 | n 12, mean +5.9, absolute 16.9, SD 22.5 |
| Reservoir viscosity | n 12, mean −11.7, absolute 13.8, SD 12.8 | n 11, mean +5.8, absolute 16.0, SD 20.9 |

Two and four samples lack a gas gravity or have a Pb that the function refuses.

### Dead oil above 176 °F, from 16.5 to 45 °API

Beggs–Robinson on 78 of De Ghetto's samples at 176 to 295 °F, independent of its fit: mean
−22.4, absolute 33.5, SD 33.4, −77 to +70. From 16.5 to 22.3 °API (17 samples) it is always
low: mean −57.1, SD 14.1, −77 to −29.

## Comparison with pyResToolbox 3.10.3

Run in a separate environment on the 21 independent oils of 10.9 to 16.0 °API and the
bitumens above. Its code was not read or copied.

| Method | Mean | Mean absolute | SD |
| --- | --- | --- | --- |
| Pb, `heavy_oil` | +14.7 | 18.9 | 17.4 |
| Pb, its Standing, with a warning outside the data | +21.8 | 24.9 | 19.1 |
| Pb, its Valkó–McCain | +10.1 | 16.1 | 17.0 |
| Pb, its Velarde | −6.9 | 11.9 | 14.8 |
| Bo, `heavy_oil` (8 samples) | +1.2 | 1.2 | 0.3 |
| Bo, its Standing and McCain (8 samples) | +2.0 and −1.4 | 2.0 and 1.4 | 0.3 and 0.5 |

Its Velarde Pb is better on these oils. It is not used here because it was fitted on oils
of every gravity, and the choice should not be made on the same 21 oils that measure it.
Its dead viscosity, Beggs–Robinson used below 16 °API with a warning, is 68 to 93 % low on
the 17 bitumen and heavy-oil points.

## Published cases in the tests

| Case | Printed | Tolerance |
| --- | --- | --- |
| Error of De Ghetto's Rs on 42 Mexican samples, Table B.3 | −14.58, 19.59, 19.44 % | 0.1, from the digits of the inputs |
| Error of Al-Shammasi's Bo on the same, Table B.5 | 1.17, 1.79, 2.08 % | 0.1 |
| Blasingame A-9, `oil` with the printed dead oil of 1.1520 cP | 0.4082, 0.3603, 0.4165 cP | 0.35 %, rounding, 0.15 %, from the 6.6 psi between its Pb and Standing's |

Only one of the 42 samples is below 10 °API, so the first case barely tests the extra-heavy
constants. The [case file](cases/pvt-heavy-oil.json) holds every measurement.

## Rejections

`WellkitError` with `code` and `field`: `invalid_fluid`, `invalid_number`,
`invalid_domain`, `invalid_option` (`correlation_set` or `correlation`), `numeric_range`
and `unused_compressibility`. A property without basis is `None`, with an entry in
`unavailable_reasons`.

## For a later blending step

A blend with diluent will need, from this interface:

- the dead viscosity of the oil and of the diluent at the same temperature, measured or
  from `oil_dead_viscosity`;
- both tank gravities as densities at 60 °F, and the fraction on a stated basis;
- a way back in: `dead_oil_viscosity_cp` already takes the viscosity of a blend, measured
  or calculated;
- a decision about Rs and gas gravity of the blend, which nothing here supplies;
- a decision about blends above 22.3 °API, where `heavy_oil` stops, and below 131 °F, where
  no De Ghetto set has data.
