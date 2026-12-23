"""Streamlines, travel times, fronts and injector-producer allocation from a flow field."""
from dataclasses import dataclass

from ._errors import WellkitError
from ._kernels.patterns.anisotropic_fronts import SweepFronts, TimedLine, anisotropic_fronts
from ._kernels.patterns.anisotropy import PermeabilityTensor, StreamlineTrace, trace_anisotropic
from ._kernels.patterns.fronts import Front, FrontPosition, FrontResult, TimedPath, TimedPoint
from ._kernels.patterns.multiwell_time import MultiwellModel, PathTiming, seed_outcomes
from ._kernels.patterns.streamlines import RadialWell, Streamline, StreamlineResult
from ._kernels.patterns.sweep_allocation import (
    Injector, InjectorBalance, Producer, ProducerBalance, SeedTermination,
)
from ._kernels.patterns.travel_time import RadialInjector, RadialTravel, radial_travel_time
from ._kernels.patterns.weighted_allocation import (
    IsolatedRadialPartition, SeedWeight, WeightedAllocation, WeightedInjectorBalance, WeightedPair,
    allocate_equal_seeds, allocate_weighted, isolated_radial_partition,
)

from ._warnings import _warn_on_experimental_exports

__stability__ = "experimental"

__all__ = [
    "RadialWell", "PermeabilityTensor", "Isotropic", "Anisotropic", "TraceControls", "TimingControls",
    "trace", "StreamlineTrace", "StreamlineResult", "Streamline",
    "fronts", "SweepFronts", "TimedLine", "MultiwellModel", "PathTiming", "TimedPath", "TimedPoint",
    "FrontResult", "Front", "FrontPosition",
    "RadialInjector", "RadialTravel", "radial_travel_time",
    "Injector", "Producer", "SeedTermination", "SeedWeight", "seed_outcomes",
    "EqualSeeds", "ExplicitWeights", "allocate", "WeightedAllocation", "WeightedPair",
    "WeightedInjectorBalance", "InjectorBalance", "ProducerBalance",
    "IsolatedRadialPartition", "isolated_radial_partition",
]

for _record in (PermeabilityTensor, RadialInjector):
    _record.__module__ = __name__


def _reject(code, message):
    error = WellkitError(f"{code}: {message}")
    error.code = code
    raise error


_IDENTITY = PermeabilityTensor(1, 0, 1, tensor_unit="relative")


@dataclass(frozen=True, kw_only=True)
class Isotropic:
    """Uniform permeability: the metric frame is the physical frame."""


@dataclass(frozen=True, kw_only=True)
class Anisotropic:
    """Homogeneous SPD permeability; tracing runs in its metric frame about ``origin``."""

    tensor: PermeabilityTensor
    origin: tuple[float, float]

    def __post_init__(self):
        if type(self.tensor) is not PermeabilityTensor:
            _reject("invalid_tensor", "expected PermeabilityTensor")
        object.__setattr__(self, "origin", self.tensor.to_physical((0, 0), origin=self.origin))


@dataclass(frozen=True, kw_only=True)
class TraceControls:
    """Fixed-step Euler tracing controls; lengths are metric-frame lengths."""

    metric_bounds: tuple[float, float, float, float]
    seed_count: int
    metric_seed_radius: float
    metric_step: float
    metric_stop_radius: float
    max_steps: int
    cancellation_tolerance: float


@dataclass(frozen=True, kw_only=True)
class TimingControls:
    """Simpson-panel pore transit controls along each traced line, in metric-frame lengths."""

    max_panel_length: float
    max_panels: int
    exclusion_radius: float
    minimum_speed: float
    stagnation_tolerance: float
    minimum_forward_cosine: float


def _frame(field):
    if type(field) is Isotropic:
        return _IDENTITY, (0.0, 0.0)
    if type(field) is Anisotropic:
        return field.tensor, field.origin
    _reject("invalid_field", "choose Isotropic() or Anisotropic(tensor=..., origin=...)")


def _controls(value, kind):
    if type(value) is not kind:
        _reject("invalid_controls", f"expected {kind.__name__}")
    return vars(value)


def trace(wells, field, *, coordinate_space, length_unit, rate_unit, rate_basis, controls,
          cancel=None) -> StreamlineTrace:
    """Trace streamlines seeded around every positive-rate well of a signed radial field."""
    tensor, origin = _frame(field)
    return trace_anisotropic(wells, tensor=tensor, origin=origin, coordinate_space=coordinate_space,
                             length_unit=length_unit, rate_unit=rate_unit, rate_basis=rate_basis,
                             cancel=cancel, **_controls(controls, TraceControls))


def fronts(wells, times, field, *, thickness, porosity, coordinate_space, length_unit, time_unit,
           rate_unit, rate_basis, trace_controls, timing_controls, cancel=None) -> SweepFronts:
    """Trace, time every line by pore transit and sample particle fronts at the requested times."""
    tensor, origin = _frame(field)
    return anisotropic_fronts(wells, times, tensor=tensor, origin=origin, thickness=thickness,
                              porosity=porosity, coordinate_space=coordinate_space,
                              length_unit=length_unit, time_unit=time_unit, rate_unit=rate_unit,
                              rate_basis=rate_basis,
                              trace_settings=_controls(trace_controls, TraceControls),
                              integration_settings=_controls(timing_controls, TimingControls),
                              cancel=cancel)


@dataclass(frozen=True, kw_only=True)
class EqualSeeds:
    """Each declared seed carries 1/seed_count of its injector rate, by convention."""


@dataclass(frozen=True, kw_only=True)
class ExplicitWeights:
    """One caller-supplied rational flow share per seed or stream tube."""

    weights: tuple[SeedWeight, ...]

    def __post_init__(self):
        try:
            object.__setattr__(self, "weights", tuple(self.weights))
        except TypeError:
            _reject("invalid_record", "expected iterable of SeedWeight")


def allocate(injectors, producers, terminations, weighting, *, rate_unit, rate_basis) -> WeightedAllocation:
    """Allocate injector rates to producers by the arriving share of each injector's flow."""
    if type(weighting) is EqualSeeds:
        return allocate_equal_seeds(injectors, producers, terminations,
                                    rate_unit=rate_unit, rate_basis=rate_basis)
    if type(weighting) is ExplicitWeights:
        return allocate_weighted(injectors, producers, weighting.weights, terminations,
                                 rate_unit=rate_unit, rate_basis=rate_basis)
    _reject("invalid_weighting", "choose EqualSeeds() or ExplicitWeights(weights=...)")


_warn_on_experimental_exports(__name__)
