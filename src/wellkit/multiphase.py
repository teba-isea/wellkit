"""Compose surface-phase forecasts from full calendar-month primary volumes."""

from calendar import monthrange
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from fractions import Fraction
from itertools import pairwise
from math import isfinite
from typing import Literal

from . import decline, production
from ._errors import WellkitError, _ValueRejection
from ._kernels.production_clock import ForecastClock as _ForecastClock
from ._validation import _iterable
from ._warnings import _warn_experimental, _warn_on_experimental_exports

__stability__ = "experimental"

__all__ = [
    "ConstantRatio",
    "ContinuousForecast",
    "GasMonthlyVolume",
    "GasStandard",
    "PhaseForecast",
    "PhaseForecastRow",
    "MonthlyRatio",
    "MonthlyRatios",
    "PhaseVolume",
    "PowerRatio",
    "PrimaryCurve",
    "forecast_gas",
    "forecast_gas_continuous",
    "forecast_oil",
    "forecast_oil_continuous",
    "water_cut",
]

_RatioKind = Literal["GOR", "WOR", "CGR", "WGR"]
_SCF_PER_MMSCF = 1_000_000


def _given(value):
    """A rejected scalar as it is; anything larger by its type name."""
    scalar = type(value) in (bool, int, float, str, date, Fraction, type(None))
    return value if scalar else type(value).__name__


def _checked(value, field, code, expected, *, unit="", **limits):
    """_number with the shared rejection message."""
    try:
        return _number(value, field, code, **limits)
    except WellkitError as exc:
        raise _ValueRejection(exc.code, field, _given(value), expected, unit=unit) from None


@dataclass(frozen=True)
class GasStandard:
    """Shared gas reporting conditions, in psia and degrees Fahrenheit."""

    __stability__ = "stable"

    pressure_psia: float
    temperature_f: float


@dataclass(frozen=True)
class GasMonthlyVolume:
    """Surface gas in scf for the full month beginning on month."""

    __stability__ = "stable"

    month: date
    volume_scf: float


@dataclass(frozen=True)
class ConstantRatio:
    """One effective ratio for all forecast months, in the units of kind."""

    __stability__ = "stable"

    kind: _RatioKind
    value: float


@dataclass(frozen=True)
class MonthlyRatio:
    """Effective ratio for the full month beginning on month."""

    __stability__ = "stable"

    month: date
    value: float


@dataclass(frozen=True)
class MonthlyRatios:
    """Effective ratios keyed by their unique first-of-month dates."""

    __stability__ = "stable"

    kind: _RatioKind
    values: tuple[MonthlyRatio, ...] | list[MonthlyRatio]


@dataclass(frozen=True)
class ProjectedMonthlyRatios(MonthlyRatios):
    """Schedule with the basis and realized volumes used to project it.

    Exported by wellkit.ratio_fit. gas_basis is None for WOR, which does not
    depend on it. primary_volumes holds (month, volume) pairs for a fit on
    cumulative production, in primary_volume_unit, and is None for a fit on time.
    """

    __stability__ = "stable"

    gas_basis: GasStandard | None = field(default=None, repr=False)
    primary_volumes: tuple[tuple[date, float], ...] | None = field(default=None, repr=False)
    primary_volume_unit: Literal["STB", "scf"] = field(init=False, repr=False)

    def __post_init__(self):
        if type(self.kind) is not str or self.kind not in ("GOR", "WOR", "CGR", "WGR"):
            raise _ValueRejection("invalid_kind", "kind", _given(self.kind), "GOR, WOR, CGR or WGR", unit="")
        object.__setattr__(self, "primary_volume_unit",
                           "scf" if self.kind in ("CGR", "WGR") else "STB")
        if self.gas_basis is not None:
            object.__setattr__(self, "gas_basis", _gas_standard(self.gas_basis))
        if self.primary_volumes is None:
            return
        pairs = []
        for pair in _iterable(self.primary_volumes, "primary_volumes", code="invalid_primary"):
            if type(pair) not in (tuple, list) or len(pair) != 2:
                raise _ValueRejection("invalid_primary", "primary_volumes", _given(pair), "(month, volume) pairs",
                                      unit="")
            pairs.append((_monthly_label(pair[0]),
                          _checked(pair[1], "primary_volumes", "invalid_primary",
                                   f"a finite volume of 0 or more in {self.primary_volume_unit}",
                                   unit=self.primary_volume_unit)))
        object.__setattr__(self, "primary_volumes", tuple(pairs))


