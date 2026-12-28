"""Crude mixed with a lighter diluent, in field units, and the net crude of a diluted well.

``blend_density`` and ``blend_viscosity`` give properties of the mixture, ``diluent_for_api`` and
``diluent_for_viscosity`` the diluent that reaches a target, and ``net_crude`` the crude left
after water, sediment and injected diluent. Every function covers dead, water-free oil: none
covers solution gas, emulsions or asphaltene stability.
"""
from dataclasses import dataclass
from math import hypot
from typing import Literal, NamedTuple

from ._kernels import diluent as _kernel
from ._boundary import public as _public
from ._validation import _number, _rejection

__stability__ = "stable"

__all__ = [
    "BlendDensity", "blend_density",
    "RuleViscosity", "BlendViscosity", "blend_viscosity",
    "DiluentForApi", "diluent_for_api",
    "RuleFraction", "DiluentForViscosity", "diluent_for_viscosity",
    "ErrorPart", "NetCrude", "net_crude",
    "ImpliedCrude", "implied_crude_api",
]

VolumeMethod = Literal["ideal", "api_12_3"]
ViscosityRule = Literal["refutas", "shu"]

_RULES = ("refutas", "shu")
_WATER_60F_KG_M3 = 999.016
# Below this the double logarithm nears its singularity at 0.2 cSt and its error grows.
_REFUTAS_MINIMUM_CST = 0.3
# The measured blends of evaluation/evaluate_diluent.py.
_EVALUATED = {
    "temperature_f": (77.0, 347.0),
    "crude_viscosity_cp": (8.9, 40700.0),
    "diluent_kinematic_viscosity_cst": (0.16, 0.62),
    "diluent_mass_fraction": (0.03, 0.5),
}


def _choice(value, options: tuple[str, ...], code: str, field: str) -> str:
    if type(value) is not str or value not in options:
        raise _rejection(code, field, f"{field} must be one of {', '.join(options)}, "
                         f"got {value!r}" if type(value) is str else
                         f"{field} must be one of {', '.join(options)}, "
                         f"got a {type(value).__name__}")
    return value


def _fraction(value, field: str) -> float:
    return _number(value, "invalid_fraction", field, "fraction", minimum=0, maximum=1)


def _to_kg_m3(api: float) -> float:
    return _WATER_60F_KG_M3 * 141.5 / (131.5 + api)


def _to_api(kg_m3: float) -> float:
    return 141.5 * _WATER_60F_KG_M3 / kg_m3 - 131.5


def _gravities(crude_api, diluent_api, volume_method) -> tuple[float, float]:
    """Densities of crude and diluent at 60 F in kg/m3, inside the data of the method."""
    crude_api = _number(crude_api, "invalid_gravity", "crude_api", "degAPI", minimum=0,
                        maximum=150)
    diluent_api = _number(diluent_api, "invalid_gravity", "diluent_api", "degAPI", minimum=0,
                          maximum=150)
    if diluent_api <= crude_api:
        raise _rejection("diluent_not_lighter", "diluent_api",
                         f"the diluent, {diluent_api} degAPI, must be lighter than the crude, "
                         f"{crude_api} degAPI", value=diluent_api, unit="degAPI", limit=crude_api)
    densities = _to_kg_m3(crude_api), _to_kg_m3(diluent_api)
    if _choice(volume_method, ("ideal", "api_12_3"), "unknown_volume_method",
               "volume_method") == "api_12_3":
        for field, api, density, (low, high) in (
                ("crude_api", crude_api, densities[0], _kernel.SHRINKAGE_CRUDE_KG_M3),
                ("diluent_api", diluent_api, densities[1], _kernel.SHRINKAGE_DILUENT_KG_M3)):
            if not low <= density <= high:
                limit = _to_api(high if density > high else low)
                raise _rejection(
                    "outside_shrinkage_data", field,
                    f"api_12_3 has data for {field} from {_to_api(high):.1f} to "
                    f"{_to_api(low):.1f} degAPI, got {api}; volume_method='ideal' ignores the "
                    "shrinkage", value=api, unit="degAPI", limit=limit)
    return densities


