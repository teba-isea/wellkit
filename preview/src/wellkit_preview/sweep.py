"""Streamlines and fronts in anisotropic permeability. See preview/docs/anisotropy.md.

Wellkit's public ``sweep.trace`` and ``sweep.fronts`` run in the metric frame, where the permeability
is isotropic, and the affine map takes the positions back.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace

from wellkit import WellkitError, sweep
from wellkit.sweep import (
    Isotropic, PermeabilityTensor, RadialWell, Streamline, StreamlineTrace, SweepFronts,
    TimedLine, TimedPath, TimedPoint, TimingControls, TraceControls, WellField,
)

from ._boundary import public as _public
from ._kernels.fronts import fronts_at_times
from ._validation import shown

__all__ = ["Anisotropic", "fronts", "trace"]


def _reject(code, message, field):
    raise WellkitError(f"{code}: {message}", code=code, field=field)


@dataclass(frozen=True, kw_only=True)
class Anisotropic:
    """Homogeneous SPD permeability; tracing runs in its metric frame about ``origin``."""

    tensor: PermeabilityTensor
    origin: tuple[float, float]

    def __post_init__(self):
        if type(self.tensor) is not PermeabilityTensor:
            _reject("invalid_tensor", f"tensor = {shown(self.tensor)}. Expected a PermeabilityTensor",
                    "tensor")
        object.__setattr__(self, "origin", self.tensor.to_physical((0, 0), origin=self.origin))


def _metric_field(well_field, permeability):
    """The wells in the metric frame. Anything Wellkit refuses by itself is passed on."""
    if type(well_field) is not WellField:
        _reject("invalid_well_field", f"well_field = {shown(well_field)}. Expected a WellField", "well_field")
    if type(permeability) is not Anisotropic:
        _reject("invalid_field", f"permeability = {shown(permeability)}. Expected "
                f"Anisotropic(tensor=..., origin=...)", "permeability")
    tensor, origin = permeability.tensor, permeability.origin
    try:
        wells = tuple(well_field.wells)
    except TypeError:
        _reject("invalid_well", f"wells = {shown(well_field.wells)}. Expected an iterable of RadialWell", "wells")
    if any(type(well) is not RadialWell for well in wells):
        _reject("invalid_well", "wells holds another kind of item. Expected RadialWell records", "wells")
    return replace(well_field, wells=tuple(
        RadialWell(w.well_id, *tensor.to_metric((w.x, w.y), origin=origin), w.rate) for w in wells))


def _physical(trace, permeability):
    tensor, origin = permeability.tensor, permeability.origin
    lines = tuple(Streamline(line.source_id, line.seed_index,
                             tuple(tensor.to_physical(p, origin=origin) for p in line.points),
                             line.termination, line.target_id, line.steps)
                  for line in trace.metric_result.lines)
    return StreamlineTrace(trace.metric_result, lines, tensor, origin)


def trace(well_field: WellField, *, permeability: Anisotropic, controls: TraceControls,
          cancel: Callable[[], bool] | None = None) -> StreamlineTrace:
    """Trace streamlines seeded around every positive-rate well of a signed radial field."""
    metric = _metric_field(well_field, permeability)
    return _physical(sweep.trace(metric, permeability=Isotropic(), controls=controls, cancel=cancel),
                     permeability)


def fronts(well_field: WellField, times: Iterable[float], *, permeability: Anisotropic,
           thickness: float, porosity: float, time_unit: str, controls: TraceControls,
           timing_controls: TimingControls,
           cancel: Callable[[], bool] | None = None) -> SweepFronts:
    """Trace, time every line by pore transit and sample particle fronts at the requested times.

    ``thickness`` is in the field's ``length_unit``; ``times`` are in ``time_unit``.
    The pipeline accepts m, day and m3/day.
    """
    metric = sweep.fronts(_metric_field(well_field, permeability), times, permeability=Isotropic(),
                          thickness=thickness, porosity=porosity, time_unit=time_unit,
                          controls=controls, timing_controls=timing_controls, cancel=cancel)
    tensor, origin = permeability.tensor, permeability.origin

    def mapped(path):
        return TimedPath(path.path_id, tuple(
            TimedPoint(sample.time, *tensor.to_physical(sample.point, origin=origin))
            if sample.point is not None else TimedPoint(sample.time, None, None)
            for sample in path.samples), path.end_kind, path.target_id)

    timed = tuple(TimedLine(line.source_id, line.seed_index, line.metric_timing, mapped(line.physical_path))
                  for line in metric.timed_lines)
    positions = fronts_at_times((line.physical_path for line in timed),
                                (front.time for front in metric.fronts.fronts),
                                coordinate_space=well_field.coordinate_space,
                                length_unit=well_field.length_unit, time_unit=time_unit)
    return SweepFronts(_physical(metric.trace, permeability), metric.metric_model, timed, positions)


_public(__name__)
