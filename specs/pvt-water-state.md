# Water liquid state: bounded NaCl viscosity composition (partial)

## Status and scope

`wellkit.fluids.water_viscosity_kestin` is stable. This contract also describes
the liquid composition used by the stable `wellkit.fluids.water`.

Primary viscosity source: J. Kestin, H.E. Khalifa, R.J. Correia (1981),
[Tables of the Dynamic and Kinematic Viscosity of Aqueous NaCl Solutions](https://doi.org/10.1063/1.555641),
J. Phys. Chem. Ref. Data 10, 71–87;
[public NIST original](https://srd.nist.gov/JPCRD/jpcrd176.pdf), pp71–75,
Eqs1–10 and constants on p73. This summarizes the measured correlation of
[Kestin et al. (1978)](https://doi.org/10.1021/je60079a011).
Equations 4 and 5 print the exponent 2. Using the summation index i as the
exponent reproduces the 1981 tables. Table 1 gives the reference viscosity
of 1002 in microPa s. The reported standard deviation against experimental
measurements is about 0.5%.

[Spivey, McCain & North (2004)](https://doi.org/10.2118/04-07-05)
was checked as a candidate. Its viscosity extension uses Kestin below 125 C,
so it is unnecessary in the selected intersection (93.333–121.111 C).
No Spivey high-temperature extrapolation is implemented.

For Bw, density, Rsw, stock salinity conversion and Osif liquid Cw see
[pvt-water-equilibrium](pvt-water-equilibrium.md) and
[pvt-water](pvt-water.md): McCain1991, SPE18571, Eqs49–59.

## Viscosity contract

`water_viscosity_kestin(*, temperature_c, pressure_mpa, nacl_molality,
extrapolate_beyond_measurements=False) -> float` returns cP.
The versioned operation `fluids.water_viscosity_kestin` takes the same named
inputs and returns the viscosity in the standard JSON float envelope.
Temperature is C, pressure is **absolute MPa**, molality is mol NaCl per kg
**pure H2O**, not per kg solution. Bounds are inclusive: 20–150 C, p*–35 MPa,
0–6 mol/kg, the range of the 1981 tables. The liquid contains only water and
NaCl; dissolved methane is excluded.

p* is 0.1 MPa or the vapour pressure of the solution, whichever is higher
(1981, p73). The vapour pressure is that of Haas, J.L. (1976),
[USGS Bulletin 1421-A](https://pubs.usgs.gov/bul/1421a/report.pdf), pp. A4–A8,
which the authors name for it (their reference 4 cites the companion 1421-B),
with a stated standard error of 0.32 %. With t in C and m in mol/kg:

```
T = t+273.15
a = 1 + 5.93582e-6*m - 5.19386e-5*m² + 1.23156e-5*m³
b = 1.15420e-6*m + 1.41254e-7*m² - 1.92476e-8*m³ - 1.70717e-9*m⁴ + 1.05390e-10*m⁵
ln T0 = ln T / (a + b*T)
z = T0+0.01;  y = 647.27-T0;  w = z²-293700
ln p_bar = 12.50849 - 4616.913/z + 3.193455e-4*w/z*(10**(1.1965e-11*w²) - 1)
           - 1.013137e-2*10**(-5.7148e-3*y**1.25)
p_vapour_MPa = p_bar/10
```

The measurements end at 30 MPa and 5.4 mol/kg (1981, pp71–72). The authors allow
"limited extrapolation in the pressure-temperature plane", and their tables also
extend past the measured molality. They estimate ±0.5 % for the tabulated values,
and for the correlation on the basis of the data; no separate figure is given
beyond the measurements.

Above 100 C the printed p* columns do not follow their footnote exactly: they
agree within 0.05 microPa s with Eqs1–10 evaluated at 0.1 MPa, and differ by up
to 0.14 microPa s (below 0.1 %) from the same equations at the vapour pressure.
The floor follows the footnote.
Above either limit the call is refused (`extrapolation_required`) unless
`extrapolate_beyond_measurements` is `True`. The keyword is a strict boolean
(`invalid_option`) and changes no value. Outside the tables the call is refused
in both cases (`invalid_domain`). The stable `water` keeps to 30 MPa: above it
`viscosity_cp` is None.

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
`WaterLiquidState` with the nested private kernel record `WaterEquilibrium` (the
public record of that name uses `formation_volume_factor_rb_stb` and
`solution_gwr_scf_stb`), liquid Cw (psi^-1),
viscosity (cP), molality and explicit basis labels.

Required acknowledgements:

- `salinity_basis='wt_percent_mccain_stock_density'`: inherited #79 convention.
  For this new API wt% must specifically mean NaCl/(NaCl+H2O) mass percent.
- `viscosity_basis='methane_free_nacl_surrogate'`: viscosity neglects dissolved
  gas although the equilibrium inventory includes Rsw. This is an acknowledged
  engineering surrogate, not a fully consistent methane/brine transport EOS.

Intersection: 200–250 F, 1000 <= Pb <= 5000 psia, Pb <= p <= 10000 psia; the
viscosity is None above 30 MPa (about 4351.13 psia). Plus #79's converted salinity <=200000 mg/L and inherited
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

Below Pb is rejected as `unsupported_regime`. This API does not silently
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
importing production code. Range tests use printed values of Tables 1, 3, 12 and 13 to 0.1 microPa s and
printed vapour pressures of Haas Tables 1, 9 and 18, with 0.05 microPa s
tolerance, and 0.15 for p* above 100 C. Tests exercise pressure sign, zero-salt limit,
boundaries, rejection, primary-table unit checks, #79 reuse, Pb right continuity
and a central numerical derivative of the composed Bw. Binary64 comparisons
use 1e-14 absolute for synthetic viscosity and 1e-7 relative for derivative.
These check transcription and numerics, not field performance or gas effects.