@dataclass(frozen=True, kw_only=True)
class BlendDensity:
    """Gravity and volume of a blend at 60 F and atmospheric pressure.

    The fractions are of the diluent over crude plus diluent before mixing. The shrinkage is
    the volume lost, as a fraction of the sum of the two volumes, and 0 for ideal mixing.
    """

    blend_api: float
    blend_specific_gravity: float
    diluent_volume_fraction: float
    diluent_mass_fraction: float
    shrinkage_fraction: float
    volume_method: VolumeMethod


def _blend(volume_fraction: float, densities: tuple[float, float], method) -> BlendDensity:
    crude, diluent = densities
    mass = (1.0 - volume_fraction) * crude + volume_fraction * diluent
    lost = _kernel.shrinkage(volume_fraction, crude, diluent) if method == "api_12_3" else 0.0
    density = mass / (1.0 - lost)
    return BlendDensity(
        blend_api=_to_api(density), blend_specific_gravity=density / _WATER_60F_KG_M3,
        diluent_volume_fraction=volume_fraction,
        diluent_mass_fraction=volume_fraction * diluent / mass,
        shrinkage_fraction=lost, volume_method=method)


def blend_density(*, crude_api: float, diluent_api: float, diluent_fraction: float,
                  fraction_basis: Literal["volume", "mass"],
                  volume_method: VolumeMethod) -> BlendDensity:
    """API gravity of crude mixed with diluent, from a mass balance at 60 F.

    ``diluent_fraction`` is diluent over crude plus diluent, by volume at 60 F before mixing or
    by mass. ``volume_method="api_12_3"`` subtracts the shrinkage of API MPMS 12.3, for crude of
    13 to 88 and diluent of 27.5 to 111.8 degAPI. ``"ideal"`` adds the volumes: it makes the
    blend too light, by 0 to 0.5 % of density in blends measured with 3 and 6 % condensate.

    API gravities are never averaged. The result says nothing of vapour lost from a volatile
    diluent or of asphaltenes.
    """
    densities = _gravities(crude_api, diluent_api, volume_method)
    fraction = _fraction(diluent_fraction, "diluent_fraction")
    if _choice(fraction_basis, ("volume", "mass"), "unknown_fraction_basis",
               "fraction_basis") == "mass":
        crude, diluent = (1.0 - fraction) / densities[0], fraction / densities[1]
        fraction = diluent / (crude + diluent)
    return _blend(fraction, densities, volume_method)


@dataclass(frozen=True, kw_only=True)
class DiluentForApi:
    """The least diluent that brings the blend to the target gravity.

    ``diluent_per_crude`` is the ratio of volumes at 60 F, in barrels per barrel.
    """

    diluent_per_crude: float
    blend: BlendDensity


def diluent_for_api(*, crude_api: float, diluent_api: float, target_api: float,
                    volume_method: VolumeMethod) -> DiluentForApi:
    """Diluent that brings a crude to a target API gravity: ``blend_density`` inverted.

    A small error in the crude gravity moves the answer a lot. In the published case, 1 kg/m3
    more in the crude asks for 4 % more diluent.
    """
    densities = _gravities(crude_api, diluent_api, volume_method)
    target = _number(target_api, "invalid_gravity", "target_api", "degAPI", minimum=0,
                     maximum=150)
    if not crude_api <= target < diluent_api:
        raise _rejection("target_unreachable", "target_api",
                         f"target_api must be from that of the crude, {crude_api}, to below that "
                         f"of the diluent, {diluent_api}, got {target}", value=target,
                         unit="degAPI", limit=float(crude_api if target < crude_api
                                                    else diluent_api))
    fraction = 0.0 if target == crude_api else _kernel.bisect(
        lambda x: _blend(x, densities, volume_method).blend_api - target, 0.0, 1.0)
    return DiluentForApi(diluent_per_crude=fraction / (1.0 - fraction),
                         blend=_blend(fraction, densities, volume_method))