ProjectedMonthlyRatios.__module__ = "wellkit.ratio_fit"


@dataclass(frozen=True)
class PhaseVolume:
    """Interval volume, mean calendar-day rate, and forecast cumulative volume."""

    __stability__ = "stable"

    volume: float
    average_rate: float
    cumulative: float
    volume_unit: Literal["STB", "scf", "bbl"]


@dataclass(frozen=True)
class PhaseForecastRow:
    """Surface forecast for one month, with an absent oil or condensate phase."""

    __stability__ = "stable"

    month: date
    days: int
    oil: PhaseVolume | None
    gas: PhaseVolume
    condensate: PhaseVolume | None
    water: PhaseVolume


@dataclass(frozen=True)
class PhaseForecast:
    """Time-ordered forecasts at the declared gas reporting conditions."""

    __stability__ = "stable"

    gas_basis: GasStandard
    rows: tuple[PhaseForecastRow, ...]


def water_cut(*, oil_bbl: float, water_bbl: float) -> float | None:
    """Return the water fraction of produced liquid, or None for zero liquid."""
    oil = Fraction(_number(oil_bbl, "oil_bbl", "invalid_liquid_volume"))
    water = Fraction(_number(water_bbl, "water_bbl", "invalid_liquid_volume"))
    total = oil + water
    return _rounded(water / total, "water cut") if total else None


def forecast_oil(
    primary: Iterable[decline.MonthlyVolume]
    | production.MonthlyForecast
    | production.AvailabilityForecast,
    *,
    gor: ConstantRatio | MonthlyRatios,
    wor: ConstantRatio | MonthlyRatios,
    gas_basis: GasStandard,
) -> PhaseForecast:
    """Project gas and water from realized stock-tank oil and GOR/WOR."""
    volumes = _primary_volumes(_oil_months(primary), decline.MonthlyVolume, "volume_bbl")
    return _forecast(volumes, gor, wor, gas_basis, is_gas=False)


def forecast_gas(
    primary: Iterable[GasMonthlyVolume],
    *,
    cgr: ConstantRatio | MonthlyRatios,
    wgr: ConstantRatio | MonthlyRatios,
    gas_basis: GasStandard,
) -> PhaseForecast:
    """Project condensate and water from gas in scf and CGR/WGR in bbl/MMscf."""
    volumes = _primary_volumes(primary, GasMonthlyVolume, "volume_scf")
    return _forecast(volumes, cgr, wgr, gas_basis, is_gas=True)


for _operation in (water_cut, forecast_oil, forecast_gas):
    vars(_operation)["__stability__"] = "stable"


_PrimaryShape = (decline.Arps | decline.Schedule | decline.SEPD | decline.PLE | decline.Duong
                 | decline.LateBDF | decline.ArpsProfile | decline.ProductionCurve
                 | decline.SegmentedTHM | decline.SmoothTHM)
# THM curves have no calendar anchor of their own and remain experimental.
_THM = (decline.SegmentedTHM, decline.SmoothTHM)


