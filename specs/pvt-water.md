# Water PVT: Bw, density, Rsw and Cw

## Sources and decisions

W.D. McCain Jr., *Reservoir-Fluid Property Correlations—State of the Art*, SPE 18571,
SPE Reservoir Engineering, May 1991, pp. 266–272, [DOI](https://doi.org/10.2118/18571-PA).
The [complete manuscript hosted at TAMU](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_03A/Lecture_Refs_%28pdf%29/P324_Mod1_02_McCain_%28SPE_18571%29.pdf)
was read, particularly p. 270 (PDF p. 5), equations 49–61, and nomenclature p. 271.


## Bw and density: saturated brine contract

`volumetrics_mccain` adds equations 49–52, p. 269 of the same article.
McCain, *The Properties of Petroleum Fluids*, 2nd edition (1990), chapter 16,
pp. 446–449, [accessible original](https://ro.scribd.com/document/346492896/Properties-of-Water-Mccain-1990)
was also read. The volumetric procedure narrative and density example fix 60 °F and
14.65 psia; figures round pressure to 14.7 psia. The explicit numeric convention of
the narrative is adopted, without converting or readjusting coefficients. Another
software's example standard condition is not taken.

```text
dT = -0.010001 + 0.000133391 T + 0.000000550654 T²
dp = -1.95301e-9 pT - 1.72834e-13 p²T - 3.58922e-7 p - 2.25341e-10 p²
Bw = (1 + dp)(1 + dT)
rho_st = 62.368 + 0.438603 S + 0.00160074 S²
rho = rho_st / Bw
```

The article reports scope up to 260 °F and 5000 psia, with 2% agreement against
limited published Bw data. The book describes the volumetric correlation for
gas-saturated brines and approximate compensation of the solids effect. The
contract uses only 100–260 °F, 1000–5000 psia and 0–26 wt% inclusive, a conservative
subset; it claims no new lower scientific limit nor extends this correlation to
undersaturated states. Salinity is mass percent of dissolved solids.
Although Bw does not numerically depend on S, S is required and validated so as not
to hide the approximation domain.

```python
from wellkit._kernels.pvt.water import volumetrics_mccain
result = volumetrics_mccain(
    temperature_f=150, pressure_psia=2500,
    salinity_weight_percent=5, gas_saturated=True,
)
# result.bw_rb_stb: barrels at T,p per barrel at 60 °F / 14.65 psia
# result.density_lbm_ft3: density at T,p
# result.stock_tank_density_lbm_ft3: reference density
```

The public `fluids.WaterVolumetrics` names the first value
`formation_volume_factor_rb_stb`; this section describes the private kernel record.
Output `WaterVolumetrics` is an immutable dataclass with those three `float`s and
`standard_temperature_f=60.0`, `standard_pressure_psia=14.65`. Bw=1 is not forced
at the reference nor is evaluation outside the range accepted to obtain it. The
published regression is kept, without normalization or added rounding.

The three numeric arguments are required, keyword-only and and must be real, finite numbers. Booleans are rejected. All are checked before their ranges, in order T,p,S.
Then `gas_saturated is True` is required; any other value, including 1, produces
`unsupported_phase` in `gas_saturated`. Existing numeric codes keep their meaning.
The caller establishes equilibrium and phase; saturation, Pb, gas composition or
gas release are not computed. No model is offered for CO2/H2S solutions,
precipitation, vapor or multiphase mixtures. The API is a reproducible calculation
contract, without field suitability promise.

The `volumetrics` fixture section contains six
synthetic states: combinations of extremes and two interiors. The oracle computes
with 60-digit Decimal the expansion `1+dT+dp+dT*dp`, Horner polynomials and division
for density. It is compared with relative tolerance 1e-12. Tests also reject the
float immediately outside each extreme through `nextafter`; they verify mandatory
gas state, non-finite values, density increase with salinity and the mass relation
rho*Bw=rho_st. These tests certify arithmetic and transcription within contract,
not experimental validation of every limit.

Additional Rsw and Cw contracts are defined below; none of their external
properties is inferred from the `gas_saturated=True` statement.

## Rsw: equations 53–57

Equations and their domain were read on p. 269 of the TAMU original; units
Rsw=scf/STB, S=wt% and T=°F are in nomenclature p. 271. The contract keeps the
standard volume convention 60 °F / 14.65 psia explicit in gas equations of the
same article and the documented water barrel reference. It does not allow changing
it by parameters nor mixes scf referred to other conditions.

```text
A = 8.15839 - 0.0612265 T + 0.000191663 T² - 2.1654e-7 T³
B = 0.0101021 - 7.44241e-5 T + 3.05553e-7 T² - 2.94883e-10 T³
C = -1e-7 (9.02505 - 0.130237 T + 8.53425e-4 T²
           - 2.34122e-6 T³ + 2.37049e-9 T⁴)
F = 10^(-0.0840655 S T^(-0.285854))
Rsw = (A + B pe + C pe²) F; pe = min(p, Pb)
```

`solution_gas_mccain(temperature_f=..., pressure_psia=...,
salinity_weight_percent=..., bubble_point_psia=...)` returns `float` in scf/STB.
All arguments are required and keyword-only. T=100–250 °F, p and Pb=1000–10000 psia,
S=0–30 wt%, inclusive. It is the intersection of the polynomial domain and the
saline correction, also for S=0; another range is not silently activated for fresh
water. The source reports graphical fit of 5% for the polynomial and 3% for the
correction, without a new combined estimate.

Below Pb, saturated solution capacity at p is evaluated; at Pb it is evaluated at
Pb; above Pb the contract keeps dissolved content at the Pb value. A liquid state
in equilibrium with the corresponding gas is assumed, without trapped gas or
kinetic supersaturation. Pb is supplied by the caller, not from an oil API.
CO2/H2S, gas composition or depletion composition changes are not modeled. Output
is dissolved content, not a produced-gas balance.

## Cw at/above Pb: equation 59 (Osif, reproduced by McCain)

```text
Cw = 1 / (7.033 p + 0.5415 SmgL - 537 T + 403300)
```

`compressibility_above_bubble_point_osif(temperature_f=..., pressure_psia=...,
salinity_mg_l=..., bubble_point_psia=...)` returns `float` in psi^-1. The formula
printed in McCain p. 270 was read, not Osif's original article; attribution
indicates that provenance. T=200–270 °F, p and Pb=1000–20000 psia,
SmgL=0–200000 mg/L, inclusive. It only admits p>=Pb; equality represents the limit
from the liquid branch. The source provides no accuracy estimate for this
correlation. Inclusive limits are the contract's numerical decision.

`salinity_mg_l` means mass of solids per liter of brine on the reference
concentration basis of table 1, not per liter at reservoir conditions.
It is not equivalent to ppm or wt%. It is not automatically converted using an
implicit density: the API requires the datum in mg/L. The denominator is positive
over this entire input rectangle, with minimum 265343, so there is no interior pole.

## Cw below Pb: explicit assembly of equations 60–61

```text
dRsw/dp = (B + 2 C p) F
Cw = Cl + (Bg / Bw) (dRsw/dp)
```

```python
from wellkit._kernels.pvt.water import compressibility_below_bubble_point_mccain
cw = compressibility_below_bubble_point_mccain(
    temperature_f=220, pressure_psia=3000, salinity_weight_percent=10,
    bubble_point_psia=5000, bw_rb_stb=1.04, bg_rb_scf=0.001,
    liquid_compressibility_per_psi=3.5e-6,
)
```

T,p,S,Pb have the domain and units of Rsw, but p<Pb is required. The three external
fields are required, finite and strictly positive: Bw in RB/STB, Bg in RB/scf and
Cl in psi^-1. Cl represents the first liquid term of equation 60; it is no longer
total saturated compressibility. They must correspond to the same T,p and brine
and share Rsw standard conditions. The caller ensures their physical consistency;
the API checks types, domains and pressure relation, not provenance of those values.
No default Bg, gas gravity or salinity-conversion values are assigned. Rsw(Pb) is
not used for the derivative below Pb.

The source proposes approximating Cl with equation 59 and estimating Bg through a
gas of gravity 0.63; here both are external. The API is a verifiable assembly of
the equation, not a complete autonomous fluid preparation. The article describes
accuracy below Pb as unknown, order-of-magnitude. Continuity of Cw at Pb is not
promised: each function has an explicit branch, without smoothing.

## Validation and rejections of Rsw/Cw

Previous number and exception rules are kept. Rsw validates T,p,S,Pb type/
finiteness, then their domains in that order. Cw above Pb does the same with
T,p,SmgL,Pb and finally requires p>=Pb (`below_bubble_point`). Cw below Pb first
validates the Rsw state, then Bw,Bg,Cl type/finiteness and positivity in that order,
and finally requires p<Pb (`not_below_bubble_point`). Non-finite values and booleans
produce `invalid_number`, invalid domains `invalid_domain`. An overflowed result
from extreme external properties produces `numeric_range` in
`compressibility_per_psi`. Missing or unknown arguments raise `TypeError`.

The fixture adds sections without changing accepted cases: six Rsw, four Cw above
Pb and three below Pb. They are synthetic states with 70-digit Decimal oracle,
Horner polynomials and exp/log; the below-Pb oracle derivative is obtained by
symmetric difference of the quadratic polynomial, not by the production analytic
expression. Relative tolerance 1e-12. Tests exercise the public entry point, Rsw
freezing/continuity at Pb, separate Cw branches, types and non-finite values, values
immediately outside limits, missing external properties, numerical Rsw difference
and overflow. Transcription and arithmetic are verified, not experimental accuracy
or field applicability.

The broad item remains open: not all historical correlations or selectors are
reproduced. The linked separate module provides an Osif-derived undersaturated
subset; autonomous preparation of Cw below Pb with reconciled gas and concentration
remains outside.

## Stable volumetrics and solution gas functions

`wellkit.fluids.water_saturated_volumetrics_mccain` and
`wellkit.fluids.water_solution_gas_mccain`, also `wellkit.call` operations with
contract 1, are stable. The first returns `WaterVolumetrics` (Bw in RB/STB, densities
in lbm/ft³), the second Rsw in scf/STB. Salinity is weight percent of dissolved
solids, pressure is psia, temperature °F.

| Limit | Bw and density | Rsw | Origin |
|---|---|---|---|
| upper temperature | 260 °F | 250 °F | McCain p. 269. For Rsw it is the end of the salinity factor; the fresh-water polynomial is fitted to 340 °F, which Wellkit does not open |
| lower temperature | 100 °F | 100 °F | Bw: Wellkit's choice, McCain states no lower value. Rsw: McCain |
| pressure | 1000–5000 psia | 1000–10 000 psia | McCain; 1000 psia for Bw is Wellkit's choice |
| salinity | 0–26 wt% | 0–30 wt% | Rsw: McCain. Bw: McCain says the whole range of solids; 26 wt% is Wellkit's choice, kept because NaCl saturates near 26 wt% at surface conditions |

Outside these the code is `invalid_domain`. The volumetric function is for
gas-saturated brine and cannot detect p above Pb. McCain reports 2 % for Bw against
limited data, 5 % for the Rsw polynomial and 3 % for the salinity factor.

Evidence:

- Original: McCain (1991), pp. 269–270, equations 49–57, read. McCain takes them from
  an earlier book; the first publication of the coefficients was not verified.
- Published solved case: T. A. Blasingame, Texas A&M PVT notes (1988), pp. A-60 to A-62, example A-10, at 200 °F and
  2000 psia: Bw 1.0361 at 20 wt%, Rsw 11.137 fresh and 4.754 scf/STB at 20 wt%.
- Density has no worked example. Against USGS Bulletin 1421-C (Potter and Brown,
  1977), tables 15, 17 and 19, gas-free brine of 1, 5 and 9 wt% at 50–125 °C and
  100 and 200 bar, ±0.005 g/cm³, this gas-saturated density is lower by 0.5 to 1.2 %.
- Pure water against the NIST Chemistry WebBook, 100–260 °F every 10 °F at 1000,
  2000, 3000, 4000 and 5000 psia: −0.86 % to +0.09 %.
- Density is checked as stock-tank density over Bw with equation 52 written out.

Tests: [test_stable_water_gas.py](../tests/test_stable_water_gas.py).
