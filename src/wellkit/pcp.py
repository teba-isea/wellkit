"""Progressing cavity pumps in field units: what a pump displaces, delivers and loads.

``displacement_from_geometry`` and ``volumetric_efficiency`` compare readings with what the
pump displaces. ``curve_rate`` reads the caller's catalogue or bench curve. ``pump_load`` gives
torque and power from a differential pressure. ``operating_check`` puts a fluid level, a speed
and test rates together and reports how far the reading errors move the answer. Nothing here
names a cause of failure, sizes a pump or computes flow in the tubing.
"""
from dataclasses import dataclass, fields
from itertools import product
from math import isfinite

from ._kernels.pcp import (HYDRAULIC_HP_FACTOR, SHAFT_HP_FACTOR, TORQUE_FACTOR,
                           bbl_per_d_per_rpm, interpolate, single_lobe_volume_mm3)
from ._validation import _iterable
from ._warnings import _warn_on_experimental_exports
from .well import _number, _rejection

__stability__ = "experimental"

__all__ = [
    "PumpDisplacement", "displacement_from_geometry",
    "IntakeFluid", "VolumetricEfficiency", "volumetric_efficiency",
    "CurvePoint", "PumpCurve", "CurveRate", "curve_rate",
    "PumpLoad", "pump_load",
    "ReadingEffect", "CurveBalance", "OperatingCheck", "operating_check",
]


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


@dataclass(frozen=True)
class PumpDisplacement:
    """What one rotor turn moves with a full, sealed cavity."""

    volume_per_revolution_cm3: float
    displacement_bbl_day_per_rpm: float


def displacement_from_geometry(*, eccentricity_mm: float, rotor_diameter_mm: float,
                               stator_pitch_mm: float,
                               radial_clearance_mm: float) -> PumpDisplacement:
    """Displacement of a single lobe (1:2) pump from its dimensions.

    ``rotor_diameter_mm`` is the diameter of the rotor's circular cross section, not the larger
    diameter ``d + 2e`` measured over the helix. ``stator_pitch_mm`` is twice the rotor pitch.
    ``radial_clearance_mm`` is the gap between rotor and stator on one side, half the difference of
    their diameters: 0 for the usual elastomer pump,
    whose interference this formula ignores, and positive for a rigid stator with a gap. A
    catalogue or bench pump constant describes a real pump better. Multilobe pumps are not
    covered.
    """
    eccentricity = _number(eccentricity_mm, "invalid_geometry", "eccentricity_mm", "mm", above=0)
    diameter = _number(rotor_diameter_mm, "invalid_geometry", "rotor_diameter_mm", "mm", above=0)
    pitch = _number(stator_pitch_mm, "invalid_geometry", "stator_pitch_mm", "mm", above=0)
    clearance = _number(radial_clearance_mm, "invalid_geometry", "radial_clearance_mm", "mm",
                        minimum=0)
    volume = single_lobe_volume_mm3(eccentricity, diameter, pitch, clearance)
    return _finite(PumpDisplacement(volume_per_revolution_cm3=volume / 1000.0,
                                    displacement_bbl_day_per_rpm=bbl_per_d_per_rpm(volume)))


@dataclass(frozen=True)
class IntakeFluid:
    """The caller's fluid properties at one intake pressure.

    ``free_gas_bbl_per_stb_oil`` is the volume of free gas that goes through the pump, at intake
    conditions, for each stock tank barrel of oil: what is left after dissolved gas and after
    the share that separates into the annulus. Use 0 when no free gas goes through the pump.
    ``intake_pressure_psia`` is the pressure at which these values hold.
    ``volumetric_efficiency`` does not use it; ``operating_check`` reads its table by it.
    """

    intake_pressure_psia: float
    oil_fvf_rb_per_stb: float
    water_fvf_rb_per_stb: float
    free_gas_bbl_per_stb_oil: float

    def __post_init__(self):
        _number(self.intake_pressure_psia, "invalid_fluid", "intake_pressure_psia", "psia",
                above=0)
        _number(self.oil_fvf_rb_per_stb, "invalid_fluid", "oil_fvf_rb_per_stb", "rb/STB", above=0)
        _number(self.water_fvf_rb_per_stb, "invalid_fluid", "water_fvf_rb_per_stb", "rb/STB",
                above=0)
        _number(self.free_gas_bbl_per_stb_oil, "invalid_fluid", "free_gas_bbl_per_stb_oil",
                "bbl/STB", minimum=0)