@dataclass(frozen=True, kw_only=True)
class RuleViscosity:
    """Dead viscosity of the blend by one rule, or None with the reason."""

    rule: ViscosityRule
    viscosity_cp: float | None
    reason: str | None


@dataclass(frozen=True, kw_only=True)
class BlendViscosity:
    """Dead viscosity of a blend at one temperature.

    ``by_rule`` has both rules: their spread shows how much the choice matters, not the error.
    ``outside_evaluated`` names the inputs beyond the measured blends Wellkit checked.
    """

    temperature_f: float
    viscosity_cp: float
    rule: ViscosityRule
    by_rule: tuple[RuleViscosity, ...]
    outside_evaluated: tuple[str, ...]


class _Obstacle(NamedTuple):
    """The input that keeps a rule from being used."""

    field: str
    reason: str
    value: float
    unit: str
    limit: float


def _obstacles(crude_cp: float, diluent_cp: float, crude_g_cm3: float,
               diluent_g_cm3: float) -> dict[str, _Obstacle | None]:
    """What keeps each rule from having a sound value, looking at both fluids."""
    crude, diluent = crude_cp / crude_g_cm3, diluent_cp / diluent_g_cm3
    double_log = None
    for name, value in (("diluent", diluent), ("crude", crude)):
        if value < _REFUTAS_MINIMUM_CST:
            double_log = _Obstacle(f"{name}_viscosity_cp", f"the {name} has {value:.3g} cSt and "
                                   f"the rule is used from {_REFUTAS_MINIMUM_CST}", value, "cSt",
                                   _REFUTAS_MINIMUM_CST)
            break
    if double_log is None and crude <= diluent:
        double_log = _Obstacle("crude_viscosity_cp", f"the crude has {crude:.3g} cSt and the rule "
                               f"needs more than the {diluent:.3g} cSt of the diluent", crude,
                               "cSt", diluent)
    least = _kernel.shu_least_crude_cp(diluent_cp, crude_g_cm3, diluent_g_cm3)
    return {
        "refutas": double_log,
        "shu": None if crude_cp >= least else _Obstacle(
            "crude_viscosity_cp", f"the crude has {crude_cp:.3g} cP and with this diluent the "
            f"rule needs at least {least:.3g}, where its weight is 1", crude_cp, "cP", least),
    }


def _viscosity_inputs(temperature_f, crude_viscosity_cp, diluent_viscosity_cp,
                      crude_density_lbm_ft3, diluent_density_lbm_ft3, rule):
    """Checked temperature and rule arguments, with the reason each rule cannot be used."""
    temperature = _number(temperature_f, "invalid_temperature", "temperature_f", "degF",
                          minimum=0, maximum=700)
    crude, diluent = (_number(value, "invalid_viscosity", field, "cP",
                              minimum=0.001, maximum=1e9)
                      for value, field in ((crude_viscosity_cp, "crude_viscosity_cp"),
                                           (diluent_viscosity_cp, "diluent_viscosity_cp")))
    if diluent >= crude:
        raise _rejection("diluent_not_lighter", "diluent_viscosity_cp",
                         f"the diluent, {diluent} cP, must be less viscous than the crude, "
                         f"{crude} cP", value=diluent, unit="cP", limit=crude)
    densities = [_number(value, "invalid_density", field, "lbm/ft3", minimum=20, maximum=75)
                 * _kernel.LBM_FT3_TO_KG_M3 / 1000.0
                 for value, field in ((crude_density_lbm_ft3, "crude_density_lbm_ft3"),
                                      (diluent_density_lbm_ft3, "diluent_density_lbm_ft3"))]
    if densities[1] >= densities[0]:
        raise _rejection("diluent_not_lighter", "diluent_density_lbm_ft3",
                         "the diluent must be less dense than the crude at temperature_f",
                         value=float(diluent_density_lbm_ft3), unit="lbm/ft3",
                         limit=float(crude_density_lbm_ft3))
    _choice(rule, _RULES, "unknown_rule", "rule")
    values = crude, diluent, *densities
    obstacles = _obstacles(*values)
    if (obstacle := obstacles[rule]) is not None:
        raise _rejection("rule_not_applicable", obstacle.field,
                         f"{rule} cannot be used: {obstacle.reason}", value=obstacle.value,
                         unit=obstacle.unit, limit=obstacle.limit)
    reasons = {name: item and item.reason for name, item in obstacles.items()}
    return temperature, values, reasons