@dataclass(frozen=True)
class PrimaryCurve:
    """A decline curve whose numerical rates are read in rate_unit.

    The curve fields named bbl_day hold the number in that unit, so a gas
    curve declares scf/day. anchor dates elapsed day zero of a THM curve,
    which has no date of its own, and is refused for every other curve.
    """

    __stability__ = "stable"

    curve: _PrimaryShape
    rate_unit: Literal["STB/day", "scf/day"]
    anchor: date | None = field(default=None, kw_only=True)

    def __post_init__(self):
        if not isinstance(self.curve, _PrimaryShape):
            raise _ValueRejection(
                "invalid_primary", "curve", type(self.curve).__name__,
                "an Arps, Schedule, SEPD, PLE, Duong, LateBDF, ArpsProfile, ProductionCurve, "
                "SegmentedTHM or SmoothTHM curve", unit="")
        if type(self.rate_unit) is not str or self.rate_unit not in ("STB/day", "scf/day"):
            raise _ValueRejection("invalid_rate_unit", "rate_unit", _given(self.rate_unit),
                                  "'STB/day' or 'scf/day'", unit="")
        if isinstance(self.curve, _THM):
            if type(self.anchor) is not date:
                raise _ValueRejection("invalid_primary", "anchor", _given(self.anchor),
                                      "the datetime.date of elapsed day 0 of the THM curve", unit="")
        elif self.anchor is not None:
            raise _ValueRejection("invalid_primary", "anchor", _given(self.anchor),
                                  f"None, because {type(self.curve).__name__} carries its own dates", unit="")


@dataclass(frozen=True)
class PowerRatio:
    """Clipped power law with two slopes and a shared anchor at positive age."""

    __stability__ = "experimental"

    kind: _RatioKind
    origin: date
    anchor_days: float
    value: float
    early_slope: float
    late_slope: float
    minimum: float = 0
    maximum: float | None = None


@dataclass(frozen=True)
class ContinuousForecast:
    """Phase volumes and first-stop offset in calendar days from forecast start."""

    __stability__ = "stable"

    gas_basis: GasStandard
    rows: tuple[PhaseForecastRow, ...]
    elapsed_days: float
    causes: tuple[Literal["rate", "horizon"], ...]


def forecast_oil_continuous(
    primary: PrimaryCurve, *, start: date, horizon: date,
    gor: ConstantRatio | PowerRatio, wor: ConstantRatio | PowerRatio,
    gas_basis: GasStandard, availability: float = 1, minimum_rate_bbl_day: float | None = None,
    clock: _ForecastClock | None = None,
) -> ContinuousForecast:
    """Integrate stock-tank oil with GOR in scf/STB and WOR in bbl/bbl.

    minimum_rate_bbl_day is in STB/day; bbl_day is the library's field convention.
    """
    from ._kernels.multiphase_continuous import forecast

    _warn_experimental_inputs(primary, (gor, wor), clock)
    return forecast(primary, start, horizon, gor, wor, gas_basis, availability,
                    minimum_rate_bbl_day, clock=clock, is_gas=False)


def forecast_gas_continuous(
    primary: PrimaryCurve, *, start: date, horizon: date,
    cgr: ConstantRatio | PowerRatio, wgr: ConstantRatio | PowerRatio,
    gas_basis: GasStandard, availability: float = 1, minimum_rate_scf_day: float | None = None,
    clock: _ForecastClock | None = None,
) -> ContinuousForecast:
    """Integrate standard gas with CGR and WGR in bbl/MMscf."""
    from ._kernels.multiphase_continuous import forecast

    _warn_experimental_inputs(primary, (cgr, wgr), clock)
    return forecast(primary, start, horizon, cgr, wgr, gas_basis, availability,
                    minimum_rate_scf_day, clock=clock, is_gas=True)


for _operation in (forecast_oil_continuous, forecast_gas_continuous):
    vars(_operation)["__stability__"] = "stable"


def _warn_experimental_inputs(primary, ratios, clock):
    used = []
    if isinstance(primary, _PrimaryCurve) and isinstance(primary.curve, _THM):
        used.append(f"a {type(primary.curve).__name__} curve")
    if any(isinstance(ratio, _PowerRatio) for ratio in ratios):
        used.append("PowerRatio")
    if clock is not None:
        used.append("a ForecastClock")
    for name in used:
        _warn_experimental(f"A continuous forecast with {name} is experimental and may change "
                           "in any minor release.", once=f"multiphase continuous {name}", stacklevel=4)


