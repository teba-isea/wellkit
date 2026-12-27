# Oil density, a second viscosity with gas and tuning to measured values

## Status and scope

Options of [`fluids.oil`](pvt-oil-checked-state.md), contract 5 in `wellkit.call`:

| Option | What it does |
| --- | --- |
| `volume_factor_correlation="mccain_hill_1995"` | Bo and density from the McCain–Hill oil density |
| `live_viscosity_correlation="kartoatmodjo_schmidt_1991"` | Replaces Beggs–Robinson at and below Pb |
| `bubblepoint_pressure_psia` | A measured Pb; Rs below it from Velarde |
| `bubblepoint_formation_volume_factor_rb_stb` | A measured Bo at Pb |

Without them every result is the one given before. No default changed.

## Sources

Read as page images:

- A. El-Banbi, A. Alzahabi and A. El-Maraghi (2018), PVT Property Correlations,
  in the [public course archive](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_24A/P324_24A_Web_Reference/Refs_PVT_%28v20230618%29.zip),
  PDF pages 260, 266, 274–275 (McCain–Hill, Velarde) and 278–281 (viscosity).
- J. Velarde, MS thesis, Texas A&M, 1996, same archive: table 5.1 and eqs. 5.4–5.7
  (printed p. 47), 5.15–5.17 (p. 53) and 5.18–5.19 (p. 55).