@dataclass(frozen=True)
class VolumetricEfficiency:
    """Efficiencies as fractions of the displaced volume, kept apart by where volumes are taken.

    ``surface_efficiency`` is stock tank liquid over displacement. ``intake_liquid_efficiency``
    takes the same liquid at intake conditions, and ``intake_efficiency`` adds the free gas. A
    value above 1 is returned as computed: it says the readings, the displacement or the fluid
    properties disagree.
    """

    theoretical_rate_bbl_day: float
    surface_liquid_rate_stb_day: float
    surface_efficiency: float
    intake_oil_bbl_day: float
    intake_water_bbl_day: float
    intake_free_gas_bbl_day: float
    intake_total_bbl_day: float
    intake_gas_fraction: float
    intake_liquid_efficiency: float
    intake_efficiency: float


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


def volumetric_efficiency(*, displacement_bbl_day_per_rpm: float, speed_rpm: float,
                          oil_rate_stb_day: float, water_rate_stb_day: float,
                          fluid: IntakeFluid) -> VolumetricEfficiency:
    """Volumetric efficiency at surface and at intake conditions from test rates.

    The rates must be what went through the pump: take off any diluent or other liquid that
    joins the stream above it. ``fluid`` holds the volume factors and free gas you supply.
    """
    displacement = _displacement(displacement_bbl_day_per_rpm)
    speed = _speed(speed_rpm)
    oil, water = _rates(oil_rate_stb_day, water_rate_stb_day)
    if type(fluid) is not IntakeFluid:
        raise _rejection("invalid_fluid", "fluid",
                         f"fluid must be an IntakeFluid, got a {type(fluid).__name__}")
    return _efficiency(displacement * speed, oil, water, oil * fluid.oil_fvf_rb_per_stb,
                       water * fluid.water_fvf_rb_per_stb, oil * fluid.free_gas_bbl_per_stb_oil)


@dataclass(frozen=True)
class CurvePoint:
    """One catalogue or bench reading: rate delivered at a speed and a differential pressure."""

    speed_rpm: float
    differential_pressure_psi: float
    rate_bbl_day: float

    def __post_init__(self):
        _number(self.speed_rpm, "invalid_curve", "speed_rpm", "rpm", above=0)
        _number(self.differential_pressure_psi, "invalid_curve", "differential_pressure_psi",
                "psi", minimum=0)
        _number(self.rate_bbl_day, "invalid_curve", "rate_bbl_day", "bbl/d", minimum=0)


@dataclass(frozen=True)
class PumpCurve:
    """Readings of one pump with one test liquid, whose viscosity is ``viscosity_cp``."""

    viscosity_cp: float
    points: tuple[CurvePoint, ...]

    def __post_init__(self):
        _number(self.viscosity_cp, "invalid_curve", "viscosity_cp", "cP", above=0)
        points = tuple(_iterable(self.points, "points", code="invalid_curve"))
        if not points or any(type(point) is not CurvePoint for point in points):
            raise _rejection("invalid_curve", "points", "points must hold CurvePoint readings")
        if len({(p.speed_rpm, p.differential_pressure_psi) for p in points}) != len(points):
            raise _rejection("invalid_curve", "points",
                             "two points share a speed and a differential pressure")
        object.__setattr__(self, "points", points)


