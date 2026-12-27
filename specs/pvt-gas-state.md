# Gas state by gravity: complete bounded dry/sweet contract

## Status and scope

`wellkit.fluids.gas_from_gravity` delivers end to end a single dry/sweet
hydrocarbon natural gas contract: molar mass, McCain pseudocriticals,
pseudoreduced coordinates, Kareem Z, Bg with explicit reference/Zsc, density,
Lee 1966 viscosity and isothermal compressibility Cg from the same Z model.

This contract covers «Gas properties from specific gravity» in the common domain
defined below. It does not require or promise to implement every alternative
correlation for that capability. Evidence allows proposing to close that item
with this explicit scope; this spec does not modify TODO.md.
The separate composition/impurities capability is not covered. Selector parity,
phase stability determined by the library or field suitability are not claimed.
All previous APIs and their independent domains are preserved.

## Sources and decisions

Existing APIs are composed without changing their formulas or units:

- [McCain pseudocriticals and Bg with imposed Z](pvt-gas-gravity.md): McCain (1991),
  SPE 18571, equations 20 and 23–25, [TAMU original](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_03A/Lecture_Refs_%28pdf%29/P324_Mod1_02_McCain_%28SPE_18571%29.pdf).
  McCain's pressure coefficient 131.0 is kept.
- [Explicit Z](pvt-gas-explicit-z.md): Kareem, Iwalewa and Al-Marhoun (2016),
  equations 14–15 and table 3, [original](https://link.springer.com/article/10.1007/s13202-015-0209-3).
  That version is kept, including the documented discrepancy with the article's
  numerical example; constants are not adjusted to match the example.
- [Transport](pvt-gas-transport.md): real-gas density with R=10.732 in field
  units; Lee–Gonzalez–Eakin (1966) viscosity, equations 6–9, and
  Cg=1/p-(dZ/dp)/Z. Primary references and conversions are in that spec.

Mair is explicitly supplied and bounded by contract to [28.964,29.0] g/mol,
between 28.964, a usual value for dry air, and the rounding 29 used
in McCain's equation 26. It is a choice of admitted numerical conventions,
not an air composition calculation. The public function defaults to 28.9647 g/mol,
dry air, and reports the value used; the private kernel has no default.
The caller must use a relative gravity coherent with their supplied Mair.

## Inputs

```python
from wellkit.fluids import gas_from_gravity
state = gas_from_gravity(
    gas_specific_gravity=0.75, air_molar_mass_g_mol=29,
    pressure_psia=2500, temperature_f=180.33, standard_z_factor=0.99,
)
```

All arguments are keyword-only. `standard_pressure_psia` defaults to 14.65,
`standard_temperature_f` to 60, `standard_z_factor` to 1.0 (the usual convention,
not a measured value) and `air_molar_mass_g_mol` to 28.9647; the others are
required. Numbers must be finite `int`/`float`, not booleans. The public
function takes °F and adds 459.67 to the decimal number written; gauge pressures
are not converted. The table gives the public names; the °R limits are those of
the calculation.

| Field or condition | Domain/unit |
|---|---|
| `gas_specific_gravity` | gamma relative to air=1, [0.553,1.68]: Sutton's data and, below 0.57, methane |
| `air_molar_mass_g_mol` | [28.964,29.0] g/mol |
| `pressure_psia` | Finite positive, absolute in psia; bounded by Ppr |
| `temperature_f` | Finite, above -459.67 °F; bounded by Tpr |
| Ppr=p/Ppc | (0,15] dimensionless; Kareem fitted from 0.2 |
| Tpr=T/Tpc | [1.15,3] dimensionless |
| `standard_pressure_psia` | Finite positive, absolute in psia |
| `standard_temperature_f` | Finite, above -459.67 °F |
| `standard_z_factor` | Finite positive, dimensionless; 1.0 unless given |
| Cg and other positive properties | Finite and representable |

The domain is the intersection of conditions, not the whole p,T,gamma rectangle.
Every limit is inclusive except p = 0.

## Below Kareem's fit and down to methane

Kareem's equations tend to Z = 1 as Ppr goes to 0, as a real gas does. Wellkit
answers there, under the fitted range, on this evidence. Reference values are
CoolProp (MIT, HEOS with GERG-type mixing) at 14.7-300 psia and 60-340 degF, for
methane and three methane to n-butane mixtures of gravity 0.59, 0.69 and 0.81:

| Gravity | Largest Z error, 14.7-140 psia | Ideal gas, same states |
|---|---|---|
| 0.554 (methane) | 0.20 % | 1.9 % |
| 0.59 | 0.32 % | 2.2 % |
| 0.69 | 0.71 % | 3.2 % |
| 0.81 | 1.35 % | 4.7 % |

Gravity 0.553 to 0.57 is under Sutton's data. Over 100-9000 psia and 60-340 degF
methane with Sutton's pseudocriticals was within 1.8 % of the same reference (mean
0.4 to 1.4 % by pressure band), no worse than gravity 0.59 (1.5 %). A review found 1.8 % at gravity 0.81 and 7.5 degF, and for heavier mixtures near Tpr 1.15
2.7 % at gravity 1.0 and 3.9 % at 1.3: the table above does not cover them. Sour gas
(`sour_gas`) keeps Ppr 0.2 and its own limits. The released numbers do not change.
[Cases](cases/pvt-gas-low-pressure.json) hold reference states and a methane
isotherm of the NIST Chemistry WebBook (density within 0.4 %).

