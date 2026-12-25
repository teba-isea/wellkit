"""A diagnosis of a progressing cavity pump. See preview/docs/operating-check.md."""

from dataclasses import dataclass, fields
from itertools import product
from math import isfinite

from wellkit import WellkitError
from wellkit.pcp import CurveRate, IntakeFluid, PumpCurve, VolumetricEfficiency, curve_rate

from ._boundary import public as _public
from ._kernels.interpolate import interpolate
from ._validation import _iterable, shown

__all__ = ["CurveBalance", "OperatingCheck", "ReadingEffect", "operating_check"]


def _rejection(code: str, field: str, message: str, *, value=None, unit: str = "",
               limit: float | None = None, **details) -> WellkitError:
    context: dict[str, object] = {"value": value, "unit": unit, **details}
    if limit is not None:
        context["limit"] = limit
    return WellkitError(f"{code}: {message}", code=code, field=field, context=context)


def _number(value, code: str, field: str, unit: str, *, above: float | None = None,
            minimum: float | None = None, maximum: float | None = None) -> float:
    """A finite float inside the stated bounds; ``above`` is an excluded lower bound."""
    result = None
    if type(value) in (int, float):
        try:
            result = float(value)
        except OverflowError:
            pass
    if result is None or not isfinite(result):
        kind = shown(value)
        raise _rejection(code, field, f"{field} must be a finite number in {unit}, got {kind}",
                         unit=unit)
    for bound, broken, word in (
            (above, above is not None and result <= above, "above"),
            (minimum, minimum is not None and result < minimum, "at least"),
            (maximum, maximum is not None and result > maximum, "at most")):
        if broken:
            raise _rejection(code, field, f"{field} must be {word} {bound:g} {unit}, "
                             f"got {result!r}", value=result, unit=unit, limit=float(bound))
    return result


def _finite(record):
    """Refuse a result that overflowed instead of returning inf or nan."""
    for field in fields(record):
        value = getattr(record, field.name)
        if type(value) is float and not isfinite(value):
            raise _rejection("numeric_range", field.name,
                             f"{field.name} is not representable as a float")
    return record


def _displacement(value) -> float:
    return _number(value, "invalid_displacement", "displacement_bbl_day_per_rpm",
                   "bbl/d/rpm", above=0)


def _speed(value) -> float:
    return _number(value, "invalid_speed", "speed_rpm", "rpm", above=0)


def _rates(oil, water) -> tuple[float, float]:
    oil = _number(oil, "invalid_rate", "oil_rate_stb_day", "STB/d", minimum=0)
    water = _number(water, "invalid_rate", "water_rate_stb_day", "STB/d", minimum=0)
    if not oil + water > 0:
        raise _rejection("invalid_rate", "oil_rate_stb_day",
                         "the liquid rate, oil plus water, must be above 0 STB/d",
                         value=oil + water, unit="STB/d", limit=0.0)
    return oil, water


def _efficiency(theoretical: float, oil: float, water: float, intake_oil: float,
                intake_water: float, gas: float) -> VolumetricEfficiency:
    total = intake_oil + intake_water + gas
    if not (theoretical > 0 and total > 0):
        raise _rejection("numeric_range", "speed_rpm",
                         "the displaced or intake volume is too small to represent as a float")
    return _finite(VolumetricEfficiency(
        theoretical_rate_bbl_day=theoretical, surface_liquid_rate_stb_day=oil + water,
        surface_efficiency=(oil + water) / theoretical, intake_oil_bbl_day=intake_oil,
        intake_water_bbl_day=intake_water, intake_free_gas_bbl_day=gas,
        intake_total_bbl_day=total, intake_gas_fraction=gas / total,
        intake_liquid_efficiency=(intake_oil + intake_water) / theoretical,
        intake_efficiency=total / theoretical))


def _curves(curves) -> tuple[PumpCurve, ...]:
    rows = tuple(_iterable(curves, "curves", code="invalid_curve"))
    if not rows or any(type(row) is not PumpCurve for row in rows):
        raise _rejection("invalid_curve", "curves", "curves must hold at least one PumpCurve")
    if len({row.viscosity_cp for row in rows}) != len(rows):
        raise _rejection("invalid_curve", "curves", "two curves share a test viscosity")
    return tuple(sorted(rows, key=lambda row: row.viscosity_cp))