@dataclass(frozen=True)
class CurveRate:
    """Rate and slip read from the curves; ``low`` equals ``high`` at a tested viscosity.

    Between two tested viscosities the two values are the readings of the two curves: no law of
    slip against viscosity is assumed, and they are not sure bounds, since curves of different
    liquids can cross. Slip is displacement times speed minus rate, so it can be
    slightly negative where a reading exceeds the displacement.
    """

    theoretical_rate_bbl_day: float
    rate_low_bbl_day: float
    rate_high_bbl_day: float
    slip_low_bbl_day: float
    slip_high_bbl_day: float
    lower_viscosity_cp: float
    upper_viscosity_cp: float


def _curves(curves) -> tuple[PumpCurve, ...]:
    rows = tuple(_iterable(curves, "curves", code="invalid_curve"))
    if not rows or any(type(row) is not PumpCurve for row in rows):
        raise _rejection("invalid_curve", "curves", "curves must hold at least one PumpCurve")
    if len({row.viscosity_cp for row in rows}) != len(rows):
        raise _rejection("invalid_curve", "curves", "two curves share a test viscosity")
    return tuple(sorted(rows, key=lambda row: row.viscosity_cp))


def _inside(value: float, low: float, high: float, code: str, field: str, unit: str, where: str):
    if not low <= value <= high:
        raise _rejection(code, field, f"{field} = {value!r} {unit} is outside {where}, "
                         f"{low!r} to {high!r} {unit}; the curve is not extrapolated",
                         value=value, unit=unit, limit=float(low if value < low else high))


def _read(curve: PumpCurve, speed: float, pressure: float) -> float:
    """Linear in pressure at each neighbouring tested speed, then linear in speed."""
    by_speed: dict[float, list[CurvePoint]] = {}
    for point in curve.points:
        by_speed.setdefault(float(point.speed_rpm), []).append(point)
    speeds = tuple(sorted(by_speed))
    _inside(speed, speeds[0], speeds[-1], "speed_outside_curve", "speed_rpm", "rpm",
            f"the speeds tested at {curve.viscosity_cp} cP")
    if speed in by_speed:
        neighbours = (speed,)
    else:
        neighbours = (max(s for s in speeds if s < speed), min(s for s in speeds if s > speed))
    rates = []
    for tested in neighbours:
        points = sorted(by_speed[tested], key=lambda p: p.differential_pressure_psi)
        pressures = tuple(float(p.differential_pressure_psi) for p in points)
        _inside(pressure, pressures[0], pressures[-1], "pressure_outside_curve",
                "differential_pressure_psi", "psi",
                f"the pressures tested at {tested} rpm and {curve.viscosity_cp} cP")
        rates.append(interpolate(pressure, pressures,
                                 tuple(float(p.rate_bbl_day) for p in points)))
    if len(neighbours) == 1:
        return rates[0]
    return interpolate(speed, neighbours, tuple(rates))


def curve_rate(curves: tuple[PumpCurve, ...], *, displacement_bbl_day_per_rpm: float,
               speed_rpm: float, differential_pressure_psi: float,
               viscosity_cp: float) -> CurveRate:
    """Rate and slip of the curve's pump at a speed, differential pressure and viscosity.

    It is what the pump did on test with single phase liquid. Free gas, wear, temperature and
    swelling in the well are not in it.
    """
    rows = _curves(curves)
    displacement = _displacement(displacement_bbl_day_per_rpm)
    speed = _speed(speed_rpm)
    pressure = _number(differential_pressure_psi, "invalid_pressure",
                       "differential_pressure_psi", "psi", minimum=0)
    viscosity = _number(viscosity_cp, "invalid_viscosity", "viscosity_cp", "cP", above=0)
    _inside(viscosity, float(rows[0].viscosity_cp), float(rows[-1].viscosity_cp),
            "viscosity_outside_curve", "viscosity_cp", "cP", "the tested viscosities")
    below = max((r for r in rows if r.viscosity_cp <= viscosity), key=lambda r: r.viscosity_cp)
    above = min((r for r in rows if r.viscosity_cp >= viscosity), key=lambda r: r.viscosity_cp)
    rates = sorted(_read(row, speed, pressure) for row in (below, above))
    theoretical = displacement * speed
    return _finite(CurveRate(
        theoretical_rate_bbl_day=theoretical, rate_low_bbl_day=rates[0],
        rate_high_bbl_day=rates[1], slip_low_bbl_day=theoretical - rates[1],
        slip_high_bbl_day=theoretical - rates[0],
        lower_viscosity_cp=float(below.viscosity_cp),
        upper_viscosity_cp=float(above.viscosity_cp)))


