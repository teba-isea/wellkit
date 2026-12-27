"""Progressing cavity pumps in field units: what a pump displaces, delivers and loads.

``displacement_from_geometry`` and ``volumetric_efficiency`` compare readings with what the
pump displaces; ``surface_efficiency`` needs only surface rates. ``curve_rate`` reads the bench curve of your own pump. ``pump_load`` gives the
hydraulic torque of a differential pressure, which is not shaft torque. Nothing here names a cause of failure, sizes a pump, chooses a speed or computes
flow in the tubing.
"""
from dataclasses import dataclass, fields
from math import isfinite
from typing import Literal

from ._kernels.pcp import (TORQUE_FACTOR, bbl_per_d_per_rpm, interpolate,
                           single_lobe_volume_mm3)
from ._validation import _iterable
from ._removed import refuse_removed_attribute as _refuse_removed_attribute
from ._boundary import public as _public
from .well import _number, _rejection

__stability__ = "stable"

__all__ = [
    "PumpDisplacement", "displacement_from_geometry",
    "IntakeFluid", "VolumetricEfficiency", "volumetric_efficiency",
    "SurfaceEfficiency", "surface_efficiency",
    "CurvePoint", "PumpCurve", "CurveRate", "curve_rate",
    "PumpLoad", "pump_load",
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
    ``volumetric_efficiency`` does not use it.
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
class SurfaceEfficiency:
    """Liquid that went through the pump, as measured at surface, over the displaced volume.

    ``diagnostics`` holds ``above_displacement`` when the efficiency is above 1: the rates, the
    pump constant, the speed or the place of the diluent disagree.
    """

    theoretical_rate_bbl_day: float
    pumped_liquid_stb_day: float
    surface_efficiency: float
    diagnostics: tuple[str, ...]


def surface_efficiency(*, displacement_bbl_day_per_rpm: float, speed_rpm: float,
                       liquid_with_diluent_stb_day: float, diluent_rate_stb_day: float,
                       diluent_injection: Literal["below_pump", "above_pump"]
                       ) -> SurfaceEfficiency:
    """Volumetric efficiency of a well test from surface rates and the place of the diluent.

    ``liquid_with_diluent_stb_day`` is all the liquid measured: oil, water and any diluent.
    ``diluent_rate_stb_day`` is the diluent in it, 0 without injection.
    ``diluent_injection="below_pump"`` means the diluent enters under the pump intake and goes
    through the pump, so nothing is taken off. ``"above_pump"`` means it joins the stream after the
    pump, at any depth up to surface, and is taken off. It has no default.

    Volumes are added and subtracted as measured: no shrinkage, volume factor or free gas. Use
    ``volumetric_efficiency`` for intake conditions, or if water and oil rates are already apart.
    """
    displacement = _displacement(displacement_bbl_day_per_rpm)
    speed = _speed(speed_rpm)
    liquid = _number(liquid_with_diluent_stb_day, "invalid_rate", "liquid_with_diluent_stb_day", "STB/d", above=0)
    diluent = _number(diluent_rate_stb_day, "invalid_rate", "diluent_rate_stb_day", "STB/d",
                      minimum=0)
    if diluent_injection not in ("below_pump", "above_pump"):
        raise _rejection("invalid_option", "diluent_injection",
                         "diluent_injection must be 'below_pump' or 'above_pump'")
    if diluent > liquid:
        raise _rejection("invalid_rate", "diluent_rate_stb_day",
                         f"the diluent, {diluent!r} STB/d, is part of the measured liquid and "
                         f"cannot exceed its {liquid!r} STB/d", value=diluent, unit="STB/d",
                         limit=liquid)
    pumped = liquid - diluent if diluent_injection == "above_pump" else liquid
    theoretical = displacement * speed
    if not theoretical > 0:
        raise _rejection("numeric_range", "speed_rpm",
                         "the displaced volume is too small to represent as a float")
    efficiency = pumped / theoretical
    return _finite(SurfaceEfficiency(
        theoretical_rate_bbl_day=theoretical, pumped_liquid_stb_day=pumped,
        surface_efficiency=efficiency,
        diagnostics=("above_displacement",) if efficiency > 1 else ()))


@dataclass(frozen=True)
class CurvePoint:
    """One bench reading of your pump: rate at a speed and a differential pressure."""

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
    """Bench readings of one pump with one test liquid of viscosity ``viscosity_cp``."""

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
    """Rate and slip that your pump gave on its own bench test, read between the readings.

    Straight lines in pressure and then in speed, at most between the two nearest of each. Outside
    the tested speeds, pressures or viscosities the call is refused: nothing is extrapolated.

    Leaving out one pressure reading of a measured pump on water and reading it from its
    neighbours missed by up to 6.2 %, with a median of 1.5 % over nine readings. That is one pump
    and one liquid, with readings about 400 psi apart. Readings further apart can miss by more.

    It is what the pump did on test with single phase liquid. Free gas, wear, temperature and
    swelling in the well are not in it, and the curve of another pump of the same model, or of a
    catalogue, is not the curve of yours.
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
    """Hydraulic torque: the part of the pump torque that raises the pressure, and nothing else.

    It is not shaft torque and must not be used alone to size rods, drive or motor. The shaft
    also carries the friction of rotor against stator, viscous drag, and the friction of rods and
    fluid up to the wellhead. ``diagnostics`` holds ``not_shaft_torque`` and
    ``not_for_sizing_alone`` on every record.
    """

    differential_pressure_psi: float
    hydraulic_torque_not_shaft_lbf_ft: float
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


def pump_load(*, displacement_bbl_day_per_rpm: float, intake_pressure_psia: float,
              discharge_pressure_psia: float) -> PumpLoad:
    """Hydraulic torque of the pressure that the pump adds, not its shaft torque.

    It is ``V dP / 2 pi`` on the displaced volume. Do not size rods, drive or motor with it
    alone: in bench reports of three pumps the reported torque rose 2.2, 0.9 and 0.5 times as
    fast with pressure, and a handbook puts friction at 10 to 40 % of it for a well fitted pump
    and says it can exceed it when the fit is poor or too tight.

    Supply the discharge pressure: the library does not compute tubing flow here. The relation
    holds for liquid. With free gas the pressure does not rise evenly along the pump and it is an
    approximation.
    """
    displacement = _displacement(displacement_bbl_day_per_rpm)
    difference = _differential(intake_pressure_psia, discharge_pressure_psia)
    return _finite(PumpLoad(
        differential_pressure_psi=difference,
        hydraulic_torque_not_shaft_lbf_ft=TORQUE_FACTOR * displacement * difference,
        diagnostics=("not_shaft_torque", "not_for_sizing_alone")))



def __getattr__(name):
    _refuse_removed_attribute(__name__, name)

_public(__name__)
