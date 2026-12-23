# Oil reference checks (#68/#73)

This is an internal contract. The public, stable route is `wellkit.fluids.oil`,
described in [black-oil state](pvt-oil-checked-state.md), which has wider windows
and takes its data ranges and published cases from there.

## Sources and decisions

This review **does not empirically validate** Pb/Rs/Bo/co/viscosity. In the
accessible reviewed sources no oil example was obtained that combined all those
properties, both sides of Pb, sample identity and Bg with traceable state/basis.
Eligible observations for an error against laboratory: **0**; empirical error:
**not computable**, never zero. No capability is closed nor coefficients fitted.

Source reviewed: W. D. McCain Jr. (1991), [SPE 18571-PA](https://doi.org/10.2118/18571-PA), [public TAMU copy](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_03A/Lecture_Refs_%28pdf%29/P324_Mod1_02_McCain_%28SPE_18571%29.pdf), SHA256 `eef2e2e679e3cf56b9c73d656164d659def29559a282bbae347fe06ecc6582dd`. All seven pages, printed 266–272, were rendered and visually inspected; the scanned PDF lacks useful extractable text. No PDF, images or measured rows are distributed.

McCain is the primary source for its comparative evaluation; it attributes the
correlations to other authors. On p. 266, equations 2–5, the declared thermal
limit is 325 °F. On p. 267, equation 14: data from 5–58 °API and 60–175 °F;
equations 15–17: data up to 295 °F/5250 psig; equations 11 and 18–19: up to
9500 psig, without a reported thermal interval. It warns of co underestimation
of up to 50% at high pressures and viscosity estimates of order of magnitude.
On p. 268, equations 31–32, it specifies dry gas and standard 14.65 psia/60 °F;
p. 271 distinguishes °F/°R by equation and defines absolute p. The visible tables
do not contain a complete oil acceptance example; table 1 is water nomenclature.

The original publications [Beggs–Robinson, SPE 5434-PA](https://doi.org/10.2118/5434-PA) and [Vazquez–Beggs, SPE 6719-PA](https://doi.org/10.2118/6719-PA) were also located. Their public bibliographic pages/abstracts did not resolve the joint example. That access is not presented as inspection of their full PDFs. The search does not prove nonexistence of examples in the entire literature. Direct verification of Standing's original separation and standard bases remains pending; McCain's gas basis is not equated with its entire original calibration.

## Domain of these references

The lower contracts' intersection remains an **operating window**, not a new empirical
range: T100–175 °F, p130–5000 psia, correlated Pb130–5000 psia, API16.5..<45,
gravity .59...95 and Rsb20–1425. See the contracts of [equilibrium](pvt-oil-equilibrium.md) and [transport](pvt-oil-transport.md). A state passing those limits does not certify validity for a real sample. Joint primary ranges of all branches and field accuracy have not been established.

#68 requires constant supplied co above Pb; #73 integrates its co=K/p. Therefore
their upper Bo should not be compared as if identical. Below Pb, #73 co uses
Martin's identity with Bg, not an independent measurement. Dead viscosity is a
reference at reservoir temperature/one atmosphere, distinct from the live state
and volumetric standard.

## Reproducible procedure and aggregate errors

The [new fixture](cases/pvt-oil-reference-checks.json) contains exclusively 12
invented states: three fluids by four pressures, 0.5/0.999/1.001/1.2 times Pb.
The [test](../tests/test_pvt_oil_reference_checks.py) invokes the public APIs of
both modules. An 80-digit Decimal oracle, without invoking those APIs, evaluates
the published expressions and the K/p integral. Oracle pressures are exactly the
binary64 inputs used. For upper #68, co=1e-5/psi constant is declared; local
co(p) is not substituted.

For the six lower states, **synthetic ideal gas** is constructed, explicit
Z=Zsc=1: Bg=(T+459.67)/519.67 * 14.65/p * (1728/9702) RB/scf. The exact conversion
is 42 US gallons per barrel. It is not a real-gas EOS, gravity correlation or
field-inferred property. Each Bg carries pressure, temperature, both standard
conditions and unit, checked before supplying the value. Five state/basis/unit
mismatches are tested. That control belongs to the test procedure: the existing
API only receives value/unit and **cannot detect wrong provenance or metadata**.
A future measured comparison must independently supply those data, including
Zsc and standard-volume definition.

Maximum relative error observed against the oracle, 12 evaluations per property
(not error against laboratory):

| Property/API | Maximum relative |
| --- | ---: |
| Pb | 4.980e-16 |
| Rs transport / equilibrium | 7.028e-16 |
| Bo transport | 2.107e-16 |
| co transport | 6.877e-16 |
| dead viscosity | 5.483e-16 |
| live viscosity | 8.794e-16 |
| Bo equilibrium | 1.331e-16 |

Rounded-up bounds from the reference run are reported; portable acceptance
3e-12. Results support algebraic consistency and numerical precision in those
synthetic states, without calibration or guarantee across the window.
Reproduction: unittest suite on installed wheel, from outside the checkout with
Python -I; SHA, digest and full result in the PR. No production code,
infrastructure, dependency or TODO change.
