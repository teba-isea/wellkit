# Dry/sweet gas transport: density, viscosity and Cg

## Status and scope

Three independent APIs implemented in `wellkit._kernels.pvt.gas_transport`:
real-gas density with imposed Z, Lee–Gonzalez–Eakin viscosity (original 1966
variant, equations 6–9) and Cg with imposed derivative at fixed T and composition.
`gas_gravity.py`, `gas_z.py`, water and their accepted fixtures are not modified.

They advance «Gas properties from specific gravity». These magnitudes are covered
in the bounded contract; the broad item is not marked: other families/ranges and
an autonomous Cg preparation by derivative of a validated model remain. Selectors
are not recovered nor parity or field suitability guaranteed.
Composition and impurities are another capability and are not implemented here.

## Sources and decisions

1. Lee, A.L., Gonzalez, M.H. and Eakin, B.E., *The Viscosity of Natural Gases*, JPT
   18(8), 997–1000 (1966), [DOI](https://doi.org/10.2118/1340-PA).
   The 1966 original was not read. The equations are taken from the authors' own later
   monograph, Gonzalez, M.H., Eakin, B.E. and Lee, A.L., *Viscosity of Natural Gases*,
   Monograph on API Research Project 65 (1970), p. 17, equations 6–9, read as a page image on
   2026-12-24 in the Texas A&M
   [public course archive](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_24A/P324_24A_Web_Reference/Refs_PVT_%28v20230618%29.zip),
   file `[1970]_(PVT)_API_65_(Lee_Gonzalez_Eakin)_Viscosity_of_Natural_Gases.pdf`, PDF page 17.
   It is the variant fitted with estimated densities, not equations 2–5.
   Which set the 1966 paper prints is not settled: source 2 credits the 9.379 set to it. The
   name `lee_gonzalez_eakin_1966` in results means the set of the monograph.
2. Londono, Archer and Blasingame, *Simplified Correlations for Hydrocarbon Gas
   Viscosity and Gas Density*, SPE 75721 (2002),
   [TAMU original](https://blasingame.engr.tamu.edu/0_TAB_Public/TAB_Publications/SPE_075721_%28Londono%29_Gas_Density_y_Viscosity.pdf),
   p. 2, documents the density equation and R=10.732 in field units. Its viscosity
   coefficients 9.379/0.01607/etc. are not mixed with Lee 1966.
3. McCain (1991), SPE 18571, [TAMU original](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_03A/Lecture_Refs_%28pdf%29/P324_Mod1_02_McCain_%28SPE_18571%29.pdf),
   equation 20 and definition 33a/identity 34, underpin real gas and Cg. The
   isothermal definition is used, not a Kareem derivative inferred or
   approximated by default.

Only published equations are implemented through new code and synthetic cases;
no vendor software code, data or binaries are incorporated.

## Density and relative gravity

```python
from wellkit._kernels.pvt.gas_transport import density_from_z
rho = density_from_z(pressure_psia=2500, temperature_rankine=640,
    z_factor=0.85, molar_mass_g_mol=21.75, dry_sweet_hydrocarbon_gas=True)
```

`float` output in lbm/ft³:

```text
rho = p M / (Z R T)
R = 10.732 psia ft³ / (lbmol °R)
```

p is absolute pressure in psia, T absolute temperature in °Rankine, Z
dimensionless. M is supplied in g/mol, numerically equal to lbm/lbmol. It is molar
mass, not relative gravity or density. If starting from gravity relative to air,
the caller must provide their air molar-mass convention and calculate M explicitly.
The composed case chooses Mair=29 g/mol and gamma=.75, hence M=21.75 g/mol; there is
no hidden Mair value in the function.

The four numbers must be finite and strictly positive. The real-gas identity adds
no empirical domain of its own; the caller supplies valid Z at T,p and establishes
the gas phase. R is fixed with the published rounding indicated: it is not claimed
to be the exact universal constant. Standard conditions are not required because
no standard volume ratio is delivered. Evaluation separates exponents and mantissas
to avoid overflowed intermediate products that cancel.

## Original Lee 1966 viscosity

```python
from wellkit._kernels.pvt.gas_transport import viscosity_lee1966
mu_cp = viscosity_lee1966(pressure_psia=2000, temperature_rankine=650,
    molar_mass_g_mol=22, density_g_cm3=0.08, dry_sweet_hydrocarbon_gas=True)
```

```text
K = (9.4 + 0.02 M) T^1.5 / (209 + 19 M + T)
X = 3.5 + 986/T + 0.01 M
Y = 2.4 - 0.2 X
mu [micropoise] = K exp(X rho^Y)
mu [cP] = mu [micropoise] * 1e-4
```

T is absolute in °Rankine, M in g/mol and rho in g/cm³, not lbm/ft³. The caller
supplies density at the same T,p, composition and phase; the function does not
predict a second density. Pressure only checks range. Densities and molar masses
are not implicitly converted.

The monograph reports data of eight natural gases at 100–340 °F and 14.7–8000 psia,
with a standard deviation of 2.69 % and a maximum deviation of 8.99 % for equations
6–9. Blasingame, p. A-27, gives 100–8000 psia, 100–340 °F and 0.90–3.20 mol% CO2.
This function admits 100–340 °F (559.67–799.67 °R) and 100–8000 psia, inclusive.
Blasingame prints strict inequalities; admitting the endpoints, and keeping 100 psia
although the monograph's data start at 14.7 psia, are Wellkit's choices.

The molar mass is 16.6–22.31 g/mol inclusive. The monograph does not print it: the
compositions of its table III-1 give 16.60 g/mol for the lightest gas and 22.31 for
the heaviest (values computed here), written to one decimal without leaving either
gas out. Density is an input and must only be positive: it follows from p, T and M,
and the monograph tabulates from below 0.01 up to 0.3660 g/cm³. Range checks do not
certify phase stability, and the caller establishes a dry, sweet gas.

### Accuracy against measurements that are not in the fit

Methane with 5 % propane ([NIST ThermoML](https://trc.nist.gov/ThermoML/10.1021/je500857w.html), 13
points) and with 5 % n-butane ([NIST ThermoML](https://trc.nist.gov/ThermoML/10.1021/acs.jced.5b00635.html),
39 points): 52 points of 395–4517 psia and
100–303 °F, with the density that `gas_from_gravity` computes. Percent, calculated minus measured.
The numbers come from a separate study of 2026-12-24; no script in this repository repeats them.

| Points | Number | This set: mean, worst | The 9.379 set: mean, worst |
| --- | --- | --- | --- |
| All | 52 | +0.9, −5.2 | +3.2, +6.6 |
| 100 to 1000 psia | 6 | +2.3, +3.8 | +2.3, +3.6 |
| 1000 to 3000 psia | 22 | +1.6, +4.5 | +3.3, +4.7 |
| 3000 to 5000 psia | 24 | −0.2, −5.2 | +3.2, +6.6 |
| 100 to 160 °F | 18 | −1.3, −5.2 | +2.0, +3.6 |
| 160 to 250 °F | 25 | +1.2, +3.4 | +3.3, +4.3 |
| 250 to 340 °F | 9 | +4.1, +4.8 | +5.1, +6.6 |

On the same points pyResToolbox 3.10.3, which uses the 9.379 set, has mean +2.5 and worst +6.1, and
bluebonnet 0.2.2, with another equation, −12.5 and −29.2.

**Above about 4500 psia, or for gas heavier than 18.2 g/mol, the accuracy is not settled.** On
the authors' own gas of 22.31 g/mol at 100 °F this set is 6.9 % low at 3000 psia and 7.0 % low at 8000
psia, where the 9.379 set is 1.4 and 0.4 % low. Those are few values, and the tables do not say
which were measured. The coefficients stay as they are: inside the measured range this set is
closer, and the evidence for the other is outside it.

Empirical fit uncertainty is not confused with computation tolerance. Published
precision for specific mixtures is not promised for a new sample.

## Cg with explicit supplied derivative

```python
from wellkit._kernels.pvt.gas_transport import cg_from_z_derivative
cg = cg_from_z_derivative(pressure_psia=2500, z_factor=1.25,
    dz_dp_per_psi=0.0001, dry_sweet_hydrocarbon_gas=True)
```

`float` output in psi^-1:

```text
Cg = -(1/V) (dV/dp)_T = 1/p - (1/Z) (dZ/dp)_T
```

p absolute in psia and Z must be finite positive; `dz_dp_per_psi` is finite and
may be negative, zero or positive. It is derivative with respect to absolute
pressure in psi, at fixed absolute T, composition and gas amount. It is not
dZ/dPpr nor a derivative along a varying-temperature path. If it comes from
reduced coordinates, the caller must convert it through explicit Ppc.
No Kareem derivative is computed nor hidden numerical step used.

Only finite positive Cg is returned. A non-positive value is rejected, without
clipping it, as result incompatible with this stable compressible gas contract;
it is not equivalent to physical proof of real-gas instability. No special
relative precision guarantee is offered for nearly cancelled subtractions.

## Admitted gas, validation and rejections

In all three functions `dry_sweet_hydrocarbon_gas` must be exactly `True`: the
caller states a dry/sweet hydrocarbon gas phase without impurities requiring
corrections. Composition, dryness, sweetness or phase are not deduced from gamma,
M, rho or Z. CO2/H2S/N2/water, flash, liquid or multiphase regimes are not
implemented.

All arguments are required and keyword-only. All types/finiteness are validated
first in each signature order, then positivity or intervals, and finally the gas
statement. Finite `int`/`float` are accepted, not booleans.
`GasTransportInputError` inherits from `ValueError` and exposes stable `code` and
`field`.

| Code | Condition |
|---|---|
| `invalid_number` | Wrong type, boolean, non-finite or integer not convertible to float |
| `invalid_domain` | Non-positive field or outside viscosity interval |
| `unsupported_gas` | Gas statement other than True |
| `numeric_range` | Non-finite result or density/viscosity rounded to zero |
| `nonpositive_compressibility` | Computed Cg <=0 |

A missing or unknown argument raises `TypeError`. Failure is total, without global
state or partial result. Outputs add no rounding.

## Synthetic cases and acceptance

The [portable fixture](cases/pvt-gas-transport.json) contains four own density
states, four viscosity states, three Cg states and five rejections. An additional
case composes previous APIs with explicit air molar mass and converts density using
1 lbm=0.45359237 kg and 1 ft=0.3048 m before calling viscosity. It does not confuse
rho with gamma. The independent oracle uses 80-digit Decimal: first molar volume
for density, logarithmic form for viscosity and rational expression for Cg.
Relative tolerance 1e-12 (1e-11 for the composed case with Z from the previous fixture).

Cg is also verified through numerical derivative of volume of a synthetic
isotherm Z=1+a p, where Cg=1/[p(1+a p)], and with constant Z, Cg=1/p. Units,
imposed density, limits and immediately exterior floats, non-finite/booleans,
missing parameters and overflows are tested. The check is arithmetic and contract,
not new experimental validation nor field data.

Wheel in clean venv outside the checkout, confirmed import with Python -I, full
suite and public example are required. An autonomously validated Kareem model
derivative remains pending; the imposed-derivative contract is implemented.
Previous ranges are not widened nor the broad item marked.