def _differential(intake_pressure_psia, discharge_pressure_psia) -> float:
    intake = _number(intake_pressure_psia, "invalid_pressure", "intake_pressure_psia", "psia",
                     minimum=0)
    discharge = _number(discharge_pressure_psia, "invalid_pressure", "discharge_pressure_psia",
                        "psia", minimum=0)
    if discharge < intake:
        raise _rejection("invalid_pressure", "discharge_pressure_psia",
                         f"the discharge pressure of {discharge!r} psia is below the intake "
                         f"pressure of {intake!r} psia", value=discharge, unit="psia",
                         limit=intake)
    return discharge - intake


@dataclass(frozen=True)
class ReadingEffect:
    """The answer at both ends of one declared reading error, the others held as read."""

    source: str
    intake_pressure_low_psia: float
    intake_pressure_high_psia: float
    surface_efficiency_low: float
    surface_efficiency_high: float
    intake_efficiency_low: float
    intake_efficiency_high: float


@dataclass(frozen=True)
class CurveBalance:
    """Displaced volume against intake volume plus the slip the curve expects.

    ``unexplained`` is displacement times speed, minus the intake volume, minus the curve slip:
    positive when the well delivers less than the curve. ``closes_alone`` names each declared
    error that on its own can bring it to zero. ``status`` is ``agrees_with_curve`` (zero lies
    between the two neighbouring viscosity curves), ``closed_by_one_reading_error``,
    ``closed_by_reading_errors_together`` or ``open_after_reading_errors``. None says why.
    The last three pairs are what a single quantity would have to be to close the balance, at
    the two ends of the curve slip: a relative change of both rates, or a free gas fraction
    (None when it would take negative gas).
    """

    differential_pressure_psi: float
    expected: CurveRate
    unexplained_low_bbl_day: float
    unexplained_high_bbl_day: float
    status: str
    closes_alone: tuple[str, ...]
    rate_change_to_close_low: float
    rate_change_to_close_high: float
    gas_fraction_to_close_low: float | None
    gas_fraction_to_close_high: float | None


@dataclass(frozen=True)
class OperatingCheck:
    """A pump's readings against its displacement and the intake limits the caller declared.

    A positive margin is inside the limit. The ``worst`` margins take the unfavourable end of
    one error: level for pressure, gas fraction or level for gas.
    ``balance`` is None without a curve, and then slip cannot be told from free gas or from a
    wrong rate at all.
    """

    intake_pressure_psia: float
    efficiency: VolumetricEfficiency
    intake_pressure_margin_psi: float
    worst_intake_pressure_margin_psi: float
    gas_fraction_margin: float
    worst_gas_fraction_margin: float
    effects: tuple[ReadingEffect, ...]
    balance: CurveBalance | None


def _fluid_table(fluid) -> tuple[IntakeFluid, ...]:
    rows = tuple(_iterable(fluid, "fluid", code="invalid_fluid"))
    if len(rows) < 2 or any(type(row) is not IntakeFluid for row in rows):
        raise _rejection("invalid_fluid", "fluid",
                         "fluid must hold IntakeFluid rows at two or more pressures, so that a "
                         "level error can reach the fluid properties")
    if len({row.intake_pressure_psia for row in rows}) != len(rows):
        raise _rejection("invalid_fluid", "fluid", "two fluid rows share a pressure")
    return tuple(sorted(rows, key=lambda row: row.intake_pressure_psia))


def _fluid_at(rows: tuple[IntakeFluid, ...], pressure: float) -> IntakeFluid:
    pressures = tuple(float(row.intake_pressure_psia) for row in rows)
    if not pressures[0] <= pressure <= pressures[-1]:
        raise _rejection(
            "pressure_outside_fluid_table", "intake_pressure_psia",
            f"an intake pressure of {pressure!r} psia, as read or at an end of the level error, "
            f"is outside the fluid table, {pressures[0]!r} to {pressures[-1]!r} psia",
            value=pressure, unit="psia",
            limit=pressures[0] if pressure < pressures[0] else pressures[-1])
    return IntakeFluid(pressure, *(
        interpolate(pressure, pressures, tuple(float(getattr(row, name)) for row in rows))
        for name in ("oil_fvf_rb_per_stb", "water_fvf_rb_per_stb", "free_gas_bbl_per_stb_oil")))


