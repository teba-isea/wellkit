"""Homogeneous SPD tracer -> metric pore transit -> physical sampled fronts.

The affine map preserves time on exact streamlines, not Euclidean speed.
See specs/pattern-anisotropic-fronts.md for the discretization contract.
"""
from ..._errors import PetroMethodsError
from collections.abc import Mapping
from dataclasses import dataclass

from .anisotropy import PermeabilityTensor, AnisotropicTrace, trace_anisotropic
from .streamlines import RadialWell
from .multiwell_time import MultiwellModel, PathTiming, time_streamline
from .fronts import TimedPoint, TimedPath, FrontResult, fronts_at_times


class AnisotropicFrontError(PetroMethodsError):
    """Invalid pipeline configuration, with a stable code."""

    def __init__(self, code, message):
        self.code = code
        super().__init__(f"{code}: {message}")


def _fail(code, message):
    raise AnisotropicFrontError(code, message)


def _frame(tensor, origin):
    if type(tensor) is not PermeabilityTensor:
        _fail("invalid_tensor", "expected PermeabilityTensor")
    # Public affine operation validates and snapshots the one physical origin.
    return tensor.to_physical((0, 0), origin=origin)


def _settings(values, required):
    if not isinstance(values, Mapping) or set(values) != required:
        _fail("invalid_settings", "settings must supply exactly the documented controls")
    return dict(values)


def map_timed_paths(metric_paths, *, tensor, origin) -> tuple[TimedPath, ...]:
    """Map known positions while retaining times, missing positions and endings.

    Caller-supplied timed paths must already have a justified metric clock;
    this geometric operation neither derives nor validates physical travel time.
    """
    origin = _frame(tensor, origin)
    try:
        paths = tuple(metric_paths)
    except TypeError:
        _fail("invalid_path", "expected iterable of TimedPath")
    if any(type(path) is not TimedPath for path in paths):
        _fail("invalid_path", "expected TimedPath")
    return tuple(TimedPath(path.path_id,
                           tuple(TimedPoint(sample.time, *tensor.to_physical(sample.point, origin=origin))
                                 if sample.point is not None else TimedPoint(sample.time, None, None)
                                 for sample in path.samples), path.end_kind, path.target_id)
                 for path in paths)


@dataclass(frozen=True)
class AnisotropicTimedLine:
    source_id: str
    seed_index: int
    metric_timing: PathTiming
    physical_path: TimedPath


@dataclass(frozen=True)
class AnisotropicFrontResult:
    trace: AnisotropicTrace
    metric_model: MultiwellModel
    timed_lines: tuple[AnisotropicTimedLine, ...]
    fronts: FrontResult


def anisotropic_fronts(wells, requested_times, *, tensor, origin, thickness, porosity,
                       coordinate_space, length_unit, time_unit, rate_unit, rate_basis,
                       trace_settings, integration_settings, cancel=None) -> AnisotropicFrontResult:
    """Compose existing APIs with one frame and one reservoir-volume clock.

    The current shared unit domain is m, day, m3/day; incompatible configurations
    fail instead of relabeling tracer rates. All seeds start at elapsed time zero.
    """
    origin = _frame(tensor, origin)
    if (length_unit, time_unit, rate_unit) != ("m", "day", "m3/day"):
        _fail("incompatible_pipeline_units", "pipeline requires m, day and m3/day without relabeling")
    trace_controls = _settings(trace_settings, {"metric_bounds", "seed_count", "metric_seed_radius",
                                               "metric_step", "metric_stop_radius", "max_steps",
                                               "cancellation_tolerance"})
    integration_controls = _settings(integration_settings, {"max_panel_length", "max_panels", "exclusion_radius",
                                                           "minimum_speed", "stagnation_tolerance",
                                                           "minimum_forward_cosine"})
    try:
        wells = tuple(wells)
    except TypeError:
        _fail("invalid_well", "expected iterable of RadialWell")
    if any(type(well) is not RadialWell for well in wells):
        _fail("invalid_well", "expected RadialWell")
    transformed = tuple(RadialWell(w.well_id, *tensor.to_metric((w.x, w.y), origin=origin), w.rate)
                        for w in wells)
    model = MultiwellModel(wells=transformed, thickness=thickness, porosity=porosity,
                           coordinate_space=coordinate_space, length_unit=length_unit,
                           time_unit=time_unit, rate_unit=rate_unit, rate_basis=rate_basis)
    if not any(well.rate > 0 for well in wells):
        _fail("no_injector", "front pipeline requires a declared positive-rate source")
    # Validate requests even when tracing is cancelled; never consume a generator twice.
    requested = fronts_at_times((), requested_times, coordinate_space=coordinate_space,
                                length_unit=length_unit, time_unit=time_unit)
    trace = trace_anisotropic(wells, tensor=tensor, origin=origin, coordinate_space=coordinate_space,
                               length_unit=length_unit, rate_unit=rate_unit, rate_basis=rate_basis,
                               cancel=cancel, **trace_controls)
    timed = []
    for line in trace.metric_result.lines:
        # Length prefix prevents identity collisions without parsing user identities.
        identity = f"{len(line.source_id)}:{line.source_id}:{line.seed_index}"
        metric = time_streamline(model, line, path_id=identity, **integration_controls)
        physical, = map_timed_paths((metric.path,), tensor=tensor, origin=origin)
        timed.append(AnisotropicTimedLine(line.source_id, line.seed_index, metric.timing, physical))
    fronts = fronts_at_times((line.physical_path for line in timed), (f.time for f in requested.fronts),
                              coordinate_space=coordinate_space, length_unit=length_unit, time_unit=time_unit)
    return AnisotropicFrontResult(trace, model, tuple(timed), fronts)
