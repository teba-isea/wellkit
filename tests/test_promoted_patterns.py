"""Published, analytic and hand-worked evidence for the stable pattern and sweep operations.

Expected values are printed by the cited source or derived in the comment beside them.
None was taken from the code under test.
"""
from datetime import date
from fractions import Fraction
from math import atan2, isclose, pi, remainder, tau

import pytest

from wellkit import WellkitError, patterns, sweep

RATES = {"rate_unit": "m3/day", "rate_basis": "reservoir"}
ISOTROPIC = sweep.Isotropic()


def doublet(separation_m, rate_m3_day):
    return sweep.WellField(
        wells=[sweep.RadialWell("I", 0, 0, rate_m3_day), sweep.RadialWell("P", separation_m, 0, -rate_m3_day)],
        coordinate_space="projected", length_unit="m", **RATES)


# US DOE report, OSTI 1030568, M. J. Lippmann and C. F. Tsang, "Ground water use for cooling:
# associated aquifer temperature changes", Lawrence Berkeley Laboratory.
# https://digital.library.unt.edu/ark:/67531/metadc846373/m2/1/high_res_d/1030568.pdf
# Table 2: H 50 m, porosity 0.20, heat capacities of water 1.0 and rock 0.5 cal/degC/cm3.
# Page 7: Q = 1e4 m3/day. Table 3, analytical column: thermal breakthrough in years.
# Equation 1 gives the water-to-heat swept volume ratio,
#   VA/VT = ((1 - 0.2) 0.5 + 0.2 1.0) / (0.2 1.0) = 3,
# so heat arrives 3 times later than the water that fronts() times. The factor is the
# report's, not Wellkit's. Equation 2, tB = (phi/3)(pi H D^2/Q)(VA/VT), is the closed form.
# The report does not state the days in its year. 3.16e7 s (365.74 days) is inferred from the
# three printed values: Equation 2 then rounds to all of them (with 365.25 days, 4.83 and 8.59
# do not). The tolerance is half a unit in the last printed digit.
@pytest.mark.parametrize(("distance_m", "printed_years"), [(500, 2.15), (750, 4.83), (1000, 8.59)])
def test_doe_doublet_breakthrough(distance_m, printed_years):
    heat_to_water = ((1 - .2) * .5 + .2 * 1.0) / (.2 * 1.0)
    assert heat_to_water == pytest.approx(3)
    controls = sweep.TraceControls(
        metric_bounds=(-distance_m, -distance_m, 2 * distance_m, distance_m), seed_count=1,
        metric_seed_radius=3, metric_step=2, metric_stop_radius=2.5, max_steps=5000,
        cancellation_tolerance=1e-12)
    timing = sweep.TimingControls(max_panel_length=2, max_panels=20000, exclusion_radius=.25,
                                  minimum_speed=1e-12, stagnation_tolerance=1e-12,
                                  minimum_forward_cosine=.5)
    field = doublet(distance_m, 1e4)
    traced = sweep.trace(field, permeability=ISOTROPIC, controls=controls)
    assert [(line.termination, line.target_id) for line in traced.physical_lines] == [("producer_reached", "P")]
    line, = sweep.fronts(field, (), permeability=ISOTROPIC, thickness=50, porosity=.2, time_unit="day",
                         controls=controls, timing_controls=timing).timed_lines
    years = line.metric_timing.elapsed_time * heat_to_water / (3.16e7 / 86400)
    assert years == pytest.approx(printed_years, abs=.005)
    # Equation 2 gives days, so this check does not depend on the year.
    days = line.metric_timing.elapsed_time * heat_to_water
    assert days == pytest.approx(.2 / 3 * pi * 50 * distance_m**2 / 1e4 * 3, rel=5e-4)


