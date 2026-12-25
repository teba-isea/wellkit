"""Streamlines, travel times, fronts and injector-producer allocation from a flow field."""
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from fractions import Fraction

from ._errors import WellkitError
from ._kernels.patterns.anisotropic_fronts import SweepFronts, TimedLine, anisotropic_fronts
from ._kernels.patterns.anisotropy import PermeabilityTensor, StreamlineTrace, trace_anisotropic
from ._kernels.patterns.fronts import Front, FrontPosition, FrontResult, TimedPath, TimedPoint
from ._kernels.patterns.multiwell_time import MultiwellModel, PathTiming, seed_outcomes
from ._kernels.patterns.streamlines import RadialWell, Streamline, StreamlineResult
from ._kernels.patterns.sweep_allocation import (
    Injector, InjectorBalance, Producer, ProducerBalance, SeedTermination,
)
from ._kernels.patterns.travel_time import RadialInjector, RadialTravel
from ._kernels.patterns.travel_time import radial_travel_time as _radial_travel_time
from ._kernels.patterns.weighted_allocation import (
    ExactInjectorShares, IsolatedRadialPartition, SeedWeight, WeightedAllocation,
    WeightedInjectorBalance, WeightedPair, allocate_equal_seeds, allocate_weighted,
)
from ._kernels.patterns.weighted_allocation import isolated_radial_partition as _partition
from ._validation import _iterable, shown
from ._removed import refuse_removed_attribute as _refuse_removed_attribute
from ._warnings import _warn_on_experimental_exports

__stability__ = "stable"

__all__ = [
    "RadialWell", "WellField", "PermeabilityTensor", "Isotropic",
    "TraceControls", "TimingControls",
    "trace", "StreamlineTrace", "StreamlineResult", "Streamline",
    "fronts", "SweepFronts", "TimedLine", "MultiwellModel", "PathTiming", "TimedPath", "TimedPoint",
    "FrontResult", "Front", "FrontPosition",
    "RadialInjector", "RadialTravel", "radial_travel_time",
    "Injector", "Producer", "SeedTermination", "SeedWeight",
    "EqualSeeds", "ExplicitWeights", "allocate", "WeightedAllocation", "WeightedPair",
    "WeightedInjectorBalance", "ExactInjectorShares", "InjectorBalance", "ProducerBalance",
    "IsolatedRadialPartition", "isolated_radial_partition",
]

for _record in (PermeabilityTensor, RadialInjector):
    _record.__module__ = __name__


def _reject(code, message, field):
    raise WellkitError(f"{code}: {message}", code=code, field=field)


_IDENTITY = PermeabilityTensor(1, 0, 1, tensor_unit="relative")


@dataclass(frozen=True, kw_only=True)
class WellField:
    """Wells with signed reservoir-volume rates and the units they share.

    Positive rate injects, negative produces, zero is inactive. Items that are not
    ``RadialWell`` are rejected with ``invalid_well`` by ``trace`` and ``fronts``.
    """

    wells: tuple[RadialWell, ...]
    coordinate_space: str
    length_unit: str
    rate_unit: str
    rate_basis: str

    def __post_init__(self):
        object.__setattr__(self, "wells",
                           tuple(_iterable(self.wells, "wells", code="invalid_well")))


@dataclass(frozen=True, kw_only=True)
class Isotropic:
    """Uniform permeability: the metric frame is the physical frame."""


@dataclass(frozen=True, kw_only=True)
class TraceControls:
    """Fixed-step Euler tracing controls.

    Lengths are metric-frame lengths in the field's ``length_unit``; with
    ``Isotropic()`` they are physical lengths.
    """

    metric_bounds: tuple[float, float, float, float]
    seed_count: int
    metric_seed_radius: float
    metric_step: float
    metric_stop_radius: float
    max_steps: int
    cancellation_tolerance: float


@dataclass(frozen=True, kw_only=True)
class TimingControls:
    """Simpson-panel pore transit controls along each traced line.

    Lengths are metric-frame lengths in the field's ``length_unit`` and
    ``minimum_speed`` is that length per ``time_unit``.
    """

    max_panel_length: float
    max_panels: int
    exclusion_radius: float
    minimum_speed: float
    stagnation_tolerance: float
    minimum_forward_cosine: float


def _require_isotropic(permeability):
    if type(permeability) is not Isotropic:
        _reject("invalid_field", f"permeability = {shown(permeability)}. Expected Isotropic()", "permeability")


def _field(value):
    if type(value) is not WellField:
        _reject("invalid_well_field", f"well_field = {shown(value)}. Expected a WellField", "well_field")
    return dict(coordinate_space=value.coordinate_space, length_unit=value.length_unit,
                rate_unit=value.rate_unit, rate_basis=value.rate_basis)


