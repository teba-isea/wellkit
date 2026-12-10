# Water liquid state: bounded NaCl viscosity composition (partial)

## Scope and sources

`petro_methods._kernels.pvt.water_state` adds two keyword-only entry points; it changes
none of the existing water APIs. No dependencies, fit, EOS, field calibration,
vendor code or recovered data are used.

Primary viscosity source: J. Kestin, H.E. Khalifa, R.J. Correia (1981),
[Tables of the Dynamic and Kinematic Viscosity of Aqueous NaCl Solutions](https://doi.org/10.1063/1.555641),
J. Phys. Chem. Ref. Data 10, 71–87;
[public NIST original](https://srd.nist.gov/JPCRD/jpcrd176.pdf), pp71–75,
Eqs1–10 and constants on p73. This summarizes the measured correlation of
[Kestin et al. (1978)](https://doi.org/10.1021/je60079a011).
The original 1978 polynomial expressions and 1981 tables resolve two printing
issues in the 1981 reproduction: the powers in Eqs4/5 are polynomial index i
(the scan appears to print 2); the reference 1002 is **microPa s**, as explicitly
labelled in Tables1/2, rather than 1002 Pa s. Tests check both water and salt
against those tables to detect these errors. Reported experimental uncertainty
is approximately 0.5%; numerical precision is not an accuracy claim.

[Spivey, McCain & North (2004)](https://doi.org/10.2118/04-07-05)
was checked as a candidate. Its viscosity extension uses Kestin below 125 C,
so it is unnecessary in the selected intersection (93.333–121.111 C).
No Spivey high-temperature extrapolation is implemented.

For Bw, density, Rsw, stock salinity conversion and Osif liquid Cw see
[pvt-water-equilibrium](pvt-water-equilibrium.md) and
[pvt-water](pvt-water.md): McCain1991, SPE18571, Eqs49–59.

## Viscosity contract

`viscosity_kestin(temperature_c, pressure_mpa, nacl_molality) -> float` returns cP.
Temperature is C, pressure is **absolute MPa**, molality is mol NaCl per kg
**pure H2O**, not per kg solution. Bounds are inclusive: 20–150 C, 1–30 MPa,
0–5.4 mol/kg. The pressure floor conservatively excludes the vapor region
without adding a vapor-pressure correlation. Reject outside; no extrapolation.
The liquid contains only water and NaCl; dissolved methane is excluded.

With t in C, m in mol/kg, p in MPa, d=20−t:

```
W = (1.2378*d - 1.303e-3*d² + 3.06e-6*d³ + 2.55e-8*d⁴)/(96+t)
A = .03324*m + .003624*m² - .0001879*m³
B = -.0396*m + .0102*m² - .000702*m³
beta_w = -1.297 + .0574*t - .000697*t² + 4.47e-6*t³ - 1.05e-8*t⁴
ms = 6.044 + .0028*t + .000036*t²
r = m/ms
beta = beta_w + (.545+.0028*t-beta_w)*(2.5*r-2*r²+.5*r³)
mu_cp = 1.002 * 10**(A+(1+B)*W) * (1+beta*p/1000)
```

Beta is in GPa^-1; `/1000` converts MPa to GPa. Natural logarithms must not
replace log10 in this correlation. Zero salinity recovers the pure-water
pressure correction, including its negative slope near 20 C.

## Composed liquid state

`liquid_state(temperature_f, pressure_psia, salinity_weight_percent,
bubble_point_psia, salinity_basis, viscosity_basis)` returns immutable
`WaterLiquidState` with nested public `WaterEquilibrium`, liquid Cw (psi^-1),
viscosity (cP), molality and explicit basis labels.

Required acknowledgements:

- `salinity_basis='wt_percent_mccain_stock_density'`: inherited #79 convention.
  For this new API wt% must specifically mean NaCl/(NaCl+H2O) mass percent.
- `viscosity_basis='methane_free_nacl_surrogate'`: viscosity neglects dissolved
  gas although the equilibrium inventory includes Rsw. This is an acknowledged
  engineering surrogate, not a fully consistent methane/brine transport EOS.

Intersection: 200–250 F, 1000 psia <= Pb <= p <= 30 MPa absolute
(about 4351.13 psia), plus #79's converted salinity <=200000 mg/L and inherited
0–26 wt% bounds. The independent viscosity molality bound also applies.
The adopted NaCl molar mass is 58.44277 g/mol, and
`m=1000*w/(58.44277*(1-w))`, w=wt%/100. This mass conversion is separate from
#79's **stock-density-dependent** mg/L conversion for Osif. No ppm, mg/L or
psig aliases are accepted. psi->MPa uses exact lbm, standard g and inch definitions;
F->C uses (F−32)*5/9.

Bw/rho/Rsw reuse #79. Cw uses the public Osif API with the same stock mg/L.
Above Pb it equals −d ln Bw/dp = d ln rho/dp for the integrated liquid branch.
At Pb, the returned Cw is explicitly the **right-hand liquid derivative**;
#79 retains its saturated boundary value and model label. Continuity of value
does not imply continuity of derivatives with the saturated branch.

Below Pb is rejected as `UNSUPPORTED_REGIME`. This API does not silently
substitute a liquid Cw for the effective gas-liberating compressibility.
The pre-existing separate below-Pb API still requires caller Bw, liquid Cw and
Bg in RB/scf at 60 F/14.65 psia. It is not composed here. Viscosity of a gas-loaded
brine, saturated state closure, and other salts remain open. Thus the broad
water-state capability remains **partial**; this PR completes only the bounded
pressure-dependent NaCl viscosity and acknowledged liquid composition.

Invalid/nonfinite/bool inputs and domains raise public `WaterInputError` with
code/field. There is no default regime or salinity/viscosity acknowledgement.

## Verification

Synthetic fixture uses 60-digit Decimal direct sums and exp(log(10)*x), without
importing production code. Tests exercise pressure sign, zero-salt limit,
boundaries, rejection, primary-table unit checks, #79 reuse, Pb right continuity
and a central numerical derivative of the composed Bw. Binary64 comparisons
use 1e-14 absolute for synthetic viscosity and 1e-7 relative for derivative.
These check transcription and numerics, not field performance or gas effects.