# For an equal-rate pair the potential flow keeps theta_I - theta_P constant along a
# streamline (each angle seen from its own well): the stream function of a source plus a sink.
@pytest.mark.parametrize(("step", "bound_radians"), [(2, .2), (.25, .026)])
def test_off_axis_streamlines_follow_the_analytic_invariant(step, bound_radians):
    controls = sweep.TraceControls(metric_bounds=(-300, -300, 400, 300), seed_count=8, metric_seed_radius=1,
                                   metric_step=step, metric_stop_radius=.5, max_steps=20000,
                                   cancellation_tolerance=1e-12)
    lines = sweep.trace(doublet(100, 100), permeability=ISOTROPIC, controls=controls).physical_lines

    def invariant(point):
        return atan2(point[1], point[0]) - atan2(point[1], point[0] - 100)

    drift = max(abs(remainder(invariant(point) - invariant(line.points[0]), tau))
                for line in lines for point in line.points)
    assert bound_radians / 2 < drift < bound_radians


# USGS Water-Resources Investigations Report 90-4102, page 15, equation 8, the volumetric
# method: Q = 1,990,675 ft3/yr, porosity 0.2, open interval 15 ft gives a radius of 460 ft
# after 1 year and 2,055 ft after 20 years. https://pubs.usgs.gov/wri/1990/4102/report.pdf
# A radius rounded to the foot moves the time by at most 2 (0.5 ft) / r.
# The year length cancels between the rate and the time. Flow there is toward a pumping
# well; the radial time is the same in either direction.
@pytest.mark.parametrize(("radius_ft", "printed_years"), [(460, 1), (2055, 20)])
def test_usgs_volumetric_travel_time(radius_ft, printed_years):
    model = sweep.RadialInjector(reservoir_rate=1_990_675 / 365.25, thickness=15, porosity=.2,
                                 length_unit="ft", time_unit="day", rate_unit="ft3/day",
                                 rate_basis="reservoir")
    travel = sweep.radial_travel_time(model, start_radius=1e-6, end_radius=radius_ft)
    assert travel.elapsed_time / 365.25 == pytest.approx(printed_years, rel=1 / radius_ft)


# GeographicLib Planimeter(1), second EXAMPLES entry: the 100 km square at UTM 18N
# 500000-600000 E, 4400000-4500000 N has area 10007388597.2 m2.
# https://geographiclib.sourceforge.io/C++/doc/Planimeter.1.html
# The latitudes and longitudes below are those UTM corners converted with a separate
# Krueger-series inverse on WGS84. geodesic_geometry uses the same library for the area,
# so this checks Wellkit's ordering, closing and hull, not an independent geodesic.
def test_planimeter_square_area():
    corners = ((39.749907519104696, -75.0), (39.744039562951166, -73.83284812465425),
               (40.64479964952882, -73.81730037734324), (40.65085651557162, -75.0))
    members = [patterns.GeographicMember(str(i), "injector", *corner) for i, corner in enumerate(corners)]
    members.append(patterns.GeographicMember("c", "producer", 40.19890898817184, -74.41253711177325))
    result = patterns.geodesic_geometry(members[::-1], center_role="producer", datum="WGS84",
                                        angular_unit="degree")
    assert result.area_m2 == pytest.approx(10007388597.2, abs=.05)
    assert len(result.contour) == 5 and result.contour[0] == result.contour[-1]
    assert result.backend_name.startswith("GeographicLib ")


# Hand case, method defined by Wellkit: a 400 m by 300 m rectangle has area
# 400 x 300 = 120,000 m2; the far corner is sqrt(400^2 + 300^2) = 500 m from the injector.
def test_planar_rectangle():
    members = [patterns.ProjectedMember(name, role, x, y) for name, role, x, y in (
        ("I", "injector", 0, 0), ("P1", "producer", 400, 0), ("P2", "producer", 400, 300),
        ("P3", "producer", 0, 300), ("M", "producer", 100, 100))]
    result = patterns.planar_geometry(members, coordinate_space="projected", length_unit="m",
                                      center_role="injector")
    assert result.area == 120_000 and result.contour == ((0, 0), (400, 0), (400, 300), (0, 300), (0, 0))
    assert {row.member_id: row.distance for row in result.distances}["P2"] == 500