def _outside(temperature: float, values: tuple[float, ...], fraction: float) -> tuple[str, ...]:
    checked = {"temperature_f": temperature, "crude_viscosity_cp": values[0],
               "diluent_kinematic_viscosity_cst": values[1] / values[3],
               "diluent_mass_fraction": fraction}
    return tuple(name for name, (low, high) in _EVALUATED.items()
                 if not low <= checked[name] <= high)


def blend_viscosity(*, temperature_f: float, crude_viscosity_cp: float,
                    diluent_viscosity_cp: float, crude_density_lbm_ft3: float,
                    diluent_density_lbm_ft3: float, diluent_mass_fraction: float,
                    rule: ViscosityRule) -> BlendViscosity:
    """Dead viscosity of crude mixed with diluent, by a mixing rule you name.

    Both viscosities and both densities are at ``temperature_f``. Measure the viscosities:
    correlations put heavy oil far off, and the error passes to the blend. ``blend_density``
    turns a volume fraction into the mass fraction.

    ``"refutas"`` is the double-log rule by mass, and ``"shu"`` that of Shu (1984) for bitumen
    with a light solvent. Neither is exact. Against 33 measurements of heavy oil and bitumen
    with condensate, the median error was 9 % for ``"refutas"``, from -20 to +19 % on the 14 it
    accepts, and 12 % for ``"shu"``, from -37 to +44 %. With pentane, heptane and toluene the
    errors reached +32 % and +185 %. In one blend with a light crude both gave about half the
    measured value. No blend with naphtha was found. One measured blend of your fluids is better
    than either rule.

    The range of ``"refutas"`` is flattered: it is used only from 0.3 cSt, a limit chosen on
    these same blends, and between 0.2 and 0.3 cSt it reached -39 %. Two theses print viscosities
    2.38 times apart for one of the bitumens. With the higher one the condensate errors are
    -13 to +19 % and -27 to +70 %.

    A rule that has no sound value for either fluid is refused with ``rule_not_applicable``.

    The result is for dead, water-free, Newtonian oil. It does not see solution gas, emulsified
    water or asphaltenes that precipitate.
    """
    temperature, values, reasons = _viscosity_inputs(
        temperature_f, crude_viscosity_cp, diluent_viscosity_cp, crude_density_lbm_ft3,
        diluent_density_lbm_ft3, rule)
    fraction = _fraction(diluent_mass_fraction, "diluent_mass_fraction")
    by_rule = {name: None if reason else _kernel.blend_viscosity_cp(name, *values, fraction)
               for name, reason in reasons.items()}
    return BlendViscosity(
        temperature_f=temperature, viscosity_cp=by_rule[rule], rule=rule,
        by_rule=tuple(RuleViscosity(rule=name, viscosity_cp=value, reason=reasons[name])
                      for name, value in by_rule.items()),
        outside_evaluated=_outside(temperature, values, fraction))


@dataclass(frozen=True, kw_only=True)
class RuleFraction:
    """Diluent mass fraction that one rule asks for, or None with the reason."""

    rule: ViscosityRule
    diluent_mass_fraction: float | None
    reason: str | None


@dataclass(frozen=True, kw_only=True)
class DiluentForViscosity:
    """Diluent mass fraction that reaches a dead viscosity, with both rules side by side."""

    temperature_f: float
    target_viscosity_cp: float
    diluent_mass_fraction: float
    rule: ViscosityRule
    by_rule: tuple[RuleFraction, ...]
    outside_evaluated: tuple[str, ...]


