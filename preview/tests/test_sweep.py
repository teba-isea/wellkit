"""Anisotropic streamlines and fronts against the synthetic affine cases of Wellkit."""

import json
import math
from pathlib import Path

import pytest

from wellkit import WellkitError, sweep
from wellkit_preview.sweep import Anisotropic, fronts, trace

CASES = Path(__file__).resolve().parents[2] / "specs/cases"
TIMING = json.loads((CASES / "pattern-anisotropic-fronts.json").read_text(encoding="utf-8"))
TRACE = json.loads((CASES / "pattern-anisotropy.json").read_text(encoding="utf-8"))
NUMERIC = ("metric_bounds", "seed_count", "metric_seed_radius", "metric_step",
           "metric_stop_radius", "max_steps", "cancellation_tolerance")


def field(case):
    return sweep.WellField(wells=[sweep.RadialWell(*row) for row in case["wells"]],
                           coordinate_space="projected", length_unit="m", rate_unit="m3/day",
                           rate_basis="reservoir")


def anisotropic(case):
    return Anisotropic(tensor=sweep.PermeabilityTensor(**case["tensor"]), origin=(0, 0))


def controls(case):
    return sweep.TraceControls(**{key: case["trace"][key] for key in NUMERIC})


def test_streamline_reaches_the_producer_at_the_affine_position():
    line, = trace(field(TRACE), permeability=anisotropic(TRACE), controls=controls(TRACE)).physical_lines
    expected = TRACE["expected"]
    assert (line.termination, line.target_id, line.steps) == (
        expected["termination"], expected["target_id"], expected["steps"])
    assert line.points[0] == (pytest.approx(expected["seed_x"], abs=1e-12), 0)
    assert line.points[-1] == (pytest.approx(expected["arrival_x"], abs=1e-12), 0)


def test_fronts_follow_the_affine_clock_and_are_not_extrapolated():
    result = fronts(field(TIMING), TIMING["requested_times"], permeability=anisotropic(TIMING),
                    thickness=TIMING["model"]["thickness"], porosity=TIMING["model"]["porosity"],
                    time_unit="day", controls=controls(TIMING),
                    timing_controls=sweep.TimingControls(**TIMING["integration"]))
    arrival, other = result.timed_lines
    expected = TIMING["expected"]
    assert arrival.physical_path.target_id == expected["arrival_target"]
    assert other.physical_path.end_kind == expected["other_end_kind"]
    assert arrival.physical_path.samples[-1].x == pytest.approx(expected["arrival_x"], abs=1e-12)
    # t = integral of the pore transit between the seed and the capture disk, L = 20/sqrt(2).
    length = math.sqrt(200)
    primitive = lambda x: (length * x * x / 2 - x ** 3 / 3) / (2 * length)
    assert arrival.metric_timing.elapsed_time == pytest.approx(
        primitive(length - 0.5) - primitive(1), abs=1e-11)
    assert [p.status for p in result.fronts.fronts[-1].positions] == ["after_arrival", "after_termination"]
    assert all(p.point is None for p in result.fronts.fronts[-1].positions)


@pytest.mark.parametrize("call, code, name", [
    (lambda: Anisotropic(tensor=None, origin=(0, 0)), "invalid_tensor", "tensor"),
    (lambda: trace(None, permeability=anisotropic(TRACE), controls=controls(TRACE)),
     "invalid_well_field", "well_field"),
    (lambda: trace(field(TRACE), permeability=sweep.Isotropic(), controls=controls(TRACE)),
     "invalid_field", "permeability"),
])
def test_rejections(call, code, name):
    with pytest.raises(WellkitError) as error:
        call()
    assert (error.value.code, error.value.field) == (code, name)
