"""Heavy and extra-heavy oil correlations. See preview/docs/heavy-oil.md."""

from dataclasses import dataclass

from wellkit.fluids import BlackOil

from ._boundary import public as _public
from ._kernels.heavy_oil import OilEquilibriumError, heavy_oil_state

__all__ = ["HeavyOilState", "heavy_oil"]


@dataclass(frozen=True, kw_only=True)
class HeavyOilState:
    """Heavy-oil state at one pressure (contract pvt-heavy-oil/v1).

    ``correlations`` names the source of each value: a correlation, or
    ``caller_supplied``. ``unavailable_reasons`` has one entry for each property
    that is None. ``data_ranges`` holds the data of each correlation; they say
    what it was fitted on, not how accurate it is. ``density_lbm_ft3`` is the oil
    with its dissolved gas, without free gas. ``wellkit.dumps`` does not write this record.
    """

    phase: str
    pressure_psia: float
    temperature_f: float
    stock_tank_api: float
    bubblepoint_pressure_psia: float
    solution_gor_scf_stb: float | None
    formation_volume_factor_rb_stb: float | None
    density_lbm_ft3: float | None
    compressibility_per_psi: float | None
    dead_oil_viscosity_cp: float
    bubblepoint_viscosity_cp: float | None
    viscosity_cp: float | None
    correlation_set: str
    correlations: dict[str, str]
    unavailable_reasons: dict[str, str]
    data_ranges: dict[str, dict[str, tuple[float, float]]]
    standard_pressure_psia: float
    standard_temperature_f: float
    contract: str


def heavy_oil(fluid: BlackOil, *, pressure_psia: float, correlation_set: str,
              dead_oil_viscosity_cp: float | None = None,
              above_bubblepoint_compressibility_per_psi: float | None = None) -> HeavyOilState:
    """Pb, Rs, Bo, density, co and viscosity of heavy oil at one pressure.

    ``correlation_set`` is your choice and never changes by itself:
    ``"de_ghetto_1995_extra_heavy"`` for 6-10 degAPI and 147.9-221.7 degF, or
    ``"de_ghetto_1995_heavy"`` for above 10 to 22.3 degAPI and 131.4-250.7 degF.
    Around 10 degAPI they differ by about 60 % in dead viscosity and up to 20 %
    in Pb. Outside the data the call raises, or the property is None with its
    reason in ``unavailable_reasons``.

    Correlated viscosity can be wrong by a factor of about five. On six
    independent oils of 10.9-15.4 degAPI, viscosity at Pb was 35 to 78 % low; on
    bitumens of 7-8 degAPI, dead viscosity was from 64 % low to 134 % high. Pass
    a measured ``dead_oil_viscosity_cp`` at this temperature when you have one.
    On 21 independent oils of 10.9-16.0 degAPI, Pb was from 37 % low to 36 % high.
    No independent Pb at or below 10 degAPI was found inside the data. The
    result does not tell you whether the oil foams, holds water or diluent, or
    stops behaving as a Newtonian liquid.
    See preview/docs/heavy-oil.md for the errors and their samples.
    """
    if not isinstance(fluid, BlackOil):
        raise OilEquilibriumError("invalid_fluid", "fluid", fluid, "a BlackOil")
    result = heavy_oil_state(
        temperature_f=fluid.temperature_f, stock_tank_api=fluid.stock_tank_api,
        gas_specific_gravity=fluid.gas_specific_gravity,
        solution_gor_at_bubblepoint_scf_stb=fluid.solution_gor_at_bubblepoint_scf_stb,
        pressure_psia=pressure_psia, correlation_set=correlation_set,
        dead_oil_viscosity_cp=dead_oil_viscosity_cp,
        above_bubblepoint_compressibility_per_psi=above_bubblepoint_compressibility_per_psi)
    conditions = result.pop("standard_conditions")
    return HeavyOilState(**result, standard_pressure_psia=conditions["pressure_psia"],
                         standard_temperature_f=conditions["temperature_f"])


_public(__name__)