def diluent_for_viscosity(*, temperature_f: float, crude_viscosity_cp: float,
                          diluent_viscosity_cp: float, crude_density_lbm_ft3: float,
                          diluent_density_lbm_ft3: float, target_viscosity_cp: float,
                          rule: ViscosityRule) -> DiluentForViscosity:
    """Diluent that brings a crude to a dead viscosity: ``blend_viscosity`` inverted.

    The limits and errors are those of ``blend_viscosity``. Use ``blend_density`` with
    ``fraction_basis="mass"`` to turn the answer into volumes at 60 F.
    """
    temperature, values, reasons = _viscosity_inputs(
        temperature_f, crude_viscosity_cp, diluent_viscosity_cp, crude_density_lbm_ft3,
        diluent_density_lbm_ft3, rule)
    target = _number(target_viscosity_cp, "invalid_viscosity", "target_viscosity_cp", "cP",
                     above=0)
    crude, diluent = values[:2]
    if not diluent < target <= crude:
        raise _rejection("target_unreachable", "target_viscosity_cp",
                         "target_viscosity_cp must be above that of the diluent, "
                         f"{diluent}, and at most that of the crude, {crude}, got {target}",
                         value=target, unit="cP", limit=crude if target > crude else diluent)

    def reach(name: str) -> float:
        if target == crude:
            return 0.0
        return _kernel.bisect(
            lambda w: target - _kernel.blend_viscosity_cp(name, *values, w), 0.0, 1.0)

    by_rule = {name: None if reason else reach(name) for name, reason in reasons.items()}
    return DiluentForViscosity(
        temperature_f=temperature, target_viscosity_cp=target,
        diluent_mass_fraction=by_rule[rule], rule=rule,
        by_rule=tuple(RuleFraction(rule=name, diluent_mass_fraction=value, reason=reasons[name])
                      for name, value in by_rule.items()),
        outside_evaluated=_outside(temperature, values, by_rule[rule]))


@dataclass(frozen=True, kw_only=True)
class ErrorPart:
    """What the declared error of one input adds to the error of the net crude."""

    field: str
    error_stb_d: float


@dataclass(frozen=True, kw_only=True)
class NetCrude:
    """Crude left in a gross liquid volume after water, sediment and injected diluent.

    Volumes are at 60 F over the declared interval. ``error_stb_d`` is one standard deviation.
    ``diagnostics`` holds ``not_distinguishable_from_zero`` when the rate is at most twice that
    error, a limit chosen by Wellkit. Its absence does not mean that the inputs are right.
    """

    net_crude_stb: float
    net_crude_stb_d: float
    error_stb_d: float
    error_parts: tuple[ErrorPart, ...]
    crude_share_of_gross: float
    diluent_volume_fraction: float
    water_sediment_stb: float
    shrinkage_stb: float
    water_sediment_basis: Literal["blend", "crude"]
    volume_method: VolumeMethod
    diagnostics: tuple[str, ...]


