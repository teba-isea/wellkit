# Rod string torque and stress

## Status and scope

**Experimental** (see [API stability](../docs/stability.md#experimental)): not validated against measurements.

Implemented in `wellkit.rods`. It answers three questions for a progressing cavity pump with a surface drive: what torque the polished rod carries at one speed and pressure, how stressed a solid rod body is, and how far a torque is from a limit. It does not predict pump friction, compute the axial load from the pump, size a string, or check fatigue, couplings, buckling or bending.

## Inputs

| Function | Input | Unit and domain |
| --- | --- | --- |
| `rod_torque` | `sections`, surface to pump | one or more `RodSection` |
| | `hydraulic_torque_lbf_ft` | lbf ft, at least 0; from `pcp.pump_load` |
| | `pump_friction_torque_lbf_ft` | lbf ft, at least 0, no default |
| | `speed_rpm` | rpm, above 0 |
| `RodSection` | `length_ft` | ft along the well, above 0 |
| | `rod_diameter_in` | in, above 0 and below the tubing inner diameter |
| | `tubing_inner_diameter_in` | in, above 0 |
| | `viscosity_cp` | cP at the conditions of the section, above 0 |
| | `fluid_specific_gravity` | water at 60 °F = 999.016 kg/m3, above 0 |
| `rod_stress` | `rod_diameter_in`, `torque_lbf_ft` | in above 0; lbf ft at least 0 |
| | `axial_load_lbf` | tension, lbf, at least 0, at the section of the torque |
| | `yield_strength_psi` | psi, above 0, no default |
| `torque_margin` | `torque_lbf_ft`, `torque_limit_lbf_ft` | lbf ft; limit above 0, with its service factor already applied |

## Rules

**Torque.** `T_surface = T_hydraulic + T_pump_friction + sum of rod drag`. The top torque of section i is the hydraulic torque plus the friction plus the drag of sections i to the last.

**Rod drag.** For rod radius r, tubing inner radius R, length L, viscosity mu and angular speed omega = 2 pi N / 60, in SI units,

`T = 4 pi mu omega L r^2 R^2 / (R^2 - r^2)`

This is steady laminar Couette flow of a Newtonian liquid between concentric cylinders. MIT 2.25 problem 6.05, Eq. 6.05c, states the power per unit length with the outer tube turning, `P / (mu omega^2 R2^2) = 4 pi / ((R2/R1)^2 - 1)`; `P / omega` is the torque above, which is the same when the inner cylinder turns (the solution of `v = A r + B / r` with either wall moving). Axial flow of the produced liquid does not change this torque for a Newtonian liquid in laminar flow.

**Laminar limit.** With eta = r/R and gap d = R - r,

`Ta = 2 eta^2 d^4 omega^2 / ((1 - eta^2) nu^2)`, nu = mu / density,

and a section with `Ta >= 1708` is refused. The definition and the value are the thin-gap form for the outer cylinder at rest (Wikipedia, Taylor-Couette flow, citing Davey 1962, which was not opened). It is applied at every diameter ratio. That is a decision of this contract: the values for wide gaps were not checked against a primary source. Axial flow and eccentricity are ignored in the limit.

**Stress.** For a solid round rod of diameter d: axial `s = F / (pi d^2 / 4)`, torsional shear at the surface `t = 16 T / (pi d^3)` (Roylance, Shear and Torsion, Eq. 14 with J = pi d^4 / 32), von Mises `sqrt(s^2 + 3 t^2)` (Roylance, Yield and Plastic Flow, the von Mises stress with one normal and one shear component). `yield_share` is that over the yield strength; 1 is first yield.

**Units.** 1 ft = 0.3048 m, 1 in = 0.0254 m, 1 cP = 0.001 Pa s, 1 lbf ft = 1.3558179483314004 N m.

## Outputs

`RodTorque`: surface torque and its hydraulic, pump friction and rod drag parts, and per section (in the order given) drag, top torque and Taylor number. `RodStress`: axial, shear and von Mises stress and share of yield. `TorqueMargin`: share of the limit and margin, negative above it.

Every result carries `concentric_rod_assumed` and `not_fatigue`. `rod_torque` adds `couplings_not_included`, and `pump_friction_declared_zero` when the friction is 0. `above_yield` and `above_limit` mark a share above 1.

## Uncertainty

No error band is given. The result is as good as the declared pump friction, viscosity and load. Pump friction is often a large part of the torque (the Petroleum Engineering Handbook figure is quoted in the [pcp contract](pcp-performance.md)). Couplings, centralizers, contact with tubing in deviated wells and eccentricity are left out. Viscosity varies with temperature and water content, and drag is proportional to it. **No measured torque has been reproduced.** The published design example under Cases is a calculation.

## Rejections

| Code | Condition |
| --- | --- |
| `invalid_sections` | no sections, or an item that is not a `RodSection` |
| `invalid_length`, `invalid_rod_diameter`, `invalid_tubing_diameter`, `invalid_viscosity`, `invalid_specific_gravity` | not finite or not above 0 |
| `rod_not_inside_tubing` | rod diameter at or above the tubing inner diameter |
| `invalid_torque`, `invalid_speed`, `invalid_axial_load`, `invalid_yield_strength`, `invalid_torque_limit` | outside the domain above |
| `rod_drag_not_laminar` | Taylor number of a section at or above 1708 |
| `numeric_range` | a result, or an intermediate of the drag, does not fit a float |

A missing argument is a `TypeError` in Python and an error reply in `wellkit.call`.

## Cases and acceptance

**Published example.** Petroleum Engineering Handbook, vol. IV, ch. 15, Progressing Cavity Pumping Systems, design example, as published by [PetroWiki](https://petrowiki.spe.org/PEH:Progressing_Cavity_Pumping_Systems), read in the Internet Archive copy of 2023-12-04. With rods from surface to the top of the pump and the 131 couplings entered as their own sections, `rod_torque` gives the printed rod drag of its three pumps (69.4, 44.4 and 31.2 N m) within 0.06 N m and their surface torques (912, 1304 and 1768 N m) within 1 N m; `rod_stress` gives the printed stresses (514, 382, 520 and 693 MPa) within 1 MPa. The chapter prints the stress equation but not the drag equation or the rod length used; both are inferred from the match. Its percentages of yield are not used: it takes 586 MPa for Grade D and elsewhere gives 690 MPa.

[cases/rods.json](cases/rods.json), relative tolerance 1e-9, from 40-digit Decimal arithmetic. `tests/test_rods.py` adds: integration of the velocity gradient (1e-9), the MIT form, the thin gap limit within 1 % at a gap of 0.5 % of the radius, two halves against one section, and the listings of a design program printed by C. A. Sanchez Marin (thesis, Central University of Venezuela, 2002). In those listings the torque minus `V dP / 2 pi` grows in proportion to speed, so one effective viscosity taken at 200 rpm reproduces the listed torque from 100 to 383 rpm within 3 lbf ft. This checks the form of the sum. It is program output, not a measurement: the viscosity and tubing inner diameter used by the program are not printed (3.5 in is the printed tubing size), and it leaves out pump friction.
