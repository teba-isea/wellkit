"""Crude mixed with a lighter diluent: volume, viscosity and the crude left in a mixture.

Sources: API MPMS 12.3 equation 3 as printed in AER Directive 017, Appendix 7, for shrinkage;
Mohammadi et al. (2019), equations 2 and 4, for the double-log and Wallace-Henry rules;
Motahhari (2013), equation 2.32, for the Shu rule.
Inputs are trusted: ``wellkit.diluent`` validates them.
"""
from math import exp, log

# Ranges of the data behind the API equation, kg/m3 (H. James, quoting API MPMS 12.3).
SHRINKAGE_CRUDE_KG_M3 = (644.0, 979.0)
SHRINKAGE_DILUENT_KG_M3 = (581.0, 889.0)
LBM_FT3_TO_KG_M3 = 16.018463
_EXPONENT = 0.819


def _shrinkage_scale(crude_kg_m3: float, diluent_kg_m3: float) -> float:
    """The factor of x (1 - x)^0.819, with x and the shrinkage as fractions."""
    return (26900.0 * 100.0 ** _EXPONENT
            * (1.0 / diluent_kg_m3 - 1.0 / crude_kg_m3) ** 2.28)


def shrinkage(diluent_volume_fraction: float, crude_kg_m3: float, diluent_kg_m3: float) -> float:
    """Volume lost on mixing, as a fraction of the sum of the two volumes."""
    x = diluent_volume_fraction
    return _shrinkage_scale(crude_kg_m3, diluent_kg_m3) * x * (1.0 - x) ** _EXPONENT


def _shrinkage_slope(x: float, crude_kg_m3: float, diluent_kg_m3: float) -> float:
    return (_shrinkage_scale(crude_kg_m3, diluent_kg_m3) * (1.0 - x) ** (_EXPONENT - 1.0)
            * (1.0 - x - _EXPONENT * x))


def _double_log(crude_cst: float, diluent_cst: float, diluent_mass_fraction: float) -> float:
    crude, diluent = log(log(crude_cst + 0.8)), log(log(diluent_cst + 0.8))
    return exp(exp(crude + diluent_mass_fraction * (diluent - crude))) - 0.8


def _wallace_henry(crude_cst: float, diluent_cst: float, diluent_mass_fraction: float) -> float:
    crude, diluent = 1.0 / log(crude_cst / 0.01), 1.0 / log(diluent_cst / 0.01)
    return 0.01 * exp(1.0 / (crude + diluent_mass_fraction * (diluent - crude)))


def _shu_density_term(crude_g_cm3: float, diluent_g_cm3: float) -> float:
    return (17.04 * (crude_g_cm3 - diluent_g_cm3) ** 0.5237 * crude_g_cm3 ** 3.2745
            * diluent_g_cm3 ** 1.6316)


def shu_least_crude_cp(diluent_cp: float, crude_g_cm3: float, diluent_g_cm3: float) -> float:
    """The crude viscosity at which the weight of the Shu rule is 1; below it, it exceeds 1."""
    return diluent_cp * exp(_shu_density_term(crude_g_cm3, diluent_g_cm3))


def blend_viscosity_cp(rule: str, crude_cp: float, diluent_cp: float, crude_g_cm3: float,
                       diluent_g_cm3: float, diluent_mass_fraction: float) -> float:
    w = diluent_mass_fraction
    crude_volume, diluent_volume = (1.0 - w) / crude_g_cm3, w / diluent_g_cm3
    if rule == "shu":
        weighted = (_shu_density_term(crude_g_cm3, diluent_g_cm3) / log(crude_cp / diluent_cp)
                    * crude_volume)
        share = weighted / (weighted + diluent_volume)
        return exp(share * log(crude_cp) + (1.0 - share) * log(diluent_cp))
    kinematic = {"refutas": _double_log, "wallace_henry": _wallace_henry}[rule](
        crude_cp / crude_g_cm3, diluent_cp / diluent_g_cm3, w)
    return kinematic / (crude_volume + diluent_volume)


def bisect(function, low: float, high: float) -> float:
    """The root of a function that is not positive at ``low`` and positive at ``high``."""
    while low < (middle := 0.5 * (low + high)) < high:
        if function(middle) > 0.0:
            high = middle
        else:
            low = middle
    return low


def crude_volume(target: float, water_per_crude: float, diluent: float,
                 densities: tuple[float, float] | None) -> tuple[float, float, float]:
    """Solve ``water_per_crude * C + (C + D) (1 - S) = target`` for the crude volume C.

    ``densities`` are those of crude and diluent, or None for ideal mixing (S = 0).
    Returns C and its derivatives with respect to ``target`` and to D.
    """
    ideal = (target - diluent) / (1.0 + water_per_crude)
    if densities is None or diluent == 0.0 or ideal <= 0.0:
        return ideal, 1.0 / (1.0 + water_per_crude), -1.0 / (1.0 + water_per_crude)

    def excess(crude: float) -> float:
        total = crude + diluent
        lost = shrinkage(diluent / total, *densities)
        return water_per_crude * crude + total * (1.0 - lost) - target

    crude = bisect(excess, 0.0, target + diluent)
    x = diluent / (crude + diluent)
    lost, slope = shrinkage(x, *densities), _shrinkage_slope(x, *densities)
    by_crude = water_per_crude + 1.0 - lost + x * slope
    by_diluent = 1.0 - lost - (1.0 - x) * slope
    return crude, 1.0 / by_crude, -by_diluent / by_crude