Viscosity has its own range, that of the Lee data: p in [100,8000] psia, T in
[100,340] °F ([559.67,799.67] °R) and M=gamma*Mair in [16.6,22.31] g/mol (gamma
about 0.573 to 0.770 with the default Mair). Outside it the state is returned with
`viscosity_cp` None and `viscosity_unavailable_reason` naming each value, unit and
limit that is out. Below 100 psia viscosity is
omitted with a reason.

| Limit | Origin |
|---|---|
| viscosity: pressure and temperature | Lee et al. data range, [transport](pvt-gas-transport.md) |
| viscosity: M | the eight gases of the Lee data, computed from their compositions |
| gravity | Sutton's data range, which prints no pressure or temperature limit, [gravity](pvt-gas-gravity.md) |
| Ppr, Tpr | the range of Kareem et al., [Z](pvt-gas-explicit-z.md) |
| Mair | Wellkit's choice between two published air conventions |

There is no density limit: density follows from p, T, M and Z, and the Lee data span
it. Viscosity is never clipped or extrapolated: it is omitted with a reason. Standard conditions
may lie outside Kareem's domain: Z is not evaluated there nor is Zsc=1 assumed.
Exactly the declared Zsc is used, and the reference is kept in output.

By choosing `gas_from_gravity`, the caller declares dry sweet hydrocarbon natural
gas and a gas phase at the state and its reference, with constant composition.
Those facts are not inferred from gamma, molar mass, Z or density. Impurities,
flash, separation, condensate, dissolved gas, liquid or multiphase mixture are not
implemented.

## One single T,p and explicit conversions

M=gamma*Mair is computed. Pseudocriticals and Z are evaluated with the same
gamma,p,T. Density is computed with M and that Z, and converted from lbm/ft³ to
g/cm³ through rho*0.45359237/(0.3048³)/1000. Lee receives that density, M and
exactly the same T,p. Bg uses that Z at that T,p and the three supplied standard
parameters. No property uses a hidden alternative density, molar mass, pressure or
reference.

## Analytic derivative of Kareem at fixed T

The derivative is obtained by chain rule from equations 14–15 with table 3
constants. It is not estimated with a numerical step in production, not iterated
and roots are not selected. No neighboring state is evaluated, even at domain
edges. T, gamma, Mair, composition and Ppc remain fixed.

Let q=Ppr, and A,B,C,D,E,F,G the Z-spec intermediates. A prime denotes partial
with respect to q, with t=1/Tpr constant:

```text
A' = A/q
B' = 6 a5 t^6 q^5
C' = a8 t + 2 a7 t² q + 3 a6 t³ q²
S = (1+A²)/C - A² B/C³
S' = 2AA'/C - (1+A²) C'/C²
     - (2AA'B + A²B')/C³ + 3 A² B C'/C⁴
y = Dq/S; y' = D/S - Dq S'/S²
H = 1+y+y²-y³; H' = (1+2y-3y²)y'
J = Dq+Ey²-Fy^G; J' = D+(2Ey-FG y^(G-1))y'
(dZ/dp)_T = (Z/Ppc) [1/q + H'/H - J'/J + 3y'/(1-y)]
Cg [psi^-1] = 1/p - ((dZ/dp)_T / Z)
```

Ppc is in psia; therefore the final derivative is per psi, not per Ppr unit.
The scalar Z reconstructed by the differentiated expression must match `z_kareem`
at relative tolerance 1e-12: a divergence rejects the state. This check detects
scalar discrepancies between both expressions at the current state, besides tests
that pin the formula version. Properties are returned only if derivative and Cg
are finite and Cg>0. Lack of precision or an invalid result is not turned into
another default model.

## Outputs

Immutable dataclass `GravityGasState` keeps p,T,gamma,Mair,M, Ppc/Tpc in psia/°R (`pseudocritical_temperature_r`),
Ppr/Tpr dimensionless, `z_factor`, `dz_dp_per_psi`,
`formation_volume_factor_rcf_scf`, `formation_volume_factor_rb_scf`,
`density_lbm_ft3`, `viscosity_cp` (float or None), `compressibility_per_psi`, the three
standard reference parameters, `viscosity_model`, the three viscosity ranges and
`viscosity_unavailable_reason`. Those suffixes fix units unambiguously;
outputs are `float` without added rounding.