def _oil_months(primary):
    if isinstance(primary, production.MonthlyForecast):
        source = _iterable(primary.forecast, "forecast", code="invalid_primary")
        next(source, None)  # The stable forecast starts with its cutoff marker.
        row_type = decline.ForecastRow
    elif isinstance(primary, production.AvailabilityForecast):
        source = _iterable(primary.rows, "scenario rows", code="invalid_primary")
        row_type = production.ScenarioVolume
    else:
        yield from _iterable(primary, "primary", code="invalid_primary")
        return

    for row in source:
        if not isinstance(row, row_type):
            raise WellkitError("invalid oil forecast row", code="invalid_primary")
        end = row.month_end
        if type(end) is not date or end.day != monthrange(end.year, end.month)[1]:
            raise WellkitError("forecast row must close at month end", code="invalid_month")
        yield decline.MonthlyVolume(end.replace(day=1), row.volume_bbl)


def _reported_volumes(records, row_type, volume_field, *, phase):
    code = f"invalid_{phase}"
    volumes = {}
    for row in _iterable(records, phase, code=code):
        if not isinstance(row, row_type):
            raise WellkitError(f"{phase} row has the wrong phase or record type", code=code)
        if isinstance(row, decline.MonthlyVolume) and row.complete is not True:
            raise WellkitError(f"{phase} volume must cover the full month", code=code)
        month = _monthly_label(row.month)
        if month in volumes:
            raise WellkitError(f"{phase} month {month} appears more than once", code="duplicate_month")
        volumes[month] = _number(getattr(row, volume_field), volume_field, code)
    return volumes


def _monthly_label(month: date) -> date:
    if type(month) is not date or month.day != 1:
        raise WellkitError(f"month must be a first-of-month date, got {month!r}",
                           code="invalid_month", field="month")
    return month


def _primary_volumes(primary, row_type, volume_field, *, phase="primary"):
    volumes = _reported_volumes(primary, row_type, volume_field, phase=phase)
    if not volumes:
        raise WellkitError(f"{phase} must contain at least one month", code=f"invalid_{phase}")
    months = sorted(volumes)
    for earlier, later in pairwise(months):
        if 12 * (later.year - earlier.year) + later.month - earlier.month != 1:
            raise WellkitError(f"{phase} months must be consecutive, got {earlier} and {later}",
                               code="missing_month")
    return {month: volumes[month] for month in months}


def _ratio_values(spec, kind, primary, basis):
    if not isinstance(spec, (ConstantRatio, MonthlyRatios)):
        raise WellkitError(f"{kind} requires a constant or monthly ratio", code="invalid_ratio")
    if spec.kind != kind:
        raise WellkitError(f"expected ratio kind {kind}, got {spec.kind!r}", code="incompatible_ratio")
    if isinstance(spec, ConstantRatio):
        value = _number(spec.value, kind, "invalid_ratio")
        return dict.fromkeys(primary, value)

    values = {}
    for row in _iterable(spec.values, kind, code="invalid_ratio"):
        if not isinstance(row, MonthlyRatio):
            raise WellkitError(f"{kind} requires MonthlyRatio records", code="invalid_ratio")
        month = _monthly_label(row.month)
        if month in values:
            raise WellkitError(f"{kind} month {month} appears more than once", code="duplicate_month")
        values[month] = _number(row.value, kind, "invalid_ratio")
    if values.keys() != primary.keys():
        missing = sorted(primary.keys() - values.keys())
        extra = sorted(values.keys() - primary.keys())
        raise WellkitError(f"{kind} must cover exactly the primary months, missing {missing}, extra {extra}",
                           code="ratio_coverage")
    if isinstance(spec, ProjectedMonthlyRatios):
        if spec.gas_basis is not None and spec.gas_basis != basis:
            raise WellkitError(f"{kind} was projected at different gas reporting conditions",
                               code="gas_basis_mismatch")
        if spec.primary_volumes is not None and dict(spec.primary_volumes) != primary:
            raise WellkitError(f"{kind} was projected on different realized monthly primary volumes",
                               code="primary_mismatch")
    return values


