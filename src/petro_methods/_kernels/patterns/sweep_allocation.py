"""Well and seed-outcome records shared by sweep allocation and timing.

Contract: specs/pattern-sweep-allocation.md.
"""
from ..._errors import PetroMethodsError
from dataclasses import dataclass
from math import isfinite


class SweepAllocationError(PetroMethodsError):
    """Invalid input or unrepresentable result, with a stable code."""

    def __init__(self, code, message):
        self.code = code
        super().__init__(f"{code}: {message}")


def _fail(code, message):
    raise SweepAllocationError(code, message)


def _identity(value):
    if not isinstance(value, str) or not value.strip():
        _fail("invalid_identity", "expected a nonblank identity")


def _rate(value):
    try:
        if type(value) not in (int, float) or not isfinite(value):
            _fail("invalid_rate", "expected finite Python int or float, excluding bool")
        return float(value)
    except OverflowError:
        _fail("invalid_rate", "rate exceeds float range")


@dataclass(frozen=True)
class Injector:
    injector_id: str
    net_rate: float
    seed_count: int

    def __post_init__(self):
        _identity(self.injector_id)
        object.__setattr__(self, "net_rate", _rate(self.net_rate))
        if self.net_rate < 0:
            _fail("invalid_rate_sign", "injector net_rate must be nonnegative")
        if type(self.seed_count) is not int or self.seed_count <= 0:
            _fail("invalid_seed_count", "expected a positive integer")


@dataclass(frozen=True)
class Producer:
    producer_id: str
    net_rate: float | None

    def __post_init__(self):
        _identity(self.producer_id)
        if self.net_rate is not None:
            object.__setattr__(self, "net_rate", _rate(self.net_rate))
            if self.net_rate > 0:
                _fail("invalid_rate_sign", "producer net_rate must be nonpositive or None")


@dataclass(frozen=True)
class SeedTermination:
    injector_id: str
    seed_index: int
    status: str
    producer_id: str | None = None

    def __post_init__(self):
        _identity(self.injector_id)
        if type(self.seed_index) is not int or self.seed_index < 0:
            _fail("invalid_seed_index", "expected a nonnegative integer")
        if self.status not in ("arrived", "terminated", "incomplete"):
            _fail("invalid_termination", "choose arrived, terminated or incomplete")
        if self.status == "arrived":
            _identity(self.producer_id)
        elif self.producer_id is not None:
            _fail("invalid_termination", "only arrived may identify a producer")


@dataclass(frozen=True)
class InjectorBalance:
    injector_id: str
    net_rate: float
    seed_count: int
    reported_seeds: int
    arrived_seeds: int
    terminated_seeds: int
    incomplete_seeds: int
    missing_seeds: int
    assigned_rate: float
    unassigned_rate: float


@dataclass(frozen=True)
class ProducerBalance:
    producer_id: str
    net_rate: float | None
    assigned_rate: float
    producer_factor: float | None