`GasStateInputError` inherits from `ValueError` and exposes `code` and `field`.
A rejection is total. The one partial result is an omitted viscosity. First types and finiteness of all
numbers in signature order are checked, then their positivities, Mair/p/T,
computed mass and each component's validations.
Original rejections are converted preserving code and field, with traceable cause.

| Code | Condition |
| --- | --- |
| `invalid_number` | Wrong type, boolean, non-finite or integer not convertible to float |
| `invalid_domain` | Input or computed quantity outside common domain |
| `correlation_undefined` | Invalid Kareem intermediate |
| `derivative_model_mismatch` | Differentiated expression does not reproduce accepted Z |
| `numeric_range` | Non-finite property/derivative or non-representable positive output |
| `nonpositive_compressibility` | Cg<=0 |

Missing or unknown arguments raise `TypeError`. There is no session state,
automatic phase estimation or dependency on a legacy format.

## Synthetic cases and acceptance

[Portable synthetic fixture](cases/pvt-gas-state.json) contains eleven
states and seven rejections. The four states outside the Lee range record no viscosity. It compares all computed physical fields with a
90-digit Decimal oracle, which evaluates scalar models through distinct algebraic
forms and obtains the derivative by five-point finite differences. It does not
reuse the production analytic derivative.

Physical steps h=0.01 psi and h/2=0.005 psi are used. The oracle records the
difference between both results. At interior points it uses central differences;
at p=8000 it uses the backward formula
(25f(p)-48f(p-h)+36f(p-2h)-16f(p-3h)+3f(p-4h))/(12h).
No stencil exceeds the physical edge or Kareem domain in those cases.
Scalar fields are compared with relative tolerance 1e-10, and the derivative with
1e-12 psi^-1 additional absolute tolerance. Difference between steps must be
<1e-15 psi^-1. It is reproducible arithmetic/derivative evidence, not a formal
uniform error bound for all reals nor experimental field validation.

Tests invoke the installed public API: complete cases, both sides of each viscosity limit, the whole Sutton by Kareem domain, immediately exterior floats, units and Zsc, type/
finiteness failures, protection against model change, numerical difference of Z
and volume at fixed T and a representative grid of domain intersection.
Wheel in clean venv,
Python -I from outside checkout, import path, full suite, public example and
git diff --check are required.

The result completes this single contract for the specific-gravity capability.
It does not include the composition/impurities item, other alternative
correlations, regimes outside the common domain or validation of the physical
state of a real gas.

## Stable public function

`wellkit.fluids.gas_from_gravity`, also `wellkit.call` operation contract 1, is
stable, with its result `GravityGasState`.

Assumptions: a dry, sweet hydrocarbon gas of constant composition in one gas phase.
Uncertainty: the Lee fit states 2.69 % standard deviation and 8.99 % maximum for its
own gases with their densities; Sutton and Kareem Z enter before it. The Lee original
and Sutton's original were not read.

Evidence:

- Published worked example: T. A. Blasingame, Texas A&M PVT notes (1988), pp. A-27 and A-28, example A-7, sweet gas:
  gravity 0.605, M 17.5323, 200 °F, 2000 psia give, with Sutton pseudocriticals,
  Z 0.9117, 0.08703 g/cm³ and 0.01653 cP. Their Z comes from another method, so Z and
  density are held to 0.5 % and viscosity to 0.2 %. The same page's 0.08743 g/cm³ and
  0.01654 cP are reproduced from its own Z = 0.9076 by the density and viscosity
  equations within 0.03 % for density and 0.07 % for viscosity; the cause of the viscosity
  residual was not found, and input rounding does not explain it.
- Reprints of the Lee equations that agree: the 1970 monograph, p. 17, and Ahmed and
  McKinney, *Advanced Reservoir Engineering* (2005), chapter 1, example 1.4.
- The monograph's tables for samples 1 (M 16.60) and 8 (M 22.31), pp. 19–20 and 61–62,
  print a rounded viscosity and, at some points, a four-digit value in parentheses. The
  pages do not label them. The parenthesised values are read as the measured points,
  because they scatter about the rounded column and section III calls its recommended
  values smoothed. They are within the 8.99 % maximum: from −7.0 % to +1.5 % at the
  points tested.
- Known difference: example 1.4 above (gravity 0.72, 2000 psia, 140 °F) prints
  0.0173 cP with Standing pseudocriticals and a chart Z of 0.78. This function gives
  0.01702 cP, −1.6 %.
- Sour gas is outside the contract. The sour variant of example A-7 is not reproduced.
- Definitions: Bg, density and Cg agree with the gas law written out and with numerical
  derivatives of Bg and of the public Kareem Z.

Tests: [test_stable_water_gas.py](../tests/test_stable_water_gas.py).