# Radial symmetry: an isolated source sends flux q dtheta / (2 pi) through the angle dtheta,
# so arcs of 1/4, 1/2 and 1/4 turn of 90 m3/day carry 22.5, 45 and 22.5 m3/day.
def test_isolated_radial_arc_shares_conserve_rate():
    injector = sweep.Injector("I", 90, 3)
    partition = sweep.isolated_radial_partition(injector, (0, Fraction(1, 4), Fraction(3, 4), 1), **RATES)
    assert partition.arc_rates == (22.5, 45, 22.5)
    assert sum(partition.arc_rates) == 90
    assert sum(Fraction(w.numerator, w.denominator) for w in partition.weights) == 1


# Hand case, method defined by Wellkit. P1 is shared by I1 and I2; P3 has no arrival; I3
# has zero rate. I1: 90 over 3 seeds, one to P1, one to P2, one ends outside: 30, 30, 30 left.
# I2: 60 over 4 seeds, two to P1, one incomplete, one not reported: 30 and 30 left.
def test_allocation_conserves_rate_with_shared_zero_and_unreached_wells():
    injectors = [sweep.Injector("I1", 90, 3), sweep.Injector("I2", 60, 4), sweep.Injector("I3", 0, 1)]
    producers = [sweep.Producer("P1", -100), sweep.Producer("P2", -60), sweep.Producer("P3", -50)]
    end = sweep.SeedTermination
    outcomes = [end("I1", 0, "arrived", "P1"), end("I1", 1, "arrived", "P2"), end("I1", 2, "terminated"),
                end("I2", 0, "arrived", "P1"), end("I2", 1, "arrived", "P1"), end("I2", 2, "incomplete"),
                end("I3", 0, "arrived", "P2")]
    result = sweep.allocate(injectors, producers, outcomes, weighting=sweep.EqualSeeds(), **RATES)
    for row in result.injectors:
        assert row.balance.assigned_rate + row.balance.unassigned_rate == pytest.approx(row.balance.net_rate)
        assert sum(pair.assigned_rate for pair in result.pairs
                   if pair.injector_id == row.balance.injector_id) == row.balance.assigned_rate
    assert [(row.producer_id, row.assigned_rate, row.producer_factor) for row in result.producers] == [
        ("P1", 60, .6), ("P2", 30, .5), ("P3", 0, 0)]
    assert [row.balance.unassigned_rate for row in result.injectors] == [30, 30, 0]


# Hand case: completion C is shared 0.6 and 0.4; D has zero volumes. 100 m3 produced gives
# 60 + 40; 200 m3 injected with no loss gives 120 + 80.
def test_volume_allocation_conserves_and_never_drops_a_completion():
    month = date(2024, 1, 1)
    memberships = [patterns.Membership("C", "A", month, None, .6, 0),
                   patterns.Membership("C", "B", month, None, .4, 0),
                   patterns.Membership("D", "A", month, None, 1, 0),
                   patterns.Membership("unused", "A", month, None, 1, 0)]
    volumes = [patterns.CompletionVolume(month, "C", 100, 200), patterns.CompletionVolume(month, "D", 0, 0)]
    rows = patterns.allocate_monthly(volumes, memberships, volume_unit="m3")
    assert [(r.completion_id, r.pattern_id, r.production, r.injection) for r in rows] == [
        ("C", "A", 60, 120), ("C", "B", 40, 80), ("D", "A", 0, 0)]
    for balance in patterns.reconcile_monthly(volumes, memberships, volume_unit="m3"):
        assert balance.production_residual == balance.injection_residual == 0
        assert sum(r.production for r in balance.allocations) == balance.source.production
    outside = [*volumes, patterns.CompletionVolume(month, "outside", 5, 5)]
    for operation in (patterns.allocate_monthly, patterns.reconcile_monthly):
        with pytest.raises(WellkitError) as caught:
            operation(outside, memberships, volume_unit="m3")
        assert caught.value.code == "missing_membership" and "outside" in str(caught.value)