def _number(value, name, code, *, floor=0, strict=False):
    if type(value) not in (int, float):
        raise WellkitError(f"{name} requires a real number, got {type(value).__name__}", code=code,
                           field=name)
    try:
        number = float(value)
    except OverflowError as exc:
        raise WellkitError(f"{name} exceeds floating-point range", code="numeric_range",
                           field=name) from exc
    if not isfinite(number) or number < floor or (strict and number == floor):
        operator = ">" if strict else ">="
        raise WellkitError(f"{name} must be finite and {operator} {floor}, got {number}", code=code,
                           field=name)
    return number if number else 0.0


def _rounded(value: Fraction, label: str) -> float:
    """Convert only after all factors have been applied."""
    try:
        rounded = float(value)
    except OverflowError as exc:
        raise WellkitError(f"{label} exceeds floating-point range", code="numeric_range") from exc
    if rounded == 0 and value > 0:
        raise WellkitError(f"{label} is below floating-point range", code="numeric_range")
    return rounded


def _gas_standard(gas_basis):
    if not isinstance(gas_basis, GasStandard):
        raise WellkitError("declare gas reporting conditions with GasStandard",
                           code="invalid_gas_basis")
    pressure = _number(gas_basis.pressure_psia, "pressure_psia", "invalid_gas_basis", strict=True)
    temperature = _number(gas_basis.temperature_f, "temperature_f", "invalid_gas_basis",
                          floor=-459.67, strict=True)
    return GasStandard(pressure, temperature)


def _forecast(primary, hydrocarbon, water, gas_basis, *, is_gas):
    basis = _gas_standard(gas_basis)
    hydro_kind, water_kind = ("CGR", "WGR") if is_gas else ("GOR", "WOR")
    hydro_ratios = _ratio_values(hydrocarbon, hydro_kind, primary, basis)
    water_ratios = _ratio_values(water, water_kind, primary, basis)
    divisor = _SCF_PER_MMSCF if is_gas else 1
    cumulative = [Fraction(0)] * 3
    rows = []
    for month, volume in primary.items():
        primary_volume = Fraction(volume)
        volumes = (
            volume,
            _rounded(primary_volume * Fraction(hydro_ratios[month]) / divisor,
                     "associated hydrocarbon volume"),
            _rounded(primary_volume * Fraction(water_ratios[month]) / divisor, "water volume"),
        )
        rows.append(_monthly_row(month, volumes, cumulative, is_gas=is_gas))
    return PhaseForecast(basis, tuple(rows))


def _monthly_row(month, volumes, cumulative, *, is_gas):
    days = monthrange(month.year, month.month)[1]
    units = ("scf", "bbl", "bbl") if is_gas else ("STB", "scf", "bbl")
    phases = []
    for index, (interval, unit) in enumerate(zip(volumes, units, strict=True)):
        exact = Fraction(interval)
        cumulative[index] += exact
        phases.append(PhaseVolume(interval, _rounded(exact / days, "average daily rate"),
                                  _rounded(cumulative[index], "cumulative volume"), unit))
    main_phase, associated, water = phases
    oil, gas, condensate = (None, main_phase, associated) if is_gas else (main_phase, associated, None)
    return PhaseForecastRow(month, days, oil, gas, condensate, water)


# Internal imports bypass the warning at the public boundary.
_GasMonthlyVolume = GasMonthlyVolume
_GasStandard = GasStandard
_MonthlyRatio = MonthlyRatio
_MonthlyRatios = MonthlyRatios
_PrimaryCurve = PrimaryCurve
_PowerRatio = PowerRatio

_warn_on_experimental_exports(__name__)
