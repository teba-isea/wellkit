# Black-oil state

## Status and scope

Contract `pvt-oil-checked-state/v2`, stable through `wellkit.fluids.oil` and
`oil_bubblepoint`, with the records `BlackOil` and `OilState`, also through
`wellkit.call` and as JSON. One state gives Pb, Rs, Bo, density, compressibility and
dead, bubblepoint and live viscosity of a black oil at one pressure. Version 2
merges the former `oil_equilibrium` into `oil`.

The evidence is published worked examples, chart readings and agreement between
printed copies of each equation. Viscosity with gas was also compared with 128 laboratory
samples, from their measured dead oil ([errors](pvt-dead-oil-viscosity.md#measured-error)). No
other property was compared with a field or laboratory sample.
The lower contracts [equilibrium](pvt-oil-equilibrium.md) and
[transport](pvt-oil-transport.md) and their
[synthetic references](pvt-oil-reference-checks.md) are unchanged.

## Sources

Read as page images:

- W. D. McCain Jr. (1991), SPE Reservoir Engineering, SPE 18571, pp. 266–267,
  [public course copy](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_03A/Lecture_Refs_%28pdf%29/P324_Mod1_02_McCain_%28SPE_18571%29.pdf).
- T. A. Blasingame (1988), Texas A&M PVT notes, pp. A-40 to A-53, and M. B.
  Standing (1947), API Drilling and Production Practice, pp. 275–287, both in
  the [public course archive](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_24A/P324_24A_Web_Reference/Refs_PVT_%28v20230618%29.zip).
- A. El-Banbi, A. Alzahabi and A. El-Maraghi (2018), PVT Property Correlations,
  from the same archive: its correlation tables, PDF pages 259, 273–274, 278–279,
  287–288, 293 and 295.
- S&P Global (IHS), [Harmony documentation, oil correlations](https://www.ihsenergy.ca/support/documentation_ca/Harmony_Enterprise/latest/content/html_files/ref_materials/calculations/oil_correlations.htm),
  web page.
- SPE Petroleum Engineering Handbook vol. I, Table 6.12 and Example 6.1, as
  reproduced on [PetroWiki, archived copy](https://web.archive.org/web/2023id_/https://petrowiki.spe.org/Calculating_PVT_properties),
  web page and table image.

Four originals were not opened: Standing (1977), the source of the closed forms;
Beggs and Robinson (1975); Vazquez and Beggs (1980); and Ng and Egbogah (1983).
One search on 2026-12-23 found no open lawful copy. For their equations the
evidence is one published example and printed copies that agree, listed here.

| Equation | Constants | Copies compared |
| --- | --- | --- |
| Standing Pb and Rs | 18.2, 1.4, 0.83, 0.00091, 0.0125 | McCain eqs. 2–3; El-Banbi, row Standing (1947) |
| Standing Bo | 0.9759, 0.000120, 1.2, 0.5, 1.25 | McCain eqs. 4–5; El-Banbi, row Standing (1981) |
| Ng–Egbogah | 1.8653, 0.025086, 0.5644 | McCain eq. 14; Harmony; see below |
| Beggs–Robinson | 10.715, 100, 0.515, 5.44, 150, 0.338 | McCain eqs. 15–17; El-Banbi; Harmony |
| Vazquez–Beggs viscosity | 2.6, 1.187, 11.513, 0.0000898 | McCain eqs. 18–19; El-Banbi, whose row is labelled Beggs and Robinson |
| Vazquez–Beggs co | 1433, 5, 17.2, 1180, 12.61, 100000 | McCain eq. 11; El-Banbi |

Copies that agree show that an equation was copied correctly, not that the
original is right.

### The Ng–Egbogah constants

The last constant differs between copies. One bounded search on 2026-12-23 found:

| Copy | Constants | Form | Cites | Counted as |
| --- | --- | --- | --- | --- |
| McCain (1991), eq. 14 | 1.8653, 0.025086, 0.5644 | double log | Ng and Egbogah, CIM paper 83-34-32 (1983) | 0.5644 |
| Blasingame (1988), p. A-45 | 1.8653, 0.025086, 0.5644 | double log | Egbogah, CIM paper 83-34-32 (1983); acknowledges McCain's help | 0.5644, not fully separate from McCain |
| [Petroleum Office documentation](https://petroleumoffice.com/doc/pvt-oil-viscosity), web page | 1.8653, 0.025086, 0.5644 | double log | Egbogah (1983) | 0.5644 |
| Harmony documentation | 1.8653, 0.025086, 0.5644 | single log, oil gravity written gamma_o; read as a misprint | Ng and Egbogah | the coefficients only |
| [MDPI, Fluids 11, 70 (2026)](https://www.mdpi.com/2311-5521/11/3/70), Table 5 | 1.8653, 0.0250867, 0.56441 | double log | Egbogah and Ng, journal version (1990) | more digits of the journal version |
| El-Banbi (2018), row Ng and Egbogah | 1.8653, 0.025086, 0.56411 | double log | Ng and Egbogah (1983) | 0.56411 |

El-Banbi's rows for McCain and Standing (1947) print 0.5644 and are copies of
McCain's. The [PetroWiki page on oil correlations](https://petrowiki.spe.org/PEH:Oil_System_Correlations)
cites the 1983 paper, but its equation images could not be read.

0.5644 is used. McCain and Petroleum Office print it and cite the 1983 paper, and it
reproduces the solved value of Blasingame p. A-9, dead oil of 40.7 °API at
220 °F: 1.1520 cP (0.56411 gives 1.1546 cP). That example belongs to the same
notes as the Blasingame equation, so it shows their constant is not a typing
error, not that the original prints it. 0.56411 is probably a misprint of
0.56441; this is an inference.

Largest difference in dead oil viscosity from the value returned, over every
temperature from 100 to 325 °F and API from 16.5 to 45, at 100 °F and 16.5 °API
in both cases:

- 1.8653, 0.025086, 0.56411: 0.82 cP, 0.65 % higher.
- 1.8653, 0.0250867, 0.56441: 0.044 cP, 0.035 % lower.

## Equations and units

T in °F, pressure in psia, Rs in scf/STB, gas gravity air = 1, tank oil gravity
in °API, viscosity in cP, Bo in RB/STB, Bg in RB/scf, compressibility in 1/psi.
Standard conditions are 14.65 psia and 60 °F. Standing does not state the gas
base of the 1947 data.

```text
Cpb = (Rsb/gas_gravity)^0.83 * 10^(0.00091*T - 0.0125*API)
Pb = 18.2 * (Cpb - 1.4)
Rs = gas_gravity * [(p/18.2 + 1.4) * 10^(0.0125*API - 0.00091*T)]^(1/0.83)     p < Pb
Bo = 0.9759 + 0.000120 * [Rs*(gas_gravity/oil_gravity)^0.5 + 1.25*T]^1.2       p <= Pb
oil_gravity = 141.5/(131.5 + API)
log10(log10(mu_dead + 1)) = 1.8653 - 0.025086*API - 0.5644*log10(T)
mu_live = 10.715*(Rs + 100)^(-0.515) * mu_dead^(5.44*(Rs + 150)^(-0.338))      p <= Pb
mu(p) = mu_bubblepoint * (p/Pb)^(2.6*p^1.187*exp(-11.513 - 0.0000898*p))      p > Pb
```

At and above Pb, Rs = Rsb. The Vazquez–Beggs compressibility is K/p with
K = (-1433 + 5*Rsb + 17.2*T - 1180*gas_gravity + 12.61*API)/100000, and Bo
follows from the definition co = -dln(Bo)/dp:

```text
Bo(p) = Bob * (Pb/p)^K
```

With `above_bubblepoint_compressibility_per_psi` the caller's constant co
(0 to 0.001) replaces K/p and Bo(p) = Bob * exp(-co*(p - Pb)), McCain eq. 6.

Below Pb the compressibility includes the gas that leaves solution (Martin, McCain
eq. 10): co = (Bg*dRs/dp - dBo/dp)/Bo, with the analytic derivatives of Rs and Bo.
Bg comes from the caller, as a `gas_from_gravity` or
`gas_volume_factor_from_z` result at the same pressure, temperature and standard
conditions, or a `FreeGasVolumeFactor`; 0 < Bg <= 1. A gas state whose viscosity
is `None` is accepted. Rs, Bo and Pb need no gas state.

### Density

`density_lbm_ft3` is McCain's mass balance, eq. 7: the mass of one stock-tank
barrel of oil and of the gas dissolved in it, over the volume they take in the
reservoir.

```text
rho = (rho_sto + 0.01357*Rs*gas_gravity)/Bo     rho_sto = 62.368*oil_gravity
```

rho in lbm/ft3, with the Rs and Bo of the same state. Above Pb, Rs stays at Rsb
and the expression is `rho_b*Bob/Bo`. With a constant co that is McCain's eq. 8,
`rho_b*exp(co*(p - Pb))`. With the Vazquez–Beggs co, which changes with
pressure, it is `rho_b*(p/Pb)^K`. The co reported at p, put into eq. 8 as if it
were constant, would contradict Bo, so it is not used. Both sides give the same
density at Pb.

- **Water.** McCain does not say which water density turns oil gravity into
  rho_sto. 62.368 lbm/ft3 is used: his eq. 52 (p. 269) for water without salt at
  60 °F and 14.65 psia, which `fluids.water` also uses. Oil gravity is relative to
  water at 60 °F. The Handbook uses 62.42796, which is 1 g/cm3 and 0.10 % higher.
- **0.01357** is a change of units, not a fit: air of 29 lbm/lbmol (McCain eq. 26)
  over 380.7 scf/lbmol at 60 °F and 14.65 psia and 5.614583 ft3/bbl gives 0.013568.
- **Range.** The one of this contract. The density adds no limit. A reason in
  `outside_data_reasons` for Rs, Bo or co applies to it too. It is never `None`.
- **Uncertainty.** An error in Bo passes whole to the density, with the opposite
  sign. McCain states that in practice the result is within 5 % of laboratory
  values (p. 267). That figure is his and was not measured here.
- **Gas gravity.** McCain asks for a weighted average of the separator and
  stock-tank gas gravities, and says the separator one gives adequate results. `BlackOil` has one
  gravity and uses it at every pressure.
- **What it is not.** It is the oil with its dissolved gas. Below Pb it leaves out
  the free gas, so it is not the density of the oil and gas mixture or of a
  flowing well column. Water is not included.

Worked by hand, 180 °F, 35 °API, gas gravity 0.75 and Rsb 600 scf/STB. Oil
gravity is 141.5/166.5 = 0.849850, rho_sto is 53.00344 lbm/ft3 and Pb is
2463.011 psia:

| Pressure, psia | Rs | Bo | 0.01357 Rs gas_gravity | Density, lbm/ft3 |
| --- | --- | --- | --- | --- |
| 1500 | 332.7297 | 1.202733 | 3.38636 | 56.38979/1.202733 = 46.8847 |
| Pb | 600 | 1.335189 | 6.10650 | 59.10994/1.335189 = 44.2708 |
| 4000, Vazquez–Beggs co | 600 | 1.308148 | 6.10650 | 59.10994/1.308148 = 45.1860 |
| 4000, co 0.00001 1/psi | 600 | 1.314824 | 6.10650 | 59.10994/1.314824 = 44.9565 |

### Dead-oil viscosity from the caller

Option `dead_oil_viscosity_cp`, positive, in cP and at the temperature of the fluid, which the
function cannot check. It takes the place of Ng–Egbogah, whose name and data then leave
`viscosity_model` and `data_ranges`. Beggs–Robinson and Vazquez–Beggs apply as before, each
inside its data. Without the option, or with `None`, the numbers are those of Ng–Egbogah.

Two published cases go through the public function. With the 17.44 cP oil of
[the dead-oil contract](pvt-dead-oil-viscosity.md#published-case) and 90 scf/STB it gives 8.238 cP
where 8.24 is printed. With the 1.1520 cP that Blasingame A-9 prints at 220 °F it gives 0.4072 cP
at 2100 psia, 0.3603 at Pb and 0.4169 at 4000 psia; the example prints 0.4082, 0.3603 and 0.4165
with a Pb 6.6 psi higher.

### Very viscous oil

`diagnostics` holds `viscous_oil_may_read_low` when a viscosity with gas is returned and the dead
oil, given or correlated, is above 20 cP. With a measured dead oil, the 24 samples of De Ghetto above
that value read low at the bubblepoint every time, by 32 % on average and up to 69 %. With the
Ng–Egbogah dead oil all 9 marked samples read low, by 64 % on average. The data
published for Beggs–Robinson give no limit on viscosity (SPE 110195, Table 1, prints "na"), so 20 cP
is Wellkit's choice; [its evidence and limits](pvt-dead-oil-viscosity.md#the-code-viscous_oil_may_read_low).
Otherwise `diagnostics` is empty. It is `None` in a file written before 0.8.0. The operation
contract of `fluids.oil` in `wellkit.call` is 2 because of this field. No number changes.

Assumptions: black oil; Rsb includes stock-tank gas; one gas gravity is used in
every equation. Vazquez and Beggs expect a gravity corrected to a 100 psig
separator (El-Banbi); no correction is applied.

## Window, data and uncertainty

The call refuses outside: T 100–325 °F (McCain states that Standing is valid to
325 °F), tank gravity 16.5 to under 45 °API, gas gravity 0.59–0.95, Rsb 20–1425
scf/STB, and Pb and pressure 130–7000 psia. Above Pb it also refuses when K is
not positive and no co is given (`missing_compressibility`), because Bo then
has no basis.

The data each correlation was fitted on are in `data_ranges`. Gauge pressures of
the sources are converted with 14.65 psi.

| Correlation | Data | Reported average error | Source of the data |
| --- | --- | --- | --- |
| Standing | 100–258 °F, Pb 130–7000 psia, Rs 20–1425, 16.5–63.8 °API, gas gravity 0.59–0.95 | Pb 4.8 %, Bo 1.17 % | Blasingame A-42 |
| Ng–Egbogah | 59–176 °F, 5–58 °API | 6.6 % | Blasingame A-47 |
| Beggs–Robinson | 70–295 °F, 0–5250 psig, Rs 20–2070, 16–58 °API | 1.83 % | Blasingame A-47; McCain p. 267 |
| Vazquez–Beggs viscosity | 126–9500 psig, 0.117–148 cP, Rs 9.3–2199, 15.3–59.5 °API, gas gravity 0.511–1.351; no temperature range reported | 7.54 % | Blasingame A-48 |
| Vazquez–Beggs co | as above without the viscosity range; no temperature range reported | not given | Blasingame A-46 |

The Ng–Egbogah data also cover pour points from −58 to 59 °F (Blasingame
A-47); no pour point is asked, so the function cannot check it. McCain gives
60–175 °F for Ng–Egbogah; the wider printed pair is used. He states
15 % for Pb and Rs, 5 % for Bo, a co that is low by up to 50 % at high pressure,
and calls correlated viscosities order-of-magnitude estimates. These are the
authors' or reviewer's figures, not errors measured here.

Outside the data:

- Viscosity is `None`, never extrapolated, and `viscosity_unavailable_reason`
  names correlation, value, unit and limit. Dead oil needs Ng–Egbogah;
  bubblepoint and live oil also need Beggs–Robinson; above Pb the live oil also
  needs Vazquez–Beggs, whose viscosity limits apply to the bubblepoint and the
  resulting value. A value that can still be given is kept.
- Rs, Bo and the Vazquez–Beggs compressibility are returned, and
  `outside_data_reasons` names the value: temperature above 258 °F, Rs under 20
  below Pb, or a Vazquez–Beggs co under 140.65 psia.
- `oil_bubblepoint` returns a number only, so it cannot mark it. It refuses a
  temperature outside Standing's 100–258 °F with `invalid_domain` on
  `temperature_f`; above 258 °F the message points to `oil`, which gives
  `bubblepoint_pressure_psia` up to 325 °F. The other limits of those data are
  already limits of the input or of the resulting Pb.
- Compressibility is `None`, with `compressibility_unavailable_reason`, without
  a gas state below Pb, where Bg gives a value that is not positive, or at Pb
  when K is not positive. At and above Pb the two derivative fields of Bo are
  then `None` too.

## Published cases

| Case | Printed | Test tolerance |
| --- | --- | --- |
| Standing Fig. 7: Pb at 200 °F, 30 °API, gravity 0.75, 350 scf/STB | 1930 psia, a chart reading | 2.1 % |
| The same, Rs at 1930 psia | 350 scf/STB, a chart reading | 2.6 %, the same 2.1 % in pressure |
| Standing Fig. 8: Bo of the same oil | 1.22, a chart reading | 0.005 |
| Handbook Example 6.1: Pb at 120 °F, 37.9 °API, gravity 0.804, 769 scf/STB | 2,316 psia | 0.5 psia |
| Handbook Example 6.1, step 11: density at 4500 psia with the printed Bo of 1.346 | 45.0 lbm/ft3 | 0.2 % |
| Blasingame A-9: co at 4000 and 2620 psia, 220 °F | 0.000014134 and 0.000021579 | print rounding |
| Blasingame A-9: dead, live at 2100 psia and at Pb, undersaturated viscosity | 1.1520, 0.4082, 0.3603, 0.4165 cP | print rounding |

The A-9 viscosities are at 220 °F, above the Ng–Egbogah data, so the public
function returns `None` there unless the dead oil is given. They are checked on the
internal equations, and through the public function with the printed dead oil.

Three known differences with Example 6.1 remain:

- Its Standing Bo is 1.410. It is another published fit of the same chart,
  0.972 + 0.000147*F^1.175. This contract gives 1.3994, 0.75 % lower.
- Its Beggs–Robinson viscosity of 0.515 cP enters with the Glasø dead oil
  (2.296 cP, computed here from the equation El-Banbi prints for Glasø 1980,
  3.141e10*T^-3.444*log10(API)^(10.313*log10(T) - 36.447); the page does not
  print the value). This
  contract enters with Ng–Egbogah (2.555 cP) and gives 0.546 cP, 6 % higher.
- Its density of 45.0 lbm/ft3 uses Bo 1.346 from other correlations, 0.0136 and
  water of 62.42796 lbm/ft3. With that Bo this contract gives 44.94, 0.14 % lower.
  With its own Bo of 1.3627 it gives 44.39, 1.4 % lower.

A-9 prints Bo = 1.4373 at 4000 psia from its own Bob 1.4656 and Pb 2620 psia and
a constant co: 1.4656*exp(-0.000014134*1380). Integrating co = K/p from the same
Bob and Pb gives 1.43096, because co is larger near Pb than at 4000 psia. The
public function also has its own Standing Bob (1.4548) and Pb (2613.4 psia) and
returns 1.4202; with the printed co held constant it returns 1.4266.

Independent checks of what follows from definitions: values are continuous at Pb;
above Pb the numerical derivative of ln(density) equals the co;
above Pb the co equals minus the numerical derivative of ln Bo, and a numerical
quadrature of K/p reproduces Bo; below Pb the balance is rebuilt from numerical
derivatives of Rs and Bo.

## API

```python
from wellkit.fluids import BlackOil, oil, oil_bubblepoint

fluid = BlackOil(
    temperature_f=150, stock_tank_api=35, gas_specific_gravity=.75,
    solution_gor_at_bubblepoint_scf_stb=600,
)
below = oil(fluid, pressure_psia=1000)
at = oil(fluid, pressure_psia=oil_bubblepoint(fluid))
above = oil(fluid, pressure_psia=4000)
```

The phase follows from p compared exactly with the correlated Pb. At Pb the
compressibility is the limit from above and `derivative_side` says so.
`negative_log_formation_volume_factor_derivative_per_psi` is -dln(Bo)/dp, which
below Pb is negative and is not the compressibility.

## Rejections

`WellkitError` with `code` and `field`: `invalid_fluid`, `invalid_number`,
`invalid_domain`, `numeric_range`, `standard_condition_mismatch`,
`gas_state_mismatch`, `invalid_gas_volume_factor`,
`unused_gas_volume_factor` (a Bg at or above Pb), `unused_compressibility` (a
caller co at or below Pb) and `missing_compressibility`.

The [synthetic fixture](cases/pvt-oil-checked-state.json) holds three fluids at
0.5, 0.999, 1.001 and 1.2 times Pb, computed with an 80-digit Decimal oracle of
these equations; its Bg is an invented external value.