# Definitions: a membership covers start <= month < stop; Sum adds the known values and
# Mean divides by the values counted: 10 + 0 = 10, 10 / 2 = 5 with zeros, 10 / 1 without.
def test_membership_and_reducer_definitions():
    jan, feb = date(2024, 1, 1), date(2024, 2, 1)
    rows = patterns.assign_monthly([jan, feb], [patterns.Membership("C", "A", jan, feb, .5, None)])
    assert [(row.month, row.pattern_id, row.factor) for row in rows] == [(jan, "A", .5)]
    key = patterns.PatternKey("S", "A")
    selection = patterns.Selection.of_pattern(key, ["C1", "C2", "C3"])
    contributions = [patterns.MonthlyContribution(jan, key, name, "r", value)
                     for name, value in (("C1", 10), ("C2", 0), ("C3", None))]
    for reducer, expected in ((patterns.Sum(), 10), (patterns.Mean(zero_policy="include"), 5),
                              (patterns.Mean(zero_policy="exclude"), 10)):
        total, = patterns.aggregate_monthly(contributions, selection, reducer, unit="m3")
        assert isclose(total.value, expected)
        assert (total.missing_contributions, total.zero_contributions) == (1, 1)


@pytest.mark.parametrize(("reject", "code", "field", "details"), [
    (lambda: sweep.radial_travel_time(sweep.RadialInjector(
        reservoir_rate=1, thickness=1, porosity=2, length_unit="m", time_unit="day", rate_unit="m3/day",
        rate_basis="reservoir"), start_radius=1, end_radius=2), "invalid_parameter", "porosity", ("2", "1")),
    (lambda: sweep.Injector("I", -1, 1), "invalid_rate_sign", "net_rate", ("-1", "0")),
    (lambda: patterns.GeographicMember("a", "r", 91, 0), "invalid_coordinate", "latitude",
     ("91", "90", "degrees")),
    (lambda: sweep.trace(None, permeability=ISOTROPIC, controls=None), "invalid_well_field",
     "well_field", ("WellField", "None")),
])
def test_errors_name_field_value_and_limit(reject, code, field, details):
    with pytest.raises(WellkitError) as caught:
        reject()
    assert (caught.value.code, caught.value.field) == (code, field)
    assert all(text in str(caught.value) for text in details), caught.value


@pytest.mark.parametrize("absurd", [None, 10**5000, float("nan"), "x", [], {}, object()],
                         ids=["none", "huge", "nan", "text", "list", "dict", "object"])
def test_absurd_arguments_raise_wellkit_error_only(absurd):
    controls = sweep.TraceControls(metric_bounds=absurd, seed_count=absurd, metric_seed_radius=absurd,
                                   metric_step=absurd, metric_stop_radius=absurd, max_steps=absurd,
                                   cancellation_tolerance=absurd)
    calls = [
        lambda: sweep.trace(doublet(10, 1), permeability=ISOTROPIC, controls=controls),
        lambda: sweep.allocate(absurd, absurd, absurd, weighting=absurd, rate_unit=absurd, rate_basis=absurd),
        lambda: sweep.isolated_radial_partition(sweep.Injector("I", 1, 1), absurd, **RATES),
        lambda: patterns.aggregate_monthly(absurd, absurd, absurd, unit=absurd),
        lambda: patterns.allocate_monthly(absurd, absurd, volume_unit=absurd),
        lambda: patterns.Selection.of_pattern(absurd, absurd),
    ]
    for call in calls:
        try:
            call()
        except WellkitError:
            pass