- [pengtools wiki, McCain oil density](https://wiki.pengtools.com/index.php?title=McCain_Oil_density_correlation),
  web page, read as text.

Not opened: McCain and Hill (SPE 30773, 1995), Kartoatmodjo and Schmidt (1991 and
1994), Velarde, Blasingame and McCain (CIM 97-93; the archive's copy was not read).

## McCain–Hill density

p in psia, T in °F, Rs in scf/STB, gas gravity air = 1, γo = 141.5/(131.5 + API).

```text
rho_a  = -49.8930 + 85.0149 g - 3.70373 g rho_po + 0.047981 g rho_po^2
         + 2.98914 rho_po - 0.035688 rho_po^2
rho_po = (Rs g + 4600 γo) / (73.71 + Rs g / rho_a)          solved together
rho_bs = rho_po + (0.167 + 16.181*10^(-0.0425 rho_po)) p/1000
         - 0.01 (0.299 + 263*10^(-0.0603 rho_po)) (p/1000)^2
rho    = rho_bs - (0.00302 + 1.505 rho_bs^-0.951) (T-60)^0.938
         + (0.0216 - 0.0233*10^(-0.0161 rho_bs)) (T-60)^0.475
Bo     = (62.368 γo + 0.01357 Rs g) / rho
```

The two equations for rho_po start at 52.8 − 0.01 Rs and are iterated with half
steps; a fluid without a positive solution is refused with `numeric_range`.

- **The temperature term.** The copies differ. Velarde's eq. 5.17 leaves out
  0.0216 and the book's page prints the bracket with a plus sign. The form above
  is pengtools'. pyResToolbox 3.10.3, run on four synthetic states, gave the same
  densities within 0.002 lbm/ft³.
- **Balance.** Bo uses the water density of `density_lbm_ft3`, so the density of
  the result is rho itself. The book prints 62.42797, 0.1 % higher.
- **Compressibility.** Below Pb, Martin's balance with the slope of this Bo, taken
  by a one-sided difference in pressure. Above Pb, Vazquez–Beggs or the caller's
  co, as for the other volume factors.
- **Data.** The copies read give no data ranges for McCain–Hill. It answers the
  window of `fluids.oil`, and nothing marks a fluid as outside its data.

## Velarde solution gas

Used only with a measured Pb. Gauge pressures, psig = psia − 14.7.

```text
pr  = (p - 14.7) / (Pb - 14.7)
a_i = c0 g^c1 API^c2 T^c3 (Pb - 14.7)^c4      (table 5.1)
Rs  = Rsb [a1 pr^a2 + (1 - a1) pr^a3]
```

It gives Rsb at Pb exactly. Data: T 74–327 °F, Pb 70–6700 psia, Rs 10–1870
scf/STB, 12–55 °API, gas gravity 0.556–1.367 (El-Banbi). Outside them the result
is returned and `outside_data_reasons` names the value. It was not compared here
with measured Rs below Pb: none of the open sets has any.

## Kartoatmodjo–Schmidt viscosity with gas

```text
f  = (0.2001 + 0.8428*10^(-0.000845 Rs)) * dead^(0.43 + 0.5165*10^(-0.00081 Rs))
mu = -0.06821 + 0.9824 f + 0.0004034 f^2
```

Data used: T 75–320 °F, Rs 0–2890, 14.4–58.9 °API, as El-Banbi lists for the
authors' data bank. Outside them the viscosity is `None`. It is also `None`
where the equation gives more than the dead oil (heavy dead oil with little gas:
5885 cP from 5000 cP at Rs 20) or nothing above zero (very thin oil with much gas). Above Pb the
Vazquez–Beggs equation starts from this bubblepoint value.
`viscous_oil_may_read_low` was measured on Beggs–Robinson and is not set with this
correlation.

## Tuning to measured values

- A measured Pb replaces Standing's. `bubblepoint_model` says
  `caller_supplied_pb_velarde_1997_rs` and `extrapolated_bubblepoint` is not set.
- A measured Bo at Pb (Bom) shifts the chosen correlation:
  Bo = Bo_corr + (Bom − Bo_corr(Pb)) Rs/Rsb. It is exact at Pb, leaves the oil
  without gas as it was, and `formation_volume_factor_model` ends in `_tuned`.
  This shift is Wellkit's choice; no source and no data below Pb check it. A Bom
  so low that Bo would not rise with pressure between 130 psia and Pb is refused
  at every pressure.

## Measured comparison

`evaluation/evaluate_oil_density.py` reruns it. The data are third-party tables
that Wellkit does not ship. Put them in one directory:

- `A/jupri.pdf`, the [UTP dissertation](https://utpedia.utp.edu.my/id/eprint/10724/1/Final%20Final%20Report%20%28FYP%20II%29.pdf)
  with table 6 (De Ghetto's oils);
- `R/mmc1.xlsx`, the [supplement of Rashidi and others (2021)](https://ars.els-cdn.com/content/image/1-s2.0-S092041052100084X-mmc1.xlsx);
- `N/pvt_clean.csv`, `data/processed` of [Boyeeeeeee/pvt-nn-from-scratch](https://github.com/Boyeeeeeee/pvt-nn-from-scratch).

The Mendeley set used before (M) refused an automated download and is not in this
comparison.

Rows inside the input window of `fluids.oil` (and with Pb 130–7000 psia), one per
oil (same API, temperature and Rs), were cut in two halves by a hash of those three.
The rules below were chosen on one half (507 oils) and written down before the
other (540 oils) was run, once. Absolute error in percent, median / mean, on that
second half:

| Volume factor at the computed Pb | All 540 | Set A, 70 | Set R, 250 | Set N, 220 | ≤22.3 °API, 50 |
| --- | --- | --- | --- | --- | --- |
| Default of 0.9.0 | 1.7 / 2.4 | 2.1 / 2.9 | 1.4 / 2.0 | 2.0 / 2.7 | 1.4 / 1.5 |
| Al-Marhoun | 1.4 / 2.2 | 1.7 / 2.6 | 1.1 / 1.8 | 1.7 / 2.4 | 1.6 / 1.7 |
| McCain–Hill | 1.7 / 2.4 | 1.0 / 1.8 | 1.7 / 2.3 | 1.9 / 2.6 | 0.9 / 1.0 |
| McCain–Hill to 22.3 °API, else Al-Marhoun | 1.3 / 2.1 | 1.5 / 2.4 | 1.1 / 1.8 | 1.4 / 2.4 | 0.9 / 1.0 |
| pyResToolbox 3.10.3 | 1.7 / 2.4 | 1.0 / 1.9 | 1.7 / 2.3 | 2.0 / 2.6 | 0.9 / 1.0 |

Density is mass over Bo, so its error is that of Bo with the sign changed. No set
holds a separately measured density.

With the measured Pb in place of the computed one, McCain–Hill gave 1.5 / 2.2.

On all 143 usable oils of set A, both halves together and so not held out,
McCain–Hill gave 1.3 / 2.0, pyResToolbox 1.3 / 2.2 and the default 2.5 / 3.2.

**Bubblepoint pressure.** Standing 15.6 / 19.7, Valko–McCain 17.7 / 21.1,
Velarde 20.9 / 25.6, pyResToolbox 17.7 / 21.1. No equation was added.

| Viscosity at Pb from the measured dead oil | 16.5 °API and below, 16 | 16.5–22.3, 50 | above 22.3, 309 |
| --- | --- | --- | --- |
| Beggs–Robinson | 36.9 / 36.9 | 23.0 / 30.5 | 15.9 / 20.3 |
| Kartoatmodjo–Schmidt | 12.0 / 18.6 | 15.8 / 30.4 | 13.7 / 20.7 |

Up to 22.3 °API Kartoatmodjo–Schmidt has the lower median; between 16.5 and 22.3
the means are equal, and it reads high there (+21 % on average, Beggs–Robinson
−10 %). Above 22.3 the choosing half favored Beggs–Robinson and this one did not.
**With the Ng–Egbogah dead oil it was worse**: 58.5 / 64.5 against 27.2 / 41.2 on
39 oils of 16.5–22.3 °API.

Limits of this evidence: the sets are reprinted tables with typing errors in them;
errors are per oil, not per laboratory or field; which oils each correlation was
fitted on is not known; and set A is De Ghetto's, whose oils are heavier than the
rest.
