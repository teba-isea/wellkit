# pvt-oil-equilibrium

## Partial status and verifiable provenance

Contract `pvt-oil-equilibrium/v1`: Pb, Rs and Bo of black oil using a single
published equation set, Standing as presented in McCain (1991). Above Pb, Bo
requires **supplied** constant isothermal compressibility, not correlated by this
module. **The oil PVT capability remains partial and open:** coherent co and
viscosity correlations are missing, and physical validation on real samples is
not claimed.

Base `8a43265166db5e4d57499dc8de690162d7f344f6`. It partially covers the exact
line, kept without editing:

```text
TODO.md:85: - [ ] Correlaciones PVT de petróleo en los dominios cotejados.
```

Source consulted: W. D. McCain Jr., *Reservoir-Fluid Property Correlations—State of the Art*, SPE Reservoir Engineering, May 1991, SPE 18571, pp. 266–272, [public TAMU PDF](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_03A/Lecture_Refs_%28pdf%29/P324_Mod1_02_McCain_%28SPE_18571%29.pdf). SHA256 of the read PDF: `eef2e2e679e3cf56b9c73d656164d659def29559a282bbae347fe06ecc6582dd`.

The PDF was downloaded and rendered, **visually** checking p. 266, equations
2–5; p. 267, equation 6; pp. 268–269 for gas standard reference; pp. 271–272 for
nomenclature, API conversion and reference 4 (Standing). OCR was not used as sole
basis for coefficients. The implementation transcribes public mathematics, without
copying software or external data. The PDF contains no worked numerical oil
example that could be used as a published point; expectations are synthetic
high-precision values. The PDF or its images are not incorporated into the package.

## Equations and coherent set

With T in °F, pressure in psia, Rsb/Rs in scf/STB, gas gravity relative to air and
tank oil gravity:

```text
Cpb = (Rsb/gas_gravity)^0.83 * 10^(0.00091*T - 0.0125*API)
Pb = 18.2 * (Cpb - 1.4)
oil_gravity = 141.5/(131.5+API)
```

Algebraic inversion of the same equations, without introducing another approximate
exponent, gives:

```text
Rs(p) = gas_gravity * [(p/18.2+1.4)*10^(0.0125*API-0.00091*T)]^(1/0.83)
Cbo = Rs * sqrt(gas_gravity/oil_gravity) + 1.25*T
Bo_saturated = 0.9759 + 0.000120*Cbo^1.2
```

Bo in RB/STB. `1/0.83` is kept instead of substituting 1.2048, so Pb/Rs remain
the same mathematical pair. The variant with other Bo coefficients appearing in
some secondary sources is not mixed in.

Above Pb, equation 6 is used with Bob computed with Rsb:

```text
Bo = Bob * exp(-co*(p-Pb))
Rs = Rsb
```

co must represent a constant isothermal coefficient over the whole interval
[Pb,p], in psi^-1. No co correlation is evaluated nor compressibility from another
family introduced. The caller must justify the datum; an isolated local value is
not automatically equivalent to the interval's constant coefficient. co=0 is
admitted as an explicit zero-contraction limit, not inferred from missing data.

Derivation and cases check the equations, without promising laboratory accuracy
or the empirical errors cited in other contexts. For a real fluid, evidence that
it is black oil and that equilibrium and gas gravity assumptions apply is still
needed.

## Standard conditions and ranges: explicit distinction

The paper fixes 14.65 psia and 60 °F in its standard gas volume relations. This
contract adopts and requires **literally that declared convention** for scf/STB
and tank reference. It does not convert data to another basis, nor consider 14.65,
14.7 or an exact atmosphere equivalent. The PDF does not separately demonstrate
the conditions of all original Standing samples; recalibration of those data or
basis interchangeability is not claimed. This limitation is part of the partial
status.

The upper **T<=325 °F** restriction of equations 2–5 is explicit and was checked
on p. 266. To reduce the numeric domain of this first contract, this operating
window is additionally adopted:

| Input/result | Window of this API |
| --- | --- |
| T | 100..325 °F, both included. |
| Tank API | 16.5<=API<45. |
| Gas gravity (air=1) | 0.59..0.95. |
| Rsb | 20..1425 scf/STB. |
| Requested pressure and calculated Pb | 130..7000 psia. |
| Supplied co | 0..0.001 psi^-1. |

**Except for the noted thermal ceiling, these limits are a bounded v1 acceptance
policy, not a claim that McCain published or validated all those ranges nor all
their combinations.** The complete original calibration table has not been
verified in the primary source. The black_oil label and API ceiling do not by
themselves diagnose the fluid either. Resulting Pb must fall in its window besides
satisfying each individual input. Rs below Pb may be less than the minimum input
Rsb; it is not forced or clipped to 20.

No extrapolation outside this window nor automatic estimation of a missing
property. Volatile oil, condensate, compositional correction, free gas from another
zone/layer or calibration against measured Pb are not admitted. Rsb must include
tank gas in addition to separator gas; it is not inferred from a production GOR
that omits a stream.

## API and state declaration