@dataclass(frozen=True)
class PumpLoad:
    """Ideal load at the pump, not a measured or design load: do not size rods, drive or motor
    with it.

    The ideal torque is ``V dP / 2 pi`` plus your friction torque. It did not match measured
    bench reports, whose torque rose 0.5 to 2.2 times as much with pressure as this formula on
    three pumps. ``diagnostics`` holds ``ideal_torque_not_verified_against_bench`` on every
    record. Rod and fluid friction between the pump and the wellhead is not in it.
    ``ideal_overall_efficiency`` is hydraulic over ideal shaft power, and None when that is 0.
    """

    differential_pressure_psi: float
    theoretical_rate_bbl_day: float
    hydraulic_power_hp: float
    ideal_hydraulic_torque_lbf_ft: float
    friction_torque_lbf_ft: float
    ideal_total_torque_lbf_ft: float
    ideal_shaft_power_hp: float
    ideal_overall_efficiency: float | None
    diagnostics: tuple[str, ...]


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


def pump_load(*, displacement_bbl_day_per_rpm: float, speed_rpm: float,
              pumped_rate_bbl_day: float, intake_pressure_psia: float,
              discharge_pressure_psia: float, friction_torque_lbf_ft: float) -> PumpLoad:
    """Ideal torque and power from the pressure the pump adds.

    These are not verified against a measured torque: see ``PumpLoad`` and do not size rods,
    drive or motor with them.

    Hydraulic torque is ``V dP / 2 pi`` on the displaced volume, and hydraulic power is the
    pumped rate times ``dP``. ``friction_torque_lbf_ft`` is the friction between rotor and
    stator, from a bench test or the maker; it has no default. Supply the discharge pressure:
    the library does not compute tubing flow. The relations hold for liquid; with free gas the
    pressure does not rise evenly along the pump and they are approximations.
    """
    displacement = _displacement(displacement_bbl_day_per_rpm)
    speed = _speed(speed_rpm)
    rate = _number(pumped_rate_bbl_day, "invalid_rate", "pumped_rate_bbl_day", "bbl/d",
                   minimum=0)
    difference = _differential(intake_pressure_psia, discharge_pressure_psia)
    friction = _number(friction_torque_lbf_ft, "invalid_torque", "friction_torque_lbf_ft",
                       "lbf ft", minimum=0)
    hydraulic = HYDRAULIC_HP_FACTOR * rate * difference
    torque = TORQUE_FACTOR * displacement * difference
    shaft = SHAFT_HP_FACTOR * (torque + friction) * speed
    return _finite(PumpLoad(
        differential_pressure_psi=difference, theoretical_rate_bbl_day=displacement * speed,
        hydraulic_power_hp=hydraulic, ideal_hydraulic_torque_lbf_ft=torque,
        friction_torque_lbf_ft=friction, ideal_total_torque_lbf_ft=torque + friction,
        ideal_shaft_power_hp=shaft,
        ideal_overall_efficiency=hydraulic / shaft if shaft > 0 else None,
        diagnostics=("ideal_torque_not_verified_against_bench",)))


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


for _stable in (PumpDisplacement, IntakeFluid, VolumetricEfficiency, displacement_from_geometry,
                volumetric_efficiency):
    _stable.__stability__ = "stable"

_warn_on_experimental_exports(__name__)