def net_crude(*, gross_liquid_stb: float, water_sediment_fraction: float,
              water_sediment_basis: Literal["blend", "crude"], diluent_stb: float,
              interval_days: float, crude_api: float | None, diluent_api: float | None,
              volume_method: VolumeMethod, gross_liquid_relative_error: float,
              water_sediment_error: float, diluent_relative_error: float) -> NetCrude:
    """Crude produced by a well that receives diluent.

    ``gross_liquid_stb`` (crude, diluent, water and sediment) and ``diluent_stb`` are volumes at
    60 F over the same interval. ``water_sediment_basis`` says where the sample was taken:
    ``"blend"`` for the gross liquid, ``"crude"`` for the liquid before the diluent enters.
    A diluent of None is refused because it is unknown. Write 0 when none was injected.

    Only ``"api_12_3"`` uses the two gravities. Pass None for them with ``"ideal"``, which
    makes the net crude too low by the shrinkage it ignores.

    The errors are standard deviations, independent of each other: relative for the two
    volumes, absolute for the fraction. They are carried to first order. The net crude is a
    difference between large numbers, so its relative error can be many times theirs.

    No published solved case of this balance was found. It rests on two published shrinkage
    cases solved backwards for the crude, on cases worked by hand, and on finite differences and
    random sampling for the error. None of them is a measured well.

    A negative result is refused. A positive one does not prove the inputs right: diluent
    still in the well, a wrong basis or a meter that drifts all pass unseen, and the declared
    errors cover none of them, nor the gravities or the shrinkage equation.
    """
    if diluent_stb is None:
        raise _rejection("missing_diluent", "diluent_stb",
                         "diluent_stb is unknown, so the net crude is unknown; pass 0 only if "
                         "no diluent was injected", unit="stb")
    gross = _number(gross_liquid_stb, "invalid_volume", "gross_liquid_stb", "stb", above=0,
                    maximum=1e12)
    diluent = _number(diluent_stb, "invalid_volume", "diluent_stb", "stb", minimum=0,
                      maximum=1e12)
    wet = _fraction(water_sediment_fraction, "water_sediment_fraction")
    _choice(water_sediment_basis, ("blend", "crude"), "unknown_water_basis",
            "water_sediment_basis")
    days = _number(interval_days, "invalid_interval", "interval_days", "d",
                   minimum=1 / 1440)
    densities = None
    if None not in (crude_api, diluent_api):
        densities = _gravities(crude_api, diluent_api, volume_method)
    elif _choice(volume_method, ("ideal", "api_12_3"), "unknown_volume_method",
                 "volume_method") == "api_12_3" and diluent > 0.0:
        field = "crude_api" if crude_api is None else "diluent_api"
        raise _rejection("missing_gravity", field, f"api_12_3 needs {field}; volume_method="
                         "'ideal' does without it and ignores the shrinkage", unit="degAPI")
    gross_error, wet_error, diluent_error = (
        _number(value, "invalid_error", field, "fraction", minimum=0, maximum=1)
        for value, field in ((gross_liquid_relative_error, "gross_liquid_relative_error"),
                             (water_sediment_error, "water_sediment_error"),
                             (diluent_relative_error, "diluent_relative_error")))
    on_crude = water_sediment_basis == "crude"
    if on_crude and wet == 1.0:
        raise _rejection("invalid_fraction", "water_sediment_fraction",
                         "water_sediment_fraction must be below 1 on the crude basis",
                         value=wet, unit="fraction", limit=1.0)

    water_per_crude = wet / (1.0 - wet) if on_crude else 0.0
    target = gross if on_crude else gross * (1.0 - wet)
    crude, by_target, by_diluent = _kernel.crude_volume(
        target, water_per_crude, diluent, densities if volume_method == "api_12_3" else None)
    if on_crude:
        by_gross, by_wet = by_target, -by_target * crude / (1.0 - wet) ** 2
    else:
        by_gross, by_wet = by_target * (1.0 - wet), -by_target * gross
    parts = {
        "gross_liquid_stb": abs(by_gross) * gross * gross_error,
        "water_sediment_fraction": abs(by_wet) * wet_error,
        "diluent_stb": abs(by_diluent) * diluent * diluent_error,
    }
    error = hypot(*parts.values())
    if crude < 0.0:
        explained = ("the declared errors could explain it" if -crude <= 2.0 * error
                     else "the declared errors do not explain it")
        raise _rejection(
            "negative_net_crude", "diluent_stb",
            f"the liquid without water and sediment is smaller than the {diluent:g} stb of "
            f"diluent by {-crude:.4g} stb, and {explained}: check that both volumes cover the "
            "same interval at 60 F, the basis of the water and sediment, the meters, and "
            "diluent still in the well", value=crude, unit="stb", limit=0.0)
    water = water_per_crude * crude if on_crude else gross * wet
    hydrocarbon = crude + diluent
    return NetCrude(
        net_crude_stb=crude, net_crude_stb_d=crude / days, error_stb_d=error / days,
        error_parts=tuple(ErrorPart(field=field, error_stb_d=part / days)
                          for field, part in parts.items()),
        crude_share_of_gross=crude / gross,
        diluent_volume_fraction=diluent / hydrocarbon if hydrocarbon else 0.0,
        water_sediment_stb=water, shrinkage_stb=max(0.0, hydrocarbon + water - gross),
        water_sediment_basis=water_sediment_basis, volume_method=volume_method,
        diagnostics=() if crude > 2.0 * error else ("not_distinguishable_from_zero",))