```python
from wellkit._kernels.pvt.oil_equilibrium import bubblepoint_pressure, oil_equilibrium

fluid = {
    "fluid_kind": "black_oil",
    "temperature_f": 180,
    "stock_tank_api": 35,
    "gas_specific_gravity": 0.75,
    "solution_gor_at_bubblepoint_scf_stb": 600,
    "standard_pressure_psia": 14.65,
    "standard_temperature_f": 60,
    "units": {
        "pressure": "psia", "temperature": "degF", "solution_gor": "scf/STB",
        "formation_volume_factor": "RB/STB", "gas_gravity": "air=1",
        "oil_gravity": "API", "compressibility": "1/psi",
    },
}
pb = bubblepoint_pressure(fluid)  # aproximadamente 2463.011016023688 psia
at_pb = oil_equilibrium(fluid, pressure_psia=pb, phase="bubblepoint")
below = oil_equilibrium(fluid, pressure_psia=1000, phase="saturated_oil_with_free_gas")
above = oil_equilibrium(fluid, pressure_psia=4000, phase="undersaturated_oil",
                        above_pb_compressibility_per_psi=1.2e-5)
```

`fluid` must have exactly the example fields and the complete units dictionary.
All quantities are finite Python `int`/`float` interpreted as binary64; bool,
numeric string and None are not valid numbers. Strings are compared literally.
There is no implicit conversion from psig to psia, °R/°C to °F or standard volumes
to another basis. Pressures are always **absolute**.

State is declared relative to the **correlated Pb returned by this module**,
without tolerance moving pressures between branches:

- p<Pb: `phase="saturated_oil_with_free_gas"`. Rs is inverted and saturated liquid
  Bo computed. No gas-phase volume is returned.
- p==Pb in binary64: `phase="bubblepoint"`. Rs is exactly supplied Rsb and Bo is
  Bob.
- p>Pb: `phase="undersaturated_oil"`. Rs remains exactly Rsb and
  `above_pb_compressibility_per_psi` is required for Bo.

An incompatible declared state is an error; fluid type is not inferred nor the
real state replaced by the model. To test exactly Pb, use the helper's float;
rounding of an externally calculated Pb may fall in another branch. At p<=Pb
supplied co that would not participate is not accepted. All non-finite data are
rejected before those branches.

## Output, errors and order

`bubblepoint_pressure` returns float in psia. `oil_equilibrium` returns a new
dictionary with exactly: `correlation`, `bubblepoint_pressure_psia`,
`solution_gor_scf_stb`, `formation_volume_factor_rb_stb`, `pressure_psia`,
`temperature_f`, `phase`, `units`, `standard_conditions` and
`compressibility_source` (None at/below Pb; `caller_supplied_constant_isothermal`
above). `correlation` identifies `standing_as_printed_mccain_1991_eq2_6`. There is
no estimated co or viscosity. Inputs are not mutated and nested dictionaries are
independent.

Order: fluid structure; black_oil declaration; units; types/finiteness of all its
numbers; standard; ranges; supplied pressure/co; their ranges; Pb and its range;
phase; required/unused co; Rs/Bo and output finiteness/positivity. Helper ends
after Pb. Rejection without partial output.

| Code | Condition |
| --- | --- |
| `INVALID_FLUID` | Invalid fields or structure. |
| `UNSUPPORTED_FLUID` | Declaration other than black_oil. |
| `UNIT_MISMATCH` | Incompatible or incomplete units. |
| `INVALID_NUMBER` | Unaccepted non-numeric type, including bool/null. |
| `NON_FINITE_INPUT` | Non-finite input or not representable in binary64. |
| `STANDARD_CONDITION_MISMATCH` | Standard basis other than 14.65 psia/60 °F. |
| `OUTSIDE_DOMAIN` | Input, Pb or co outside declared window. |
| `PHASE_MISMATCH` | State incompatible with exact Pb branch. |
| `MISSING_COMPRESSIBILITY` | p>Pb without supplied co. |
| `UNUSED_COMPRESSIBILITY` | p<=Pb with co that would not be used. |
| `NON_FINITE_RESULT` | Non-finite or non-positive result. |

Own class `OilEquilibriumError(ValueError)` with `code` and `field`. Bounded
windows avoid enormous powers; outside domain is rejected before correlation
arithmetic. No other PVT module or shared export is changed.

## Synthetic acceptance and pending work

[Fixture](cases/pvt-oil-equilibrium.json): 12 cases with `contract`,
`status: partial`, `cases`, helper/equilibrium operation and numeric/error
expectations. Reference values computed with 100-digit Decimal using logarithms/
exponentials, independent of the implementation's float power evaluation.
Coverage: Pb, Rs/Bo below Pb, lower window pressure, Bo above with explicit co and
co=0, T=325, lower API, missing co, wrong phase, unused co, standard and API limit.

Additional public tests: Rs inversion at independently constructed pressures for
Rs=100,300,550; Decimal Bo; continuity at Pb and adjacent floats by one ULP;
branches without tolerance; constant Rs above and decreasing Bo with co>0;
monotonicity below Pb; incompatible psig/°R units; explicit standard; types/
non-finite values, combinations whose Pb falls outside window, non-mutation and
metadata ownership. Numeric relative tolerance <=2e-12, metadata and Rs at/above Pb
exact.

Installed wheel without dependencies in clean venv, import with `Python -I`
outside checkout and full suite; SHA and wheel hash recorded in PR. No real data
or verified published numerical oil example. Pending: correlated co, viscosity,
broader primary verification of calibration bases/ranges, laboratory points and
extension outside window. The oil PVT item remains **partial**, without claiming
closure from these three properties.