def _controls(value, kind, name):
    if type(value) is not kind:
        _reject("invalid_controls", f"{name} = {shown(value)}. Expected {kind.__name__}", name)
    return vars(value)


def trace(well_field: WellField, *, permeability: Isotropic, controls: TraceControls,
          cancel: Callable[[], bool] | None = None) -> StreamlineTrace:
    """Trace streamlines seeded around every positive-rate well of a signed radial field."""
    units = _field(well_field)
    _require_isotropic(permeability)
    return trace_anisotropic(well_field.wells, tensor=_IDENTITY, origin=(0.0, 0.0), cancel=cancel,
                             **units, **_controls(controls, TraceControls, "controls"))


def fronts(well_field: WellField, times: Iterable[float], *, permeability: Isotropic,
           thickness: float, porosity: float, time_unit: str, controls: TraceControls,
           timing_controls: TimingControls,
           cancel: Callable[[], bool] | None = None) -> SweepFronts:
    """Trace, time every line by pore transit and sample particle fronts at the requested times.

    ``thickness`` is in the field's ``length_unit``; ``times`` are in ``time_unit``.
    The pipeline accepts m, day and m3/day.
    """
    units = _field(well_field)
    _require_isotropic(permeability)
    return anisotropic_fronts(well_field.wells, times, tensor=_IDENTITY, origin=(0.0, 0.0),
                              thickness=thickness, porosity=porosity, time_unit=time_unit, **units,
                              trace_settings=_controls(controls, TraceControls, "controls"),
                              integration_settings=_controls(timing_controls, TimingControls,
                                                             "timing_controls"),
                              cancel=cancel)


def radial_travel_time(model: RadialInjector, *, start_radius: float,
                       end_radius: float) -> RadialTravel:
    """Exact radial-model transit between positive outward-ordered radii.

    Radii are in ``model.length_unit`` and the elapsed time in ``model.time_unit``.
    """
    return _radial_travel_time(model, start_radius=start_radius, end_radius=end_radius)


@dataclass(frozen=True, kw_only=True)
class EqualSeeds:
    """Each declared seed carries 1/seed_count of its injector rate, by convention."""


@dataclass(frozen=True, kw_only=True)
class ExplicitWeights:
    """One caller-supplied rational flow share per seed or stream tube."""

    weights: tuple[SeedWeight, ...]

    def __post_init__(self):
        object.__setattr__(self, "weights",
                           tuple(_iterable(self.weights, "weights", code="invalid_record")))


def _termination(outcome):
    if type(outcome) is SeedTermination:
        return outcome
    if type(outcome) is not Streamline:
        _reject("invalid_record",
              f"outcomes holds {shown(outcome)}. Expected Streamline or SeedTermination records",
                "outcomes")
    mapped, = seed_outcomes((outcome,))
    return mapped


def allocate(injectors: Iterable[Injector], producers: Iterable[Producer],
             outcomes: Iterable[Streamline | SeedTermination], *,
             weighting: EqualSeeds | ExplicitWeights, rate_unit: str,
             rate_basis: str) -> WeightedAllocation:
    """Allocate injector rates to producers by the arriving share of each injector's flow.

    ``outcomes`` holds traced lines (``trace(...).physical_lines``), declared
    ``SeedTermination`` rows, or both, at most one per injector and seed.
    """
    terminations = tuple(map(_termination, _iterable(outcomes, "outcomes", code="invalid_record")))
    if type(weighting) is EqualSeeds:
        return allocate_equal_seeds(injectors, producers, terminations,
                                    rate_unit=rate_unit, rate_basis=rate_basis)
    if type(weighting) is ExplicitWeights:
        return allocate_weighted(injectors, producers, weighting.weights, terminations,
                                 rate_unit=rate_unit, rate_basis=rate_basis)
    _reject("invalid_weighting",
          f"weighting = {shown(weighting)}. Expected EqualSeeds() or ExplicitWeights(weights=...)",
          "weighting")


def isolated_radial_partition(injector: Injector, boundaries_in_turns: Iterable[int | Fraction], *,
                              rate_unit: str, rate_basis: str) -> IsolatedRadialPartition:
    """Exact rational arc shares of one isolated isotropic radial source.

    Boundaries run from 0 to 1 turn, one more than ``injector.seed_count``.
    """
    return _partition(injector, boundaries_in_turns, rate_unit=rate_unit, rate_basis=rate_basis)


_warn_on_experimental_exports(__name__)


def __getattr__(name):
    _refuse_removed_attribute(__name__, name)
