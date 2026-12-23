# Water in equilibrium: saturated Bw/density and integrated liquid branch

## Status and scope

TODO, `water.py` and `pvt-water.md` were reviewed: #4 provides liquid viscosity,
#15 saturated Bw/density and #21 Rsw/Cw with their explicit bases. No previous API
is modified. The new module composes Bw/density/Rsw in two regimes with supplied
Pb, including undersaturated Bw/density derived from the liquid compressibility
correlated by Osif as reproduced by McCain.

The broad item «Water PVT correlations in the compared domains» remains
**partial**. The volumetric/Rsw subset defined here is verified, but an autonomous
preparation with all simultaneous properties is not delivered:
viscosity of #4 is restricted to 100–167°F and the Osif equation used here to
200–270°F; their intersection is empty. Neither is extrapolated nor is external
compressibility introduced to hide that gap. Total Cw below Pb still requires Bg
and a coherent liquid basis in the explicit API of #21; this module does not
predict it.

It is not recovery of an additional empirical Bw correlation: the undersaturated
branch is a **derived integration** of an already published Cw correlation,
anchored to saturated Bw. No adjusted coefficients or external data, legacy
implementation/data or dependencies are added. There is no viscosity in this
output.

## Sources and decisions

W.D. McCain Jr. (1991), *Reservoir-Fluid Property Correlations—State of the Art*,
SPE18571, [DOI10.2118/18571-PA](https://doi.org/10.2118/18571-PA),
[TAMU public PDF](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_03A/Lecture_Refs_%28pdf%29/P324_Mod1_02_McCain_%28SPE_18571%29.pdf).
Pages 269 and 270 (PDF 4/5) were visually inspected: table 1, equations 49–59 and
62–65. The standard volume/density definition was also verified in McCain (1990),
*The Properties of Petroleum Fluids*, ch. 16, pp. 446–449,
[chapter text](https://ro.scribd.com/document/346492896/Properties-of-Water-Mccain-1990).
Public equations are used, without copying experimental examples from those sources.

The printed liquid identity is `Cw=-(1/Bw)(dBw/dp)_T=(1/rho)(d rho/dp)_T`.
Equation 59 reproduces Osif; reading its original article is not claimed:

```
Cw(p) = 1/H(p)
H(p) = 7.033*p + 0.5415*S_mgL - 537*T + 403300
```

T in °F, p absolute in psia, Cw in psi^-1. Definition and this correlation, not an
equation recovered from software, justify the following derivation.

## Derivation and continuity at Pb

A brine with constant composition and maximum dissolved inventory corresponding to
Pb is declared. For p<=Pb the liquid phase is saturated in equilibrium:
public APIs of #15 and #21 are called at pressure p. Volume or density of a free
liquid–gas mixture is not modeled. For p>Pb Rsw(Pb) is kept and the brine is
undersaturated; its fixed liquid mass/composition allows integrating Cw.

With `B_b=Bw_saturated(T,Pb)` and `rho_b=rho_st/B_b`:

```
I = integral_Pb^p Cw(u) du = ln[H(p)/H(Pb)]/7.033
Bw(p) = B_b*exp(-I)
rho(p) = rho_b*exp(I) = rho_st/Bw(p)
Rsw(p) = Rsw(Pb)
```

I is evaluated as `log1p(7.033*(p-Pb)*Cw(Pb))/7.033` to avoid precision loss near
Pb. Public Osif API of #21 is reused at Pb, and existing saturated APIs.
For p=Pb the saturated branch is chosen and for p→Pb+ I→0; Bw, rho and Rsw are
continuous by construction. The p→Pb- limit is also verified through the saturated
branch. Continuity of derivatives is not forced nor is total saturated Cw claimed
equal to liquid Cw at the boundary.

The relation rho*Bw=rho_st keeps McCain's density approximation already adopted
by #15; no gas-mass term is added nor is it presented as an exact compositional
balance of all phases. Pb is given by the caller: it is not inferred from oil,
gas, temperature or Rsw. Values p<Pb mean the liquid phase re-equilibrates, not
that trapped gas or supersaturation is imposed.

## Salinity: chosen conversion, not ppm=mg/L identity

Table 1 gives `S_mgL=rho_st[g/cm3]*S_wt%*10000`. The new API requires confirming
`salinity_basis='wt_percent_mccain_stock_density'`. This declares that the standard
density of equation 52 is used to convert **mass** percentage of solids to mg per
liter of standard brine. Applying lbm=0.45359237 kg and ft=0.3048 m:

```
rho_st_g_cm3 = rho_st_lbm_ft3 * 0.45359237/(0.3048^3)/1000
S_mgL = rho_st_g_cm3 * S_wt% * 10000
```

Output includes S_mgL. Reservoir density or an implicit density equal to 1 is not
used. mg/L labeled as wt%, or an alternative basis, is not accepted. The density
correlation is part of this chosen conversion; it does not replace measured
composition or density analysis. Previous APIs requiring mg/L keep their contract,
without new conversions or hidden changes.

## Inputs

```python
from wellkit._kernels.pvt.water_equilibrium import equilibrium_mccain_osif

for pressure in (2000, 3000, 7000):
    state = equilibrium_mccain_osif(
        temperature_f=220, pressure_psia=pressure,
        salinity_weight_percent=10, bubble_point_psia=3000,
        salinity_basis='wt_percent_mccain_stock_density',
    )
    print(state.regime, state.bw_rb_stb, state.density_lbm_ft3, state.rsw_scf_stb)
```

All arguments are required and keyword-only. Finite Python int/float, without
bool, None or text; out-of-domain values are rejected:

| Field | Inclusive domain and meaning |
| --- | --- |
| temperature_f | 200–250°F: intersection with Rsw/saturation and Osif |
| pressure_psia | 1000–10000 psia absolute |
| bubble_point_psia | 1000–5000 psia, anchor inside saturated Bw domain |
| salinity_weight_percent | 0–26 g solids per 100 g brine |
| S_mgL conversion | Also <=200000 mg/L for Osif; not a rectangular wt% domain |

Below Pb, p<=Pb<=5000 keeps the saturated call in range. Above Pb, saturated Bw is
evaluated only at Pb; its polynomial is **not extrapolated** to high pressure.
High pressure is covered by Osif and by the Rsw contract that freezes content.
Denominator H is positive in this domain; there is no internal pole.

The public `fluids.WaterEquilibrium` names `formation_volume_factor_rb_stb`,
`solution_gwr_scf_stb` and `formation_volume_factor_model`; the names here are
those of the private kernel record.
WaterEquilibrium is immutable. It returns Bw in RB/STB, liquid densities in
lbm/ft³, Rsw in scf/STB, S converted to mg/L, regime and Bw provenance.
Shared volumetric bases are 60°F/14.65 psia. `regime='gas_saturated'` for p<=Pb
and `'undersaturated'` for p>Pb. bw_model distinguishes equation 49 from
`integrated_osif_eq59_from_pb`; it does not allow confusing derivation and fit.
Total saturated Cw or viscosity outside its contract is not returned.

Existing WaterInputError(ValueError) errors with code/field:

- invalid_number: type/finiteness; T,p,S,Pb validated in that order.
- invalid_domain: limits of those fields; also converted_salinity_mg_l when
  conversion exceeds 200000. All are checked before choosing a branch.
- unsupported_salinity_basis: label other than required declaration.
- numeric_range: non-representable result (evaluator guard).

Missing/unknown arguments produce TypeError; for example there is no ignored
external_cw_per_psi. Alternative units are not received nor are Pb or gas
speciation, CO2/H2S, precipitation or vapor computed.

## Synthetic cases and acceptance

`cases/pvt-water-equilibrium.json` uses 80-digit Decimal, independent polynomial
expansion and `ln H(p)-ln H(Pb)` for integration, not production log1p/Cw(Pb)
expression. New states only: p below/at/above Pb with T220°F, S10wt%, Pb3000;
and two additional fresh/saline cases. Expected numbers as strings for portability.
Comparison uses 3e-12 relative/1e-13 absolute.

API tests: both regimes, values adjacent to Pb, constant Rsw above Pb, rho*Bw,
derivatives of log(Bw)/log(rho) against Cw, independent Simpson integration of the
original denominator, salinity conversion, boundaries and rejections. It is checked
that the viscosity API still rejects T220°F. Polynomials are not normalized to force
reference values or smooth the boundary.

Arithmetic accuracy is not combined experimental precision: Osif reproduced by
McCain provides no error estimate; limitations of inherited contracts are kept.
A real fluid is not validated nor are continuous derivatives guaranteed. A verified
liquid compressibility correlation in the accepted viscosity range is missing, or
a high-temperature viscosity with compared primary pressure correction; autonomous
assembly of Cw below Pb with Bg remains outside. An external Cw is not counted as
recovery of either correlation.

## Package verification

Checkout suite; wheel without deps, clean venv --no-deps without system-site-packages,
tests/fixtures copied outside repo and `python -I -m unittest discover -s tests -v`.
Also run the literal example with -I, confirm site-packages, module hash equal to
source and empty Requires-Dist. Exact SHA, wheel digest and results in PR. Other
systems/Python, real composition, field data and parity with historical selectors
are not verified. The broad item remains partial.