def test_exact_share_beyond_python_digits_is_a_coded_error():
    with pytest.raises(WellkitError) as caught:
        sweep.isolated_radial_partition(sweep.Injector("I", 1, 2), (0, Fraction(1, 10**5000), 1), **RATES)
    assert caught.value.code == "unrepresentable_result"


def test_missing_geographiclib_says_how_to_install_it():
    code = '''
import sys
sys.modules["geographiclib"] = None
from wellkit import WellkitError, patterns
try:
    patterns.geodesic_geometry([patterns.GeographicMember("I", "injector", 0, 0)],
                               center_role="injector", datum="WGS84", angular_unit="degree")
except WellkitError as error:
    assert error.code == "optional_backend_missing", error.code
    assert 'pip install "wellkit[geodesy]"' in str(error), error
else:
    raise AssertionError("expected optional_backend_missing")
'''
    import subprocess
    import sys
    subprocess.run([sys.executable, "-I", "-c", code], check=True, capture_output=True, text=True)


def test_only_anisotropic_permeability_still_warns():
    code = '''
import warnings
from wellkit import ExperimentalWarning, patterns, sweep
warnings.simplefilter("error", ExperimentalWarning)
for module in (patterns, sweep):
    for name in module.__all__:
        if name != "Anisotropic":
            getattr(module, name)
try:
    sweep.Anisotropic
except ExperimentalWarning:
    pass
else:
    raise AssertionError("Anisotropic must warn")
'''
    import subprocess
    import sys
    subprocess.run([sys.executable, "-I", "-c", code], check=True, capture_output=True, text=True)


def test_anisotropic_call_warning_points_at_the_caller(tmp_path):
    code = '''
import warnings
from wellkit import ExperimentalWarning, sweep, _warnings
field = sweep.WellField(wells=[sweep.RadialWell("I", 0, 0, 1)], coordinate_space="projected",
                        length_unit="m", rate_unit="m3/day", rate_basis="reservoir")
controls = sweep.TraceControls(metric_bounds=(-5, -5, 5, 5), seed_count=1, metric_seed_radius=1,
                               metric_step=1, metric_stop_radius=.5, max_steps=3,
                               cancellation_tolerance=1e-12)
timing = sweep.TimingControls(max_panel_length=1, max_panels=100, exclusion_radius=.25,
                              minimum_speed=0, stagnation_tolerance=1e-12, minimum_forward_cosine=0)
with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    anisotropic = sweep.Anisotropic(tensor=sweep.PermeabilityTensor(4, 0, 1, tensor_unit="relative"),
                                    origin=(0, 0))
for call in (lambda: sweep.trace(field, permeability=anisotropic, controls=controls),
             lambda: sweep.fronts(field, (), permeability=anisotropic, thickness=1, porosity=.2,
                                  time_unit="day", controls=controls, timing_controls=timing)):
    _warnings._warned.discard("wellkit.sweep.Anisotropic")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", ExperimentalWarning)
        call()
    assert [item.filename for item in caught] == [__file__], caught
'''
    import subprocess
    import sys
    path = tmp_path / "caller.py"
    path.write_text(code)
    subprocess.run([sys.executable, "-I", str(path)], check=True, capture_output=True, text=True)


# Hand case with losses: 200 m3 injected, factors 0.75 and 0.25 and 10 % loss give 135 and 45
# allocated, 20 lost and no residual.
def test_injection_with_losses_is_fully_accounted():
    month = date(2024, 1, 1)
    memberships = [patterns.Membership("C", name, month, None, factor, .1)
                   for name, factor in (("A", .75), ("B", .25))]
    balance, = patterns.reconcile_monthly([patterns.CompletionVolume(month, "C", 100, 200)], memberships,
                                          volume_unit="m3")
    assert [row.injection for row in balance.allocations] == [135, 45]
    assert (balance.injection_loss, balance.injection_residual) == (20, 0)
    assert sum(row.injection for row in balance.allocations) + balance.injection_loss == 200
