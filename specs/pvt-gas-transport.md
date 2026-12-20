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

## Original sources and version

1. Lee, A.L., Gonzalez, M.H. and Eakin, B.E., *The Viscosity of Natural Gases*, JPT
   18(8), 997–1000 (1966), [DOI](https://doi.org/10.2118/1340-PA).
   The [publicly reproduced original](https://www.academia.edu/29781399/The_Viscosity_of_Natural_Gases)
   was read and the [crop of equations 6–9](https://figures.academia-assets.com/50234255/figure_002.jpg) visually inspected.
   The [public transcription of the same original](https://es.scribd.com/document/1065675256/1966-natural-gas-viscosity)
   allows checking nomenclature and scope. Coefficients are not inferred from
   ambiguous text: the crop distinguishes 9.4, 0.02, 209, 19, 986 and the rest.
   It is the variant fitted with estimated densities described in that article,
   not equations 2–5 nor a later refit by other authors.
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

The article studies 100–340 °F and 100–8000 psia. That T,p range is admitted, with
559.67–799.67 °R inclusive and inclusive pressure limits. The contract additionally
restricts M to 20–24 g/mol and rho to 0.01–0.30 g/cm³: it is a conservative
envelope for use of this port for light mixtures, not published global mass or
density limits. The article does not declare a complete independent domain for
M and rho; validating all high-gravity gas or the whole Cartesian product of
inputs is not intended. The caller establishes a light dry/sweet gas and
physically coherent density; range checks do not certify phase stability. Values
outside this envelope are not admitted even if the formula yields a number.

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
| `INVALID_NUMBER` | Wrong type, boolean, non-finite or integer not convertible to float |
| `OUTSIDE_DOMAIN` | Non-positive field or outside viscosity interval |
| `UNSUPPORTED_GAS` | Gas statement other than True |
| `UNREPRESENTABLE_RESULT` | Non-finite result or density/viscosity rounded to zero |
| `NONPOSITIVE_COMPRESSIBILITY` | Computed Cg <=0 |

A missing or unknown argument raises `TypeError`. Failure is total, without global
state or partial result. Outputs add no rounding.

## Synthetic fixture and acceptance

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
