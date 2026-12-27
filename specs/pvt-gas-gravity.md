# Gas: McCain pseudocriticals and Bg from imposed Z

## Status and scope

Partial implementation of «Gas properties from specific gravity».
It delivers pseudocritical pressure and temperature, transformation to
pseudoreduced coordinates and Bg from imposed Z. The broad item remains open: it
does not compute Z, density, viscosity, compressibility or impurity corrections.
It does not promise selector parity or field suitability. It does not modify or
automatically connect the water PVT module.

## Sources and decisions

W.D. McCain Jr., *Reservoir-Fluid Property Correlations—State of the Art*, SPE 18571,
1991, p. 267, equations 23–25, [TAMU original](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_03A/Lecture_Refs_%28pdf%29/P324_Mod1_02_McCain_%28SPE_18571%29.pdf),
[DOI](https://doi.org/10.2118/18571-PA). The original page was inspected, not only OCR.
The article attributes the relations to R.P. Sutton, *Compressibility Factors for
High-Molecular-Weight Reservoir Gases*, SPE 14265 (1985), equations 14–15.
Sutton's original was not read. Its data range, gravity 0.57 to 1.68 from 264 samples, is
taken from the reprint in T. A. Blasingame, Texas A&M PVT notes (1988), p. A-6.

The implemented formula is exactly the one printed in McCain:

```text
Ppc [psia] = 756.8 - 131.0 gamma - 3.6 gamma²
Tpc [°R]   = 169.2 + 349.5 gamma - 74.0 gamma²
Ppr = p [psia] / Ppc [psia]
Tpr = T [°R] / Tpc [°R]
```

It is named `mccain`, because the printed coefficient is 131.0; it is not replaced
by 131.07 from other reproductions of Sutton. Neither version is mixed.
Pseudocriticals are correlation parameters, not a physical critical point of the
gas. The accepted gravity is 0.553–1.68 inclusive: Sutton's data range, 0.57–1.68 as reprinted
by Blasingame, who prints strict inequalities; admitting the endpoints is Wellkit's
choice. McCain evaluates the chain up to 1.6. The article's Z precision
figures are not attributed to this API, which does not compute Z.

## Inputs

```python
from wellkit._kernels.pvt.gas_gravity import pseudocritical_mccain, pseudoreduced_mccain
critical = pseudocritical_mccain(
    gas_specific_gravity_air=0.75, dry_hydrocarbon_gas=True,
)
reduced = pseudoreduced_mccain(
    gas_specific_gravity_air=0.75, dry_hydrocarbon_gas=True,
    pressure_psia=2500, temperature_rankine=640,
)
```

All arguments are required and keyword-only. Numbers accept finite `int` or `float`,
except booleans. Units are not inferred.

`gas_specific_gravity_air` is gas gravity relative to air=1, excluding API gravity, liquid gravity and gravity relative to hydrogen. 0.553–1.68 inclusive is required. Gravity
is an input, without computing mixture composition or molar mass. If obtained
from densities, they must correspond to the same reference state appropriate for
the gas gravity definition, not different conditions or a two-phase mixture.

`dry_hydrocarbon_gas` must be exactly `True`. It is a caller statement: dry
hydrocarbon natural gas, without CO2, H2S, N2, water or other non-hydrocarbons
requiring corrections. «Sweet» is not interpreted as permission to ignore N2 or
CO2. Dry excludes condensate-rich associated gas; no flash is performed nor is
dryness deduced from gamma. The API does not check an absent composition.
The formula may produce numbers for other fluids, but they are not admitted by
this contract. The caller must establish a gas phase to interpret the state.

In `pseudoreduced_mccain`, p is absolute in psia and T is absolute in °Rankine;
both strictly positive. psig, °F or °C are not accepted nor are offsets added.
Numbers are validated in order gamma,p,T, then gamma domain, gas statement and
p,T positivity. There is no thermodynamic model or Z validity range associated
with the result: any later use must validate its own domain. This function only
divides coordinates; accepting positive p,T does not certify phase stability.

Pseudocritical and reduced-coordinate APIs do not use standard volumes.
The separate Bg contract defined below requires the explicit reference;
water standard conditions are not taken.

## Outputs

This section describes the private kernel records. The public
`fluids.PseudocriticalProperties` has `pseudocritical_pressure_psia` and
`pseudocritical_temperature_r` (°R).

`pseudocritical_mccain` returns immutable `PseudocriticalProperties` with
`pressure_psia` and `temperature_rankine`. `pseudoreduced_mccain` returns
immutable `PseudoreducedState` with `pressure_reduced` and `temperature_reduced`,
dimensionless. Fields are `float` without added rounding; there is no global state.

`GasGravityInputError` derives from `ValueError` and exposes stable `code` and
`field`. Failure is total, without partial result.

| Code | Condition |
| --- | --- |
| `invalid_number` | Wrong type, boolean, non-finite or integer not convertible to float |
| `invalid_domain` | gamma outside interval or non-positive absolute state |
| `unsupported_gas` | Gas statement other than boolean True |
| `numeric_range` | A reduced coordinate cannot be represented as finite positive float |

A missing or unknown argument raises `TypeError`. In the pseudocritical API,
numeric gamma is validated first, then domain and gas statement.

## Synthetic cases and acceptance

The [interoperable fixture](cases/pvt-gas-gravity.json) includes four own states,
extremes and interiors and five rejections. The independent oracle uses 60-digit
Decimal, Horner polynomials and division; results are kept as decimal strings and
compared with relative tolerance 1e-12. The gamma=1 case is also hand-checked:
Ppc=622.2 psia and Tpc=444.7 °R.

Tests invoke both APIs from the installed package, verify limits and the immediately
exterior float, types/non-finite values, composition statement, absolute positivity,
underflow, immutability and p,T reconstruction. The full suite and existing public
example are run using a wheel installed in a clean venv outside the checkout, with
Python -I and import path check. Numerical proof certifies transcription and
arithmetic, not experimental precision or a field oracle.

## Pending work

Z requires its own identified formulation, root selection, reduced domain and
numerical check. Bg is computed only from imposed Z in the following contract.
Other gas properties, corrections/composition and cases outside this subset also
remain pending. Legacy software code, data, formats or binaries are neither
consulted nor incorporated.

## Bg from imposed Z: independent contract

This section specifies the private kernel `bg_from_z`, with its names and °R. The
public names, units and defaults are in [Stable public function](#stable-public-function).

The real gas equation `pV=ZnRT` was read in McCain, p. 267, equation 20. For the
same number of moles of the same composition in two gaseous states:

```text
Bg [reservoir ft³ / standard ft³] = (Z T Psc) / (Zsc Tsc P)
Bg [reservoir bbl / standard ft³] = Bg [ft³/ft³] * 96/539
```

The oil barrel has 42 US gallons ([EIA, definition](https://www.eia.gov/tools/glossary/index.php?id=barrel));
1 US gallon = 231 in³ and 1 ft³ = 1728 in³, so 1 bbl = 539/96 ft³.
Rounded coefficients 0.0282 or 0.00504, which incorporate a particular reference,
are not used. The conversion is geometric, fluid-independent.

```python
from wellkit._kernels.pvt.gas_gravity import bg_from_z
result = bg_from_z(
    pressure_psia=2400, temperature_rankine=600, z_factor=0.8,
    standard_pressure_psia=15, standard_temperature_rankine=500,
    standard_z_factor=1, dry_hydrocarbon_gas=True,
)
# result.bg_rcf_scf = 0.006, result.bg_rb_scf = 0.006 * 96/539
```

All arguments are required and keyword-only. The six numbers must be finite
`int` or `float`, not booleans, strictly positive. Both pressures are absolute in
psia and both temperatures absolute in °Rankine. Z and Zsc are dimensionless
supplied by the caller: they are not computed from gravity and Zsc=1 is not
assumed. The standard reference may vary between calls and is kept in output.
Here `scf` means ft³ at that explicit reference, without an implicit universal
value. The reference cannot be changed by omitting Zsc nor Bg reused without its
metadata.

`dry_hydrocarbon_gas is True` requires the same dry hydrocarbon gas, of constant
composition, in a gas phase at both states. The caller establishes those
conditions; the API does not infer phase/composition from gravity nor validate
the origin of Z. Condensation, gas release/dissolution or mole-count change are not
represented. This identity has no empirical correlation T,p domain: its
computational domain is finite positive numbers whose two output ratios are
representable. That does not certify physical validity for arbitrary Z or state.

The kernel record returns `bg_rcf_scf` (reservoir
ft³/scf), `bg_rb_scf` (reservoir bbl/scf), `standard_pressure_psia`,
`standard_temperature_rankine` and `standard_z_factor`. The kernel does not
connect it to water Cw.

The six types/finiteness are validated first in signature order; then their
positivities, in the same order; finally the gas statement. `invalid_number`,
`invalid_domain`, `unsupported_gas`, and `TypeError` for missing/unknown
arguments are kept. `numeric_range` identifies `bg_rcf_scf` or `bg_rb_scf`
if an output overflows or rounds to zero. Failure is total. Evaluation separates
binary mantissas and exponents to avoid overflowed intermediate products
destroying a representable final ratio; both units are verified separately.

The `bg_from_z` section of the fixture adds six synthetic states and four rejections
without changing accepted cases. Its 80-digit Decimal oracle builds both molar
volumes independently and divides, with exact unit conversion; relative tolerance
1e-12 for those cases. The manual example produces
`.8*(600/500)*(15/2400)=.006` ft³/scf. Non-ideal Zsc, different references,
identical states, cancellation of extreme products, units, missing fields,
non-finite values, booleans and non-representable results are tested. No supplied
Z is experimentally verified nor field suitability promised.

## Stable public function

`wellkit.fluids.gas_volume_factor_from_z`, also `wellkit.call` operation
contract 1, is stable. It returns `GasFormationVolumeFactor`.

```text
Bg [ft3/scf] = z T Psc / (zsc Tsc p)        T = degF + 459.67
Bg [RB/scf]  = Bg [ft3/scf] * 96/539
```

| Argument | Unit | Default |
| --- | --- | --- |
| `pressure_psia` | psia, absolute | required |
| `temperature_f` | degF | required |
| `z_factor` | dimensionless | required |
| `standard_z_factor` | dimensionless | 1.0 |
| `standard_pressure_psia` | psia, absolute | 14.65 |
| `standard_temperature_f` | degF | 60 |

The result repeats all six values and gives `formation_volume_factor_rcf_scf`
and `formation_volume_factor_rb_scf`. A temperature is converted as the decimal
number written plus 459.67 and rounded once. The default `standard_z_factor=1.0`
is the usual convention, not a measured value.

Assumptions: the same moles of a dry hydrocarbon gas of fixed composition, in a
single gas phase at both states. Domain: finite positive pressures and Z values,
temperatures above -459.67 degF, and representable results; outside it the codes
are `invalid_number`, `invalid_domain` and `numeric_range`. Uncertainty: the
identity is exact, so the error of Bg is that of the supplied Z values and base.
Gas gravity is not an input and no correlation is applied.

Evidence:

- Original source: McCain (1991), p. 267, equation 20 (`pV=znRT`), and p. 268,
  equations 31-32, which define Bg and print `0.0282 zT/p` ft3/scf and
  `0.00502 zT/p` RB/scf at 14.65 psia and 60 degF. Read in the TAMU scan.
- Published solved case: T. A. Blasingame, Texas A&M PVT notes (1988), p. A-63:
  z=0.9038, 660 degR, 2000 psia give 8.435e-3 rcf/scf with the constant 0.02828.
  Read in the TAMU scan. The page states no standard conditions. The test passes
  14.696 psia and 60 degF, the base we infer from the constant, and the page's
  660 degR as 200.33 degF. It does not check the 14.65 psia default, which rests
  on McCain's equation 32.
- Hand-worked case: 2000 psia, 140 degF, z=0.8, zsc=1:
  `0.8*599.67*14.65/(519.67*2000) = 7028.1324/1039340 = 0.00676211` rcf/scf,
  and times 96/539, 0.00120438 RB/scf.
- Limit cases: identical states give Bg=1; non-positive and non-representable
  inputs are rejected.

## Source status for computing Z

The DAK route (Dranchuk and Abou-Kassem, 1975,
[DOI 10.2118/75-03-03](https://doi.org/10.2118/75-03-03)) and Hall–Yarborough
were evaluated. The original DAK PDF on OnePetro was not accessible; the public
textual reproduction on Academia lacks readable equations. The [original
Yarborough and Hall (1974) article, uploaded by Hall](https://www.researchgate.net/publication/279648344_How_to_solve_equation_of_state_for_Z-factors)
was located, but its PDF link returned HTML, not the inspectable article.
Coefficients are not inferred from truncated OCR or secondary pages. The DAK
formulation reproduced in McCain was identified, but it is not implemented in this
delivery without the requested comparison with original pages.

Computing Z, defining and validating its physical root in a bounded domain and
checking independent results remains pending. Bg from imposed Z is implemented;
the broad specific-gravity gas-property item remains partial.

## Stable pseudocritical function

`wellkit.fluids.gas_pseudocritical_mccain(gas_specific_gravity=...)`, also
`wellkit.call` operation contract 1, is stable. It returns
`PseudocriticalProperties` with `pseudocritical_pressure_psia` and
`pseudocritical_temperature_r` (°R).

Domain: dimensionless gravity relative to air from 0.553 to 1.68 inclusive (under 0.57, methane: [evidence](pvt-gas-state.md)), a dry
hydrocarbon gas. Outside it the code is `invalid_domain`. No published accuracy of
the two polynomials alone was read; McCain (p. 267) reports that equations 21–25
together give Z within 2 % up to 360 °F, 12 500 psia and gravity 1.6.

Evidence. Sutton's original was not read.

- Published worked example: T. A. Blasingame, Texas A&M PVT notes (1988), p. A-6, example A-3: gravity 0.605 gives
  676.23 psia and 353.56 °R. Read in the TAMU scan.
- Reprints that agree on every coefficient: McCain (1991), p. 267, equations 24–25,
  and El-Banbi, Alzahabi and El-Maraghi, *PVT Property Correlations* (2018), table of
  pseudocritical correlations, row "Sutton (1985)".
- Difference: Kareem et al. (2016), p. 490, print 131.07 instead of 131.0 and get
  663.29 psia at gravity 0.7; this function gives 663.336 psia, 0.007 % higher.

Tests: [test_stable_water_gas.py](../tests/test_stable_water_gas.py).
