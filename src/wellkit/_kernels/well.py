"""Annular static pressure and oil inflow shape, in field units.

Sources: McCoy, Podio and Huddleston, "Analyzing Well Performance XV" (1987) for the gas column;
SPE 14254 (McCoy, Podio and Huddleston, 1988), Eqs. 1, 5 and 6, for the gaseous liquid column;
Vogel (1968) as restated by Vincent, SWPSC 2023, Eqs. 1 to 3, for the inflow.
Inputs are trusted: ``wellkit.well`` validates them.
"""

# Pgc = Pc * L / 30000, with Pc in psig and L in ft (Analyzing Well Performance XV).
GAS_COLUMN_FT = 30_000.0


def gas_column_psi(casing_pressure_psig: float, length_ft: float) -> float:
    return casing_pressure_psig * length_ft / GAS_COLUMN_FT


def drawdown_shape_psi(reservoir_psia: float, bubblepoint_psia: float,
                       pressure_psia: float) -> float:
    """``q / J`` at a flowing pressure: straight line above the bubblepoint, Vogel below."""
    knee = min(bubblepoint_psia, reservoir_psia)
    linear = reservoir_psia - max(pressure_psia, knee)
    if pressure_psia >= knee:
        return linear
    ratio = pressure_psia / knee
    return linear + knee / 1.8 * (1.0 - 0.2 * ratio - 0.8 * ratio * ratio)


def fit_index(rates: tuple[float, ...], shapes_psi: tuple[float, ...]) -> float:
    """Least squares ``J`` of ``rate = J * shape``; the single test returns ``rate / shape``."""
    return (sum(rate * shape for rate, shape in zip(rates, shapes_psi))
            / sum(shape * shape for shape in shapes_psi))
