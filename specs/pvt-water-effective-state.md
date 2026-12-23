# Water state with effective Cw below Pb

## Status and scope

`wellkit.fluids.water` articulates the APIs of #21, #79 and #84 without modifying
them. It uses [McCain1991, SPE18571](https://doi.org/10.2118/18571-PA),
[public TAMU original, p270, Eqs. 59–61](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_03A/Lecture_Refs_%28pdf%29/P324_Mod1_02_McCain_%28SPE_18571%29.pdf).
Visually verified: the text allows estimating the first term of Eq. 60 with
Eq. 59; the second uses Bg/Bw and the salinity-corrected Rsw derivative.
Accuracy below Pb is described as unknown and order-of-magnitude.
The gas-gravity Bg estimate proposed there is not adopted.

For volumes/densities and bases see [#79](pvt-water-equilibrium.md);
for Kestin viscosity and its primary source see [#84](pvt-water-state.md).
No correlation, fit, dependency, field data or vendor code is added.

## Inputs

```python
from wellkit.fluids import FreeGasVolumeFactor, water

bg = FreeGasVolumeFactor(
    formation_volume_factor_rb_scf=0.0012, temperature_f=220, pressure_psia=2000,
    standard_temperature_f=60, standard_pressure_psia=14.65,
)
state = water(
    temperature_f=220, pressure_psia=2000, bubblepoint_pressure_psia=3000,
    salinity_weight_percent=10, gas_volume_factor=bg,
)
```

`water` arguments are keyword-only. `gas_volume_factor` defaults to `None`. The
salinity basis is `wt_percent_mccain_stock_density` and the viscosity basis is
`methane_free_nacl_surrogate`.
`gas_volume_factor` also takes the result of `gas_from_gravity` or
`gas_volume_factor_from_z`; the same checks apply. The public `WaterState` names
`bubblepoint_pressure_psia`, and its `equilibrium` names
`formation_volume_factor_rb_stb` and `solution_gwr_scf_stb`.
`FreeGasVolumeFactor` is an immutable record validated on entering that function:

- Positive finite value, unit exactly `RB/scf`: barrels of **gas** at row p/T per
  standard cubic foot of dry gas. Not water or mixture volume, wet gas, ft3/scf or
  m3/m3. Units are not converted automatically.
- Evaluation T and pressure must match the row exactly, with no tolerance allowing
  reuse of Bg from another condition. Pressure in psia, never psig. Metadata declares
  provenance; it cannot detect a false label.
- Standard base exactly 60 F and 14.65 psia, the same as Rsw and the water barrel
  of Bw. 14.7 psia, 1 atm, 15 C or other references are not normalized.
- The caller supplies Bg of the gas pertinent to Rsw equilibrium; this API checks
  metadata, not composition, measurement, model or field plausibility.
  It does not predict Pb, ideal gas, Z, gravity or an incomplete EOS.

At/above Pb `gas_volume_factor=None` is required; a leftover Bg is rejected.
Below Pb the complete record is required. An explicit external property does not
count as recovery of a missing gas correlation.

## Joint domain and regimes

T=200–250 F; p=1000–10000 psia and Pb=1000–5000 psia absolute, inclusive.
Viscosity is returned only up to 30 MPa (~4351.13 psia); above it `viscosity_cp`
is None and `viscosity_unavailable_reason` says why.
The restrictions of #79/#84 are inherited: 0–26 wt% **NaCl** and stock conversion
<=200000 mg/L for Osif, besides molality <=5.4 mol/kg H2O, where Kestin's measurements end.
Percentage is not ppm or mg/L; stock conversion uses the density of #79.

A narrower non-empty joint rectangle is **200–250 F, p/Pb between 1000–4000 psia,
S between 0–15 wt%**. Its temperatures are 93.333–121.111 C, pressures
6.895–27.579 MPa and stock salinity up to 166529.26 mg/L; maximum molality is
less than 3.020 mol/kg H2O. Therefore it crosses the Bw, Rsw, Osif and Kestin
limits in both regimes. Vertices and interiors are tested.

Below Pb, saturated Bw/rho/Rsw at p are obtained with #79. #84 is evaluated with
a **component reference** Pb_ref=p to reuse Osif at p and Kestin. This does not
replace supplied physical Pb: it only computes the liquid term McCain authorizes
below Pb. The result keeps physical Pb and is assembled through public API of #21:

```
Cl = 1/(7.033*p + .5415*S_mgL - 537*T + 403300)
Cw_effective = Cl + (Bg/Bw)*(dRsw/dp)_T
```

Cl is an approximation of liquid-component compressibility; it is **not** the
total derivative of saturated Bw of Eq. 49 that is also returned. Effective Cw
includes gas release and is not −d ln(Bw_saturated)/dp either. Separate empirical
correlations are kept; a joint thermodynamic EOS is not promised.

At/above Pb it delegates entirely to #84: Rsw is fixed at Rsw(Pb), Bw/rho follow
the liquid branch integrated from Pb. There Cl coincides with −d ln Bw/dp.
At Pb the liquid value is returned **from the right**. Eq. 60 is not applied at
equality nor is continuity of compressibilities forced. Bw/rho/Rsw values do keep
the #79 boundary.

Immutable output `WaterState` contains `equilibrium` (#79), Cl and Cw (both
psi^-1), `compressibility_kind` (`effective_below_pb`, `liquid_right_at_pb` or
`liquid_above_pb`), viscosity cP, molality, physical Pb and the supplied Bg record
(None at/above Pb). It keeps explicit viscosity label
`methane_free_nacl_surrogate`: mandatory acknowledgement, without dissolved
methane effect or promise for other salts.

## Units, examples and independent verification

Dimensionally `(RB/scf)/(RB/STB)*(scf/STB/psi) = psi^-1`. The relevant volume is
the gas barrel in Bg and water barrel in Bw, both at row p/T; standard denominators
match Rsw. Tests repeat the cancellation in SI using m3 and Pa, without introducing
an EOS. The calculation is isothermal: it produces no energy, enthalpy or thermal
balance nor requires an energy conversion.

Synthetic fixture of four states with 65-digit Decimal, without module imports:
symmetric Rsw differences and midpoint quadrature with 20000 cells for the Cl
integral (instead of production log1p antiderivative).
Relative tolerance 2e-12 for fixture and 1e-10 for derivative/units.

With T=220 F, Pb=3000 psia, S=10 wt%:

| p psia | Bg RB/scf | Bw RB/STB | Cl psi^-1 | Cw psi^-1 |
|---|---|---|---|---|
| 2000 | .0012 explicit | 1.04324504722 | 2.79902486553e-6 | 6.18676127929e-6 effective |
| 4000 | None | 1.03821622709 | 2.69299859239e-6 | 2.69299859239e-6 liquid |

Tests cover both branches/Pb, Cw jumps, value continuity, relation to previous
APIs, factor two in Bg, units, incompatible records, non-finite values and
viscosity acknowledgement. They are not field validation.

Public rejections `WaterInputError` with code/field: `invalid_number`,
`invalid_domain` and inherited errors; also `missing_gas_volume_factor`,
`standard_condition_mismatch`,
`gas_state_mismatch`, `unused_gas_volume_factor`, `numeric_range`.
No partial results; missing/unknown arguments give TypeError.

## Water item evaluation

In the declared domain and with explicit inputs/acknowledgements, #21/#79/#84
and this assembly cover the five requested properties, Bw/rho/Rsw/Cw/mu, in both
branches. This satisfies «Water PVT correlations in the compared domains» **as a
bounded approximate-correlation contract**, not as autonomous thermodynamic
closure or legacy parity. TODO and catalog are not modified.

Exclusions: prediction of Bg/Pb/composition, viscosity with dissolved gas,
solutions of other salts or CO2/H2S, vapor/precipitation, trapped gas or kinetics,
energy, multiphase balance, extrapolation and ranges outside the contract.
Cl below Pb is the published approximation, not a derivative adjusted to match
Eq. 49; the effective assembly keeps its published uncertainty.

## Stable public function

`wellkit.fluids.water`, also `wellkit.call` operation contract 1, is stable, with
`WaterState`, `WaterEquilibrium` and the input record `FreeGasVolumeFactor`.

The viscosity correlation is chosen inside: it is
`water_viscosity_kestin`, for methane-free NaCl brine. The result names it in
`viscosity_model` (`kestin_khalifa_correia_1981`) and gives the range in which `water` applies it in
`viscosity_temperature_range_c` (20–150), `viscosity_pressure_range_mpa` (1–30) and
`viscosity_molality_range_mol_kg` (0–5.4).

| Limit | Origin |
|---|---|
| 200 °F | lower end of Osif's data |
| 250 °F | upper end of McCain's salinity factor for Rsw |
| 1000 psia | lower end of Osif's and McCain's data |
| 30 MPa | upper end of `water_viscosity_kestin`; limits only the viscosity |
| 10000 psia | upper end of McCain's Rsw |
| Pb 5000 psia | upper end of McCain's Bw |
| 200 000 mg/L | upper end of Osif's data, after the conversion with the stock-tank brine density; about 17.7 wt% |
| 26 wt% | Wellkit's choice; the Osif limit binds first |

Outside a limit the code is `invalid_domain` and the message names the field and the
limit. The salinity rejection also gives the `salinity_weight_percent` sent.

Evidence. Osif's original was not read.

- No published worked example of the whole state lies inside its range. Each part has
  its own case: Bw and Rsw in [McCain water](pvt-water.md), viscosity in
  [Kestin](pvt-water-state.md), liquid and effective compressibility below.
- Published worked example of Osif and of equations 60–61: T. A. Blasingame, Texas A&M PVT notes (1988), pp. A-60 to A-63,
  example A-10, 200 °F and 2000 psia: 2.391e-6 and, below Pb = 2620 psia with
  Bg 8.435e-3 rcf/scf, 4.996e-6 psi⁻¹. The page prints T=220 in the Osif line; the
  numbers correspond to 200 °F. It takes 20 wt% as 200 000 mg/L. `water` converts it
  to 229 960 mg/L and refuses it, so these two numbers are tested on the private
  functions.
- Reprints of the Osif equation that agree: McCain (1991), p. 270, equation 59; the
  Blasingame notes, p. A-57; and PetroWiki,
  [Produced water compressibility](https://web.archive.org/web/2023/https://petrowiki.spe.org/Produced_water_compressibility),
  which cites Osif (1988) and prints 7.033, 541.5 (salinity in g/L), −537 and 403300,
  fitted for 1000–20 000 psia, 0–200 g/L NaCl and 200–270 °F.
- Pure-water density against the NIST Chemistry WebBook, 200–250 °F every 10 °F at
  1000, 2000, 3000, 4000 and 4351 psia, with Pb = p and Pb = 1000 psia:
  −0.67 % to +0.01 %; and at 5000–10000 psia every 1000 psia, with Pb = 1000, 3000 and
  (at 5000) 5000 psia: −0.66 % to +0.03 %.
- Definitions: density is stock-tank density over Bw; liquid Cw agrees with the Osif
  equation written out and with −dln Bw/dp by numerical derivative; Cw below Pb agrees
  with Cl + (Bg/Bw) dRsw/dp where the derivative is taken numerically from the public
  Rsw function.

Tests: [test_stable_water_gas.py](../tests/test_stable_water_gas.py).
