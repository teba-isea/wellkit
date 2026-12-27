# Deviated and horizontal wells: survey depths and rod contact

## Status and scope

Stable: `survey.positions`, `doglegs` and `pump_seat`. **Experimental** (see
[API stability](../docs/stability.md#experimental)): `rod_contact`. Field units. For a rod string
driving a progressing cavity pump in a deviated or horizontal well. Not covered: wear life, stiff
string, buckling, fatigue, centralizer standoff, liquid drag along the rod, survey uncertainty.

## Inputs

`Survey(stations, max_spacing_ft, confirm_degrees=False)` of `SurveyStation(md_ft,
inclination_deg, azimuth_deg)`. Inclination 0 to 180 degrees from vertical, azimuth 0 to 360
clockwise from north (any one north reference). The first station is at 0 ft; positions are
relative to it, so it must be the datum of the pressures too.

`RodOnTubing(section, buoyed_weight_lbf_per_ft, contact_diameter_in, coupling_spacing_ft=None)`,
with a `rods.RodSection`. `friction_coefficient` 0 to 1 and `axial_load_at_pump_lbf` (tension,
negative in compression) are the caller's and have no default.

## Rules

Minimum curvature (arXiv:2510.07564, Eqs. 9, 12, 13, citing Sawaryn and Thorogood 2005, unopened):
with unit tangents T1, T2 at two stations, `cos b = T1 . T2`, and the step in (north, east, down) is
`ds/2 (T1 + T2) RF`, `RF = 2/b tan(b/2)`. Between stations the tangent turns at a constant rate in
their plane, so a position at any depth is that of the same arc. Dogleg severity is `b 100 / ds`
in deg/100 ft.

Side load, for the element between an upper and a lower end with tension F at the lower end, mean
inclination I and buoyed weight W (WIT Transactions on Engineering Sciences 81, doi
10.2495/PMR120091, Eqs. 3 to 5, after Johancsik, Friesen and Dawson 1984, SPE 11380, unopened):

`Fn = sqrt((F dA sin(I))^2 + (F dI - W sin(I))^2)`, `dI = I_lower - I_upper`
`F_upper = F + W cos(I) + s mu Fn`, `s` = 0 rotating, +1 pulling, -1 lowering
`dM = mu Fn d_contact / 2` when rotating, else 0

Sign of the weight term: the string is in equilibrium with `d(F T)/ds + w k + n = 0` (k down, n
the force of the tubing per length). Across the hole, `n = -(F dT/ds + w (k - (k.T) T))`. Where
angle builds with depth, `dT/ds` points to the high side and the weight to the low side, so they
oppose; where angle drops they add. The paper does not define the sign of its `dI`.

`dA` is the azimuth change taken in (-180, 180], and 0 when either end is vertical. Elements end at
survey stations and at rod section ends. A rotating string has friction tangent to the rod only,
so contact adds torque and no axial load.

Decisions not made by a source: the tension at the lower end (first order in station spacing);
`max_spacing_ft` for gaps; the radians check (every angle at most 2 pi with some not 0); force per
coupling as force per foot times spacing, which assumes only couplings touch; a section end within
1e-6 ft of another cut is the same cut.

## Outputs

`SurveyPositions.points` (tvd, north, east, angles). `DoglegProfile` (`intervals`, `highest`).
`PumpSeat` (the highest dogleg of any interval the pump touches, against your limit).
`RodContact` (surface tension, contact torque, side forces per element, per foot and per coupling).
The contact torque adds to `rods.rod_torque(...).surface_torque_lbf_ft`; `rods` is unchanged.

## Rejections

`invalid_survey`, `survey_without_surface`, `survey_not_ordered`, `survey_gap`,
`survey_angles_look_like_radians`, `depth_outside_survey`, `invalid_depth`,
`invalid_dogleg_limit`, `invalid_sections`, `invalid_weight`, `invalid_rod_diameter`,
`rod_not_inside_tubing`, `invalid_length`, `invalid_friction_coefficient`, `invalid_axial_load`,
`invalid_motion`, `numeric_range`. A survey that mixes degrees and radians station by station
cannot be recognized reliably.

## Cases and acceptance

[`cases/survey.json`](cases/survey.json): circular arc and straight hole (closed forms, 1e-8),
capstan and build with weight (closed forms in the fine-station limit), a published lateral survey
of 229 stations (tvd, north, east within 0.01 ft), and a published worked drag and torque example.

That example adds `F dI` and `W sin(I)` in its build section. Its elements outside the build and its
static hook load are reproduced within 0.1 %; its totals are not, by design: 192,857 lbf against
its 195,553 (its own check program: 193,500) and 10,402 against 11,032 lbf ft. With its sign the
same equations give 195,589 and 11,043.

No measured rod torque, side load or wear has checked this method.

## Sources and decisions

Accessed 2026-12-26: <https://arxiv.org/pdf/2510.07564>,
<https://www.witpress.com/Secure/elibrary/papers/PMR12/PMR12009FU1.pdf>,
<https://www.drillingmanual.com/torque-and-drag-calculations-example/> and the survey cited in the
case file.
