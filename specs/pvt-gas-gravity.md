# Gas: McCain pseudocriticals and Bg from imposed Z

## Status and scope

Partial implementation of «Gas properties from specific gravity».
It delivers pseudocritical pressure and temperature, transformation to
pseudoreduced coordinates and Bg from imposed Z. The broad item remains open: it
does not compute Z, density, viscosity, compressibility or impurity corrections.
It does not promise selector parity or field suitability. It does not modify or
automatically connect the water PVT module.

## Primary source and equation version

W.D. McCain Jr., *Reservoir-Fluid Property Correlations—State of the Art*, SPE 18571,
1991, p. 267, equations 23–25, [TAMU original](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_03A/Lecture_Refs_%28pdf%29/P324_Mod1_02_McCain_%28SPE_18571%29.pdf),
[DOI](https://doi.org/10.2118/18571-PA). The original page was inspected, not only OCR.
The article attributes the relations to R.P. Sutton, *Compressibility Factors for
High-Molecular-Weight Reservoir Gases*, SPE 14265 (1985), equations 14–15.
Sutton's original could be read in a [public textual reproduction](https://www.scribd.com/document/314947720/Sutton-Z-Factor-Paper-SPE-14265-MS)
for context and gravity range of its samples (0.571–1.679). The OnePetro PDF was
not accessible; coefficients were not taken from truncated formulas in that
transcription.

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
gas. The upper gravity scope 1.6 appears in McCain's evaluation; this contract
adopts 0.6–1.6 inclusive as a conservative subset of documented gravities,
not as a new physical limit. The article's Z precision figures are not attributed
to this API, which does not compute Z.

## Inputs and rules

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

`gas_specific_gravity_air` is gas gravity relative to air=1, not API gravity of
liquid or gravity relative to hydrogen. 0.6–1.6 inclusive is required. Gravity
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

## Outputs and rejections

`pseudocritical_mccain` returns immutable `PseudocriticalProperties` with
`pressure_psia` and `temperature_rankine`. `pseudoreduced_mccain` returns
immutable `PseudoreducedState` with `pressure_reduced` and `temperature_reduced`,
dimensionless. Fields are `float` without added rounding; there is no global state.

`GasGravityInputError` derives from `ValueError` and exposes stable `code` and
`field`. Failure is total, without partial result.

| Code | Condition |
| --- | --- |
| `INVALID_NUMBER` | Wrong type, boolean, non-finite or integer not convertible to float |
| `OUTSIDE_DOMAIN` | gamma outside interval or non-positive absolute state |
| `UNSUPPORTED_GAS` | Gas statement other than boolean True |
| `UNREPRESENTABLE_RESULT` | A reduced coordinate cannot be represented as finite positive float |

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

Immutable dataclass `GasFormationVolumeFactor` returns `bg_rcf_scf` (reservoir
ft³/scf), `bg_rb_scf` (reservoir bbl/scf), `standard_pressure_psia`,
`standard_temperature_rankine` and `standard_z_factor`. It is not connected to
water Cw. To supply `bg_rb_scf` to another contract, the caller must check
references match and pass the field explicitly; there is no automatic adapter.

The six types/finiteness are validated first in signature order; then their
positivities, in the same order; finally the gas statement. `INVALID_NUMBER`,
`OUTSIDE_DOMAIN`, `UNSUPPORTED_GAS`, and `TypeError` for missing/unknown
arguments are kept. `UNREPRESENTABLE_RESULT` identifies `bg_rcf_scf` or `bg_rb_scf`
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
