"""Well and seed-outcome records shared by sweep allocation and timing.

Contract: specs/pattern-sweep-allocation.md.
"""
from ..._errors import WellkitError
from ..._validation import shown
from dataclasses import dataclass
from math import isfinite


class SweepAllocationError(WellkitError):
    """Invalid input or unrepresentable result, with a stable code."""

    def __init__(self, code, message, field=None):
        super().__init__(f"{code}: {message}", code=code, field=field)


def _fail(code, message, field=None):
    raise SweepAllocationError(code, message, field)


def _identity(value, name):
    if not isinstance(value, str) or not value.strip():
        _fail("invalid_identity", f"{name} = {shown(value)}. Expected a nonblank string", name)


def _rate(value):
    try:
        if type(value) not in (int, float) or not isfinite(value):
            _fail("invalid_rate", f"net_rate = {shown(value)}. Expected a finite int or float", "net_rate")
        return float(value)
    except OverflowError:
        _fail("invalid_rate", f"net_rate = {shown(value)}. Expected a number within float range", "net_rate")


@dataclass(frozen=True)
class Injector:
    injector_id: str
    net_rate: float
    seed_count: int

    def __post_init__(self):
        _identity(self.injector_id, "injector_id")
        object.__setattr__(self, "net_rate", _rate(self.net_rate))
        if self.net_rate < 0:
            _fail("invalid_rate_sign", f"injector net_rate = {self.net_rate}. Expected at least 0",
                  "net_rate")
        if type(self.seed_count) is not int or self.seed_count <= 0:
            _fail("invalid_seed_count",
                  f"seed_count = {shown(self.seed_count)}. Expected an integer of at least 1 seed",
                  "seed_count")


@dataclass(frozen=True)
class Producer:
    producer_id: str
    net_rate: float | None

    def __post_init__(self):
        _identity(self.producer_id, "producer_id")
        if self.net_rate is not None:
            object.__setattr__(self, "net_rate", _rate(self.net_rate))
            if self.net_rate > 0:
                _fail("invalid_rate_sign", f"producer net_rate = {self.net_rate}. Expected at most 0 or None",
                      "net_rate")


@dataclass(frozen=True)
class SeedTermination:
    injector_id: str
    seed_index: int
    status: str
    producer_id: str | None = None

    def __post_init__(self):
        _identity(self.injector_id, "injector_id")
        if type(self.seed_index) is not int or self.seed_index < 0:
            _fail("invalid_seed_index",
                  f"seed_index = {shown(self.seed_index)}. Expected an integer of at least 0", "seed_index")
        if self.status not in ("arrived", "terminated", "incomplete"):
            _fail("invalid_termination",
                  f"status = {shown(self.status)}. Expected arrived, terminated or incomplete", "status")
        if self.status == "arrived":
            _identity(self.producer_id, "producer_id")
        elif self.producer_id is not None:
            _fail("invalid_termination",
                  f"producer_id = {shown(self.producer_id)} with status {self.status}. Expected a "
                  f"producer only with status 'arrived'", "producer_id")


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