@dataclass(frozen=True, kw_only=True)
class ImpliedCrude:
    """The gravity the crude would need for the blend read, and how much it moves.

    ``per_blend_api`` and ``per_diluent_api`` are degrees of crude gravity per degree of the
    blend and of the diluent; ``per_percent_diluent_ratio`` per 1 % more diluent over crude.
    ``diagnostics`` always holds ``does_not_check_itself`` and ``ideal_volumes``.
    """

    crude_api: float
    diluent_per_crude: float
    per_blend_api: float
    per_diluent_api: float
    per_percent_diluent_ratio: float
    diagnostics: tuple[str, ...]


def implied_crude_api(*, blend_api: float, diluent_api: float, crude_stb_d: float,
                      diluent_stb_d: float) -> ImpliedCrude:
    """Gravity of the crude without diluent, from the gravity of its blend and the two rates.

    The mass balance of ``blend_density`` with ``volume_method="ideal"`` solved for the crude:
    ``rho_crude = rho_blend + (V_diluent / V_crude) (rho_blend - rho_diluent)``. Ideal volumes
    ignore shrinkage, so the implied gravity tends to come out low.

    It is a rearrangement, not a measurement. It puts every error of the four inputs into the
    crude, and putting it back into the balance returns the blend read, so it checks nothing. If
    a meter derived any of the inputs from an assumed crude gravity, it only returns that
    assumption. Compare it with a laboratory gravity of the crude.
    """
    blend = _number(blend_api, "invalid_gravity", "blend_api", "degAPI", minimum=0, maximum=150)
    light = _number(diluent_api, "invalid_gravity", "diluent_api", "degAPI", minimum=0,
                    maximum=150)
    crude = _number(crude_stb_d, "invalid_rate", "crude_stb_d", "stb/d", above=0)
    diluent = _number(diluent_stb_d, "invalid_rate", "diluent_stb_d", "stb/d", minimum=0)
    if light <= blend:
        raise _rejection("diluent_not_lighter", "diluent_api",
                         f"the diluent, {light} degAPI, must be lighter than the blend, {blend}",
                         value=light, unit="degAPI", limit=blend)
    ratio = diluent / crude
    mixed, thin = _to_kg_m3(blend), _to_kg_m3(light)
    heavy = mixed + ratio * (mixed - thin)
    api = _to_api(heavy)
    if not -10 <= api:
        raise _rejection("inconsistent_blend", "blend_api",
                         f"these rates and gravities ask for a crude of {api:.1f} degAPI, which "
                         "no crude has: one of the four is wrong", value=api, unit="degAPI")
    # d rho / d api = -rho**2 / k and d api / d rho = -k / rho**2, with k = 141.5 rho_water.
    scale = 141.5 * _WATER_60F_KG_M3
    return ImpliedCrude(
        crude_api=api, diluent_per_crude=ratio,
        per_blend_api=(1 + ratio) * (mixed / heavy) ** 2,
        per_diluent_api=-ratio * (thin / heavy) ** 2,
        per_percent_diluent_ratio=-scale / heavy ** 2 * ratio * (mixed - thin) * 0.01,
        diagnostics=("does_not_check_itself", "ideal_volumes"))


_public(__name__)