def operating_check(*, intake_pressure_psia: float, intake_psi_per_ft_of_level: float,
                    displacement_bbl_day_per_rpm: float, speed_rpm: float,
                    oil_rate_stb_day: float, water_rate_stb_day: float,
                    fluid: tuple[IntakeFluid, ...], minimum_intake_pressure_psia: float,
                    maximum_intake_gas_fraction: float, level_uncertainty_ft: float,
                    speed_uncertainty_rpm: float, rate_uncertainty_fraction: float,
                    gas_fraction_uncertainty: float, curves: tuple[PumpCurve, ...] | None = None,
                    discharge_pressure_psia: float | None = None,
                    viscosity_cp: float | None = None) -> OperatingCheck:
    """Efficiency and intake margins from a fluid level, a speed and test rates.

    Take ``intake_pressure_psia`` and ``intake_psi_per_ft_of_level`` from
    ``wellkit.well.annulus_pressure`` at the intake depth (``pressure_psia`` and
    ``psi_per_ft_of_level``), or supply your own. The level error moves the intake pressure,
    and through ``fluid`` the volume factors and free gas. The rate error is relative to the
    reading, as in ``wellkit.well``, and moves oil and water together. The gas fraction error
    is in absolute fraction of the intake stream. With ``curves``, ``discharge_pressure_psia``
    and ``viscosity_cp``, the slip the curve expects is set against the shortfall.
    """
    pressure = _number(intake_pressure_psia, "invalid_pressure", "intake_pressure_psia", "psia",
                       above=0)
    slope = _number(intake_psi_per_ft_of_level, "invalid_pressure",
                    "intake_psi_per_ft_of_level", "psi/ft")
    displacement = _displacement(displacement_bbl_day_per_rpm)
    speed = _speed(speed_rpm)
    oil, water = _rates(oil_rate_stb_day, water_rate_stb_day)
    rows = _fluid_table(fluid)
    minimum = _number(minimum_intake_pressure_psia, "invalid_limit",
                      "minimum_intake_pressure_psia", "psia", minimum=0)
    maximum = _number(maximum_intake_gas_fraction, "invalid_limit", "maximum_intake_gas_fraction",
                      "fraction", minimum=0, maximum=1)
    level_error = _number(level_uncertainty_ft, "invalid_uncertainty", "level_uncertainty_ft",
                          "ft", minimum=0)
    speed_error = _number(speed_uncertainty_rpm, "invalid_uncertainty", "speed_uncertainty_rpm",
                          "rpm", minimum=0)
    rate_error = _number(rate_uncertainty_fraction, "invalid_uncertainty",
                         "rate_uncertainty_fraction", "fraction", minimum=0)
    gas_error = _number(gas_fraction_uncertainty, "invalid_uncertainty",
                        "gas_fraction_uncertainty", "fraction", minimum=0, maximum=1)
    for field, value, limit, unit in (
            ("speed_uncertainty_rpm", speed_error, speed, "rpm"),
            ("rate_uncertainty_fraction", rate_error, 1.0, "fraction")):
        if value >= limit:
            raise _rejection("invalid_uncertainty", field, f"{field} must be below {limit:g}",
                             value=value, unit=unit, limit=limit)
    given = tuple(value is not None for value in (curves, discharge_pressure_psia, viscosity_cp))
    if any(given) and not all(given):
        raise _rejection("incomplete_curve_inputs", "curves",
                         "curves, discharge_pressure_psia and viscosity_cp go together")
    if curves is not None:
        curves = _curves(curves)

    def at(*, pressure=pressure, speed=speed, factor=1.0, gas_shift=0.0):
        """Efficiency with readings moved away from what was read."""
        properties = _fluid_at(rows, pressure)
        intake_oil = oil * factor * properties.oil_fvf_rb_per_stb
        intake_water = water * factor * properties.water_fvf_rb_per_stb
        gas = oil * factor * properties.free_gas_bbl_per_stb_oil
        if gas_shift:
            liquid = intake_oil + intake_water
            fraction = max(gas / (liquid + gas) + gas_shift, 0.0)
            if fraction >= 1:
                raise _rejection("invalid_uncertainty", "gas_fraction_uncertainty",
                                 "the gas fraction plus its uncertainty reaches 1",
                                 value=gas_error, unit="fraction")
            gas = liquid * fraction / (1.0 - fraction)
        return _efficiency(displacement * speed, oil * factor, water * factor, intake_oil,
                           intake_water, gas)

    base = at()
    swing = abs(slope) * level_error

    def samples(low: float, read: float, high: float, breaks) -> list[float]:
        """Both ends, the reading and every table or curve node between them."""
        return sorted({low, read, high, *(x for x in breaks if low < x < high)})

    pressure_breaks = [float(row.intake_pressure_psia) for row in rows]
    speed_breaks: list[float] = []
    if curves is not None and all(given):
        discharge = _number(discharge_pressure_psia, "invalid_pressure",
                            "discharge_pressure_psia", "psia", minimum=0)
        points = [point for curve in curves for point in curve.points]
        pressure_breaks += [discharge - p.differential_pressure_psi for p in points]
        speed_breaks = [float(p.speed_rpm) for p in points]
    # Each error on its own: the values its reading may take.
    ranges = {
        "level": ("pressure", samples(pressure - swing, pressure, pressure + swing,
                                      pressure_breaks)),
        "speed": ("speed", samples(speed - speed_error, speed, speed + speed_error,
                                   speed_breaks)),
        "rate": ("factor", [1.0 - rate_error, 1.0, 1.0 + rate_error]),
        "gas_fraction": ("gas_shift", [-gas_error, 0.0, gas_error]),
    }
    moved = {source: [({name: value}, at(**{name: value})) for value in values]
             for source, (name, values) in ranges.items()}
    effects = []
    for source, ends in moved.items():
        surface = [end.surface_efficiency for _, end in ends]
        intake = [end.intake_efficiency for _, end in ends]
        shift = swing if source == "level" else 0.0
        effects.append(_finite(ReadingEffect(
            source=source, intake_pressure_low_psia=pressure - shift,
            intake_pressure_high_psia=pressure + shift, surface_efficiency_low=min(surface),
            surface_efficiency_high=max(surface), intake_efficiency_low=min(intake),
            intake_efficiency_high=max(intake))))
    worst_gas = max(end.intake_gas_fraction
                    for _, end in (*moved["level"], *moved["gas_fraction"]))

    balance = None
    if all(given):
        def expected(change) -> CurveRate:
            return curve_rate(
                curves, displacement_bbl_day_per_rpm=displacement,
                speed_rpm=change.get("speed", speed),
                differential_pressure_psi=_differential(change.get("pressure", pressure),
                                                        discharge_pressure_psia),
                viscosity_cp=viscosity_cp)

        def unexplained(change, end: VolumetricEfficiency) -> tuple[float, float]:
            # theoretical - intake - slip, with slip = theoretical - curve rate
            there = expected(change)
            return (there.rate_low_bbl_day - end.intake_total_bbl_day,
                    there.rate_high_bbl_day - end.intake_total_bbl_day)

        def reaches_zero(cases) -> bool:
            values = [value for change, end in cases for value in unexplained(change, end)]
            return min(values) <= 0 <= max(values)

        curve = expected({})
        low, high = unexplained({}, base)
        closes = [source for source, ends in moved.items() if reaches_zero(ends)]
        together = []
        for values in product(*(values for _, values in ranges.values())):
            change = dict(zip((name for name, _ in ranges.values()), values))
            together.append((change, at(**change)))
        liquid = base.intake_oil_bbl_day + base.intake_water_bbl_day
        total = base.intake_total_bbl_day
        need = (curve.rate_low_bbl_day, curve.rate_high_bbl_day)
        gas_needed = tuple(1.0 - liquid / rate if rate >= liquid else None for rate in need)
        if low <= 0 <= high:
            status, closes = "agrees_with_curve", []
        elif closes:
            status = "closed_by_one_reading_error"
        elif reaches_zero(together):
            status = "closed_by_reading_errors_together"
        else:
            status = "open_after_reading_errors"
        balance = _finite(CurveBalance(
            differential_pressure_psi=_differential(pressure, discharge_pressure_psia),
            expected=curve, unexplained_low_bbl_day=low, unexplained_high_bbl_day=high,
            status=status, closes_alone=tuple(closes),
            rate_change_to_close_low=need[0] / total - 1.0,
            rate_change_to_close_high=need[1] / total - 1.0,
            gas_fraction_to_close_low=gas_needed[0], gas_fraction_to_close_high=gas_needed[1]))

    return _finite(OperatingCheck(
        intake_pressure_psia=pressure, efficiency=base,
        intake_pressure_margin_psi=pressure - minimum,
        worst_intake_pressure_margin_psi=pressure - swing - minimum,
        gas_fraction_margin=maximum - base.intake_gas_fraction,
        worst_gas_fraction_margin=maximum - worst_gas, effects=tuple(effects), balance=balance))


_public(__name__)
